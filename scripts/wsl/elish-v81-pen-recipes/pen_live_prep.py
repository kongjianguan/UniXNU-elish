#!/usr/bin/env python3
"""Wait for boot, unlock, open Apple Notes, and print status so user can draw with Lenovo Precision Pen 2."""
from pathlib import Path
import subprocess
import sys
import time

TOK = r'D:\workspace\git_repo\UniXNU-elish\.local\elish-display\debug-token.txt'
DBG_PY = r'C:\Users\he\.config\alma\scratch\UniXNU-elish\sprints\20261130\hil-run27-hotdebug-gfx\elish_dbg.py'
TCP = '192.168.1.92:4822'
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)


def r(cmd, timeout=20, out_file=None):
    full = [sys.executable, '-B', DBG_PY, '--tcp', TCP, '--token-file', TOK, *cmd]
    if out_file is not None and cmd[0] in ('screenshot', 'cat', 'ax'):
        full.extend(['-o', str(out_file)])
    try:
        p = subprocess.run(full, capture_output=True, text=True, timeout=timeout)
        return p.returncode == 0, p.stdout if p.returncode == 0 else p.stderr
    except Exception as e:
        return False, str(e)


for i in range(60):
    ok, txt = r(['ping'], timeout=6)
    if ok and 'pong' in txt:
        print(f'PING_OK attempt={i+1}: {txt.strip()}', flush=True)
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
        print(f'LOCK_READY attempt={i+1} bytes={sz}', flush=True)
        break
    time.sleep(3)

r(['swipe', '800', '2450', '800', '1200', '300'])
time.sleep(4)
ok_n, msg_n = r(['open-app', 'com.apple.mobilenotes'], timeout=25)
time.sleep(4)
r(['screenshot'], timeout=15, out_file=OUT / '01_notes_ready.png')
print(f'NOTES_READY ok={ok_n} msg={msg_n.strip()}', flush=True)
