import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path,PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT=Path(__file__).resolve().parents[2]
CONFIG=Path(__file__).resolve().parent
sys.path.insert(0,str(CONFIG))
import graphics

LOCK=CONFIG/'graphics.lock.json'
PATCHES=CONFIG/'patches'
AUDIT=ROOT/'.local/upstream/source-audit'
SPRINT=ROOT/'sprints/20261215/upstream-inputs'
BASE=ROOT/'.local/upstream'
GIT=['env','DEVELOPER_DIR=/Library/Developer/CommandLineTools','git']


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def sha_bytes(content):
    return hashlib.sha256(content).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def save_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.new')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    temp.replace(path)


def safe_parts(name):
    path=PurePosixPath(name)
    if not name or path.is_absolute() or '..' in path.parts:raise ValueError(name)
    return path.parts


def write_tree(root,files):
    root=root.resolve()
    root.mkdir(parents=True,exist_ok=True)
    for rel,content in sorted(files.items()):
        target=root.joinpath(*safe_parts(rel))
        if not target.resolve().is_relative_to(root):raise ValueError(rel)
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(content)


def scan_archive(archive,selected,expected=None,keep=()):
    selected=set(selected)
    keep=set(keep)
    hashes={}
    kept={}
    with tarfile.open(archive,'r:gz') as bundle:
        for member in bundle:
            if not member.isfile():continue
            parts=PurePosixPath(member.name).parts
            if len(parts)<2:continue
            if '..' in parts or '.git' in parts:raise ValueError(member.name)
            rel='/'.join(parts[1:])
            if rel not in selected:continue
            if rel in hashes:raise ValueError('重复成员 '+rel)
            content=bundle.extractfile(member).read()
            digest=sha_bytes(content)
            hashes[rel]=digest
            if rel in keep or (expected is not None and expected.get(rel)!=digest):
                kept[rel]=content
    return hashes,kept


def extract_archive(archive,selected,destination):
    selected=set(selected)
    destination=destination.resolve()
    destination.mkdir(parents=True,exist_ok=True)
    written=set()
    with tarfile.open(archive,'r:gz') as bundle:
        for member in bundle:
            if not member.isfile():continue
            parts=PurePosixPath(member.name).parts
            if len(parts)<2:continue
            if '..' in parts or '.git' in parts:raise ValueError(member.name)
            rel='/'.join(parts[1:])
            if rel not in selected:continue
            if rel in written:raise ValueError('重复成员 '+rel)
            target=destination.joinpath(*safe_parts(rel))
            if not target.resolve().is_relative_to(destination):raise ValueError(rel)
            target.parent.mkdir(parents=True,exist_ok=True)
            with bundle.extractfile(member) as source,target.open('xb') as output:
                shutil.copyfileobj(source,output)
            written.add(rel)
    return written


def unified_diff(rel,old,new):
    if (old is not None and b'\0' in old) or b'\0' in new:raise ValueError('二进制差异 '+rel)
    try:
        before=[] if old is None else old.decode('utf-8').splitlines(True)
        after=new.decode('utf-8').splitlines(True)
    except UnicodeDecodeError as error:raise ValueError('非 UTF-8 差异 '+rel) from error
    if any(line and not line.endswith('\n') for line in before+after):
        raise ValueError('缺少行尾换行 '+rel)
    lines=difflib.unified_diff(before,after,fromfile='/dev/null' if old is None else 'a/'+rel,
                               tofile='b/'+rel,n=3,lineterm='')
    return ''.join(line if line.endswith('\n') else line+'\n' for line in lines).encode()


def patch_name(component,index,rel):
    safe=re.sub(r'[^A-Za-z0-9._-]+','_',rel).strip('_')[:80]
    tag=hashlib.sha256(rel.encode()).hexdigest()[:8]
    return f'{component}/{index:04d}-{safe}-{tag}.patch'


