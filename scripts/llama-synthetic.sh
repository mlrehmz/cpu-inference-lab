#!/usr/bin/env bash
# Usage: bash scripts/llama-synthetic.sh /path/to/llama-bench /path/to/model.gguf
set -euo pipefail
bench=$(realpath -- "${1:?llama-bench path required}")
model=$(realpath -- "${2:?model path required}")
export LD_LIBRARY_PATH="$(dirname -- "$bench")"
exec "$bench" -m "$model" -ngl 0 -t 4 -p 512 -n 128 -r 3 -o json
