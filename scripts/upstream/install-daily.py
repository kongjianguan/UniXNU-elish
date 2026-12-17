import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
program = root / 'scripts/upstream/watch.py'
logs = root / '.local/upstream/watch'
label = 'local.elish.upstream-watch'
domain = f'gui/{os.getuid()}'
service = f'{domain}/{label}'
destination = Path.home() / 'Library/LaunchAgents' / (label + '.plist')
gh = shutil.which('gh')
if sys.platform != 'darwin' or not gh or not program.is_file():
    sys.exit('需要 macOS、GitHub CLI 和上游巡检脚本')
subprocess.run([gh, 'auth', 'status', '--active', '--hostname', 'github.com'],
               check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
logs.mkdir(parents=True, exist_ok=True)
environment = dict(PATH=f'{Path(gh).parent}:/usr/bin:/bin:/usr/sbin:/sbin',
                   DEVELOPER_DIR='/Library/Developer/CommandLineTools', TMPDIR=str(logs),
                   PYTHONDONTWRITEBYTECODE='1', GH_PROMPT_DISABLED='1')
job = dict(Label=label, ProgramArguments=[sys.executable, '-B', str(program)], WorkingDirectory=str(root),
           EnvironmentVariables=environment, ProcessType='Background', StartCalendarInterval=dict(Hour=9, Minute=0),
           StandardOutPath=str(logs / 'daily.log'), StandardErrorPath=str(logs / 'daily-error.log'))
destination.parent.mkdir(exist_ok=True, parents=True)
if destination.exists():
    if destination.is_symlink() or plistlib.loads(destination.read_bytes()) != job:
        sys.exit('已存在其他配置的同名任务')
else:
    with destination.open('xb') as stream:
        plistlib.dump(job, stream)
subprocess.run(['plutil', '-lint', destination], check=True)
if subprocess.run(['launchctl', 'print', service], capture_output=True).returncode:
    subprocess.run(['launchctl', 'bootstrap', domain, destination], check=True)
report = subprocess.check_output(['launchctl', 'print', service], text=True)
if not all(value in report for value in (str(program), 'com.apple.launchd.calendarinterval', 'Hour', 'Minute')):
    sys.exit('每日巡检计划未通过回读')
print(service, '09:00', program)
