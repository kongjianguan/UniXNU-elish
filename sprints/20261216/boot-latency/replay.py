import json
import os
import runpy
import select
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts/elish-hil'))
import device

BASE='afabc2f1c2247726d263b008f1f62d2398843312'
BASE_SHA='1feb87864c4f6e85132d3a56f0a854784539251061c47316f168693baba35616'


def capture(folder):
    opened=device.read(folder/'first-open.json')['host_ns']
    raw=(folder/'console.log').read_bytes()
    pos=0
    batches=[]
    for row in (folder/'events.jsonl').read_text().splitlines():
        event=json.loads(row)
        gui=device.metrics['GUI'].fullmatch(event['line'])
        if not gui:continue
        end=raw.index(b'\n',raw.index(event['line'].encode(),pos))+1
        batches.append(((event['host_ns']-opened)/1e9,raw[pos:end]))
        pos=end
        if int(gui['t'])==42:break
    device.require(len(batches)==15 and 41<batches[-1][0]<43,'缺少完整的启动采样')
    return batches


def replay(client_type,folder,batches):
    folder.mkdir()
    client=client_type(folder)
    expected=bytes([device.edb.START])+device.edb.MAGIC+device.edb.request_bytes(0,['ping'])+bytes([device.edb.END])
    with ExitStack() as stack:
        master,slave=os.openpty()
        stack.callback(os.close,slave)
        stack.callback(os.close,master)
        log=stack.enter_context(client.log.open('xb',buffering=0))
        port=stack.enter_context(client.open_port(os.ttyname(slave),log))
        workers=stack.enter_context(ThreadPoolExecutor(2))
        reader=workers.submit(client.observe)
        start=time.monotonic()
        transport=workers.submit(client.connected,port,log)
        sent=bytearray()
        try:
            for seconds,data in batches:
                delay=max(0,start+seconds-time.monotonic())
                if select.select([master],[],[],delay)[0]:break
                device.require(os.write(master,data)==len(data),'串口回放短写')
                sent.extend(data)
            device.require(select.select([master],[],[],3)[0],'没有收到探测请求')
            elapsed=time.monotonic()-start
            request=os.read(master,4096)
            device.require(request==expected,'首条命令与 ping 不符')
            ready,visible=client.ready.is_set(),client.visible.is_set()
            device.require(not ready and not visible,'提前宣告就绪或首帧')
        finally:
            client.stop.set()
            transport.result(timeout=2)
            reader.result(timeout=2)
    device.require(client.log.read_bytes()==sent,'接收日志与回放字节不符')
    marker=next(line for line in sent.decode(errors='replace').splitlines() if device.DEBUG_OPEN.fullmatch(line))
    events=[json.loads(row)['line'] for row in (folder/'events.jsonl').read_text().splitlines()]
    return dict(first_ping_s=round(elapsed,3),bytes_verified=len(sent),ready=ready,visible=visible,
                open_events=events.count(marker))


def main(folder):
    batches=capture(folder)
    (ROOT/'.local').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'.local',prefix='cdc-replay-') as directory:
        path=Path(directory)
        source=path/'baseline.py'
        source.write_bytes(subprocess.check_output(['git','show',BASE+':scripts/elish-hil/device.py'],
                           cwd=ROOT,env={**os.environ,'DEVELOPER_DIR':'/Library/Developer/CommandLineTools'}))
        device.require(device.digest(source)==BASE_SHA,'基线文件摘要不符')
        baseline=runpy.run_path(str(source))['Console']
        with ThreadPoolExecutor(2) as pool:
            old=pool.submit(replay,baseline,path/'before',batches)
            new=pool.submit(replay,device.Console,path/'after',batches)
            before,after=old.result(),new.result()
    upper=next(s for s,data in batches if b'[elish-debug] open pid=' in data)
    device.require(44<=before['first_ping_s']<45 and upper<=after['first_ping_s']<upper+1
                   and after['open_events']==1,'首个 ping 时序或触发次数异常')
    report=dict(run=folder.name,baseline=BASE,device_sha256=device.digest(Path(device.__file__)),
                console_sha256=device.digest(folder/'console.log'),open_batch_s=round(upper,3),
                before=before,after=after,advance_s=round(before['first_ping_s']-after['first_ping_s'],3))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main(Path(sys.argv[1]))
