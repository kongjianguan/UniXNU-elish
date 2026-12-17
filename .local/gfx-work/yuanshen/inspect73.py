import hashlib,json,plistlib,re,runpy,zipfile
from pathlib import Path
base=Path(__file__).resolve().parent
ipa,=(Path.home()/'Downloads/yuanshen_7.3.0.ipa').glob('*.ipa')
before=ipa.stat()
with zipfile.ZipFile(ipa) as z:
    member,=[n for n in z.namelist() if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist',n)]
    info=plistlib.loads(z.read(member))
    fields={k:info[k] for k in ['CFBundleIdentifier','CFBundleExecutable','CFBundleVersion','CFBundleShortVersionString','CFBundlePackageType','MinimumOSVersion']}
    prev=json.loads(Path('.local/gfx-hil/door11/app.json').read_bytes())
    if (fields['CFBundleIdentifier'],fields['CFBundleExecutable'],fields['CFBundleShortVersionString'],fields['CFBundlePackageType'])!=(prev['identifier'],prev['executable'],'7.3.0','APPL'):raise ValueError('应用身份')
    if len(z.namelist())!=len(set(z.namelist())) or any(i.flag_bits&1 or '..' in Path(i.filename).parts or Path(i.filename).is_absolute() for i in z.infolist()):raise ValueError('包条目')
    print(fields,len(z.infolist()),flush=True)
    p=runpy.run_path(str(base/'app-profile.py'))
    exe=z.read(member.removesuffix('Info.plist')+fields['CFBundleExecutable'])
    profile=p['profile'](exe)
    _,slots=p['pack']['executable_signature'](exe)
    profile['codeDirectories']={str(k):hashlib.sha256(v).hexdigest() for k,v in slots.items() if k==0 or 4096<=k<4102}
    print(profile,flush=True)
    del exe
    with ipa.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    if z.testzip() is not None:raise ValueError('CRC')
    data=dict(bundle=fields,sha256=digest,profile=profile,entries=len(z.infolist()),size=before.st_size,unpacked=sum(i.file_size for i in z.infolist()),plist=hashlib.sha256(z.read(member)).hexdigest(),mtime_ns=before.st_mtime_ns)
if before.st_mtime_ns!=ipa.stat().st_mtime_ns:raise RuntimeError('文件变化')
(base/'inspection73.json').write_text(json.dumps(data,indent=2)+'\n')
print(digest,data['unpacked'],'CRC OK')
