import glob
import os
import select
import signal
import sys
import termios
import time

stop = False
def handle_sig(signum, frame):
    global stop
    stop = True

signal.signal(signal.SIGTERM, handle_sig)
signal.signal(signal.SIGINT, handle_sig)

log_path = sys.argv[1]

def open_serial(dev):
    fd = os.open(dev, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    attrs = termios.tcgetattr(fd)
    attrs[0] = 0
    attrs[1] = 0
    attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
    attrs[3] = 0
    attrs[4] = termios.B115200
    attrs[5] = termios.B115200
    attrs[6][termios.VMIN] = 0
    attrs[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, attrs)
    return fd

with open(log_path, "ab", buffering=0) as logf:
    fd = None
    cur_dev = None
    while not stop:
        if fd is None:
            devs = sorted(glob.glob("/dev/cu.usbmodem*"))
            if devs:
                try:
                    fd = open_serial(devs[0])
                    cur_dev = devs[0]
                    logf.write(f"\n[termios_logger] opened {cur_dev} at {time.strftime('%H:%M:%S')}\n".encode())
                except OSError:
                    fd = None
                    time.sleep(0.25)
            else:
                time.sleep(0.25)
            continue
        r, _, _ = select.select([fd], [], [], 0.25)
        if r:
            try:
                data = os.read(fd, 4096)
                if not data:
                    os.close(fd)
                    fd = None
                    logf.write(f"\n[termios_logger] EOF on {cur_dev} at {time.strftime('%H:%M:%S')}\n".encode())
                else:
                    logf.write(data)
            except OSError:
                try:
                    os.close(fd)
                except OSError:
                    pass
                fd = None
                logf.write(f"\n[termios_logger] disconnected {cur_dev} at {time.strftime('%H:%M:%S')}\n".encode())
    if fd is not None:
        try:
            os.close(fd)
        except OSError:
            pass
