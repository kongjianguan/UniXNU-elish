import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

root = Path(__file__).resolve().parents[1]
bridge = root / 'drivers/AdrenoMetal/bridge'
sys.path.insert(0, str(bridge))

from metal_bundle import build
import rust_bridge
import turnip


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--display-adaptations', action='store_true')
    parser.add_argument('--keyboard-layout-diagnostics', action='store_true')
    parser.add_argument('--extra-patch', action='append', default=[], type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    local = (root / '.local').resolve()
    if not output.is_relative_to(local) or output == local:
        parser.error('--output 必须位于仓库 .local 目录内')
    disk = root / 'scripts/elish_disk.py'
    with disk.open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for attempt in range(3):
            checked = subprocess.run([sys.executable, '-B', str(disk), '--dry-run', '--peak-mib', '1792'])
            if checked.returncode == 0:
                break
            if attempt == 2:
                raise SystemExit(checked.returncode)
            time.sleep(0.2)
        os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
        os.environ['TMPDIR'] = str(root / '.local/gfx-work')
        patches = [bridge / 'frame-profile.patch', bridge / 'metal-turn-plane.patch',
                   bridge / 'metal-game-metrics.patch']
        if args.display_adaptations:
            patches.extend([bridge / 'metal-app-frames.patch', bridge / 'metal-layer-light.patch',
                            bridge / 'metal-display-pass.patch',bridge / 'metal-encoding.patch'])
        if args.keyboard_layout_diagnostics:
            patches.append(bridge / 'metal-keyboard-layout.patch')
        patches.extend(path.resolve() for path in args.extra_patch)
        receipt = build(output, drawable_store=True, vulkan=turnip.turnip(),
                        rust=rust_bridge.rust_bridge(), extra_patches=patches)
    print(json.dumps(dict(
        output=str(output / 'readback/NativeAdrenoMetal.bundle'),
        NativeAdrenoMetal=receipt['files']['NativeAdrenoMetal'],
        component_cache=receipt['component_cache'],
        timings_ms=receipt['timings_ms'],
    ), ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
