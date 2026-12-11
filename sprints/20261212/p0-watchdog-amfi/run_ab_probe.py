import base64
import glob
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/mac-night-cache/deps")
import serial  # noqa: E402

LOG_PATH = Path("/Users/he/workspace/git_repo/UniXNU-elish/sprints/20261212/p0-watchdog-amfi/ab-probe.log")
FASTBOOT = "/opt/homebrew/bin/fastboot"
SERIAL = "551038f4"


def log(msg):
    ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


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


def fastboot_present():
    out = subprocess.check_output([FASTBOOT, "devices"], text=True, errors="replace")
    return SERIAL in out


def edb_call(cmd_json, timeout=4.0):
    ports = sorted(glob.glob("/dev/cu.usbmodem*"))
    if not ports:
        return None, "no_port"
    try:
        p = serial.Serial(ports[0], 115200, timeout=0.2, write_timeout=2.0, dsrdtr=False, rtscts=False)
        p.dtr = True
        time.sleep(0.1)
        p.read(65536)
        p.write(f"\x1eEDBG REQ 1 {cmd_json}\x1f".encode())
        p.flush()
        buf = bytearray()
        t0 = time.time()
        while time.time() - t0 < timeout:
            d = p.read(4096)
            if d:
                buf.extend(d)
                idx = buf.find(b"EDBG RSP 1 ")
                if idx >= 0:
                    end = buf.find(b"\x1f", idx)
                    if end >= 0:
                        parts = buf[idx:end].decode("ascii", "replace").split(" ", 4)
                        p.close()
                        if len(parts) == 5:
                            return parts[3], base64.b64decode(parts[4]).decode("utf-8", "replace")
                        return parts[3], ""
        p.close()
        return None, f"timeout_raw={len(buf)}"
    except Exception as exc:
        return None, f"exc:{exc}"


def run_case(name, img_rel, max_wait=150):
    img = Path("/Users/he/workspace/git_repo/UniXNU-elish") / img_rel
    log(f"=== START {name}: {img_rel} (exists={img.exists()}, size={img.stat().st_size if img.exists() else 0}) ===")
    if not fastboot_present():
        log(f"[{name}] waiting up to 45s for fastboot...")
        for _ in range(45):
            if fastboot_present():
                break
            time.sleep(1)
    if not fastboot_present():
        log(f"[{name}] ABORT: device not in fastboot")
        return "NO_FASTBOOT"

    t_boot = time.monotonic()
    res = subprocess.run([FASTBOOT, "-s", SERIAL, "boot", str(img)], capture_output=True, text=True)
    log(f"[{name}] fastboot boot rc={res.returncode} stdout={res.stdout.strip()!r} stderr={res.stderr.strip()!r}")
    if res.returncode != 0:
        return "FASTBOOT_ERR"

    # Wait briefly for old fastboot USB enumeration to drop after boot handoff
    saw_fb_gone = False
    prev_cdc, prev_fb = False, True
    cdc_appeared = False
    fb_returned = False
    cdc_t = None
    fb_t = None
    ping_done = False

    while True:
        el = time.monotonic() - t_boot
        if el > max_wait:
            log(f"[{name}] TIMEOUT at {el:.1f}s (cdc_appeared={cdc_appeared}, fb_returned={fb_returned})")
            break
        has_cdc, has_fb = scan_iousb()
        if not has_fb:
            saw_fb_gone = True
        if has_cdc != prev_cdc:
            ev = "APPEAR" if has_cdc else "GONE"
            log(f"[{name}] +{el:6.1f}s 1209:0001 (CDC) {ev}")
            if has_cdc and not cdc_appeared:
                cdc_appeared = True
                cdc_t = el
        if cdc_appeared and not ping_done and el - cdc_t >= 3.0:
            ping_done = True
            st, val = edb_call('["ping"]', timeout=4.0)
            log(f"[{name}] +{time.monotonic()-t_boot:6.1f}s EDB2 ping -> status={st} val={val!r}")
        if has_fb != prev_fb:
            ev = "APPEAR" if has_fb else "GONE"
            log(f"[{name}] +{el:6.1f}s 18d1:d00d (FASTBOOT) {ev}")
            if has_fb and saw_fb_gone and el > 5.0:
                fb_returned = True
                fb_t = el
        prev_cdc, prev_fb = has_cdc, has_fb

        if fb_returned and fastboot_present():
            log(f"[{name}] CONFIRMED back in fastboot devices at +{el:.1f}s")
            break
        if cdc_appeared and el - cdc_t >= 15.0:
            log(f"[{name}] CDC stable >=15s (cdc_t={cdc_t:.1f}s); sending EDB2 reboot")
            st, val = edb_call('["reboot"]', timeout=4.0)
            log(f"[{name}] EDB2 reboot -> status={st} val={val!r}")
            for j in range(35):
                if fastboot_present():
                    log(f"[{name}] back in fastboot {j}s after EDB2 reboot")
                    fb_returned = True
                    break
                time.sleep(1)
            break
        time.sleep(1.0)

    log(f"=== END {name}: cdc_appeared={cdc_appeared} (t={cdc_t}), fb_returned={fb_returned} (t={fb_t}) ===")
    return "CDC_OK" if cdc_appeared else ("FB_BOUNCE" if fb_returned else "HUNG_NO_FB")


if __name__ == "__main__":
    case = sys.argv[1]
    img_map = {
        "S1": ".local/dag-bangdream/turnip-build/release/edb25-amfi-debug-hil.img",
        "S2": ".local/dag-bangdream/turnip-build/release/edb25-hot-args-debug-hil.img",
        "S0": ".local/dag-bangdream/turnip-build/release/edb25-q4-debug-hil.img",
    }
    rc = run_case(case, img_map[case], max_wait=150)
    print("RESULT:", case, rc, flush=True)
