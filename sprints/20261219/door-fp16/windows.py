import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tarfile
import zipfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / '.local/win-draw-work'
BASE = WORK / 'sm01'
STAGE = WORK / 'fp16-01'
OUT = STAGE / 'build'
MESA = STAGE / 'mesa'
TOOLS = STAGE / 'tools'
GIT = 'C:/Program Files/Git/cmd/git.exe'
NATIVE = runpy.run_path(str(ROOT / 'sprints/20261218/door-slotmask/native.py'))
check, checked, digest = (NATIVE[name] for name in ('require', 'checked', 'digest'))


def run(*command, **kwargs):
    subprocess.run(command, check=True, **kwargs)


def tools(sequence):
    blob = STAGE / 'win_flex_bison-2.5.26.zip'
    if not blob.exists():
        run('curl.exe', '-q', '--proxy', 'http://127.0.0.1:7890', '-fsSL', '--retry', '2', '-o', blob,
            'https://github.com/lexxmark/winflexbison/releases/download/v2.5.26/' + blob.name)
    checked(blob, 'd6b348e63ef2a1101298ace92f70db4ce917af9ac85afd4e822bea9aa7f9e18a')
    if not (TOOLS / 'win_bison.exe').exists():
        with zipfile.ZipFile(blob) as archive:
            archive.extractall(TOOLS)
    if not (TOOLS / 'python/mesonbuild').exists():
        run(sys.executable, '-B', '-m', 'pip', 'install', '--no-cache-dir', '--no-compile', '--only-binary=:all:',
            '--disable-pip-version-check', '--target', TOOLS / 'python', '--proxy', 'http://127.0.0.1:7890',
            'meson==1.9.1', 'mako==1.3.10', 'ply==3.11', 'MarkupSafe==3.0.3', 'PyYAML==6.0.3', 'packaging==25.0')


def apply(directory, patch):
    run(GIT, '-c', 'core.autocrlf=false', '-c', 'core.eol=lf', 'apply', '--whitespace=nowarn',
        '--directory=' + directory.relative_to(ROOT).as_posix(), patch, cwd=ROOT)


def mesa_sources(sequence):
    archive = ROOT / '.local/dag-bangdream/turnip-build/mesa-85fda3.tar.gz'
    checked(archive, '44457ab703f3141ca699095f2f4e0c6e4259f86b005d2ade0b41b14b8e751b0f')
    if not MESA.exists():
        MESA.mkdir()
        with tarfile.open(archive, 'r|gz') as stream:
            for entry in stream:
                if not entry.isfile():
                    continue
                name = entry.name.split('/', 1)[1]
                if not name.startswith(('src/', 'include/', 'bin/', 'subprojects/')) and '/' in name:
                    continue
                path = NATIVE['safe'](MESA, name)
                path.parent.mkdir(exist_ok=True, parents=True)
                with path.open('xb') as output:
                    shutil.copyfileobj(stream.extractfile(entry), output)
        for item in sequence:
            apply(MESA, checked(ROOT / item['path'], item['sha256']))
    table = {}
    for name in sorted({name for item in sequence for name in item['targets']}):
        path = MESA / name
        data = path.read_bytes()
        canonical = data.replace(b'\r\n', b'\n')
        if canonical != data:
            check(canonical == (WORK / 'upstream-fw95wbns/current/turnip' / name).read_bytes(), name)
            path.write_bytes(canonical)
        table[name] = digest(path)
    check(hashlib.sha256(json.dumps(table, sort_keys=True).encode()).hexdigest() ==
          '634fb7e99655a351b581b4b516139bf75aecaf15a80a05ff9e7109ea137634dc', 'Turnip')


def mesa(sequence):
    mesa_sources(sequence)
    if not (OUT / 'build.ninja').exists():
        run(sys.executable, '-B', '-m', 'mesonbuild.mesonmain', 'setup', OUT, MESA, '--buildtype=release',
            '--wrap-mode=nodownload', '-Db_ndebug=true', '-Doptimization=1', '-Dgallium-drivers=',
            '-Dvulkan-drivers=', '-Dtools=freedreno', '-Dplatforms=', '-Dopengl=false', '-Dgles1=disabled',
            '-Dgles2=disabled', '-Dglx=disabled', '-Degl=disabled', '-Dgbm=disabled', '-Dllvm=disabled',
            '-Dzlib=disabled', '-Dzstd=disabled', '-Dbuild-tests=false', '-Dshader-cache=disabled')
    graph = (OUT / 'build.ninja').read_text()
    capture = ' src/freedreno/common/libfreedreno_common.a.p/freedreno_rd_output.c.obj'
    check(graph.count(capture) >= 2, 'capture target')
    graph = re.sub(r'(?m)^(build src/freedreno/common/libfreedreno_common.a: .*)$',
                   lambda match: match[1].replace(capture, ''), graph)
    probe = 'src/freedreno/ir3/ir3_disasm.exe'
    graph = graph.replace('../mesa/src/freedreno/ir3/tests/disasm.c', (HERE / 'compile.c').as_posix().replace(':', '$:'))
    graph = graph.replace('"src/freedreno/ir3/libfreedreno_ir3.a"',
                          '"src/compiler/spirv/libvtn.a" "src/freedreno/ir3/libfreedreno_ir3.a"')
    graph = re.sub(r'(?m)^(build src/freedreno/[^:]+(?:ir3_shader|ir3_disk_cache|ir3-isa|ir3_lexer|ir3_parser)\.c\.obj:.*\n(?: .*\n){2} ARGS = )',
                   lambda match: match[1] + '-include "' + (HERE / 'host.h').as_posix() + '" ', graph)
    check('host.h' in graph and 'compile.c' in graph, 'IR3 host graph')
    (OUT / 'host.ninja').write_text(graph)
    for target in ['src/compiler/spirv/libvtn.a', probe]:
        run('ninja.exe', '-j6', '-k0', '-C', OUT, '-f', 'host.ninja', target)


