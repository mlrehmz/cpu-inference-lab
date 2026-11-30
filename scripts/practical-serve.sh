#!/usr/bin/env bash
# Run the pinned CPU server on loopback under the lab guard.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
bin="$PWD/runtimes/b12774/llama-b12774"
model="$PWD/models/hf-lab/hub/models--LiquidAI--LFM3-1.7B-GGUF/snapshots/cd0c74c575b5c416f3011b5b4c298077f26ca8c2/LFM3-1.7B-Q4_K_M.gguf"
[[ -x "$bin/llama-server" && -s "$model" ]] || {
    printf '%s\n' 'Run bash scripts/practical-setup.sh first.' >&2
    exit 1
}
export LD_LIBRARY_PATH="$bin"
exec python3 scripts/lab_guard.py -- "$bin/llama-server" -m "$model" -ngl 0 \
    -t "${THREADS:-4}" -tb "${BATCH_THREADS:-${THREADS:-4}}" -c 4096 -np 1 -b 2048 -ub 512 \
    --no-warmup --no-webui --no-cache-prompt --reasoning off \
    --host 127.0.0.1 --port "${PORT:-8080}"
