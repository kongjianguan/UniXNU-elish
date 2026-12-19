import hashlib
import json

from macho_sign import ROOT, require


STAGE = ROOT / '.local/win-draw-work/sm02'
CRATES = {'offset': 'CscazHoMXsAbr_', 'unsafeoff': 'Cs6YwqSF29MMf_'}
PATCH = 'drivers/AdrenoMetal/bridge/translator-unsafeoff.patch'
PATCH_SHA256 = 'bb2fa3c6a94d64c3d94be6dd260ae6de34907285b798ddc1421dd17be0bc0e84'
OLD = '.local/gfx-work/rust-3f789dc633b279cc/'
LABELS = ('win-trust-offset-01', 'win-trust-unsafeoff-01')
PINS = {
    'offset': ('o', '31a460e7b761b6508033eb9bdb59349cc3d137dc3787707b856deb06b5f3f732',
               '284f64cb9166548542483f494eadb6a4973914f6097e64e42747f2a92c4c7539'),
    'unsafeoff': ('u', 'd0c854d1f0c940b6c447f0107464824425f3e65eaa5dc14972567ac028b29322',
                  '9ca43ff766157887d93170ad5be9b0aef5df1a9727feb5b8baadf7087ead9af0'),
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
    require((control['mode'], trial['mode']) == ('offset', 'unsafeoff'), 'unexpected pair')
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
    require(PATCH not in common[0] and common[1] == common[0] | {PATCH: PATCH_SHA256},
            'unexpected input delta')
    require(control['files'].keys() == trial['files'].keys() and
            {name for name in control['files'] if control['files'][name] != trial['files'][name]} ==
            {'NativeAdrenoMetal', '_CodeSignature/CodeResources', 'gpu-build.json'}, 'bundle delta')
