import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import tomllib

import tomli_w

from metal_bundle import build, original, root, sdk
import turnip
import rust_bridge as rust

here = Path(__file__).resolve().parent
tools = root / 'tools/adrenoprobed'
sys.path.insert(0, str(tools))
from hil_payload import addon, config, core, daily, digest, kernel, require, run, seal, unpack

import performance_payload as perf
import monitor
import game_package

images = root / '.local/images'
base = images / 'ax-08'
recipe_template = base / 'release-recipe.toml'
debug_suffix = '-debug-hil.img'
nodog_suffix = '-nodog.img'
ax_image = base / 'ax-08-debug-hil.img'
ax_sha = 'e739eebac6627336176a4dec95f8a5d056b329eacd68702672ab20c8546e1f17'
invariants = runpy.run_path(str(root / 'scripts/verify-release-invariants.py'))
checks = []


def peak_mib():
    def cached(prefix, inputs, filename):
        key = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        return (rust.work / (prefix + key[:16]) / filename).is_file()

    code = rust.build_inputs(rust.sources())
    if not cached('rust-', code, rust.library):
        return 1792
    if not cached('turnip-', turnip.inputs()[1], turnip.name):
        return 1152
    # 已编译的库只读复用。独立解包签名、固件重打包与读回的实测最高占用为 694 MiB。
    return 896


def check(rule, condition):
    require(condition, rule)
    checks.append(dict(rule=rule, verdict='PASS'))


def build_metal(stage, *, kernel_tag, keyboard_layout_diagnostics):
    patches = [here / 'frame-profile.patch', here / 'metal-turn-plane.patch', here / 'metal-game-metrics.patch']
    if kernel_tag:
        patches.extend([here / 'metal-app-frames.patch', here / 'metal-layer-light.patch',
                        here / 'metal-display-pass.patch',here / 'metal-encoding.patch'])
    if keyboard_layout_diagnostics:
        patches.append(here / 'metal-keyboard-layout.patch')
    receipt = build(stage, drawable_store=True, vulkan=turnip.turnip(), rust=rust.rust_bridge(), extra_patches=patches)
    executable = stage / 'readback' / original.name / 'NativeAdrenoMetal'
    check('keyboard layout diagnostics', (b'ELK1 layout diagnostics ready' in executable.read_bytes()) == keyboard_layout_diagnostics)
    return receipt


def build_forecast(stage):
    source = root / 'scripts/elish-weather'
    sources = [source / name for name in ('Forecast.m', 'Weather.m', 'Widget.m')]
    library = stage / 'ElishForecast.dylib'
    subprocess.run(['clang', '-target', 'arm64-apple-ios17.0', '-isysroot', sdk, '-dynamiclib',
                    '-install_name', '/System/Library/Extensions/' + library.name, '-O2', '-fobjc-arc',
                    '-fblocks', '-fstack-protector-strong', '-Wall', '-Wextra', '-Wno-unused-parameter', '-Werror',
                    *sources, '-framework', 'UIKit', '-framework', 'QuartzCore', '-framework', 'Foundation',
                    '-framework', 'CoreGraphics', '-o', library], check=True)
    subprocess.run(['codesign', '--force', '-s', '-', '--identifier', 'local.elish.Forecast',
                    '--pagesize', '4096', library], check=True)
    subprocess.run(['codesign', '--verify', '--strict', library], check=True)
    data = library.read_bytes()
    cdhash = daily['executable_cdhash'](data, expected_shift=12)
    signature = subprocess.check_output(['codesign', '-dvvv', library], text=True, stderr=subprocess.STDOUT)
    check('forecast CDHash', 'CDHash=' + cdhash in signature.splitlines())
    inputs = perf.record([source / 'Forecast.h', *sources, library])
    return ('addons/' + library.name, 0o755, data), cdhash, inputs


