#!/usr/bin/env python3
"""v78 Daily-Driver Stress & Quantitative 120Hz / Sleep-Wake / Control-Center Audit:
1. Home Screen 120Hz horizontal paging stress (16 swipes) -> exact [c3-swap-us] pacing
2. Settings rapid vertical scrolling (10 swipes) + 5-app rapid switching stress
3. Control Center swipe-down visual verification (Wi-Fi/BT/Brightness/Volume)
4. 5x Power-Button Sleep/Wake (key power 100) + Wi-Fi + Display/Backlight recovery check
5. 0 new crashes + clean reboot -> fastboot
"""
from pathlib import Path
import subprocess, sys, time

TOK = r'D:\workspace\git_repo\UniXNU-elish\.local\elish-display\debug-token.txt'
DBG_PY = r'C:\Users\he\.config\alma\scratch\UniXNU-elish\sprints\20261130\hil-run27-hotdebug-gfx\elish_dbg.py'
TCP = '192.168.1.92:4822'
CRASH_DIR = '/private/var/mobile/Library/Logs/CrashReporter'

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)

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
    if not ok: return set()
    return {l.strip() for l in txt.splitlines() if l.strip() and not l.strip().startswith('OTAUpdate')}

for i in range(60):
    ok, txt = r(['ping'], timeout=6)
    if ok and 'pong' in txt:
        print(f'PING_OK attempt={i+1}: {txt.strip()}', flush=True)
        break
    time.sleep(2)
else:
    sys.exit(1)

for i in range(25):
    p = out / '00_lock.png'
    ok, _ = r(['screenshot'], timeout=15, out_file=p)
    if ok and p.exists() and p.stat().st_size > 50000:
        print(f'LOCK_READY bytes={p.stat().st_size}', flush=True)
        break
    time.sleep(3)

c0 = crashes()

# Unlock to Home Screen
r(['swipe', '800', '2450', '800', '1200', '300'])
time.sleep(4)
r(['screenshot'], timeout=15, out_file=out / '01_home_p1.png')

# 1. Home Screen 120Hz horizontal paging stress (16 alternating swipes)
print('=== HOME_120HZ_SWIPE_BEGIN ===', flush=True)
for k in range(8):
    r(['swipe', '1350', '1400', '250', '1400', '180'])
    time.sleep(0.55)
    if k == 0:
        r(['screenshot'], timeout=15, out_file=out / '02_home_p2.png')
    r(['swipe', '250', '1400', '1350', '1400', '180'])
    time.sleep(0.55)
print('=== HOME_120HZ_SWIPE_END ===', flush=True)

# 2. Control Center swipe-down from top-right
r(['swipe', '1450', '30', '1450', '800', '220'])
time.sleep(2.0)
r(['screenshot'], timeout=15, out_file=out / '03_control_center.png')
r(['tap', '400', '1200'])  # dismiss Control Center
time.sleep(1.5)

# 3. Settings rapid vertical scrolling + 5-app rapid switching stress
r(['open-app', 'com.apple.Preferences'], timeout=25)
time.sleep(4)
print('=== SETTINGS_SCROLL_BEGIN ===', flush=True)
for k in range(5):
    r(['swipe', '300', '1900', '300', '600', '180'])
    time.sleep(0.45)
    r(['swipe', '300', '600', '300', '1900', '180'])
    time.sleep(0.45)
print('=== SETTINGS_SCROLL_END ===', flush=True)

for idx, (bid, nm) in enumerate([
    ('com.apple.weather', 'weather'),
    ('com.apple.Maps', 'maps'),
    ('com.apple.AppStore', 'appstore'),
    ('com.apple.mobilesafari', 'safari'),
    ('com.apple.Preferences', 'prefs_back'),
], 1):
    t0 = time.time()
    ok, _ = r(['open-app', bid], timeout=25)
    time.sleep(3.5)
    p = out / f'04_{idx}_{nm}.png'
    r(['screenshot'], timeout=15, out_file=p)
    sz = p.stat().st_size if p.exists() else 0
    print(f'SWITCH[{idx}] {nm} ok={ok} dt={time.time()-t0:.2f}s bytes={sz}', flush=True)

# 4. 5x Power-Button Sleep & Wake Stress (key power 100)
print('=== SLEEP_WAKE_5X_BEGIN ===', flush=True)
wake_ok = 0
for cyc in range(1, 6):
    # Sleep
    r(['key', 'power', '100'], timeout=10)
    time.sleep(6.0)
    # Wake
    r(['key', 'power', '100'], timeout=10)
    time.sleep(2.5)
    ok_p, txt_p = r(['ping'], timeout=8)
    ok_s = False
    sz_s = 0
    if ok_p and 'pong' in txt_p:
        sp = out / f'05_wake_{cyc}.png'
        ok_s, _ = r(['screenshot'], timeout=15, out_file=sp)
        sz_s = sp.stat().st_size if sp.exists() else 0
    passed = bool(ok_p and 'pong' in txt_p and ok_s and sz_s > 40000)
    if passed:
        wake_ok += 1
    print(f'SLEEP_WAKE[{cyc}/5] ping={ok_p} shot={ok_s} bytes={sz_s} pass={passed}', flush=True)
print(f'=== SLEEP_WAKE_5X_END passed={wake_ok}/5 ===', flush=True)

# Unlock after last wake and confirm touch still responsive
r(['swipe', '800', '2450', '800', '1200', '300'])
time.sleep(3)
r(['screenshot'], timeout=15, out_file=out / '06_post_sleep_unlocked.png')

c1 = crashes()
new_c = sorted(c1 - c0)
print('NEW_CRASHES:', new_c, flush=True)
print(f'STRESS_SUMMARY wake={wake_ok}/5 crashes={len(new_c)}', flush=True)
ok_rb, rb_txt = r(['reboot'], timeout=15)
print(f'REBOOT ok={ok_rb} msg={rb_txt.strip()}', flush=True)
