#!/usr/bin/env bash
set -euo pipefail

root=$(realpath "${1:?WSL root}")
inputs=$(cd -- "$(dirname -- "$0")" && pwd -P)
base=$root/wt-b2-persist
dev=$root/wifi-ajfix/wt
export GIT_OPTIONAL_LOCKS=0
[[ $(git -C "$base" rev-parse HEAD) == c581af28b1be8bb5b2e68ddf3bfb6106c57c1058 ]]
status=$(git -C "$base" status --porcelain)
[[ -z $status ]] || { printf 'Baseline modified\n%s\n' "$status" >&2; exit 1; }
tracked=(board.toml configs/elish-v2_defconfig release-recipe.toml drivers hal package scripts patches)
extra=(build/elish_debug_device.inc build/prepare-kernel-offline.py build/gop/b14/GopFramebuffer/NativeLegacyDisplay.cpp)
work=$(mktemp -d "$root/build/hil-pack/source.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
cd "$work"
git -C "$base" archive HEAD -- "${tracked[@]}" | tar -xf -
(cd "$base" && cp --parents -- "${extra[@]}" "$work")
git apply --whitespace=nowarn "$inputs/elish-c581af2.patch"
p1=$inputs/wifi-ajfix-p1-all-v3.patch
# 归档补丁的前五行删除原工作树的 .git 文件。
[[ $(sha256sum <"$p1") == '12829720eb29766c56fb0b7e93da4295f1efdd778a50d2a4be0b98d0b66c84a3  -' ]]
tail -n +6 "$p1" | patch -s -p1 --batch --fuzz=0 --forward
git apply --whitespace=nowarn "$inputs/elish-venus.patch"
git apply "$inputs/elish-p1-inputs.patch" "$inputs/elish-audio-hal.patch"
git apply --reverse --check "$inputs"/{elish-ufs-input,elish-sensor-policy,t970-memory-outside-pages}.patch
git apply "$inputs/elish-display-pace.patch"
cp "$inputs/early-watchdog.patch" patches/xnu/early-watchdog.patch
printf '%s\n' early-watchdog.patch >>patches/xnu/series
for file in "${tracked[@]}"; do
    diff -qr --no-dereference --exclude='._*' --exclude='*.orig' --exclude=__pycache__ --exclude=probe-test "$file" "$dev/$file"
done
for file in "${extra[@]}" build/gop/b14/GopFramebuffer/LegacyFramePacing.h; do
    [[ ! -L "$dev/$file" ]]
    cmp "$file" "$dev/$file"
done
for file in drivers/ElishUfs/ElishUfs.cpp package/T970Adsp.cpp patches/xnu/{elish-launchd-policy.patch,elish-bluetooth-launchd.patch,series}; do
    [[ ! -L "$dev/$file" && ! "$dev/$file" -ef "$base/$file" ]]
done
find "${tracked[@]}" build -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum
