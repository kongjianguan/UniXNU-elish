from pathlib import Path
import runpy

root = Path(__file__).resolve().parents[1]
build = runpy.run_path(str(root / 'tools/adrenoprobed/build.py'))['build']
receipt = build(root / '.local/elish-media-probe/metal-capture',
                root / 'scripts/wsl/patches/elish-bangdream-metal.patch',
                (b'NATIVE_METAL_DUMP_CB', b'256:4', b'com.bilibili.star'))
print(receipt['sha256'])
