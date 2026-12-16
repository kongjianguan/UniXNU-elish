#!/usr/bin/env bash
# One command: canonical WSL tree -> watchdog-guarded -debug-hil.img.
#
#   ./scripts/build-debug-hil.sh                       # tag = UTC timestamp
#   ./scripts/build-debug-hil.sh --tag hiprio --jobs 16
#   ./scripts/build-debug-hil.sh --no-pull             # build + verify, keep the image in WSL
#
# What it does, in order:
#   1. proves Windows/WSL reachable (scripts/elish-ssh.sh check)
#   2. stages the tracked patch set and the in-WSL recipe under $UNIXNU_BUILD_ROOT/wsl-patches
#   3. runs scripts/wsl/debug-hil-build.sh there: idempotent fence patch, kernel build,
#      unpack/FAT-swap/mkbootimg pack onto the watchdog baseline, then kernel/image asserts
#   4. pulls the image, manifest and build log into .local/images/<tag>/
#   5. re-verifies the pulled bytes locally (sha256 + Mach-O magic + [c3-fence] probe)
#
# It never flashes anything. Booting the result is ./scripts/elish-ssh.sh win-hil --run <tag>
# --img <path>, which is a temporary `fastboot boot` under the Windows watchdog.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"
SSH=$SCRIPT_DIR/elish-ssh.sh
WSL_ROOT=${UNIXNU_BUILD_ROOT:-/home/misaka/workspace/unixnu-elish-build}
STAGE=$WSL_ROOT/wsl-patches/wsl-patches
JOBS=${UNIXNU_JOBS:-12}
TAG=""
PULL=1
DRY_RUN=0

usage() {
    printf 'Usage: %s [--tag NAME] [--jobs N] [--no-pull] [--dry-run]\n' "$(basename "$0")" >&2
    exit 2
}

while [ $# -gt 0 ]; do
    case $1 in
        --tag) [ $# -ge 2 ] || usage; TAG=$2; shift 2 ;;
        --jobs) [ $# -ge 2 ] || usage; JOBS=$2; shift 2 ;;
        --no-pull) PULL=0; shift ;;
        --dry-run) DRY_RUN=1; shift ;;
        *) usage ;;
    esac
done

[[ $JOBS =~ ^[1-9][0-9]?$ ]] || usage
TAG=${TAG:-$(date -u +%Y%m%dT%H%M%SZ)}
[[ $TAG =~ ^[A-Za-z0-9._-]{1,64}$ ]] || { printf 'FAIL: bad tag: %s\n' "$TAG" >&2; exit 2; }
BASE=${UNIXNU_BASE_IMG:-$WSL_ROOT/wifi-ajfix/usb-edb25-188m-boot-watchdog-debug-hil.img}

say() { printf '\n### %s\n' "$*"; }

profile=debug
if [ "$PULL" -eq 0 ]; then profile=no-pull; fi
if [ "$DRY_RUN" -eq 1 ]; then
    exec python3 -B "$SCRIPT_DIR/elish_disk.py" --dry-run --profile "$profile"
fi
if ! { : <&9; } 2>/dev/null; then
    exec 9<"$SCRIPT_DIR/elish_disk.py"
fi
python3 -B "$SCRIPT_DIR/elish_disk.py" --guard --profile "$profile"

say "1/5 windows+wsl reachable"
"$SSH" check

say "2/5 stage the patch set and the recipe"
# The fence patch is the only driver change that is still a patch rather than
# baked into the canonical tree; the Wi-Fi ajtrace/rssi work already lives in
# package/T970WifiNet.cpp there, so it is asserted, not re-applied.
grep -q 'rssi_bounds' "$REPO_ROOT/sprints/20261210/wifi-autojoin-rssi-bounds/wifi-rssi-bounds-rebase.patch" \
    || { printf 'FAIL: wifi rssi patch missing from the repo\n' >&2; exit 1; }
