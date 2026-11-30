# User guide

This guide installs and runs the pinned LFM3-1.7B CPU setup on the laptop used by this project.

**Native inference uses the tested host's thermal and memory guard. Docker uses a lock per model volume and runs without the host guard.**

## Supported host and prerequisites

- Fedora Linux x86-64 on the tested Intel Core i5-8250U laptop, with Linux `coretemp`, CPU-frequency and thermal-throttle counters available.
- Bash, Python 3, `curl`, `tar`, `sha256sum`, `readlink`, and the existing Hugging Face CLI (`hf`). The project uses the installed CLI and does not install another copy.
- About 1.1 GB for the model and 60 MB for the pinned llama.cpp CPU bundle, plus working memory for inference.

The thermal guard is intentionally tied to this tested CPU and its sensors. On a different host, the guarded launcher refuses to run until that policy has been reviewed for the new hardware.

## Install the model and runtime

From the cloned repository:

```sh
bash scripts/practical-setup.sh
```

This downloads only `LFM3-1.7B-Q4_K_M.gguf` from the pinned LiquidAI revision, stores it under the repository's isolated `models/hf-lab` directory, verifies its SHA-256, then downloads/verifies the official llama.cpp b12774 archive if needed. It does not use or clean the personal Hugging Face cache. Existing authenticated CLI state is preserved; the model is public.

## Interactive terminal use

Install the `lfm` command:

```sh
bash scripts/install-lfm-command.sh
```

The installer places a symlink at `~/.local/bin/lfm` and does not edit shell startup files. Run it directly or add `~/.local/bin` to `PATH` to invoke `lfm` by name.

```sh
"$HOME/.local/bin/lfm"
```

Type a message, press Enter, and continue the conversation. Press Ctrl-C to exit. The launcher uses native `llama-cli` conversation input under the resource guard. It works independently of the current directory. Defaults are four generation threads, four batch threads, context 4096, batch 2048, micro-batch 512, CPU-only inference and reasoning off.

To set a system prompt, pass `--system-prompt`:

```sh
"$HOME/.local/bin/lfm" --system-prompt 'Keep answers brief.'
```

To use the two-thread configuration from the basic quality checks:

```sh
THREADS=2 BATCH_THREADS=2 "$HOME/.local/bin/lfm"
```

## Local inference server

Run the server in one terminal:

```sh
bash scripts/practical-serve.sh
```

It listens on `127.0.0.1:8080` and serves an OpenAI-compatible chat endpoint. In a second terminal, send a request:

```sh
curl http://127.0.0.1:8080/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Explain CPU cache in one sentence."}],"max_tokens":64,"temperature":0}'
```

Stop the server with Ctrl-C. The endpoint is loopback-only by default. To select another local port, use `PORT=8081 bash scripts/practical-serve.sh`. To change both thread counts, set `THREADS` and `BATCH_THREADS` before launching.

## Resource guard

Interactive and server inference run at reduced process priority under a single project lock. The guard records sensor and memory observations in the ignored `logs/resource-guard.jsonl` file. It allows ordinary workstation CPU activity.

New guard records omit command arguments and conversation contents. Older records may contain system prompts passed on the command line. Command-line prompts can also appear in shell history and local process listings.

It stops a guarded workload when sampled temperature reaches 85°C, a hardware thermal-throttle counter increases, available RAM falls below 3 GiB, or system swap traffic stays at or above 8 MiB/s across its three-second window. A new guarded workload waits for 15 seconds below 72°C. Do not override or weaken these limits. Ctrl-C stops the active CLI or server; the guard also handles process cleanup.

## Troubleshooting

