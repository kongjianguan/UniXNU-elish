import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tomllib


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_display(tree, device):
    out = tree / 'build/native-legacy-display'
    report = json.loads((out / 'build-report.json').read_text())
    required = {'drivers/GopFramebuffer/NativeLegacyDisplay.cpp', 'kits/elish/LegacyDisplayProbe.cpp'}
    if report['pass'] != 2 or not required.issubset(report['source_sha256']):
        raise ValueError('Missing final display build inputs')
    for name, value in report['source_sha256'].items():
        if not (tree / name).resolve().is_relative_to(device) or digest(tree / name) != value:
            raise ValueError(f'Display input mismatch {name}')
    outputs = dict(compiled_object='NativeLegacyDisplay.o', late_object='NativeLegacyDisplay.late.o',
                   probe_object='LegacyDisplayProbe.o', cpufreq_object='CpuFreqProbe.o',
                   presenter_object='NativeGOPPresenter.late.o', archive='libNativeLegacyDisplay.late.a')
    hashes = {name: digest(out / name) for name in outputs.values()}
    for key, name in outputs.items():
        if hashes[name] != report[key + '_sha256']:
            raise ValueError(f'Display output mismatch {name}')
    return dict(sources=report['source_sha256'], outputs=hashes,
                reference_kernel=report['original_candidate_sha256'], report_sha256=digest(out / 'build-report.json'))


def check(root, manifest_path):
    device = root / 'wifi-ajfix/wt'
    work = device / 'build/elish-v2/ipados-17.7.11-21H461/elish-v2'
    manifest = json.loads(manifest_path.read_text())
    image = Path(manifest['image'])
    if not image.is_file() or digest(image) != manifest['image_sha256']:
        raise ValueError('Image and manifest differ')
    kernel = digest(work / 'kernel/kernel.macho')
    if kernel != manifest['kernel_sha256']:
        raise ValueError('Kernel and manifest differ')
    if 'payload' in manifest and kernel != manifest['payload']['EFI/UniXNU/Payloads/kernel.macho']:
        raise ValueError('Packed kernel differs from build output')
    stamp = work / 'xnu-inputs.json'
    recorded = json.loads(stamp.read_text())
    source = work / 'tree/.cache/xnu-work'
    head = subprocess.check_output(['git', '-C', source, 'rev-parse', 'HEAD'], text=True).strip()
    if head != recorded['commit']:
        raise ValueError('XNU revision mismatch')
    paths = (work / 'xnu-patches.list').read_text().splitlines()
    if not paths or len(paths) != len(set(paths)) or paths != [row['path'] for row in recorded['patches']]:
        raise ValueError('Ordered XNU inputs differ from build stamp')
    recipe_path = device / 'release-recipe.toml'
    recipe = tomllib.loads(recipe_path.read_text())
    expected = recipe['component']['kernel']
    names = {}
    for key in expected['patches']:
        name = Path(recipe['input'][key].get('path', key + '.patch')).name
        if name in names:
            raise ValueError(f'Ambiguous patch name in recipe: {name}')
        names[name] = key
    patches = []
    for row in recorded['patches']:
        path = Path(row['path'])
        if not path.is_absolute() or path.resolve() != path or path.suffix != '.patch' or digest(path) != row['sha256']:
            raise ValueError(f'Unverified XNU input {path}')
        patches.append(dict(id=names.get(path.name, path.stem), path=str(path.relative_to(root)), sha256=row['sha256']))
    if head != expected['source_pins']['xnu']:
        raise ValueError('Recipe XNU revision mismatch')
    ids = [row['id'] for row in patches]
    if len(ids) != len(set(ids)):
        raise ValueError('Ambiguous XNU patch names')
    common = [key for key in expected['patches'] if key in ids]
    debug_header = digest(source / 'bsd/kern/elish_debug_device.inc')
    if debug_header != digest(device / 'build/elish_debug_device.inc'):
        raise ValueError('XNU and device debug header differ')
    if 'appsync' in manifest:
        kernel_blob = (work / 'kernel/kernel.macho').read_bytes()
        if b'[appsync-runtime]' not in kernel_blob or b'[appsync-trust]' not in kernel_blob:
            raise ValueError('AppSync kernel probes missing from built kernel')
        if 'appsync=1' not in manifest.get('args', []) or 'gpu-addon=1' not in manifest.get('args', []):
            raise ValueError('AppSync boot arguments missing from manifest')
        app = manifest['appsync']
        if app.get('verification', {}).get('image_sha256') != manifest['image_sha256']:
            raise ValueError('AppSync readback differs from final image')
        if not app.get('trust_cdhashes') or not app.get('trust_original_module_sha256'):
            raise ValueError('AppSync trust cache metadata is incomplete')
    return dict(scope='xnu_and_display', image_sha256=manifest['image_sha256'], kernel_sha256=kernel,
                display=check_display(work / 'tree', device), debug_header_sha256=debug_header,
                xnu_commit=head, stamp_sha256=digest(stamp), patches=patches,
                recipe_sha256=digest(recipe_path),
                common_order_matches=common == [key for key in ids if key in common],
                additional=[key for key in ids if key not in common],
                changed=[row['id'] for row in patches if row['id'] in common and
                         row['sha256'] != recipe['input'][row['id']]['sha256']],
                outside_xnu_list=[key for key in expected['patches'] if key not in ids])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args()
    result = check(args.root.resolve(), args.manifest.resolve())
    print(json.dumps(result, indent=2))
