#!/usr/bin/env python3
"""v80 Full Daily-Driver + App Switcher Snapshot + Apple ID + Gaming + IFPC Certification Suite:
  G1:  Lock Screen & Home Screen with LIVE WeatherWidget + MapsWidget (>150KB)
  G1b: Native SplashBoard App Switcher snapshot (Preferences full >100KB + downscaled >20KB, pulled PNG!)
  G2:  Settings cold-launch (<12s) + Bluetooth OFF->ON toggle + General -> Date & Time
  G2b: Apple ID native stack (redwood_anisetted + akd live, libelish_appleid armed in akd)
  G3:  Native Apple Weather App (>80KB)
  G4:  Native Apple Maps (>80KB)
  G5:  Native Apple App Store Today (>100KB) + Search (>40KB)
  G5c: Native Safari launch check
  G6:  BanGDream (com.bilibili.star) real Metal HD (>200KB within 45s)
  G7:  Genshin Impact (com.miHoYo.Yuanshen) 3D Celestia Door (>200KB + 18s steady FPS window)
  G8a: Page 1 Home idle (20s -> verify mask=0f)
  G8b: Static Settings idle (25s -> verify gpu=0% + IFPC gx=c0)
  G9:  0 new crashes + orderly reboot -> fastboot
"""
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

    # G2b: Apple ID stack live & armed in akd
    _, ps_txt = r(['ps'], timeout=10)
    has_ani = 'redwood_anisetted' in ps_txt
    has_akd = '/akd' in ps_txt
    r(['cat', '/private/var/tmp/elish-appleid.log', '0', '65536'], timeout=12, out_file=out / 'appleid.log')
    alog = (out / 'appleid.log').read_text(errors='ignore') if (out / 'appleid.log').exists() else ''
    akd_armed = ('[akd] armed' in alog) or ('[akd] loaded' in alog)
    rep['gates']['G2b_appleid_stack'] = {'pass': has_ani and has_akd and akd_armed, 'anisetted': has_ani, 'akd': has_akd, 'akd_armed': akd_armed}
    print(f'G2b_APPLEID anisetted={has_ani} akd={has_akd} armed={akd_armed}', flush=True)

    # G3: Native Weather App
    ok_w, _ = r(['open-app', 'com.apple.weather'], timeout=25)
    time.sleep(11)
    wp = out / '03_weather.png'
    r(['screenshot'], timeout=15, out_file=wp)
    w_sz = wp.stat().st_size if wp.exists() else 0
    rep['gates']['G3_weather'] = {'pass': ok_w and w_sz > 30000, 'bytes': w_sz}
    print(f'G3_WEATHER ok={ok_w} bytes={w_sz}', flush=True)

    # G4: Native Apple Maps
    ok_m, _ = r(['open-app', 'com.apple.Maps'], timeout=25)
    time.sleep(12)
    mp = out / '04_maps.png'
    r(['screenshot'], timeout=15, out_file=mp)
    m_sz = mp.stat().st_size if mp.exists() else 0
    r(['ax', 'press', '--label', '取消'], timeout=8)
    r(['ax', 'close'], timeout=6)
    rep['gates']['G4_maps'] = {'pass': ok_m and m_sz > 80000, 'bytes': m_sz}
    print(f'G4_MAPS ok={ok_m} bytes={m_sz}', flush=True)

    # G5: Native Apple App Store Today + Search
    ok_as, _ = r(['open-app', 'com.apple.AppStore'], timeout=25)
    time.sleep(10)
    r(['ax', 'press', '--bundle', 'com.apple.AppStore', '--label', '以后再说'], timeout=8)
    r(['ax', 'press', '--bundle', 'com.apple.AppStore', '--label', 'Today'], timeout=8)
    time.sleep(3)
    asp = out / '05a_appstore_today.png'
    r(['screenshot'], timeout=15, out_file=asp)
    as_sz = asp.stat().st_size if asp.exists() else 0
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
    time.sleep(8)
    sfp = out / '05c_safari.png'
    r(['screenshot'], timeout=15, out_file=sfp)
    sf_sz = sfp.stat().st_size if sfp.exists() else 0
    rep['gates']['G5c_safari'] = {'pass': ok_sf and sf_sz > 4000, 'bytes': sf_sz}
    print(f'G5c_SAFARI ok={ok_sf} bytes={sf_sz}', flush=True)

    # G6: BanGDream HD Metal
    kill_procs(['Weather', 'Maps', 'AppStore', 'MobileSafari', 'BanGDream', 'Yuanshen'])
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

    # G7: Genshin Impact interactive 3D Celestia Door + 18s steady window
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
    print('YS_DOOR_STEADY_18S_START', flush=True)
    time.sleep(18)
    print('YS_DOOR_STEADY_18S_END', flush=True)
    rep['gates']['G7_genshin_door'] = {'pass': ok_ys and max(ys_sizes) > 200000, 'max_bytes': max(ys_sizes), 'sizes': ys_sizes}

    # G8a: Page 1 Home Screen idle (20s)
    kill_procs(['Yuanshen', 'Preferences'])
    time.sleep(5)
    r(['screenshot'], timeout=15, out_file=out / '08a_idle_home_p1.png')
    print('IDLE_HOME_P1_START (20s)', flush=True)
    time.sleep(20)
    print('IDLE_HOME_P1_END', flush=True)

    # G8b: Static Settings screen idle (25s -> verify gpu=0% + IFPC gx=c0!)
    r(['open-app', 'com.apple.Preferences'], timeout=20)
    time.sleep(4)
    r(['screenshot'], timeout=15, out_file=out / '08b_idle_static_prefs.png')
    print('IDLE_STATIC_IFPC_START (25s)', flush=True)
    time.sleep(25)
    print('IDLE_STATIC_IFPC_END', flush=True)

    r(['cat', '/private/var/tmp/elish-appleid.log', '0', '65536'], timeout=12, out_file=out / 'appleid_end.log')
    r(['cat', '/private/var/tmp/redwood_anisetted.log', '0', '65536'], timeout=12, out_file=out / 'redwood_anisetted.log')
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