- **`Run bash scripts/practical-setup.sh first.`** Run setup from the repository clone and check that both pinned assets exist.
- **Checksum failure.** Keep the failing file for diagnosis, remove only that project-local incomplete artifact, and rerun setup. Do not clear your personal Hugging Face cache.
- **Guard says temperature has not recovered.** Let the laptop cool, then retry. The guard will start only after its recovery window.
- **Guard reports another active lab command.** Stop the earlier `lfm` or server process before starting another one; inference is serialized.
- **Port already in use.** Choose a different `PORT`, for example `PORT=8081 bash scripts/practical-serve.sh`.
- **Model too slow on battery.** The power profile and current operating conditions can affect latency. The published short-request values were measured on AC; they are not a performance guarantee.
- **Host sensors are unsupported.** The guarded launcher is pinned to the i5-8250U and refuses unsupported sensors rather than inferring safety.

## Remove the command or the full inference setup

Remove only the `lfm` symlink:

```sh
bash scripts/remove-lfm-command.sh
```

To remove the selected model from the project-isolated Hugging Face cache, the extracted runtime and its downloaded archive, run:

```sh
bash scripts/practical-uninstall.sh
```

The uninstaller checks that the project cache contains exactly the selected revision, previews the native Hugging Face removal, and asks you to type `remove`. To preview without deleting anything, run `bash scripts/practical-uninstall.sh --dry-run`. It leaves the personal Hugging Face cache, Git checkout, MLflow database and artifacts, raw experiment records and private vault untouched. Run `bash scripts/practical-setup.sh` again to reinstall.

## Reproduce the basic API checks

Stop any running `lfm` or server command, then run the bounded four-check script under the same guard:

```sh
model="$PWD/models/hf-lab/hub/models--LiquidAI--LFM3-1.7B-GGUF/snapshots/cd0c74c575b5c416f3011b5b4c298077f26ca8c2/LFM3-1.7B-Q4_K_M.gguf"
python3 scripts/lab_guard.py -- python3 scripts/verify-practical-quality.py \
  "$PWD/runtimes/b12774/llama-b12774/llama-server" "$model" 2 2 logs/quality-repeat
```

The script records only local output under ignored `logs/`; it does not make a broad quality claim. The original checks passed at two threads. The user guide's selected four-thread profile was not rechecked with the quality suite.

## Docker

Use the published image on Linux x86-64 with AVX2, FMA, F16C and BMI2:

```sh
docker pull haaamzaaah/cpu-inference-lab:0.1.0
docker run --rm --init -it -v lfm-models:/models haaamzaaah/cpu-inference-lab:0.1.0
```

To build and run the image from the repository checkout:

```sh
docker build --platform linux/amd64 -t cpu-inference-lab:0.1.0 .
docker run --rm --init -it -v lfm-models:/models cpu-inference-lab:0.1.0
```

The first launch downloads the pinned Q4_K_M GGUF directly from Hugging Face without authentication and verifies SHA-256 before moving it into place. The dedicated Docker volume is mounted at `/models`. Use one model volume for this workstation and avoid running native inference at the same time. The container runs as UID/GID 10001 with reduced process priority.

```sh
docker run --rm haaamzaaah/cpu-inference-lab:0.1.0 --help
docker run --rm --init -it --network none -v lfm-models:/models \
  -e THREADS=4 haaamzaaah/cpu-inference-lab:0.1.0 --system-prompt 'Keep answers brief.'
```

Use the offline command after the initial download. Type a message and press Enter for streamed replies. Exit with `/exit` or Ctrl-C. `THREADS` sets both thread counts. The model takes about 1.1 GB on disk. Use the native installation if you want to keep only one local model copy.

Remove the container image and its dedicated model cache when you no longer need them:

```sh
docker image rm haaamzaaah/cpu-inference-lab:0.1.0
docker volume rm lfm-models
```

For a local build, use `docker image rm cpu-inference-lab:0.1.0`.

## Upstream licenses

The image packages the [MIT-licensed llama.cpp runtime](https://raw.githubusercontent.com/ggml-org/llama.cpp/b12774/LICENSE). The model is downloaded separately under the [LFM Open License v1.0](https://huggingface.co/LiquidAI/LFM3-1.7B-GGUF/blob/cd0c74c575b5c416f3011b5b4c298077f26ca8c2/LICENSE), which includes commercial use conditions.