def patch_targets(path):
    result=subprocess.run([*GIT,'apply','--numstat',str(path)],cwd=ROOT,capture_output=True,text=True,check=True)
    targets=[]
    for line in result.stdout.splitlines():
        if not line:continue
        fields=line.split('\t',2)
        if len(fields)!=3 or ' => ' in fields[2]:raise ValueError(path)
        targets.append(fields[2])
    return sorted(set(targets))


def apply_patch(stage,patch):
    directory=str(stage.resolve().relative_to(ROOT))
    env=os.environ|{'GIT_OPTIONAL_LOCKS':'0','TMPDIR':str(stage)}
    result=subprocess.run([*GIT,'apply',f'--directory={directory}','--whitespace=nowarn',str(patch)],
                          cwd=ROOT,env=env,capture_output=True,text=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or str(patch))


def apply_entries(stage,entries):
    outcomes=[]
    for entry in entries:
        patch=ROOT/entry['path']
        if not patch.is_file() or sha(patch)!=entry['sha256']:
            raise ValueError('补丁摘要不符 '+entry['path'])
        apply_patch(stage,patch)
        outcomes.append(dict(path=entry['path'],sha256=entry['sha256'],targets=entry.get('targets',[])))
    return outcomes


def union_targets(entries):
    return sorted({target for entry in entries for target in entry.get('targets',[])})


def collect_hashes(root,paths):
    result={}
    for rel in sorted(paths):
        path=root/rel
        if not path.is_file():raise ValueError('补丁后文件缺失 '+rel)
        result[rel]=sha(path)
    return result


def load_evidence(image):
    report=graphics.verify_image(image)
    prior=read_json(BASE/(image+'.json'))
    if prior['sha256']!=report['sha256'] or prior['sources']!=report['sources'] or prior['patches']!=report['patches']:
        raise ValueError('镜像旧审计记录不一致')
    for block in prior['inputs'].values():
        if isinstance(block,dict) and 'changes' in block:
            for change in block['changes'].values():
                if sha(ROOT/change['input'])!=change['sha256']:raise ValueError(change['input'])
    return report,prior


def canonical_order(report):
    receipt=report['receipt']
    gpu=report['gpu']
    turnip_patches,_=graphics.turnip.inputs()
    translator=list(graphics.rust.patches)
    bridge=ROOT/'drivers/AdrenoMetal/bridge'
    metal=[graphics.metal.cache_patch,graphics.metal.drawable_patch if not receipt['capture'] else graphics.metal.readback_patch]
    if gpu.get('rust_bridge_sha256'):metal.append(bridge/'metal-adreno-upstream.patch')
    metal += [bridge/'frame-profile.patch',bridge/'metal-turn-plane.patch',bridge/'metal-game-metrics.patch']
    keys=set(receipt['inputs'])
    if str((bridge/'metal-app-frames.patch').relative_to(ROOT)) in keys:
        group=[bridge/'metal-app-frames.patch',bridge/'metal-layer-light.patch',
               bridge/'metal-display-pass.patch',bridge/'metal-encoding.patch']
        if any(str(path.relative_to(ROOT)) not in keys for path in group):raise ValueError('Metal 补丁组不完整')
        metal.extend(group)
    if str((bridge/'metal-keyboard-layout.patch').relative_to(ROOT)) in keys:
        metal.append(bridge/'metal-keyboard-layout.patch')
    order=dict(translator=[path.resolve() for path in translator],
               turnip=[path.resolve() for path in turnip_patches],
               metal=[path.resolve() for path in metal])
    flat=[path for paths in order.values() for path in paths]
    if len(set(flat))!=len(flat):raise ValueError('补丁重复')
    actual={name for name in receipt['inputs'] if name.endswith('.patch')}
    if {str(path.relative_to(ROOT)) for path in flat}!=actual:raise ValueError('构建补丁集合不一致')
    return order


def build_entries(order):
    result={}
    for stage,paths in order.items():
        result[stage]=[dict(path=str(path.relative_to(ROOT)),sha256=sha(path),targets=patch_targets(path)) for path in paths]
    return result


