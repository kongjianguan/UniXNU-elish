from contextlib import contextmanager
import errno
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
WINDOWS=bool(os.environ.get('WSL_DISTRO_NAME')) or 'microsoft' in os.uname().release.lower()
if WINDOWS and (os.environ.get('WSL_DISTRO_NAME')!='Ubuntu' or os.environ.get('ELISH_WIN_HOST')):
    raise RuntimeError('WSL 真机测试只允许 Ubuntu 本机控制端')
HELD={}


def debug_token():
    path=token
    if WINDOWS and not path.exists() and not path.is_symlink() and ROOT.is_relative_to('/mnt/c'):
        path=Path('/mnt/d/workspace/git_repo/UniXNU-elish')/token.relative_to(ROOT)
    require(path.resolve()==path and path.is_file(),'缺少本机调试凭据或路径异常')
    return path


def tail_block(stream):
    if not WINDOWS:return stream.read(256*1024)
    offset=stream.tell()
    for attempt in range(4):
        try:
            block=os.pread(stream.fileno(),256*1024,offset)
            stream.seek(offset+len(block))
            return block
        except OSError as error:
            if error.errno!=errno.ENODATA:raise
            if os.fstat(stream.fileno()).st_size==offset:return b''
            if attempt==3:raise
            time.sleep(.05)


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
        HELD[path]=lock.fileno()
        try:yield
        finally:del HELD[path]


