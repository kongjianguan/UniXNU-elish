set -euo pipefail
device=/home/misaka/workspace/unixnu-elish-build/wifi-disp/wt
root=/home/misaka/workspace/unixnu-elish-build
cd "$device"
export PATH="$root/.venv312/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
export UNIXNU_UEFI="$root/uefi-elish" TMPDIR="$device/build/tmp"
export T970_ATH12K_WIFI_DIR="$device/build/UniXNU-ath12k-wifi"
export GIT_ALLOW_PROTOCOL=file GIT_NO_LAZY_FETCH=1 GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0
export PIP_NO_INDEX=1 CARGO_NET_OFFLINE=true
# Worktree copies sit one level deeper than wt-b2-persist, so point the pinned
# board Wi-Fi driver source at the R45 delivery line explicitly.
export T970_WIFI_NET_SOURCE="$root/build/sprint-hil-45-metrics/sources/package/T970WifiNet.cpp"
mkdir -p "$device/build/tmp"
UNIXNU_DEVICE="$device" UNIXNU_OUT="$device/build" flock "$device/build/unixnu-kernel-build.lock" \
    unshare -Urnm --propagation private bash -euo pipefail -c '
    root=$1
    for source in UniXNU UniXNU-elish-v2 refs wt-usb-dwc3 wt-b2-periph; do
        path="$root/$source"
        mount --bind "$path" "$path"
        mount -o remount,bind,ro "$path"
    done
    export XNU_EXTRA_LD_ARCHIVES="-Wl,-force_load,$1/wt-usb-install/build/elish-v2/ipados-17.7.11-21H461/elish-v2/tree/build/qcom-dwc3/libQcomDwc3.a"
    core="$PWD/build/uniXNU-core/unixnu"
    gop="driver:GopFramebuffer=$PWD/build/gop/b14/GopFramebuffer"
    "$core" defconfig --local-module "$gop" elish-v2_defconfig
    python3 "$PWD/build/prepare-kernel-offline.py" build kernel --local-module "$gop" \
        --kernelcache "$root/UniXNU/out/ipsw/21H461/kernelcache.decompressed" \
        --data-ramdisk "$PWD/package/data/skip-setup-21H461-85GiB.dbr" -j 12
' bash "$root"
