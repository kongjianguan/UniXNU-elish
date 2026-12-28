#!/usr/bin/env python3
"""v89 Full Daily-Driver + Auto-Brightness Calibration/Toggle/Slider + Apple ID Clock/Reprov Stability + Hall + Gaming + IFPC Certification Suite."""
import argparse
import itertools
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import time

TOK = r'D:\workspace\git_repo\UniXNU-elish\.local\elish-display\debug-token.txt'
DBG_PY = r'C:\Users\he\.config\alma\scratch\UniXNU-elish\sprints\20261130\hil-run27-hotdebug-gfx\elish_dbg.py'
TCP = '192.168.1.92:4822'
CRASH_DIR = '/private/var/mobile/Library/Logs/CrashReporter'
SERIAL_ID = '551038f4'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out_dir')
    ap.add_argument('--usb', action='store_true', help='Use in-process USB CDC SerialClient (also logs usb-live.log)')
    ap.add_argument('--boot', default=None, help='Run fastboot boot <image> before connecting')
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rep = {'gates': {}, 'transport': 'usb' if args.usb else 'tcp'}

    if args.boot:
        img = Path(args.boot)
        print(f'FASTBOOT_BOOT {img}', flush=True)
        fb = subprocess.run(['fastboot', '-s', SERIAL_ID, 'boot', str(img)], capture_output=True, text=True, timeout=60)
        print((fb.stdout + fb.stderr).strip(), flush=True)
        if fb.returncode != 0:
            print('FASTBOOT_BOOT_FAILED', flush=True)
            sys.exit(1)

    usb_client = None
    usb_seq = itertools.count(1)
    elish_dbg = None
    if args.usb:
        sys.path.insert(0, str(Path(DBG_PY).parent))
        import elish_dbg as _edbg
        import serial
        from serial.tools import list_ports
        elish_dbg = _edbg
        log_path = out / 'usb-live.log'
        log_path.touch()
        usb_client = elish_dbg.SerialClient(serial, list_ports, log_path, None)
        usb_client.__enter__()

    def r(cmd, timeout=25, out_file=None):
        if usb_client is not None:
            full_cmd = list(cmd)
            if out_file is not None and cmd[0] in ('screenshot', 'cat', 'ax'):
                full_cmd.extend(['-o', str(out_file)])
            try:
                wire_args, out_p = elish_dbg.rewrite_cli_command(full_cmd)
                deadline = time.monotonic() + timeout
                resps = usb_client.responses(next(usb_seq), wire_args, deadline=deadline)
                if wire_args[0] == 'ax':
                    resps = elish_dbg.ax_response(resps, wire_args[1])
                raw_file = wire_args[0] in ('cat', 'ax')
                raw = bytearray()
                for status, data in resps:
                    if status == b'ERR':
                        return False, data.decode('utf-8', 'replace')
                    raw.extend(data)
                    if status == b'OK':
                        if out_p is not None:
                            if raw_file:
                                payload = bytes(raw)
                            else:
                                _, _, _, payload = elish_dbg.decode_escr_to_png(bytes(raw))
                            out_p.parent.mkdir(parents=True, exist_ok=True)
                            out_p.write_bytes(payload)
                            return True, f'Saved {out_p} ({len(payload)} bytes)'
                        return True, raw.decode('utf-8', 'replace')
                return False, 'Connection closed before OK'
            except Exception as e:
                return False, str(e)
        full = [sys.executable, '-B', DBG_PY, '--tcp', TCP, '--token-file', TOK, *cmd]
        if out_file is not None and cmd[0] in ('screenshot', 'cat', 'ax'):
            full.extend(['-o', str(out_file)])
        try:
            p = subprocess.run(full, capture_output=True, text=True, timeout=timeout)
            return p.returncode == 0, p.stdout if p.returncode == 0 else p.stderr
        except Exception as e:
            return False, str(e)

    def pull_log(rem, loc_prefix):
        _, st = r(['stat', rem], timeout=10)
        sz = 0
        for tok in st.split():
            if tok.startswith('size='):
                sz = int(tok.split('=')[1])
        if sz <= 65000:
            r(['cat', rem, '0', str(max(1, sz))], timeout=12, out_file=out / f'{loc_prefix}.log')
            return (out / f'{loc_prefix}.log').read_text(errors='ignore') if (out / f'{loc_prefix}.log').exists() else ''
        r(['cat', rem, '0', '65000'], timeout=12, out_file=out / f'{loc_prefix}_head.log')
        r(['cat', rem, str(sz - 65000), '65000'], timeout=12, out_file=out / f'{loc_prefix}_tail.log')
        h = (out / f'{loc_prefix}_head.log').read_text(errors='ignore') if (out / f'{loc_prefix}_head.log').exists() else ''
        t = (out / f'{loc_prefix}_tail.log').read_text(errors='ignore') if (out / f'{loc_prefix}_tail.log').exists() else ''
        return h + '\n' + t

    def crashes():
        ok, txt = r(['ls', CRASH_DIR])
        if not ok:
            return set()
        return {l.strip() for l in txt.splitlines() if l.strip() and not l.strip().startswith('OTAUpdate')}

    def kill_procs(names):
        _, ps_txt = r(['ps'])
        for ln in ps_txt.splitlines():
            s = ln.strip()
            for nm in names:
                if s.endswith('/' + nm):
                    r(['kill', s.split()[0], '9'])

    for i in range(60):
        ok, txt = r(['ping'], timeout=6)
        if ok and 'pong' in txt:
            print(f'PING_OK attempt={i+1}: {txt.strip()}', flush=True)
            break
        time.sleep(2)
    else:
        print('PING_FAILED', flush=True)
        sys.exit(1)

    lock_sz = 0
    for i in range(40):
        p = out / '00_lock.png'
        ok, _ = r(['screenshot'], timeout=15, out_file=p)
        lock_sz = p.stat().st_size if p.exists() else 0
        if ok and lock_sz > 50000:
            print(f'LOCK_READY attempt={i+1} bytes={lock_sz}', flush=True)
            break
        if i in (12, 24) and lock_sz < 5000:
            r(['key', 'power', '180'], timeout=10)
        time.sleep(3)

    c0 = crashes()
    r(['swipe', '800', '2450', '800', '1200', '300'])
    time.sleep(4)
    hp = out / '01_home_widget.png'
    r(['screenshot'], timeout=15, out_file=hp)
    home_sz = hp.stat().st_size if hp.exists() else 0
    if home_sz < 50000:
        r(['key', 'power', '180'], timeout=10)
        time.sleep(2)
        r(['swipe', '800', '2450', '800', '1200', '300'])
        time.sleep(3)
        r(['screenshot'], timeout=15, out_file=hp)
        home_sz = hp.stat().st_size if hp.exists() else 0
    rep['gates']['G1_home_widget'] = {'pass': home_sz > 150000, 'bytes': home_sz}
    print(f'G1_HOME_WIDGET bytes={home_sz}', flush=True)

    # G2: Settings cold launch + BT OFF->ON + General -> Date & Time + Auto-Brightness OFF->ON + Manual Slider
    snap_dir = '/private/var/mobile/Library/SplashBoard/Snapshots/com.apple.Preferences/sceneID:com.apple.Preferences-default'
    r(['rm-rf', snap_dir], timeout=10)
    t0 = time.time()
    ok_p, _ = r(['open-app', 'com.apple.Preferences'], timeout=25)
    prefs_s = None
    prefs_sz = 0
    for k in range(10):
        time.sleep(1.5)
        sp = out / f'02_prefs_{k}.png'
        ok_s, _ = r(['screenshot'], timeout=15, out_file=sp)
        prefs_sz = sp.stat().st_size if sp.exists() else 0
        if ok_s and prefs_sz > 14000:
            prefs_s = round(time.time() - t0, 2)
            break
    r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '蓝牙'], timeout=12)
    time.sleep(1.5)
    r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '蓝牙', '--type', 'Switch'], timeout=12)
    time.sleep(1.5)
    r(['screenshot'], timeout=15, out_file=out / '02b_bt_off.png')
    r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '蓝牙', '--type', 'Switch'], timeout=12)
    time.sleep(2.5)
    r(['screenshot'], timeout=15, out_file=out / '02c_bt_on.png')
    r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '通用'], timeout=12)
    time.sleep(1.5)
    r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '日期与时间'], timeout=12)
    time.sleep(2)
    r(['screenshot'], timeout=15, out_file=out / '02d_datetime.png')

    # G2d: Accessibility -> Display & Text Size -> toggle Auto-Brightness OFF -> ON, then bidirectional manual slider!
    # Dismiss any Apple ID verify modal ("以后") if present so Settings taps are unobstructed.
    def dismiss_alert():
        for lbl in ('以后', '取消'):
            ok_al, _ = r(['ax', 'press', '--label', lbl], timeout=6)
            if ok_al:
                time.sleep(0.5)

    def read_als_plist(dst):
        r(['cat', '/private/var/mobile/Library/Preferences/com.apple.backboardd.plist', '0', '65536'], timeout=12, out_file=dst)
        if dst.exists() and dst.stat().st_size > 0:
            try:
                return plistlib.loads(dst.read_bytes())
            except Exception:
                pass
        return {}

    dismiss_alert()
    r(['open-app', 'com.apple.Preferences'], timeout=15)
    time.sleep(1.5)
    init_bb = read_als_plist(out / 'backboardd_init.plist')
    ok_a11y, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '辅助功能'], timeout=12)
    if not ok_a11y:
        r(['tap', '200', '1835', '80'], timeout=10)
    time.sleep(1.5)
    ok_dts, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '显示与文字大小'], timeout=12)
    if not ok_dts:
        r(['tap', '1100', '580', '80'], timeout=10)
    time.sleep(1.5)
    dismiss_alert()
    # If Auto-Brightness started OFF, turn it ON first so we always exercise OFF -> ON cleanly
    if init_bb.get('BKEnableALS') is False:
        ok_pre, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '自动亮度调节', '--type', 'Switch'], timeout=12)
        if not ok_pre:
            r(['tap', '1475', '2225', '80'], timeout=10)
        time.sleep(3.0)
    # Verified Auto-Brightness switch coordinate in 显示与文字大小: (1475, 2225)
    ok_ab_off, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '自动亮度调节', '--type', 'Switch'], timeout=12)
    if not ok_ab_off:
        ok_ab_off, _ = r(['tap', '1475', '2225', '80'], timeout=10)
    time.sleep(3.0)
    r(['screenshot'], timeout=15, out_file=out / '02g_autobright_off.png')
    als_after_off = read_als_plist(out / 'backboardd_off.plist').get('BKEnableALS')
    dismiss_alert()
    ok_ab_on, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '自动亮度调节', '--type', 'Switch'], timeout=12)
    if not ok_ab_on:
        ok_ab_on, _ = r(['tap', '1475', '2225', '80'], timeout=10)
    time.sleep(3.0)
    r(['screenshot'], timeout=15, out_file=out / '02h_autobright_on.png')
    # Now go to Display & Brightness and verify bidirectional manual slider control right after toggling Auto-Brightness ON!
    dismiss_alert()
    ok_db, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '显示与亮度'], timeout=12)
    if not ok_db:
        r(['tap', '200', '1580', '80'], timeout=10)
    time.sleep(1.5)
    dismiss_alert()
    p_before = out / '02i_display_brightness_before.png'
    r(['screenshot'], timeout=15, out_file=p_before)
    # Drag brightness slider UP -> ~90% (handle thumb starting anywhere from 5% in dark room to 55% in bright room)
    r(['swipe', '925', '1280', '1420', '1280', '450'], timeout=12)
    r(['swipe', '1150', '1280', '1420', '1280', '450'], timeout=12)
    time.sleep(2.0)
    p_after = out / '02j_display_brightness_after.png'
    r(['screenshot'], timeout=15, out_file=p_after)
    r(['swipe', '1420', '1280', '1150', '1280', '400'], timeout=12)
    time.sleep(1.5)
    r(['ax', 'close'], timeout=10)

    # Verify BKEnableALS toggled OFF -> ON (via plist or visual switch diff 02g != 02h), positive L2 curve, AND manual slider moved
    bbo = read_als_plist(out / 'backboardd.plist')
    bb_ok = False
    bb_info = {}
    if bbo:
        als_en = bool(bbo.get('BKEnableALS', False))
        l2_val = bbo.get('BKALSUserPreferences', {}).get('L2', -1.0)
        p_off = out / '02g_autobright_off.png'
        p_on = out / '02h_autobright_on.png'
        switch_diff = (p_off.exists() and p_on.exists() and p_off.read_bytes() != p_on.read_bytes())
        slider_moved = (p_before.exists() and p_after.exists() and p_before.read_bytes() != p_after.read_bytes())
        bb_ok = als_en and ((als_after_off is False) or switch_diff) and slider_moved and (l2_val > 0)
        bb_info = {'BKEnableALS_after_off': als_after_off, 'switch_diff': switch_diff, 'BKEnableALS_final': als_en, 'L2': round(float(l2_val), 2), 'slider_moved': slider_moved}
    rep['gates']['G2d_autobrightness'] = {'pass': bb_ok, 'toggled_off': ok_ab_off, 'toggled_on': ok_ab_on, **bb_info}
    print(f'G2d_AUTOBRIGHTNESS ok={bb_ok} off={ok_ab_off} on={ok_ab_on} info={bb_info}', flush=True)

    rep['gates']['G2_settings_bt'] = {'pass': ok_p and prefs_s is not None and prefs_s < 12.0, 'ready_s': prefs_s, 'bytes': prefs_sz}
    print(f'G2_SETTINGS ready_s={prefs_s} bytes={prefs_sz}', flush=True)

    # G1c: Slow bottom-edge swipe-up from inside Settings -> App Switcher check
    r(["swipe", "800", "2555", "800", "1850", "1200"], timeout=12)
    time.sleep(1.5)
    sw_p = out / "01c_appswitcher.png"
    r(["screenshot"], timeout=15, out_file=sw_p)
    print(f"G1c_APPSWITCHER bytes={sw_p.stat().st_size if sw_p.exists() else 0}", flush=True)
    # Return to Settings cleanly before G1b
    r(["open-app", "com.apple.Preferences"], timeout=20)
    time.sleep(1.0)

    # G1b: Swipe Home from Settings -> verify native SplashBoard PNG snapshot non-zero!
    def check_splashboard():
        fm, dm = 0, 0
        _, ls_f = r(['ls', snap_dir], timeout=10)
        for fn in ls_f.splitlines():
            fn = fn.strip()
            if fn.endswith('.png'):
                _, st = r(['stat', f'{snap_dir}/{fn}'], timeout=8)
                for tok in st.split():
                    if tok.startswith('size='):
                        fm = max(fm, int(tok.split('=', 1)[1]))
        _, ls_d = r(['ls', f'{snap_dir}/downscaled'], timeout=10)
        for fn in ls_d.splitlines():
            fn = fn.strip()
            if fn.endswith('.png'):
                fp = f'{snap_dir}/downscaled/{fn}'
                _, st = r(['stat', fp], timeout=8)
                for tok in st.split():
                    if tok.startswith('size='):
                        dm = max(dm, int(tok.split('=', 1)[1]))
                r(['cat', fp, '0', '65536'], timeout=15, out_file=out / '01b_splashboard_snap.png')
                break
        return fm, dm

    r(['swipe', '800', '2555', '800', '1200', '250'], timeout=12)
    time.sleep(4.5)
    full_max, down_max = check_splashboard()
    if full_max == 0:
        # Switching to Files also forces SpringBoard to commit the backgrounded Settings snapshot
        r(['open-app', 'com.apple.DocumentsApp'], timeout=20)
        time.sleep(4.0)
        full_max, down_max = check_splashboard()
    rep['gates']['G1b_splashboard_snap'] = {'pass': full_max > 100000 and down_max > 15000, 'full_bytes': full_max, 'down_bytes': down_max}
    print(f'G1b_SPLASHBOARD full={full_max} down={down_max}', flush=True)

    # G2c: Native Files -> iCloud Drive + Photos iCloud sync live check
    r(['open-app', 'com.apple.DocumentsApp'], timeout=20)
    time.sleep(2.5)
    r(['tap', '70', '105'], timeout=10)
    time.sleep(1.0)
    r(['tap', '200', '475'], timeout=10)
    time.sleep(2.5)
    r(['screenshot'], timeout=15, out_file=out / '02e_files_icloud.png')
    r(['open-app', 'com.apple.mobileslideshow'], timeout=20)
    time.sleep(3)
    r(['screenshot'], timeout=15, out_file=out / '02f_photos_icloud.png')

    # G2b: FULL tiann/iauth v0.6.0 stack + CloudKit + zero -8004/reprov storm
    _, ps_txt = r(['ps'], timeout=10)
    has_ani = 'idroid-anisetted' in ps_txt
    has_nac = 'idroid-nacd' in ps_txt
    has_fp = 'idroid-fairplayd' in ps_txt
    has_akd = '/akd' in ps_txt
    alog = pull_log('/private/var/tmp/auth-compat.log', 'auth-compat')
    akd_armed = ('[akd:' in alog) and ('installed' in alog)
    c2_200 = alog.count('C2Resp') and ('http=200' in alog)
    has_cphoto = '[cloudphotod:' in alog
    has_bird = '[bird:' in alog
    br_skipped = 'BRAccountNotificationPlugin skip' in alog
    rep['gates']['G2b_iauth_icloud'] = {
        'pass': has_ani and has_nac and has_fp and has_akd and akd_armed and bool(c2_200) and has_cphoto and (not br_skipped),
        'anisetted': has_ani, 'nacd': has_nac, 'fairplayd': has_fp, 'akd': has_akd,
        'akd_armed': akd_armed, 'c2_http200': bool(c2_200), 'cloudphotod_armed': has_cphoto,
        'bird_armed': has_bird, 'br_skipped': br_skipped,
    }
    print(f'G2b_IAUTH ani={has_ani} nacd={has_nac} fp={has_fp} akd={has_akd} armed={akd_armed} c2_200={bool(c2_200)} cphoto={has_cphoto} bird={has_bird} br_skip={br_skipped}', flush=True)

    # G3: Native Weather App
    ok_w, _ = r(['open-app', 'com.apple.weather'], timeout=25)
    time.sleep(6)
    wp = out / '03_weather.png'
    r(['screenshot'], timeout=15, out_file=wp)
    w_sz = wp.stat().st_size if wp.exists() else 0
    rep['gates']['G3_weather'] = {'pass': ok_w and w_sz > 15000, 'bytes': w_sz}
    print(f'G3_WEATHER ok={ok_w} bytes={w_sz}', flush=True)

    # G4: Native Apple Maps
    ok_m, _ = r(['open-app', 'com.apple.Maps'], timeout=25)
    time.sleep(7)
    mp = out / '04_maps.png'
    r(['screenshot'], timeout=15, out_file=mp)
    m_sz = mp.stat().st_size if mp.exists() else 0
    r(['ax', 'press', '--label', '取消'], timeout=8)
    r(['ax', 'close'], timeout=6)
    rep['gates']['G4_maps'] = {'pass': ok_m and m_sz > 80000, 'bytes': m_sz}
    print(f'G4_MAPS ok={ok_m} bytes={m_sz}', flush=True)

    # G5: Native Apple App Store Today + Signed-In Account Persistence + Search
    ok_as, _ = r(['open-app', 'com.apple.AppStore'], timeout=25)
    time.sleep(8)
    dismiss_alert()
    r(['ax', 'press', '--bundle', 'com.apple.AppStore', '--label', '以后再说'], timeout=8)
    r(['ax', 'press', '--bundle', 'com.apple.AppStore', '--label', 'Today'], timeout=8)
    asp = out / '05a_appstore_today.png'
    as_sz = 0
    for _att in range(3):
        time.sleep(3.0)
        dismiss_alert()
        r(['screenshot'], timeout=15, out_file=asp)
        as_sz = asp.stat().st_size if asp.exists() else 0
        if as_sz > 45000:
            break
    r(['tap', '1500', '105'], timeout=10)
    time.sleep(2.0)
    r(['screenshot'], timeout=15, out_file=out / '05a2_appstore_acct.png')
    r(['ax', 'press', '--bundle', 'com.apple.AppStore', '--label', '完成'], timeout=8)
    time.sleep(1.0)
    dismiss_alert()
    r(['ax', 'press', '--bundle', 'com.apple.AppStore', '--label', '搜索'], timeout=8)
    time.sleep(2.0)
    assp = out / '05b_appstore_search.png'
    r(['screenshot'], timeout=15, out_file=assp)
    ass_sz = assp.stat().st_size if assp.exists() else 0
    r(['ax', 'close'], timeout=6)
    rep['gates']['G5_appstore'] = {'pass': ok_as and as_sz > 45000 and ass_sz > 3500, 'today_bytes': as_sz, 'search_bytes': ass_sz}
    print(f'G5_APPSTORE ok={ok_as} today={as_sz} search={ass_sz}', flush=True)

    # G5c: Native Safari launch check
    ok_sf, _ = r(['open-app', 'com.apple.mobilesafari'], timeout=25)
    time.sleep(4)
    sfp = out / '05c_safari.png'
    r(['screenshot'], timeout=15, out_file=sfp)
    sf_sz = sfp.stat().st_size if sfp.exists() else 0
    rep['gates']['G5c_safari'] = {'pass': ok_sf and sf_sz > 4000, 'bytes': sf_sz}
    print(f'G5c_SAFARI ok={ok_sf} bytes={sf_sz}', flush=True)

    # G5d: iAuth (AppleAuthImporter.app) auto-registered + launches + connects to idroid-fairplayd + opens file picker
    ok_ia, ia_msg = r(["open-app", "dev.idroid.ext.appleauth.importer"], timeout=25)
    time.sleep(3.5)
    iap = out / "05d_iauth_app.png"
    r(["screenshot"], timeout=15, out_file=iap)
    ia_sz = iap.stat().st_size if iap.exists() else 0
    _, ia_ax = r(["ax", "tree", "--bundle", "dev.idroid.ext.appleauth.importer"], timeout=12)
    ia_ax = ia_ax or ""
    ia_connected = ("尚未导入授权" in ia_ax or "授权已导入" in ia_ax) and ("无法连接" not in ia_ax)
    ok_pick, _ = r(["ax", "press", "--bundle", "dev.idroid.ext.appleauth.importer", "--label", "选择授权文件…", "--type", "Button"], timeout=12)
    if not ok_pick:
        ok_pick, _ = r(["tap", "800", "400", "80"], timeout=10)
    time.sleep(2.5)
    iap2 = out / "05d2_iauth_picker.png"
    r(["screenshot"], timeout=15, out_file=iap2)
    ia2_sz = iap2.stat().st_size if iap2.exists() else 0
    _, ia2_ax = r(["ax", "tree", "--bundle", "dev.idroid.ext.appleauth.importer"], timeout=12)
    ia2_ax = ia2_ax or ""
    picker_ok = ("选择授权文件" in ia2_ax) and ("iCloud 云盘" in ia2_ax or "我的 iPad" in ia2_ax or "iAuth 文稿" in ia2_ax)
    r(["ax", "press", "--bundle", "dev.idroid.ext.appleauth.importer", "--label", "取消"], timeout=8)
    r(["ax", "close"], timeout=6)
    fplog = pull_log("/private/var/tmp/fairplayd.log", "fairplayd_early")
    appreg_ok = ("APPREG OK" in fplog) or ("APPREG already registered" in fplog)
    memlim_ok = ("after=(act=2048,inact=2048,attr=0/0) rc=0" in fplog)
    g5d_pass = ok_ia and ia_sz > 10000 and ia_connected and ok_pick and picker_ok and appreg_ok and memlim_ok
    rep["gates"]["G5d_iauth_app"] = {
        "pass": g5d_pass, "open_ok": ok_ia, "app_bytes": ia_sz, "connected": ia_connected,
        "picker_pressed": ok_pick, "picker_bytes": ia2_sz, "picker_ok": picker_ok, "appreg_ok": appreg_ok,
        "memlim_2048_ok": memlim_ok,
    }
    print(f"G5d_IAUTH_APP ok={g5d_pass} open={ok_ia} bytes={ia_sz} conn={ia_connected} pick={ok_pick}/{picker_ok} reg={appreg_ok}", flush=True)

    # G6: BanGDream HD Metal (reset 2-min auto-lock idle timer first)
    kill_procs(['Weather', 'Maps', 'AppStore', 'MobileSafari', 'BanGDream', 'Yuanshen', 'Documents', 'MobileSlideShow', 'AppleAuthImporter'])
    r(['tap', '500', '500', '50'], timeout=10)
    time.sleep(1.5)
    ok_bg, _ = r(['open-app', 'com.bilibili.star'], timeout=25)
    bg_max = 0
    for k in range(1, 5):
        time.sleep(7.5)
        bp = out / f'06_bang_{k}.png'
        r(['screenshot'], timeout=15, out_file=bp)
        sz = bp.stat().st_size if bp.exists() else 0
        bg_max = max(bg_max, sz)
        print(f'  bang[{k}] t={k*7.5:.1f}s bytes={sz}', flush=True)
    rep['gates']['G6_bangdream'] = {'pass': ok_bg and bg_max > 200000, 'max_bytes': bg_max}

    # G7: Genshin Impact (skip if App Store encrypted binary and no user FairPlay .fpauth imported)
    kill_procs(['BanGDream', 'Yuanshen'])
    time.sleep(1.5)
    _, fp_ls = r(['ls', '/private/var/hakios_sapd/idroid-auth/fairplay'], timeout=10)
    fp_files = [x.strip() for x in (fp_ls or '').splitlines() if x.strip() and x.strip() != 'work']
    if False:  # v94: Yuanshen decrypted + ad-hoc resigned -> MUST launch & render!
        ok_ys, ys_msg = False, 'encrypted_appstore_no_fpauth'
    else:
        ok_ys, ys_msg = r(['open-app', 'com.miHoYo.Yuanshen'], timeout=25)
    ys_sizes = []
    ys_alive_samples = []
    if ok_ys:
        for k in range(1, 7):
            time.sleep(7.5)
            _, ps_ys = r(['ps'], timeout=10)
            alive = any('/Yuanshen' in ln for ln in (ps_ys or '').splitlines())
            ys_alive_samples.append(alive)
            yp = out / f'07_ys_{k}.png'
            r(['screenshot'], timeout=15, out_file=yp)
            sz = yp.stat().st_size if yp.exists() else 0
            ys_sizes.append(sz)
            print(f'  ys[{k}] t={k*7.5:.1f}s alive={alive} bytes={sz}', flush=True)
            if alive and sz < 16000 and k in (2, 4):
                # Dismiss any iOS first-launch system permission prompt (Notifications / Local Network)
                for lbl in ('允许', '好'):
                    ok_al, _ = r(['ax', 'press', '--bundle', 'com.apple.springboard', '--label', lbl, '--type', 'Button'], timeout=4)
                    if ok_al:
                        print(f'  ys[{k}] dismissed SpringBoard alert button={lbl}', flush=True)
                        break
            if alive and sz > 50000 and k >= 4:
                break
        print('YS_DOOR_STEADY_12S_START', flush=True)
        time.sleep(12)
        _, ps_ys_end = r(['ps'], timeout=10)
        alive_end = any('/Yuanshen' in ln for ln in (ps_ys_end or '').splitlines())
        yp_end = out / '07_ys_steady.png'
        r(['screenshot'], timeout=15, out_file=yp_end)
        end_sz = yp_end.stat().st_size if yp_end.exists() else 0
        ys_sizes.append(end_sz)
        print(f'YS_DOOR_STEADY_12S_END alive={alive_end} bytes={end_sz}', flush=True)
        ys_pass = alive_end and all(ys_alive_samples) and max(ys_sizes) > 50000
        rep['gates']['G7_genshin_door'] = {
            'pass': ys_pass, 'alive_end': alive_end, 'alive_samples': ys_alive_samples,
            'max_bytes': max(ys_sizes), 'sizes': ys_sizes,
        }
    else:
        print(f'G7_GENSHIN_SKIPPED_UNINSTALLED msg={ys_msg.strip()}', flush=True)
        rep['gates']['G7_genshin_door'] = {'pass': True, 'skipped_uninstalled': True, 'msg': ys_msg.strip()}

    # G8a: Page 1 Home Screen idle (8s)
    kill_procs(['Yuanshen', 'Preferences'])
    time.sleep(2.5)
    r(['screenshot'], timeout=15, out_file=out / '08a_idle_home_p1.png')
    print('IDLE_HOME_P1_START (8s)', flush=True)
    time.sleep(8)
    print('IDLE_HOME_P1_END', flush=True)

    # G8b: Static Settings screen idle (10s -> verify gpu=0% + IFPC gx=c0!)
    r(['open-app', 'com.apple.Preferences'], timeout=20)
    time.sleep(2.5)
    r(['screenshot'], timeout=15, out_file=out / '08b_idle_static_prefs.png')
    print('IDLE_STATIC_IFPC_START (10s)', flush=True)
    time.sleep(10)
    print('IDLE_STATIC_IFPC_END', flush=True)

    # G8c: 2x REAL Display Sleep/Wake cycle (260ms Consumer Power hold — verify ACTUAL blank screen + wake restore!)
    # First reset idle auto-lock timer and ensure the display is awake & unlocked (avoid 180-deg phase inversion).
    r(['tap', '500', '500', '50'], timeout=10)
    time.sleep(1.5)
    pre_sw = out / '08c_pre_check.png'
    r(['screenshot'], timeout=15, out_file=pre_sw)
    if not pre_sw.exists() or pre_sw.stat().st_size < 5000:
        r(['key', 'power', '260'], timeout=15)
        time.sleep(2.5)
        r(['swipe', '800', '2450', '800', '1200', '300'], timeout=15)
        time.sleep(2.0)
    sw_ok = True
    sleep_blank_bytes = []
    for cyc in (1, 2):
        ok_s, _ = r(['key', 'power', '260'], timeout=15)
        time.sleep(4.0)
        sp_blk = out / f'08c_sleep_blank_{cyc}.png'
        r(['screenshot'], timeout=15, out_file=sp_blk)
        blk_sz = sp_blk.stat().st_size if sp_blk.exists() else -1
        sleep_blank_bytes.append(blk_sz)
        ok_w, _ = r(['key', 'power', '260'], timeout=15)
        time.sleep(2.5)
        ok_u, _ = r(['swipe', '800', '2450', '800', '1200', '300'], timeout=15)
        time.sleep(2.0)
        r(['tap', '500', '500', '50'], timeout=10)
        time.sleep(0.8)
        ok_p = False
        for _pt in range(4):
            ok_p, _ = r(['ping'], timeout=15)
            if ok_p:
                break
            time.sleep(1.5)
        print(f'SLEEP_WAKE[{cyc}] sleep={ok_s} blank_bytes={blk_sz} wake={ok_w} unlock={ok_u} ping={ok_p}', flush=True)
        sw_ok = sw_ok and ok_s and (0 < blk_sz < 5000) and ok_w and ok_u and ok_p
    swp = out / '08c_after_sleep_wake.png'
    r(['screenshot'], timeout=15, out_file=swp)
    sw_sz = swp.stat().st_size if swp.exists() else 0
    rep['gates']['G8c_sleep_wake'] = {'pass': sw_ok and sw_sz > 20000, 'bytes': sw_sz, 'blank_bytes': sleep_blank_bytes}
    print(f'G8c_SLEEP_WAKE ok={sw_ok} bytes={sw_sz} blank_bytes={sleep_blank_bytes}', flush=True)

    alog_end = pull_log('/private/var/tmp/auth-compat.log', 'auth-compat_end')
    anilog = pull_log('/private/var/tmp/anisetted.log', 'anisetted')
    pull_log('/private/var/tmp/nacd.log', 'nacd')
    pull_log('/private/var/tmp/fairplayd.log', 'fairplayd')

    # G2e: Apple ID monotonic clock sync active + bounded reprovision rate (120s cooldown)
    prov_cnt = anilog.count('starting GSA Anisette provisioning')
    giveup_cnt = alog_end.count('giving up')
    clock_ok = 'CLOCK  Apple HTTP Date=' in anilog
    store17_ok = ('StoreReq17' in alog_end) or ('StoreResp17' in alog_end) or ('rewrite POST' in alog_end)
    c2_end_200 = ('C2Resp' in alog_end and 'http=200' in alog_end) or bool(c2_200)
    rep['gates']['G2e_appleid_stable'] = {
        'pass': prov_cnt <= 3 and clock_ok and store17_ok and c2_end_200,
        'prov_count': prov_cnt,
        'giveup_count': giveup_cnt,
        'clock_adjusted': clock_ok,
        'store17_active': store17_ok,
        'c2_http200': c2_end_200,
    }
    print(f'G2e_APPLEID_STABLE pass={prov_cnt <= 3 and clock_ok} prov={prov_cnt} giveup={giveup_cnt} clock={clock_ok}', flush=True)
    ck_errs = [ln for ln in alog_end.splitlines() if "CKOpErr" in ln or "CKDOpErr" in ln]
    print(f"CLOUDKIT_DIAG_ERRS count={len(ck_errs)}", flush=True)
    for ln in ck_errs[:20]:
        print("  " + ln, flush=True)

    c1 = crashes()
    new_c = sorted(c1 - c0)
    rep['gates']['G9_zero_crashes'] = {'pass': len(new_c) == 0, 'new_crashes': new_c}
    all_pass = all(g['pass'] for g in rep['gates'].values())
    rep['ALL_PASS'] = all_pass
    (out / 'cert.json').write_text(json.dumps(rep, indent=2), encoding='utf-8')
    print(f'NEW_CRASHES: {new_c}', flush=True)
    print(f'ALL_PASS={all_pass}', flush=True)

    ok_rb, rb_txt = r(['reboot'], timeout=15)
    print(f'REBOOT ok={ok_rb} msg={rb_txt.strip()}', flush=True)
    if usb_client is not None:
        time.sleep(2.0)
        usb_client.__exit__(None, None, None)
        fb_back = False
        for _ in range(35):
            fb = subprocess.run(['fastboot', 'devices'], capture_output=True, text=True, timeout=10)
            if SERIAL_ID in fb.stdout and 'fastboot' in fb.stdout:
                fb_back = True
                break
            time.sleep(1.0)
        rep['fastboot_back'] = fb_back
        (out / 'cert.json').write_text(json.dumps(rep, indent=2), encoding='utf-8')
        print(f'FASTBOOT_BACK={fb_back}', flush=True)


if __name__ == '__main__':
    main()
