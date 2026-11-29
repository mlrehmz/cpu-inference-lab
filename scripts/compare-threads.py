"""Summarize interleaved thread screens and plot baseline-relative throughput."""
import argparse
import csv
import json
import os
from pathlib import Path
import re
from statistics import median

from lab_guard import require_guard

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("runs", type=Path)
parser.add_argument("outdir", type=Path)
parser.add_argument("--stage", choices=("screen", "confirmation", "affinity"), default="screen")
args = parser.parse_args()
require_guard()
args.outdir.mkdir(parents=True, exist_ok=True)

def load(run, key):
    rows = json.loads((run / "metrics.json").read_text())
    preflight = json.loads((run / "preflight.json").read_text())
    values = [row[key] for row in rows]
    if any(value is None or value <= 0 for value in values):
        raise ValueError(f"Unavailable throughput for {run.name}")
    files = sorted(run.glob("attempt.*/telemetry.jsonl"), key=lambda path: path.stat().st_mtime_ns)
    attempts = {row["attempt"] for row in rows if "attempt" in row}
    files = [path for path in files if path.parent.name in attempts] if attempts else files[-1:]
    resource = [json.loads(line) for path in files for line in path.read_text().splitlines()]
    temperatures = [max(sample["coretemp_c"].values()) for sample in resource
                    if sample.get("coretemp_c")]
    frequencies = [median(sample["cpu_khz"].values()) / 1000 for sample in resource
                   if sample.get("cpu_khz")]
    peaks = [int(line.split()[1]) / 1024 for sample in resource
             for line in sample.get("memory", []) if line.startswith("VmHWM:")]
    delays = [int(sample["scheduling"].split()[1]) for sample in resource
              if sample.get("scheduling")]
    memory_pressure = []
    for sample in resource:
        match = re.search(r"some.*total=(\d+)", sample.get("memory_pressure") or "")
        if match:
            memory_pressure.append(int(match[1]))
    usable = [s for s in resource if s.get("cpu_ticks") and s.get("process_stat")]
    busy_cores = None
    if len(usable) >= 2 and len(files) == 1:
        first, last = usable[0], usable[-1]

        def ticks(sample):
            cpu = list(map(int, sample["cpu_ticks"].split()[1:9]))
            process = sample["process_stat"].rsplit(")", 1)[1].split()
            return sum(cpu) - cpu[3] - cpu[4] - int(process[11]) - int(process[12])

        busy_cores = max(0, ticks(last) - ticks(first)) / (
            os.sysconf("SC_CLK_TCK") * (last["elapsed_s"] - first["elapsed_s"])
        )
    return dict(samples=len(values), median_tok_s=median(values), min_tok_s=min(values),
                max_tok_s=max(values), start_package_c=preflight["start_package_c"],
                peak_sample_c=max(temperatures, default=None),
                median_sample_freq_mhz=median(frequencies) if frequencies else None,
                median_ttft_ms=median(row["ttft_ms"] for row in rows),
                peak_rss_mib=max(peaks, default=None),
                other_busy_cores_estimate=busy_cores,
                main_thread_runqueue_ms=(delays[-1] - delays[0]) / 1e6
                if delays and len(files) == 1 else None,
                host_memory_pressure_ms=(memory_pressure[-1] - memory_pressure[0]) / 1000
                if memory_pressure and len(files) == 1 else None)

panels = {
    "screen": (("generation", "decode_tok_s"), ("batch", "prefill_tok_s")),
    "confirmation": (("guarded-generation", "decode_tok_s"),),
    "affinity": (("affinity", "decode_tok_s"),),
}[args.stage]
table = []
for axis, metric in panels:
    arms = {}
    for run in sorted(args.runs.glob(f"interactive-{axis}-*")):
        match = re.fullmatch(rf"interactive-{axis}-(\d+)(?:-(\d+))?", run.name)
        if match and (run / "metrics.json").exists():
            order = int(match[1])
            threads = int(match[2] or 4)
            pinned = axis == "affinity" and order in (2, 3)
            setting = "One sibling per core" if pinned else "Default" if axis == "affinity" else str(threads)
            arms[order] = dict(axis=axis, order=order, threads=threads, setting=setting,
                               reference=threads == 4 and not pinned, **load(run, metric))
    for order, row in arms.items():
        references = [arms[i]["median_tok_s"] for i in (order - 1, order + 1)
                      if i in arms and arms[i]["reference"]]
        if args.stage != "screen":
            references = [arm["median_tok_s"] for arm in arms.values() if arm["reference"]]
        relative = None
        if not row["reference"] and len(references) == 2:
            relative = 100 * (row["median_tok_s"] / median(references) - 1)
        table.append(dict(**row, delta_vs_neighbor_references_pct=relative))

if not table:
    raise SystemExit("No complete thread measurements")
with (args.outdir / "threads.csv").open("w", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(table[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(table)

import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams["svg.hashsalt"] = "cpu-inference-lab"
import matplotlib.pyplot as plt

fig, axes = plt.subplots(1, len(panels), figsize=(9 if len(panels) == 2 else 6, 3.8),
                         layout="constrained", squeeze=False)
for plot, (axis, metric) in zip(axes[0], panels, strict=True):
    rows = [row for row in table if row["axis"] == axis]
    for row in rows:
        value = row["median_tok_s"]
        plot.errorbar(row["order"], value,
                      yerr=[[value - row["min_tok_s"]], [row["max_tok_s"] - value]],
                      fmt="o", capsize=4, color="#165A9E" if row["reference"] else "#A44200")
    plot.set(xticks=[row["order"] for row in rows],
             xticklabels=[row["setting"] for row in rows],
             xlabel="Setting in run order", ylabel="Tokens per second",
             title="Decode" if metric == "decode_tok_s" else "Prefill", ylim=(0, None))
    plot.grid(axis="y", alpha=0.25)
fig.suptitle({
    "screen": "llama.cpp b12774 CPU thread screen",
    "confirmation": "Generation threads confirmation",
    "affinity": "Physical-core affinity comparison",
}[args.stage])
svg = args.outdir / "threads.svg"
fig.savefig(svg, facecolor="white", metadata={"Date": None})
svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines()) + "\n")