def packed(stage, work, receipt, kernel_tag, game, attended_no_watchdog,watchdog_seconds):
    baseline, reference = (perf.p2_image, perf.p2_sha) if kernel_tag else (ax_image, ax_sha)
    binary = None
    extras = {}
    changes = {}
    kernel_args = []
    tag = stage.name
    suffix = nodog_suffix if attended_no_watchdog else debug_suffix
    image = stage / (tag + suffix)
    check('baseline digest', digest(baseline) == reference)
    args, before = unpack(baseline, work)
    variant = perf.watchdog.variant(watchdog_seconds) if kernel_tag else perf.debug_args
    if attended_no_watchdog:
        variant = perf.nodog_args
    if kernel_tag:
        identity = json.loads((perf.p2 / 'p2-v11.manifest.json').read_text())
        kernel_identity = json.loads((perf.images / kernel_tag / (kernel_tag + '.manifest.json')).read_text())
        kernel_args = perf.kernel_args_delta(kernel_identity)
        binary, boot, extras, ax_cdhash, service = perf.prepare(work, kernel_tag, before, variant)
        changes['bin/adrenoprobed'] = service
    else:
        identity = json.loads((base / 'ax-08.manifest.json').read_text())
        check('AX baseline', baseline.name == identity['image'] and reference == identity['image_sha256'])
        check('AX payload', before == identity['payload'])
        boot = tomllib.loads((work / Path(config).name).read_text())
        check('AX boot configuration', boot == identity['boot_configuration'] and
              boot['entry'][0]['args'].split() == identity['args'])
        ax_cdhash = identity['cdhash']
    flags = boot['entry'][0]['args']
    tokens = flags.split()
    check('boot configuration', len(flags.encode('ascii')) <= 1000 and
          {'elish-debug=1', 'vsync=120', 'dpu-scanout=2'}.issubset(tokens))
    check('kernel args delta', all(tokens.count(token) == 1 for token in kernel_args))
    for name, expected in variant.items():
        check('boot ' + name, [arg for arg in tokens if arg.startswith(name + '=')] == [expected])
    bundle = work / 'kernel.macho.gpuaddon'
    trust = work / 'kernel.macho.trustcache'
    previous = addon['read'](bundle)
    content = {key: data for key, _, data in previous}
    check('unique addon files', len(previous) == len(content))
    audio_hal = None
    if kernel_tag:
        perf.check_addon(content, identity)
        audio, audio_hal, audio_inputs = perf.restore_audio(work, kernel_tag, previous, identity)
        changes[perf.audio_executable] = audio
        extras.update(audio_inputs)
    else:
        check('AX service', content['bin/adrenoprobed'] == (base / 'service/adrenoprobed').read_bytes())
    prefix = daily['METAL_BUNDLE']
    files = {key.removeprefix(prefix) for key in content if key.startswith(prefix)}
    check('bundle inventory', files == receipt['files'].keys() == {'NativeAdrenoMetal', *daily['METAL_RESOURCES']})
    library = stage / 'readback' / original.name
    subprocess.run(['codesign', '--verify', '--strict', library], check=True)
    for key in sorted(files):
        check('baseline ' + key, (original / key).read_bytes() == content[prefix + key])
        check('signed ' + key, digest(library / key) == receipt['files'][key])
        data = (library / key).read_bytes()
        if data != content[prefix + key]:
            changes[prefix + key] = data
    check('Metal changes', {key for key in changes if key.startswith(prefix)} == {prefix + name for name in
          ('NativeAdrenoMetal', turnip.name, 'gpu-build.json', '_CodeSignature/CodeResources')})
    updated = [(key, mode, changes.get(key, data)) for key, mode, data in previous]
    check('frame capture', b'elish-display.trace' in changes[daily['METAL_ADDON_PATH']] and
          b'elish-game.trace' in changes[daily['METAL_ADDON_PATH']] and not receipt['capture'])
    cdhash = daily['verify_metal_bundle'](content | changes, expect_frontend_publish=False)
    signature = subprocess.check_output(['codesign', '-dvvv', library], text=True, stderr=subprocess.STDOUT)
    check('Metal CDHash', 'CDHash=' + cdhash in signature.splitlines())
    driver = library / turnip.name
    metadata = json.loads((library / 'gpu-build.json').read_text())
    check('Turnip UUID', turnip.identity(driver)['uuid'] == metadata['turnip_uuid'] and
          metadata['cache_build'] == metadata['runtime'] + '-' + metadata['turnip_uuid'])
    driver_hash = daily['executable_cdhash'](changes[prefix + turnip.name], expected_shift=12)
    signature = subprocess.check_output(['codesign', '-dvvv', driver], text=True, stderr=subprocess.STDOUT)
    check('Turnip CDHash', 'CDHash=' + driver_hash in signature.splitlines())
    probe = root / '.local/elish-media-probe/ElishMediaProbe.app/ElishMediaProbe'
    subprocess.run(['codesign', '--verify', '--strict', probe.parent], check=True)
    control = dict(cdhash=daily['executable_cdhash'](probe.read_bytes(), expected_shift=12), sha256=digest(probe))
    check('MediaProbe identity', control == dict(cdhash='f07bfe3be274e2951945f431c5b0e6b171a785a2',
          sha256='a7a9da810b78cdd27f7e58eae76d2b91de251c44ac7b9b1d6761a065da2283cd'))
    added = {cdhash, driver_hash, control['cdhash']}
    modules, hashes = daily['trust_hashes'](trust)
    if kernel_tag:
        check('MediaProbe baseline', control['cdhash'] in hashes and control == identity['media_probe'])
        added = {cdhash, driver_hash, ax_cdhash}
    else:
        check('AX trust', ax_cdhash in hashes)
    check('unique trust changes', len(added) == 3 and added.isdisjoint(hashes))
    monitoring = None
    game_identity = None
    forecast_hash = None
    if kernel_tag:
        updated, monitoring, signatures, resources = monitor.install(updated, hashes)
        check('monitor trust module', len(signatures | added) == 6)
        added.update(signatures)
        extras.update(resources)
        forecast, forecast_hash, resources = build_forecast(stage)
        check('forecast payload', forecast_hash not in hashes | added and
              all(name != forecast[0] for name, _, _ in updated) and
              b'/System/Library/Extensions/ElishForecast.dylib' in changes[daily['METAL_ADDON_PATH']])
        updated.append(forecast)
        added.add(forecast_hash)
        extras.update(resources)
    if game:
        game_identity, signatures, resources = game
        check('game code identities', signatures.isdisjoint(hashes | added) and len(signatures) == 3)
        added.update(signatures)
        extras.update(resources)
    addon['write'](bundle, updated)
    signed = work / 'trust.bundle'
    run(sys.executable, core / 'trust-append-module.py', trust, signed, *sorted(added))
    signed.replace(trust)
    pending, readback, after = seal(work, image, args, before, updated, kernel_file=binary)
    new_modules, new_hashes = daily['trust_hashes'](readback / trust.name)
    check('trust readback', new_modules[:-1] == modules and new_hashes == hashes | added and
          daily['trust_module_hashes'](new_modules[-1]) == added)
    entries = addon['read'](readback / bundle.name)
    actual = {key: data for key, _, data in entries}
    check('Metal readback', daily['verify_metal_bundle'](actual, expect_frontend_publish=False) == cdhash)
    check('Turnip readback', daily['executable_cdhash'](actual[prefix + turnip.name], expected_shift=12) == driver_hash)
    check('service readback', daily['executable_cdhash'](actual['bin/adrenoprobed'], expected_shift=12) == ax_cdhash)
    if kernel_tag:
        check('performance kernel', after[kernel] == digest(binary) and after[kernel] != before[kernel])
        check('DarwinBoot RAM window and reservations', after[kernel + '.adt'] == before[kernel + '.adt'] == perf.adt_sha)
        check('performance boot', tomllib.loads((readback / Path(config).name).read_text()) == boot)
        check('T970Audio bundle readback', perf.verify_audio(readback, entries, audio_hal))
        check('T970Audio trust readback', daily['trust_module_hashes'](new_modules[-2]) == {audio_hal['cdhash']})
        perf.check_addon(actual, identity)
        monitor.verify(actual, monitoring)
        check('forecast readback', actual[forecast[0]] == forecast[2] and
              daily['executable_cdhash'](actual[forecast[0]], expected_shift=12) == forecast_hash)
    else:
        check('kernel', after[kernel] == before[kernel] == '343d5bcafc26ce0d873f5461ea09b49928598e9c9166640db380130584f447a8')
    check('image size', 0 < pending.stat().st_size <= invariants['MAX_IMAGE_BYTES'])
    pending.replace(image)
    inputs = receipt['inputs'].copy()
    inputs.update(extras)
    for path in [Path(__file__).resolve(), here / 'build-display.sh', recipe_template, probe,
                 tools/'hil_payload.py', tools/'build.py',
                 *(core / name for name in ('unpack_bootimg.py','mkbootimg.py','addon-add-dir.py',
                                             'pack-b2-daily-addon.py','trust-append-module.py'))]:
        inputs[str(path.relative_to(root))] = digest(path)
    return dict(tag=tag, kernel_tag=kernel_tag, image=image.name, image_sha256=digest(image), image_bytes=image.stat().st_size,
                baseline=baseline.name, baseline_sha256=reference, boot_configuration=boot, args=tokens,
                args_delta=kernel_args,
                watchdog_image_suffix=not attended_no_watchdog, kernel_sha256=after[kernel],
                before=before, payload=after, inputs=inputs,
                metal=receipt, cdhash=cdhash, turnip_cdhash=driver_hash, media_probe=control, audio_hal=audio_hal,
                monitor=monitoring, game=game_identity, forecast_cdhash=forecast_hash, addon_files=len(updated),
                changed_addon_files=sorted(k for k, data in actual.items() if content.get(k) != data))


