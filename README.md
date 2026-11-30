# CPU Inference Lab

![Linux](https://img.shields.io/badge/platform-Linux-blue) ![CPU inference](https://img.shields.io/badge/inference-CPU-blue) ![AVX2](https://img.shields.io/badge/ISA-AVX2-blue) ![Experimental](https://img.shields.io/badge/status-experimental-orange)

This lab measures the latency, throughput and thermal limits of small language models on commodity CPUs. Initial hardware was an HP EliteBook 850 G5 with an Intel Core i5-8250U (4 cores, 8 threads, AVX2), 15.45 GiB usable RAM and Fedora Linux 45.

## Practical result

Retain **official llama.cpp b12774 with LiquidAI LFM3-1.7B Q4_K_M** for short CPU requests on this laptop. Four llama.cpp threads finished the matched short request in **3.84 s** at **14.27 decode tokens/s**, ahead of two and eight threads. Kinetic 0.1.1 completed that same token budget in **2.84 s** in a single run. The retained llama.cpp model passed four basic API quality checks at two threads.

The long-prompt experiments and the final repeated-request check reached the **85°C** guard. Sustainable performance for this workload remains unverified.

## Set up and run

Use Linux x86-64, Bash, Python 3.11+, curl, tar, sha256sum and the Hugging Face CLI. The guard checks for the i5-8250U and its Linux thermal sensors.

```sh
bash scripts/practical-setup.sh
bash scripts/practical-serve.sh
```

The default server binds to `127.0.0.1:8080`, uses four generation and four batch threads, and runs with the lab’s thermal and memory safeguards. Use `THREADS=2 BATCH_THREADS=2 bash scripts/practical-serve.sh` to reproduce the thread settings of the quality checks.

- [Technical findings and reproduction details](docs/practical-findings.md)
- [Measurements](results/processed/practical.csv)
- [Thread comparison](results/figures/practical-threads.svg)
- [Runtime latency comparison](results/figures/practical-runtime.svg)
