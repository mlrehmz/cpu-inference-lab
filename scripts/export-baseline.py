"""Check the two baseline runs against local MLflow and export public fields."""
import argparse
import json
import math
from pathlib import Path
import sqlite3
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("lab", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
lab = args.lab.resolve()
model = json.loads((lab / "model-pin.json").read_text())
synthetic_path = lab / "runs/synthetic-t4-1"
interactive_path = lab / "runs/interactive-t4-1"
synthetic = json.loads((synthetic_path / "metrics.json").read_text())
interactive = json.loads((interactive_path / "metrics.json").read_text())
with sqlite3.connect((lab / "tracking/tracking.db").as_uri() + "?mode=ro", uri=True) as db:
    db.row_factory = sqlite3.Row
    for path, expected in [
        (synthetic_path, {"prefill_tok_s": synthetic[0]["samples_ts"],
                          "decode_tok_s": synthetic[1]["samples_ts"]}),
        (interactive_path, {key: [row[key] for row in interactive]
                            for key in ("ttft_ms", "e2e_ms", "prefill_tok_s", "decode_tok_s")}),
    ]:
        runs = db.execute("SELECT run_uuid FROM runs WHERE name = ? AND status = 'FINISHED'",
                          (path.name,)).fetchall()
        if len(runs) != 1:
            raise ValueError(f"Expected one completed MLflow record for {path.name}")
        run = runs[0]["run_uuid"]
        params = dict(db.execute("SELECT key, value FROM params WHERE run_uuid = ?", (run,)))
        if params["model_sha256"] != model["sha256"]:
            raise ValueError(f"Model digest mismatch for {path.name}")
        for key, values in expected.items():
            saved = [r[0] for r in db.execute(
                "SELECT value FROM metrics WHERE run_uuid = ? AND key = ? ORDER BY step",
                (run, key),
            )]
            if len(saved) != 3 or len(values) != 3:
                raise ValueError(f"Incomplete repeats for {path.name}: {key}")
            if not all(math.isfinite(v) and v > 0 and math.isclose(v, s)
                       for v, s in zip(values, saved, strict=True)):
                raise ValueError(f"Sample mismatch for {path.name}: {key}")

def samples(values):
    return dict(values=values, median=median(values), minimum=min(values), maximum=max(values))

manifest = json.loads((synthetic_path / "manifest.json").read_text())
baseline = dict(
    schema_version=1,
    checkpoint_source_commit=manifest["git_commit"],
    model={key: model[key] for key in ("repo", "revision", "sha256", "quantization", "size_bytes")},
    runtime=dict(repo="ggml-org/llama.cpp", version="b12774",
                 commit=manifest["engine"]["commit"]),
    host=dict(cpu="Intel Core i5-8250U", os="Fedora Linux 45"),
    synthetic=dict(threads=4, gpu_layers=0, prefill_tokens=512, generation_tokens=128,
                   batch=synthetic[0]["n_batch"], micro_batch=synthetic[0]["n_ubatch"],
                   prefill_tok_s=samples(synthetic[0]["samples_ts"]),
                   decode_tok_s=samples(synthetic[1]["samples_ts"])),
    interactive=dict(threads=4, batch_threads=4, gpu_layers=0, context_tokens=4096,
                     slots=1, prompt_cache=False, prompt_tokens=24, completion_tokens=85,
                     **{key: samples([row[key] for row in interactive])
                        for key in ("ttft_ms", "e2e_ms", "prefill_tok_s", "decode_tok_s")}),
)
args.output.write_text(json.dumps(baseline, indent=2) + "\n")
