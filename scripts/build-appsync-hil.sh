#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"
SSH=$SCRIPT_DIR/elish-ssh.sh
WSL_ROOT=${UNIXNU_BUILD_ROOT:-/home/misaka/workspace/unixnu-elish-build}
JOBS=${UNIXNU_JOBS:-12}
TAG=""
PULL=1
DRY_RUN=0
OS_ROOT=${UNIXNU_APPSYNC_OS:-$REPO_ROOT/.local/appsync-os/21H461__iPad7,1}
RUNTIME_DIR=$REPO_ROOT/.local/appsync/21H461

say() { printf '\n### %s\n' "$*"; }
fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
usage() {
    printf 'Usage: %s [--tag NAME] [--jobs N] [--no-pull] [--dry-run]\n' "$(basename "$0")" >&2
    exit 2
}

while [ $# -gt 0 ]; do
    case $1 in
        --tag) [[ $# -ge 2 && $2 != -* ]] || usage; TAG=$2; shift 2 ;;
        --jobs) [ $# -ge 2 ] || usage; JOBS=$2; shift 2 ;;
        --no-pull) PULL=0; shift ;;
        --dry-run) DRY_RUN=1; shift ;;
        *) usage ;;
    esac
done
[[ $JOBS =~ ^[1-9][0-9]?$ ]] || usage
TAG=${TAG:-$(date -u +%Y%m%dT%H%M%SZ)}
[[ $TAG =~ ^[A-Za-z0-9._-]{1,64}$ ]] || fail "bad tag: $TAG"

profile=debug
if [ "$PULL" -eq 0 ]; then profile=no-pull; fi
if [ "$DRY_RUN" -eq 1 ]; then
    exec python3 -B "$SCRIPT_DIR/elish_disk.py" --dry-run --profile "$profile"
fi
if ! { : <&9; } 2>/dev/null; then
    exec 9<"$SCRIPT_DIR/elish_disk.py"
fi
python3 -B "$SCRIPT_DIR/elish_disk.py" --guard --profile "$profile"

dest=$REPO_ROOT/.local/images/$TAG
if [ "$PULL" -eq 1 ]; then
    for file in "$TAG-appsync-debug-hil.img" "$TAG.manifest.json" "$TAG.build.log" \
                "$TAG.appsync-verify.json" "$TAG.appsync-runtime-report.json" "$TAG.appsync-verify-local.json"; do
        [ ! -e "$dest/$file" ] || fail "refusing to overwrite existing local artifact: $dest/$file"
    done
fi

say "1/6 check Windows and WSL"
"$SSH" check

say "2/6 verify iPadOS 21H461 inputs and build the AppSync runtime"
if [ ! -d "$OS_ROOT" ]; then
    IPSW_BIN=${IPSW:-ipsw}
    command -v "$IPSW_BIN" >/dev/null 2>&1 || fail "ipsw 3.1.762 is required to fetch the 21H461 OS fragment"
    python3 -B "$SCRIPT_DIR/appsync/fetch_os.py" --ipsw "$IPSW_BIN" --output "$OS_ROOT"
else
    python3 -B "$SCRIPT_DIR/appsync/fetch_os.py" --verify-only --output "$OS_ROOT" >/dev/null
fi
python3 -B "$SCRIPT_DIR/appsync/build.py" --os-root "$OS_ROOT" --output "$RUNTIME_DIR"
codesign --verify --strict --deep "$RUNTIME_DIR/appsync/helper"
codesign --verify --strict --deep "$RUNTIME_DIR/appsync/coreservices/SpringBoard.app"
[ -x "$RUNTIME_DIR/appsync/libexec/installd" ] || fail "installd lost its executable mode"

