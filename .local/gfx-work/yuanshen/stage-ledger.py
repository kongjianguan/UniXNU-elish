from pathlib import Path
import json,sys,subprocess,hashlib
here=Path(__file__).resolve().parent
root=Path.cwd()
old=json.loads((here/'tiled-src.json').read_text())['commit']
new='7f1bcc53e19447e2741c2ba12b1f6be45fb6e9fe'
def git(*args):return subprocess.check_output(['git',*args],text=True).strip()
assert old==git('rev-parse',new+'^')
assert git('diff','--name-only',old,new)=='scripts/wsl/patches/elish-gpu-budget.patch'
def write(kind,pairs):
    text=(here/(kind+'-tiled.py')).read_text()
    for a,b in pairs:
        if a not in text:raise ValueError(a)
        text=text.replace(a,b)
    path=here/(kind+'-ledger.py')
    if path.exists():assert text==path.read_text()
    else:path.write_text(text)
same=[('tiled-src.json','ledger-src.json'),('door-73tiled','door-73ledger')]
write('tree',[(old,new),('elish-door73tiled','elish-door73ledger'),same[0]])
write('gate',same)
write('live',[('gate-tiled.py','gate-ledger.py')])
write('after',[])
(here/'ledger-stats.py').write_bytes((here/'tiled-stats.py').read_bytes())
if sys.argv[1]=='tree':sys.exit(0)
assert sys.argv[1]=='pack'
m='door-k73ledger'
target=root/'.local/images'/m
kernel=hashlib.sha256((target/'kernel.macho').read_bytes()).hexdigest()
previous='71580b876d1ef23e6b6942fa925d9f6014373c4094ac461cc36967a8dcc863a2'
assert kernel!=previous and json.loads((target/(m+'.manifest.json')).read_bytes())['kernel_sha256']==kernel
write('pack',same+[
  ("ktag='door-k73own'","ktag='"+m+"'"),
  ('tree-tiled.py','tree-ledger.py'),
  ('door-k73r45','door-k73own'),
  ("('NativeAdrenoPublish.cpp','NativeAdrenoUserClient.cpp','NativeAdrenoMemory.cpp','NativeAdrenoMemory.h','PerformanceDriver.inc')","('NativeAdrenoUserClient.cpp','NativeAdrenoMemory.cpp')"),
  (previous,kernel),
  ('7a634abe62984454657f7cf3740eadb72e352df73f6b51dd4d1aaf29865fb4ed',previous),
  ("here/'prepare-run.py'","here/'prepare-run.py',here/'stage-ledger.py'"),
  ("check('baseline changes',changes==sorted(recipe['component']))","""check('baseline changes',changes==sorted(recipe['component']))
    control=read(root/'.local/images/door-73tiled/door-73tiled.manifest.json')
    check('kernel only',{name for name in after if after[name]!=control['payload'][name]}=={kernel})""")])
print('kernel',kernel)
