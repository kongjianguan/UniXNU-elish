from pathlib import Path
import subprocess,sys,json
here=Path(__file__).resolve().parent
mode=sys.argv[1]
if not mode.isalpha() or mode in ['aspect','sweep','samples']:raise ValueError(mode)
paths=sys.argv[2:]
bridge='drivers/AdrenoMetal/bridge/'
rev=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
old=json.loads((here/'aspect-src.json').read_text())['commit']
for path in paths:
    if not path.endswith('.patch'):raise ValueError(path)
    data=subprocess.check_output(['git','show',rev+':'+bridge+path])
    assert Path(bridge+path).read_bytes()==data
def make(kind,changes):
    data=(here/(kind+'-aspect.py')).read_text()
    for a,b in changes:
        if a not in data:raise ValueError(a)
        data=data.replace(a,b)
    target=here/(kind+'-'+mode+'.py')
    if target.exists():assert target.read_text()==data
    else:target.write_text(data)
src=('aspect-src.json',mode+'-src.json')
common=[src,('door-73aspect','door-73'+mode)]
make('tree',[(old,rev),('elish-door73aspect','elish-door73'+mode),src])
make('gate',common+[('count==147','count=='+str(147+len(paths)))])
make('pack',common+[
    ('tree-aspect.py','tree-'+mode+'.py'),('profile73aspect','profile73'+mode),('prepare-aspect.py','prepare-run.py'),
    ('    air=bridge+', '    added=[bridge+k for k in '+repr(paths)+']\n    air=bridge+'),
    ('{patch,sweep,direct,rust_copy,driver_path,air,header','{*added,patch,sweep,direct,rust_copy,driver_path,air,header'),
    ('+[air,rust_copy,direct,patch,sweep]','+[air,rust_copy,direct,patch,sweep]+added')])
make('live',[('gate-aspect.py','gate-'+mode+'.py')])
make('after',[])
(here/(mode+'-stats.py')).write_bytes((here/'aspect-stats.py').read_bytes())
print(mode,rev,len(paths))
