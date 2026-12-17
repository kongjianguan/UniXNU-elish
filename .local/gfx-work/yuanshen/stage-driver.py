from pathlib import Path
import sys,subprocess,json
here=Path(__file__).resolve().parent
mode=sys.argv[1]
steps=sys.argv[2:]
source=json.loads((here/'ledger-src.json').read_text())
old=source['commit']
rev=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
if not mode.isalpha() or not steps or mode in ('tiled','ledger'):raise ValueError(mode)
for p in steps:
    src=Path('drivers/AdrenoMetal/bridge')/p
    assert p.endswith('.patch') and src.read_bytes()==subprocess.check_output(['git','show',rev+':'+str(src)])
def make(k,pairs):
    raw=(here/(k+'-ledger.py')).read_text()
    for a,b in pairs:
        assert raw.count(a),a
        raw=raw.replace(a,b)
    out=here/(k+'-'+mode+'.py')
    if out.exists():assert raw==out.read_text()
    else:out.write_text(raw)
spec=('ledger-src.json',mode+'-src.json')
same=[spec,('door-73ledger','door-73'+mode)]
make('tree',[(old,rev),('elish-door73ledger','elish-door73'+mode),spec])
make('gate',same+[('count==152','count=='+str(152+len(steps)))])
make('live',[('gate-ledger.py','gate-'+mode+'.py')])
make('after',[])
make('pack',same+[
    ("tree-ledger.py","tree-"+mode+".py"),("profile73tiled","profile73"+mode),
    ("here/'stage-ledger.py'","here/'stage-ledger.py',here/'stage-driver.py'"),
    ("'metal-door-worker.patch']]","'metal-door-worker.patch']+"+repr(steps)+']'),
    ("control=read(root/'.local/images/door-73tiled/door-73tiled.manifest.json')","control=read(root/'.local/images/door-73ledger/door-73ledger.manifest.json')"),
    ("check('kernel only',{name for name in after if after[name]!=control['payload'][name]}=={kernel})","check('graphics only',{name for name in after if after[name]!=control['payload'][name]}=={addon,trust})")])
stats=here/(mode+'-stats.py')
if not stats.exists():stats.write_bytes((here/'tiled-stats.py').read_bytes())
print(mode,rev,152+len(steps))
