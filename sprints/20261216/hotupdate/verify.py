import argparse
import ctypes
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'scripts/elish-hotupdate'))
import common

libc=ctypes.CDLL(None,use_errno=True)
parser=argparse.ArgumentParser()
parser.add_argument('--base',required=True,type=Path)
parser.add_argument('--package',required=True,type=Path)
args=parser.parse_args()
policy=common.load_policy()
component=common.component_policy(policy,'elish-performance-app')
package=args.package.resolve()
verified=common.verify_package(package,policy)
base=args.base.resolve()
if verified['component']!=component['id']:
    raise ValueError('更新包组件错误')
sources=common.artifact_source_rows(component,base)
base_size=sum(p.stat().st_size for p in sources.values())
manifest=json.loads((package/'manifest.json').read_bytes())
files={row['path']:row for row in manifest['files']}
peak=(2*base_size+sum(row['bytes'] for row in files.values())+1048575)//1048576+1
output=dict(platform='macOS',package=verified,phases=[])
def require(condition,reason):
    if not condition:
        raise ValueError(reason)

def native(function,left,right,flags):
    if function(bytes(left),bytes(right),flags):
        code=ctypes.get_errno()
        raise OSError(code,os.strerror(code),str(right))

def inspect(path,record,phase,attach=False):
    checked,digest=subprocess.check_output([binary,path,policy['owner_key']['public_key'],record if attach else '-',grants],text=True).split()
    raw=record.read_bytes()
    require(digest==common.sha256_bytes(raw),'授权凭据发生变化')
    data=plistlib.loads(raw)
    common.verify_signature_bytes(data['manifest'],data['signature'],policy)
    receipt=json.loads(data['manifest'])
    require(checked==receipt['code_objects'][0]['cdhash'],'CDHash 不一致')
    bundle=common.application_bundle_info(component,path,receipt['version'],receipt['build'])
    actual=common.artifact_source_rows(component,path)
    for row in receipt['files']:
        p=actual[row['path']]
        require(p.stat().st_size==row['bytes'] and common.sha256_file(p)==row['sha256'],'签名文件发生变化')
    require(common.codesign_details(path,True)['cdhash']==checked,'代码签名读回错误')
    output['phases'].append(dict(phase=phase,version=bundle['version'],build=bundle['build'],cdhash=checked,
                                 sha256=common.sha256_file(actual[bundle['executable_path']]),
                                 receipt_sha256=common.sha256_bytes(raw)))

with common.disk_reservation(peak),tempfile.TemporaryDirectory(dir=common.WORK_ROOT) as directory:
    work=Path(directory)
    os.environ['TMPDIR']=str(work)
    binary=work/'inspect'
    subprocess.run(['clang++','-std=c++17','-fobjc-arc','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations',
                    '-framework','Foundation','-framework','Security','-I',root/'scripts/elish-performance-app',
                    Path(__file__).with_name('inspect.mm'),'-o',binary],check=True)
    old=work/'factory.receipt'
    grants=work/'grants.plist'
    grants.write_bytes(subprocess.check_output(['codesign','-d','--entitlements','-','--xml',base]))
    old.write_bytes(common.factory_receipt(base,work,policy))
    new=work/'update.receipt'
    new.write_bytes(plistlib.dumps(dict(manifest=(package/'manifest.json').read_bytes(),
                                        signature=(package/'manifest.sig').read_bytes()),fmt=plistlib.FMT_BINARY))
    live,staged,backup=[work/name/base.name for name in ('live','staged','backup')]
    for path in (live,staged,backup):
        path.parent.mkdir()
    native(libc.clonefile,base,live,1)
    inspect(live,old,'installed',True)
    common._extract_and_verify_archive(package/'payload.tar.gz',staged.parent,files)
    inspect(staged,new,'prepared',True)
    original,candidate=output['phases']
    require(common.compare_versions(candidate['version'],original['version'])>0 and
            all(original[k]!=candidate[k] for k in ('cdhash','sha256')),'需要新版本签名应用')
    native(libc.clonefile,live,backup,1)
    inspect(backup,old,'backup')
    native(libc.renamex_np,live,staged,2)
    inspect(live,new,'exchanged')
    native(libc.renamex_np,live,backup,2)
    inspect(live,old,'restored')
    inspect(backup,new,'replaced')
    mismatch=subprocess.run([binary,backup,policy['owner_key']['public_key'],old,grants])
    require(mismatch.returncode==68,'错误版本的真实凭据未被拒绝')
    output['mismatched_receipt_rejected']=True
    require(all((row|dict(phase=expected['phase']))==expected for row,expected in
                zip(output['phases'][2:],[original,candidate,original,candidate],strict=True)),'交换内容错误')
print(json.dumps(output,ensure_ascii=False,indent=2))
