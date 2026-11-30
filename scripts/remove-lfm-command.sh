#!/usr/bin/env bash
# Remove only the launcher symlink installed by this repository.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
target="${HOME:?}/.local/bin/lfm"
source="$root/scripts/lfm"

if [[ ! -L "$target" ]]; then
    printf 'No repository launcher symlink at %s\n' "$target"
    exit 0
fi
if [[ "$(readlink -f -- "$target")" != "$source" ]]; then
    printf 'Refusing to remove unrelated command: %s\n' "$target" >&2
    exit 1
fi
rm -- "$target"
printf 'Removed %s\n' "$target"
