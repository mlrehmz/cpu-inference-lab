# Practical findings

## Decision

The retained setup is the official llama.cpp CPU archive b12774 with LiquidAI LFM3-1.7B Q4_K_M, using four generation and four batch threads for short requests. It is the best verified practical choice in this study because it has a pinned, checksum-verified installation, matching thread-screen measurements, basic functional checks and a guarded local launcher. The measurements do not establish a globally optimal runtime or sustained-performance winner.

## Short-request screen

The matched request used a 26-token prompt and 48 generated tokens on AC power with ordinary workstation activity. Each setting was run once. TTFT is client time to first visible text; completion time is end-to-end.

| Runtime | Generation / batch threads | TTFT | Completion | Decode | Peak server RSS |
|---|---:|---:|---:|---:|---:|
| llama.cpp b12774 | 2 / 2 | 778 ms | 5.35 s | 10.29 tok/s | 1.83 GiB |
| llama.cpp b12774 | 4 / 4 | 551 ms | 3.84 s | 14.27 tok/s | 1.83 GiB |
| llama.cpp b12774 | 8 / 8 | 515 ms | 4.59 s | 11.55 tok/s | 1.83 GiB |
| Kinetic 0.1.1 | 4 | 231 ms | 2.84 s | Not available | 1.11 GiB |

Four threads gave the best observed llama.cpp completion time. Eight generation and eight batch threads showed the lowest TTFT by 36 ms relative to four and four, but completed more slowly. The two thread pools changed together, so their individual effects were not isolated. The small TTFT difference is based on single runs and should not be treated as a reliable ranking.

Kinetic's single successful run finished about 26% sooner than the four-thread llama.cpp run and reported lower peak server RSS. A preceding Kinetic attempt failed before measurement. The successful run has no separate decode-rate result, repeated trial or matching quality checks. The evidence is promising but too limited to select Kinetic as the operational runtime.

## Synthetic baseline

The initial four-thread llama.cpp synthetic benchmark measured 512-token prefill at a 35.52 tok/s median (30.89-46.29 range) and 128-token decode at a 15.58 tok/s median (13.14-15.60 range), over three samples each. These isolated token-generation measurements are not equivalent to interactive request latency. The wide prefill spread motivated investigation rather than an assumption that thread count alone explained performance.

## Thermal and resource behavior

The host is an HP EliteBook 850 G5 with an Intel Core i5-8250U (4 cores / 8 threads, AVX2), 15.45 GiB usable RAM and Fedora Linux 45. Early measurements overlapped with a local training process using about 196% CPU; those results were treated as confounded and excluded from controlled comparisons. Later runs allowed ordinary workstation use and recorded external CPU activity as context.

During thermal investigation, TuneD changed from throughput-performance to Balanced outside the lab. The change was recorded; the scripts were adapted to detect and measure the active profile in place. No lab-controlled power-profile, Intel P-state, turbo or frequency settings were retained or changed. Observed profiles and requested CPU settings do not prove actual core residency or package power.

Longer prefill attempts reached the 85°C stop condition at batch/micro-batch 2048/512 and 256/128, including reduced thread settings. The final four-thread repeated-request run reached 85°C before its first planned measurement completed. Sampled readings later in some runs exceeded 85°C, which reflects the sampling interval and thermal response; the guard was not raised. The CPU's published Tjunction limit is not a target operating temperature.

An early guard reacted to brief system-wide zram counter changes during model loading. Those counters could not attribute traffic to the inference process. The guard was refined to measure swap traffic over a rolling three-second window while retaining the temperature, hardware-throttle and available-RAM cutoffs. Its current policy stops at 85°C, a newly observed hardware throttle event, less than 3 GiB available RAM, or at least 8 MiB/s swap traffic over the window. It waits for 15 seconds below 72°C before guarded work. Ordinary background CPU activity is recorded when requested and is not itself a stop condition.

The thermal evidence establishes that these longer attempts were not sustainable under the measured conditions. It does not establish a physical cooling fault or its cause.

## Functional checks

At two generation and two batch threads, the selected llama.cpp model passed four bounded API checks: a basic conversation response, exact instruction response, JSON object generation and a tool name/argument check. These validate basic operation only. They do not establish broad reasoning or application quality, and the checks were not repeated at the retained four-thread launch setting.

## Pinned setup

- Model: `LiquidAI/LFM3-1.7B-GGUF`, revision `cd0c74c575b5c416f3011b5b4c298077f26ca8c2`.
- File: `LFM3-1.7B-Q4_K_M.gguf`, SHA-256 `3793e1e6e2266919d6e015287221b41100175a98eddaba92e111aed3b05c93c4`.
- Runtime: official llama.cpp b12774, commit `171527522610996f5f0acf12334e185156ca8f44`; distributed Haswell CPU backend, archive SHA-256 `ab5837cca2317cfb7ecb5f85b550934e7355cd9df74cdde6e106581457034dbb`.
- Launch: 4 generation threads, 4 batch threads, context 4096, batch 2048, micro-batch 512, one server slot, zero GPU layers, default F16 KV cache, prompt reuse off and reasoning off.

Setup verifies the pinned model and runtime artifacts and uses the installed Hugging Face CLI with project-isolated storage. The server binds to `127.0.0.1`. See the [user guide](user-guide.md) for installation, interactive use, API access, guard behavior and removal.

## Incomplete comparisons

The CPU-native build reached 90 of 191 Ninja steps within its four-minute limit and produced no comparison binary. The QAD-Q4_0 download did not complete within its bounded attempts. Neither supports a performance conclusion. These candidates were discarded from the operational installation; their logs remain in the private experiment archive.

## Evidence and reproducibility

The study recorded its experiment configurations, outcomes and artifacts in a local MLflow tracking store. Raw measurements, guard traces, MLflow's database and artifacts, resource registry, system-change ledger and report source remain in the ignored local research archive. The PDF summarizes selected aggregate observations and keeps single-trial and incomplete results labeled.

### References

- [llama.cpp b12774 release](https://github.com/ggml-org/llama.cpp/releases/tag/b12774)
- [LiquidAI LFM3-1.7B GGUF model](https://huggingface.co/LiquidAI/LFM3-1.7B-GGUF)
- [Kinetic 0.1.1 release](https://github.com/Veloresearch/kinetic/releases/tag/v0.1.1)
