set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ ${1:-} == --dry-run && $# == 1 ]]; then
    exec python3 -B scripts/elish_disk.py --dry-run --profile debug
fi
tag=${1:?usage: bash tools/adrenoprobed/build-ax.sh ax-TAG}
[[ $# == 1 && $tag =~ ^ax-[a-z0-9-]{1,42}$ ]]
root=/home/misaka/workspace/unixnu-elish-build
stage=$root/build/hil-pack/$tag
dest=.local/images/$tag
remote=scripts/elish-ssh.sh
exec 9<scripts/elish_disk.py
python3 -B scripts/elish_disk.py --guard --profile debug
mkdir "$dest"
python3 -B tools/adrenoprobed/build.py "$dest"
"$remote" wsl-push tools/adrenoprobed/pack-ax.py "$stage"
"$remote" wsl-push "$dest/service" "$stage"
"$remote" wsl-run "cd '$root' && .venv312/bin/python -B '$stage/pack-ax.py' '$root' '$tag'"
for file in "$tag.manifest.json" "$tag-debug-hil.img"; do
    "$remote" wsl-pull "$stage/$file" "$dest"
done
python3 -B tools/adrenoprobed/check-ax.py "$dest"
