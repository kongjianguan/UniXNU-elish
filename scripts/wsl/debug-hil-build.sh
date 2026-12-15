#!/usr/bin/env bash
# Build one watchdog-guarded -debug-hil.img from the canonical WSL source tree.
#
# 由 Mac 的 scripts/build-debug-hil.sh 完成三项配额检查后调用。
#
# The recipe is the one the 9dd1256 rebuild used (defconfig + prepare-kernel-offline.py
# with the pinned GopFramebuffer / UsbCdcAcm / ElishUfs local modules and the
# libQcomDwc3.a force_load), plus the tracked three-state fence patch, plus the
# unpack/FAT-swap/mkbootimg pack step against the known-good watchdog baseline.
# Every input is asserted before the build and every output is asserted after it,
# so a green run means the image is flash-free bootable, not just "the script exited 0".
set -euo pipefail

die() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
say() { printf '\n== %s\n' "$*"; }

TAG=${1:?usage: debug-hil-build.sh <tag> [jobs]}
JOBS=${2:-12}
[[ $TAG =~ ^[A-Za-z0-9._-]{1,64}$ ]] || die "bad tag: $TAG"

ROOT=${UNIXNU_BUILD_ROOT:-/home/misaka/workspace/unixnu-elish-build}
DEV=${UNIXNU_DEVICE:-$ROOT/wifi-ajfix/wt}
PATCH=${UNIXNU_FENCE_PATCH:-$ROOT/wsl-patches/wsl-patches/fence-tri-state.patch}
EARLY_WDT_PATCH=${UNIXNU_EARLY_WATCHDOG_PATCH:-$ROOT/wsl-patches/wsl-patches/early-watchdog.patch}
APPSYNC_PATCH=${UNIXNU_APPSYNC_PATCH:-}
BASE=${UNIXNU_BASE_IMG:-$ROOT/wifi-ajfix/usb-edb25-188m-boot-watchdog-debug-hil.img}
UNPACK=$ROOT/wifi-ajfix/unpack_bootimg.py
PACKER=$ROOT/wifi-ajfix/mkbootimg.py
OUT_DIR=$ROOT/build/hil-pack
LOG=$OUT_DIR/$TAG.build.log
IMG=$OUT_DIR/$TAG-debug-hil.img
MANIFEST=$OUT_DIR/$TAG.manifest.json
KERNEL=$DEV/build/elish-v2/ipados-17.7.11-21H461/elish-v2/kernel/kernel.macho
EXTRA_ARGS=${UNIXNU_EXTRA_ARGS:-}

exec 9<"$ROOT"
flock -n 9 || die "build reservation busy"
python3 -B "$(dirname -- "$0")/elish_disk.py" --wsl-check "$ROOT"

TREE=$DEV/build/elish-v2/ipados-17.7.11-21H461/elish-v2/tree
OBJ=$TREE/build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837
if [ -L "$DEV/.cache" ] && [ ! -d "$DEV/.cache" ]; then
    die "shared cache unavailable; check $DEV/.cache before rebuilding"
fi
if [ -d "$TREE/build" ]; then
    foreign=$({ grep -rhIEo --include='*.d' --include='link.filelist' --include='startup.o.json' \
        "$ROOT/[A-Za-z0-9._/-]+/build/elish-v2/" "$TREE/build" || [ "$?" -eq 1 ]; } |
        awk -v own="$DEV/build/elish-v2/" '$0 != own' | sort -u)
    [ -z "$foreign" ] || die "foreign build references: $foreign; preserved $TREE/build"
fi
if [ -f "$OBJ/link.filelist" ]; then
    awk -v tree="$TREE/" 'index($0, tree) != 1 {exit 1} END {if (!NR) exit 1}' "$OBJ/link.filelist" ||
        die "unverified link.filelist; preserved $OBJ"
elif [ -f "$OBJ/osfmk/DEVELOPMENT/startup.o.json" ]; then
    die "incomplete incremental build; preserved $OBJ"
fi

mkdir -p "$OUT_DIR"
exec > >(tee "$LOG") 2>&1

