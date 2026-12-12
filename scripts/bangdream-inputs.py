import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_text())


def require(ok, field):
    if not ok:
        raise ValueError(f'Input mismatch: {field}')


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
    require(after['cdhashes'] == {**before['cdhashes'], hal: audio['cdhash']}, 'signed addon files')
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
        require(after['addon'][key] == entry, key)
    added = after['addon'].keys() - before['addon'].keys()
    require(added == manifest['venus'].keys() and len(added) == 13, 'Venus inventory')
    for key in sorted(added):
        entry = after['addon'][key]
        require(key.startswith('firmware/venus/') and entry['mode'] == '0o444'
                and entry['sha256'] == manifest['venus'][key], key)
    previous, current = before['owner_trust'], after['owner_trust']
    require(current['modules'][:-2] == previous['modules'], 'existing trust modules')
    cdhash = manifest['media_probe']['cdhash']
    additions = [audio['cdhash'], cdhash]
    require(len(set(additions)) == 2 and not set(additions).intersection(previous['cdhashes'])
            and sorted(current['cdhashes']) == sorted(previous['cdhashes'] + additions), 'HAL and MediaProbe')
    blocked = {suite: [item['rule'] for item in checks if item['verdict'] == 'BLOCK']
               for suite, checks in report['suites'].items()}
    require(sum(map(len, blocked.values())) == report['blocks'], 'block count')
    return dict(image_sha256=image, kernel_sha256=xnu['kernel_sha256'], baseline_sha256=parent['image_sha256'],
                ancestor_sha256=ancestor, ancestor_payloads=inherited, inherited_addon_files=len(before['addon']) - 1,
                audio_hal=audio,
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
