import re
import time

from device import WINDOWS, digest, read, require, save, watchdog


DIAGNOSTICS = '/private/var/db/diagnostics/'
CRASH = '/private/var/mobile/Library/Logs/CrashReporter/'
LIMIT = 25 << 20
FILES = (('timesync', 'timesync', 1), ('Special', 'tracev3', 1), ('Persist', 'tracev3', 3))


def remaining(device):
    require(not device.usb.problems and not device.usb.watchdog.is_set(), '设备异常，停止日志读取')
    seconds = device.probe_deadline - time.monotonic() - 45
    require(seconds > 8, '剩余时间不足，停止日志读取')
    return min(seconds, 10)


def reports(device):
    return set(device.request('ls', CRASH, timeout=remaining(device)).splitlines())


def inventory(device):
    budget = LIMIT
    entries = []
    for directory, extension, count in FILES:
        prefix = directory + '/'
        names = device.request('ls', DIAGNOSTICS + prefix, timeout=remaining(device)).splitlines()
        choices = sorted(name for name in names if re.fullmatch(r'[0-9a-f]{16}\.' + extension, name))
        require(choices and len(choices) == len(set(choices)), '缺少或重复日志 ' + directory)
        for name in reversed(choices[-count:]):
            relative = prefix + name
            size = file_size(device, relative)
            if size > budget:
                require(name != choices[-1], '最新性能日志超出总限额')
                continue
            budget -= size
            entries.append((relative, size))
    return entries


def file_size(device, relative):
    info = device.request('stat', DIAGNOSTICS + relative, timeout=remaining(device))
    match = re.search(r'\bsize=(\d+)\b', info)
    require(match and 0 < int(match[1]) <= 20_000_000, '日志大小异常')
    return int(match[1])


def read_prefix(device, relative, size):
    data = bytearray()
    while len(data) < size:
        remaining(device)
        with device.download():
            for _ in range(12):
                take = min(65536, size - len(data))
                block = device.request('cat', DIAGNOSTICS + relative, str(len(data)), str(take),
                                       network=True, timeout=remaining(device))
                require(len(block) == take, '性能日志短读')
                data.extend(block)
                if len(data) == size:
                    break
    require(file_size(device, relative) >= size, '性能日志读取期间被截断')
    return data


def capture(device, pid, previous, processes):
    window = read(device.folder / 'door-window.json')
    require(WINDOWS and device.folder.is_relative_to('/mnt/c') and device.folder.resolve() == device.folder
            and device.seconds == watchdog.SECONDS == 900
            and window['watchdog_s'] == 900 and window['pid'] == pid and window['window'] == 'yuanshen-door'
            and window['duration_s'] >= 300 and len(window['samples']) == 21
            and all(row['pid'] == pid for row in window['samples']) and processes() == [pid],
            '缺少同一设备的完整观测窗口')
    folder = device.folder / 'door-state'
    folder.mkdir(exist_ok=False)
    records = []
    for relative, size in inventory(device):
        data = read_prefix(device, relative, size)
        path = folder / relative
        path.parent.mkdir(exist_ok=True)
        with path.open('xb') as output:
            output.write(data)
        records.append(dict(file=relative, size=size, sha256=digest(path)))
        print('door-state', relative, size, flush=True)
    new = sorted(name for name in reports(device) - previous if name.endswith('.ips'))
    save(folder / 'new-reports.json', new)
    require(processes() == [pid], '读取性能日志后原神进程变化')
    save(folder / 'source.json', dict(pid=pid, files=records, new_reports=len(new)))
    require(not new, '观测期间出现新崩溃报告，需独立检查')