def capture_component(name,entry,archive,actual):
    actual_hashes={rel:sha(path) for rel,path in sorted(actual.items())}
    upstream,kept=scan_archive(archive,actual_hashes,expected=actual_hashes)
    patches=[]
    contents={}
    index=0
    for rel in sorted(actual_hashes):
        after=actual_hashes[rel]
        if rel in upstream and upstream[rel]==after:continue
        index+=1
        before=kept.get(rel) if rel in upstream else None
        difference=unified_diff(rel,before,actual[rel].read_bytes())
        if not difference:raise ValueError('空补丁 '+rel)
        patch_rel='scripts/upstream/patches/'+patch_name(name,index,rel)
        contents[patch_rel]=difference
        patches.append(dict(path=patch_rel,target=rel,targets=[rel],
            status='modified' if before is not None else 'added',
            input=str(actual[rel].relative_to(ROOT)),before_sha256=None if before is None else sha_bytes(before),
            after_sha256=after,sha256=sha_bytes(difference),bytes=len(difference)))
    entry.update(archive=str(archive.relative_to(ROOT)),archive_sha256=sha(archive),archive_bytes=archive.stat().st_size,
                 files=actual_hashes,patches=patches,
                 counts=dict(selected=len(actual_hashes),archive_identical=len(actual_hashes)-index,
                             modified=sum(p['status']=='modified' for p in patches),
                             added=sum(p['status']=='added' for p in patches)))
    return contents


def external_entries(actual):
    entries=[]
    contents={}
    for logical,path in sorted(actual.items()):
        content=path.read_bytes()
        snapshot='scripts/upstream/patches/external/'+logical
        contents[snapshot]=content
        entries.append(dict(logical=logical,source=str(path.relative_to(ROOT)),snapshot=snapshot,
                            sha256=sha_bytes(content),bytes=len(content)))
    total=sum(entry['bytes'] for entry in entries)
    if total>32*1024*1024:raise ValueError('外置输入超过限制')
    return entries,contents,total


def source_bytes_from_actual(actual,rel):
    if rel.startswith('translator/'):return actual['translator'][rel[len('translator/'):]].read_bytes()
    if rel.startswith('drivers/AdrenoMetal/bridge/'):
        return actual['adrenometal']['bridge/'+rel[len('drivers/AdrenoMetal/bridge/'):]].read_bytes()
    raise ValueError(rel)


def run_builds(stage,sequences,rust_files,turnip_files,metal_files):
    results={}
    for name,files in (('translator',rust_files),('turnip',turnip_files),('metal',metal_files)):
        root=stage/name
        write_tree(root,files)
        apply_entries(root,sequences[name])
        if name=='metal':
            collected={str(path.relative_to(root)):sha(path) for path in sorted(root.rglob('*'))
                       if path.is_file() and path.suffix in ('.mm','.h')}
            if set(collected)!=set(metal_files):raise ValueError('Metal 还原文件集合不一致')
            results[name]=collected
        else:
            results[name]=collect_hashes(root,union_targets(sequences[name]))
    return results


def prune_old(old_lock,current):
    if not old_lock:return
    stale=set()
    for component in ('translator','adrenometal'):
        stale.update(entry['path'] for entry in old_lock['sources'][component].get('patches',[]))
    stale.update(entry['snapshot'] for entry in old_lock.get('external',[]))
    for rel in sorted(stale-set(current)):
        path=ROOT/rel
        if path.is_file() and path.resolve().is_relative_to(PATCHES.resolve()):path.unlink()


