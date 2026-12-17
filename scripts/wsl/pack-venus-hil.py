import argparse
import gzip
import hashlib
import json
import re
import runpy
import shlex
import struct
import subprocess
import sys
import tempfile
import tomllib
import zlib
from pathlib import Path
import elish_watchdog

parser = argparse.ArgumentParser()
parser.add_argument('root', type=Path)
parser.add_argument('source')
parser.add_argument('tag')
parser.add_argument('--self-test', action='store_true')
parser.add_argument('--media-probe', action='store_true')
parser.add_argument('--bangdream', action='store_true')
parser.add_argument('--metal-capture', action='store_true')
options = parser.parse_args()
if options.metal_capture and not (options.media_probe or options.bangdream):
    parser.error('--metal-capture requires --media-probe or --bangdream')
root = options.root.resolve()
source, tag = options.source, options.tag
if not all(re.fullmatch(r'[a-zA-Z0-9._-]{1,64}', item) for item in (source, tag)) or tag == source:
    sys.exit('invalid build tags')
stage = Path(__file__).resolve().parent
out = root / 'build/hil-pack'
device = root / 'wifi-ajfix/wt'
core = device / 'build/uniXNU-core/scripts'
sys.path.insert(0, str(core))
from unixnu import boot_template, devicetree

addon = runpy.run_path(str(core / 'addon-add-dir.py'))
find_chosen = runpy.run_path(str(device / 'build/offline/adt-chosen.py'))['find_chosen']
daily = runpy.run_path(str(device / 'scripts/pack-b2-daily-addon.py'))
venus_entries = daily['venus_entries']
loader_guid = '1b64af87-8415-4b57-9b16-680d70913b9f'
base = root / 'out/p2-v3-debug-hil.img'
image = out / f'{tag}-debug-hil.img'
kpath = 'EFI/UniXNU/Payloads/kernel.macho'
config = 'EFI/UniXNU/unixnu.toml'
fixtures = {
    'venus.avc-test': '411adeab91fe87d6877971562d3fec2cb85377d49ac5858cc4dd2ad497ebfed0',
    'venus.hevc-test': 'b103b411aa5c3665c2783a60071cb4e274d4f02779f1eaa04b69846e4d62acd0',
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(*args):
    return subprocess.check_output(args, text=True)


def unpack(path, dest):
    args = shlex.split(run(sys.executable, root / 'wifi-ajfix/unpack_bootimg.py', '--boot_img', path,
                           '--out', dest, '--format=mkbootimg'))
    for key in ('--ramdisk', '--kernel'):
        i = args.index(key) + 1
        require(Path(args[i]) == dest / key[2:], key)
        args[i] = key[2:]
    return args


def inventory(fat, dest):
    dest.mkdir()
    run('fsck.fat', '-n', fat)
    run('mcopy', '-s', '-i', fat, '::/*', dest)
    return {p.relative_to(dest).as_posix(): digest(p.read_bytes()) for p in dest.rglob('*') if p.is_file()}


def reserve(blob):
    props, children = find_chosen(blob)
    values = {k: data for k, data, _ in props[1:]}
    require(len(values) == len(props) - 1, 'duplicate ADT property')
    kept = 'darwinboot-memory-outside-kept'
    flag = 'elish-venus-carveout'
    ranges = tomllib.loads((device / 'board.toml').read_text())['payload']['adt']['owned_memory_outside_reserved']
    regions = [struct.pack('<QQ', *(int(v, 0) for v in r.split(':'))) for r in ranges]
    require(regions[0] == struct.pack('<QQ', 0x86e00000, 0x500000) and flag not in values and
            values[kept] == b''.join(regions[1:]), 'inconsistent Venus reservation')
    header = devicetree.node('chosen', values.items(), [b''] * len(children))
    require(blob.count(header) == 1, 'unexpected ADT structure')
    values[kept] = b''.join(regions)
    values[flag] = bytes(4)
    updated = blob.replace(header, devicetree.node('chosen', values.items(), [b''] * len(children)))
    check, subnodes = find_chosen(updated)
    require({k: data for k, data, _ in check[1:]} == values and len(subnodes) == len(children), 'ADT readback')
    return updated


def restore_audio(files, work):
    reference = root / 'out/p1-all-v7-debug-hil.img'
    identity = digest(reference.read_bytes())
    require(identity == 'bb398412dd2ad4741927b016b3e8d23cdb6bc087109bed0c2f3adc664dfc3133', 'P1 audio image')
    for name, expected in {
        'hal/T970AudioPlugIn.c': '6eb5ba741277dc52d75bbc069730d0e36ccc6c741145d8b9b7f64083a15f485f',
        'package/T970AudioAbi.h': '6f7e33aab4f740844877b05a21d0252e74348078f3bc80d79c4a844daf587a95',
    }.items():
        require(digest((device / name).read_bytes()) == expected, name)
    folder = work / 'audio'
    unpack(reference, folder)
    paths = {'gpuaddon': 'ba0d210147ae06455e88741afaf3aebe81b1eb89316b43d05e4d7f116fa5e652',
             'trustcache': '05684ceff9a1487b702a96ce804d99410b98ddb9a853ec28326c02524dd82b7f'}
    for suffix, expected in paths.items():
        run('mcopy', '-i', folder / 'ramdisk', f'::/{kpath}.{suffix}', folder / suffix)
        require(digest((folder / suffix).read_bytes()) == expected, suffix)
    old = addon['read'](files / (kpath + '.gpuaddon'))
    new = addon['read'](folder / 'gpuaddon')
    key = 'audio/T970Audio.driver/T970Audio'
    executable, = [data for name, mode, data in new if name == key and mode == 0o755]
    require(digest(executable) == '935c0dac685b75978e88bba1bd02e6d8b20e91226c7257ffe95dcbd3b365e50d', 'P1 HAL')
    expected = [(name, mode, executable if name == key else data) for name, mode, data in old]
    require(sorted(new) == sorted(expected), 'unexpected P1 addon change')
    cdhash = daily['executable_cdhash'](executable, expected_shift=12)
    before, known = daily['trust_hashes'](files / (kpath + '.trustcache'))
    after, trusted = daily['trust_hashes'](folder / 'trustcache')
    require(cdhash not in known and after[:-1] == before and trusted == known | {cdhash} and
            daily['trust_module_hashes'](after[-1]) == {cdhash}, 'P1 audio trust inventory')
    for suffix in paths:
        (folder / suffix).replace(files / (kpath + '.' + suffix))
    return dict(image_sha256=identity, sha256=digest(executable), cdhash=cdhash, components=paths)


def add_firmware(path):
    original = addon['read'](path)
    names = {name for name, _, _ in original}
    require(len(original) == len(names) and 'audio/T970Audio.driver/T970Audio' in names, 'baseline audio HAL')
    extra = venus_entries(root / '.cache/venus-fw/extracted')
    require(len(extra) == 13, 'stock Venus firmware')
    for name, expected in (fixtures.items() if options.self_test else ()):
        data = (stage / name).read_bytes()
        require(digest(data) == expected, name)
        extra[f'firmware/venus/{name}'] = (0o444, data)
    require(not names.intersection(extra), 'duplicate addon entry')
    merged = original + [(name, mode, data) for name, (mode, data) in sorted(extra.items())]
    addon['write'](path, merged)
    require(addon['read'](path) == merged, 'addon readback')
    return {name: digest(data) for name, (_, data) in extra.items()}


def add_diagnostic_trust(trust, work, executable):
    cdhash = daily['executable_cdhash'](executable, expected_shift=12)
    before, known = daily['trust_hashes'](trust)
    require(cdhash not in known, 'diagnostic executable already present')
    updated = work / 'owner-trust.bundle'
    run(sys.executable, core / 'trust-append-module.py', trust, updated, cdhash)
    after, trusted = daily['trust_hashes'](updated)
    require(after[:-1] == before and trusted == known | {cdhash} and
            daily['trust_module_hashes'](after[-1]) == {cdhash}, 'diagnostic trust readback')
    updated.replace(trust)
    return {'cdhash': cdhash, 'sha256': digest(executable)}


def add_metal_capture(path, trust, work):
    original = addon['read'](path)
    folder = stage / 'readback'
    receipt = json.loads((folder / 'build.json').read_text())
    prefix = daily['METAL_BUNDLE']
    files = {key.removeprefix(prefix): data for key, _, data in original if key.startswith(prefix)}
    require(files.keys() == receipt['files'].keys() and len(files) == 5, 'Metal inventory')
    require(digest(files['NativeAdrenoMetal']) == '6a7d5ede44f8112d18572e3a026e0fd66aaf942197d5c7201312860de1024c4c',
            'Run 45 Metal executable')
    changes = {}
    for key, sha in receipt['files'].items():
        data = (folder / 'NativeAdrenoMetal.bundle' / key).read_bytes()
        require(digest(data) == sha, key)
        if files[key] != data:
            changes[prefix + key] = data
    require(set(changes) == {prefix + key for key in ('NativeAdrenoMetal', 'gpu-build.json', '_CodeSignature/CodeResources')},
            'Metal changes')
    executable = changes[daily['METAL_ADDON_PATH']]
    require(b'BanGDream' in executable and b'NativeAdrenoMetal CB dump' in executable, 'readback markers')
    updated = [(name, mode, changes.get(name, data)) for name, mode, data in original]
    addon['write'](path, updated)
    require(addon['read'](path) == updated, 'Metal addon readback')
    return dict(add_diagnostic_trust(trust, work, executable), build=receipt)


def arguments(path, kernel_sha):
    text = path.read_text()
    before = tomllib.loads(text)
    old = before['entry'][0]['args']
    remove = {'elish-dpu-120=1', 't970-lockdown-trace=1', 'wallpaper-freeze=1', 't970-usb=0', 'elish-touch-diag=1'}
    require(remove.issubset(old.split()) and text.count(old) == 1, 'baseline arguments')
    args = [a for a in old.split() if a not in remove]
    args += ['elish-hil=normal', 'elish-hil-run=' + kernel_sha[:16], 'elish-d5500=1']
    if options.bangdream:
        args.append('bd=1')
    if options.self_test:
        args.append('elish-venus-probe=3')
    require(len({a.partition('=')[0] for a in args}) == len(args), 'duplicate kernel argument')
    require({'vsync=120', 'vsync-fixed=1', 'elish-touch=1', 'touch-hid=1', 'elish-display-sleep=1',
             'dpu-scanout=2', 'elish-gui-probe-seconds=420'}.issubset(args), 'HIL inputs')
    args = elish_watchdog.upgrade(args)
    new = ' '.join(args)
    require(len(new.encode('ascii')) <= 1023, 'DarwinBoot argument limit')
    if options.bangdream or options.metal_capture:
        limit = tomllib.loads((device / 'release-recipe.toml').read_text())['safety']['boot_args_max']
        require(len(new) <= limit, 'Bang Dream boot argument limit')
    path.write_text(text.replace(old, new))
    before['entry'][0]['args'] = new
    require(tomllib.loads(path.read_text()) == before, 'boot configuration readback')
    return args


def replace_firmware(path):
    decoder = zlib.decompressobj(31)
    data = decoder.decompress(path.read_bytes())
    dtb = decoder.unused_data
    require(decoder.eof and dtb.startswith(bytes.fromhex('d00dfeed')) and len(data) == 288 + 3145728, 'firmware envelope')
    shim, fd = data[:288], data[288:]
    efi = (stage / 'mu/DarwinBoot.efi').read_bytes()
    for marker in (b'elish-hil watchdog readback failed', b'elish-hil stage=handoff', b'elish-venus-carveout'):
        require(marker in efi, marker)
    replaced, receipt = boot_template.replace_loader(fd, efi, loader_guid)
    require(receipt['preserved_modules'] == 111 and boot_template.loader_pe(replaced, loader_guid) == efi, 'UEFI readback')
    path.write_bytes(gzip.compress(shim + replaced, mtime=0) + dtb)
    return dict(receipt, shim_sha256=digest(shim), dtb_sha256=digest(dtb))


def build(work):
    manifest = json.loads((out / f'{source}.manifest.json').read_text())
    kernel = (device / 'build/elish-v2/ipados-17.7.11-21H461/elish-v2/kernel/kernel.macho').read_bytes()
    require(digest(kernel) == manifest['kernel_sha256'] and kernel[:4].hex() == 'cffaedfe', 'kernel identity')
    for marker in (b'[elish-boot] wdt early arm', b'[c3-fence]', b'[c3-swap-us]', b'_elish_venus_probe_start',
                   b'resident AppleD5500 published', b'elish-venus-probe', b'_armcpu_spi_attach_scoped'):
        require(marker in kernel, marker)
    baseline_sha = digest(base.read_bytes())
    require(baseline_sha == '87e1d4f7b34c5af747363723289608ae4d8407eea28904f5ce0c5220d40905f6', 'p2-v3 identity')
    args = unpack(base, work)
    files = work / 'payload'
    expected = inventory(work / 'ramdisk', files)
    elish_watchdog.check_kernel(kernel)
    (files / kpath).write_bytes(kernel)
    adt = files / (kpath + '.adt')
    adt.write_bytes(reserve(adt.read_bytes()))
    manifest['audio_hal'] = restore_audio(files, work)
    venus = add_firmware(files / (kpath + '.gpuaddon'))
    boot_args = arguments(files / config, manifest['kernel_sha256'])
    loader = replace_firmware(work / 'kernel')
    trust = kpath + '.trustcache'
    changed = [kpath, kpath + '.adt', kpath + '.gpuaddon', config, trust]
    if options.media_probe or options.bangdream:
        executable = (stage / 'ElishMediaProbe').read_bytes()
        require(b'local.elish.MediaProbe' in executable and b'_VTDecompressionSessionCreate' in executable,
                'unexpected media probe')
        manifest['media_probe'] = add_diagnostic_trust(files / trust, work, executable)
        if options.metal_capture:
            manifest['metal_readback'] = add_metal_capture(files / (kpath + '.gpuaddon'), files / trust, work)
    for item in changed:
        run('mcopy', '-o', '-i', work / 'ramdisk', files / item, '::/' + item)
        expected[item] = digest((files / item).read_bytes())
    packed = work / image.name
    subprocess.run([sys.executable, root / 'wifi-ajfix/mkbootimg.py', *args, '-o', packed], cwd=work, check=True)
    require(packed.stat().st_size <= 195 * 1024 * 1024, 'boot image size')
    check = work / 'check'
    require(unpack(packed, check) == args, 'Android header readback')
    require((check / 'kernel').read_bytes() == (work / 'kernel').read_bytes(), 'firmware readback')
    require(inventory(check / 'ramdisk', work / 'readback') == expected, 'payload readback')
    manifest.pop('args_delta', None)
    manifest.pop('fairplay_client', None)
    manifest.update(tag=tag, baseline=str(base), baseline_sha256=baseline_sha, image=str(image),
                    image_sha256=digest(packed.read_bytes()), image_bytes=packed.stat().st_size,
                    loader=loader, args=boot_args, payload=expected, venus=venus, watchdog_image_suffix=True)
    packed.replace(image)
    (out / f'{tag}.manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    print(image.name, manifest['image_sha256'], len(' '.join(boot_args)), loader, flush=True)


with tempfile.TemporaryDirectory(dir=out, prefix=tag + '.pack-') as directory:
    build(Path(directory))
