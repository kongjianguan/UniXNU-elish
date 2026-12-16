from contextlib import contextmanager
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2]
LOCAL=ROOT/'.local'
IMAGES=LOCAL/'images'
RUNS=LOCAL/'gfx-hil'
sys.path[:0]=[str(ROOT/'scripts'),str(LOCAL/'elish-display/mac-night-cache/deps'),
              str(ROOT/'sprints/20261130/hil-run27-hotdebug-gfx')]
import elish_dbg as edb
import serial
from serial.tools import list_ports

live=runpy.run_path(str(ROOT/'scripts/elish-live-test.py'))
watchdog=live['elish_watchdog']
read=live['read_json']
require=live['require']
digest=live['digest']
serial_id=live['SERIAL']
metrics=live['METRICS']
token=LOCAL/'elish-display/debug-token.txt'
board_lock=LOCAL/'p2-work/board.lock'
DEBUG_OPEN=re.compile(r'\[elish-debug\] open pid=[1-9][0-9]* rc=0')


def save(path,data):
    temp=path.with_name(f'.{path.name}.{os.getpid()}.{threading.get_ident()}')
    temp.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
    temp.replace(path)


def append(path,row):
    with path.open('a') as stream:
        print(json.dumps(row,ensure_ascii=False,allow_nan=False),file=stream)


@contextmanager
def exclusive(path):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


def connected():
    rows=live['command']('fastboot','devices',timeout=5).decode().splitlines()
    return any(row.split()==[serial_id,'fastboot'] for row in rows)


class Console(edb.SerialClient):
    def __init__(self,folder):
        super().__init__(serial,list_ports,folder/'console.log',None)
        self.folder=folder
        self.debug_open=threading.Event()
        self.visible=threading.Event()
        self.watchdog=threading.Event()
        self.problems=[]
        self.passive=True
        self.reader=threading.Thread(target=self.observe,name='elish-console')

    def connected(self,port,console):
        if self.passive:
            self.passive=False
            frames=edb.SerialFrames(console)
            deadline=time.monotonic()+44
            while not self.debug_open.is_set() and not self.visible.is_set() and time.monotonic()<deadline:
                if self.stop.is_set():return
                data=port.read(max(1,min(port.in_waiting,4096)))
                for _ in frames.feed(data):pass
        super().connected(port,console)

    def __enter__(self):
        self.log.touch(exist_ok=False)
        self.reader.start()
        return super().__enter__()

    def __exit__(self,*error):
        super().__exit__(*error)
        self.reader.join()

    def observe(self):
        with self.log.open('rb') as stream:
            pending=b''
            while True:
                block=stream.read(256*1024)
                if not block:
                    if self.stop.wait(.1):break
                    continue
                lines=(pending+block).split(b'\n')
                pending=lines.pop()
                for raw in lines:
                    line=raw.decode(errors='replace').strip()
                    if DEBUG_OPEN.fullmatch(line):
                        self.debug_open.set()
                    elif line.startswith('[c3-boot]'):
                        match=metrics['BOOT'].search(line)
                        if match and int(match['first_frame']):self.visible.set()
                    elif line=='[c3-gui] watchdog deadline reached':self.watchdog.set()
                    elif line.startswith('[c3-gpu-fault]'):
                        sample=metrics['STALL'].fullmatch(line)
                        if not sample or int(sample[2],16)&metrics['SMMU_FSR_FAULT']:self.problems.append(line[:180])
                    elif line.startswith('[c3-gpu-fault2]'):
                        sample=metrics['FAULT'].fullmatch(line)
                        if not sample or any(map(int,sample.groups())):self.problems.append(line[:180])
                    elif line.startswith(('panic(cpu','[c3-boot-truncated]')):
                        self.problems.append(line[:180])
                    elif not line.startswith(('[c3-window','[c3-gui]','[elish-ram]')):continue
                    append(self.folder/'events.jsonl',dict(host_ns=time.monotonic_ns(),line=line[:512]))