def capture(image='gfx-upstream01'):
    report,prior=load_evidence(image)
    receipt=report['receipt']
    actual=graphics.build_sources(receipt['inputs'])
    old_lock=read_json(LOCK) if LOCK.is_file() else None
    refs={'translator':prior['inputs']['steelbrain'],'adrenometal':prior['inputs']['frontend']}
    archives={name:BASE/(refs[name]['reference']+'.tar.gz') for name in refs}
    for archive in archives.values():
        if not archive.is_file():raise ValueError('归档缺失 '+str(archive))
    lock=dict(version=1,image=dict(tag=image,sha256=report['sha256'],**report['metadata']))
    manifest=read_json(ROOT/lock['image']['manifest']['path'])
    lock['image']['image']=str((ROOT/'.local/images'/image/manifest['image']).relative_to(ROOT))
    contents={}
    lock['sources']={}
    for name in ('translator','adrenometal'):
        source=dict(repository=refs[name]['repository'],commit=refs[name]['reference'],kind='archive')
        contents.update(capture_component(name,source,archives[name],actual[name]))
        lock['sources'][name]=source
    if old_lock:
        for name in ('translator','adrenometal'):
            if old_lock['sources'][name]['archive_sha256']!=lock['sources'][name]['archive_sha256']:
                raise ValueError('归档摘要发生变化 '+name)
    external,external_contents,external_bytes=external_entries(actual['external'])
    contents.update(external_contents)
    order=canonical_order(report)
    sequences=build_entries(order)
    profile=read_json(graphics.turnip.profile)['mesa']
    mesa_patches=union_targets(sequences['turnip'])
    mesa_hashes,mesa_files=scan_archive(graphics.turnip.archive,mesa_patches,keep=mesa_patches)
    rust_files={rel:source_bytes_from_actual(actual,rel) for rel in union_targets(sequences['translator'])}
    metal_files={rel:actual['adrenometal'][rel].read_bytes() for rel in receipt['sources']}
    AUDIT.mkdir(parents=True,exist_ok=True)
    with graphics.disk_reservation(64) as disk:
        with tempfile.TemporaryDirectory(dir=AUDIT) as folder:
            results=run_builds(Path(folder),sequences,rust_files,mesa_files,metal_files)
        if results['metal']!=receipt['sources']:raise ValueError('Metal 补丁重建结果与镜像收据不一致')
        for rel,content in contents.items():
            target=ROOT/rel
            if not target.resolve().is_relative_to(ROOT.resolve()):raise ValueError(rel)
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(content)
        lock['sources']['mesa']=dict(repository=profile['repository'],commit=profile['commit'],tree=profile['tree'],
            archive=str(graphics.turnip.archive.relative_to(ROOT)),archive_sha256=sha(graphics.turnip.archive),
            patches=sequences['turnip'],result_sha256=results['turnip'])
        lock['sources']['translator']['build_patches']=sequences['translator']
        lock['sources']['translator']['build_result_sha256']=results['translator']
        lock['sources']['adrenometal']['external_overrides']={
            'NativeBridgeMetalFrontend.mm':str(graphics.metal.frontend.relative_to(ROOT)),
            'NativeAdrenoMetalPlugin.mm':str(graphics.metal.plugin.relative_to(ROOT))}
        lock['external']=external
        lock['build']=dict(sequences=sequences,metal_sources=receipt['sources'],
                           metal_source_sha256=report['gpu']['metal_source_sha256'],
                           receipt_inputs=receipt['inputs'])
        prune_old(old_lock,set(contents))
        save_json(LOCK,lock)
    result=verify(True,64)
    print('capture',image,result['summary']['translator']['selected'],result['summary']['adrenometal']['selected'],
          result['summary']['build_patches'],len(external),external_bytes)
    return result


