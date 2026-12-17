import argparse
import hashlib
import json
from pathlib import Path
import runpy


identifier='org.blu-sharky.adrenoprobed'
service='bin/adrenoprobed'
directory=Path(__file__).resolve().parent


def stage(output):
    root=directory.parents[1]
    build=runpy.run_path(str(root/'tools/adrenoprobed/build.py'))['build']
    signature=runpy.run_path(str(root/'scripts/elish-hotupdate/common.py'))['codesign_details']
    receipt=build(output,directory/'patches/elish-fairplay-client.patch',
                  (b'[elish-fairplay] client=',b'com_apple_driver_FairPlayIOKit',b'AvpFairPlayDriver'))
    signed=signature(output/'adrenoprobed',False)
    if signed['identifier']!=identifier:
        raise ValueError('adrenoprobed 签名标识不匹配')
    receipt.update(signed)
    (output/'build.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')


def pack(work):
    payload=runpy.run_path(str(directory/'pack-appsync.py'))
    receipt=json.loads((directory/'build.json').read_text())
    binary=(directory/'adrenoprobed').read_bytes()
    if receipt['identifier']!=identifier or hashlib.sha256(binary).hexdigest()!=receipt['sha256']:
        raise ValueError('adrenoprobed 构建记录不匹配')
    fat=work/'payload.fat'
    prefix='/EFI/UniXNU/Payloads/kernel.macho.'
    addon=payload['mcopy_read'](fat,prefix+'gpuaddon',work/'base.gpuaddon')
    trust=payload['mcopy_read'](fat,prefix+'trustcache',work/'base.trustcache')
    entries=payload['parse_addon'](addon)
    index,=[i for i,item in enumerate(entries) if item['name']==service]
    original=entries[index]
    if original['mode']!=0o755 or original['sha256'] not in (receipt['original'],receipt['sha256']):
        raise ValueError('镜像内的 adrenoprobed 与构建来源不符')
    records=[item['raw'] for item in entries]
    records[index]=payload['addon_entry'](service,0o755,binary)
    updated=payload['encode_addon'](records)
    check=payload['parse_addon'](updated)
    if check[index]['body']!=binary or [item['raw'] for item in check]!=records:
        raise ValueError('adrenoprobed 封装校验失败')
    signed,previous,module,added=payload['build_trust'](trust,[receipt['cdhash']],identifier)
    if payload['parse_trust'](signed)!=previous+([module] if added else []):
        raise ValueError('镜像签名清单校验失败')
    for key,data in [('gpuaddon',updated),('trustcache',signed)]:
        path=work/key
        path.write_bytes(data)
        payload['mcopy_write'](fat,prefix+key,path)
        receipt[key+'_sha256']=hashlib.sha256(data).hexdigest()
    receipt['trust_module_sha256']=hashlib.sha256(module).hexdigest()
    (work/'fairplay-client.json').write_text(json.dumps(receipt,sort_keys=True)+'\n')
    print('  adrenoprobed sha256='+receipt['sha256']+' cdhash='+receipt['cdhash'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['stage','pack'])
    parser.add_argument('directory',type=Path)
    args=parser.parse_args()
    if args.action=='stage':
        stage(args.directory.resolve())
    else:
        pack(args.directory.resolve())