def verify(stage, manifest,watchdog_seconds=perf.watchdog.SECONDS):
    full = bool(manifest['kernel_tag'])
    baseline, reference = (perf.p2_image, perf.p2_sha) if full else (ax_image, ax_sha)
    if full:
        kernel_identity = json.loads((perf.images / manifest['kernel_tag'] /
                                      (manifest['kernel_tag'] + '.manifest.json')).read_text())
        kernel_args = perf.verify_kernel_args(manifest, kernel_identity)
        check('kernel args delta', set(kernel_args).issubset(manifest['args']))
    image = stage / manifest['image']
    before, after = manifest['before'], manifest['payload']
    recipe = tomllib.loads(recipe_template.read_text())
    variants = recipe['boot_args']['variant']
    check('reference watchdog', variants[debug_suffix] == perf.debug_args and variants[nodog_suffix] == perf.nodog_args)
    if full:
        variants[debug_suffix]=perf.watchdog.variant(watchdog_seconds)
    suffix = debug_suffix if manifest['watchdog_image_suffix'] else nodog_suffix
    check('image variant', image.name == stage.name + suffix and (full or suffix == debug_suffix))
    expected_flags = set(variants[suffix].values())
    check('payload inventory', set(after) == set(before) == set(recipe['payload']['files']))
    check('seed', after['EFI/UniXNU/Payloads/scratch-data.img'] == recipe['payload']['seed_sha256'])
    changes = sorted(k for k in before if before[k] != after[k])
    expected = [kernel + '.gpuaddon', kernel + '.trustcache']
    if full:
        expected += [kernel, config]
    check('payload changes', changes == sorted(expected))
    boot = manifest['boot_configuration']
    binary = image.read_bytes()
    markers = {key: key.encode() in binary for key in ('[elish-boot] wdt early arm', 'elish-debug=1',
                                                       *variants[suffix].values())}
    if perf.watchdog.PROFILE in variants[suffix]:
        perf.watchdog.check_args(manifest['args'])
        perf.watchdog.check_kernel(binary)
        markers.update(dict.fromkeys(perf.watchdog.MARKERS,True))
    binary_flags = set(re.findall(rb'elish-(?:gui-probe-seconds|usb-log|r45-watchdog)=[0-9]+', binary))
    check('watchdog readback', all(markers.values()) and boot['entry'][0]['args'].encode() in binary and
          boot['entry'][0]['args'].split() == manifest['args'] and expected_flags.issubset(manifest['args']) and
          binary_flags == {flag.encode() for flag in expected_flags})
    entries = manifest['inputs']
    for name, sha in entries.items():
        check(name, digest(root / name) == sha)
    inputs = {name: dict(path=name, sha256=sha) for name, sha in entries.items()}
    inputs['baseline'] = dict(path=str(baseline.relative_to(root)), sha256=reference)
    patches = sorted(name for name in entries if name.endswith('.patch'))
    recipe['input'] = inputs
    recipe['patches'] = dict(closed_inventory=patches)
    packer = str(Path(__file__).resolve().relative_to(root))
    components = {kernel + '.trustcache': dict(path=kernel + '.trustcache', scripts=['baseline', packer])}
    if full:
        components[kernel + '.trustcache']['scripts'].extend(
            str(path.relative_to(root)) for path in (perf.p1_image, Path(perf.__file__), core / 'trust-append-module.py'))
        components[kernel + '.trustcache']['scripts'].extend(
            sorted(name for name in entries if name.startswith('scripts/elish-weather/') or name.endswith('/ElishForecast.dylib')))
    if manifest['game']:
        components[kernel + '.trustcache']['scripts'].extend(
            sorted(name for name in entries if name.startswith('.local/elish-ipa/') or name.endswith('/game_package.py')))
    components[kernel + '.gpuaddon'] = dict(path=kernel + '.gpuaddon',
        scripts=sorted(set(manifest['metal']['inputs']).union(entries) - set(patches)), patches=patches)
    if full:
        sources = [key for key in entries if key.startswith(('scripts/wsl/', '.local/images/' + manifest['kernel_tag'] + '/',
                   perf.watchdog.PATCH, 'sprints/20261211/fence-', 'sprints/20261212/p0-', 'sprints/20261212/p1-', 'scripts/build-performance-kernel'))]
        components[kernel] = dict(path=kernel, scripts=sorted(set(sources) - set(patches)),
                                  patches=sorted(set(sources) & set(patches)))
        components[config] = dict(path=config, scripts=['baseline', packer, str(Path(perf.__file__).relative_to(root)),
                                                       str(recipe_template.relative_to(root))])
    recipe['component'] = components
    recipe_file = stage / 'release-recipe.toml'
    recipe_file.write_bytes(tomli_w.dumps(recipe).encode())
    report = dict(target=dict(image=image.name, image_sha256=digest(image), boot_configuration=boot, artifacts=after,
                              binary_markers=markers, image_bytes=len(binary)),
                  baseline=dict(image=baseline.name, image_sha256=reference, artifacts=before), changes=changes,
                  checks=checks, recipe_sha256=digest(recipe_file), touch_surface='kernel_and_userspace' if full else 'userspace_metal',
                  verdict='PASS', blocks=0, summary='PASS (0 blocks)')
    path = stage / 'report.json'
    path.write_text(json.dumps(report, indent=2) + '\n')
    provenance = None
    if full:
        provenance = stage / 'build-receipt.json'
        records = {name: {f: [dict(id=k, sha256=inputs[k]['sha256']) for k in component.get(f, [])]
                         for f in ('scripts', 'patches')} for name, component in components.items()}
        for name, row in records.items():
            row['sha256'] = after[name]
        proof = dict(components=records, image_sha256=manifest['image_sha256'], recipe_sha256=digest(recipe_file),
                     kernel_sha256=manifest['kernel_sha256'], baseline_sha256=reference)
        provenance.write_text(json.dumps(proof, indent=2) + '\n')
    result = invariants['verify_release_invariants'](recipe_file, candidate_path=image, baseline_path=baseline,
                                                     patch_roots=[root], stage1_report_path=path,
                                                     provenance_path=provenance)
    (stage / 'invariants-receipt.json').write_text(json.dumps(result, indent=2) + '\n')
    require(not result['blocks'], result['block_details'])
    print(image.name, manifest['image_sha256'], len(checks), 'checks', result['summary'])


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dry-run', action='store_true')
    mode.add_argument('--tag')
    parser.add_argument('--kernel-tag')
    parser.add_argument('--game-ipa', type=Path)
    parser.add_argument('--watchdog-seconds',type=int,help='临时启动看门狗时长，默认 R45 900 秒，也可指定 100 至 600 秒')
    parser.add_argument('--keyboard-layout-diagnostics', action='store_true',
                        help='记录系统键盘布局和匿名面板切换计数，需指定 --kernel-tag')
    parser.add_argument('--attended-no-watchdog', action='store_true',
                        help='仅限真人在场测试，使用免看门狗配方并关闭 USB 日志，需指定 --kernel-tag')
    args = parser.parse_args()
    if args.watchdog_seconds is not None:
        if args.attended_no_watchdog or not args.kernel_tag:
            parser.error('--watchdog-seconds requires a debug kernel')
        try:
            perf.watchdog.variant(args.watchdog_seconds)
        except ValueError as error:
            parser.error(str(error))
    else:
        args.watchdog_seconds=perf.watchdog.SECONDS
    if args.game_ipa and not args.kernel_tag:
        parser.error('--game-ipa requires --kernel-tag')
    if args.keyboard_layout_diagnostics and not args.kernel_tag:
        parser.error('--keyboard-layout-diagnostics requires --kernel-tag')
    if args.attended_no_watchdog and not args.kernel_tag:
        parser.error('--attended-no-watchdog requires --kernel-tag')
    disk = root / 'scripts/elish_disk.py'
    with disk.open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        peak = peak_mib() + (256 if args.kernel_tag else 0)
        subprocess.run([sys.executable, '-B', disk, '--dry-run', '--peak-mib', str(peak)], check=True)
        if args.dry_run:
            return
        require(re.fullmatch(r'gfx-[a-z0-9-]{1,41}', args.tag), 'image tag')
        stage = images / args.tag
        stage.mkdir()
        os.environ['TMPDIR'] = str(stage)
        os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
        game = game_package.prepare(args.game_ipa, stage) if args.game_ipa else None
        receipt = build_metal(stage, kernel_tag=args.kernel_tag,
                              keyboard_layout_diagnostics=args.keyboard_layout_diagnostics)
        os.environ['TMPDIR'] = str(stage)
        with tempfile.TemporaryDirectory(dir=stage) as folder:
            manifest = packed(stage, Path(folder), receipt, args.kernel_tag, game, args.attended_no_watchdog,args.watchdog_seconds)
        (stage / (args.tag + '.manifest.json')).write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
        verify(stage, manifest,args.watchdog_seconds)


if __name__ == '__main__':
    main()
