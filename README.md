# CPU Inference Lab

Local chat with LiquidAI LFM3-1.7B on a laptop CPU. On an HP EliteBook with an Intel Core i5-8250U (4 cores, 8 threads, AVX2) and 15.45 GiB usable RAM, the retained four-thread llama.cpp setup finished a matched 26-token prompt and 48-token response in **3.84 s**, with **551 ms** to first visible text.

The lab combined a checksum-pinned installation with guarded inference, resumable experiments and a comparison of latency, memory and thermal behavior. Read the [technical publication](output/pdf/cpu-inference-lab-report.pdf) for the measurements and decisions.

## Quick start

From the repository root, with the Hugging Face CLI already installed:

```sh
bash scripts/practical-setup.sh
bash scripts/install-lfm-command.sh
lfm
```

Type a message and press Enter. Use `/exit` or Ctrl-C to leave. For a system prompt, run `lfm --system-prompt 'Keep answers brief.'`.

## Docker

On Linux x86-64 with AVX2, FMA, F16C and BMI2:

### Pull and run from Docker Hub

Once the image is published, replace `YOUR_DOCKERHUB_NAMESPACE` with the publisher's verified Docker Hub namespace:

```sh
docker pull YOUR_DOCKERHUB_NAMESPACE/cpu-inference-lab:0.1.0
docker run --rm --init -it -v lfm-models:/models \
  YOUR_DOCKERHUB_NAMESPACE/cpu-inference-lab:0.1.0
```

Type a message and press Enter to chat. Use `/exit` or Ctrl-C to leave. To set a system prompt, append `--system-prompt 'Keep answers brief.'` after the image name.

### Build locally

```sh
docker build --platform linux/amd64 -t cpu-inference-lab:0.1.0 .
docker run --rm --init -it -v lfm-models:/models cpu-inference-lab:0.1.0
```

The first launch downloads and verifies the 1,099,627,808-byte model. Later launches reuse the volume. See the [user guide](docs/user-guide.md#docker) for system prompts, offline operation, and removal. For host thermal protection, use native `lfm`.

## Findings and reproducibility

Two and eight generation threads completed the matched request in 5.35 s and 4.59 s. Kinetic completed one trial in 2.84 s. The matched screen had one request per setting, and Kinetic lacked matching quality and sustained validation. The final repeated-request run reached the thermal cutoff before completing its first measurement.

The retained configuration uses llama.cpp b12774, Q4_K_M, four generation and batch threads, a 4096-token context and zero GPU layers. See the [technical findings](docs/practical-findings.md) for artifact pins, methods and limitations, and the [user guide](docs/user-guide.md) for setup, native API use and removal.