def verify_component(name,entry,actual_paths,sequences,metal_keys):
    expected=entry['files']
    if set(actual_paths)!=set(expected):raise ValueError('当前输入集合不符 '+name)
    for rel,path in actual_paths.items():
        if not path.is_file() or sha(path)!=expected[rel]:raise ValueError('当前输入摘要不符 '+str(path))
    archive=ROOT/entry['archive']
    if not archive.is_file() or sha(archive)!=entry['archive_sha256']:raise ValueError('归档摘要不符 '+name)
    local={patch['target']:patch for patch in entry['patches']}
    if len(local)!=len(entry['patches']):raise ValueError('本地补丁目标重复 '+name)
    extra=set()
    if name=='translator':
        for target in union_targets(sequences['translator']):
            if target.startswith('translator/'):extra.add(target[len('translator/'):])
    else:
        for target in union_targets(sequences['translator']):
            if target.startswith('drivers/AdrenoMetal/bridge/'):
                extra.add('bridge/'+target[len('drivers/AdrenoMetal/bridge/'):])
        extra.update(metal_keys)
    upstream,kept=scan_archive(archive,expected,expected=expected,keep=set(local)|extra)
    identical=0
    for rel in expected:
        if rel in upstream:
            if rel in local:
                if local[rel]['status']=='added' or upstream[rel]!=local[rel]['before_sha256']:raise ValueError(rel)
            else:
                if upstream[rel]!=expected[rel]:raise ValueError(rel)
                identical+=1
        elif rel not in local or local[rel]['status']!='added':raise ValueError('归档缺少文件 '+rel)
    for patch in entry['patches']:
        path=ROOT/patch['path']
        if not path.is_file() or sha(path)!=patch['sha256']:raise ValueError(patch['path'])
        if patch['after_sha256']!=expected[patch['target']]:raise ValueError(patch['path'])
    return kept,dict(selected=len(expected),archive_identical=identical,
                     local_modified=sum(p['status']=='modified' for p in entry['patches']),
                     local_added=sum(p['status']=='added' for p in entry['patches']),
                     local_patches=len(entry['patches']))