class Device:
    def __init__(self,folder,seconds):
        self.folder=folder
        self.seconds=seconds
        self.timing={'requests':{}}
        self.seq=0
        self.endpoint=None
        self.stream=None
        self.usb=Console(folder)
        self.end=0

    def record(self,*values):
        with (self.folder/'boot.log').open('a') as log:
            print(time.strftime('%H:%M:%S'),*values,file=log)

    def identity(self):
        require(connected(),'没有发现目标 fastboot 设备')
        product=live['command']('fastboot','-s',serial_id,'getvar','product',timeout=6).decode()
        require(re.search(r'(?m)^product:\s*elish\s*$',product),'设备型号错误')
        ports=[live['plistlib'].loads(live['command']('ioreg','-a','-p','IOUSB','-l','-w','0'))]
        ids=[]
        while ports:
            item=ports.pop()
            ports.extend(item.get('IORegistryEntryChildren',[]))
            if item.get('USB Serial Number')==serial_id:
                ids.append(f"{item['idVendor']:04x}:{item['idProduct']:04x}")
        require(ids==[live['USB_ID']],'USB 设备身份错误')
        self.record('fastboot',serial_id,product.strip(),ids)

    def transmit(self,argv,network,timeout):
        wire,_=edb.rewrite_cli_command(argv)
        seq=self.seq+1
        deadline=min(time.monotonic()+timeout,self.end)
        safe=argv[0] in ('ping','ls','ls-info','stat','cat','storage-info','monitor-check','sha256','ps','screenshot') or argv[:2] in (['ax','find'],['ax','status'],['ax','tree'])
        for attempt in range(3):
            if time.monotonic()>=deadline:raise TimeoutError(argv[0])
            tcp=self.stream if network else None
            if network and self.endpoint and not tcp:tcp=edb.EncryptedTcpClient(self.endpoint,token)
            try:
                responses=(tcp or self.usb).responses(seq,wire,deadline)
                if wire[0]=='ax':responses=edb.ax_response(responses,wire[1])
                raw=bytearray()
                for status,data in responses:
                    raw.extend(data)
                    if status==b'DATA':continue
                    if argv==['monitor-check'] and status==b'ERR' and b'timed out' in raw and attempt<2:
                        raise TimeoutError('monitor not ready')
                    return status.decode(),bytes(raw),'tcp' if tcp else 'usb'
                raise OSError('未收到结束报文')
            except OSError as error:
                append(self.folder/'retries.jsonl',dict(operation=argv[0],attempt=attempt+1,host_ns=time.monotonic_ns(),error=str(error)))
                if not safe or attempt==2 or time.monotonic()>=deadline:raise
                network=not network
                time.sleep(edb.deadline_timeout(deadline,.3*(attempt+1)))
            finally:
                if tcp and tcp is not self.stream:tcp.close()

    @contextmanager
    def download(self):
        self.request('ping')
        if self.endpoint:self.stream=edb.EncryptedTcpClient(self.endpoint,token)
        try:yield
        finally:
            if self.stream:self.stream.close()
            self.stream=None

    def request(self,*words,network=False,timeout=44):
        argv=list(words)
        if words[0] in ('reboot','shutdown'):raise ValueError('重启只允许由队列执行')
        return self.command(argv,network,timeout)

    def command(self,argv,network,timeout):
        start=time.monotonic_ns()
        status,data,transport=self.transmit(argv,network,timeout)
        suffix='.txt'
        if status=='OK':
            if argv[0] in ('screenshot','screenshot-crop'):
                data=edb.decode_escr_to_png(data)[-1]
                suffix='.png'
            if argv[0]=='ax':suffix='.json'
            if argv[0]=='ping':
                address=re.search(rb'\bip=([0-9.]+)\b',data)
                if address:self.endpoint=f'{ipaddress.IPv4Address(address[1].decode())}:4822'
        self.seq+=1
        path=self.folder/f'{self.seq:03d}{suffix}'
        with path.open('xb') as out:out.write(data)
        end=time.monotonic_ns()
        self.timing['requests'][str(self.seq)]=[start,end]
        ms=round((end-start)/1e6)
        row=dict(seq=self.seq,argv=argv,transport=transport,file=path.name,
                 sha256=hashlib.sha256(data).hexdigest(),status=status,ms=ms)
        append(self.folder/'requests.jsonl',row)
        self.record(f'{self.seq:03d}',transport,argv[:2],ms,status)
        if status!='OK':raise RuntimeError(f'{argv[0]} {path.name}: {data[:120].decode(errors="replace")}')
        if suffix=='.png':return path
        if suffix=='.json':return json.loads(data)
        if argv[0] in ('cat','klog'):return data
        return data.decode()

    def start(self,image,sha):
        require(self.seconds==watchdog.SECONDS,'真机测试需要 R45 的 900 秒看门狗')
        info=live['inspect_image'](ROOT,image,False)
        require(info['sha256']==sha and info['watchdog_seconds']==self.seconds,'镜像身份或看门狗时长不符')
        self.identity()
        self.record(image,sha)
        self.timing['boot_start_ns']=time.monotonic_ns()
        self.probe_deadline=self.timing['boot_start_ns']/1e9+self.seconds
        self.end=self.probe_deadline+160
        boot=subprocess.run(['fastboot','-s',serial_id,'boot',str(image)],timeout=45,capture_output=True,text=True,check=True)
        self.timing['boot_ok_ns']=time.monotonic_ns()
        self.record(boot.stdout,boot.stderr)
        probe_after=time.monotonic()+15
        deadline=time.monotonic()+min(self.seconds,135)
        while time.monotonic()<deadline:
            if self.usb.ready.wait(.3):
                self.record('USB ready')
                self.request('ping')
                self.timing['usb_ready_ns']=time.monotonic_ns()
                watchdog.check_serial(self.usb.log.read_text(errors='replace'),self.seconds,finished=False)
                self.timing['watchdog_seconds']=self.seconds
                return
            if time.monotonic()>=probe_after and connected():raise RuntimeError('进入系统前返回 fastboot')
        raise TimeoutError('USB 调试服务尚未就绪')

    def recover(self,early):
        if early and self.usb.ready.is_set() and not self.usb.watchdog.is_set():
            self.timing['reboot_request_ns']=time.monotonic_ns()
            try:
                reply=self.command(['reboot'],False,8)
                self.record('reboot response',reply)
            except (OSError,RuntimeError) as error:
                self.record('reboot response',str(error))
        while time.monotonic()<self.end:
            if connected():
                try:self.identity()
                except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as error:
                    self.record('identity retry',str(error))
                    time.sleep(.5)
                    continue
                now=time.monotonic_ns()
                self.timing['returned_ns']=now
                anchor='resumed_ns' if 'resumed_ns' in self.timing else 'boot_ok_ns'
                elapsed=(now-self.timing.get(anchor,self.timing.get('boot_start_ns',now)))/1e9
                self.record('returned',anchor,round(elapsed,3))
                save(self.folder/'timing.json',self.timing)
                return
            time.sleep(.5)
        raise TimeoutError('超出恢复时限，设备身份尚未复核')
