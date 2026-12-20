import hashlib
import json

from macho_sign import ROOT, require


STAGE = ROOT / '.local/win-draw-work/fp16-02'
CRATES = {'offset': 'CsgK43EX0Kain_', 'fp16': 'Cs4tYd9WgbKMb_'}
PATCHES = (
    'drivers/AdrenoMetal/bridge/translator-a650-fp16.patch',
    'drivers/AdrenoMetal/bridge/translator-a650-fp16-runtime.patch',
)
PATCH_SHA256 = (
    '3a85afb0c893ef4ea01ccbd8b9dc13a819b743c393619d733f6d772d35e45bf9',
    'c76f079acf918fadc7ab238533fe0f663c482d13dc54deb906738cf2fbcb9ad8',
)
OLD = '.local/gfx-work/rust-3f789dc633b279cc/'
LABELS = ('win-fp16-offset-01', 'win-fp16-a650-01')
PINS = {
    'offset': ('o', '31a460e7b761b6508033eb9bdb59349cc3d137dc3787707b856deb06b5f3f732',
               '4668f7526551a13f656188d210c844339878a3c88a619de7f62fb70e87b81a26'),
    'fp16': ('f', '3df96dcb4ed907ea41c7b1b595385627113feba0eb0e61a75a6c97bd7266a6c7',
             'c8a33bfb895830bcf02ff86fbaa4e7ec1dc0992d9f137ae6870f4289ca8df716'),
}


def identity(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def checked(path, sha):
    require(path.resolve(strict=True) == path and path.is_relative_to(ROOT), 'Rust input path')
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == sha, 'Rust input changed: ' + path.name)
    return data


def bind_rust(inputs, mode, patches):
    require(mode in PINS, 'unexpected Windows Rust mode')
    cache, sources_sha, receipt_sha = PINS[mode]
    prefix = STAGE / mode
    source, receipt = prefix / 'sources.json', prefix / 'result.json'
    spec = json.loads(checked(source, sources_sha))
    result = json.loads(checked(receipt, receipt_sha))
    require(result['key'] == identity(spec) and spec['target'] == 'aarch64-apple-ios' and
            spec['patches'] == [str(path.relative_to(ROOT)) for path in patches], 'Rust profile')
    archive = STAGE / cache / spec['target'] / 'release/libadreno_metal_bridge.a'
    data = checked(archive, result['sha256'])
    require(len(data) == result['bytes'] and result['key'][:32].encode() in data, 'Rust identity')
    for name in ('sources.json', 'result.json'):
        checked(ROOT / (OLD + name), inputs.pop(OLD + name))
    for name, value in spec['inputs'].items():
        checked(ROOT / name, value)
        require(inputs.setdefault(name, value) == value, 'Rust patch mismatch')
    for path, value in ((source, sources_sha), (receipt, receipt_sha), (archive, result['sha256'])):
        inputs[str(path.relative_to(ROOT))] = value
    return archive, result


def compare(control, trial):
    require((control['mode'], trial['mode']) == ('offset', 'fp16'), 'unexpected pair')
    for name in ('compiler', 'reference', 'driver', 'patches', 'sources'):
        require(control[name] == trial[name], 'unrelated change: ' + name)
    common = []
    for record in (control, trial):
        mode = record['mode']
        cache, sources_sha, result_sha = PINS[mode]
        inputs = dict(record['inputs'])
        prefix = STAGE / mode
        result = json.loads(checked(prefix / 'result.json', result_sha))
        require(record['rust'] == result['sha256'], 'archive mismatch')
        for path, value in ((prefix / 'sources.json', sources_sha), (prefix / 'result.json', result_sha),
                            (STAGE / cache / 'aarch64-apple-ios/release/libadreno_metal_bridge.a', record['rust'])):
            require(inputs.pop(str(path.relative_to(ROOT))) == value, 'Rust binding')
        common.append(inputs)
    expected_delta = dict(zip(PATCHES, PATCH_SHA256, strict=True))
    require(all(name not in common[0] for name in PATCHES) and common[1] == common[0] | expected_delta,
            'unexpected input delta')
    require(control['files'].keys() == trial['files'].keys() and
            {name for name in control['files'] if control['files'][name] != trial['files'][name]} ==
            {'NativeAdrenoMetal', '_CodeSignature/CodeResources', 'gpu-build.json'}, 'bundle delta')
