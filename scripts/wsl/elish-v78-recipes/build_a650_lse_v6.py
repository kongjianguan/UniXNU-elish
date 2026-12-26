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
STAGE = WORK / 'a650lse-03'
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
bak = WORK / 'a650lse-02/backups'

def rep_once(s: str, old: str, new: str, label: str) -> str:
    c = s.count(old)
    assert c == 1, f'mismatch ({c}) for {label}'
    return s.replace(old, new, 1)

# Start from clean a650lse-01 baseline (SET_ASIDE=31, RECENT_SHAPES=16, CARRIES=64)
# and apply ONLY zero-memory-bloat empty-map fast-path guards in argument_table.rs!
at_path = cand / 'translator/crates/metal2vulkan-runtime/src/argument_table.rs'
at = (bak / 'translator_crates_metal2vulkan-runtime_src_argument_table.rs').read_text(encoding='utf8')

at = rep_once(
    at,
    'fn set_entry<T>(table: &mut BTreeMap<u32, T>, index: u32, value: Option<T>) -> Option<T> {\n'
    '    match value {\n'
    '        Some(value) => table.insert(index, value),\n'
    '        None => table.remove(&index),\n'
    '    }\n'
    '}',
    '#[inline]\n'
    'fn set_entry<T>(table: &mut BTreeMap<u32, T>, index: u32, value: Option<T>) -> Option<T> {\n'
    '    match value {\n'
    '        Some(value) => table.insert(index, value),\n'
    '        None => if table.is_empty() { None } else { table.remove(&index) },\n'
    '    }\n'
    '}',
    'set_entry empty guard',
)
at = rep_once(
    at,
    '    fn binds_buffer(&self, index: u32, buffer: &Buffer) -> bool {\n'
    '        (self.buffers.get(&index)).is_some_and(|(bound, _)| bound == buffer)\n'
    '            && !self.function_tables.contains_key(&index)\n'
    '    }',
    '    #[inline]\n'
    '    fn binds_buffer(&self, index: u32, buffer: &Buffer) -> bool {\n'
    '        (self.buffers.get(&index)).is_some_and(|(bound, _)| bound == buffer)\n'
    '            && (self.function_tables.is_empty() || !self.function_tables.contains_key(&index))\n'
    '    }',
    'binds_buffer empty guard',
)
at = rep_once(
    at,
    '    fn holds_buffer(\n'
    '        &self,\n'
    '        index: u32,\n'
    '        (buffer, offset): (Option<&Buffer>, u64),\n'
    '        stride: Option<u32>,\n'
    '    ) -> bool {\n'
    '        let bound = (self.buffers.get(&index)).map(|(bound, at)| (bound, *at));\n'
    '        bound == buffer.map(|buffer| (buffer, offset))\n'
    '            && self.attribute_strides.get(&index).copied() == stride\n'
    '            && !self.function_tables.contains_key(&index)\n'
    '            && !self.null_tables.contains(&index)\n'
    '            && !self.bytes.contains_key(&index)\n'
    '    }',
    '    #[inline]\n'
    '    fn holds_buffer(\n'
    '        &self,\n'
    '        index: u32,\n'
    '        (buffer, offset): (Option<&Buffer>, u64),\n'
    '        stride: Option<u32>,\n'
    '    ) -> bool {\n'
    '        let bound = (self.buffers.get(&index)).map(|(bound, at)| (bound, *at));\n'
    '        bound == buffer.map(|buffer| (buffer, offset))\n'
    '            && (if self.attribute_strides.is_empty() { None } else { self.attribute_strides.get(&index).copied() }) == stride\n'
    '            && (self.function_tables.is_empty() || !self.function_tables.contains_key(&index))\n'
    '            && (self.null_tables.is_empty() || !self.null_tables.contains(&index))\n'
    '            && (self.bytes.is_empty() || !self.bytes.contains_key(&index))\n'
    '    }',
    'holds_buffer empty guards',
)
at = rep_once(
    at,
    '        let replaced = set_handle(&mut self.buffers, index, buffer, offset);\n'
    '        set_entry(&mut self.attribute_strides, index, stride);\n'
    '        self.function_tables.remove(&index);\n'
    '        self.null_tables.remove(&index);\n'
    '        self.bytes.remove(&index);',
    '        let replaced = set_handle(&mut self.buffers, index, buffer, offset);\n'
    '        set_entry(&mut self.attribute_strides, index, stride);\n'
    '        if !self.function_tables.is_empty() { self.function_tables.remove(&index); }\n'
    '        if !self.null_tables.is_empty() { self.null_tables.remove(&index); }\n'
    '        if !self.bytes.is_empty() { self.bytes.remove(&index); }',
    'bind_buffer empty guards',
)
at = rep_once(
    at,
    '            let replaced = set_handle(&mut self.buffers, index, *buffer, offset);\n'
    '            set_entry(&mut self.attribute_strides, index, stride);\n'
    '            self.function_tables.remove(&index);\n'
    '            self.null_tables.remove(&index);\n'
    '            self.bytes.remove(&index);',
    '            let replaced = set_handle(&mut self.buffers, index, *buffer, offset);\n'
    '            set_entry(&mut self.attribute_strides, index, stride);\n'
    '            if !self.function_tables.is_empty() { self.function_tables.remove(&index); }\n'
    '            if !self.null_tables.is_empty() { self.null_tables.remove(&index); }\n'
    '            if !self.bytes.is_empty() { self.bytes.remove(&index); }',
    'set_buffers_with_strides empty guards',
)
at = rep_once(
    at,
    '        let same = !self.bytes.contains_key(&index)\n'
    '            && !self.function_tables.contains_key(&index)\n'
    '            && self.buffers.contains_key(&index);\n'
    '        self.changed_as(SlotClass::Buffer, index..index.saturating_add(1), same);\n'
    '        check_index(call, index, BUFFER_SLOTS)?;\n'
    '        if let Some(len) = self.bytes.get(&index).map(|bytes| bytes.len) {',
    '        let same = (self.bytes.is_empty() || !self.bytes.contains_key(&index))\n'
    '            && (self.function_tables.is_empty() || !self.function_tables.contains_key(&index))\n'
    '            && self.buffers.contains_key(&index);\n'
    '        self.changed_as(SlotClass::Buffer, index..index.saturating_add(1), same);\n'
    '        check_index(call, index, BUFFER_SLOTS)?;\n'
    '        if let Some(len) = (!self.bytes.is_empty()).then(|| self.bytes.get(&index)).flatten().map(|bytes| bytes.len) {',
    'move_buffer_offset empty guards',
)
at = rep_once(
    at,
    '        if self.function_tables.remove(&index).is_some() {',
    '        if !self.function_tables.is_empty() && self.function_tables.remove(&index).is_some() {',
    'move_buffer_offset ftables empty guard',
)
at = rep_once(
    at,
    '            match texture {\n'
    '                Some(texture) if texture.is_memoryless() => self.memoryless.insert(index),\n'
    '                _ => self.memoryless.remove(&index),\n'
    '            };',
    '            match texture {\n'
    '                Some(texture) if texture.is_memoryless() => { self.memoryless.insert(index); }\n'
    '                _ => if !self.memoryless.is_empty() { self.memoryless.remove(&index); },\n'
    '            };',
    'set_textures memoryless empty guard',
)
old_st = '        let stride = self.attribute_strides.get(&index).copied();'
assert at.count(old_st) == 5, f'stride count={at.count(old_st)}'
at = at.replace(old_st, '        let stride = if self.attribute_strides.is_empty() { None } else { self.attribute_strides.get(&index).copied() };')
at_path.write_text(at, encoding='utf8', newline='\n')

