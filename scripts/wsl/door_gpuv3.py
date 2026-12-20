import hashlib
import json

from macho_sign import ROOT, require


STAGE = ROOT / '.local/win-draw-work/gpuv3-01'
OFFSET_STAGE = ROOT / '.local/win-draw-work/fp16-02'
CRATES = {'offset': 'CsgK43EX0Kain_', 'gpuv3': 'CsbHbsMrSKno7_'}
RUST_PATCHES = (
    'drivers/AdrenoMetal/bridge/translator-gpu-v1.patch',
    'drivers/AdrenoMetal/bridge/translator-cpuv2.patch',
    'drivers/AdrenoMetal/bridge/translator-gpu-v3.patch',
)
RUST_PATCH_SHA256 = {
    'drivers/AdrenoMetal/bridge/translator-gpu-v1.patch': '8e7b9e45ee82907dd14945ba769612c25c89b83f0ef3a84ffbca454350d524f3',
    'drivers/AdrenoMetal/bridge/translator-cpuv2.patch': '3c158f8f80fc2c73f1ce7dbdf888628452e322e73d42dd52754e013711e49cca',
    'drivers/AdrenoMetal/bridge/translator-gpu-v3.patch': '1ac5903285e3c8d33633203cbe86af2133027212641f34e1ae8c987d75e83c98',
}
METAL_PATCH = 'drivers/AdrenoMetal/bridge/metal-render-cpu-v2.patch'
METAL_PATCH_SHA256 = 'f8f9c89ee63973031fe06b95ede7774962725d09bdd40ab49cb8485f30f01328'
OLD = '.local/gfx-work/rust-3f789dc633b279cc/'
LABELS = ('win-fp16-offset-01', 'win-gpuv3-01')
PINS = {
    'offset': (OFFSET_STAGE, 'o', '31a460e7b761b6508033eb9bdb59349cc3d137dc3787707b856deb06b5f3f732',
               '4668f7526551a13f656188d210c844339878a3c88a619de7f62fb70e87b81a26'),
    'gpuv3': (STAGE, 'c', 'c7696d7a537e7db94b03088cdb4315ff39e4ffb1113b23acc77f135d7004bc0e',
              '73da34acf7f815ebdd01d67ab49f2d38e444c5c479a46fa0c17b112097ce3968'),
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
    require((control['mode'], trial['mode']) == ('offset', 'gpuv3'), 'unexpected pair')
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
    expected_delta = dict(RUST_PATCH_SHA256) | {METAL_PATCH: METAL_PATCH_SHA256}
    require(all(k not in common[0] for k in expected_delta) and
            common[1] == common[0] | expected_delta, 'unexpected input delta')
    require(control['files'].keys() == trial['files'].keys() and
            {name for name in control['files'] if control['files'][name] != trial['files'][name]} ==
            {'NativeAdrenoMetal', '_CodeSignature/CodeResources', 'gpu-build.json'}, 'bundle delta')
