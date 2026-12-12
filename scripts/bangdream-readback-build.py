import argparse
from pathlib import Path
import runpy

root = Path(__file__).resolve().parents[1]
build = runpy.run_path(str(root / 'drivers/AdrenoMetal/bridge/metal_bundle.py'))['build']
parser = argparse.ArgumentParser()
parser.add_argument('output', type=Path)
mode = parser.add_mutually_exclusive_group()
mode.add_argument('--surface-store', action='store_true')
mode.add_argument('--drawable-store', action='store_true')
args = parser.parse_args()
result = build(args.output, drawable_store=args.drawable_store, surface_store=args.surface_store)
print(result['files']['NativeAdrenoMetal'])
