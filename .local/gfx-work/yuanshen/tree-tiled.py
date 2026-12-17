import subprocess,sys,runpy,json,hashlib,os
from pathlib import Path
root=Path.cwd()
here=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'scripts'))
guard=runpy.run_path('scripts/elish-hotupdate/common.py')['disk_reservation']
rev='39f5dddb16ff6dc398f465e46219333373104913'
wt=Path.home()/'.codex/worktrees/elish-door73tiled'/root.name
def git(*args):return subprocess.check_output(['git',*args],text=True).strip()
with guard(224):
    if not wt.exists():git('worktree','add','--detach',str(wt),rev)
    assert git('-C',wt,'rev-parse','HEAD')==rev and not git('-C',wt,'status','--porcelain')
    tools=runpy.run_path('scripts/elish-cache-pack.py')
    for key,sha in tools['TOOLS'].items():
        path=Path('.local/dag-bangdream/passlog-pack')/key
        assert tools['digest'](root/path)==sha
        (wt/path).parent.mkdir(exist_ok=True,parents=True)
        if not (wt/path).exists():os.link(root/path,wt/path)
        assert (wt/path).samefile(root/path)
    (here/'tiled-src.json').write_text(json.dumps(dict(commit=rev,base=git('rev-parse',rev+'^'),tree=str(wt)))+'\n')
    prev=Path(json.loads((here/'canvas22-src.json').read_bytes())['tree'])
    for k,sha in json.loads(Path('.local/images/door-ram02/door-ram02.manifest.json').read_bytes())['inputs'].items():
        if k.startswith('.local/'):continue
        if not (wt/k).is_file() or hashlib.sha256((wt/k).read_bytes()).hexdigest()!=sha:
            print(k,(prev/k).stat().st_size,sha[:10])