def translator(sequence, mode):
    baseline = json.loads(checked(BASE / 'baseline.json', 'a3762c254f829af915dbb84e2f0be56978483b252430431d6d09c28cf201450a').read_bytes())
    checked(BASE / 'toolchain.json', NATIVE['TOOLS'])
    cargo = BASE / 'toolchain/bin/cargo.exe'
    link = NATIVE['LINK']
    checked(link, NATIVE['EXTERNAL'][link])
    kits = NATIVE['KITS']
    env = os.environ | dict(CARGO_INCREMENTAL='0', CARGO_PROFILE_DEV_DEBUG='0', CARGO_NET_OFFLINE='true',
                            CARGO_HOME=str(STAGE / 'cargo'), CARGO_TARGET_DIR=str(STAGE / ('target-' + mode)),
                            CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER=str(link),
                            LIB=os.pathsep.join(map(str, [NATIVE['MSVC'] / 'lib/x64', kits / 'ucrt/x64', kits / 'um/x64'])),
                            PATH=os.pathsep.join([str(cargo.parent), str(link.parent), os.environ['PATH']]))
    source = STAGE / mode
    patch = ROOT / 'drivers/AdrenoMetal/bridge/translator-a650-fp16.patch'
    if mode == 'fp16':
        source = source / digest(patch)[:16]
    fresh = not source.exists()
    for name, value in baseline['compiled_sources'].items():
        if name == 'translator/Cargo.toml' or name.startswith(('translator/crates/metal2vulkan/', 'translator/crates/metal2vulkan-air/')):
            path = NATIVE['safe'](source, name)
            if not path.exists():
                path.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(checked(BASE / 'src' / name, value), path)
            if fresh or mode == 'offset':
                checked(path, value)
    if mode == 'fp16':
        if fresh:
            apply(source, patch)
        run(GIT, 'apply', '--check', '--reverse', '--directory=' + source.relative_to(ROOT).as_posix(), patch, cwd=ROOT)
    inventory = {path.relative_to(source).as_posix(): digest(path) for path in source.rglob('*') if path.is_file()}
    NATIVE['save'](STAGE / (source.name + '.json'), inventory)
    cli = STAGE / ('cli-' + mode)
    cli.mkdir(exist_ok=True)
    (cli / 'Cargo.toml').write_text((HERE / 'cli.toml').read_text().replace('@MODE@', source.relative_to(STAGE).as_posix()))
    run(cargo, '--config', 'source.crates-io.replace-with="vendor"', '--config',
        f'source.vendor.directory="{(BASE / "vendor").as_posix()}"', 'build', '--offline', '--jobs', '4', cwd=cli, env=env)


def environment():
    check(len(sys.argv) > 1 and ROOT == Path.cwd() and ROOT.drive == 'C:' and STAGE.resolve() == STAGE, 'host')
    STAGE.mkdir(exist_ok=True)
    keep = {name: os.environ[name] for name in ('SystemRoot', 'ComSpec', 'PATHEXT', 'USERPROFILE')}
    os.environ.clear()
    os.environ.update(keep, TEMP=str(STAGE), TMP=str(STAGE), TMPDIR=str(STAGE), PYTHONDONTWRITEBYTECODE='1',
                      PYTHONPATH=str(TOOLS / 'python'), PYTHONUTF8='1', MESA_SHADER_CACHE_DISABLE='true',
                      CC='gcc', CXX='g++', GIT_OPTIONAL_LOCKS='0',
                      PATH=os.pathsep.join(map(str, [TOOLS, TOOLS / 'python/bin', Path(sys.executable).parent,
                                                     NATIVE['LLVM'], 'D:/VulkanSDK/1.4.350.0/Bin', 'C:/Windows/System32',
                                                     'C:/Windows'])))


if __name__ == '__main__':
    sequence = json.load(sys.stdin)
    check(len(sequence) == 49, 'reservation input')
    environment()
    for action in sys.argv[1:]:
        print(action, flush=True)
        if action in ('offset', 'fp16'):
            translator(sequence, action)
        elif action in ('spirv', 'compare'):
            runpy.run_path(str(HERE / 'shader.py'))['compare'](action == 'compare')
        else:
            {'tools': tools, 'mesa': mesa}[action](sequence)
