#!/usr/bin/env bash
set -euo pipefail
scripts=$(cd -- "$(dirname -- "$0")" && pwd -P)
cd "$scripts/.."
if [[ ${1:-} == --dry-run && $# == 1 ]]; then
    exec python3 -B scripts/elish_disk.py --dry-run --profile venus
fi
if [[ $# -lt 2 || $# -gt 3 || $1 == -* || $2 == -* ||
      ( $# == 3 && $3 != --surface-store && $3 != --drawable-store ) ]]; then
    printf 'Usage: %s --dry-run | SOURCE TAG [--surface-store|--drawable-store]\n' "$0" >&2
    exit 2
fi
root=${UNIXNU_BUILD_ROOT:-/home/misaka/workspace/unixnu-elish-build}
source_tag=${1:?expected kernel source tag}
tag=${2:?expected output tag}
[[ $source_tag =~ ^[A-Za-z0-9._-]{1,57}$ && $tag =~ ^[A-Za-z0-9._-]{1,57}$ && $tag != "$source_tag" ]]
remote=$scripts/elish-ssh.sh
stage=$root/wsl-patches/venus-hil
out=$root/build/hil-pack
local_dir=.local/images/$tag
exec 9<scripts/elish_disk.py
python3 -B scripts/elish_disk.py --guard --profile venus
mkdir "$local_dir"
python3 -B scripts/bangdream-readback-build.py "$local_dir" "${@:3}"
"$remote" wsl-push scripts/wsl/pack-venus-hil.py "$stage"
"$remote" wsl-push scripts/wsl/verify-elish-source.sh "$stage"
for patch in scripts/wsl/elish_watchdog.py sprints/20261208/hil-run45-metrics/build/watchdog-900/elish-ufs-r45-watchdog.patch \
             scripts/wsl/patches/elish-{gpu-budget,gpu-application,managed-ram,appsync,encode-prime}.patch; do
    "$remote" wsl-push "$patch" "$stage"
done
"$remote" wsl-push "$local_dir/readback" "$stage"
"$remote" wsl-run "set -euo pipefail
    cd '$root'
    test ! -e '$out/$tag-debug-hil.img'
    bash '$stage/verify-elish-source.sh' '$root' >'$out/$tag.source.sha256'
    cmp '$out/$source_tag.source.sha256' '$out/$tag.source.sha256'
    .venv312/bin/python -B '$stage/pack-venus-hil.py' '$root' '$source_tag-kernel' '$tag' --media-probe --metal-capture
    .venv312/bin/python -B '$stage/verify-xnu-inputs.py' '$root' '$out/$tag.manifest.json' >'$out/$tag.xnu.json'"
for file in "$tag.manifest.json" "$tag.source.sha256" "$tag.xnu.json" "$tag-debug-hil.img"; do
    "$remote" wsl-pull "$out/$file" "$local_dir"
done
cmp ".local/images/$source_tag/$source_tag.source.sha256" "$local_dir/$tag.source.sha256"
jq -e --slurpfile base ".local/images/$source_tag/$source_tag.manifest.json" --slurpfile readback "$local_dir/readback/build.json" '
    def common: del(.tag,.image,.image_sha256,.args,.payload["EFI/UniXNU/unixnu.toml"],.metal_readback,.payload["EFI/UniXNU/Payloads/kernel.macho.gpuaddon"],.payload["EFI/UniXNU/Payloads/kernel.macho.trustcache"]);
    (.args == ($base[0].args - ["bd=1"])) and (common == ($base[0] | common)) and (.metal_readback.build == $readback[0])' "$local_dir/$tag.manifest.json"
cd "$local_dir"
jq -r '.image_sha256+"  "+.tag+"-debug-hil.img"' "$tag.manifest.json" | shasum -a 256 -c -
