import sys,subprocess,shutil,json,tempfile,tarfile
from pathlib import Path
here=Path(__file__).resolve().parent
root=Path.cwd()
sys.path.insert(0,str(root/'drivers/AdrenoMetal/bridge'))
import remote_rust as cross
import door_profile as door
import rust_bridge as rust
command=root/'scripts/elish-ssh.sh'
if sys.argv[1:] not in ([],['covered']):raise ValueError(sys.argv[1:])
covered=sys.argv[1:]==['covered']
cases=['fetch-ordered-'+f+s for f in ('bgra8unorm','rgba8unorm') for s in ('','-red-alpha')]
cases+=['a2c-on-4-alpha-50-mask-no-alpha','a2c-off-4-alpha-50-shadermask-5','a2one-on-1-blend-source-alpha','half-output-blends-rgba16f','blend-interaction-mask-blend']
cases+=['pass-two-attachments-resolves','pass-two-attachments-loads']
cases+=['pass-bytes-srgb-decode-all-bytes','pass-bytes-srgb-encode-sweep','pass-bound-clear-reach',
        'pass-start-barrier-private-barrier-read','pass-start-barrier-private-sample',
        'pass-start-barrier-private-draw-barrier-read','pass-start-barrier-over-buffer-read',
        'pass-start-barrier-over-buffer-draw-barrier-read','pass-start-barrier-display-masked-read',
        'pass-start-barrier-new-texture-chain']
def wsl(line):return subprocess.check_output([command,'wsl-run',line],text=True).strip()
def prepare(s):
    archive=root/'.local/upstream/translator/base-46e7cc96.tar.gz'
    cross.checked(archive,'d8be749ef8bef0bbb5e84b4da7162ff161391572a55a7fc5ba07c24579be94c2')
    door.configure('depth')
    if covered:rust.patches.append(door.bridge/'translator-inline-color.patch')
    special=[p for p in rust.patches if p.name in ('translator-turn-plane.patch','translator-aspect-copy.patch')]
    rust.patches=[p for p in rust.patches if p not in special]
    spec=cross.assemble(s)
    files=rust.sources()
    for patch in special:
        data=subprocess.check_output(['git','apply','--numstat','-z',patch])
        for entry in data.decode().split('\0')[:-1]:
            rel=Path(entry.split('\t',2)[2])
            path=s/'delta'/rel
            path.parent.mkdir(exist_ok=True,parents=True)
            if not path.exists():shutil.copyfile(files[rel],path)
    new,=(s/'delta/translator/crates').glob('*-runtime/src/pipeline/graphics.rs')
    old=files[new.relative_to(s/'delta')]
    shutil.copyfile(old,s/'before.rs')
    for key in ('tracker.rs','encoder.rs'):
        rel=new.parent.parent/key
        shutil.copyfile(files[rel.relative_to(s/'delta')],s/key)
    doc=s/'delta/translator/docs/API.md'
    doc.parent.mkdir(parents=True)
    shutil.copyfile(rust.translator/'docs/API.md',doc)
    remaining=set(cases)
    with tarfile.open(archive,'r|gz') as tar:
        for entry in tar:
            rel=Path(entry.name)
            if 'recordings' in rel.parts and rel.stem in remaining and rel.suffix=='.json':
                data=tar.extractfile(entry).read()
                assert json.loads(data)
                dest=s/'delta/translator'/Path(*rel.parts[1:])
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_bytes(data)
                remaining.remove(rel.stem)
                if not remaining:break
    if remaining:raise ValueError(remaining)
    shutil.copyfile(here/'host-run.py',s/'host-run.py')
    meta=dict(cases=cases,covered=covered,paths=spec['compiled_sources'],graphics=new.relative_to(s/'delta').as_posix(),
              overlay={str(p.relative_to(s)):cross.digest(p) for p in s.rglob('*') if p.is_file()})
    assert sum(p.stat().st_size for p in s.rglob('*') if p.is_file())<11*1024**2
    (s/'meta.json').write_text(json.dumps(meta,sort_keys=True))
    return cross.digest(s/'meta.json')
with cross.reservation(),tempfile.TemporaryDirectory(dir=rust.work/'yuanshen') as folder:
    s=Path(folder)/'stage'
    s.mkdir()
    key=prepare(s)
    dest=cross.remote/('conformance-'+key[:15])
    if wsl(f'[ -d {dest} ] && echo yes || echo no')=='no':
        subprocess.run([command,'wsl-push',s.rename(s.parent/dest.name),cross.remote],check=True)
    actual=wsl(f'cd {dest} && sha256sum meta.json host-run.py').split()
    if actual!=[key,'meta.json',cross.digest(here/'host-run.py'),'host-run.py']:raise ValueError(dest)
    print('verified',dest,key,flush=True)
    subprocess.run([command,'wsl-run',f'cd {dest} && python3 -Bu host-run.py 2>&1'],check=True)
