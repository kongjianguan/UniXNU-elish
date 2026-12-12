set -euo pipefail
cd "$(dirname "$0")/../../.."
export PYTHONPATH="$PWD/.local/elish-display/sprint-20261130/hil-run10/audit-tools/python"
exec .local/dag-bangdream/turnip-build/venv/bin/python -B drivers/AdrenoMetal/bridge/build-display.py "$@"
