# CPU Inference Lab

**How far can a small language model go on a laptop CPU, and where do latency, memory use and heat set the practical limit?**

This project investigated local inference on an HP EliteBook 850 G5 with an Intel Core i5-8250U (4 cores / 8 threads, AVX2), 15.45 GiB usable RAM and Fedora Linux 45. The delivered setup runs LiquidAI's 1.7B parameter LFM3 model with a pinned CPU build of llama.cpp and a thermal resource guard.

**Contents:** [Results](#verified-result) · [Quick start](#start-using-it) · [Engineering work](#engineering-contribution) · [Configuration](#selected-configuration) · [Reproduction](#reproduction-and-maintenance) · [Limits](#limitations)

## Verified result

On one matched 26-token prompt and 48-token completion, llama.cpp b12774 at four threads returned the response in **3.84 s** (14.27 decode tokens/s; 551 ms to first visible token). The two-thread and eight-thread trials took 5.35 s and 4.59 s. Each was a single request, so this is a useful short-request screen, not a statistically strong estimate.

Kinetic 0.1.1 completed the same token budget in 2.84 s in one trial and used less peak server RSS, but it has no matching quality or sustained-performance validation. Several longer guarded checks reached the 85°C cutoff before completion. The project therefore retains llama.cpp as the best verified practical setup; sustained superiority has not been established.

## Start using it

```sh
bash scripts/practical-setup.sh
bash scripts/install-lfm-command.sh
lfm
```

`lfm` starts the pinned native CLI from any working directory under the guard. No shell configuration is edited. To serve a loopback API instead, run `bash scripts/practical-serve.sh` and use the OpenAI-compatible endpoint at `http://127.0.0.1:8080/v1/chat/completions`.

## Terminal demo

The screenshot below shows an interactive local chat, the available terminal commands, and the model response. The displayed token rates are from that session and are illustrative, not benchmark results.


## Explore the work

- [Print-ready report (PDF)](output/pdf/cpu-inference-lab-report.pdf)
- [User guide](docs/user-guide.md)
- [Technical findings and measurement limits](docs/practical-findings.md)

## Engineering contribution

The work combines pinned model and runtime delivery, CPU thread scaling, synthetic and interactive latency measurements, a local MLflow experiment record, memory and thermal guardrails, and a reproducible install and launch path. It also documents where the first methodology was wrong: a competing HelpCat training workload confounded early results, transient system-wide zram activity was initially treated too strictly, and quiet-system assumptions did not represent normal workstation use.

## Selected configuration

| Component | Selection |
|---|---|
| Model | LiquidAI LFM3-1.7B, GGUF Q4_K_M |
| Model revision | `cd0c74c575b5c416f3011b5b4c298077f26ca8c2` |
| Runtime | Official llama.cpp b12774, commit `171527522610996f5f0acf12334e185156ca8f44` |
| CPU backend | Distributed Haswell backend; zero GPU layers |
| Short-request threads | 4 generation / 4 batch |
| Context and batches | 4096 context, batch 2048, micro-batch 512 |
| Guard | Stops at 85°C; waits for thermal recovery before protected work |

The longer workload did not complete under this guard. Use the report for the full evidence, configuration, decision rationale and limitations.

## Reproduction and maintenance

Setup downloads only the pinned model file into the project-local Hugging Face cache and verifies model and runtime checksums. It reuses the installed `hf` CLI. The personal Hugging Face cache is not used. The server binds to loopback by default. The user guide covers the API request, thread overrides, troubleshooting, launcher removal and complete asset uninstall.

The Git repository contains the operating product and its documentation. Raw run telemetry, MLflow's database and artifacts, report source, resource registry and collaboration notes stay in the ignored local `vault/` archive.

## Limitations

- The 2/4/8-thread short-request comparison has one request per setting.
- Kinetic has one successful matched trial, no separate decode-rate measurement and no matching quality check.
- Functional quality checks passed at 2/2 threads; they were not repeated at the retained 4/4 launch setting.
- The final repeated-request run hit the thermal cutoff before its first planned measurement. Sustained throughput and a globally optimal runtime are unknown.
- Native compilation and the QAD-Q4_0 download did not finish within their bounded attempts.

The conclusion is deliberately narrow: this is a verified, usable short-request configuration for one AVX2 laptop, not a universal CPU inference ranking.