def verify(write_reports=True,peak_mib=64):
    lock=read_json(LOCK)
    image=lock['image']['tag']
    report,prior=load_evidence(image)
    expected_image={key:report['metadata'][key]['sha256'] for key in ('manifest','receipt','gpu_build')}
    for key,digest in expected_image.items():
        if lock['image'][key]['sha256']!=digest:raise ValueError('镜像记录变化 '+key)
    if lock['image']['sha256']!=report['sha256']:raise ValueError('镜像摘要变化')
    if lock['build']['metal_sources']!=report['sources'] or lock['build']['receipt_inputs']!=report['inputs']:
        raise ValueError('镜像输入记录变化')
    if lock['build']['metal_source_sha256']!=report['gpu']['metal_source_sha256']:raise ValueError('Metal source hash')
    actual=graphics.build_sources(report['receipt']['inputs'])
    order=canonical_order(report)
    sequences=build_entries(order)
    if sequences!=lock['build']['sequences']:raise ValueError('实际补丁顺序与锁定记录不一致')
    kept_by_component={}
    for name in ('translator','adrenometal'):
        kept,stats=verify_component(name,lock['sources'][name],actual[name],sequences,set(lock['build']['metal_sources']))
        kept_by_component[name]=kept
        lock['sources'][name]['_stats']=stats
    expected_external={entry['logical']:entry for entry in lock['external']}
    if set(expected_external)!=set(actual['external']):raise ValueError('外置输入集合不符')
    for logical,entry in expected_external.items():
        path=actual['external'][logical]
        snapshot=ROOT/entry['snapshot']
        if str(path.relative_to(ROOT))!=entry['source'] or sha(path)!=entry['sha256']:raise ValueError('外置输入 '+logical)
        if not snapshot.is_file() or sha(snapshot)!=entry['sha256']:raise ValueError('外置快照 '+logical)
    mesa=lock['sources']['mesa']
    if mesa['patches']!=sequences['turnip']:raise ValueError('Turnip 补丁记录不一致')
    if sha(graphics.turnip.archive)!=mesa['archive_sha256']:raise ValueError('Mesa 归档摘要变化')
    mesa_touched=union_targets(sequences['turnip'])
    mesa_hashes,mesa_files=scan_archive(graphics.turnip.archive,mesa_touched,keep=mesa_touched)
    AUDIT.mkdir(parents=True,exist_ok=True)
    with graphics.disk_reservation(peak_mib) as disk:
        with tempfile.TemporaryDirectory(dir=AUDIT) as folder:
            stage=Path(folder)
            local_stages={}
            for name in ('translator','adrenometal'):
                entry=lock['sources'][name]
                local=entry['patches']
                baseline={patch['target']:kept_by_component[name][patch['target']]
                          for patch in local if patch['target'] in kept_by_component[name]}
                root=stage/(name+'_local')
                write_tree(root,baseline)
                apply_entries(root,local)
                for patch in local:
                    if sha(root/patch['target'])!=entry['files'][patch['target']]:raise ValueError('本地还原不符 '+patch['target'])
                local_stages[name]=root
            def restored(component,rel):
                path=local_stages[component]/rel
                if path.is_file():return path.read_bytes()
                if rel in kept_by_component[component]:return kept_by_component[component][rel]
                raise ValueError('无法还原 '+component+'/'+rel)
            rust_files={rel:(restored('translator',rel[len('translator/'):]) if rel.startswith('translator/')
                            else restored('adrenometal','bridge/'+rel[len('drivers/AdrenoMetal/bridge/'):]))
                        for rel in union_targets(sequences['translator'])}
            metal_files={rel:restored('adrenometal',rel) for rel in lock['build']['metal_sources']}
            results=run_builds(stage,sequences,rust_files,mesa_files,metal_files)
        disk_summary=dict(mode=disk['mode'],profile=disk['profile'],peak_mib=peak_mib,
                          status=disk['quotas']['mac']['status'],allowed=disk['quotas']['mac']['allowed'],
                          used=disk['quotas']['mac']['used'],limit=disk['quotas']['mac']['limit'],
                          free=disk['quotas']['mac']['free'])
    if results['metal']!=report['sources']:raise ValueError('Metal 重建补丁结果不符')
    if results['metal']!=lock['build']['metal_sources']:raise ValueError('Metal 锁定结果不符')
    if results['translator']!=lock['sources']['translator']['build_result_sha256']:raise ValueError('translator 构建结果不符')
    if results['turnip']!=lock['sources']['mesa']['result_sha256']:raise ValueError('turnip 构建结果不符')
    all_build={stage:[entry['path'] for entry in entries] for stage,entries in sequences.items()}
    external_bytes=sum(entry['bytes'] for entry in lock['external'])
    result=dict(
        lock=dict(path=str(LOCK.relative_to(ROOT)),sha256=sha(LOCK)),
        image=dict(tag=image,sha256=report['sha256'],metadata=report['metadata'],
                   prior_report=dict(path=str((BASE/(image+'.json')).relative_to(ROOT)),sha256=sha(BASE/(image+'.json')))),
        sources=dict(
            translator=dict(repository=lock['sources']['translator']['repository'],commit=lock['sources']['translator']['commit'],
                            archive=lock['sources']['translator']['archive'],archive_sha256=lock['sources']['translator']['archive_sha256'],
                            **lock['sources']['translator']['_stats']),
            adrenometal=dict(repository=lock['sources']['adrenometal']['repository'],commit=lock['sources']['adrenometal']['commit'],
                             archive=lock['sources']['adrenometal']['archive'],archive_sha256=lock['sources']['adrenometal']['archive_sha256'],
                             external_overrides=lock['sources']['adrenometal']['external_overrides'],
                             **lock['sources']['adrenometal']['_stats']),
            mesa=dict(repository=mesa['repository'],commit=mesa['commit'],tree=mesa['tree'],archive=mesa['archive'],
                      archive_sha256=mesa['archive_sha256'],patches=len(mesa['patches']),
                      archive_members=len(mesa_hashes),result_files=len(results['turnip']))),
        external=dict(count=len(lock['external']),bytes=external_bytes),
        build_patch_order=all_build,local_patch_order={name:[p['path'] for p in lock['sources'][name]['patches']]
                                                       for name in ('translator','adrenometal')},
        build_patch_results=dict(translator=len(results['translator']),turnip=len(results['turnip']),
                                 metal=len(results['metal']),metal_source_sha256=report['gpu']['metal_source_sha256']),
        disk=disk_summary,
        checks=dict(image_sha256=True,bundle=True,receipt_inputs=True,archive_stream=True,
                    local_restore=True,build_sequence=True,metal_receipt=True,external_snapshot=True),
        summary=dict(translator=lock['sources']['translator']['_stats'],adrenometal=lock['sources']['adrenometal']['_stats'],
                     build_patches=sum(len(value) for value in all_build.values()),
                     local_patches=sum(len(lock['sources'][name]['patches']) for name in ('translator','adrenometal')),
                     external=len(lock['external']),external_bytes=external_bytes,disk_peak_mib=peak_mib))
    if write_reports:write_evidence(result,lock)
    return result


