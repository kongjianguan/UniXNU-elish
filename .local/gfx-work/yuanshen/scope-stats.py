from pathlib import Path
import json,re,sys,subprocess,uuid
from collections import Counter
root=Path('.local/gfx-hil')/sys.argv[1]
data=root/sys.argv[2]
log=subprocess.check_output(['/usr/bin/log','raw-dump','--no-pager','--timesync',data/'timesync'],text=True)
boot=log.rsplit('== boot',1)[1]
uid=str(uuid.UUID(re.search(r'uuid:\s+(\S+)',boot)[1])).replace('-','').upper()
rows=[json.loads(line) for line in (root/'door-samples.jsonl').read_bytes().splitlines()]
pid=rows[0]['pid']
tool=Path('.local/gfx-work/weather-trace/target/debug/bangdream-trace')
files=sorted(data.glob('*/*.tracev3'))
print(uid,pid,len(files))
if not files:raise ValueError(data)
graphics=re.compile(r'ElishLaunch|^pixels |^render seq=|^attachment cb=|^detail |^frames seq=|^pacing time=|^surface target=|^api native-metal|^sample ms=|^start$|^proc=Yuanshen|CreateGpuProgram Is Not Supported')
private=re.compile(r'(?i)password|auth|deviceid|account|session|cookie|token|email|https?://|user.?id|phone|@')
seen=Counter()
found=[]
with subprocess.Popen([tool,uid,str(pid),*files],text=True,stdout=subprocess.PIPE) as proc:
    for line in proc.stdout:
        item=json.loads(line)
        seen[item['pid']]+=1
        for part in item['public']:
            if not graphics.search(part) or private.search(part):continue
            text=re.sub(r'(/private)?/var/\S+|[a-fA-F0-9-]{25,}','[本机路径]',part[:1250])
            found.append(dict(ticks=item['ticks'],pid=item['pid'],pc=item['pc'],detail=text))
    if proc.wait():raise RuntimeError('统一日志解码失败')
print('events',seen,'graphics',len(found))
found.sort(key=lambda r:r['ticks'])
(data/'profile.json').write_text(json.dumps(found,indent=2,ensure_ascii=False)+'\n')
for row in found:print(row['ticks'],row['detail'][:310].splitlines()[0])
