# CPU Inference Lab

Hardware-aware local LLM inference on a laptop CPU. This study measures how thread count, runtime choice and thermal limits affect serving LiquidAI LFM3-1.7B Q4_K_M without a GPU. It provides a local inference foundation for future applications including Orka. Orka integration remains future work.

[Technical report (PDF)](output/pdf/cpu-inference-lab-report.pdf) · [Docker Hub](https://hub.docker.com/r/haaamzaaah/cpu-inference-lab) · [Quick start](#quick-start) · [Reproduce](#reproduce) · [User guide](docs/user-guide.md)

**14.27 tok/s decode · 551 ms to first visible text · 1.83 GiB peak server RSS**

These figures came from the retained four-thread llama.cpp b12774 configuration on an HP EliteBook 850 G5 with an Intel Core i5-8250U and 15.45 GiB usable RAM. The matched short request used 26 input tokens and generated 48.

## Engineering contributions

- Pinned model and runtime artifacts with checksum verification, a native terminal launcher and a loopback OpenAI-compatible API.
- Serialized native inference with temperature, throttling, memory and swap monitoring.
- Streaming latency and resource measurements with per-request checkpoints and resumable benchmark runs.
- Non-root Docker packaging with persistent model storage and offline use after the first download.

## Selected findings

| Generation / batch threads | First visible text | Completion | Decode |
| --- | ---: | ---: | ---: |
| 2 / 2 | 778 ms | 5.35 s | 10.29 tok/s |
| **4 / 4** | **551 ms** | **3.84 s** | **14.27 tok/s** |
| 8 / 8 | 515 ms | 4.59 s | 11.55 tok/s |

Each setting ran once on AC power. Four threads gave the shortest observed llama.cpp completion time. Kinetic completed one matched request in 2.84 s and lacked matching quality checks. The final repeated-request run reached the thermal cutoff before its first measurement completed, leaving sustained performance unverified. See the [practical findings](docs/practical-findings.md) for methods, artifact pins and limitations.

## Quick start

**The native launcher enforces the thermal and memory policy on the tested i5-8250U. Docker serializes sessions that share a model volume and runs without the host resource guard.**

### Docker

On Linux x86-64 with AVX2, FMA, F16C and BMI2:

```sh
docker pull haaamzaaah/cpu-inference-lab:0.1.0
docker run --rm --init -it -v lfm-models:/models \
  haaamzaaah/cpu-inference-lab:0.1.0
```

The first launch downloads and verifies the 1,099,627,808-byte model. Later launches reuse the volume. See the [Docker guide](docs/user-guide.md#docker) for local builds, offline use and removal.

### Native

On the tested Fedora Linux host with the [required sensors and tools](docs/user-guide.md#supported-host-and-prerequisites), including an installed Hugging Face CLI:

```sh
git clone https://github.com/mlrehmz/cpu-inference-lab.git
cd cpu-inference-lab
bash scripts/practical-setup.sh
bash scripts/install-lfm-command.sh
"$HOME/.local/bin/lfm"
```

Type a message and press Enter. Use `/exit` or Ctrl-C to leave. The [user guide](docs/user-guide.md) covers system prompts, the [local API](docs/user-guide.md#local-inference-server) and the [resource guard](docs/user-guide.md#resource-guard).

## Reproduce

From the repository root after native setup, stop any active native or Docker inference, then run the 2-, 4- and 8-thread short-request screen on the supported host. Use a fresh output directory for each screen.

```sh
(
  set -e
  model="$PWD/models/hf-lab/hub/models--LiquidAI--LFM3-1.7B-GGUF/snapshots/cd0c74c575b5c416f3011b5b4c298077f26ca8c2/LFM3-1.7B-Q4_K_M.gguf"
  mkdir -p "$PWD/logs"
  out=$(mktemp -d "$PWD/logs/short-screen.XXXXXX")
  for n in 2 4 8; do
    CPU_LAB_CHECK_EXTERNAL=1 python3 scripts/llama-interactive.py \
      --server runtimes/b12774/llama-b12774/llama-server --model "$model" \
      --output "$out/$n" --threads "$n" --batch-threads "$n" \
      --workload decode --max-tokens 48 --repeats 1 \
      --no-server-warmup --skip-request-warmup
  done
)
```

Use the recorded AC power and Balanced profile for comparison. The guard may stop an arm if host conditions exceed its limits. Completed arms write `metrics.json` under their output directories. The [basic API checks](docs/user-guide.md#reproduce-the-basic-api-checks) also run from public scripts.

Run the guard regression tests on Linux with Python 3.11 or later. The tests simulate hardware observations and need no model:

```sh
python3 -m unittest discover -s tests -v
```

The [report](output/pdf/cpu-inference-lab-report.pdf) includes aggregate results from the original study. The baseline exporter, `scripts/export-baseline.py`, requires the privately archived MLflow SQLite database, model pin and run files. The short-request screen above runs from a public clone with the pinned downloads.

## License

The original implementation is available under the [MIT License](LICENSE). See the [upstream license notices](docs/user-guide.md#upstream-licenses) for llama.cpp and the LiquidAI model.
