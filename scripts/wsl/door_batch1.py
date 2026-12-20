import hashlib
import json

from macho_sign import ROOT, require


STAGE = ROOT / '.local/win-draw-work/batch1-01'
OFFSET_STAGE = ROOT / '.local/win-draw-work/fp16-02'
CRATES = {'offset': 'CsgK43EX0Kain_', 'batch1': 'Cslup7MF61fx8_'}
RUST_PATCH = 'drivers/AdrenoMetal/bridge/translator-batch1.patch'
RUST_PATCH_SHA256 = '398838586fc6ee9180913b5c355666896d10005d9c2c36c2cc3c8b603e9548f8'
METAL_PATCH = 'drivers/AdrenoMetal/bridge/metal-render-batch1.patch'
METAL_PATCH_SHA256 = 'ac5f0d56f1dabe85788adee6c5e6c69712d9a31b3d7d9c93759d7e9ac3522517'
OLD = '.local/gfx-work/rust-3f789dc633b279cc/'
LABELS = ('win-fp16-offset-01', 'win-batch1-01')
PINS = {
    'offset': (OFFSET_STAGE, 'o', '31a460e7b761b6508033eb9bdb59349cc3d137dc3787707b856deb06b5f3f732',
               '4668f7526551a13f656188d210c844339878a3c88a619de7f62fb70e87b81a26'),
    'batch1': (STAGE, 'b', 'a43325c2db6eff8d9eda937cfe23a187588f22ca645f69e7380a6678ad672fb5',
               '029d9c4ec5f1c947a35516d7f5a53eb3ed1ef8f9ed0d4152b335f4f7f232d441'),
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
    stage, cache, sources_sha, receipt_sha = PINS[mode]
    prefix = stage / mode
    source, receipt = prefix / 'sources.json', prefix / 'result.json'
    spec = json.loads(checked(source, sources_sha))
    result = json.loads(checked(receipt, receipt_sha))
    require(result['key'] == identity(spec) and spec['target'] == 'aarch64-apple-ios' and
            spec['patches'] == [str(path.relative_to(ROOT)) for path in patches], 'Rust profile')
    archive = stage / cache / spec['target'] / 'release/libadreno_metal_bridge.a'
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
    require((control['mode'], trial['mode']) == ('offset', 'batch1'), 'unexpected pair')
    for name in ('compiler', 'reference', 'driver'):
        require(control[name] == trial[name], 'unrelated change: ' + name)
    require(trial['patches'] == control['patches'] | {METAL_PATCH: METAL_PATCH_SHA256}, 'metal patch delta')
    require(control['sources'].keys() == trial['sources'].keys() and
            {k for k in control['sources'] if control['sources'][k] != trial['sources'][k]} ==
            {'NativeBridgeMetalFrontend.mm'}, 'frontend source delta')
    common = []
    for record in (control, trial):
        mode = record['mode']
        stage, cache, sources_sha, result_sha = PINS[mode]
        inputs = dict(record['inputs'])
        prefix = stage / mode
        result = json.loads(checked(prefix / 'result.json', result_sha))
        require(record['rust'] == result['sha256'], 'archive mismatch')
        for path, value in ((prefix / 'sources.json', sources_sha), (prefix / 'result.json', result_sha),
                            (stage / cache / 'aarch64-apple-ios/release/libadreno_metal_bridge.a', record['rust'])):
            require(inputs.pop(str(path.relative_to(ROOT))) == value, 'Rust binding')
        common.append(inputs)
    expected_delta = {RUST_PATCH: RUST_PATCH_SHA256, METAL_PATCH: METAL_PATCH_SHA256}
    require(RUST_PATCH not in common[0] and METAL_PATCH not in common[0] and
            common[1] == common[0] | expected_delta, 'unexpected input delta')
    require(control['files'].keys() == trial['files'].keys() and
            {name for name in control['files'] if control['files'][name] != trial['files'][name]} ==
            {'NativeAdrenoMetal', '_CodeSignature/CodeResources', 'gpu-build.json'}, 'bundle delta')
