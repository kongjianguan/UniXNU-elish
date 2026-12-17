from pathlib import Path
import sys,json,subprocess

here=Path(__file__).resolve().parent
mode=sys.argv[1]
if not mode.isalpha():raise ValueError(mode)
rev=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
prev=json.loads((here/'depth-src.json').read_bytes())['commit']
def make(name,pairs):
    original=here/(name+'-depth.py')
    changed=original.read_text().replace('73depth','73'+mode).replace('depth-src.json',mode+'-src.json')
    for a,b in pairs:
        if changed.count(a)!=1:raise ValueError((name,a,changed.count(a)))
        changed=changed.replace(a,b)
    dest=here/(name+'-'+mode+'.py')
    if dest.exists() and dest.read_text()!=changed:raise FileExistsError(dest)
    if not dest.exists():dest.write_text(changed)

make('tree',[(prev,rev),('with guard(224):',"""values=git('ls-tree','-rl',rev).splitlines()
sizes=[int(line.split(maxsplit=4)[3]) for line in values]
total=sum((v+4095)//4096*4096 for v in sizes)
peak=(total+(1<<20)-1)//(1<<20)+32
print('tree files',len(values),'allocated estimate',total,'peak MiB',peak)
with guard(peak):""")])
imports="""sys.path[:0]=[str(Path.cwd()/'drivers/AdrenoMetal/bridge'),str(Path.cwd()/'sprints/20261217/door-profile')]
import artifact
"""
make('gate',[
    ('root=Path.cwd()',imports+'root=Path.cwd()'),
    ('count==160','count==162'),
    ('with disk(3) as quota:',"""with disk(181) as quota,artifact.stage(candidate):
        pre=LOCAL/'gfx-work'/(name+'-preflight.json')
        with pre.open('xb') as output:
            subprocess.run([sys.executable,'-B','scripts/elish-live-test.py','preflight','upstream','--img',candidate,
                '--json'],stdout=output,check=True)"""),
    ('        ready(info)',"""        ready(info)
        link=tree/relative
        require(link.samefile(candidate),'临时启动文件身份变化')
        link.unlink()""")])
make('live',[
    ('gate-depth.py','gate-'+mode+'.py'),
    ('import yuanshen','from contextlib import ExitStack\nimport artifact\nimport yuanshen'),
    ("with gate['disk'](200):","""with gate['disk'](181),ExitStack() as temporary:
        temporary.enter_context(artifact.stage(gate['candidate']))"""),
    ("d.start(gate['candidate'],image['sha256'])","""d.start(gate['candidate'],image['sha256'])
                    temporary.close()""")])
make('after',[])
make('pack',[
    ('import tomli_w','import tomli_w\n'+imports+'import door_profile,remote_rust'),
    ('tree-depth.py','tree-'+mode+'.py'),
    ("""    fat=work/'ramdisk'
    fat.write_bytes(memoryview(raw)[start:stop])
    with pack['PyFatFS'](str(fat),utc=True) as fs:
        for name,content in replacements.items():
            entry=fs.fs.root_dir.get_entry(name)
            modified=entry.get_mtime().replace(tzinfo=timezone.utc).timestamp()
            accessed=entry.get_atime().replace(tzinfo=timezone.utc).timestamp()
            fs.create(name,wipe=True)
            fs.writebytes(name,content)
            fs.setinfo(name,{'details':{'modified':modified,'accessed':accessed}})
    for mode in ('-y','-n'):subprocess.run(['/sbin/fsck_msdos',mode,fat],check=True)
    check('ESP size',fat.stat().st_size==part['bytes'])
    raw[start:stop]=fat.read_bytes()
    fat.unlink()""","""    raw[start:stop]=artifact.edit_fat(work,memoryview(raw)[start:stop],replacements)"""),
    ("image.write_bytes(raw)","artifact.sparse(image,raw)"),
    ("'metal-door-depth.patch']]","'metal-door-depth.patch','translator-ordered-inputs.patch','translator-encoder-parts.patch']]"),
    ("changed={bridge+'turnip.py'", "changed={bridge+'metal_bundle.py',bridge+'turnip.py'"),
    ("archive=str(Path(receipt).parent/'libadreno_metal_bridge.a')","archive=str(Path(receipt).parent/'result.json')"),
    ("receipt,archive})","receipt,archive,bridge+'remote_rust.py'})"),
    ("gpu=read(localdir/'readback/NativeAdrenoMetal.bundle/gpu-build.json')","""bundle=door_profile.expand(localdir,work)
    gpu=read(bundle/'gpu-build.json')
    encoded=driver_build['delta']
    for k,v in encoded['patches'].items():
        file=localdir/'readback'/(k+'.zst')
        check('delta '+k,digest(file)==v)
        extra[str(file.relative_to(root))]=v
    for k,v in encoded['base_files'].items():
        file=root/encoded['base']/'readback'/bundle.name/k
        check('reference '+k,digest(file)==v)
        extra[str(file.relative_to(root))]=v
    remote=read(root/archive)
    check('target',values['target']==remote_rust.target and values['env']==remote_rust.flags)
    check('remote inputs',len(values['compiled_sources'])==remote['files']==6073 and remote['arm64_objects']>0)"""),
    ("gpu['rust_bridge_sha256']==extra[archive]","remote['key']==key and gpu['rust_bridge_sha256']==remote['sha256']"),
    ("here/'stage-driver.py')","here/'stage-driver.py',here/'stage-fetch.py',Path(artifact.__file__).resolve())"),
    ("    bundle=localdir/'readback/NativeAdrenoMetal.bundle'\n",""),
    ("peak=(2*ref['image_bytes']+mib-1)//mib+48","peak=194"),
    ("with audit['fetch']['disk_reservation'](peak) as quota:","with remote_rust.reservation(peak) as quota:"),
    ("    print(result['summary'])","""    print(result['summary'])
    image=dest/(tag+'-debug-hil.img')
    artifact.store(image)
    if artifact.proof(image)!=read(dest/'artifact.json')['image'] or image.stat().st_nlink!=1:raise ValueError('staging receipt')
    image.unlink()""")])
stats=here/(mode+'-stats.py')
if not stats.exists():stats.write_bytes((here/'depth-stats.py').read_bytes())
print(mode,rev,162)
