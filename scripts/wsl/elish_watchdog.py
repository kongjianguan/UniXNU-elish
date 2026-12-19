from pathlib import Path
import re
import sys
import tomllib

SECONDS=900
PROBE='elish-gui-probe-seconds'
PROFILE='elish-r45-watchdog'
USB='elish-usb-log'
DEBUG='elish-debug'
PATCH='sprints/20261208/hil-run45-metrics/build/watchdog-900/elish-ufs-r45-watchdog.patch'
PATCH_SHA='6bb831b742c8404fb279633b3085efe18c5ea909929041fb43215f937f303401'
SOURCE_SHA='2f091e18c1b45baa38508635f4a3ddb95fe55a3e7401aa5624fbc0ed8556d4f1'
R45_MARKERS=(PROFILE,'invalid R45 GUI watchdog profile',
         '[c3-gui] R45 APSS watchdog mapping failed','[c3-gui] R45 APSS watchdog readback failed',
         '[c3-gui] R45 APSS watchdog worker creation failed')
MARKERS=(*R45_MARKERS,'[elish-boot] wdt early arm')


def variant(seconds=SECONDS):
    if type(seconds)!=int or not (100<=seconds<=600 or seconds==SECONDS):
        raise ValueError('看门狗时长必须为 100 至 600 秒或 R45 的 900 秒')
    flags={PROBE:f'{PROBE}={seconds}',USB:USB+'=1'}
    if seconds==SECONDS:
        flags[PROFILE]=PROFILE+'=1'
    return flags


def check_args(args,seconds=SECONDS):
    expected=variant(seconds)
    expected[DEBUG]=DEBUG+'=1'
    actual=[flag for flag in args if flag.partition('=')[0] in (PROBE,PROFILE,USB,DEBUG)]
    if sorted(actual)!=sorted(expected.values()):
        raise ValueError(f'看门狗配置与 {seconds} 秒配方不符 {actual}')


def check_kernel(data):
    for marker in MARKERS:
        if data.find(marker.encode())<0:
            raise ValueError('内核缺少 R45 标记 '+marker)


def check_serial(text,seconds=SECONDS,*,finished=True):
    starts=re.findall(r'(?m)^\[c3-gui\] watchdog start duration=(\d+)\r?$',text)
    handoffs=re.findall(r'(?m)^\[c3-gui\] APSS handoff [^\n]* armed=(\d+)\r?$',text)
    if starts!=[str(seconds)] or handoffs!=['1']:
        raise ValueError(f'串口未确认 APSS 已启用且看门狗时长为 {seconds} 秒')
    if finished and seconds==SECONDS:
        ticks=[int(t) for t in re.findall(r'(?m)^\[c3-gui\] t=(\d+) ',text)]
        if not ticks or ticks[-1]<seconds-3 or text.splitlines().count('[c3-gui] watchdog deadline reached')!=1:
            raise ValueError('串口未覆盖 R45 的最后一个采样周期和到期记录')


def upgrade(args):
    check_args(args,420)
    flags=variant()
    result=[flags.get(flag.partition('=')[0],flag) for flag in args]+[flags[PROFILE]]
    check_args(result)
    if len(' '.join(result).encode('ascii'))>1000:
        raise ValueError('启动参数超过 1000 字节')
    return result


def configure(config,extra):
    text=config.read_text()
    boot=tomllib.loads(text)
    entry=boot['entry'][0]
    old=entry['args']
    if text.count(old)!=1:
        raise ValueError('启动参数不唯一')
    args=old.split()
    for flag in extra.split():
        if flag not in args:
            args.append(flag)
    entry['args']=' '.join(upgrade(args))
    config.write_text(text.replace(old,entry['args']))
    if tomllib.loads(config.read_text())!=boot:
        raise ValueError('启动参数读回失败')
    return entry['args']


if __name__=='__main__':
    check_kernel(Path(sys.argv[1]).read_bytes())
    print(configure(Path(sys.argv[2]),sys.argv[3]))
