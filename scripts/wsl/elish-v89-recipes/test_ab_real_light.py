#!/usr/bin/env python3
"""Live Auto-Brightness + Manual Slider test under real ambient light (supports both Portrait and Landscape)."""
import pathlib
import plistlib
import subprocess
import sys
import time

TOK = r'D:\workspace\git_repo\UniXNU-elish\.local\elish-display\debug-token.txt'
DBG = r'C:\Users\he\.config\alma\scratch\UniXNU-elish\sprints\20261130\hil-run27-hotdebug-gfx\elish_dbg.py'
OUT = pathlib.Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)


def r(cmd, timeout=20, out_file=None):
    full = [sys.executable, '-B', DBG, '--tcp', '192.168.1.92:4822', '--token-file', TOK, *cmd]
    if out_file is not None:
        full += ['-o', str(out_file)]
    try:
        p = subprocess.run(full, capture_output=True, text=True, timeout=timeout)
        return p.returncode == 0, p.stdout if p.returncode == 0 else p.stderr
    except Exception as e:
        return False, str(e)


def read_als():
    p = OUT / '_tmp_bb.plist'
    r(['cat', '/private/var/mobile/Library/Preferences/com.apple.backboardd.plist', '0', '65536'], timeout=12, out_file=p)
    if p.exists() and p.stat().st_size > 0:
        try:
            d = plistlib.loads(p.read_bytes())
            return d.get('BKEnableALS'), d.get('BKALSUserPreferences', {})
        except Exception as e:
            return None, {'err': str(e)}
    return None, {}


def main():
    for i in range(55):
        ok, txt = r(['ping'], timeout=6)
        if ok and 'pong' in txt:
            print(f'PING_OK #{i+1}: {txt.strip()}', flush=True)
            break
        time.sleep(2)
    else:
        print('PING_FAILED', flush=True)
        sys.exit(1)

    for i in range(30):
        p = OUT / '00_lock.png'
        ok, _ = r(['screenshot'], timeout=15, out_file=p)
        sz = p.stat().st_size if p.exists() else 0
        if ok and sz > 50000:
            print(f'LOCK_READY #{i+1} bytes={sz}', flush=True)
            break
        time.sleep(3)

    r(['swipe', '800', '2450', '800', '1200', '300'], timeout=12)
    time.sleep(4)
    r(['open-app', 'com.apple.Preferences'], timeout=20)
    time.sleep(5)
    r(['ax', 'press', '--label', '以后'], timeout=6)
    time.sleep(1)

    als0, pref0 = read_als()
    print('INIT', 'BKEnableALS=', als0, 'L1=', pref0.get('L1'), 'L2=', pref0.get('L2'), 'S=', pref0.get('S'), flush=True)

    ok_a, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '辅助功能'], timeout=12)
    if not ok_a:
        r(['tap', '200', '1835', '80'], timeout=10)
    time.sleep(1.5)
    ok_d, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '显示与文字大小'], timeout=12)
    if not ok_d:
        r(['tap', '1100', '580', '80'], timeout=10)
    time.sleep(2)
    r(['screenshot'], timeout=15, out_file=OUT / '01_dts.png')

    if als0 is False:
        ok_on, out_on = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '自动亮度调节', '--type', 'Switch'], timeout=12)
        if not ok_on:
            ok_on, out_on = r(['tap', '1475', '2225', '80'], timeout=10)
        print('TOGGLED_ON:', ok_on, out_on.strip(), flush=True)
        time.sleep(4)
    else:
        ok_off, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '自动亮度调节', '--type', 'Switch'], timeout=12)
        if not ok_off:
            ok_off, _ = r(['tap', '1475', '2225', '80'], timeout=10)
        print('TOGGLED_OFF:', ok_off, flush=True)
        time.sleep(4)
        r(['screenshot'], timeout=15, out_file=OUT / '02_ab_off.png')
        ok_on, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '自动亮度调节', '--type', 'Switch'], timeout=12)
        if not ok_on:
            ok_on, _ = r(['tap', '1475', '2225', '80'], timeout=10)
        print('TOGGLED_ON:', ok_on, flush=True)
        time.sleep(4)
    r(['screenshot'], timeout=15, out_file=OUT / '03_ab_on.png')

    als1, pref1 = read_als()
    print('AFTER_ON', 'BKEnableALS=', als1, 'L1=', pref1.get('L1'), 'L2=', pref1.get('L2'), 'S=', pref1.get('S'), flush=True)

    # Go to Display & Brightness and drag slider UP and DOWN while Auto-Brightness is ON!
    r(['ax', 'press', '--label', '以后'], timeout=6)
    ok_db, _ = r(['ax', 'press', '--bundle', 'com.apple.Preferences', '--label', '显示与亮度'], timeout=12)
    if not ok_db:
        r(['tap', '200', '1580', '80'], timeout=10)
    time.sleep(2)
    r(['screenshot'], timeout=15, out_file=OUT / '04_db_before.png')
    # Drag slider UP from ~50% (1150, 1280) -> ~95% (1450, 1280), then DOWN to ~25% (950, 1280), then back to ~55% (1180, 1280)
    r(['swipe', '1150', '1280', '1450', '1280', '450'], timeout=12)
    time.sleep(3)
    r(['screenshot'], timeout=15, out_file=OUT / '05_db_up.png')
    r(['swipe', '1450', '1280', '950', '1280', '450'], timeout=12)
    time.sleep(3)
    r(['screenshot'], timeout=15, out_file=OUT / '06_db_down.png')
    r(['swipe', '950', '1280', '1180', '1280', '400'], timeout=12)
    time.sleep(2)

    als2, pref2 = read_als()
    print('AFTER_SLIDER', 'BKEnableALS=', als2, 'L1=', pref2.get('L1'), 'L2=', pref2.get('L2'), 'S=', pref2.get('S'), flush=True)
    r(['cat', '/private/var/mobile/Library/Preferences/com.apple.backboardd.plist', '0', '65536'], timeout=12, out_file=OUT / 'backboardd.plist')
    for rem, loc in [('/private/var/tmp/anisetted.log', 'anisetted.log'), ('/private/var/tmp/auth-compat.log', 'auth-compat.log')]:
        _, st = r(['stat', rem], timeout=8)
        sz = 0
        for tok in st.split():
            if tok.startswith('size='):
                sz = int(tok.split('=')[1])
        if sz > 0:
            r(['cat', rem, str(max(0, sz - 65000)), str(min(65000, sz))], timeout=12, out_file=OUT / loc)
    r(['ax', 'close'], timeout=6)
    r(['reboot'], timeout=12)
    print('DONE_REBOOT', flush=True)


if __name__ == '__main__':
    main()
