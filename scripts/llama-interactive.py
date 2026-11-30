"""Measure standalone requests against the pinned local server."""
from datetime import datetime, timezone
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request

from lab_guard import require_guard

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--server", type=Path, required=True)
parser.add_argument("--model", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--threads", type=int, default=4)
parser.add_argument("--batch-threads", type=int, default=4)
parser.add_argument("--context", type=int, default=4096)
parser.add_argument("--batch", type=int)
parser.add_argument("--ubatch", type=int)
parser.add_argument("--affinity", help="Linux taskset CPU list")
parser.add_argument("--repeats", type=int, default=3)
parser.add_argument("--workload", choices=("chat", "prefill", "decode"), default="chat")
parser.add_argument("--port", type=int, default=19474)
parser.add_argument("--hypothesis", default="Reference configuration")
parser.add_argument("--model-sha256")
parser.add_argument("--max-tokens", type=int, help="Override the workload completion budget")
parser.add_argument("--no-server-warmup", action="store_true")
parser.add_argument("--skip-request-warmup", action="store_true")
parser.add_argument("--kinetic", action="store_true", help="Use the Kinetic CPU server")
args = parser.parse_args()
if min(args.threads, args.batch_threads, args.context, args.repeats) < 1:
    parser.error("threads, context and repeat count must be positive")
if args.max_tokens is not None and args.max_tokens < 1:
    parser.error("--max-tokens must be positive")
require_guard(retries=2, log=args.output / "guard.jsonl")
server_bin = args.server.resolve(strict=True)
engine = server_bin.parent
model = args.model.resolve(strict=True)
if args.model_sha256:
    with model.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != args.model_sha256:
            parser.error("model SHA-256 mismatch")
run = args.output.resolve()
run.mkdir(parents=True, exist_ok=True)
lock = (run / ".lock").open("w")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
if (run / "metrics.json").exists():
    raise SystemExit("Completed measurement already exists")

attempt = Path(tempfile.mkdtemp(dir=run, prefix="attempt."))
port = args.port
url = f"http://127.0.0.1:{port}"
http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
command = [str(server_bin), "-m", str(model),
           "-ngl", "0", "-t", str(args.threads), "-tb", str(args.batch_threads), "-c", str(args.context), "-np", "1",
           "--host", "127.0.0.1", "--port", str(port), "--no-webui", "--no-cache-prompt",
           "--reasoning", "off"]
for flag, value in (("-b", args.batch), ("-ub", args.ubatch)):
    if value is not None:
        command.extend((flag, str(value)))
if args.affinity:
    command[:0] = ["taskset", "-c", args.affinity]
if args.no_server_warmup:
    command.append("--no-warmup")
if args.kinetic:
    command = [str(server_bin), "serve", str(model), "--device", "cpu",
               "-t", str(args.threads), "-c", str(args.context),
               "--host", "127.0.0.1", "--port", str(port), "--no-prompt-cache",
               "--off", "rad1"]
chat_prompt = "In two sentences, explain why a CPU cache reduces memory latency."
prompt = chat_prompt
if args.workload == "prefill":
    prompt = ("The CPU cache stores frequently used data close to the processor. " * 25
              + "What does a CPU cache store? Answer in one sentence.")
elif args.workload == "decode":
    prompt = "List 100 reasons to read books. Use one complete sentence for each."
request = dict(messages=[dict(role="user", content=prompt)], stream=True,
               stream_options=dict(include_usage=True),
               max_tokens=args.max_tokens or {"chat": 128, "prefill": 8, "decode": 48}[args.workload],
               temperature=0, seed=42)
manifest = dict(command=command, model_path=str(model), request=request, repeats=args.repeats,
                hypothesis=args.hypothesis, workload=args.workload,
                request_warmup=not args.skip_request_warmup,
                model_sha256=args.model_sha256,
                runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                git_commit=subprocess.check_output(["git", "rev-parse", "HEAD"],
                                                    text=True).strip(),
                date=datetime.now(timezone.utc).isoformat())
manifest_path = run / "manifest.json"
repeats_path = run / "completed-repeats"
repeats_path.mkdir(exist_ok=True)
staged_rows = sorted(repeats_path.glob("*.json"))
if staged_rows:
    saved = json.loads(manifest_path.read_text())
    for key in ("command", "request", "repeats", "model_sha256", "runner_sha256",
                "git_commit", "request_warmup"):
        if saved.get(key) != manifest[key]:
            raise SystemExit(f"Resume configuration changed: {key}. Use a new output directory.")
else:
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
rows = [json.loads(path.read_text()) for path in staged_rows]
if [row["repeat"] for row in rows] != list(range(1, len(rows) + 1)):
    raise SystemExit("Stored repeats are missing or out of order.")


def read_optional(path):
    try:
        return Path(path).read_text()
    except OSError:
        return None


def telemetry(pid):
    status = Path(f"/proc/{pid}/status").read_text().splitlines()
    hwmon = Path("/sys/class/hwmon")
    temps = {}
    for directory in hwmon.glob("hwmon*"):
        if (directory / "name").read_text().strip() == "coretemp":
            temps = {path.name: int(path.read_text()) / 1000
                     for path in directory.glob("temp*_input")}
    return dict(memory=[line for line in status if line.startswith(("VmRSS:", "VmHWM:"))],
                coretemp_c=temps,
                cpu_khz={p.parent.name: int(p.read_text()) for p in Path(
                    "/sys/devices/system/cpu/cpufreq"
                ).glob("policy*/scaling_cur_freq")})


def sample_host(pid, output, stop):
    origin = time.monotonic()
    with output.open("w") as stream:
        while not stop.is_set():
            try:
                sample = telemetry(pid)
                sample.update(
                    elapsed_s=time.monotonic() - origin,
                    loadavg=read_optional("/proc/loadavg"),
                    cpu_pressure=read_optional("/proc/pressure/cpu"),
                    memory_pressure=read_optional("/proc/pressure/memory"),
                    cpu_ticks=read_optional("/proc/stat").splitlines()[0],
                    process_stat=read_optional(f"/proc/{pid}/stat"),
                    scheduling=read_optional(f"/proc/{pid}/schedstat"),
                )
                print(json.dumps(sample), file=stream, flush=True)
            except (OSError, ValueError) as error:
                print(json.dumps({"sample_error": str(error)}), file=stream, flush=True)
            stop.wait(1)


with (attempt / "server.txt").open("w") as log:
    started = time.perf_counter()
    with subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                          env={**os.environ, "XDG_CACHE_HOME": str((attempt / "cache").resolve()), "LD_LIBRARY_PATH": str(engine)}) as server:
        stop = threading.Event()
        sampler = threading.Thread(target=sample_host,
                                   args=(server.pid, attempt / "telemetry.jsonl", stop))
        sampler.start()
        try:
            while time.perf_counter() - started < 60:
                if server.poll() is not None:
                    raise RuntimeError(f"Server exited with code {server.returncode}")
                try:
                    with http.open(url + "/health", timeout=1):
                        break
                except (OSError, urllib.error.URLError):
                    time.sleep(0.05)
            else:
                raise TimeoutError("Server did not become healthy")
            startup_ms = (time.perf_counter() - started) * 1000
            startup = json.dumps(dict(process_ready_ms=startup_ms))
            (attempt / "startup.json").write_text(startup)
            if not (run / "startup.json").exists():
                (run / "startup.json").write_text(startup)
            print(f"Server ready in {startup_ms:.0f} ms", flush=True)
            warmup = () if args.skip_request_warmup else (0,)
            for repeat in (*warmup, *range(len(rows) + 1, args.repeats + 1)):
                message = urllib.request.Request(
                    url + "/v1/chat/completions", json.dumps(request).encode(),
                    {"Content-Type": "application/json"}
                )
                chunks, token_events = [], []
                start = time.perf_counter()
                with http.open(message, timeout=120) as response:
                    for line in response:
                        if not line.startswith(b"data: {"):
                            continue
                        elapsed = (time.perf_counter() - start) * 1000
                        chunk = json.loads(line[6:])
                        chunks.append(chunk)
                        if any(c.get("delta", {}).get("content") for c in chunk.get("choices", [])):
                            token_events.append(elapsed)
                end = (time.perf_counter() - start) * 1000
                (attempt / f"request-{repeat}.json").write_text(json.dumps(chunks))
                if not token_events:
                    raise ValueError("Response had no visible content")
                timing = next((c["timings"] for c in reversed(chunks) if "timings" in c), {})
                usage = next((c["usage"] for c in reversed(chunks) if c.get("usage")), {})
                row = dict(repeat=repeat, attempt=attempt.name, start_offset_s=start - started,
                           ttft_ms=token_events[0], e2e_ms=end, usage=usage,
                           chunk_times_ms=token_events, prefill_tok_s=timing.get("prompt_per_second"),
                           decode_tok_s=timing.get("predicted_per_second"),
                           post_request_telemetry=telemetry(server.pid))
                if repeat:
                    checkpoint = repeats_path / f"{repeat:06}.json"
                    pending = checkpoint.with_suffix(".tmp")
                    pending.write_text(json.dumps(row) + "\n")
                    pending.replace(checkpoint)
                    rows.append(row)
                print(f"Request {repeat}: TTFT {token_events[0]:.0f} ms, total {end:.0f} ms", flush=True)
        finally:
            stop.set()
            sampler.join()
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
pending = run / "pending.json"
pending.write_text(json.dumps(rows, indent=2) + "\n")
pending.replace(run / "metrics.json")
