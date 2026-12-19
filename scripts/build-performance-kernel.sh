#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname -- "$0")/.."
if [[ $# == 1 && $1 == --dry-run ]]; then
    exec python3 -B scripts/elish_disk.py --dry-run --profile debug
fi
tag=${1:?usage: build-performance-kernel.sh TAG}
root=${UNIXNU_BUILD_ROOT:-/home/misaka/workspace/unixnu-elish-build}
jobs=${UNIXNU_JOBS:-12}
[[ $# == 1 && $tag =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{1,47}$ && $jobs =~ ^[1-9][0-9]?$ ]]
[[ $root =~ ^/home/misaka/workspace/[a-zA-Z0-9_-]+$ ]]
extra_args=
case ${UNIXNU_ENCODE_PRIME:-0} in
    0) ;;
    1) extra_args='elish-encode-prime=1' ;;
    *) printf 'FAIL: UNIXNU_ENCODE_PRIME must be 0 or 1\n' >&2; exit 2 ;;
esac
out=.local/images/$tag
[[ ! -e "$out" ]]
exec 9<scripts/elish_disk.py
python3 -B scripts/elish_disk.py --guard --profile debug
mkdir -p "$out"
work=$(mktemp -d "$PWD/.local/performance.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
inputs="$work/inputs"
mkdir "$inputs"
bash scripts/wsl/stage-fairplay.sh "$inputs"
cp scripts/wsl/{verify-elish-source.sh,verify-xnu-inputs.py,debug-hil-build.sh,update-appsync-stamp.py,elish_watchdog.py} \
   sprints/20261208/hil-run45-metrics/build/watchdog-900/elish-ufs-r45-watchdog.patch \
   scripts/{elish_disk.py,elish_status_gate.py} \
   scripts/wsl/patches/{elish-c581af2,elish-ufs-input,elish-sensor-policy,t970-memory-outside-pages}.patch \
   sprints/20261211/fence-tri-state/fence-tri-state.patch \
   sprints/20261212/{p1-v3-probe/wifi-ajfix-p1-all-v3,p0-watchdog-amfi/early-watchdog}.patch \
   scripts/wsl/patches/elish-{venus,display-pace,display-sync,performance,gpu-budget,gpu-application,p1-inputs,audio-hal,managed-ram,appsync,encode-prime}.patch "$inputs/"
mkdir "$inputs/performance"
cp scripts/wsl/performance/{ElishPerformance.h,Performance{CPU,Display,Driver,GPU}.inc} "$inputs/performance/"
(cd "$inputs" && shasum -a 256 -- *.py *.sh *.patch performance/* ElishFairPlay/* FairPlayClient/*) >"$out/inputs.sha256"
cp "$out/inputs.sha256" "$inputs/"
stage="$root/wsl-patches/performance/$tag"
pack="$root/build/hil-pack"
kernel="$root/wifi-ajfix/wt/build/elish-v2/ipados-17.7.11-21H461/elish-v2/kernel/kernel.macho"
remote=scripts/elish-ssh.sh
"$remote" wsl-run "set -eu; [[ ! -e '$stage' && ! -e '$pack/$tag.build.log' ]]"
"$remote" wsl-push "$inputs" "$stage"
"$remote" wsl-run "set -euo pipefail
    cd '$stage/inputs'
    sha256sum -c --quiet inputs.sha256
    export TMPDIR='$pack'
    bash verify-elish-source.sh '$root' --install >'$pack/$tag.source.sha256'
    UNIXNU_BUILD_ROOT='$root' UNIXNU_FENCE_PATCH='$stage/inputs/fence-tri-state.patch' \
        UNIXNU_EARLY_WATCHDOG_PATCH='$stage/inputs/early-watchdog.patch' \
        UNIXNU_APPSYNC_PATCH='$stage/inputs/elish-appsync.patch' \
        UNIXNU_EXTRA_ARGS='$extra_args' \
        bash '$stage/inputs/debug-hil-build.sh' '$tag' '$jobs' 2>&1
    bash verify-elish-source.sh '$root' | cmp - '$pack/$tag.source.sha256'
    '$root/.venv312/bin/python' -B verify-xnu-inputs.py '$root' '$pack/$tag.manifest.json' >'$pack/$tag.xnu.json'
    sha256sum -c --quiet inputs.sha256"
for file in "$tag.source.sha256" "$tag.manifest.json" "$tag.xnu.json" "$tag.build.log"; do
    "$remote" wsl-pull "$pack/$file" "$out"
done
"$remote" wsl-pull "$kernel" "$out"
cd "$out"
python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["kernel_sha256"], " kernel.macho")' "$tag.manifest.json" | shasum -a 256 -c -
