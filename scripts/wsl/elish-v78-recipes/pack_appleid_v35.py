#!/usr/bin/env python3
"""Inject signed redwood_anisetted + libelish_appleid.dylib + launchd cache entry +
TrustCache module (and optionally latest gpuopt-v4 bundle) into an ElishCLPC v3.2 boot image.
Produces BOTH -debug-hil.img (240s watchdog) and -nodog.img (unflashed candidate).
"""
import argparse
import hashlib
import io
import os
from pathlib import Path
import plistlib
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
from macho_sign import require, sign, verify_metal

daily = runpy.run_path(str(WT / 'scripts/pack-b2-daily-addon.py'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', type=Path, default=ROOT / '.local/images/elish-clpc-v32-psci-appleid/elish-clpc-v32-psci-appleid-debug-hil.img')
    ap.add_argument('--out-dir', type=Path, default=ROOT / '.local/images/elish-clpc-v32-appleid')
    ap.add_argument('--tag', default='elish-clpc-v32-appleid')
    ap.add_argument('--gpu-bundle', type=Path, default=None, help='Optional NativeAdrenoMetal.bundle dir to swap in')
    ap.add_argument('--prune-dead-daemons', action='store_true')
    args = ap.parse_args()

    appleid_dir = ROOT / '.local/win-draw-work/appleid-01'
    stage = ROOT / '.local/win-draw-work/appleid-01/signed'
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)

    # 1. Sign redwood_anisetted (with entitlements matching adrenoprobed/BlueTool) and libelish_appleid.dylib
    anisetted_bin = stage / 'redwood_anisetted'
    appleid_dylib = stage / 'libelish_appleid.dylib'
    ent_xml = stage / 'redwood-anisetted.entitlements.plist'
    ent_xml.write_bytes(plistlib.dumps({
        'com.apple.private.security.no-container': True,
        'platform-application': True,
    }, fmt=plistlib.FMT_XML))
    shutil.copy2(appleid_dir / 'redwood_anisetted', anisetted_bin)
    shutil.copy2(appleid_dir / 'libelish_appleid.dylib', appleid_dylib)
    macho_sign.sign_executable(anisetted_bin, 'org.unixnu.elish.redwood-anisetted', ent_xml)
    sign(appleid_dylib, 'org.unixnu.elish.appleid')

    anisetted_bytes = anisetted_bin.read_bytes()
    dylib_bytes = appleid_dylib.read_bytes()
    macho_sign.signature(anisetted_bytes, kind=2)
    macho_sign.signature(dylib_bytes, kind=6)
    cd_anisetted = daily['executable_cdhash'](anisetted_bytes, expected_shift=12)
    cd_dylib = daily['executable_cdhash'](dylib_bytes, expected_shift=12)
    print(f'SIGNED redwood_anisetted cdhash={cd_anisetted} (entitlements verified)', flush=True)
    print(f'SIGNED libelish_appleid.dylib cdhash={cd_dylib}', flush=True)

    # 2. Build LaunchDaemon plist for redwood_anisetted (matches adrenoprobed policy)
    daemon_job = {
        'Label': 'org.unixnu.elish.redwood-anisetted',
        'ProgramArguments': ['/private/var/ngpu/bin/redwood_anisetted'],
        'RunAtLoad': True,
        'KeepAlive': {'SuccessfulExit': False},
        'UserName': 'root',
        'POSIXSpawnType': 'Interactive',
        'EnablePressuredExit': False,
        'ThrottleInterval': 2,
        'StandardOutPath': '/private/var/tmp/redwood-anisetted.log',
        'StandardErrorPath': '/private/var/tmp/redwood-anisetted.log',
    }
    daemon_plist_bytes = plistlib.dumps(daemon_job, fmt=plistlib.FMT_BINARY)
    daemon_sys_path = '/System/Library/LaunchDaemons/org.unixnu.elish.redwood-anisetted.plist'

    # 3. Parse source image addon + trust cache
    img_raw = args.src.read_bytes()
    head, cur_files = IMG.image_data(args.src, img_raw)
    entries = IMG.TOOLS['parse_addon'](cur_files[IMG.ADDON])
    by_name = {e['name']: e for e in entries}

    # Verify original xpc/launchd.plist signature reproduces cleanly
    orig_cache = by_name['xpc/launchd.plist']['body']
    orig_sig = by_name['xpc/launchd.plist.sig']['body']
    require(daily['sign_cache'](orig_cache, orig_sig) == orig_sig, 'cannot reproduce orig launchd.plist.sig')

    lp = plistlib.loads(orig_cache)
    ld_map = lp.get('LaunchDaemons')
    require(isinstance(ld_map, dict) and len(ld_map) > 100, 'unexpected launchd.plist LaunchDaemons')
    ld_map[daemon_sys_path] = daemon_job
    if args.prune_dead_daemons:
        prune_keys = [
            # Tier 1: Dead SEP/DRM daemons (unblocks locationd, Maps, AppStore, Date & Time, HLS media)
            '/System/Library/LaunchDaemons/com.apple.fairplayd.A2.plist',
            '/System/Library/LaunchDaemons/com.apple.fairplaydeviceidentityd.plist',
            '/System/Library/LaunchDaemons/com.apple.lskdd.plist',
            '/System/Library/LaunchDaemons/com.apple.devicecheckd.plist',
            '/System/Library/LaunchDaemons/com.apple.seserviced.plist',
            '/System/Library/LaunchDaemons/com.apple.watchdogd.plist',
            '/System/Library/LaunchDaemons/com.apple.DumpPanic.plist',
            # Tier 2: Telemetry / analytics / profiling storms (cuts idle CPU & power spikes)
            '/System/Library/LaunchDaemons/com.apple.rtcreportingd.plist',
            '/System/Library/LaunchDaemons/com.apple.wifianalyticsd.plist',
            '/System/Library/LaunchDaemons/com.apple.analyticsd.plist',
            '/System/Library/LaunchDaemons/com.apple.audioanalyticsd.plist',
            '/System/Library/LaunchDaemons/com.apple.geoanalyticsd.plist',
            '/System/Library/LaunchDaemons/com.apple.signpost.signpost_reporter.plist',
            '/System/Library/LaunchDaemons/com.apple.systemstats.microstackshot_periodic.plist',
            '/System/Library/LaunchDaemons/com.apple.ap.adprivacyd.plist',
            '/System/Library/LaunchDaemons/com.apple.parsec-fbf.plist',
            '/System/Library/LaunchDaemons/com.apple.triald.plist',
            '/System/Library/LaunchDaemons/com.apple.diagnosticspushd.plist',
            '/System/Library/LaunchDaemons/com.apple.cloudtelemetryd.plist',
            '/System/Library/LaunchDaemons/com.apple.libsqlite3.dbtelemetryd.plist',
            '/System/Library/LaunchDaemons/com.apple.proactiveeventtrackerd.plist',
            # Tier 3: Non-essential Duet / ML / HomeKit / ScreenTime / MDM / Watch background storms
            '/System/Library/LaunchDaemons/com.apple.homed.plist',
            '/System/Library/LaunchDaemons/com.apple.photoanalysisd.plist',
            '/System/Library/LaunchDaemons/com.apple.mediaanalysisd.plist',
            '/System/Library/LaunchDaemons/com.apple.mediaanalysisd.service.plist',
            '/System/Library/LaunchDaemons/com.apple.accessoryupdaterd.plist',
            '/System/Library/LaunchDaemons/com.apple.Maps.geocorrectiond.plist',
            '/System/Library/LaunchDaemons/com.apple.biomesyncd.plist',
            '/System/Library/LaunchDaemons/com.apple.suggestd.plist',
            '/System/Library/LaunchDaemons/com.apple.coreduetd.plist',
            '/System/Library/LaunchDaemons/com.apple.contextstored.plist',
            '/System/Library/LaunchDaemons/com.apple.siriknowledged.plist',
            '/System/Library/LaunchDaemons/com.apple.duetexpertd.plist',
            '/System/Library/LaunchDaemons/com.apple.routined.plist',
            '/System/Library/LaunchDaemons/com.apple.findmy.findmybeaconingd.plist',
            '/System/Library/LaunchDaemons/com.apple.pipelined.plist',
            '/System/Library/LaunchDaemons/com.apple.watchpresenced.plist',
            '/System/Library/LaunchDaemons/com.apple.rapportd.plist',
            '/System/Library/LaunchDaemons/com.apple.ScreenTimeAgent.plist',
            '/System/Library/LaunchDaemons/com.apple.UsageTrackingAgent.plist',
            '/System/Library/LaunchDaemons/com.apple.FamilyControlsAgent.plist',
            '/System/Library/LaunchDaemons/com.apple.ManagedSettingsAgent.plist',
            '/System/Library/LaunchDaemons/com.apple.dmd.plist',
            '/System/Library/LaunchDaemons/com.apple.studentd.plist',
            '/System/Library/LaunchDaemons/com.apple.ndoagent.plist',
            '/System/Library/LaunchDaemons/com.apple.askpermissiond.plist',
            '/System/Library/LaunchDaemons/com.apple.watchlistd.plist',
            '/System/Library/LaunchDaemons/com.apple.sportsd.plist',
            '/System/Library/LaunchDaemons/com.apple.atc.plist',
            # Tier 4: Clients of homed/rapportd/biomesyncd/MDM (kills announced 66-hit spin loop!)
            '/System/Library/LaunchDaemons/com.apple.announced.plist',
            '/System/Library/LaunchDaemons/com.apple.homeenergyd.plist',
            '/System/Library/LaunchDaemons/com.apple.companiond.plist',
            '/System/Library/LaunchDaemons/com.apple.companion_proxy.plist',
            '/System/Library/LaunchDaemons/com.apple.continuitycaptured.plist',
            '/System/Library/LaunchDaemons/com.apple.biomed.plist',
            '/System/Library/LaunchDaemons/com.apple.siriactionsd.plist',
            '/System/Library/LaunchDaemons/com.apple.siriinferenced.plist',
            '/System/Library/LaunchDaemons/com.apple.siri.sirireaderd.plist',
            '/System/Library/LaunchDaemons/com.apple.SiriTTSTrainingAgent.plist',
            '/System/Library/LaunchDaemons/com.apple.devicemanagementclient.mdmd.plist',
            '/System/Library/LaunchDaemons/com.apple.devicemanagementclient.mdmuserd.plist',
            # Tier 5: Observed idle spinners / Apple SMC powerlog / FindMy U1 / baseband/OTA telemetry
            '/System/Library/LaunchDaemons/com.apple.icloud.searchpartyd.plist',
            '/System/Library/LaunchDaemons/com.apple.PerfPowerServices.plist',
            '/System/Library/LaunchDaemons/com.apple.PerfPowerServicesExtended.plist',
            '/System/Library/LaunchDaemons/com.apple.powerlogHelperd.plist',
            '/System/Library/LaunchDaemons/com.apple.imautomatichistorydeletionagent.plist',
            '/System/Library/LaunchDaemons/com.apple.DumpBasebandCrash.plist',
            '/System/Library/LaunchDaemons/com.apple.OTACrashCopier.plist',
            '/System/Library/LaunchDaemons/com.apple.ProxiedCrashCopier.ProxyingDevice.plist',
            '/System/Library/LaunchDaemons/com.apple.feedbackd.plist',
            '/System/Library/LaunchDaemons/com.apple.tipsd.plist',
            '/System/Library/LaunchDaemons/com.apple.iosdiagnosticsd.plist',
            # Tier 6 (caught waking CPU/Gold during v70 50s static idle):
            '/System/Library/LaunchDaemons/com.apple.softwareupdated.plist',
            '/System/Library/LaunchDaemons/com.apple.diagnosticextensionsd.plist',
            '/System/Library/LaunchDaemons/com.apple.remotemanagementd.plist',
            # Tier 7: Real softwareupdated plist key + dead SEP/OTA/analytics helpers
            '/System/Library/LaunchDaemons/com.apple.mobile.softwareupdated.plist',
            '/System/Library/LaunchDaemons/com.apple.softwareupdateservicesd.plist',
            '/System/Library/LaunchDaemons/com.apple.OTATaskingAgent.plist',
            '/System/Library/LaunchDaemons/com.apple.SepUpdateTimer.plist',
            '/System/Library/LaunchDaemons/com.apple.RemoteManagementAgent.plist',
            '/System/Library/LaunchDaemons/com.apple.osanalytics.osanalyticshelper.plist',
            '/System/Library/LaunchDaemons/com.apple.logd_reporter.plist',
            '/System/Library/LaunchDaemons/com.apple.hangreporter.plist',
            # Tier 8: Non-existent hardware on elish (no NFC, no TouchID/Mesa, no Apple Pay/Watch/Fitness)
            '/System/Library/LaunchDaemons/com.apple.nfcd.plist',
            '/System/Library/LaunchDaemons/com.apple.passd.plist',
            '/System/Library/LaunchDaemons/com.apple.biometrickitd.mesa.plist',
            '/System/Library/LaunchDaemons/com.apple.fitnesscoachingd.plist',
            '/System/Library/LaunchDaemons/com.apple.healthrecordsd.plist',
            '/System/Library/LaunchDaemons/com.apple.sirittsd.plist',
        ]
        pruned = [k for k in prune_keys if ld_map.pop(k, None) is not None]
        print(f'PRUNED_DEAD_DAEMONS count={len(pruned)}: {[Path(k).stem for k in pruned]}', flush=True)
    new_cache = plistlib.dumps(lp, fmt=plistlib.FMT_BINARY)
    new_sig = daily['sign_cache'](new_cache, orig_sig)
    cd_launchd = daily['cdhash'](daily['signed_slots'](new_sig)[0], new_cache)
    print(f'SIGNED xpc/launchd.plist jobs={len(ld_map)} cdhash={cd_launchd}', flush=True)

    # Optional GPU bundle swap
    metal_bundle = None
    main_sig = drv_sig = None
    old_main = old_drv = None
    if args.gpu_bundle is not None:
        main_sig, drv_sig = verify_metal(args.gpu_bundle)
        metal_bundle = {
            name: (args.gpu_bundle / name).read_bytes()
            for name in ('Info.plist', 'gpu-build.json', 'libvulkan_freedreno.dylib', 'NativeAdrenoMetal', '_CodeSignature/CodeResources')
        }
        old_metal = {e['name'].removeprefix(IMG.PREFIX): e['body'] for e in entries if e['name'].startswith(IMG.PREFIX)}
        old_res = {1: old_metal['Info.plist'], 3: old_metal['_CodeSignature/CodeResources']}
        old_main, _ = macho_sign.signature(old_metal['NativeAdrenoMetal'], kind=8, resources=old_res)
        old_drv, _ = macho_sign.signature(old_metal['libvulkan_freedreno.dylib'], kind=6)
        print(f'GPU_BUNDLE_SWAP main={main_sig["cdhash"][:16]} drv={drv_sig["cdhash"][:16]}', flush=True)

    # 4. Rebuild GpuAddon (NGPUADD2)
    replacements_map = {
        'xpc/launchd.plist': (0o644, new_cache),
        'xpc/launchd.plist.sig': (0o644, new_sig),
    }
    additions_map = {
        'bin/redwood_anisetted': (0o755, anisetted_bytes),
        'addons/ElishAppleID.bundle/libelish_appleid.dylib': (0o755, dylib_bytes),
        'daemons/org.unixnu.elish.redwood-anisetted.plist': (0o644, daemon_plist_bytes),
    }

    records = []
    seen = set()
    for row in entries:
        nm = row['name']
        seen.add(nm)
        if nm in replacements_map:
            mode, body = replacements_map[nm]
            records.append(IMG.TOOLS['addon_entry'](nm, mode, body))
        elif nm in additions_map:
            mode, body = additions_map[nm]
            records.append(IMG.TOOLS['addon_entry'](nm, mode, body))
        elif metal_bundle is not None and nm.startswith(IMG.PREFIX):
            key = nm.removeprefix(IMG.PREFIX)
            if row['body'] != metal_bundle[key]:
                records.append(IMG.TOOLS['addon_entry'](nm, row['mode'], metal_bundle[key]))
            else:
                records.append(row['raw'])
        else:
            records.append(row['raw'])
    for nm in sorted(additions_map):
        if nm not in seen:
            mode, body = additions_map[nm]
            records.append(IMG.TOOLS['addon_entry'](nm, mode, body))

    new_addon = IMG.TOOLS['encode_addon'](records)
    parsed_addon = IMG.TOOLS['parse_addon'](new_addon)
    parsed_map = {e['name']: e['body'] for e in parsed_addon}
    for nm, (_, body) in {**replacements_map, **additions_map}.items():
        require(parsed_map[nm] == body, f'addon readback mismatch {nm}')
    print(f'REBUILT_ADDON entries={len(parsed_addon)} bytes={len(new_addon)}', flush=True)

    # 5. Rebuild TrustCache: update Metal module if swapped + append AppleID module
    old_mods = IMG.TOOLS['parse_trust'](cur_files[IMG.TRUST])
    new_mods = list(old_mods)
    if metal_bundle is not None:
        metal_mod_indices = [
            i for i, mod in enumerate(old_mods)
            if bytes.fromhex(old_main['cdhash']) in mod and bytes.fromhex(old_drv['cdhash']) in mod
        ]
        require(len(metal_mod_indices) == 1, f'Unexpected metal trust mod indices: {metal_mod_indices}')
        new_pair = sorted({main_sig['cdhash'], drv_sig['cdhash']})
        new_mods[metal_mod_indices[0]] = IMG.TOOLS['expected_trust_module'](new_pair, 'org.unixnu.owner')

    appleid_hashes = sorted({cd_anisetted, cd_dylib, cd_launchd})
    appleid_mod = IMG.TOOLS['expected_trust_module'](appleid_hashes, 'org.unixnu.elish.appleid')
    new_mods.append(appleid_mod)
    offsets, cursor = [], 4 + 4 * len(new_mods)
    for item in new_mods:
        offsets.append(cursor)
        cursor += len(item)
    new_trust = struct.pack(f'<{len(new_mods) + 1}I', len(new_mods), *offsets) + b''.join(new_mods)
    require(IMG.TOOLS['parse_trust'](new_trust) == new_mods, 'trust readback')
    for h in appleid_hashes:
        require(bytes.fromhex(h) in new_trust, f'missing cdhash {h}')
    print(f'REBUILT_TRUST modules={len(new_mods)} bytes={len(new_trust)}', flush=True)

    # 6. Write both -debug-hil.img (watchdog) and -nodog.img
    cfg_hil = cur_files[IMG.CONFIG].decode()
    import re as _re
    require(bool(_re.search(r'elish-gui-probe-seconds=\d+', cfg_hil)), 'missing watchdog arg in base')
    cfg_nodog = _re.sub(r' elish-gui-probe-seconds=\d+', '', cfg_hil)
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
    print(f'PACKED_APPLEID_HIL={hil_img} sha256={sha_hil} bytes={sz_hil}')
    print(f'PACKED_APPLEID_NODOG={nodog_img} sha256={sha_nodog} bytes={sz_nodog}')


if __name__ == '__main__':
    main()
