import os,json,subprocess,shutil,hashlib,tempfile
from pathlib import Path
root=Path.cwd()
output=Path(tempfile.mkdtemp(dir=root,prefix='evidence-'))
print('evidence',output,flush=True)
base=root.parent/'elish-metal-eca43ba46477c8f7'
meta=json.loads(Path('meta.json').read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
for p,h in meta['overlay'].items():
    if sha(p)!=h:raise ValueError(p)
assert sha(base/'build.json')=='8b7d2b4703cf118714599f3903749120b0f042c0f68121d20e65c905f0433288'
cache=root.parent/'elish-replay-cache'
cache.mkdir(exist_ok=True)
assert cache.resolve()==cache
with tempfile.TemporaryDirectory(dir=root) as tmp:
    work=Path(tmp)
    src=work/'translator'
    shutil.copytree(base/'translator',src)
    shutil.copytree(root/'delta/translator',src,dirs_exist_ok=True)
    for name,expected in meta['paths'].items():
        if name.startswith('translator/') and sha(work/name)!=expected:raise ValueError(name)
    env=dict(os.environ,TMPDIR=tmp,TEMP=tmp,TMP=tmp,CARGO_TARGET_DIR=str(cache),CARGO_INCREMENTAL='0',CARGO_PROFILE_DEV_DEBUG='0',
        MESA_SHADER_CACHE_DIR=str(work/'driver-cache'),XDG_CACHE_HOME=str(work/'cache'),XDG_RUNTIME_DIR=tmp,
        VK_DRIVER_FILES='/usr/share/vulkan/icd.d/lvp_icd.json',METAL2VULKAN_LLVM_AS='/usr/bin/llvm-as-20')
    f=work/meta['graphics']
    after=f.read_text()
    before=Path('before.rs').read_text()
    assert after!=before
    replay,=src.glob('crates/*-conformance/src/replay.rs')
    env['CARGO_MANIFEST_DIR']=str(replay.parents[1])
    basecode=replay.read_text()
    mark='    let ours = sites.finish();'
    assert basecode.count(mark)==1
    replay.write_text(basecode.replace(mark,mark+'''
    fn record_bytes(n:&crate::transcript::Node, seq:&mut u64, name:&str) {
        use sha2::{Digest, Sha256};
        if let crate::transcript::Value::Bytes(bytes)=&n.observed.value {
            let sha:String=Sha256::digest(bytes).iter().map(|b|format!("{b:02x}")).collect();
            eprintln!("site-bytes {name} {} {} {sha}",*seq,bytes.len());
            *seq+=1;
        }
        for c in &n.children {record_bytes(c,seq,name);}
    }
    record_bytes(&ours.root,&mut 0,name);
    '''))
    corpus=[]
    images={}
    if meta['covered']:
        inline=f.parents[1]/'render/inline_first.rs'
        marker='            self.kept_attachments = None;\n            for color in self.layout.colors.iter_mut().flatten() {'
        txt=inline.read_text()
        assert txt.count(marker)==1
        inline.write_text(txt.replace(marker,'            eprintln!("inline-clear {:?}", area);\n'+marker))
    for title,content in [('before',before),('after',after)]:
        for item in ('encoder.rs','tracker.rs'):
            stale=f.parents[1]/item
            candidate=root/'delta'/stale.relative_to(work)
            shutil.copyfile(candidate if title=='after' else root/item,stale)
        text='''        eprintln!("raster-check pass={} reads={} ordered={} flags={}", key.pass.fetch_inputs, graphics.input_attachments.len(), graphics.rasterization_order_attachment_access, blend_flags.as_raw());
'''
        assert content.count('        Ok(GraphicsContent {')==1
        f.write_text(content.replace('        Ok(GraphicsContent {',text+'        Ok(GraphicsContent {'))
        cmd=['cargo','+1.100.0','build','--frozen','--bin','conformance','-p',f.parents[2].name.replace('-runtime','-conformance')]
        with (output/(title+'.build')).open('wb') as log:
            result=subprocess.run(cmd,cwd=src,env=env,stdout=log,stderr=subprocess.STDOUT)
        if result.returncode:
            print((output/(title+'.build')).read_text()[-2700:])
            raise SystemExit(result.returncode)
        binary=cache/'debug/conformance'
        policies=['exact','default','exact-repeat','default-repeat']
        if title=='after':
            policies.extend(['system','system-default'])
            if meta['covered']:policies.extend(['inline','inline-default','inline-repeat','inline-default-repeat'])
        for policy in policies:
            env.pop('ELISH_INLINE_COLOR',None)
            if policy.startswith('inline'):env['ELISH_INLINE_COLOR']='1'
            env.pop('ELISH_PIPELINE_FETCH',None)
            if title=='after' and not policy.startswith('system'):env['ELISH_PIPELINE_FETCH']='1'
            cmd=[binary,'replay','--cpu']+(['--default-policy'] if 'default' in policy else [])+meta['cases']
            result=subprocess.run(cmd,env=env,cwd=src,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            (output/(title+'-'+policy+'.stdout')).write_bytes(result.stdout)
            (output/(title+'-'+policy+'.stderr')).write_bytes(result.stderr)
            print(title,policy,sha(binary),result.returncode,len(result.stdout),len(result.stderr),flush=True)
            readings=sorted(line for line in result.stderr.decode().splitlines() if line.startswith('site-bytes '))
            opens=[line for line in result.stderr.decode().splitlines() if line.startswith('inline-clear ')]
            print('inline',len(opens),opens[:4],flush=True)
            if bool(opens)!=policy.startswith('inline'):raise ValueError('未覆盖目标颜色附件路径')
            flags=[line for line in result.stderr.decode().splitlines() if line.startswith('raster-check ')]
            print('buffers',len(readings),sum(int(v.split()[3]) for v in readings),'flag counts',{v:flags.count(v) for v in set(flags)})
            old_flags=int('ELISH_PIPELINE_FETCH' not in env)
            expected={'raster-check pass=true reads=0 ordered=false flags='+str(old_flags):140,
                      'raster-check pass=true reads=1 ordered=true flags=1':8}
            if {v:flags.count(v) for v in set(flags)}!=expected:raise ValueError('rasterization order')
            if len(readings)!=129 or sum(int(v.split()[3]) for v in readings)!=800524:raise ValueError('readback')
            images[title+'-'+policy]=readings
            print(result.stdout[:130].decode(),result.stdout[-335:].decode())
            corpus.append(result.returncode)
    (output/'images.json').write_text(json.dumps(images,sort_keys=True))
    for mode in ('exact','default'):
        saved=images['before-'+mode]
        if not all(saved==rows for rows in images.values()):raise ValueError('readback differences')
        print('identical',mode,len(saved),hashlib.sha256(json.dumps(saved).encode()).hexdigest())
    if any(corpus):raise SystemExit(1)