df_text = (cand / 'translator/crates/metal2vulkan/src/device/driver_facts.rs').read_text(encoding='utf8')
tex_text = (cand / 'translator/crates/metal2vulkan-runtime/src/texture.rs').read_text(encoding='utf8')
heap_text = (cand / 'translator/crates/metal2vulkan-runtime/src/texture/heap.rs').read_text(encoding='utf8')
lb_text = (cand / 'translator/crates/metal2vulkan-runtime/src/live_bind.rs').read_text(encoding='utf8')
q_text = (cand / 'translator/crates/metal2vulkan-runtime/src/queue.rs').read_text(encoding='utf8')
spec = json.loads((CPUV3 / 'cpuv3/sources.json').read_bytes())
key = hashlib.sha256((hashlib.sha256((df_text + tex_text + heap_text + lb_text + q_text + at + 'armv82a-lse-fatlto-o3-emptyguards').encode()).hexdigest() + spec['target']).encode()).hexdigest()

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
print('CARGO_LSE_V6_EMPTYGUARDS_BUILD start key=' + key[:32], flush=True)
subprocess.run(args, cwd=str(cand / 'probe'), env=env, check=True)
archive = target_dir / TARGET / 'release' / LIBRARY
out_archive = STAGE / LIBRARY
shutil.copy2(archive, out_archive)
sha = hashlib.sha256(out_archive.read_bytes()).hexdigest()
meta = {'key': key, 'runtime': key[:32], 'component': key[:40], 'sha256': sha, 'bytes': out_archive.stat().st_size, 'archive': str(out_archive)}
(STAGE / 'result.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf8')
print('RUST_LSE_V6_OK', json.dumps(meta), flush=True)
