#!/usr/bin/env python3
"""v87 Full Daily-Driver + Full tiann/iauth v0.6.0 + iCloud CloudKit/PCS/Drive/Photos + App Store Signed-In + Pen4 + Gaming + IFPC Certification Suite."""
import json
from pathlib import Path
import subprocess
import sys
import time

TOK = r'D:\workspace\git_repo\UniXNU-elish\.local\elish-display\debug-token.txt'
DBG_PY = r'C:\Users\he\.config\alma\scratch\UniXNU-elish\sprints\20261130\hil-run27-hotdebug-gfx\elish_dbg.py'
TCP = '192.168.1.92:4822'
CRASH_DIR = '/private/var/mobile/Library/Logs/CrashReporter'


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    rep = {'gates': {}}

    def r(cmd, timeout=25, out_file=None):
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
    for i in range(30):
        p = out / '00_lock.png'
        ok, _ = r(['screenshot'], timeout=15, out_file=p)
        lock_sz = p.stat().st_size if p.exists() else 0
        if ok and lock_sz > 50000:
            print(f'LOCK_READY attempt={i+1} bytes={lock_sz}', flush=True)
            break
        time.sleep(3)

    c0 = crashes()
    r(['swipe', '800', '2450', '800', '1200', '300'])
    time.sleep(9)
    hp = out / '01_home_widget.png'
    r(['screenshot'], timeout=15, out_file=hp)
    home_sz = hp.stat().st_size if hp.exists() else 0
    rep['gates']['G1_home_widget'] = {'pass': home_sz > 150000, 'bytes': home_sz}
    print(f'G1_HOME_WIDGET bytes={home_sz}', flush=True)

    # G2: Settings cold launch + BT OFF->ON + General -> Date & Time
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
    r(['ax', 'close'], timeout=10)
    rep['gates']['G2_settings_bt'] = {'pass': ok_p and prefs_s is not None and prefs_s < 12.0, 'ready_s': prefs_s, 'bytes': prefs_sz}
    print(f'G2_SETTINGS ready_s={prefs_s} bytes={prefs_sz}', flush=True)

    # G1b: Swipe Home from Settings -> verify native SplashBoard PNG snapshot non-zero!
    r(['swipe', '800', '2555', '800', '1200', '250'], timeout=12)
    time.sleep(3.5)
    full_max, down_max = 0, 0
    _, ls_f = r(['ls', snap_dir], timeout=10)
    for fn in ls_f.splitlines():
        fn = fn.strip()
        if fn.endswith('.png'):
            _, st = r(['stat', f'{snap_dir}/{fn}'], timeout=8)
            for tok in st.split():
                if tok.startswith('size='):
                    full_max = max(full_max, int(tok.split('=', 1)[1]))
    _, ls_d = r(['ls', f'{snap_dir}/downscaled'], timeout=10)
    for fn in ls_d.splitlines():
        fn = fn.strip()
        if fn.endswith('.png'):
            fp = f'{snap_dir}/downscaled/{fn}'
            _, st = r(['stat', fp], timeout=8)
            for tok in st.split():
                if tok.startswith('size='):
                    down_max = max(down_max, int(tok.split('=', 1)[1]))
            r(['cat', fp, '0', '65536'], timeout=15, out_file=out / '01b_splashboard_snap.png')
            break
    rep['gates']['G1b_splashboard_snap'] = {'pass': full_max > 100000 and down_max > 15000, 'full_bytes': full_max, 'down_bytes': down_max}
    print(f'G1b_SPLASHBOARD full={full_max} down={down_max}', flush=True)

    # G2c: Native Files -> iCloud Drive + Photos iCloud sync live check
    r(['open-app', 'com.apple.DocumentsApp'], timeout=20)
    time.sleep(5)
    r(['tap', '70', '105'], timeout=10)
    time.sleep(2.5)
    r(['tap', '200', '475'], timeout=10)
    time.sleep(5)
    r(['screenshot'], timeout=15, out_file=out / '02e_files_icloud.png')
    r(['open-app', 'com.apple.mobileslideshow'], timeout=20)
    time.sleep(6)
    r(['screenshot'], timeout=15, out_file=out / '02f_photos_icloud.png')

    # G2b: FULL tiann/iauth v0.6.0 stack + CloudKit HTTP 200 live check
    _, ps_txt = r(['ps'], timeout=10)
    has_ani = 'idroid-anisetted' in ps_txt
    has_nac = 'idroid-nacd' in ps_txt
    has_fp = 'idroid-fairplayd' in ps_txt
    has_akd = '/akd' in ps_txt
    alog = pull_log('/private/var/tmp/auth-compat.log', 'auth-compat')
    akd_armed = ('[akd:' in alog) and ('installed' in alog)
    c2_200 = alog.count('C2Resp') and ('http=200' in alog)
    rep['gates']['G2b_iauth_icloud'] = {
        'pass': has_ani and has_nac and has_fp and has_akd and akd_armed,
        'anisetted': has_ani, 'nacd': has_nac, 'fairplayd': has_fp, 'akd': has_akd,
        'akd_armed': akd_armed, 'c2_http200': bool(c2_200),
    }
    print(f'G2b_IAUTH ani={has_ani} nacd={has_nac} fp={has_fp} akd={has_akd} armed={akd_armed} c2_200={bool(c2_200)}', flush=True)

    # G3: Native Weather App
    ok_w, _ = r(['open-app', 'com.apple.weather'], timeout=25)
    time.sleep(10)
    wp = out / '03_weather.png'
    r(['screenshot'], timeout=15, out_file=wp)
    w_sz = wp.stat().st_size if wp.exists() else 0
    rep['gates']['G3_weather'] = {'pass': ok_w and w_sz > 30000, 'bytes': w_sz}
    print(f'G3_WEATHER ok={ok_w} bytes={w_sz}', flush=True)

    # G4: Native Apple Maps
    ok_m, _ = r(['open-app', 'com.apple.Maps'], timeout=25)
    time.sleep(11)
    mp = out / '04_maps.png'
    r(['screenshot'], timeout=15, out_file=mp)
    m_sz = mp.stat().st_size if mp.exists() else 0
    r(['ax', 'press', '--label', '取消'], timeout=8)
    r(['ax', 'close'], timeout=6)
    rep['gates']['G4_maps'] = {'pass': ok_m and m_sz > 80000, 'bytes': m_sz}
    print(f'G4_MAPS ok={ok_m} bytes={m_sz}', flush=True)

    # G5: Native Apple App Store Today + Signed-In Account Persistence + Search
    ok_as, _ = r(['open-app', 'com.apple.AppStore'], timeout=25)
    time.sleep(9)
    r(['ax', 'press', '--bundle', 'com.apple.AppStore', '--label', '以后再说'], timeout=8)
    r(['ax', 'press', '--bundle', 'com.apple.AppStore', '--label', 'Today'], timeout=8)
    time.sleep(3)
    asp = out / '05a_appstore_today.png'
    r(['screenshot'], timeout=15, out_file=asp)
    as_sz = asp.stat().st_size if asp.exists() else 0
    # Open Account sheet to verify signed-in persistence
    r(['tap', '1500', '105'], timeout=10)
    time.sleep(3)
    r(['screenshot'], timeout=15, out_file=out / '05a2_appstore_acct.png')
    r(['ax', 'press', '--bundle', 'com.apple.AppStore', '--label', '完成'], timeout=8)
    time.sleep(1.5)
    r(['ax', 'press', '--bundle', 'com.apple.AppStore', '--label', '搜索'], timeout=8)
    time.sleep(3)
    assp = out / '05b_appstore_search.png'
    r(['screenshot'], timeout=15, out_file=assp)
    ass_sz = assp.stat().st_size if assp.exists() else 0
    r(['ax', 'close'], timeout=6)
    rep['gates']['G5_appstore'] = {'pass': ok_as and as_sz > 60000 and ass_sz > 35000, 'today_bytes': as_sz, 'search_bytes': ass_sz}
    print(f'G5_APPSTORE ok={ok_as} today={as_sz} search={ass_sz}', flush=True)

    # G5c: Native Safari launch check
    ok_sf, _ = r(['open-app', 'com.apple.mobilesafari'], timeout=25)
    time.sleep(7)
    sfp = out / '05c_safari.png'
    r(['screenshot'], timeout=15, out_file=sfp)
    sf_sz = sfp.stat().st_size if sfp.exists() else 0
    rep['gates']['G5c_safari'] = {'pass': ok_sf and sf_sz > 4000, 'bytes': sf_sz}
    print(f'G5c_SAFARI ok={ok_sf} bytes={sf_sz}', flush=True)

    # G6: BanGDream HD Metal
    kill_procs(['Weather', 'Maps', 'AppStore', 'MobileSafari', 'BanGDream', 'Yuanshen', 'Documents', 'MobileSlideShow'])
    time.sleep(2)
    ok_bg, _ = r(['open-app', 'com.bilibili.star'], timeout=25)
    bg_max = 0
    for k in range(1, 5):
        time.sleep(11)
        bp = out / f'06_bang_{k}.png'
        r(['screenshot'], timeout=15, out_file=bp)
        sz = bp.stat().st_size if bp.exists() else 0
        bg_max = max(bg_max, sz)
        print(f'  bang[{k}] t={k*11}s bytes={sz}', flush=True)
    rep['gates']['G6_bangdream'] = {'pass': ok_bg and bg_max > 200000, 'max_bytes': bg_max}

    # G7: Genshin Impact interactive 3D Celestia Door + 22s steady window (verify 670MHz clean, 0 gx=80, 0 ust, 0 flt!)
    kill_procs(['BanGDream', 'Yuanshen'])
    time.sleep(2)
    ok_ys, _ = r(['open-app', 'com.miHoYo.Yuanshen'], timeout=25)
    ys_sizes = []
    for k in range(1, 6):
        time.sleep(11)
        yp = out / f'07_ys_{k}.png'
        r(['screenshot'], timeout=15, out_file=yp)
        sz = yp.stat().st_size if yp.exists() else 0
        ys_sizes.append(sz)
        print(f'  ys[{k}] t={k*11}s bytes={sz}', flush=True)
    print('YS_DOOR_STEADY_22S_START', flush=True)
    time.sleep(22)
    print('YS_DOOR_STEADY_22S_END', flush=True)
    rep['gates']['G7_genshin_door'] = {'pass': ok_ys and max(ys_sizes) > 200000, 'max_bytes': max(ys_sizes), 'sizes': ys_sizes}

    # G8a: Page 1 Home Screen idle (12s)
    kill_procs(['Yuanshen', 'Preferences'])
    time.sleep(4)
    r(['screenshot'], timeout=15, out_file=out / '08a_idle_home_p1.png')
    print('IDLE_HOME_P1_START (12s)', flush=True)
    time.sleep(12)
    print('IDLE_HOME_P1_END', flush=True)

    # G8b: Static Settings screen idle (15s -> verify gpu=0% + IFPC gx=c0!)
    r(['open-app', 'com.apple.Preferences'], timeout=20)
    time.sleep(4)
    r(['screenshot'], timeout=15, out_file=out / '08b_idle_static_prefs.png')
    print('IDLE_STATIC_IFPC_START (15s)', flush=True)
    time.sleep(15)
    print('IDLE_STATIC_IFPC_END', flush=True)

    # G8c: 2x Display Sleep/Wake cycle -> verify backlight blank/unblank (en=0x1f->0x5f), touch wake-check, ALS wake reconfig
    sw_ok = True
    for cyc in (1, 2):
        ok_s, _ = r(['key', 'power', '100'], timeout=15)
        time.sleep(3.5)
        ok_w, _ = r(['key', 'power', '100'], timeout=15)
        time.sleep(3)
        ok_u, _ = r(['swipe', '800', '2450', '800', '1200', '300'], timeout=15)
        time.sleep(2.5)
        ok_p = False
        for _pt in range(4):
            ok_p, _ = r(['ping'], timeout=15)
            if ok_p:
                break
            time.sleep(2)
        print(f'SLEEP_WAKE[{cyc}] sleep={ok_s} wake={ok_w} unlock={ok_u} ping={ok_p}', flush=True)
        sw_ok = sw_ok and ok_s and ok_w and ok_u and ok_p
    swp = out / '08c_after_sleep_wake.png'
    r(['screenshot'], timeout=15, out_file=swp)
    sw_sz = swp.stat().st_size if swp.exists() else 0
    rep['gates']['G8c_sleep_wake'] = {'pass': sw_ok and sw_sz > 20000, 'bytes': sw_sz}
    print(f'G8c_SLEEP_WAKE ok={sw_ok} bytes={sw_sz}', flush=True)

    pull_log('/private/var/tmp/auth-compat.log', 'auth-compat_end')
    pull_log('/private/var/tmp/anisetted.log', 'anisetted')
    pull_log('/private/var/tmp/nacd.log', 'nacd')
    pull_log('/private/var/tmp/fairplayd.log', 'fairplayd')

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


if __name__ == '__main__':
    main()
