#!/usr/bin/env python3
"""Pack FULL UniXNU Elish v92 iAuth suite + AppleAuthImporter.app into boot images:
  - /private/var/ngpu/bin/idroid-anisetted   (127.0.0.1:6969, LaunchDaemon)
  - /private/var/ngpu/bin/idroid-nacd        (127.0.0.1:19836, LaunchDaemon, dynamic-codesigning JIT)
  - /private/var/ngpu/bin/idroid-fairplayd   (127.0.0.1:6968, LaunchDaemon + MCM/LS registrar for iAuth.app)
  - /private/var/ngpu/bin/idroid-auth-selftest (CLI end-to-end probe)
  - /private/var/ngpu/apps/AppleAuthImporter.app/... (signed UIKit iAuth app, auto-installed to Home Screen)
  - /System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib (v91 unified + opt-in BanGDream profiler)
Updates launchd.plist + sig + TrustCache (including AppleAuthImporter CDHash),
and writes BOTH elish-clpc-v93-debug-hil.img and elish-clpc-v93-nodog.img.
"""
import argparse
import hashlib
import io
import os
from pathlib import Path
import plistlib
import re
import runpy
import shutil
import struct
import subprocess
import sys

ROOT = Path('/mnt/c/Users/he/.config/alma/scratch/UniXNU-elish')
DONOR = Path('/mnt/d/workspace/git_repo/UniXNU-elish')
WT = Path('/home/misaka/workspace/unixnu-elish-build/wifi-ajfix/wt')
for extra in (ROOT / '.local/python-wsl', DONOR / '.local/python-wsl'):
    if extra.is_dir():
        sys.path.append(str(extra))
sys.path[:0] = [
    str(ROOT / 'scripts/wsl'),
    str(ROOT / 'scripts/upstream'),
    str(ROOT / 'scripts'),
    str(ROOT / 'tools/adrenoprobed'),
    str(ROOT / 'drivers/AdrenoMetal/bridge'),
]

import door_image as IMG
import macho_sign
from macho_sign import require, sign

