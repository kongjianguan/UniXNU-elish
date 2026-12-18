import hashlib
import json

from macho_sign import ROOT, require


STAGE = ROOT / '.local/win-draw-work/sm01'
CRATES = {'offset': 'Cs16nPVvFtp0B_', 'slotmask': 'CsXudDXxGzS0_'}
PATCH = 'drivers/AdrenoMetal/bridge/translator-slotmask.patch'
OLD = '.local/gfx-work/rust-3f789dc633b279cc/'
LABELS = ('win-mask-offset-01', 'win-mask-slotmask-01')
PINS = {
    'offset': ('o', '31a460e7b761b6508033eb9bdb59349cc3d137dc3787707b856deb06b5f3f732',
               '131437168c6f016a6658d91ecc19b1f02392fd1d7584e6a72fad6da76b496872'),
    'slotmask': ('s', '204e34c0221d0a72e0a798897940094775c8944b10e105116aafe9ca08df6e94',
                 'f46ec79689f82c1f35681a4cf084a83b6df9ba0a0baac46a01fe011f7c2168c4'),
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
    require((control['mode'], trial['mode']) == ('offset', 'slotmask'), 'unexpected pair')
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
    require(PATCH not in common[0] and common[1] == common[0] | {PATCH: 'e8c784d84394d196c12d3124e4267662c20a662956b94fa1c1137bdaa1758433'},
            'unexpected input delta')
    require(control['files'].keys() == trial['files'].keys() and
            {name for name in control['files'] if control['files'][name] != trial['files'][name]} ==
            {'NativeAdrenoMetal', '_CodeSignature/CodeResources', 'gpu-build.json'}, 'bundle delta')
