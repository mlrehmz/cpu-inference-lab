"""Serialize CPU-intensive lab commands and stop them when the host needs relief."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_S = 0.25
STOP_C = 85
RECOVER_C = 72
RECOVER_S = 15
MIN_RAM_KIB = 3 * 1024 * 1024
SWAP_LIMIT_BYTES_S = 8 * 1024 * 1024
STOP_CPU_PRESSURE = 20
START_CPU_PRESSURE = 10
GUARD_STOP = 75
EXTERNAL_CORES = 1.5


def busy_ticks():
    ticks = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    return sum(ticks) - ticks[3] - ticks[4]


def group_ticks(group):
    total = 0
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = path.read_text().rsplit(")", 1)[1].split()
        except (OSError, IndexError):
            continue
        if int(fields[2]) == group:
            total += int(fields[11]) + int(fields[12])
    return total


def external_busy(now, before):
    elapsed = now[0] - before[0]
    return max(0, now[1] - before[1]) / elapsed / os.sysconf("SC_CLK_TCK")


def read_pairs(path):
    return dict(line.replace(":", "", 1).split(maxsplit=1)
                for line in path.read_text().splitlines() if line.strip())


class Host:
    def __init__(self):
        cpuinfo = Path("/proc/cpuinfo").read_text()
        if "Intel(R) Core(TM) i5-8250U" not in cpuinfo:
            raise ValueError("This thermal policy is pinned to the Intel Core i5-8250U.")
        hwmon = Path("/sys/class/hwmon")
        self.sensors = [p for d in hwmon.glob("hwmon*")
                        if (d / "name").read_text().strip() == "coretemp"
                        for p in sorted(d.glob("temp*_input"))]
        cpus = Path("/sys/devices/system/cpu")
        self.frequencies = sorted(cpus.glob("cpufreq/policy*/scaling_cur_freq"))
        self.throttle = sorted(cpus.glob("cpu[0-9]*/thermal_throttle/*_throttle_count"))
        if not self.sensors or not self.frequencies or not self.throttle:
            raise ValueError("Temperature, frequency or throttle sensors are unavailable.")
        self.page_bytes = os.sysconf("SC_PAGE_SIZE")

    def sample(self):
        vm = read_pairs(Path("/proc/vmstat"))
        cpu = read_pairs(Path("/proc/pressure/cpu"))
        memory = read_pairs(Path("/proc/meminfo"))
        return dict(
            clock=time.monotonic(), temperature_c=max(int(p.read_text()) for p in self.sensors) / 1000,
            frequency_khz={p.parent.name: int(p.read_text()) for p in self.frequencies},
            throttle_counts={str(p.relative_to("/sys/devices/system/cpu")): int(p.read_text())
                             for p in self.throttle},
            available_kib=int(memory["MemAvailable"].split()[0]),
            swap_used_kib=int(memory["SwapTotal"].split()[0]) - int(memory["SwapFree"].split()[0]),
            swap_pages=int(vm["pswpin"]) + int(vm["pswpout"]),
            cpu_pressure_avg10=float(cpu["some"].split()[0].split("=")[1]),
        )


def condition(current, previous, page_bytes, recovering=False):
    temp_limit = RECOVER_C if recovering else STOP_C
    if current["temperature_c"] >= temp_limit:
        return f"temperature at or above {temp_limit} C"
    if current["available_kib"] < MIN_RAM_KIB:
        return "less than 3 GiB available RAM"
    pressure = START_CPU_PRESSURE if recovering else STOP_CPU_PRESSURE
    if current["cpu_pressure_avg10"] >= pressure:
        return f"CPU pressure avg10 at or above {pressure}%"
    if previous:
        if any(current["throttle_counts"][key] > old
               for key, old in previous["throttle_counts"].items()):
            return "hardware thermal throttle counter increased"
        elapsed = current["clock"] - previous["clock"]
        swap_bytes = (current["swap_pages"] - previous["swap_pages"]) * page_bytes
        if elapsed > 0 and swap_bytes / elapsed >= SWAP_LIMIT_BYTES_S:
            return "swap traffic at or above 8 MiB/s"
    return None


def wait_for_recovery(host, log, timeout):
    deadline = time.monotonic() + timeout
    steady_since = None
    previous = None
    previous_cpu = None
    while time.monotonic() < deadline:
        current = host.sample()
        reason = condition(current, previous, host.page_bytes, recovering=True)
        if os.environ.get("CPU_LAB_CHECK_EXTERNAL") == "1":
            cpu = (time.monotonic(), busy_ticks())
            if previous_cpu:
                current["external_busy_cores"] = external_busy(cpu, previous_cpu)
                if current["external_busy_cores"] >= EXTERNAL_CORES:
                    reason = reason or "background CPU occupancy exceeds 1.5 logical cores"
            previous_cpu = cpu
        log("recovery_sample", sample=current, reason=reason)
        if reason:
            steady_since = None
        elif steady_since is None:
            steady_since = current["clock"]
        elif current["clock"] - steady_since >= RECOVER_S:
            return True
        previous = current
        time.sleep(1)
    return False


def stop_process(process):
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        process.wait()
        return
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        process.poll()
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            process.wait()
            return
        time.sleep(0.05)
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def guard_active():
    try:
        inherited = os.fstat(int(os.environ.get("CPU_LAB_GUARD_FD", "-1")))
        lock = (ROOT / "logs/cpu-work.lock").stat()
        return (inherited.st_dev, inherited.st_ino) == (lock.st_dev, lock.st_ino)
    except (OSError, ValueError):
        return False


def require_guard(retries=0, log=None):
    if not guard_active():
        guard = [sys.executable, str(Path(__file__).resolve()), "--retries", str(retries)]
        if log is not None:
            guard.extend(("--log", str(log)))
        os.execv(sys.executable, [*guard, "--", sys.executable, *sys.argv])


def execute(host, log, command, lock_fd):
    env = dict(os.environ, CPU_LAB_GUARD_FD=str(lock_fd))
    log("started", command=command)
    previous = host.sample()
    process = subprocess.Popen(
        ["nice", "-n", "10", *command], start_new_session=True,
        env=env, pass_fds=(lock_fd,),
    )
    try:
        check_external = os.environ.get("CPU_LAB_CHECK_EXTERNAL") == "1"
        previous_cpu = None
        busy_intervals = 0
        while process.poll() is None:
            current = host.sample()
            reason = condition(current, previous, host.page_bytes)
            if check_external and (previous_cpu is None or
                                   current["clock"] - previous_cpu[0] >= 1):
                cpu = (current["clock"], busy_ticks() - group_ticks(process.pid))
                if previous_cpu:
                    current["external_busy_cores"] = external_busy(cpu, previous_cpu)
                    busy_intervals = (busy_intervals + 1
                                      if current["external_busy_cores"] >= EXTERNAL_CORES else 0)
                    if busy_intervals >= 3:
                        reason = reason or "sustained external CPU occupancy exceeds 1.5 logical cores"
                previous_cpu = cpu
            log("running_sample", sample=current, reason=reason)
            if reason:
                print(f"Lab paused: {reason}.", file=sys.stderr, flush=True)
                log("paused", reason=reason)
                return GUARD_STOP
            previous = current
            time.sleep(SAMPLE_S)
        log("exited", code=process.returncode)
        return process.returncode
    finally:
        stop_process(process)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--retries", type=int, choices=range(3), default=0)
    parser.add_argument("--log", type=Path, default=ROOT / "logs/resource-guard.jsonl")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    try:
        host = Host()
        if args.status:
            print(json.dumps(host.sample(), indent=2))
            return 0
        if not command:
            parser.error("supply a command after --")
        if guard_active():
            os.execvp(command[0], command)
        args.log.parent.mkdir(parents=True, exist_ok=True)
        lock_path = ROOT / "logs/cpu-work.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("a") as lock, args.log.open("a") as stream:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print("Another lab job holds the exclusive CPU lock.", file=sys.stderr)
                return GUARD_STOP

            def log(event, **fields):
                stamp = datetime.now(timezone.utc).isoformat()
                print(json.dumps(dict(event=event, utc=stamp, **fields)), file=stream, flush=True)

            for attempt in range(args.retries + 1):
                print("Waiting for a stable 15-second recovery window.", file=sys.stderr, flush=True)
                if not wait_for_recovery(host, log, timeout=180):
                    log("recovery_timeout", attempt=attempt)
                    print("Lab paused: recovery did not complete in 180 seconds.", file=sys.stderr)
                    return GUARD_STOP
                code = execute(host, log, command, lock.fileno())
                if code != GUARD_STOP:
                    return code
            return GUARD_STOP
    except (OSError, KeyError, ValueError) as error:
        print(f"Lab guard stopped: {error}", file=sys.stderr)
        return GUARD_STOP
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: signal.raise_signal(signal.SIGINT))
    raise SystemExit(main())