def connected():
    command=[ROOT/'scripts/elish-ssh.sh','win-ps','fastboot.exe devices'] if WINDOWS else ['fastboot','devices']
    rows=live['command'](*command,timeout=5).decode().splitlines()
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
        self.runner=None
        self.source=None
        self.port=None
        self.endpoint=None
        self.reader=threading.Thread(target=self.observe,name='elish-console')

    def connect(self):
        if not WINDOWS:return super().connect()
        while not self.stop.wait(.2):
            if self.source and self.source.is_file():break
        else:return
        try:
            with self.source.open('rb',buffering=0) as source,self.log.open('ab',buffering=0) as console:
                while not self.stop.is_set():
                    data=tail_block(source)
                    if data:
                        if console.write(data)!=len(data):raise OSError('short COM log write')
                    elif self.runner.poll() is not None:break
                    else:time.sleep(.1)
        except OSError as error:
            self.problems.append(str(error))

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
        try:self.consume()
        except OSError as error:self.problems.append(str(error))

    def consume(self):
        with self.log.open('rb',buffering=0) as stream:
            pending=b''
            while True:
                block=tail_block(stream)
                if not block:
                    if self.stop.wait(.1):break
                    continue
                lines=(pending+block).split(b'\n')
                pending=lines.pop()
                for raw in lines:
                    line=raw.decode(errors='replace').strip()
                    if DEBUG_OPEN.fullmatch(line):
                        self.debug_open.set()
                    elif WINDOWS and line.startswith('[c3-wifi] wifi-net: en0 address '):
                        address=re.search(r'en0 address ([0-9.]+),',line)
                        if address:
                            try:host=ipaddress.IPv4Address(address[1])
                            except ipaddress.AddressValueError:continue
                            if any(host in ipaddress.ip_network(net) for net in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
                                self.endpoint=f'{host}:4822'
                                self.ready.set()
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
        if WINDOWS:
            host=live['fastboot_host'](dict(serial=serial_id,mac_fb='none',win_fb='fastboot'))
            require(host=='win','设备未接入 Windows')
            self.record('fastboot',serial_id,'elish',live['USB_ID'])
            return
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
        if WINDOWS and not self.endpoint:raise OSError('缺少串口确认的 EDB2 地址')
        wire,_=edb.rewrite_cli_command(argv)
        seq=self.seq+1
        deadline=min(time.monotonic()+timeout,self.end)
        safe=argv[0] in ('ping','ls','ls-info','stat','cat','storage-info','monitor-check','sha256','ps','screenshot') or argv[:2] in (['ax','find'],['ax','status'],['ax','tree'])
        for attempt in range(3):
            if time.monotonic()>=deadline:raise TimeoutError(argv[0])
            network=WINDOWS or network
            tcp=self.stream if network else None
            if network and self.endpoint and not tcp:tcp=edb.EncryptedTcpClient(self.endpoint,debug_token())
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
        if self.endpoint:self.stream=edb.EncryptedTcpClient(self.endpoint,debug_token())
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
                if address:
                    endpoint=f'{ipaddress.IPv4Address(address[1].decode())}:4822'
                    require(not WINDOWS or endpoint==self.endpoint,'EDB2 地址与串口不一致')
                    self.endpoint=endpoint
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

    def start_windows(self,image):
        debug_token()
        run=self.folder.name
        locks=[HELD[path] for path in (LOCAL/'hil-queue/queue.lock',board_lock)]
        args=[ROOT/'scripts/elish-ssh.sh','win-hil','--run',run,'--img',image,'--max-seconds','900']
        log=self.folder/'win-hil.log'
        with log.open('xb') as output:
            self.usb.runner=subprocess.Popen(args,stdout=output,stderr=subprocess.STDOUT,pass_fds=locks,
                env=dict(os.environ,ELISH_HIL_LOCKS=' '.join(map(str,locks))))
        self.end=time.monotonic()+1350
        deadline=time.monotonic()+255
        while time.monotonic()<deadline:
            require(self.usb.runner.poll() is None,'Windows 启动门禁或暂存失败，见 win-hil.log')
            match=re.search(r'(?m)^HIL_RUNNING '+re.escape(run)+r' ([0-9a-f]{32})$',log.read_text(errors='replace'))
            if match:
                self.usb.source=Path('/mnt/c/hil-runs')/run/match[1]/'usb-live.log'
                self.record('Windows COM',self.usb.source)
                self.timing['boot_start_ns']=time.monotonic_ns()
                self.probe_deadline=self.timing['boot_start_ns']/1e9+self.seconds
                self.end=self.probe_deadline+160
                return
            time.sleep(.2)
        raise TimeoutError('Windows 暂存超时')

    def start(self,image,sha):
        require(self.seconds==watchdog.SECONDS,'真机测试需要 R45 的 900 秒看门狗')
        info=live['inspect_image'](ROOT,image,False)
        require(info['sha256']==sha and info['watchdog_seconds']==self.seconds,'镜像身份或看门狗时长不符')
        self.identity()
        self.record(image,sha)
        self.timing['boot_start_ns']=time.monotonic_ns()
        self.probe_deadline=self.timing['boot_start_ns']/1e9+self.seconds
        self.end=self.probe_deadline+160
        if WINDOWS:self.start_windows(image)
        else:
            boot=subprocess.run(['fastboot','-s',serial_id,'boot',str(image)],timeout=45,capture_output=True,text=True,check=True)
            self.timing['boot_ok_ns']=time.monotonic_ns()
            self.record(boot.stdout,boot.stderr)
        probe_after=time.monotonic()+15
        deadline=time.monotonic()+min(self.seconds,135)
        while time.monotonic()<deadline:
            if self.usb.ready.wait(.3):
                if WINDOWS:
                    self.usb.port=live['command'](ROOT/'scripts/elish-ssh.sh','win-cdc',timeout=10).decode().strip()
                    require(re.fullmatch('COM[0-9]+',self.usb.port),'未找到唯一的 1209:0001 串口')
                    self.record('CDC 1209:0001',self.usb.port)
                    self.endpoint=self.usb.endpoint
                self.record('EDB2 ready' if WINDOWS else 'USB ready')
                self.request('ping')
                self.timing['edb_ready_ns' if WINDOWS else 'usb_ready_ns']=time.monotonic_ns()
                watchdog.check_serial(self.usb.log.read_text(errors='replace'),self.seconds,finished=False)
                self.timing['watchdog_seconds']=self.seconds
                return
            if WINDOWS:
                require(self.usb.runner.poll() is None,'Windows 采集提前结束')
            elif time.monotonic()>=probe_after and connected():raise RuntimeError('进入系统前返回 fastboot')
        raise TimeoutError('USB 调试服务尚未就绪')

    def recover(self,early):
        if WINDOWS:
            require(self.usb.runner is not None,'Windows 启动未执行')
            result=self.usb.runner.wait(timeout=max(1,self.end-time.monotonic()))
            self.identity()
            self.timing['returned_ns']=time.monotonic_ns()
            save(self.folder/'timing.json',self.timing)
            require(result==0 and self.usb.source is not None,'Windows 运行或清理未确认')
            self.usb.thread.join(timeout=10)
            require(not self.usb.thread.is_alive() and digest(self.usb.source)==digest(self.usb.log),'COM 记录未完整读回')
            meta=self.usb.source.with_name('run-meta.txt').read_text(encoding='utf-8-sig').splitlines()
            require(self.usb.port and 'port='+self.usb.port in meta and 'total_bytes='+str(self.usb.log.stat().st_size) in meta,
                    'COM 端口或采集长度与回执不符')
            watchdog.check_serial(self.usb.log.read_text(errors='replace'),self.seconds)
            require(self.usb.watchdog.wait(3),'未检测到看门狗到期')
            return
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
