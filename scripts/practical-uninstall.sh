#!/usr/bin/env bash
# Remove only this project's selected model and pinned llama.cpp bundle.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cache="$root/models/hf-lab/hub"
runtime="$root/runtimes/b12774/llama-b12774"
archive="$root/runtimes/b12774/llama-b12774-bin-ubuntu-x64.tar.gz"
revision='cd0c74c575b5c416f3011b5b4c298077f26ca8c2'
mode="${1:-prompt}"

case "$mode" in
    prompt|--dry-run|--yes) ;;
    *) printf 'Usage: %s [--dry-run|--yes]\n' "$0" >&2; exit 2 ;;
esac

[[ ! -L "$cache" && ! -L "$runtime" && ! -L "$archive" ]] || {
    printf '%s\n' 'Refusing to operate on a symlinked project asset path.' >&2
    exit 1
}
[[ "$(realpath -m -- "$cache")" == "$root/models/hf-lab/hub" ]] || exit 1
[[ "$(realpath -m -- "$runtime")" == "$root/runtimes/b12774/llama-b12774" ]] || exit 1
[[ ! -e "$archive" || -f "$archive" ]] || {
    printf '%s\n' 'The pinned runtime archive path is not a regular file.' >&2
    exit 1
}

has_model="$(python3 - "$cache" "$revision" <<'PY'
import json
import subprocess
import sys

cache, expected = sys.argv[1:]
items = json.loads(subprocess.check_output(
    ["hf", "cache", "ls", "--revisions", "--cache-dir", cache, "--format", "json"],
    text=True,
))
if not items:
    print("absent")
elif len(items) == 1 and items[0].get("revision") == expected:
    print("present")
else:
    raise SystemExit("Refusing uninstall: project cache does not contain exactly the selected revision.")
PY
)"

printf '%s\n' 'This removes the selected model revision from the project-isolated HF cache and the b12774 runtime bundle.'
printf 'It preserves the HF personal cache, MLflow evidence, logs, and repository files.\n\n'
if [[ "$has_model" == present ]]; then
    hf cache rm "$revision" --cache-dir "$cache" --dry-run
else
    printf '%s\n' 'Selected model revision is already absent.'
fi
printf '\nRuntime path: %s\nRuntime archive: %s\n' "$runtime" "$archive"
if [[ "$mode" == --dry-run ]]; then
    exit 0
fi
if [[ "$mode" == prompt ]]; then
    read -r -p 'Type remove to continue: ' answer
    [[ "$answer" == remove ]] || { printf '%s\n' 'Cancelled.'; exit 1; }
fi

if [[ "$has_model" == present ]]; then
    hf cache rm "$revision" --cache-dir "$cache" --yes
fi
rm -f -- "$archive"
rm -rf --one-file-system -- "$runtime"
bash "$root/scripts/remove-lfm-command.sh"
printf '%s\n' 'Selected inference assets removed. Project evidence and personal HF cache were left untouched.'
