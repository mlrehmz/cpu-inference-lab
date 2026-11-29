# CPU Inference Lab

![Linux](https://img.shields.io/badge/platform-Linux-blue) ![CPU inference](https://img.shields.io/badge/inference-CPU-blue) ![AVX2](https://img.shields.io/badge/ISA-AVX2-blue) ![Experimental](https://img.shields.io/badge/status-experimental-orange)

How much decoding throughput can a commodity laptop CPU sustain after it warms up, and how do thread count, context length and quantization affect latency, memory use and output quality?

The initial target is an HP EliteBook 850 G5 with an Intel Core i5-8250U (4 cores, 8 threads, AVX2), 15.45 GiB usable RAM and Fedora Linux 45. The planned first workload is LFM3-1.7B on CPU with llama.cpp. Hardware details describe the intended test machine. Model availability, artifact identity and runtime compatibility still need verification.

## Reproduce the foundation

Use Linux, Python 3.11+ and GNU Make. From the repository root run:

```sh
make setup
make check
make analyze
make report
```

Setup records basic environment metadata in local logs. Check runs syntax, indentation, schema and unit checks. Analysis reads curated JSONL and atomically replaces the aggregate. Report reads the same raw inputs and renders an SVG summary when measurements exist. Each command can be retried independently. The optional justfile forwards the same recipe names to Make. The default target runs cheap checks. All stages run in the foreground and exit.

## Measurements

Use fixed prompts and generation settings, separate warmups from measured repeats and record the exact model and runtime build. Compare prefill and decode tokens/s, time to first token, peak resident memory, quality and thermal behavior over elapsed time. See the [experiment protocol](docs/methodology.md).

## Results and limitations

**Results pending.** The explicit `make benchmark` command currently checks readiness. Runtime execution, timed sampling, quality scoring and hardware-specific collectors belong to the next phase. Laptop cooling, power policy and workload shape limit how far results can generalize.
