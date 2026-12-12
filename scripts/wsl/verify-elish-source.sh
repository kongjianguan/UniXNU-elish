#!/usr/bin/env bash
set -euo pipefail

root=$(realpath "${1:?WSL root}")
inputs=$(cd -- "$(dirname -- "$0")" && pwd -P)
base=$root/wt-b2-persist
dev=$root/wifi-ajfix/wt
export GIT_OPTIONAL_LOCKS=0
[[ $(git -C "$base" rev-parse HEAD) == c581af28b1be8bb5b2e68ddf3bfb6106c57c1058 ]]
status=$(git -C "$base" status --porcelain)
[[ -z $status ]] || { printf 'Baseline modified
%s
' "$status" >&2; exit 1; }
files=(drivers/ElishUfs/ElishUfs.cpp package/T970Adsp.cpp patches/xnu/elish-launchd-policy.patch patches/xnu/elish-bluetooth-launchd.patch patches/xnu/series)
work=$(mktemp -d "$root/build/hil-pack/source.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
(
    cd "$base"
    cp --parents -- "${files[@]}" "$work/"
)
cd "$work"
git apply --whitespace=nowarn "$inputs/elish-c581af2.patch"
git apply --whitespace=nowarn "$inputs/elish-sensor-policy.patch"
git apply "$inputs/elish-ufs-input.patch"
git apply --include=drivers/ElishUfs/ElishUfs.cpp "$inputs/elish-display-pace.patch"
git apply --whitespace=nowarn "$inputs/t970-memory-outside-pages.patch"
printf '%s\n' early-watchdog.patch >>patches/xnu/series
for file in "${files[@]}" patches/xnu/t970-memory-outside-pages.patch; do
    [[ ! -L "$dev/$file" && ! "$dev/$file" -ef "$base/$file" ]]
    cmp "$file" "$dev/$file"
    sha256sum "$file"
done
