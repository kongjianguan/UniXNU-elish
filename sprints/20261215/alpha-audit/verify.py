import hashlib
import json
import os
import runpy
import subprocess
from pathlib import Path

root=Path(__file__).resolve().parents[3]
here=Path(__file__).resolve().parent
work=here/'work'
os.chdir(root)

frontend='NativeBridgeMetalFrontend.mm'
audit=root/'drivers/AdrenoMetal/bridge/metal-alpha-audit.patch'
base_hash='da5463345ee19c82a698b3a570e128c1c2921321c9412b4b0af802dedb7864d8'
final_hash='dc01b7cfe0a916010dd18e4ef8f4127d1684274eb739ee8c007307ec2c86a0ff'
audit_hash='dc1ba58056e9bf023a4b159efecdd582d09220d667b59d7c5d10e59ef2ad198a'
forbidden={
 'drivers/AdrenoMetal/bridge/metal-layer-light.patch':'34a878e689dc9dec38554ecf6f475c943a1d72818ccd04e98e85af2dc0850671',
 'drivers/AdrenoMetal/bridge/metal-encoding.patch':'94970183f33e10fce87e9a17543dd1ac76d6e09bbbaea83aed502dccb000a066',
 'drivers/AdrenoMetal/bridge/metal-display-pass.patch':'39d7499fc0454ab4ce697875e86ee10a26e5e3e3118fe4632c12c195a23442a5',
 'drivers/AdrenoMetal/bridge/build-display.py':'70af27f5c24469d461a6fc75c8297069353cf9dd73dad0b69fd30c2ecdfbaffe',
}


def digest_bytes(data):
 return hashlib.sha256(data).hexdigest()


def digest_path(path):
 return digest_bytes(path.read_bytes())


source=runpy.run_path(str(root/'.local/gfx-work/p2-display/source.py'))
encoding=(root/'drivers/AdrenoMetal/bridge/metal-encoding.patch').read_text()
baseline=source['apply'](frontend,source['original'],[encoding])
assert digest_bytes(baseline.encode())==base_hash
assert baseline==(work/'base.mm').read_text()

audit_text=audit.read_text()
assert digest_path(audit)==audit_hash
final=source['apply'](frontend,baseline,[audit_text])
assert digest_bytes(final.encode())==final_hash
assert final==(work/frontend).read_text()

dry=subprocess.run(['patch','--dry-run','-p1','-F0','-i',str(audit),str(work/'base.mm')],
                   cwd=root,text=True,capture_output=True,check=True)
headers=[line for line in audit_text.splitlines() if line.startswith(('--- ','+++ '))]
assert headers==['--- a/NativeBridgeMetalFrontend.mm','+++ b/NativeBridgeMetalFrontend.mm']

assert final.count('alphaInvalidate')>=10
assert final.count('alphaShare')>=4
assert final.count('alphaRecord')==3
assert final.count('alphaSnapshot')==3
assert final.count('alphaUnchanged')==4
assert 'const uint32_t n=gAlphaEligible.fetch_add(1);' in final
assert 'if(![alpha alphaUnchanged:generation sample:&before]){++gAlphaSkipped;return;}' in final
assert '@"full":@YES' in final
assert '@"encoded":@(blit!=nil)' in final
assert '![read[@"encoded"] boolValue]' in final
assert '_descriptor.is_drawable || _descriptor.framebuffer_only' in final
assert 'w!=alpha.width || h!=alpha.height' in final
assert 'if(before.hash==after.hash && before.digest==after.digest)++gAlphaEqual;' in final
assert 'static constexpr uint64_t kAlphaReadLimit=1ull<<20;' in final
assert 'if(phase==6)snprintf(line,sizeof line,"ac %u %u %u %u %u"' in final

for relative,expected in forbidden.items():
 path=root/relative
 assert digest_path(path)==expected
 status=subprocess.run(['git','status','--porcelain','--',relative],cwd=root,text=True,capture_output=True,check=True)
 assert status.stdout==''

for path in [audit,Path(__file__),here/'REPORT.md']:
 for number,line in enumerate(path.read_text().splitlines(),1):
  body=line[1:] if path==audit and line[:1] in (' ','+','-') else line
  assert not body.endswith((' ','\t')),f'{path}:{number}'
  assert '\t' not in line,f'{path}:{number}'

inventory={
 'patch':{'path':str(audit.relative_to(root)),'sha256':audit_hash},
 'base':{'sha256':base_hash,'description':'drawable-store + frame-profile + metal-turn-plane + metal-game-metrics + metal-app-frames + metal-layer-light + metal-display-pass + metal-encoding'},
 'final':{'sha256':final_hash,'work_copy_sha256':digest_path(work/frontend)},
 'dry_run':{'command':'patch --dry-run -p1 -F0 -i drivers/AdrenoMetal/bridge/metal-alpha-audit.patch sprints/20261215/alpha-audit/work/base.mm',
            'returncode':dry.returncode,'stdout':dry.stdout.strip()},
 'patch_targets':headers,
 'forbidden_files':forbidden,
 'anchors':{
  'alphaInvalidate':final.count('alphaInvalidate'),
  'alphaShare':final.count('alphaShare'),
  'alphaRecord':final.count('alphaRecord'),
  'alphaSnapshot':final.count('alphaSnapshot'),
  'alphaUnchanged':final.count('alphaUnchanged'),
  'gAlphaSkipped':final.count('gAlphaSkipped'),
  'kAlphaReadLimit':final.count('kAlphaReadLimit'),
 },
 'limits':['no compile','no device run','no new A8 runtime observation'],
}
(here/'verification.json').write_text(json.dumps(inventory,indent=2,ensure_ascii=False)+'\n')
print(json.dumps(inventory,indent=2,ensure_ascii=False))
