import base64
import glob
import os
import re
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, "/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/mac-night-cache/deps")
import serial  # noqa: E402

REPO = Path("/Users/he/workspace/git_repo/UniXNU-elish")
EXP1_LOG = REPO / "sprints/20261212/p0-watchdog-amfi/early-wdt-test.log"
EXP2_DIR = REPO / "sprints/20261212/p1-fence-display"
LOCK_DIR = Path("/tmp/elish-board.lock")
FASTBOOT = "/opt/homebrew/bin/fastboot"
SERIAL = "551038f4"


def ts():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def log1(msg):
    line = f"[{ts()}] {msg}"
    print(line, flush=True)
    with EXP1_LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def fastboot_present():
    out = subprocess.check_output([FASTBOOT, "devices"], text=True, errors="replace")
    return SERIAL in out


def scan_iousb():
    out = subprocess.check_output(["ioreg", "-p", "IOUSB", "-w0", "-l"], text=True, errors="replace")
    has_cdc = False
    has_fb = False
    for b in re.split(r"\n(?=\s*\+-o )", out):
        vm = re.search(r'"idVendor"\s*=\s*(\d+)', b)
        pm = re.search(r'"idProduct"\s*=\s*(\d+)', b)
        if not vm or not pm:
            continue
        vid, pid = int(vm.group(1)), int(pm.group(1))
        if vid == 0x1209 and pid == 0x0001:
            has_cdc = True
        elif vid == 0x18D1 and pid == 0xD00D:
            has_fb = True
    return has_cdc, has_fb


