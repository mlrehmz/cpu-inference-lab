# Practical CPU inference findings

The deployment choice is the official llama.cpp CPU archive, build b12774, commit `171527522610996f5f0acf12334e185156ca8f44`. The executable reports GNU 11.4.0 and uses the distributed Haswell CPU backend on this laptop. The selected setup uses that archive as shipped and requires no local compilation. See [the pinned build release](https://github.com/ggml-org/llama.cpp/releases/tag/b12774).

The model is `LiquidAI/LFM3-1.7B-GGUF`, revision `cd0c74c575b5c416f3011b5b4c298077f26ca8c2`, file `LFM3-1.7B-Q4_K_M.gguf`, SHA-256 `3793e1e6e2266919d6e015287221b41100175a98eddaba92e111aed3b05c93c4`. The setup script verifies the file and the installed server and CPU backend. [Publisher model card](https://huggingface.co/LiquidAI/LFM3-1.7B-GGUF)

## Short requests

The short screen used AC power, TuneD Balanced, ordinary workstation activity, a 26-token prompt and 48 generated tokens. Each row is one request. Time to first token is client time to first visible text.

| Runtime | Threads | First token | Completion | Decode speed | Peak server RSS |
|---|---:|---:|---:|---:|---:|
| llama.cpp b12774 | 2 | 778 ms | 5.35 s | 10.29 tok/s | 1.83 GiB |
| llama.cpp b12774 | 4 | 551 ms | 3.84 s | 14.27 tok/s | 1.83 GiB |
| llama.cpp b12774 | 8 | 515 ms | 4.59 s | 11.55 tok/s | 1.83 GiB |
| Kinetic 0.1.1 | 4 | 231 ms | 2.84 s | — | 1.11 GiB |

Kinetic’s single matched trial completed about 26% sooner than four-thread llama.cpp. Its response supplied token counts and client latency. A separate decode rate is unavailable. Only llama.cpp has matching basic quality evidence on this host, so it is the retained practical setup. The Kinetic benchmark disabled prompt caching and RAD-1. [Kinetic release](https://github.com/Veloresearch/kinetic/releases/tag/v0.1.1)

## Verification and limits

- The retained model and runtime passed a basic conversation question, an exact-response instruction, JSON generation, and a tool name and argument check at two generation and two batch threads. The tool call was inspected as data.
- The longer prompts reached the guard with batch and micro-batch sizes of 2048/512 and 256/128. Reducing batch threads to two, then reducing both thread counts to two, also reached the guard. The default batch sizes remain in the short-request launch profile.
- The final 4/2 thread check reached 85°C before completing the first of twelve planned repeated requests. No sustained winner was verified. Temperatures in the CSV are sampled peaks and can exceed the cutoff between samples.
- The same-revision CPU-native build used CMake Release with `GGML_NATIVE=ON` and GPU backends disabled. It reached 90 of 191 build steps within its four-minute budget and never produced a loadable comparison binary. QAD-Q4_0 was unmeasured because the isolated download failed to complete or resume in the allotted attempts.

The full allowlisted measurements include paused and failed trials. Completed comparisons use observed token counts. MLflow and detailed local telemetry preserve the run configurations and failures. [Comparison data](../results/processed/practical.csv) · [Basic API quality checks](../results/processed/practical-quality.json)

## Reproduce

From the repository root:

```sh
bash scripts/practical-setup.sh
bash scripts/practical-serve.sh
```

The launch script gives the exact CPU flags. It uses context 4096, a single request slot, 2048/512 batch sizes, zero GPU layers, default F16 KV cache, no prompt caching, and reasoning off. The default is 4/4 generation and batch threads for short requests. The guard retains the 85°C cutoff.

To rerun the quality checks, stop the serving command first:

```sh
model=$(find "$PWD/models/hf-lab/hub" -name LFM3-1.7B-Q4_K_M.gguf -print -quit)
python3 scripts/lab_guard.py -- python3 scripts/verify-practical-quality.py \
  "$PWD/runtimes/b12774/llama-b12774/llama-server" "$model" 2 2 logs/quality-repeat
```

To reproduce the short-request screen, invoke the interactive runner with the corresponding thread count. Use a unique ignored output directory for each arm:

```sh
model=$(find "$PWD/models/hf-lab/hub" -name LFM3-1.7B-Q4_K_M.gguf -print -quit)
for n in 2 4 8; do
  CPU_LAB_CHECK_EXTERNAL=1 python3 scripts/llama-interactive.py \
    --server runtimes/b12774/llama-b12774/llama-server --model "$model" \
    --output "logs/short-$n" --threads "$n" --batch-threads "$n" \
    --workload decode --max-tokens 48 --repeats 1 \
    --no-server-warmup --skip-request-warmup
done
```
