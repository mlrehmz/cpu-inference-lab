#!/usr/bin/env bash
# Install the local `lfm` command without changing shell configuration.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
target="${HOME:?}/.local/bin/lfm"
source="$root/scripts/lfm"

mkdir -p -- "${target%/*}"
if [[ -e "$target" || -L "$target" ]]; then
    if [[ -L "$target" && "$(readlink -f -- "$target")" == "$source" ]]; then
        printf 'Already installed: %s\n' "$target"
        exit 0
    fi
    printf 'Refusing to replace existing command: %s\n' "$target" >&2
    exit 1
fi

ln -s -- "$source" "$target"
printf 'Installed %s -> %s\n' "$target" "$source"
case ":$PATH:" in
    *":${target%/*}:"*) printf '%s\n' 'The command is on PATH in new shells.' ;;
    *) printf 'Add %s to PATH in your shell configuration to use `lfm` directly.\n' "${target%/*}" ;;
esac