say "3/6 package the runtime archive"
stage=$(mktemp -d "$REPO_ROOT/.local/stage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
bash "$SCRIPT_DIR/wsl/stage-fairplay.sh" "$stage"
python3 -B "$SCRIPT_DIR/appsync/make_tar.py" --runtime-dir "$RUNTIME_DIR" --output "$stage/runtime.tar.gz"
cp "$RUNTIME_DIR/build-report.json" "$stage/build-report.json"
cp "$SCRIPT_DIR/wsl/debug-hil-build.sh" "$stage/debug-hil-build.sh"
cp "$SCRIPT_DIR/wsl/elish_watchdog.py" "$stage/"
cp "$SCRIPT_DIR/wsl/update-appsync-stamp.py" "$stage/update-appsync-stamp.py"
cp "$SCRIPT_DIR/wsl/appsync-hil-build.sh" "$stage/appsync-hil-build.sh"
cp "$SCRIPT_DIR/wsl/pack-appsync.py" "$stage/pack-appsync.py"
cp "$SCRIPT_DIR/wsl/patches/elish-appsync.patch" "$stage/elish-appsync.patch"
cp "$SCRIPT_DIR/elish_disk.py" "$SCRIPT_DIR/elish_status_gate.py" "$stage/"
cp "$REPO_ROOT/sprints/20261211/fence-tri-state/fence-tri-state.patch" "$stage/fence-tri-state.patch"
cp "$REPO_ROOT/sprints/20261212/p0-watchdog-amfi/early-watchdog.patch" "$stage/early-watchdog.patch"

say "4/6 stage the runtime and kernel patch to WSL"
wsl_input=$WSL_ROOT/build/appsync-inputs/$TAG
for file in ElishFairPlay FairPlayClient debug-hil-build.sh elish_watchdog.py appsync-hil-build.sh update-appsync-stamp.py elish_disk.py elish_status_gate.py elish-appsync.patch \
            fence-tri-state.patch early-watchdog.patch pack-appsync.py runtime.tar.gz build-report.json; do
    "$SSH" wsl-push "$stage/$file" "$wsl_input" | sed 's/^/  /'
done

say "5/6 build the kernel and pack the AppSync image on WSL"
"$SSH" wsl-run "UNIXNU_BUILD_ROOT='$WSL_ROOT' bash '$wsl_input/appsync-hil-build.sh' '$TAG' '$JOBS' '$wsl_input' 2>&1"

if [ "$PULL" -eq 0 ]; then
    say "built without pulling"
    printf 'IMAGE %s\nMANIFEST %s\nLOG %s\nVERIFY %s\n' \
        "$WSL_ROOT/build/hil-pack/$TAG-appsync-debug-hil.img" \
        "$WSL_ROOT/build/hil-pack/$TAG.manifest.json" \
        "$WSL_ROOT/build/hil-pack/$TAG.build.log" \
        "$WSL_ROOT/build/hil-pack/$TAG.appsync-verify.json"
    exit 0
fi

say "6/6 pull and verify the final artifact"
mkdir -p "$dest"
"$SSH" wsl-pull "$WSL_ROOT/build/hil-pack/$TAG-appsync-debug-hil.img" "$dest" | sed 's/^/  /'
"$SSH" wsl-pull "$WSL_ROOT/build/hil-pack/$TAG.manifest.json" "$dest" | sed 's/^/  /'
"$SSH" wsl-pull "$WSL_ROOT/build/hil-pack/$TAG.build.log" "$dest" | sed 's/^/  /'
"$SSH" wsl-pull "$WSL_ROOT/build/hil-pack/$TAG.appsync-verify.json" "$dest" | sed 's/^/  /'
cp "$RUNTIME_DIR/build-report.json" "$dest/$TAG.appsync-runtime-report.json"
python3 -B "$SCRIPT_DIR/appsync/verify_final.py" \
    --image "$dest/$TAG-appsync-debug-hil.img" \
    --manifest "$dest/$TAG.manifest.json" \
    --runtime-report "$dest/$TAG.appsync-runtime-report.json" \
    --output "$dest/$TAG.appsync-verify-local.json"

say "done"
printf 'IMAGE %s\nMANIFEST %s\nLOG %s\nVERIFY %s\n' \
    "$dest/$TAG-appsync-debug-hil.img" "$dest/$TAG.manifest.json" \
    "$dest/$TAG.build.log" "$dest/$TAG.appsync-verify-local.json"
