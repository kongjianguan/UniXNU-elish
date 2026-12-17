import json
import subprocess
import sys

import measure as m
from device import digest,read,require

def rows(folder,stage):
    event=read(folder/(stage+'-ready.json'))
    image=folder/event['file']
    require(digest(image)==event['sha256'],'窗口截图变化')
    raster=subprocess.check_output(['magick',image,'-alpha','off','-colorspace','gray','-depth','8','gray:-'])
    require(len(raster)==400*640,'图像尺寸变化')
    black={y:raster[y*400:(y+1)*400].count(0) for y in range(640)}
    return dict(file=event['file'],sha256=event['sha256'],total=sum(black.values()),
                interior=sum(black[y] for y in range(150,573)),affected={k:v for k,v in black.items() if v})

def report(name):
    folder,raw,result,out=m.session_inputs(name)
    require(result['problem']=='桌面就绪后观测窗口不足或原神已运行','缺少后台启动记录')
    pre=read(folder/'prewarm.json')
    require(digest(folder/pre['file'])==pre['sha256'] and pre['desktop_rmse']<.026,'前台桌面变化')
    require(not any((p:=m.game.fullmatch(line)) and int(p[1])==pre['pid'] for line in raw.splitlines()),'后台进程已经出帧')
    actual=m.formal(folder,'door-samples.jsonl',False,None,None,None)
    start,end=actual['start_us'],actual['end_us']
    cold=read(folder/'door-window.json')
    require(actual['pid']==cold['pid']!=pre['pid'],'未独立启动应用进程')
    data=m.analyze(folder,raw,cold,folder/'door-state/profile.json',[1])
    frame,=data['stages']
    require(frame['canvas']=='2560x1600' and frame['steps'][8]['samples']==[4],'画布或粒子设置变化')
    out.update(verdict='FAIL',prewarm=pre,diagnostic=actual,runs=[data],
               full_window=m.segment(raw,cold['pid'],start,end,idle_tail_us=actual['last_completion_to_end_us']),
               scene=m.scene(folder,cold,m.RUNS/'door73p/110.png'),
               direct=m.direct(read(folder/'door-state/profile.json'),cold['pid'],start,end),
               black_pixels={key:{kind:rows(where,kind) for kind in ('lock','desktop')}
                            for key,where in [('control',m.RUNS/'door73x'),('current',folder)]})
    require(out['full_window']['n']==actual['completions'],'诊断计数变化')
    return out

if __name__=='__main__':
    name,=sys.argv[1:]
    print(json.dumps(report(name),ensure_ascii=False,indent=2,allow_nan=False))