say "inputs"
for path in "$DEV/build/uniXNU-core/unixnu" "$DEV/build/gop/b14/GopFramebuffer" \
            "$ROOT/UniXNU-elish-v2/drivers/UsbCdcAcm" "$DEV/drivers/ElishUfs" \
            "$ROOT/wt-usb-install/build/elish-v2/ipados-17.7.11-21H461/elish-v2/tree/build/qcom-dwc3/libQcomDwc3.a" \
            "$ROOT/UniXNU/out/ipsw/21H461/kernelcache.decompressed" \
            "$DEV/package/data/skip-setup-21H461-85GiB.dbr" \
            "$BASE" "$UNPACK" "$PACKER" "$PATCH" "$EARLY_WDT_PATCH"; do
    [ -e "$path" ] || die "missing input: $path"
    printf '  ok %s\n' "${path#$ROOT/}"
done
if [ -n "$APPSYNC_PATCH" ]; then
    [ -f "$APPSYNC_PATCH" ] || die "missing input: $APPSYNC_PATCH"
    printf '  ok %s\n' "$APPSYNC_PATCH"
fi

BASE_SHA=$(sha256sum <"$BASE" | awk '{print $1}')

say "apply the three-state display fence patch"
cd "$DEV"
if grep -rqs publishFenceProgress drivers/Adreno650; then
    printf '  already applied (publishFenceProgress present)\n'
else
    patch -p1 --forward --batch < "$PATCH" || die "fence patch did not apply"
    grep -rqs publishFenceProgress drivers/Adreno650 || die "patch applied but the symbol is absent"
    printf '  applied\n'
fi

say "apply the early watchdog patch"
if ! cmp -s "$EARLY_WDT_PATCH" "$DEV/patches/xnu/early-watchdog.patch"; then
    install -m 0644 "$EARLY_WDT_PATCH" "$DEV/patches/xnu/early-watchdog.patch"
fi
if ! grep -Fxq early-watchdog.patch "$DEV/patches/xnu/series"; then
    [ "$(stat -c %h "$DEV/patches/xnu/series")" = 1 ] || die "shared series file"
    printf '%s\n' early-watchdog.patch >> "$DEV/patches/xnu/series"
fi

if [ -n "$APPSYNC_PATCH" ]; then
    say "apply the AppSync kernel patch"
    mkdir -p "$DEV/patches/xnu"
    installed=$DEV/patches/xnu/elish-appsync.patch
    if [ -e "$installed" ]; then
        cmp -s "$APPSYNC_PATCH" "$installed" || die "installed AppSync patch differs from the tracked patch"
    else
        install -m 0644 "$APPSYNC_PATCH" "$installed"
    fi
    if ! grep -Fxq elish-appsync.patch "$DEV/patches/xnu/series"; then
        [ "$(stat -c %h "$DEV/patches/xnu/series")" = 1 ] || die "shared series file"
        printf '%s\n' elish-appsync.patch >> "$DEV/patches/xnu/series"
    fi
    python3 -B "$(dirname -- "$0")/update-appsync-stamp.py" --device "$DEV" \
        --stamp "$OUT_DIR/performance-inputs.sha256"
fi

say "kernel build (jobs=$JOBS)"
export PATH="$ROOT/.venv312/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$DEV/build/tmp"
export T970_ATH12K_WIFI_DIR="$DEV/build/UniXNU-ath12k-wifi"
export GIT_ALLOW_PROTOCOL=file GIT_NO_LAZY_FETCH=1 GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0
export PIP_NO_INDEX=1 CARGO_NET_OFFLINE=true
mkdir -p "$DEV/build/tmp"
# shellcheck disable=SC2016  # the body is expanded inside the unshared shell
UNIXNU_DEVICE="$DEV" UNIXNU_OUT="$DEV/build" flock "$DEV/build/unixnu-kernel-build.lock" \
    unshare -Urnm --propagation private bash -euo pipefail -c '
    root=$1
    for source in wt-b2-persist UniXNU UniXNU-elish-v2 refs wt-usb-dwc3 wt-b2-periph; do
        path="$root/$source"
        [ -e "$path" ] || continue
        mount --bind "$path" "$path"
        mount -o remount,bind,ro "$path"
    done
    export XNU_NATIVE_LEGACY_DISPLAY=1
    export XNU_EXTRA_LD_ARCHIVES="-Wl,-force_load,$1/wt-usb-install/build/elish-v2/ipados-17.7.11-21H461/elish-v2/tree/build/qcom-dwc3/libQcomDwc3.a"
    core="$PWD/build/uniXNU-core/unixnu"
    gop="driver:GopFramebuffer=$PWD/build/gop/b14/GopFramebuffer"
    usb="driver:UsbCdcAcm=$1/UniXNU-elish-v2/drivers/UsbCdcAcm"
    ufs="driver:ElishUfs=$PWD/drivers/ElishUfs"
    "$core" defconfig --local-module "$gop" --local-module "$usb" --local-module "$ufs" elish-v2_defconfig
    python3 "$PWD/build/prepare-kernel-offline.py" build kernel \
        --local-module "$gop" --local-module "$usb" --local-module "$ufs" \
        --kernelcache "$root/UniXNU/out/ipsw/21H461/kernelcache.decompressed" \
        --data-ramdisk "$PWD/package/data/skip-setup-21H461-85GiB.dbr" -j '"$JOBS"'
