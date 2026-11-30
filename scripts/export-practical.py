"""Export measured practical trials without private paths or prompts."""
import argparse
import csv
from html import escape
import json
from pathlib import Path
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("runs", type=Path)
parser.add_argument("csv", type=Path)
parser.add_argument("svg", type=Path)
parser.add_argument("--runtime-svg", type=Path)
args = parser.parse_args()
rows = []
for run in sorted(args.runs.glob("interactive-thermal-balanced-*-practical-*")):
    if not (run / "outcome.json").exists():
        continue
    outcome = json.loads((run / "outcome.json").read_text())
    manifest = json.loads((run / "manifest.json").read_text())
    raw = run / "metrics.json"
    data = json.loads(raw.read_text()) if raw.exists() and outcome["status"] == "finished" else []
    logs = [json.loads(line) for line in (run / "guard.jsonl").read_text().splitlines()]
    guard_samples = [x["sample"] for x in logs if x["event"] == "running_sample"]
    pauses = [x["reason"] for x in logs if x["event"] == "paused"]
    rss = [int(line.split()[1]) / 1024 for sample in data
           for line in sample.get("post_request_telemetry", {}).get("memory", [])
           if line.startswith("VmHWM:")]

    def med(key):
        visits = [x[key] for x in data if x.get(key) is not None]
        return round(median(visits), 3) if visits else None

    rows.append(dict(
        run=run.name.removeprefix("interactive-thermal-balanced-"), status=outcome["status"],
        runtime=manifest["engine"]["version"], model_quant=manifest["model"]["quantization"],
        workload=manifest.get("workload"), repetitions=len(data),
        prompt_tokens=data[0]["usage"].get("prompt_tokens") if data else None,
        completion_tokens=data[0]["usage"].get("completion_tokens") if data else None,
        ttft_ms=med("ttft_ms"), e2e_ms=med("e2e_ms"), decode_tok_s=med("decode_tok_s"),
        prefill_tok_s=med("prefill_tok_s"),
        peak_server_rss_mib=round(max(rss), 2) if rss else None,
        peak_c=max((x["temperature_c"] for x in guard_samples), default=None),
        pause_reason=pauses[-1] if pauses else "", git_commit=manifest["git_commit"],
    ))
if not rows:
    raise SystemExit("No practical trials")
with args.csv.open("w", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
thread_rows = [r for r in rows if r["run"] in {f"{n}t-practical-48tok-1rep" for n in (2,4,8)}
               and r["prompt_tokens"] == 26 and r["completion_tokens"] == 48 and r["decode_tok_s"]]
plot = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 670 235">',
        '<rect width="670" height="235" fill="white"/>',
        '<g font-family="sans-serif" fill="#182636">',
        '<text x="24" y="35" font-size="19">CPU decode throughput by thread count</text>',
        '<text x="24" y="60" font-size="13">LFM3 Q4_K_M · b12774 · 26 prompt tokens / 48 generated · one request per arm</text>']
for i, row in enumerate(thread_rows):
    y = 82 + i * 40
    value = row["decode_tok_s"]
    width = 420 * value / max(20, max(r["decode_tok_s"] for r in thread_rows))
    plot.extend([f'<text x="24" y="{y+15}">{escape(row["run"].split("-")[0])}</text>',
                 f'<rect x="70" y="{y}" width="{width:.1f}" height="22" fill="#2166AC"/>',
                 f'<text x="{80+width:.1f}" y="{y+16}">{value:.2f} tokens/s</text>'])
plot.append("</g></svg>")
args.svg.write_text("\n".join(plot) + "\n")
if args.runtime_svg:
    matched = [r for r in rows if r["run"] in (
        "4t-practical-48tok-1rep", "4t-practical-48tok-1rep-kinetic-engine-trial2"
    ) and r["prompt_tokens"] == 26 and r["completion_tokens"] == 48 and r["e2e_ms"]]
    if len(matched) != 2:
        raise SystemExit("Runtime chart requires two completed, matched requests")
    plot = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 680 215">',
            '<rect width="680" height="215" fill="white"/>',
            '<g font-family="sans-serif" fill="#182636">',
            '<text x="24" y="34" font-size="20">Completion latency on CPU</text>',
            '<text x="24" y="60" font-size="13">4 threads · Q4_K_M · 26 input / 48 output tokens · one request per runtime</text>']
    scale = max(row["e2e_ms"] for row in matched)
    for i, row in enumerate(matched):
        y = 90 + 52 * i
        width = 380 * row["e2e_ms"] / scale
        name = "llama.cpp b12774" if row["runtime"] == "b12774" else "Kinetic 0.1.1"
        plot += [f'<text x="24" y="{y+17}" font-size="14">{name}</text>',
                 f'<rect x="166" y="{y}" width="{width:.1f}" height="25" fill="#2166AC"/>',
                 f'<text x="{176+width:.1f}" y="{y+17}" font-size="14">{row["e2e_ms"]/1000:.2f} s</text>']
    args.runtime_svg.write_text("\n".join([*plot, "</g></svg>"]) + "\n")
print(f"Exported {len(rows)} practical trial records.")