def write_evidence(result,lock):
    AUDIT.mkdir(parents=True,exist_ok=True)
    SPRINT.mkdir(parents=True,exist_ok=True)
    save_json(AUDIT/'verification.json',result)
    patch_order=dict(local=result['local_patch_order'],build=result['build_patch_order'])
    save_json(SPRINT/'patch-order.json',patch_order)
    manifest=dict(image=result['image'],sources=result['sources'],external=result['external'],
                  build_patch_order=result['build_patch_order'],local_patch_order=result['local_patch_order'],
                  build_patch_results=result['build_patch_results'],disk=result['disk'],checks=result['checks'],
                  lock=result['lock'],tools=dict(sources=sha(Path(__file__)),graphics=sha(CONFIG/'graphics.py')))
    save_json(SPRINT/'manifest.json',manifest)
    tr=result['sources']['translator']
    am=result['sources']['adrenometal']
    mesa=result['sources']['mesa']
    lines=[
        '# 图形上游输入审计','',
        f'目标镜像 `{result["image"]["tag"]}`，SHA-256 `{result["image"]["sha256"]}`。',
        f'锁文件 `{result["lock"]["path"]}`，SHA-256 `{result["lock"]["sha256"]}`。','',
        '## 验证结果','',
        f'- `translator`：归档 `{tr["archive"]}`，`{tr["archive_sha256"]}`。共 {tr["selected"]} 个输入，与归档一致 {tr["archive_identical"]} 个，修改 {tr["local_modified"]} 个，新增 {tr["local_added"]} 个，按记录顺序应用 {tr["local_patches"]} 个本地差异补丁，再应用 {len(result["build_patch_order"]["translator"])} 个构建补丁。',
        f'- `adrenometal`：归档 `{am["archive"]}`，`{am["archive_sha256"]}`。共 {am["selected"]} 个输入，与归档一致 {am["archive_identical"]} 个，修改 {am["local_modified"]} 个，新增 {am["local_added"]} 个。外置 frontend 为 `{am["external_overrides"]["NativeBridgeMetalFrontend.mm"]}`，外置 plugin 为 `{am["external_overrides"]["NativeAdrenoMetalPlugin.mm"]}`。',
        f'- `mesa`：基线 `{mesa["commit"]}`，归档 `{mesa["archive_sha256"]}`。仅提取 {mesa["patches"]} 个补丁涉及的文件，并按实际顺序应用。',
        f'- 外置输入快照 {result["external"]["count"]} 个，共 {result["external"]["bytes"]} 字节，保存在 `scripts/upstream/patches/external/`。',
        f'- 构建补丁共 {result["summary"]["build_patches"]} 个，实际顺序见 `patch-order.json` 与 `graphics.lock.json`。Metal {result["build_patch_results"]["metal"]} 个源文件重建后与镜像收据一致。',
        f'- 稀疏还原验证期间持有 `scripts/elish_disk.py` 独占锁并执行 `--dry-run --peak-mib {result["disk"]["peak_mib"]}`，预检允许，当前用量 {result["disk"]["used"]} 字节。',
        '',
        '## 主代理接入','',
        '- 校验当前缓存与上游输入：`python3 -B scripts/upstream/sources.py verify`。',
        '- 校验镜像与构建收据：`python3 -B scripts/upstream/graphics.py gfx-upstream01`。',
        '- 从归档还原输入并应用本地差异：`python3 -B scripts/upstream/sources.py restore --component translator --destination <目录>`，组件可选 `translator`、`adrenometal`、`external`、`all`。',
        '- 按记录顺序应用构建补丁：`python3 -B scripts/upstream/sources.py apply --sequence turnip --root <Mesa源码目录>`。`turnip` 的根目录是 Mesa 源码根目录，`metal` 的根目录是还原出的 `adrenometal` 目录，`translator` 的根目录需同时包含 `translator/` 与 `drivers/AdrenoMetal/bridge/`。',
        '- 真机构建继续沿用 `drivers/AdrenoMetal/bridge/build-display.py` 的磁盘锁与预检；本次未编译、未启动真机、未修改共享构建脚本。',
        '',
        '## 证据','',
        '- `.local/upstream/source-audit/verification.json`',
        '- `.local/upstream/source-audit/gfx-upstream01.graphics.json`',
        '- `sprints/20261215/upstream-inputs/manifest.json`',
        '- `sprints/20261215/upstream-inputs/patch-order.json`',
    ]
    (SPRINT/'REPORT.md').write_text('\n'.join(lines)+'\n')


