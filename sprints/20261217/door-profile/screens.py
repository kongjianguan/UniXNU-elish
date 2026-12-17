import argparse
import json
from pathlib import Path
import sys
import time

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts/elish-hil'))
from device import RUNS,append,digest,live,read,require
from yuanshen import confirm

regions={
    'lock':[('wallpaper',(0,150,400,620),.008)],
    'desktop':[('icons',(0,212,400,639),.026)],
    'door':[('door',(150,256,250,384),.023),('menu',(24,580,214,618),.08),
            ('prompt',(8,265,56,371),.01),('scene',(0,0,400,640),.15)]
}

def pixels(path,sha):
    require(digest(path)==sha,'截图摘要变化')
    with Image.open(path) as image:
        require(image.size==(400,640) and image.mode=='RGB','截图几何或格式变化')
        return np.asarray(image,dtype=np.float32)

def references(stage,run):
    if stage=='door':
        for name in ('door73aq','door73ap','door73ao','door73ae','door73aa'):
            if run==name:continue
            folder=RUNS/name
            result=read(folder/'result.json')
            window=folder/'door-window.json'
            require(result['watchdog'] and result['returned'] and not result['faults']
                    and digest(window)==result['files'][window.name],'参考场次异常 '+name)
            record=read(window)
            require(record['duration_s']>=300 and len(record['samples'])==21,'参考场次窗口不完整')
            for row in record['samples']:
                file=row['file']
                require(Path(file).name==file and row['pid']==record['pid']
                        and row['sha256']==result['files'][file],'参考进程或截图变化')
                yield name+'/'+file,row['sha256'],pixels(folder/file,row['sha256'])
    names=('door73p','door73l','door73i') if stage=='door' else ('door73aq','door73ae','door73p')
    for name in names:
        if name==run:continue
        folder=RUNS/name
        result=read(folder/'result.json')
        require(result['watchdog'] and result['returned'],'参考场次未恢复')
        if name=='door73i' and stage=='door':
            file='117.png'
            index=folder/'door-samples.jsonl'
            require(digest(index)==result['files'][index.name],'参考采样变化')
            row,=[row for line in index.read_text().splitlines() if (row:=json.loads(line))['file']==file]
            require(row['sha256']==result['files'][file],'参考截图变化')
        else:
            ready=folder/(stage+'-ready.json')
            require(digest(ready)==result['files'][ready.name],'参考采样变化')
            file=read(ready)['file']
        sha=result['files'][file]
        yield name+'/'+file,sha,pixels(folder/file,sha)

def rmse(a,b,box):
    x,y,r,s=box
    return float(np.sqrt(np.mean(np.square(a[y:s,x:r]-b[y:s,x:r]),dtype=np.float64)))/255

def match(stage,img,refs):
    for name,sha,ref in refs:
        scores={}
        for key,roi,limit in regions[stage]:
            scores[key]=rmse(img,ref,roi)
            if scores[key]>=limit:break
        else:return dict(reference=name,reference_sha256=sha,**scores)
    return None

def check(folder,stage,replay):
    path=folder/(stage+'-samples.jsonl')
    refs=list(references(stage,folder.name))
    prev=None
    seen=0
    pid=None
    deadline=time.monotonic()+335
    while time.monotonic()<deadline:
        if not replay:
            require(not any((folder/f).exists() for f in ('observe-error.txt','failure.log','result.json')),'现场采集已结束')
            if (folder/(stage+'-ready.json')).exists():return
        if path.exists():
            if replay:require(digest(path)==read(folder/'result.json')['files'][path.name],'采样文件变化')
            rows=path.read_text().splitlines()
            require(len(rows)>=seen,'采样记录中断')
            for line in rows[seen:]:
                seen+=1
                row=json.loads(line)
                if pid is None:pid=row['pid']
                require(row['pid']==pid,'采样期间进程发生变化')
                file=row['file']
                require(Path(file).name==file and file.endswith('.png'),'截图路径无效')
                img=pixels(folder/file,row['sha256'])
                score=match(stage,img,refs)
                movement=0
                pair=bool(score and prev and prev[0]['pid']==row['pid'] and row['host_ns']>prev[0]['host_ns'])
                if pair and stage=='door':
                    movement=rmse(img,prev[1],(15,46,385,246))
                    pair=.005<movement<.16
                if not replay:
                    pair=pair and 0<=time.monotonic_ns()-row['host_ns']<10_000_000_000
                    append(folder/'ui-match.jsonl',dict(stage=stage,file=file,motion=movement,matched=pair,**(score or {})))
                if pair:
                    print(folder.name,stage,prev[0]['file'],file,score,movement,flush=True)
                    if not replay:confirm(folder.name,file,stage)
                    return
                prev=(row,img) if score else None
        if replay:raise ValueError('无连续匹配 '+stage)
        time.sleep(.35)
    raise TimeoutError(stage)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--replay',action='store_true')
    parser.add_argument('--stage',choices=regions)
    args=parser.parse_args()
    require(live['RUN_ID'].fullmatch(args.run),'无效场次')
    for stage in [args.stage] if args.stage else regions:
        check(RUNS/args.run,stage,args.replay)
