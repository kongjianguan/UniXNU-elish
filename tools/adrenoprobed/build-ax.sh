set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ ${1:-} == --dry-run && $# == 1 ]]; then
    exec python3 -B scripts/elish_disk.py --dry-run --peak-mib 640
fi
tag=${1:?usage: bash tools/adrenoprobed/build-ax.sh ax-TAG}
[[ $# == 1 && $tag =~ ^ax-[a-z0-9-]{1,42}$ ]]
export PYTHONPATH="$PWD/.local/elish-display/sprint-20261130/hil-run10/audit-tools/python"
exec .local/dag-bangdream/turnip-build/venv/bin/python -B tools/adrenoprobed/pack-ax.py "$tag"