stage=$(mktemp -d "$REPO_ROOT/.local/stage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
cp "$REPO_ROOT/sprints/20261211/fence-tri-state/fence-tri-state.patch" "$stage/"
cp "$REPO_ROOT/sprints/20261212/p0-watchdog-amfi/early-watchdog.patch" "$stage/"
cp "$SCRIPT_DIR/wsl/patches/elish-appsync.patch" "$stage/"
cp "$SCRIPT_DIR/wsl/debug-hil-build.sh" "$stage/"
cp "$SCRIPT_DIR/wsl/elish_watchdog.py" "$stage/"
cp "$SCRIPT_DIR/wsl/update-appsync-stamp.py" "$stage/"
cp "$SCRIPT_DIR/elish_disk.py" "$SCRIPT_DIR/elish_status_gate.py" "$stage/"
for file in fence-tri-state.patch early-watchdog.patch elish-appsync.patch debug-hil-build.sh elish_watchdog.py update-appsync-stamp.py elish_disk.py elish_status_gate.py; do
    "$SSH" wsl-push "$stage/$file" "$STAGE" | sed 's/^/  /'
done

say "3/5 build inside wsl (jobs=$JOBS, tag=$TAG)"
"$SSH" wsl-run "UNIXNU_BASE_IMG='$BASE' UNIXNU_EXTRA_ARGS='${UNIXNU_EXTRA_ARGS:-}' UNIXNU_APPSYNC_PATCH='$STAGE/elish-appsync.patch' bash '$STAGE/debug-hil-build.sh' '$TAG' '$JOBS' 2>&1"

say "4/5 pull artifacts"
if [ "$PULL" -eq 1 ]; then
    dest=$REPO_ROOT/.local/images/$TAG
    mkdir -p "$dest"
    "$SSH" wsl-pull "$WSL_ROOT/build/hil-pack/$TAG-debug-hil.img" "$dest" | sed 's/^/  /'
    "$SSH" wsl-pull "$WSL_ROOT/build/hil-pack/$TAG.manifest.json" "$dest" | sed 's/^/  /'
    "$SSH" wsl-pull "$WSL_ROOT/build/hil-pack/$TAG.build.log" "$dest" | sed 's/^/  /'
    IMG=$dest/$TAG-debug-hil.img
else
    IMG=$WSL_ROOT/build/hil-pack/$TAG-debug-hil.img
    printf 'IMAGE %s\n' "$IMG"
    exit 0
fi

say "5/5 verify the artifact"
if [ "$PULL" -eq 1 ]; then
    expected=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["image_sha256"])' \
        "$dest/$TAG.manifest.json")
    actual=$(shasum -a 256 <"$IMG" | awk '{print $1}')
    [ "$expected" = "$actual" ] || { printf 'FAIL: pulled image sha256 %s != manifest %s\n' "$actual" "$expected" >&2; exit 1; }
    printf '  sha256 %s matches the manifest\n' "$actual"
    magic=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["kernel_magic"])' \
        "$dest/$TAG.manifest.json")
    [ "$magic" = "cffaedfe" ] || { printf 'FAIL: kernel magic in the manifest is %s, not cffaedfe\n' "$magic" >&2; exit 1; }
    printf '  kernel.macho is a little-endian 64-bit Mach-O (%s)\n' "$magic"
    grep -aq '\[c3-fence\]' "$IMG" || { printf 'FAIL: the packed payload has no [c3-fence] probe\n' >&2; exit 1; }
    grep -aq 'publishFenceProgress' "$IMG" || { printf 'FAIL: the packed payload has no publishFenceProgress body\n' >&2; exit 1; }
    printf '  payload carries the [c3-fence] probe and publishFenceProgress\n'
fi
printf '  size %s bytes\n' "$(wc -c <"$IMG" | tr -d ' ')"

say "ready"
printf 'IMAGE %s\n' "$IMG"
printf 'BOOT  %s win-hil --run %s-%s --img %s --max-seconds 900\n' "$SSH" "$TAG" \
    "$(python3 -c 'import uuid;print(uuid.uuid4().hex[:8])')" "$IMG"
