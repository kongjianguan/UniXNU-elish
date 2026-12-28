#!/usr/bin/env bash
set -euo pipefail
SCRATCH="${ELISH_SCRATCH_DIR:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)}"
ROOT="${UNIXNU_ELISH_REPO:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd -P)}"

echo "=== [1/2] Build gpuopt-v14-bundle (NB_IS_CLASS + zero-ARC drawIndexed/pipeline/ds + guard dead dump/skip) ==="
/usr/bin/python3.12 -B "$SCRATCH/pack_gpu_opt_v14.py"

echo "=== [2/2] Pack elish-clpc-v78-rc (v76 kernel + gpuopt-v14 + Tier-8 85 pruned daemons) ==="
/usr/bin/python3.12 -B "$SCRATCH/pack_appleid_v35.py" \
  --src "$ROOT/.local/images/elish-clpc-v76-cand/elish-clpc-v76-cand-debug-hil.img" \
  --gpu-bundle "$ROOT/.local/win-draw-work/gpuopt-v14-bundle/NativeAdrenoMetal.bundle" \
  --out-dir "$ROOT/.local/images/elish-clpc-v78-rc" \
  --tag elish-clpc-v78-rc \
  --prune-dead-daemons
echo "=== V78_BUILD_DONE ==="
