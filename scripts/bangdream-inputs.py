import argparse
import copy
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import tomllib


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_text())


def require(ok, field):
    if not ok:
        raise ValueError(f'Input mismatch: {field}')


def ancestor_inputs(edb, original, receipt, before, parent):
    recipe = tomllib.loads((edb / 'release-recipe.toml').read_text())
    require(original['verdict'] == 'PASS' and original['blocks'] == 0, 'EDB25 Stage 1')
    require(recipe['component'].keys() == receipt['components'].keys(), 'EDB25 component set')
    source = original['target']
    artifacts = source['artifacts']
    previous = original['baseline']
    measured = {'baseline-image': digest(edb.parents[1] / 'images' / previous['image']),
                'kernel-image': artifacts['EFI/UniXNU/Payloads/kernel.macho'],
                'gpu-addon': before['artifacts']['Payloads/kernel.macho.gpuaddon'],
                'trust-cache': before['artifacts']['Payloads/kernel.macho.trustcache'],
                'signed-adrenoprobed': before['addon']['bin/adrenoprobed']['sha256'],
                'kernel.macho.adt': before['artifacts']['Payloads/kernel.macho.adt'],
                'scratch-data.img': before['artifacts']['Payloads/scratch-data.img']}
    require(measured['baseline-image'] == previous['image_sha256'], 'EDB25 baseline')
    for key, entry in recipe['input'].items():
        if key not in measured:
            path = (edb / entry['path']).resolve()
            require(path.is_relative_to((edb / 'inputs').resolve()), key)
            measured[key] = digest(path)
        require(measured[key] == entry['sha256'], key)
    referenced = set()
    for key, component in recipe['component'].items():
        record = receipt['components'][key]
        require(record['source_pins'] == component['source_pins'], key + ' revisions')
        require(record['artifact_sha256'] == artifacts[component['path']], key + ' artifact')
        for group in ('scripts', 'patches'):
            ids = component.get(group, [])
            referenced.update(ids)
            require(record[group] == [dict(id=item, sha256=measured[item]) for item in ids], key + ' ' + group)
    require(referenced == measured.keys(), 'EDB25 input coverage')
    config = copy.deepcopy(source['boot_configuration'])
    require(tomllib.loads((edb / 'inputs/scripts/unixnu.toml').read_text()) == config, 'EDB25 boot configuration')
    old_args = config['entry'][0]['args'].split()
    require(list(dict.fromkeys(old_args + parent['args_delta'])) == parent['args'], 'P2 arguments')
    config['entry'][0]['args'] = ' '.join(parent['args'])
    require(config == before['boot_configuration'], 'P2 boot configuration')
    return dict(components=sorted(receipt['components']), inputs=measured, receipt_sha256=digest(edb / 'build-receipt.json'),
                kernel_source='EDB25 Stage 1', boot_args_added=[item for item in parent['args'] if item not in old_args])


def verify_metal(edb, lineage, target):
    report = read(Path('sprints/20261208/hil-run45-metrics/preflight-debug-hil/report.json'))
    historical = report['target']
    require(report['verdict'] == 'PASS' and not report['blocks'] and historical['image_sha256'] ==
            '4686c6c389108827206671188a33fe23083a243b25f089da1b99aa30810eba15', 'Run 45')
    paths = edb.parents[1] / 'passlog-pack'
    reader = paths / 'addon-add-dir.py'
    packer = paths / 'pack-b2-daily-addon.py'
    require(digest(reader) == '1786f7d73d3a5c180c659019a42b8dd1262ebc4f24a35d0b13d203363e455417', 'addon reader')
    rules = {rule['rule']: rule['detail'] for suite in report['suites'].values() for rule in suite
             if rule['verdict'] == 'PASS'}
    require(rules['run27-pack-b2-daily-addon.py'] == 'inputs/run27/pack-b2-daily-addon.py SHA-256 ' + digest(packer),
            'Run 45 Metal verifier')
    verify = runpy.run_path(str(packer))
    source = edb / 'inputs/scripts/r45-gpuaddon.bin'
    require(digest(source) == lineage['inputs']['r45-gpuaddon-source'], 'archived addon')
    bundle = {}
    for key, mode, data in runpy.run_path(str(reader))['read'](source):
        if not key.startswith(verify['METAL_BUNDLE']):
            continue
        identity = dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), mode=oct(mode))
        require(key not in bundle and identity == target['addon'][key] == historical['addon'][key], key)
        bundle[key] = data
    binary = verify['METAL_ADDON_PATH']
    require(set(bundle) == {binary, *(verify['METAL_BUNDLE'] + name for name in verify['METAL_RESOURCES'])},
            'Metal inventory')
    markers = historical['binary_markers']['NativeAdrenoMetal']
    for key, present in markers.items():
        require((key.encode() in bundle[binary]) == present, key)
    cdhash = verify['verify_metal_bundle'](bundle, expect_frontend_publish=markers['BoPublish'])
    require(cdhash == rules['metal.bundle_seal'] == target['cdhashes'][binary], 'Metal resource seal')
    return dict(reference=historical['image_sha256'], files=sorted(bundle), sha256=target['addon'][binary]['sha256'],
                cdhash=cdhash, markers=markers, verifier=digest(packer))