' bash "$ROOT"

say "kernel assertions"
[ -s "$KERNEL" ] || die "no kernel.macho at $KERNEL"
magic=$(head -c 4 "$KERNEL" | od -An -tx1 | tr -d ' \n')
[ "$magic" = "cffaedfe" ] || die "kernel.macho is not a little-endian 64-bit Mach-O (magic=$magic)"
grep -aq '\[c3-fence\]' "$KERNEL" || die "kernel.macho has no [c3-fence] probe; the fence patch is not in the image"
grep -aq 'publishFenceProgress' "$KERNEL" || die "kernel.macho has no publishFenceProgress body"
grep -aq '\[elish-boot\] wdt early arm' "$KERNEL" || die "kernel.macho has no [elish-boot] wdt early arm probe"
grep -aq 'elish-early-hang-test' "$KERNEL" || die "kernel.macho has no elish-early-hang-test probe"
if [ -n "$APPSYNC_PATCH" ]; then
    grep -aqF -- '[appsync-runtime]' "$KERNEL" || die "kernel.macho has no AppSync runtime mount code"
    grep -aqF -- '[appsync-trust]' "$KERNEL" || die "kernel.macho has no AppSync trust cache code"
fi
KERNEL_SHA=$(sha256sum <"$KERNEL" | awk '{print $1}')
KERNEL_BYTES=$(stat -c %s "$KERNEL")
printf '  magic=%s sha256=%s bytes=%s\n' "$magic" "$KERNEL_SHA" "$KERNEL_BYTES"

say "pack the boot image"
WORK=$(mktemp -d "$OUT_DIR/$TAG.pack.XXXXXXXX")
trap 'rm -rf -- "$WORK"' EXIT
decode=$(python3 "$UNPACK" --boot_img "$BASE" --out "$WORK/base" --format=mkbootimg)
[ -n "$decode" ] || die "unpack_bootimg printed no mkbootimg argv"
PAYLOAD=$WORK/payload.fat
cp "$WORK/base/ramdisk" "$PAYLOAD"
mcopy -i "$PAYLOAD" -o "$KERNEL" ::/EFI/UniXNU/Payloads/kernel.macho
ARGS_OLD=$(mcopy -i "$PAYLOAD" ::/EFI/UniXNU/unixnu.toml - | sed -n 's/^args *= *"\(.*\)"$/\1/p')
[ -n "$ARGS_OLD" ] || die "baseline payload has no kernel args line"
ARGS_NEW="$ARGS_OLD"
if [ -n "$EXTRA_ARGS" ]; then
    for arg in $EXTRA_ARGS; do
        case " $ARGS_NEW " in *" $arg "*) ;; *) ARGS_NEW="$ARGS_NEW $arg" ;; esac
    done
    mcopy -i "$PAYLOAD" ::/EFI/UniXNU/unixnu.toml - | \
        sed "s|^args *= *\".*\"$|args = \"$ARGS_NEW\"|" >"$WORK/unixnu.toml"
    grep -q "^args = \"$ARGS_NEW\"$" "$WORK/unixnu.toml" || die "could not rewrite the args line"
    mcopy -i "$PAYLOAD" -o "$WORK/unixnu.toml" ::/EFI/UniXNU/unixnu.toml
fi
fsck.fat -n "$PAYLOAD" >/dev/null || die "payload FAT is not clean"
# Keep the baseline BootShim+UEFI image as --kernel; only swap the FAT32 ESP --ramdisk.
PACK_ARGS=$(printf '%s' "$decode" | sed -e "s#--ramdisk [^ ]*#--ramdisk $PAYLOAD#")
eval "python3 \"$PACKER\" $PACK_ARGS -o \"$IMG\""

