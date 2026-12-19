#!/usr/bin/env bash
set -euo pipefail

scripts=$(cd -- "$(dirname -- "$0")" && pwd -P)
root=${UNIXNU_BUILD_ROOT:-/home/misaka/workspace/unixnu-elish-build}
if [[ ${1:-} == --dry-run && $# == 1 ]]; then
    exec python3 -B "$scripts/elish_disk.py" --dry-run --profile venus
fi
tag=${1:?usage: build-venus-hil.sh --dry-run | TAG [--self-test|--media-probe|--bangdream]}
[[ $tag != --dry-run ]] || exit 2
mode=${2:-}
[[ $# -le 2 && ( -z $mode || $mode == --self-test || $mode == --media-probe || $mode == --bangdream ) ]] || exit 2
jobs=${UNIXNU_JOBS:-12}
[[ $tag =~ ^[A-Za-z0-9._-]{1,57}$ && $jobs =~ ^[1-9][0-9]?$ ]] || exit 2
stage=$root/wsl-patches/venus-hil
remote=$scripts/elish-ssh.sh
local_dir=$scripts/../.local/images/$tag
exec 9<"$scripts/elish_disk.py"
python3 -B "$scripts/elish_disk.py" --guard --profile venus
mkdir -p "$local_dir"
if [[ $mode == --media-probe || $mode == --bangdream ]]; then
    probe=$scripts/../.local/elish-media-probe/ElishMediaProbe.app
    codesign --verify --strict "$probe"
    "$remote" wsl-push "$probe/ElishMediaProbe" "$stage"
fi
for item in "$scripts"/wsl/verify-elish-source.sh "$scripts"/wsl/verify-xnu-inputs.py \
            "$scripts"/wsl/elish_watchdog.py \
            "$scripts"/../sprints/20261208/hil-run45-metrics/build/watchdog-900/elish-ufs-r45-watchdog.patch \
            "$scripts"/wsl/patches/{elish-c581af2,elish-ufs-input,elish-sensor-policy,t970-memory-outside-pages}.patch \
            "$scripts"/../sprints/20261212/{p1-v3-probe/wifi-ajfix-p1-all-v3,p0-watchdog-amfi/early-watchdog}.patch \
            "$scripts"/wsl/patches/elish-{venus,display-pace,display-sync,performance,gpu-budget,gpu-application,p1-inputs,audio-hal,managed-ram,appsync,encode-prime}.patch "$scripts"/wsl/venus-tests/venus.*-test \
            "$scripts"/{elish_disk.py,elish_status_gate.py,wsl/performance} \
            "$scripts/wsl/venus-loader" "$scripts/wsl/pack-venus-hil.py"; do
    "$remote" wsl-push "$item" "$stage"
done
"$remote" wsl-run "set -eu
    cd '$root/wifi-ajfix/wt'
    bash '$stage/verify-elish-source.sh' '$root' --install >'$root/build/hil-pack/$tag.source.sha256'
    bash '$stage/venus-loader/build.sh' '$root' '$root/wifi-ajfix/wt' '$stage/mu' '$jobs' 2>&1"
"$scripts/build-debug-hil.sh" --tag "$tag-kernel" --jobs "$jobs" --no-pull
"$remote" wsl-run "PYTHONDONTWRITEBYTECODE=1 '$root/.venv312/bin/python' '$stage/pack-venus-hil.py' '$root' '$tag-kernel' '$tag' $mode 2>&1"
"$remote" wsl-run "set -euo pipefail
    bash '$stage/verify-elish-source.sh' '$root' | cmp - '$root/build/hil-pack/$tag.source.sha256'
    '$root/.venv312/bin/python' -B '$stage/verify-xnu-inputs.py' '$root' '$root/build/hil-pack/$tag.manifest.json' >'$root/build/hil-pack/$tag.xnu.json'"
for item in "$tag.manifest.json" "$tag.source.sha256" "$tag.xnu.json" "$tag-kernel.build.log" "$tag-debug-hil.img"; do
    "$remote" wsl-pull "$root/build/hil-pack/$item" "$local_dir"
done
cd "$local_dir"
python3 -c 'import json,sys; m=json.load(open(sys.argv[1])); print(m["image_sha256"], "", m["tag"]+"-debug-hil.img")' \
    "$tag.manifest.json" | shasum -a 256 -c -