def audit(folder, parent, edb):
    tag = folder.name
    manifest = read(folder / f'{tag}.manifest.json')
    report = read(folder / 'report.json')
    before, after = report['baseline'], report['target']
    xnu = read(folder / f'{tag}.xnu.json')
    image = digest(folder / f'{tag}-debug-hil.img')
    require(image == after['image_sha256'] == manifest['image_sha256'] == xnu['image_sha256'], 'image')
    require(report['recipe_sha256'] == xnu['recipe_sha256'], 'recipe')
    require(before['image_sha256'] == manifest['baseline_sha256'] == parent['image_sha256'], 'parent')
    require(before['artifacts']['kernel'] == parent['kernel_sha256'], 'parent kernel')
    require(after['artifacts']['kernel'] == manifest['kernel_sha256'] == xnu['kernel_sha256'], 'kernel')
    for name, sha in manifest['payload'].items():
        require(after['artifacts'][name.removeprefix('EFI/UniXNU/')] == sha, name)
    require(after['boot_args'] == ' '.join(manifest['args']) == after['boot_configuration']['entry'][0]['args'], 'args')
    original = read(edb / 'stage1-report.json')
    receipt = read(edb / 'build-receipt.json')
    ancestor = digest(edb.parents[1] / 'images' / original['target']['image'])
    require(ancestor == original['target']['image_sha256'] == parent['baseline_sha256'] == receipt['image_sha256'], 'EDB')
    require(digest(edb / 'release-recipe.toml') == original['recipe_sha256'] == receipt['recipe_sha256'], 'EDB recipe')
    lineage = ancestor_inputs(edb, original, receipt, before, parent)
    readback = manifest.get('metal_readback')
    metal = verify_metal(edb, lineage, before if readback else after)
    replacements = {}
    if readback:
        archived = readback['sha256'] == 'b31123a41199a8f0cae0211feea48836ee1ddb2c298694336683522bb4b281c1'
        folder_source = Path('.local/elish-media-probe/readback') if archived else folder / 'readback'
        bundle = folder_source / 'NativeAdrenoMetal.bundle'
        build = read(folder_source / 'build.json')
        require(build == readback['build'], 'readback build')
        for name, sha in build['inputs'].items():
            if name == 'scripts/bangdream-readback-build.py' and 'capture' not in build:
                blob = ('93deae6f5c2993f17f7441c7949b4ade78027d76' if archived else
                        'c4d3822e87dd91eb777badd280d30bc99671da4c')
                source = subprocess.check_output(['git', 'cat-file', 'blob', blob])
                require(hashlib.sha256(source).hexdigest() == sha, name)
            else:
                require(digest(Path(name)) == sha, name)
        subprocess.run(['codesign', '--verify', '--strict', bundle], check=True)
        verifier = edb.parents[1] / 'passlog-pack/pack-b2-daily-addon.py'
        require(digest(verifier) == metal['verifier'], 'Run 45 verifier')
        verify = runpy.run_path(str(verifier))
        files = {}
        for key in metal['files']:
            name = key.removeprefix(verify['METAL_BUNDLE'])
            data = (bundle / name).read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            require(sha == build['files'][name] == after['addon'][key]['sha256'], key)
            files[key] = data
            if sha != before['addon'][key]['sha256']:
                replacements[key] = dict(before['addon'][key], sha256=sha, bytes=len(data))
        require(set(replacements) == {verify['METAL_BUNDLE'] + name for name in
                ('NativeAdrenoMetal', '_CodeSignature/CodeResources', 'gpu-build.json')}, 'Metal changes')
        actual = verify['verify_metal_bundle'](files, expect_frontend_publish=metal['markers']['BoPublish'])
        require(actual == readback['cdhash'] and readback['sha256'] == digest(bundle / 'NativeAdrenoMetal'), 'readback seal')
    inherited = ['Payloads/' + key for key in ('kernel.macho.adt', 'kernel.macho.gpuaddon',
                                              'kernel.macho.trustcache', 'scratch-data.img')]
    for key in inherited:
        require(receipt['components'][key]['artifact_sha256'] == original['target']['artifacts']['EFI/UniXNU/' + key]
                == before['artifacts'][key], key)
    require(manifest['loader']['shim_sha256'] == original['target']['artifacts']['BootShim'], 'BootShim')
    require(manifest['loader']['preserved_modules'] == 111, 'UEFI modules')
    for key in ('launchd', 'j120'):
        require(before[key] == after[key], key)
    audio = manifest['audio_hal']
    reference = Path('.local/images/p1-all-v7/p1-all-v7-debug-hil.img')
    require(digest(reference) == audio['image_sha256'] ==
            'bb398412dd2ad4741927b016b3e8d23cdb6bc087109bed0c2f3adc664dfc3133', 'P1 image')
    hal = 'audio/T970Audio.driver/T970Audio'
    require(before['addon'][hal]['sha256'] == 'c34eb53ec20e3155aa4833673bc5de76750af2d78f1e0d14e7a95be38832f2e3',
            'baseline HAL')
    require(audio['sha256'] == '935c0dac685b75978e88bba1bd02e6d8b20e91226c7257ffe95dcbd3b365e50d'
            and audio['cdhash'] == '4698331447b2768ed450ed7603e19c74239a3c86', 'P1 HAL')
    signed = {**before['cdhashes'], hal: audio['cdhash']}
    capture = manifest.get('metal_capture')
    service = 'bin/adrenoprobed'
    if capture:
        build = Path('.local/elish-media-probe/metal-capture')
        binary = build / 'adrenoprobed'
        receipt = read(build / 'build.json')
        require(receipt == capture['build'] and receipt['original'] == before['addon'][service]['sha256'], 'EDB25 origin')
        require(receipt['sha256'] == digest(binary) == capture['sha256'] and binary.stat().st_size == capture['bytes'],
                'diagnostic service identity')
        for name, sha in receipt['inputs'].items():
            require(digest(Path(name)) == sha, name)
        subprocess.run(['codesign', '--verify', '--strict', binary], check=True)
        signature = subprocess.check_output(['codesign', '-dvvv', binary], stderr=subprocess.STDOUT, text=True)
        require('CDHash=' + capture['cdhash'] in signature.splitlines(), 'diagnostic service signature')
        signed[service] = capture['cdhash']
    if readback:
        signed[verify['METAL_ADDON_PATH']] = readback['cdhash']
    require(after['cdhashes'] == signed, 'signed addon files')
    expected = copy.deepcopy(before['adt'])
    chosen = expected['/chosen']
    require('elish-venus-carveout' not in chosen, 'existing Venus reservation')
    kept = chosen['darwinboot-memory-outside-kept']['value']
    kept['hex'] = struct.pack('<QQ', 0x86e00000, 0x500000).hex() + kept['hex']
    chosen['elish-venus-carveout'] = {'flag': False, 'value': {'hex': '00000000'}}
    require(expected == after['adt'], 'ADT')
    for key, entry in before['addon'].items():
        if key == hal:
            entry = dict(entry, sha256=audio['sha256'], bytes=88176)
        if capture and key == service:
            entry = dict(entry, sha256=capture['sha256'], bytes=capture['bytes'])
        require(after['addon'][key] == replacements.get(key, entry), key)
    added = after['addon'].keys() - before['addon'].keys()
    require(added == manifest['venus'].keys() and len(added) == 13, 'Venus inventory')
    for key in sorted(added):
        entry = after['addon'][key]
        require(key.startswith('firmware/venus/') and entry['mode'] == '0o444'
                and entry['sha256'] == manifest['venus'][key], key)
    previous, current = before['owner_trust'], after['owner_trust']
    cdhash = manifest['media_probe']['cdhash']
    additions = [audio['cdhash'], cdhash]
    if readback:
        additions.append(readback['cdhash'])
    if capture:
        additions.append(capture['cdhash'])
    require(current['modules'][:-len(additions)] == previous['modules'], 'existing trust modules')
    require(len(set(additions)) == len(additions) and not set(additions).intersection(previous['cdhashes'])
            and sorted(current['cdhashes']) == sorted(previous['cdhashes'] + additions), 'diagnostic trust inventory')
    blocked = {suite: [item['rule'] for item in checks if item['verdict'] == 'BLOCK']
               for suite, checks in report['suites'].items()}
    require(sum(map(len, blocked.values())) == report['blocks'], 'block count')
    return dict(image_sha256=image, kernel_sha256=xnu['kernel_sha256'], baseline_sha256=parent['image_sha256'],
                ancestor_sha256=ancestor, ancestor_inputs=lineage, ancestor_payloads=inherited,
                inherited_addon_files=len(before['addon']) - 1 - int(bool(capture)) - len(replacements),
                **({'metal_readback': readback} if readback else {}),
                **({'metal_capture': capture} if capture else {}),
                audio_hal=audio, metal_reference=metal,
                added_firmware=sorted(added), added_cdhash=cdhash, boot_argument_bytes=len(after['boot_args'].encode('ascii')),
                stage1_sha256=digest(folder / 'report.json'), recipe_sha256=report['recipe_sha256'],
                verdict=report['verdict'], blocks=report['blocks'], blocked=blocked)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    result = audit(args.folder, read(Path('.local/p2-work/p2-v3.manifest.json')),
                   Path('.local/dag-bangdream/release/evidence'))
    print(json.dumps(result, indent=2))
    raise SystemExit(int(result['verdict'] != 'PASS' or result['blocks'] != 0))
