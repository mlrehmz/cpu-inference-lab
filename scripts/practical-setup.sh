#!/usr/bin/env bash
# Install or verify the pinned assets using project-local storage.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
root=$PWD
runtime="$root/runtimes/b12774"
archive="$runtime/llama-b12774-bin-ubuntu-x64.tar.gz"
runtime_sha=ab5837cca2317cfb7ecb5f85b550934e7355cd9df74cdde6e106581457034dbb
model_sha=3793e1e6e2266919d6e015287221b41100175a98eddaba92e111aed3b05c93c4
repo=LiquidAI/LFM3-1.7B-GGUF
revision=cd0c74c575b5c416f3011b5b4c298077f26ca8c2
file=LFM3-1.7B-Q4_K_M.gguf
export HF_HOME="$root/models/hf-lab" HF_HUB_DISABLE_IMPLICIT_TOKEN=1 HF_HUB_DISABLE_UPDATE_CHECK=1
export HF_HUB_DISABLE_XET=1
export HF_HUB_CACHE="$HF_HOME/hub" HF_XET_CACHE="$HF_HOME/xet"
unset HF_TOKEN HF_TOKEN_PATH HUGGING_FACE_HUB_TOKEN
model="$HF_HUB_CACHE/models--LiquidAI--LFM3-1.7B-GGUF/snapshots/$revision/$file"
if [[ ! -s "$model" ]]; then
    hf download "$repo" "$file" --revision "$revision" --cache-dir "$HF_HUB_CACHE"
fi
printf '%s  %s\n' "$model_sha" "$model" | sha256sum --check
mkdir -p "$runtime"
if [[ ! -x "$runtime/llama-b12774/llama-server" ]]; then
    if [[ ! -f "$archive" ]]; then
        curl -fLsS --max-time 120 \
          https://github.com/ggml-org/llama.cpp/releases/download/b12774/llama-b12774-bin-ubuntu-x64.tar.gz \
          -o "$archive.part"
        mv -- "$archive.part" "$archive"
    fi
    printf '%s  %s\n' "$runtime_sha" "$archive" | sha256sum --check
    tar --no-same-owner -xzf "$archive" -C "$runtime"
fi
printf '%s  %s\n' \
    2e383eede72501203426da5e447e11eedce0b405dce47a9a9bd9ba2e820645d1 "$runtime/llama-b12774/llama-server" \
    fea77dc6046a9483564676be2f0622c9e58be432a8dc180d371ba3fda030fdec "$runtime/llama-b12774/libggml-cpu-haswell.so" \
    | sha256sum --check
export LD_LIBRARY_PATH="$runtime/llama-b12774"
"$LD_LIBRARY_PATH/llama-server" --version