daily = runpy.run_path(str(WT / 'scripts/pack-b2-daily-addon.py'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        '--src',
        type=Path,
        default=ROOT / '.local/images/elish-clpc-v91-kbase/elish-clpc-v91-kbase-debug-hil.img',
    )
    ap.add_argument('--out-dir', type=Path, default=ROOT / '.local/images/elish-clpc-v93')
    ap.add_argument('--tag', default='elish-clpc-v93')
    args = ap.parse_args()

    iauth_dir = ROOT / '.local/win-draw-work/iauth-01'
    stage = iauth_dir / 'signed'
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)

    # 1. Sign all Mach-O binaries + AppleAuthImporter.app bundle with proper entitlements
    ent_daemon = stage / 'daemon.entitlements.plist'
    ent_daemon.write_bytes(plistlib.dumps({
        'com.apple.private.security.no-container': True,
        'platform-application': True,
    }, fmt=plistlib.FMT_XML))

    ent_fairplayd = stage / 'fairplayd.entitlements.plist'
    ent_fairplayd.write_bytes(plistlib.dumps({
        'platform-application': True,
        'com.apple.private.security.no-container': True,
        'com.apple.private.security.storage.AppBundles': True,
        'com.apple.private.coreservices.can-register-install-results': True,
        'com.apple.private.coreservices.canmaplsdatabase': True,
        'com.apple.private.MobileContainerManager.allowed': True,
        'com.apple.private.MobileContainerManager.otherIdLookup': True,
        'com.apple.private.memorystatus': True,
        'com.apple.private.jetsam.exception': True,
    }, fmt=plistlib.FMT_XML))

    ent_nacd = stage / 'nacd.entitlements.plist'
    ent_nacd.write_bytes(plistlib.dumps({
        'com.apple.private.security.no-container': True,
        'platform-application': True,
        'dynamic-codesigning': True,
        'com.apple.security.cs.allow-jit': True,
        'com.apple.security.cs.allow-unsigned-executable-memory': True,
        'com.apple.private.memorystatus': True,
        'com.apple.private.jetsam.exception': True,
    }, fmt=plistlib.FMT_XML))

    ent_selftest = stage / 'selftest.entitlements.plist'
    ent_selftest.write_bytes(plistlib.dumps({
        'com.apple.private.security.no-container': True,
        'platform-application': True,
        'com.apple.authkit.client.internal': True,
        'com.apple.authkit.client.private': True,
    }, fmt=plistlib.FMT_XML))

    ent_iauth_app = stage / 'iauth_app.entitlements.plist'
    ent_iauth_app.write_bytes(plistlib.dumps({
        'platform-application': True,
        'com.apple.private.security.no-sandbox': True,
        'com.apple.private.security.storage.MobileDocuments': True,
        'com.apple.springboard.disablecompatibilitymode.forever': True,
    }, fmt=plistlib.FMT_XML))

    specs = [
        ('idroid-anisetted', 'org.unixnu.elish.idroid-anisetted', ent_daemon),
        ('idroid-nacd', 'org.unixnu.elish.idroid-nacd', ent_nacd),
        ('idroid-fairplayd', 'org.unixnu.elish.idroid-fairplayd', ent_fairplayd),
        ('idroid-auth-selftest', 'org.unixnu.elish.idroid-auth-selftest', ent_selftest),
    ]
    signed_bins = {}
    cdhashes = []
    for name, ident, ent in specs:
        dst = stage / name
        shutil.copy2(iauth_dir / name, dst)
        macho_sign.sign_executable(dst, ident, ent)
        data = dst.read_bytes()
        macho_sign.signature(data, kind=2)
        cd = daily['executable_cdhash'](data, expected_shift=12)
        signed_bins[name] = data
        cdhashes.append(cd)
        print(f'SIGNED {name} bytes={len(data)} cdhash={cd}', flush=True)

    dylib_dst = stage / 'libelish_appleid.dylib'
    shutil.copy2(iauth_dir / 'libelish_appleid.dylib', dylib_dst)
    sign(dylib_dst, 'org.unixnu.elish.appleid')
    dylib_bytes = dylib_dst.read_bytes()
    macho_sign.signature(dylib_bytes, kind=6)
    cd_dylib = daily['executable_cdhash'](dylib_bytes, expected_shift=12)
    cdhashes.append(cd_dylib)
    print(f'SIGNED libelish_appleid.dylib bytes={len(dylib_bytes)} cdhash={cd_dylib}', flush=True)

    # Sign AppleAuthImporter.app bundle with rcodesign (creates _CodeSignature/CodeResources + binds slots)
    app_src = iauth_dir / 'AppleAuthImporter.app'
    require(app_src.is_dir(), f'missing {app_src}')
    app_stage = stage / 'AppleAuthImporter.app'
    shutil.copytree(app_src, app_stage)
    sign(app_stage, 'dev.idroid.ext.appleauth.importer', '--entitlements-xml-file', str(ent_iauth_app))
    code_res = app_stage / '_CodeSignature/CodeResources'
    require(code_res.is_file() and code_res.stat().st_size > 100, 'missing CodeResources after bundle sign')
    app_bin_bytes = (app_stage / 'AppleAuthImporter').read_bytes()
    cd_app = daily['executable_cdhash'](app_bin_bytes, expected_shift=12)
    cdhashes.append(cd_app)
    print(f'SIGNED AppleAuthImporter.app bin_bytes={len(app_bin_bytes)} code_res={code_res.stat().st_size} cdhash={cd_app}', flush=True)

    # Collect all bundle files for NGPUADD2 under apps/AppleAuthImporter.app/...
    app_addon_entries = {}
    for p in sorted(app_stage.rglob('*')):
        if not p.is_file():
            continue
        rel = p.relative_to(app_stage).as_posix()
        addon_name = f'apps/AppleAuthImporter.app/{rel}'
        require(len(addon_name.encode('utf-8')) + 1 <= 160, f'addon path too long: {addon_name}')
        mode = 0o755 if rel == 'AppleAuthImporter' else 0o644
        app_addon_entries[addon_name] = (mode, p.read_bytes())
    print(f'STAGED AppleAuthImporter.app addon_files={len(app_addon_entries)}', flush=True)

    # 2. Build LaunchDaemon plists for all 3 daemons
    state_dir = '/private/var/hakios_sapd/idroid-auth'
    daemon_defs = [
        (
            'org.unixnu.elish.idroid-anisetted',
            ['/private/var/ngpu/bin/idroid-anisetted', '--port', '6969', '--state-dir', state_dir],
            '/private/var/tmp/anisetted-stdout.log',
        ),
        (
            'org.unixnu.elish.idroid-nacd',
            ['/private/var/ngpu/bin/idroid-nacd', '--port', '19836', '--state-dir', state_dir],
            '/private/var/tmp/nacd-stdout.log',
        ),
        (
            'org.unixnu.elish.idroid-fairplayd',
            ['/private/var/ngpu/bin/idroid-fairplayd', '--port', '6968', '--state-dir', state_dir],
            '/private/var/tmp/fairplayd-stdout.log',
        ),
    ]
    daemon_jobs = {}
    daemon_plists = {}
    for label, prog_args, log_path in daemon_defs:
        mem_kib = 524288 if 'nacd' in label else 131072
        job = {
            'Label': label,
            'ProgramArguments': prog_args,
            'RunAtLoad': True,
            'KeepAlive': {'SuccessfulExit': False},
            'UserName': 'root',
            'POSIXSpawnType': 'Interactive',
            'EnablePressuredExit': False,
            'JetsamProperties': {
                'JetsamPriority': -49,
                'JetsamMemoryLimit': mem_kib,
            },
            'ThrottleInterval': 2,
            'StandardOutPath': log_path,
            'StandardErrorPath': log_path,
        }
        daemon_jobs[f'/System/Library/LaunchDaemons/{label}.plist'] = job
        daemon_plists[f'daemons/{label}.plist'] = (0o644, plistlib.dumps(job, fmt=plistlib.FMT_BINARY))

    # Overlay com.apple.jetsamproperties.J120.plist into /System/Library/LaunchDaemons (union mount)
    # so launchd grants idroid-fairplayd 2048 MB Jetsam limit & 32 GiB LogicalWritesLimit from process birth!
    jp_donor = ROOT / 'scripts/wsl/elish-v93-recipes/com.apple.jetsamproperties.J120.donor.plist'
    jp = plistlib.loads(jp_donor.read_bytes())
    v4d = jp['Version4']['Daemon']
    for lbl, mem_mb, io_mb in [
        ('org.unixnu.elish.idroid-fairplayd', 2048, 32768),
        ('org.unixnu.elish.idroid-nacd', 1024, 4096),
        ('org.unixnu.elish.idroid-anisetted', 256, 2048),
    ]:
        v4d['Default'][lbl] = {'EnablePressuredExit': False}
        v4d['Override'][lbl] = {
            'ActiveSoftMemoryLimit': mem_mb,
            'InactiveHardMemoryLimit': mem_mb,
            'LogicalWritesLimit': io_mb,
            'JetsamPriority': 140,
        }
    jp_bytes = plistlib.dumps(jp, fmt=plistlib.FMT_BINARY)
    daemon_plists['daemons/com.apple.jetsamproperties.J120.plist'] = (0o644, jp_bytes)
    print(f'PATCHED com.apple.jetsamproperties.J120.plist bytes={len(jp_bytes)}', flush=True)

    # 3. Parse source image addon + trust cache
    img_raw = args.src.read_bytes()
    head, cur_files = IMG.image_data(args.src, img_raw)
    entries = IMG.TOOLS['parse_addon'](cur_files[IMG.ADDON])
    by_name = {e['name']: e for e in entries}

    orig_cache = by_name['xpc/launchd.plist']['body']
    orig_sig = by_name['xpc/launchd.plist.sig']['body']
    require(daily['sign_cache'](orig_cache, orig_sig) == orig_sig, 'cannot reproduce orig launchd.plist.sig')

    lp = plistlib.loads(orig_cache)
    ld_map = lp.get('LaunchDaemons')
    require(isinstance(ld_map, dict) and len(ld_map) > 100, 'unexpected launchd.plist LaunchDaemons')

    removed_old = ld_map.pop('/System/Library/LaunchDaemons/org.unixnu.elish.redwood-anisetted.plist', None) is not None
    print(f'REMOVED_OLD_REDWOOD_LAUNCHD={removed_old}', flush=True)

    for sys_path, job in daemon_jobs.items():
        ld_map[sys_path] = job

    new_cache = plistlib.dumps(lp, fmt=plistlib.FMT_BINARY)
    new_sig = daily['sign_cache'](new_cache, orig_sig)
    cd_launchd = daily['cdhash'](daily['signed_slots'](new_sig)[0], new_cache)
    cdhashes.append(cd_launchd)
    print(f'SIGNED xpc/launchd.plist jobs={len(ld_map)} cdhash={cd_launchd}', flush=True)

    # 4. Rebuild GpuAddon (NGPUADD2)
    drop_names = {
        'bin/redwood_anisetted',
        'daemons/org.unixnu.elish.redwood-anisetted.plist',
    }
    replacements_map = {
        'xpc/launchd.plist': (0o644, new_cache),
        'xpc/launchd.plist.sig': (0o644, new_sig),
        'addons/ElishAppleID.bundle/libelish_appleid.dylib': (0o755, dylib_bytes),
    }
    additions_map = {
        'bin/idroid-anisetted': (0o755, signed_bins['idroid-anisetted']),
        'bin/idroid-nacd': (0o755, signed_bins['idroid-nacd']),
        'bin/idroid-fairplayd': (0o755, signed_bins['idroid-fairplayd']),
        'bin/idroid-auth-selftest': (0o755, signed_bins['idroid-auth-selftest']),
        **daemon_plists,
        **app_addon_entries,
    }

    records = []
    seen = set()
    for row in entries:
        nm = row['name']
        if nm in drop_names or nm.startswith('apps/AppleAuthImporter.app/'):
            continue
        seen.add(nm)
        if nm in replacements_map:
            mode, body = replacements_map[nm]
            records.append(IMG.TOOLS['addon_entry'](nm, mode, body))
        elif nm in additions_map:
            mode, body = additions_map[nm]
            records.append(IMG.TOOLS['addon_entry'](nm, mode, body))
        else:
            records.append(row['raw'])
    for nm in sorted(additions_map):
        if nm not in seen:
            mode, body = additions_map[nm]
            records.append(IMG.TOOLS['addon_entry'](nm, mode, body))
    for nm in sorted(replacements_map):
        if nm not in seen:
            mode, body = replacements_map[nm]
            records.append(IMG.TOOLS['addon_entry'](nm, mode, body))

    new_addon = IMG.TOOLS['encode_addon'](records)
    parsed_addon = IMG.TOOLS['parse_addon'](new_addon)
    parsed_map = {e['name']: e['body'] for e in parsed_addon}
    for nm, (_, body) in {**replacements_map, **additions_map}.items():
        require(parsed_map[nm] == body, f'addon readback mismatch {nm}')
    for nm in drop_names:
        require(nm not in parsed_map, f'dropped entry still present: {nm}')
    print(f'REBUILT_ADDON entries={len(parsed_addon)} bytes={len(new_addon)} ({len(new_addon)/1048576:.2f} MiB)', flush=True)

    # 5. Rebuild TrustCache: replace/append org.unixnu.elish.iauth module
    old_mods = IMG.TOOLS['parse_trust'](cur_files[IMG.TRUST])
    new_mods = [m for m in old_mods if b'org.unixnu.elish.appleid' not in m and b'org.unixnu.elish.iauth' not in m]
    iauth_hashes = sorted(set(cdhashes))
    iauth_mod = IMG.TOOLS['expected_trust_module'](iauth_hashes, 'org.unixnu.elish.iauth')
    new_mods.append(iauth_mod)
    offsets, cursor = [], 4 + 4 * len(new_mods)
    for item in new_mods:
        offsets.append(cursor)
        cursor += len(item)
    new_trust = struct.pack(f'<{len(new_mods) + 1}I', len(new_mods), *offsets) + b''.join(new_mods)
    require(IMG.TOOLS['parse_trust'](new_trust) == new_mods, 'trust readback')
    for h in iauth_hashes:
        require(bytes.fromhex(h) in new_trust, f'missing cdhash {h}')
    print(f'REBUILT_TRUST modules={len(new_mods)} iauth_hashes={len(iauth_hashes)} bytes={len(new_trust)}', flush=True)

    # 6. Write both -debug-hil.img (watchdog) and -nodog.img
    cfg_hil = cur_files[IMG.CONFIG].decode()
    require(bool(re.search(r'elish-gui-probe-seconds=\d+', cfg_hil)), 'missing watchdog arg in base')
    cfg_nodog = re.sub(r' elish-gui-probe-seconds=\d+', '', cfg_hil)
    require('elish-gui-probe-seconds' not in cfg_nodog and 'elish-r45-watchdog' not in cfg_nodog, 'watchdog still in nodog')

    def write_variant(out_img: Path, cfg_bytes: bytes):
        out_raw = bytearray(img_raw)
        parts = head['sections']
        start = parts['ramdisk']['offset']
        repl = {IMG.ADDON: new_addon, IMG.TRUST: new_trust, IMG.CONFIG: cfg_bytes}
        with IMG.memory_file('esp', out_raw[start:]) as (volume, esp):
            for name, data in repl.items():
                with IMG.memory_file('payload', data) as (src_f, fn):
                    os.utime(src_f.fileno(), (IMG.TOOLS['FIXED_MTIME'],) * 2)
                    subprocess.run(
                        ['mcopy', '-i', esp, '-m', '-o', fn, '::/' + name],
                        check=True,
                        pass_fds=(src_f.fileno(), volume.fileno()),
                        env=dict(os.environ, TZ='UTC'),
                    )
            subprocess.run(['fsck.fat', '-n', esp], pass_fds=(volume.fileno(),), check=True)
            volume.seek(0)
            esp_data = volume.read()
            require(len(esp_data) == parts['ramdisk']['bytes'], 'ramdisk size')
            out_raw[start:] = esp_data
        update = IMG.PACK['parser']('mkbootimg.py')['update_sha']
        update.__globals__['filesize'] = lambda stream: stream.getbuffer().nbytes
        ident = hashlib.sha1()
        for key_name in ('kernel', 'ramdisk', 'second', 'recovery_dtbo'):
            part = parts.get(key_name)
            update(ident, io.BytesIO(out_raw[part['offset']:part['offset'] + part['bytes']]) if part else None)
        out_raw[head['id_offset']:head['id_offset'] + ident.digest_size] = ident.digest()
        out_img.parent.mkdir(parents=True, exist_ok=True)
        out_img.write_bytes(bytes(out_raw))
        rb = out_img.read_bytes()
        _, rb_files = IMG.image_data(out_img, rb)
        require(rb_files[IMG.ADDON] == new_addon and rb_files[IMG.TRUST] == new_trust and rb_files[IMG.CONFIG] == cfg_bytes, 'readback mismatch')
        return hashlib.sha256(rb).hexdigest(), len(rb)

    hil_img = args.out_dir / f'{args.tag}-debug-hil.img'
    nodog_img = args.out_dir / f'{args.tag}-nodog.img'
    sha_hil, sz_hil = write_variant(hil_img, cfg_hil.encode())
    sha_nodog, sz_nodog = write_variant(nodog_img, cfg_nodog.encode())
    print(f'PACKED_IAUTH_V93_HIL={hil_img} sha256={sha_hil} bytes={sz_hil}', flush=True)
    print(f'PACKED_IAUTH_V93_NODOG={nodog_img} sha256={sha_nodog} bytes={sz_nodog}', flush=True)


if __name__ == '__main__':
    main()