def encode_png_rgb24(w, h, rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    rows = bytearray()
    stride = w * 3
    for y in range(h):
        rows.append(0)
        rows.extend(rgb[y * stride:(y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b"")


def run_exp1():
    img = REPO / ".local/images/watchdog-hang-test/watchdog-hang-test-debug-hil.img"
    log1(f"=== EXP1 START: {img} ===")
    t_boot = time.monotonic()
    res = subprocess.run([FASTBOOT, "-s", SERIAL, "boot", str(img)], capture_output=True, text=True)
    log1(f"[EXP1] fastboot boot rc={res.returncode} stderr={res.stderr.strip()!r}")
    if res.returncode != 0:
        return False

    saw_fb_gone = False
    prev_cdc, prev_fb = False, True
    fb_returned_t = None

    while True:
        el = time.monotonic() - t_boot
        if el > 130.0:
            log1(f"[EXP1] TIMEOUT at +{el:.1f}s (fb_returned={fb_returned_t})")
            break
        has_cdc, has_fb = scan_iousb()
        if not has_fb:
            saw_fb_gone = True
        if has_cdc != prev_cdc:
            log1(f"[EXP1] +{el:6.1f}s 1209:0001 (CDC) {'APPEAR' if has_cdc else 'GONE'}")
        if has_fb != prev_fb:
            log1(f"[EXP1] +{el:6.1f}s 18d1:d00d (FASTBOOT) {'APPEAR' if has_fb else 'GONE'}")
            if has_fb and saw_fb_gone and el > 5.0:
                fb_returned_t = el
        prev_cdc, prev_fb = has_cdc, has_fb

        if fb_returned_t is not None and fastboot_present():
            log1(f"[EXP1] CONFIRMED fastboot devices back at +{el:.1f}s (WDT bounce)")
            return True
        time.sleep(1.0)
    return False


def run_exp2():
    img = REPO / ".local/images/watchdog-early/watchdog-early-debug-hil.img"
    con_path = EXP2_DIR / "console.log"
    png_path = EXP2_DIR / "desktop.png"
    print(f"[{ts()}] === EXP2 START: {img} ===", flush=True)
    t_boot = time.monotonic()
    res = subprocess.run([FASTBOOT, "-s", SERIAL, "boot", str(img)], capture_output=True, text=True)
    print(f"[{ts()}] [EXP2] fastboot boot rc={res.returncode} stderr={res.stderr.strip()!r}", flush=True)
    if res.returncode != 0:
        return

    cdc_t = None
    for _ in range(90):
        el = time.monotonic() - t_boot
        has_cdc, has_fb = scan_iousb()
        if has_cdc and sorted(glob.glob("/dev/cu.usbmodem*")):
            cdc_t = el
            print(f"[{ts()}] [EXP2] CDC appeared at +{el:.1f}s", flush=True)
            break
        time.sleep(1.0)
    if cdc_t is None:
        print(f"[{ts()}] [EXP2] TIMEOUT waiting for CDC", flush=True)
        return

    time.sleep(2.0)
    ports = sorted(glob.glob("/dev/cu.usbmodem*"))
    p = serial.Serial(ports[0], 115200, timeout=0.1, write_timeout=2.0, dsrdtr=False, rtscts=False)
    p.dtr = True
    time.sleep(0.1)

    # Capture console for 25s while also sending ping & screenshot at +15s
    raw_log = bytearray()
    t_cap = time.monotonic()
    sent_ping = False
    sent_shot = False
    frame_buf = bytearray()
    in_frame = False
    resps = {}

    def feed(data):
        nonlocal in_frame
        for b in data:
            if b == 0x1E:
                frame_buf.clear()
                in_frame = True
            elif b == 0x1F:
                if in_frame and frame_buf.startswith(b"EDBG RSP "):
                    parts = bytes(frame_buf[len(b"EDBG RSP "):]).split(b" ", 2)
                    if len(parts) == 3:
                        try:
                            sq = int(parts[0])
                            st = parts[1].decode("ascii", "replace")
                            pay = base64.b64decode(parts[2])
                            resps.setdefault(sq, []).append((st, pay))
                        except Exception:
                            pass
                frame_buf.clear()
                in_frame = False
            elif in_frame:
                frame_buf.append(b)
            else:
                raw_log.append(b)

    while time.monotonic() - t_cap < 30.0:
        try:
            d = p.read(8192)
            if d:
                feed(d)
        except Exception as e:
            print(f"[{ts()}] [EXP2] serial read err: {e}", flush=True)
            break
        el_cap = time.monotonic() - t_cap
        if el_cap > 5.0 and not sent_ping:
            sent_ping = True
            p.write(b'\x1eEDBG REQ 1 ["ping"]\x1f')
            p.flush()
        if el_cap > 18.0 and not sent_shot:
            sent_shot = True
            p.write(b'\x1eEDBG REQ 2 ["screenshot","scale=4"]\x1f')
            p.flush()
        if 2 in resps and any(st in ("OK", "ERR") for st, _ in resps[2]):
            break
        time.sleep(0.05)

    p.close()
    con_path.write_bytes(bytes(raw_log))
    print(f"[{ts()}] [EXP2] console_bytes={len(raw_log)} ping={resps.get(1)}", flush=True)

    if 2 in resps:
        chunks = bytearray()
        err = None
        for st, pay in resps[2]:
            if st == "ERR":
                err = pay.decode("utf-8", "replace")
            else:
                chunks.extend(pay)
        if err:
            print(f"[{ts()}] [EXP2] screenshot ERR: {err}", flush=True)
        else:
            b = bytes(chunks)
            if b[:4] == b"ESCR":
                w, h, fmt, sc, _, rl = struct.unpack(">HHBBHI", b[4:16])
                rgb = zlib.decompress(b[16:])
                png_path.write_bytes(encode_png_rgb24(w, h, rgb))
                # Compute valid (non-black) pixel rows
                stride = w * 3
                non_black_rows = 0
                for y in range(h):
                    row = rgb[y * stride:(y + 1) * stride]
                    if any(v > 4 for v in row):
                        non_black_rows += 1
                pct = 100.0 * non_black_rows / h if h else 0.0
                print(f"[{ts()}] [EXP2] screenshot saved {w}x{h} scale={sc} valid_rows={non_black_rows}/{h} ({pct:.1f}%)", flush=True)
            else:
                print(f"[{ts()}] [EXP2] screenshot unexpected header: {b[:16]!r}", flush=True)


def main():
    print(f"[{ts()}] waiting up to 180s for 551038f4 in fastboot...", flush=True)
    found = False
    for i in range(90):
        if fastboot_present():
            print(f"[{ts()}] fastboot 551038f4 detected at {i*2}s", flush=True)
            found = True
            break
        time.sleep(2)
    if not found:
        print("STILL_NO_FASTBOOT", flush=True)
        return

    os.mkdir(LOCK_DIR)
    try:
        ok1 = run_exp1()
        print(f"[{ts()}] EXP1_DONE ok={ok1}", flush=True)
        if ok1:
            run_exp2()
    finally:
        try:
            os.rmdir(LOCK_DIR)
        except Exception:
            pass


if __name__ == "__main__":
    main()
