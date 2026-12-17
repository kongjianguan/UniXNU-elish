import subprocess,sys,runpy,json,hashlib,os
from pathlib import Path
root=Path.cwd()
here=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'scripts'))
guard=runpy.run_path('scripts/elish-hotupdate/common.py')['disk_reservation']
rev='07b1b6dfe74fdef72bcb1cf2b82045abb84e62f3'
wt=Path.home()/'.codex/worktrees/elish-door73scope'/root.name
def git(*args):return subprocess.check_output(['git',*args],text=True).strip()
values=git('ls-tree','-rl',rev).splitlines()
sizes=[int(line.split(maxsplit=4)[3]) for line in values]
total=sum((v+4095)//4096*4096 for v in sizes)
peak=(total+(1<<20)-1)//(1<<20)+32
print('tree files',len(values),'allocated estimate',total,'peak MiB',peak)
with guard(peak):
    if not wt.exists():git('worktree','add','--detach',str(wt),rev)
    assert git('-C',wt,'rev-parse','HEAD')==rev and not git('-C',wt,'status','--porcelain')
    tools=runpy.run_path('scripts/elish-cache-pack.py')
    for key,sha in tools['TOOLS'].items():
        path=Path('.local/dag-bangdream/passlog-pack')/key
        assert tools['digest'](root/path)==sha
        (wt/path).parent.mkdir(exist_ok=True,parents=True)
        if not (wt/path).exists():os.link(root/path,wt/path)
        assert (wt/path).samefile(root/path)
    (here/'scope-src.json').write_text(json.dumps(dict(commit=rev,base=git('rev-parse',rev+'^'),tree=str(wt)))+'\n')
    prev=Path(json.loads((here/'canvas22-src.json').read_bytes())['tree'])
    for k,sha in json.loads(Path('.local/images/door-ram02/door-ram02.manifest.json').read_bytes())['inputs'].items():
        if k.startswith('.local/'):continue
        if not (wt/k).is_file() or hashlib.sha256((wt/k).read_bytes()).hexdigest()!=sha:
            print(k,(prev/k).stat().st_size,sha[:10])