def restore(component,destination,peak_mib=192):
    lock=read_json(LOCK)
    dest=destination.resolve()
    if not dest.is_relative_to(ROOT) or dest==ROOT:raise ValueError('还原目录必须位于仓库内')
    if dest.exists() and any(dest.iterdir()):raise ValueError('还原目录非空')
    components=['translator','adrenometal','external'] if component=='all' else [component]
    with graphics.disk_reservation(peak_mib) as disk:
        dest.mkdir(parents=True,exist_ok=True)
        for name in components:
            if name=='external':
                files={entry['logical']:(ROOT/entry['snapshot']).read_bytes() for entry in lock['external']}
                write_tree(dest/'external',files)
                for entry in lock['external']:
                    if sha(dest/'external'/entry['logical'])!=entry['sha256']:raise ValueError(entry['logical'])
                continue
            entry=lock['sources'][name]
            root=dest/name
            archive=ROOT/entry['archive']
            if sha(archive)!=entry['archive_sha256']:raise ValueError('归档摘要不符 '+name)
            written=extract_archive(archive,set(entry['files']),root)
            if written-set(entry['files']):raise ValueError('归档还原集合不符 '+name)
            apply_entries(root,entry['patches'])
            for rel,digest in entry['files'].items():
                if not (root/rel).is_file() or sha(root/rel)!=digest:raise ValueError('还原摘要不符 '+rel)
    print(component,dest,peak_mib,disk['quotas']['mac']['allowed'])
    return dest


def apply_sequence(sequence,root,peak_mib=64):
    lock=read_json(LOCK)
    entries=lock['build']['sequences'][sequence]
    root=root.resolve()
    if not root.is_dir() or not root.is_relative_to(ROOT):raise ValueError('目标目录无效')
    with graphics.disk_reservation(peak_mib) as disk:
        outcomes=apply_entries(root,entries)
    print(sequence,len(outcomes),disk['quotas']['mac']['allowed'])
    return outcomes


def main():
    parser=argparse.ArgumentParser(allow_abbrev=False)
    sub=parser.add_subparsers(dest='command',required=True)
    capture_parser=sub.add_parser('capture',allow_abbrev=False)
    capture_parser.add_argument('--image',default='gfx-upstream01')
    verify_parser=sub.add_parser('verify',allow_abbrev=False)
    verify_parser.add_argument('--peak-mib',type=int,default=64)
    restore_parser=sub.add_parser('restore',allow_abbrev=False)
    restore_parser.add_argument('--component',choices=('all','translator','adrenometal','external'),default='all')
    restore_parser.add_argument('--destination',type=Path,required=True)
    restore_parser.add_argument('--peak-mib',type=int,default=192)
    apply_parser=sub.add_parser('apply',allow_abbrev=False)
    apply_parser.add_argument('--sequence',choices=('translator','turnip','metal'),required=True)
    apply_parser.add_argument('--root',type=Path,required=True)
    apply_parser.add_argument('--peak-mib',type=int,default=64)
    args=parser.parse_args()
    if args.command=='capture':capture(args.image)
    elif args.command=='restore':restore(args.component,args.destination,args.peak_mib)
    elif args.command=='apply':apply_sequence(args.sequence,args.root,args.peak_mib)
    else:
        result=verify(True,args.peak_mib)
        print(json.dumps(result['summary'],ensure_ascii=False,sort_keys=True))


if __name__=='__main__':
    main()
