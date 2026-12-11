"""Repack the display/EDB image with the new display-path kernel and the ajtrace boot arg.

Derived from the display thread's own recipe (unpack_bootimg -> FAT swap ->
mkbootimg round trip, see passlog/tools/pack_edb25_watchdog.py). The only
differences against the baseline image are the kernel payload and one appended
kernel argument, taken from the patched board.toml so the arg has a single
source of truth.
"""
import hashlib
import re
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path("/home/misaka/workspace/unixnu-elish-build")
BASE = ROOT / "wifi-ajfix/usb-edb25-188m-boot-watchdog-debug-hil.img"
KERNEL = ROOT / "wifi-disp/wt/build/elish-v2/ipados-17.7.11-21H461/elish-v2/kernel/kernel.macho"
BOARD = ROOT / "wifi-disp/wt/board.toml"
WORK = Path("/home/misaka/workspace/unixnu-elish-build/wifi-disp/pack")
OUT = WORK / "usb-edb25-wifi-ajtrace-wifidisp-debug-hil.img"
ARG = "t970-wifi-ajtrace=1"


def sha(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def run(*args):
    return subprocess.check_output([str(a) for a in args])


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    board_args = tomllib.loads(BOARD.read_text())["payload"]["kernel_args"]
    if ARG not in board_args:
        raise SystemExit(f"{ARG} is not in {BOARD}")
    unpacker = ROOT / "wifi-ajfix/unpack_bootimg.py"
    packer = ROOT / "wifi-ajfix/mkbootimg.py"
    decoded = WORK / "base"
    if decoded.exists():
        run("rm", "-rf", decoded)
    flags = shlex.split(
        run(sys.executable, unpacker, "--boot_img", BASE, "--out", decoded,
            "--format=mkbootimg").decode()
    )
    payload = WORK / "payload.fat"
    run("cp", decoded / "ramdisk", payload)
    kernel = decoded / "kernel"
    run("mcopy", "-i", payload, "-o", KERNEL, "::/EFI/UniXNU/Payloads/kernel.macho")
    toml = run("mcopy", "-i", payload, "::/EFI/UniXNU/unixnu.toml", "-").decode()
    line = re.search(r'^args\s*=\s*"(.*)"$', toml, re.M)
    if not line:
        raise SystemExit("no args line in the baseline payload")
    base_args = line.group(1).split()
    if ARG in base_args:
        raise SystemExit("baseline already carries the arg")
    new_args = " ".join(base_args + [ARG])
    patched = toml[:line.start()] + f'args = "{new_args}"' + toml[line.end():]
    tomllib.loads(patched)
    toml_path = WORK / "unixnu.toml"
    toml_path.write_text(patched)
    run("mcopy", "-i", payload, "-o", toml_path, "::/EFI/UniXNU/unixnu.toml")
    run("fsck.fat", "-n", payload)

    arguments = list(flags)
    for name, value in (("--kernel", kernel), ("--ramdisk", payload)):
        index = arguments.index(name)
        arguments[index + 1] = str(value)
    arguments += ["-o", str(OUT)]
    run(sys.executable, packer, *arguments)
    print(f"packed {OUT} sha256={sha(OUT)} bytes={OUT.stat().st_size}")
    print(f"kernel sha256={sha(KERNEL)}")
    print(f"args delta=+{ARG} ({len(base_args)} -> {len(new_args.split())})")


if __name__ == "__main__":
    main()
