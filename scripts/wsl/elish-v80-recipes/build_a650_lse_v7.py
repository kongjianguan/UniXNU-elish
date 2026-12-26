import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(r'C:\Users\he\.config\alma\scratch\UniXNU-elish')
WORK = ROOT / '.local/win-draw-work'
BASE = WORK / 'sm01'
CPUV3 = WORK / 'cpuv3-01'
SRC_STAGE = WORK / 'a650facts-01'
PREV_STAGE = WORK / 'a650lse-01'
STAGE = WORK / 'a650lse-04'
TOOLCHAIN = BASE / 'toolchain'
VENDOR = BASE / 'vendor'
LLVM = Path(r'D:\tools\mingw64\bin')
MSVC = Path(r'C:\Program Files\Microsoft Visual Studio\18\Community\VC\Tools\MSVC\14.52.37025')
KITS = Path(r'C:\Program Files (x86)\Windows Kits\10\Lib\10.0.26100.0')
LINK = MSVC / 'bin/Hostx64/x64/link.exe'
TARGET = 'aarch64-apple-ios'
LIBRARY = 'libadreno_metal_bridge.a'

cand = SRC_STAGE / 'candidate'
assert cand.exists(), 'a650facts-01/candidate missing'
STAGE.mkdir(parents=True, exist_ok=True)

def rep_once(s: str, old: str, new: str, label: str) -> str:
    c = s.count(old)
    assert c == 1, f'mismatch ({c}) for {label}'
    return s.replace(old, new, 1)

# Add PixelFormat::R16Float + Format::R16_SFLOAT non-mutable UBWC to tiled_target() (fixes Pass 3 linear R16F!)
tex_path = cand / 'translator/crates/metal2vulkan-runtime/src/texture.rs'
tex_text = tex_path.read_text(encoding='utf8')
if 'PixelFormat::R16Float' not in tex_text.split('PixelFormat::RGB10A2Unorm | PixelFormat::R32Float')[1][:120]:
    tex_text = rep_once(
        tex_text,
        '            PixelFormat::RGB10A2Unorm | PixelFormat::R32Float | PixelFormat::R8Unorm | PixelFormat::R8UnormSRGB\n',
        '            PixelFormat::RGB10A2Unorm | PixelFormat::R32Float | PixelFormat::R16Float | PixelFormat::R8Unorm | PixelFormat::R8UnormSRGB\n',
        'add R16Float to tiled_target',
    )
    tex_text = rep_once(
        tex_text,
        '            } else if matches!(plan.format, Format::A2B10G10R10_UNORM_PACK32 | Format::R32_SFLOAT) {\n',
        '            } else if matches!(plan.format, Format::A2B10G10R10_UNORM_PACK32 | Format::R32_SFLOAT | Format::R16_SFLOAT) {\n',
        'narrow R16_SFLOAT view_formats for UBWC',
    )
    tex_path.write_text(tex_text, encoding='utf8', newline='\n')
    print('PATCHED texture.rs (+R16Float UBWC)', flush=True)
else:
    print('texture.rs already has R16Float UBWC', flush=True)

at = (cand / 'translator/crates/metal2vulkan-runtime/src/argument_table.rs').read_text(encoding='utf8')
df_text = (cand / 'translator/crates/metal2vulkan/src/device/driver_facts.rs').read_text(encoding='utf8')
heap_text = (cand / 'translator/crates/metal2vulkan-runtime/src/texture/heap.rs').read_text(encoding='utf8')
lb_text = (cand / 'translator/crates/metal2vulkan-runtime/src/live_bind.rs').read_text(encoding='utf8')
q_text = (cand / 'translator/crates/metal2vulkan-runtime/src/queue.rs').read_text(encoding='utf8')
spec = json.loads((CPUV3 / 'cpuv3/sources.json').read_bytes())
key = hashlib.sha256((hashlib.sha256((df_text + tex_text + heap_text + lb_text + q_text + at + 'armv82a-lse-fatlto-o3-emptyguards-r16f').encode()).hexdigest() + spec['target']).encode()).hexdigest()

air = cand / 'build/adreno-metal-bridge'
sdk = ROOT / '.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk'
temp = STAGE / 'temp'
temp.mkdir(exist_ok=True)
cargo_home = SRC_STAGE / 'cargo-home'
target_dir = PREV_STAGE / 'c'

env = {name: os.environ[name] for name in ('SystemRoot', 'ComSpec', 'PATHEXT', 'USERPROFILE') if name in os.environ}
env.update(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp), **spec['env'])
env.update(
    PATH=os.pathsep.join(map(str, [TOOLCHAIN / 'bin', LINK.parent, LLVM, r'C:\Windows\System32', r'C:\Windows'])),
    LIB=os.pathsep.join(map(str, [MSVC / 'lib/x64', KITS / 'ucrt/x64', KITS / 'um/x64'])),
    CARGO_HOME=str(cargo_home),
    CARGO_NET_OFFLINE='true',
    CARGO_INCREMENTAL='0',
    CARGO_TARGET_DIR=str(target_dir),
    CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER=str(LINK),
    CARGO_PROFILE_RELEASE_LTO='fat',
    CARGO_PROFILE_RELEASE_CODEGEN_UNITS='1',
    CARGO_PROFILE_RELEASE_OPT_LEVEL='3',
    CARGO_PROFILE_RELEASE_DEBUG='0',
    RUSTFLAGS='-C target-feature=+lse,+rcpc,+dotprod,+fp16',
    CFLAGS_aarch64_apple_ios='--target=arm64-apple-ios17.0 -O3 -march=armv8.2-a+lse+rcpc+dotprod',
    RUSTC=str(TOOLCHAIN / 'bin/rustc.exe'),
    SDKROOT=str(sdk),
    NMB_COMPONENT_ID=key[:40],
    NMB_RUNTIME_ID=key[:32],
    NMB_FIXTURE_AIR=str(air / 'runtime_examples.air'),
    NMB_SCANOUT_AIR=str(air / 'scanout_convert.air'),
    NMB_FC_AIR=str(air / 'function_constant.air'),
)
args = [
    str(TOOLCHAIN / 'bin/cargo.exe'),
    '--config', 'source.crates-io.replace-with="vendor"',
    '--config', 'source.vendor.directory="' + VENDOR.as_posix() + '"',
    'build', '--release', '--frozen', '--target', TARGET, '--jobs', '8',
]
print('CARGO_LSE_V7_R16F_BUILD start key=' + key[:32], flush=True)
subprocess.run(args, cwd=str(cand / 'probe'), env=env, check=True)
archive = target_dir / TARGET / 'release' / LIBRARY
out_archive = STAGE / LIBRARY
shutil.copy2(archive, out_archive)
sha = hashlib.sha256(out_archive.read_bytes()).hexdigest()
meta = {'key': key, 'runtime': key[:32], 'component': key[:40], 'sha256': sha, 'bytes': out_archive.stat().st_size, 'archive': str(out_archive)}
(STAGE / 'result.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf8')
print('RUST_LSE_V7_OK', json.dumps(meta), flush=True)
