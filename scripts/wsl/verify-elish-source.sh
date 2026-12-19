#!/usr/bin/env bash
set -euo pipefail

root=$(realpath "${1:?WSL root}")
inputs=$(cd -- "$(dirname -- "$0")" && pwd -P)
exec 9<"$root"
flock -n 9
python3 -B "$inputs/elish_disk.py" --wsl-check "$root" >&2
export TMPDIR="$root/build/hil-pack"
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
git apply "$inputs/elish-display-sync.patch"
cp "$inputs/early-watchdog.patch" patches/xnu/early-watchdog.patch
printf '%s\n' early-watchdog.patch >>patches/xnu/series
gop=build/gop/b14/GopFramebuffer
extra+=("$gop/LegacyFramePacing.h")
verify_tree() {
for file in "${tracked[@]}"; do
    diff -qr --no-dereference --exclude='._*' --exclude='*.orig' --exclude=__pycache__ --exclude=probe-test "$file" "$dev/$file"
done
for file in "${extra[@]}"; do
    [[ ! -L "$dev/$file" ]]
    cmp "$file" "$dev/$file"
done
}
mode=${2:---verify}
[[ $mode == --verify || $mode == --install ]]
replaced=(patches/xnu/series package/{CpuFreqProbe,GpuProbe}.cpp drivers/Adreno650/NativeAdreno{Publish,Ring,Submit,UserClient,Vm}.cpp
          drivers/Adreno650/NativeAdrenoMemory.{cpp,h}
          drivers/ElishUfs/ElishUfs.cpp drivers/ShengHidInput/NativeHidInput.cpp
          drivers/NovatekNT36523/{TouchState.cpp,NovatekNT36523.cpp,NovatekNT36523.h} package/T970Audio.cpp
          "$gop/NativeLegacyDisplay.cpp" build/prepare-kernel-offline.py)
added=(package/{ElishPerformance.h,PerformanceCPU.inc,PerformanceGPU.inc}
       drivers/Adreno650/{ElishPerformance.h,PerformanceDriver.inc}
       "$gop"/{ElishPerformance.h,PerformanceDisplay.inc})
stamp="$root/build/hil-pack/performance-inputs.sha256"
if [[ $mode == --install ]]; then
    if [[ -f "$stamp" ]]; then
        (cd "$dev" && sha256sum --quiet -c "$stamp")
        for file in "${replaced[@]}"; do
            if ! cut -c 67- "$stamp" | grep -Fx -- "$file" >/dev/null; then
                cmp "$file" "$dev/$file"
            fi
        done
    else
        verify_tree
        for file in "${added[@]}"; do
            [[ ! -e "$dev/$file" && ! -L "$dev/$file" ]]
        done
    fi
fi
git apply --check "$inputs/elish-performance.patch"
git apply "$inputs/elish-performance.patch"
git apply "$inputs/elish-gpu-budget.patch"
git apply "$inputs/elish-gpu-application.patch"
r45="$inputs/elish-ufs-r45-watchdog.patch"
ufs=drivers/ElishUfs/ElishUfs.cpp
printf '%s  %s\n' 6bb831b742c8404fb279633b3085efe18c5ea909929041fb43215f937f303401 "$r45" \
    75228990edafdadef301d94e33137ebad8ecd64f67f2f68982def31c295ec431 "$ufs" | sha256sum -c --quiet
git apply --check --whitespace=error "$r45"
git apply --whitespace=error "$r45"
printf '%s  %s\n' 2f091e18c1b45baa38508635f4a3ddb95fe55a3e7401aa5624fbc0ed8556d4f1 "$ufs" | sha256sum -c --quiet
install -m 0644 "$inputs/elish-managed-ram.patch" patches/xnu/elish-managed-ram.patch
printf '%s\n' elish-managed-ram.patch >>patches/xnu/series
install -m 0644 "$inputs/elish-appsync.patch" patches/xnu/elish-appsync.patch
printf '%s\n' elish-appsync.patch >>patches/xnu/series
install -m 0644 "$inputs/elish-encode-prime.patch" patches/xnu/elish-encode-prime.patch
printf '%s\n' elish-encode-prime.patch >>patches/xnu/series
for file in "${added[@]}"; do
    install -m 0644 "$inputs/performance/${file##*/}" "$file"
done
added+=(patches/xnu/elish-managed-ram.patch patches/xnu/elish-appsync.patch patches/xnu/elish-encode-prime.patch)
if [[ $mode == --install && -e $dev/patches/xnu/elish-managed-ram.patch ]] &&
   ! grep -Fq '  patches/xnu/elish-managed-ram.patch' "$stamp"; then
    cmp patches/xnu/elish-managed-ram.patch "$dev/patches/xnu/elish-managed-ram.patch"
fi
if [[ $mode == --install && -e $dev/patches/xnu/elish-appsync.patch ]] &&
   ! grep -Fq '  patches/xnu/elish-appsync.patch' "$stamp"; then
    cmp patches/xnu/elish-appsync.patch "$dev/patches/xnu/elish-appsync.patch"
fi
if [[ $mode == --install && -e $dev/patches/xnu/elish-encode-prime.patch ]] &&
   ! grep -Fq '  patches/xnu/elish-encode-prime.patch' "$stamp"; then
    cmp patches/xnu/elish-encode-prime.patch "$dev/patches/xnu/elish-encode-prime.patch"
fi
extra+=("$gop"/{ElishPerformance.h,PerformanceDisplay.inc})
if [[ $mode == --install ]]; then
    for file in "${replaced[@]}" "${added[@]}"; do
        dest="$dev/$file"
        [[ ! -L "$dest" && $(realpath -m "$dest") == "$dest" ]]
        if cmp -s "$file" "$dest"; then continue; fi
        fresh=$(mktemp "$dest.XXXXXXXX")
        install -m 0644 "$file" "$fresh"
        mv -T "$fresh" "$dest"
    done
    sha256sum "${replaced[@]}" "${added[@]}" >"$work/verified"
    mv "$work/verified" "$stamp"
fi
verify_tree
for file in "${replaced[@]}" "${added[@]}"; do
    [[ -f "$dev/$file" && ! -L "$dev/$file" && ! "$dev/$file" -ef "$base/$file" ]]
done
[[ ! $(git -C "$base" status --porcelain) ]]
for file in drivers/ElishUfs/ElishUfs.cpp package/T970Adsp.cpp patches/xnu/{elish-launchd-policy.patch,elish-bluetooth-launchd.patch,elish-appsync.patch,elish-encode-prime.patch,series}; do
    [[ ! -L "$dev/$file" && ! "$dev/$file" -ef "$base/$file" ]]
done
find "${tracked[@]}" build -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum
