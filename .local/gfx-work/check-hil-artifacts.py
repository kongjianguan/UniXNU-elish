import hashlib,json,os,re,runpy,shlex,subprocess,sys,tomllib
from pathlib import Path
import tomli_w

root=Path.cwd()
sys.path.insert(0,str(root/'scripts'))
pack=runpy.run_path('scripts/elish-cache-pack.py')
fetch=runpy.run_path('scripts/elish-hotupdate/common.py')
tree=Path('/Users/he/.codex/worktrees/elish-ipa-check/UniXNU-elish')
build=Path('/home/misaka/workspace/unixnu-elish-build')
target=root/'.local/images/as1'
read=pack['read']
def digest(path):
    if path.resolve()!=path or not path.is_file() or not (path.is_relative_to(root) or path.is_relative_to(tree)):
        raise ValueError(path)
    return pack['INVARIANTS']['sha256_file'](path)
source=target/'as1.manifest.json'
report=read(source)
baseline=root/'.local/dag-bangdream/images'/Path(report['baseline']).name
candidate=target/Path(report['image']).name
verify=read(target/'as1.xnu.verify.json')
template=root/'.local/dag-bangdream/release/evidence/release-recipe.toml'
recipe=tomllib.loads(template.read_text())
cache=root/'.local/r45-hil-candidate/.local/r45-delivery/preflight-debug-hil/patch-root'
runtime=target/'as1.appsync-runtime-report.json'
kernel=pack['KERNEL']
configuration='EFI/UniXNU/unixnu.toml'
addon=kernel+'.gpuaddon'
trust=kernel+'.trustcache'
checks=[]
inputs={}
patches=[]
reader=runpy.run_path(str(tree/'scripts/wsl/pack-appsync.py'))
def check(name,ok):
    if not ok:raise ValueError(name)
    checks.append(dict(rule=name,verdict='PASS'))
def file_input(path,sha=None):
    rel=str(path.relative_to(tree if path.is_relative_to(tree) else root))
    checksum=digest(path)
    if sha:check(rel,sha==checksum)
    inputs[rel]=dict(path=rel,sha256=checksum)
    return rel
def wsl(*args):
    return subprocess.check_output([root/'scripts/elish-ssh.sh','wsl-run',shlex.join([str(a) for a in args])])
def save(path,content):
    raw=json.dumps(content,ensure_ascii=False,sort_keys=True,indent=2).encode()+b'\n'
    if path.exists() and path.read_bytes()!=raw:raise ValueError(f'旧证据冲突 {path}')
    if not path.exists():path.write_bytes(raw)
def inspect(image):
    parts=pack['boot'](image)
    sections=parts['sections']
    check('Android header '+image.name,parts['version']==recipe['safety']['android']['boot image header version'] and
          sections['kernel']['offset']==recipe['safety']['android']['page size'] and
          sections['ramdisk']['bytes']==recipe['payload']['esp_bytes'] and
          sections['kernel']['sha256']==report['appsync']['boot_shim_sha256'])
    payload={}
    with pack['PyFatFS'](str(image),offset=sections['ramdisk']['offset'],read_only=True) as fs:
        for name in fs.walk.files():
            key=name.lstrip('/')
            check('unique '+key,key not in payload)
            payload[key]=fs.readbytes(name)
    check('inventory '+image.name,set(payload)==set(recipe['payload']['files']))
    hashes={key:hashlib.sha256(data).hexdigest() for key,data in payload.items()}
    check('seed '+image.name,hashes['EFI/UniXNU/Payloads/scratch-data.img']==recipe['payload']['seed_sha256'])
    return sections,payload,hashes
def verify_wsl():
    previous=build/'build/appsync-verify'
    original=build/'build/appsync-inputs/as1'
    source_inputs=[*sorted((tree/'scripts/wsl/patches').glob('*.patch')),
                   *sorted((tree/'scripts/wsl/performance').glob('*.*')),
                   tree/'sprints/20261211/fence-tri-state/fence-tri-state.patch',
                   tree/'sprints/20261212/p1-v3-probe/wifi-ajfix-p1-all-v3.patch',
                   tree/'sprints/20261212/p0-watchdog-amfi/early-watchdog.patch',
                   tree/'scripts/elish_disk.py',tree/'scripts/elish_status_gate.py',
                   *[tree/'scripts/wsl'/name for name in ('appsync-hil-build.sh','debug-hil-build.sh','pack-appsync.py',
                     'update-appsync-stamp.py','verify-elish-source.sh','verify-xnu-inputs.py')]]
    byname={p.name:p for p in source_inputs}
    staged=['appsync-hil-build.sh','debug-hil-build.sh','update-appsync-stamp.py','elish_disk.py','elish_status_gate.py',
            'elish-appsync.patch','early-watchdog.patch','fence-tri-state.patch','pack-appsync.py','runtime.tar.gz','build-report.json']
    audit=['verify-elish-source.sh','verify-xnu-inputs.py','early-watchdog.patch','elish-appsync.patch','elish-audio-hal.patch',
           'elish-c581af2.patch','elish-display-pace.patch','elish-display-sync.patch','elish-gpu-budget.patch','elish-managed-ram.patch',
           'elish-p1-inputs.patch','elish-performance.patch','elish-sensor-policy.patch','elish-ufs-input.patch','elish-venus.patch',
           't970-memory-outside-pages.patch','wifi-ajfix-p1-all-v3.patch',
           *['performance/'+name for name in ('ElishPerformance.h','PerformanceCPU.inc','PerformanceGPU.inc','PerformanceDriver.inc','PerformanceDisplay.inc')]]
    requested=[original/name for name in staged]+[previous/name for name in audit]
    lines=wsl('sha256sum',*requested).decode().splitlines()
    check('WSL inventory',len(lines)==len(requested))
    for line,path in zip(lines,requested):
        sha,name=line.split('  ',1)
        check('WSL path '+path.name,name==str(path))
        if path.name=='runtime.tar.gz':check('WSL runtime',sha==report['appsync']['runtime_tar_sha256'])
        elif path.name=='build-report.json':file_input(runtime,sha)
        else:file_input(byname[path.name],sha)
    sources=wsl('bash',previous/'verify-elish-source.sh',build)
    check('WSL sources',sources==(target/'as1.source.verify.txt').read_bytes() and len(sources.splitlines())==337)
    record=wsl(build/'.venv312/bin/python','-B',previous/'verify-xnu-inputs.py',build,build/'build/hil-pack/as1.manifest.json')
    check('WSL XNU and display',json.loads(record)==verify and verify['common_order_matches'] and len(verify['patches'])==81)
    bysha={entry['sha256']:name for name,entry in inputs.items() if name.endswith('.patch')}
    for folder in (cache,root/'.local/p2-work/c581af2'):
        for path in folder.rglob('*.patch'):
            bysha.setdefault(digest(path),str(path.relative_to(root)))
    dest=target/'verified-inputs'
    dest.mkdir(exist_ok=True)
    for item in verify['patches']:
        sha=item['sha256']
        if sha in bysha:
            path=Path(bysha[sha])
            path=(root if path.parts[0]=='.local' else tree)/path
        else:
            remote=Path(item['path'])
            check('XNU patch location',not remote.is_absolute() and '..' not in remote.parts and remote.suffix=='.patch')
            path=dest/remote.name
            if not path.exists():subprocess.run([root/'scripts/elish-ssh.sh','wsl-pull',build/remote,dest],check=True)
        patches.append(file_input(path,sha))
    patches.extend(key for key in inputs if key.endswith('.patch') and key not in patches)
    print('source files',len(sources.splitlines()),'XNU',len(verify['patches']),'total patches',len(patches),flush=True)
def audit():
    commit=subprocess.check_output(['git','-C',tree,'rev-parse','HEAD'],text=True).strip()
    check('worktree',commit=='04ba21f4e25e2bcb10bc3368df3b748c53a14941' and not subprocess.check_output(['git','-C',tree,'status','--porcelain']))
    check('original baseline',digest(baseline)==report['baseline_sha256']=='643ad5d9c60c56f321157fc62b9119347647acddc939a7792fd91c5ecf7de250')
    check('original candidate',digest(candidate)==report['image_sha256']==verify['image_sha256']=='6d4d613a374abf97944551d1ca504802e98351832cc3293485ba41d6df5358be')
    check('size',candidate.stat().st_size==report['image_bytes']<=pack['INVARIANTS']['MAX_IMAGE_BYTES'])
    check('tag',report['tag']==target.name and candidate.name==report['tag']+'-appsync-debug-hil.img' and report['watchdog_image_suffix'] is True)
    verify_wsl()
    local=json.loads(subprocess.check_output([sys.executable,'-B',tree/'scripts/appsync/verify_final.py','--image',candidate,
                    '--manifest',source,'--runtime-report',runtime]))
    check('runtime verification',local==read(target/'as1.appsync-verify-local.json') and all(local['checks'].values()))
    for path in (source,template,baseline,target/'as1.source.verify.txt',target/'as1.xnu.verify.json',target/'as1.build.log',
                 target/'as1.appsync-verify-local.json',tree/'scripts/build-appsync-hil.sh',tree/'scripts/appsync/verify_final.py'):
        file_input(path)
    base_sections,prev,before=inspect(baseline)
    sections,now,after=inspect(candidate)
    check('boot shim',base_sections['kernel']==sections['kernel'] and sections['ramdisk']['sha256']==report['appsync']['ramdisk_sha256'])
    changes=sorted(k for k in before if before[k]!=after[k])
    check('component changes',changes==sorted([configuration,kernel,trust,addon]) and {key:after[key] for key in changes}==report['payload'])
    check('kernel',after[kernel]==report['kernel_sha256']==verify['kernel_sha256'] and len(now[kernel])==report['kernel_bytes'])
    check('device tree',after[kernel+'.adt']==before[kernel+'.adt']=='6fb0f31f9e7fa0da22d6e4052da0bd586d67a9e5bf71ef30bc5f3bb3bdf15541')
    boot=tomllib.loads(now[configuration].decode())
    old=tomllib.loads(prev[configuration].decode())
    flags=boot['entry'][0]['args']
    check('boot configuration',old['entry'][0]['args'].split()+report['args_delta']==report['args']==flags.split() and len(flags.encode())<=recipe['safety']['boot_args_max'])
    old['entry'][0]['args']=flags
    check('only arguments changed',old==boot)
    expected=set(recipe['boot_args']['variant']['-debug-hil.img'].values())
    check('watchdog arguments',{v for v in flags.split() if v.startswith(('elish-usb-log=','elish-gui-probe-seconds='))}==expected)
    markers={v:v.encode() in now[kernel] for v in ('[elish-boot] wdt early arm','[c3-fence]')}
    markers.update({v:v.encode() in now[configuration] for v in [*expected,'elish-debug=1']})
    check('binary markers',all(markers.values()))
    before_entries=reader['parse_addon'](prev[addon])
    after_entries=reader['parse_addon'](now[addon])
    check('retained files',before_entries==after_entries[:len(before_entries)])
    files=read(runtime)['payload_files']
    check('new files',{x['name']:dict(mode=x['mode'],bytes=x['size'],sha256=x['sha256']) for x in after_entries[len(before_entries):]}==files)
    for name,entry in files.items():
        file_input(root/'.local/appsync/21H461'/name,entry['sha256'])
    old_modules=reader['parse_trust'](prev[trust])
    new_modules=reader['parse_trust'](now[trust])
    check('retained modules',old_modules==new_modules[:len(old_modules)] and len(new_modules)==len(old_modules)+1)
    check('module readback',hashlib.sha256(new_modules[-1]).hexdigest()==report['appsync']['trust_module_sha256'])
    recipe['input']=inputs
    recipe['patches']=dict(closed_inventory=patches)
    app=[n for n in inputs if n.startswith('.local/appsync/') or n.endswith(('pack-appsync.py','appsync-runtime-report.json','appsync-hil-build.sh'))]
    common=[file_input(baseline),'scripts/build-appsync-hil.sh','scripts/wsl/debug-hil-build.sh','scripts/wsl/appsync-hil-build.sh']
    recipe['component']={kernel:dict(path=kernel,patches=patches,scripts=sorted(inputs.keys()-set(patches)-set(app))+['scripts/wsl/appsync-hil-build.sh'],source_pins={'xnu':verify['xnu_commit']}),
      **{key:dict(path=key,scripts=sorted(set(common+app))) for key in (configuration,addon,trust)}}
    recipe_path=target/'release-recipe.toml'
    raw=tomli_w.dumps(recipe).encode()
    if recipe_path.exists():
        if recipe_path.read_bytes()!=raw:raise ValueError('旧配方与构建输入冲突')
    else:recipe_path.write_bytes(raw)
    provenance=target/'build-receipt.json'
    components={}
    for name,component in recipe['component'].items():
        components[name]={field:[dict(id=key,sha256=inputs[key]['sha256']) for key in component.get(field,[])] for field in ('scripts','patches')}
        components[name]['sha256']=after[name]
    save(provenance,dict(components=components,commit=commit,recipe_sha256=digest(recipe_path),image_sha256=digest(candidate),
                         kernel_sha256=after[kernel],baseline_sha256=digest(baseline),original_manifest_sha256=digest(source)))
    manifest=dict(report,tag=candidate.name.removesuffix('-debug-hil.img'),image=candidate.name,baseline=baseline.name,
                  before=before,payload=after,boot_configuration=boot,inputs={k:v['sha256'] for k,v in inputs.items()},commit=commit)
    save(target/(manifest['tag']+'.manifest.json'),manifest)
    stage1=target/'report.json'
    result=dict(target=dict(image=candidate.name,image_sha256=digest(candidate),boot_configuration=boot,artifacts=after,binary_markers=markers,image_bytes=candidate.stat().st_size),
                baseline=dict(image=baseline.name,image_sha256=digest(baseline),artifacts=before),recipe_sha256=digest(recipe_path),changes=changes,
                checks=checks,touch_surface='kernel_and_userspace',blocks=sum(c['verdict']!='PASS' for c in checks))
    result['verdict']='BLOCK' if result['blocks'] else 'PASS'
    result['summary']=f"{result['verdict']} ({result['blocks']} blocks)"
    save(stage1,result)
    invariant=pack['INVARIANTS']['verify_release_invariants'](recipe_path,candidate_path=candidate,baseline_path=baseline,
              patch_roots=[root],stage1_report_path=stage1,provenance_path=provenance)
    save(target/'invariants-receipt.json',invariant)
    if invariant['blocks']:raise ValueError(invariant['block_details'][:3])
    print(invariant['summary'],len(checks),len(inputs),len(patches))

if __name__=='__main__':
    with fetch['disk_reservation'](3):audit()
