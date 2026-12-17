import subprocess,os,shutil,fcntl,sys
from pathlib import Path

folder=Path(__file__).resolve().parent
os.environ['TMPDIR']=str(folder)
with open('scripts/elish_disk.py') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    subprocess.run([sys.executable,'-B','scripts/elish_disk.py','--dry-run','--peak-mib','512'],check=True,stdout=subprocess.DEVNULL)
    for name in ['Cargo.toml','Cargo.lock']:
        shutil.copyfile(Path('scripts/bangdream-trace')/name,folder/name)
    subprocess.run(['cargo','build','--frozen','--quiet'],cwd=folder,check=True)