say "image assertions"
[ -s "$IMG" ] || die "no image at $IMG"
case $IMG in *-debug-hil.img) ;; *) die "image name lost the -debug-hil suffix" ;; esac
IMG_SHA=$(sha256sum <"$IMG" | awk '{print $1}')
IMG_BYTES=$(stat -c %s "$IMG")
[ "$IMG_BYTES" -le 204472320 ] || die "image exceeds 195 MiB limit ($IMG_BYTES bytes)"
BASE_SHIM_SHA=$(sha256sum <"$WORK/base/kernel" | awk '{print $1}')
python3 "$UNPACK" --boot_img "$IMG" --out "$WORK/check" --format=mkbootimg >/dev/null 2>&1 \
    || die "packed image failed unpack_bootimg"
CHECK_SHIM_SHA=$(sha256sum <"$WORK/check/kernel" | awk '{print $1}')
[ "$CHECK_SHIM_SHA" = "$BASE_SHIM_SHA" ] || die "packed BootShim+UEFI differs from baseline ($CHECK_SHIM_SHA != $BASE_SHIM_SHA)"
INSIDE=$(mcopy -i "$WORK/check/ramdisk" ::/EFI/UniXNU/Payloads/kernel.macho - | sha256sum | awk '{print $1}')
[ "$INSIDE" = "$KERNEL_SHA" ] || die "packed kernel.macho differs from the built kernel ($INSIDE != $KERNEL_SHA)"
IMG_ARGS=$(mcopy -i "$WORK/check/ramdisk" ::/EFI/UniXNU/unixnu.toml - | sed -n 's/^args *= *"\(.*\)"$/\1/p')
[ "$IMG_ARGS" = "$ARGS_NEW" ] || die "packed args line differs from the intended one"
printf '  sha256=%s bytes=%s\n' "$IMG_SHA" "$IMG_BYTES"

say "manifest"
MANIFEST_TAG=$TAG MANIFEST_IMAGE=$IMG MANIFEST_IMAGE_SHA=$IMG_SHA MANIFEST_IMAGE_BYTES=$IMG_BYTES \
MANIFEST_BASELINE=$BASE MANIFEST_BASELINE_SHA=$BASE_SHA MANIFEST_KERNEL_SHA=$KERNEL_SHA \
MANIFEST_KERNEL_BYTES=$KERNEL_BYTES MANIFEST_KERNEL_MAGIC=$magic MANIFEST_ARGS=$IMG_ARGS \
MANIFEST_ARGS_DELTA=$EXTRA_ARGS MANIFEST_JOBS=$JOBS MANIFEST_LOG=$LOG \
python3 - "$MANIFEST" <<'PY'
import json, os, sys

env = os.environ
manifest = {
    "tag": env["MANIFEST_TAG"],
    "image": env["MANIFEST_IMAGE"],
    "image_sha256": env["MANIFEST_IMAGE_SHA"],
    "image_bytes": int(env["MANIFEST_IMAGE_BYTES"]),
    "baseline": env["MANIFEST_BASELINE"],
    "baseline_sha256": env["MANIFEST_BASELINE_SHA"],
    "kernel_sha256": env["MANIFEST_KERNEL_SHA"],
    "kernel_bytes": int(env["MANIFEST_KERNEL_BYTES"]),
    "kernel_magic": env["MANIFEST_KERNEL_MAGIC"],
    "fence_probe": "[c3-fence]",
    "fence_patched": True,
    "args": env["MANIFEST_ARGS"].split(),
    "args_delta": (env["MANIFEST_ARGS_DELTA"] or "").split(),
    "watchdog_image_suffix": True,
    "host_jobs": int(env["MANIFEST_JOBS"]),
    "build_log": env["MANIFEST_LOG"],
}
with open(sys.argv[1], "w") as handle:
    json.dump(manifest, handle, indent=2, sort_keys=True)
    handle.write("\n")
print("  wrote " + sys.argv[1])
PY

say "done"
printf 'IMAGE %s\nSHA256 %s\nMANIFEST %s\nLOG %s\n' "$IMG" "$IMG_SHA" "$MANIFEST" "$LOG"
