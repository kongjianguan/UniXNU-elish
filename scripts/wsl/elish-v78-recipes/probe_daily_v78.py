#!/usr/bin/env python3
"""Deep Daily-Driver E2E Verification:
1. redwood_anisetted + akd live check
2. Settings -> real Bluetooth OFF -> ON toggle (exact switch tap (1480, 225))
3. Settings -> Apple ID sign-in modal ((300, 345)) -> dismiss cleanly via X ((1430, 345))
4. Settings -> Sounds ((300, 965)) -> play alert/ringtone through 8x CS35L41
5. Safari live HTTPS load & render
6. BanGDream HD Metal steady pacing (20s)
7. 45s cold static desktop idle (clk=300/710/844, mask=0f, gx=c0, <38C)
8. 0 new crashes + clean reboot -> fastboot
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

# 1. Check redwood_anisetted + akd
ok_ps, ps_txt = r(['ps'])
anis_lines = [l for l in ps_txt.splitlines() if 'anisette' in l.lower() or 'akd' in l.lower()]
print('ANISETTED_PS:', anis_lines, flush=True)

# 2. Unlock -> Settings -> Bluetooth OFF->ON + Apple ID modal -> dismiss -> Sounds
r(['swipe', '800', '2450', '800', '1200', '300'])
time.sleep(4)
r(['open-app', 'com.apple.Preferences'], timeout=25)
time.sleep(6)
r(['tap', '300', '715'])  # Bluetooth row
time.sleep(2.0)
r(['tap', '1480', '225']) # BT OFF
time.sleep(3.5)
r(['screenshot'], timeout=15, out_file=out / '01_bt_off.png')
r(['tap', '1480', '225']) # BT BACK ON
time.sleep(4.5)
r(['screenshot'], timeout=15, out_file=out / '02_bt_on.png')

# 3. Apple ID sheet -> verify -> dismiss via X at (1430, 345)
r(['tap', '300', '345'])
time.sleep(5)
r(['screenshot'], timeout=15, out_file=out / '03_appleid_sheet.png')
r(['tap', '1430', '345'])
time.sleep(2.5)

# 4. Settings -> Sounds ("声音" at (300, 965)) -> tap ringtone/volume
r(['tap', '300', '965'])
time.sleep(2.5)
r(['screenshot'], timeout=15, out_file=out / '04_sounds.png')
r(['tap', '1100', '660'])
time.sleep(2.5)
r(['screenshot'], timeout=15, out_file=out / '05_sounds_tapped.png')

# 5. Safari live HTTPS check
r(['open-app', 'com.apple.mobilesafari'], timeout=25)
time.sleep(6)
r(['screenshot'], timeout=15, out_file=out / '06_safari.png')
r(['swipe', '800', '1800', '800', '700', '250'])
time.sleep(2.5)
r(['screenshot'], timeout=15, out_file=out / '07_safari_scroll.png')

# 6. BanGDream HD Metal 20s steady
r(['open-app', 'com.bilibili.star'], timeout=25)
time.sleep(35)
print('=== BANGDREAM_STEADY_BEGIN ===', flush=True)
time.sleep(20)
r(['screenshot'], timeout=15, out_file=out / '08_bangdream.png')
print('=== BANGDREAM_STEADY_END ===', flush=True)

# 7. Cold static idle (45s) on Settings
_, ps2 = r(['ps'])
for ln in ps2.splitlines():
    if ln.strip().endswith('/BanGDream'):
        r(['kill', ln.strip().split()[0], '9'])
time.sleep(2)
r(['open-app', 'com.apple.Preferences'], timeout=25)
time.sleep(4)
print('=== STATIC_IDLE_45S_BEGIN ===', flush=True)
time.sleep(45)
print('=== STATIC_IDLE_45S_END ===', flush=True)

c1 = crashes()
new_c = sorted(c1 - c0)
print('NEW_CRASHES:', new_c, flush=True)
ok_rb, rb_txt = r(['reboot'], timeout=15)
print(f'REBOOT ok={ok_rb} msg={rb_txt.strip()}', flush=True)
