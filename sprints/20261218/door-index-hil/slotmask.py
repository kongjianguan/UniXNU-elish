import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'scripts/wsl'))
from door_inputs import DONOR, REPLAY, check, digest, read, reserve


PROFILE = REPLAY['PROFILE']
DOOR = PROFILE['door_profile']
SOURCES = PROFILE['sources']
PATCH = DOOR.bridge / 'translator-slotmask.patch'
TARGET = 'translator/crates/metal2vulkan-runtime/src/render/draw_again/rebound.rs'
TYPES = 'translator/crates/metal2vulkan/src/pipeline/sym.rs'
RUST = ROOT / '.local/gfx-work/rust-3f789dc633b279cc/sources.json'


def configuration(mode):
    saved = DOOR.rust_bridge.patches
    DOOR.rust_bridge.patches = saved.copy()
    try:
        stages, metal = DOOR.configure(mode)
        return metal, DOOR.aspect_inputs(stages)[0], DOOR.rust_bridge.patches
    finally:
        DOOR.rust_bridge.patches = saved


def inputs(stage):
    check(digest(RUST) == '78aa849ffd5d85f5b24d3f8a9efbc0120306112081216b976069efb999838dd3', 'Rust inventory')
    rust = read(RUST)
    baseline = configuration('offset')
    candidate = configuration('slotmask')
    check(candidate[:2] == baseline[:2] and candidate[2] == baseline[2] + [PATCH], 'not an isolated Rust patch')
    check([str(path.relative_to(ROOT)) for path in baseline[2]] == rust['patches'], 'baseline order')
    for name, expected in rust['inputs'].items():
        PROFILE['checked'](ROOT, name, expected)
    check(SOURCES.patch_targets(PATCH) == [TARGET] and all(TARGET not in SOURCES.patch_targets(path)
          for path in baseline[2]), 'overlapping Rust patches')
    lock = read(PROFILE['checked'](ROOT, 'scripts/upstream/graphics.lock.json', PROFILE['LOCK_SHA']))
    translator = lock['sources']['translator']
    archive = PROFILE['checked'](DONOR, translator['archive'], translator['archive_sha256'])
    wanted = {name.removeprefix('translator/') for name in (TARGET, TYPES)}
    check(SOURCES.extract_archive(archive, wanted, stage / 'translator') == wanted, 'incomplete archive')
    for name in (TARGET, TYPES):
        PROFILE['checked'](stage, name, rust['compiled_sources'][name])
    original = (stage / TARGET).read_text()
    SOURCES.apply_patch(stage, PATCH)
    changed = (stage / TARGET).read_text()
    check(original != changed, 'unchanged source')
    return original, changed, (stage / TYPES).read_text()


def extract(source, first, last):
    start = source.index(first)
    return source[start:source.index(last, start)]


def fixture(original, changed, types):
    pieces = []
    for name in ('enum Stage', 'enum SlotClass', 'struct SlotRef'):
        body = extract(types, 'pub ' + name + ' {', '\n}')
        pieces.append('#[derive(Clone, Copy, Debug, PartialEq, Eq)]\n' + body + '\n}')
    for name, source in [('control', original), ('candidate', changed)]:
        check(source.count('changed.add(') == 1 and
              'let stages = [Stage::Vertex, Stage::Fragment, Stage::Object, Stage::Mesh];' in source, 'stage order')
        limit = extract(source, 'const SLOTS:', ';') + ';'
        body = extract(source, 'struct Changed {', '\n}\n\n/// What a draw rebound worked') + '\n}'
        loop = extract(source, 'let since = table.changed_since(under).ok_or(ArgumentsStop::Unlisted)?;',
                       '\n        }\n        // A texture or sampler changed:').split('\n', 1)[1]
        pieces.extend([f'mod {name} {{ use super::*;', limit, body,
                       'pub fn run(tables: &Tables) -> Result<Snapshot, ArgumentsStop> {',
                       'let mut changed = Changed::new();',
                       'for (stage, entries) in STAGES.into_iter().zip(tables) {',
                       'let since = entries.iter().copied();', loop, '}', 'assert!(changed.shape.is_none());',
                       'Ok(snapshot(changed.list(), changed.offsets, changed.whole, changed.moved, changed.images(),',
                       'changed.moved_alone(0), changed.moved_alone(63), changed.moved_alone(64)))', '}', '}'])
    return '\n'.join(pieces) + '\n' + (HERE / 'slotmask.rs').read_text()


def compile_pair(stage, code):
    rust = ['rustup', 'run', '1.100.0', 'rustc', '--edition=2021', '-Dwarnings', '-O', '-C', 'codegen-units=1', '-']
    executable, obj = stage / 'equivalence', stage / 'probes.o'
    subprocess.run([*rust, '-o', executable], cwd=stage, input=code.encode(), check=True)
    subprocess.run([executable], cwd=stage, check=True)
    subprocess.run([*rust, '--target=aarch64-apple-ios', '--crate-type=lib', '--emit=obj', '-o', obj],
                   input=code.encode(), cwd=stage, check=True, env=os.environ | {'IPHONEOS_DEPLOYMENT_TARGET': '17.0'})
    dump = subprocess.check_output(['llvm-objdump-20', '-d', '--no-show-raw-insn', obj], text=True)
    check('file format mach-o arm64' in dump, 'not an iOS arm64 object')
    stats = {}
    for name in ('control', 'candidate'):
        section = dump.split(f'<_{name}>:\n')[1].split('\n\n')[0]
        instructions = [line for line in section.splitlines() if re.match(r'\s*[0-9a-f]+:', line)]
        check(instructions, 'missing ARM64 function')
        check(re.search(r'\bldurb\s+w\d+, \[x\d+, #-0x1\]', section), 'missing full slot comparison')
        if name == 'candidate':
            for pattern in (r'cmp\s+w\d+, #0x80\b', r'cmp\s+w\d+, #0x40\b', r'lsl\s+x\d+, x\d+, x\d+',
                            r'tst\s+x\d+, x\d+', r'orr\s+x\d+, x\d+, x\d+'):
                check(re.search(pattern, section), 'missing mask operation: ' + pattern)
        stats[name] = len(instructions)
    return dict(arm64_instructions=stats, object_sha256=digest(obj), host_sha256=digest(executable))


if __name__ == '__main__':
    with reserve():
        stage = Path(tempfile.mkdtemp(dir=os.environ['TMPDIR'], prefix='slotmask-'))
        print(stage.relative_to(ROOT), flush=True)
        original, changed, types = inputs(stage)
        result = compile_pair(stage, fixture(original, changed, types))
        print(json.dumps(dict(result, patch=digest(PATCH), source=digest(stage / TARGET)), indent=2))
