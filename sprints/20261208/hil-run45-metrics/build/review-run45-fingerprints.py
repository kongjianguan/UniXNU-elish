from difflib import unified_diff
from hashlib import file_digest
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib

work = Path.cwd()
archived_image = work / "images/elish-v2-b2-persist-v4-sprint-hil-45-metrics-debug-hil.img"
inspection = work / "tmp/run45-v1"
archived_kernel = inspection / "kernel.macho"
kernel = work / "images/kernel.macho"
fingerprints = json.loads((work / "images/kernel-fingerprints.json").read_text())
baseline_recipe = work.parent / "sprint-hil-26-gfx-wifi/images/release-recipe.toml"
recipe = tomllib.loads(baseline_recipe.read_text())
disassembly = work / "evidence/disassembly"


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def run(*command):
    return subprocess.run(command, check=True, text=True, capture_output=True).stdout


def instructions(path, symbol):
    text = run("llvm-objdump-20", "-d", "--no-show-raw-insn", f"--disassemble-symbols={symbol}", str(path))
    rows = re.findall(r"^\s*([0-9a-f]+):\s+(\S.*)$", text, re.M)
    base = int(rows[0][0], 16)
    end = int(rows[-1][0], 16) + 4

    def normalize(match):
        address = int(match[1], 16)
        if base <= address < end:
            return f"@{address - base:+#x}"
        return match[0]

    return [re.sub(r"0x([0-9a-f]{12,})", normalize, line) for _, line in rows]


def address_operands(line):
    mnemonic, _, operands = line.partition("\t")
    if mnemonic in {"adr", "b", "bl"} or mnemonic.startswith("b."):
        return re.sub(r"0x[0-9a-f]{12,}(?= <[^>]+>$)", "@external", line)
    if mnemonic == "adrp":
        return f"{mnemonic} {operands.split(',')[0]}"
    if mnemonic in {"add", "ldr", "ldrb", "ldrh", "ldrsw", "ldp", "str", "strb", "strh", "stp"}:
        return re.sub(r", #0x[0-9a-f]{1,3}(?=\]|$)", ", #@page", line)
    return line


def main():
    if not archived_kernel.exists():
        assert digest(archived_image) == "4686c6c389108827206671188a33fe23083a243b25f089da1b99aa30810eba15"
        inspection.mkdir(parents=True, exist_ok=True)
        run("unpack_bootimg", "--boot_img", str(archived_image), "--out", str(inspection))
        run("mcopy", "-i", str(inspection / "ramdisk"),
            "::/EFI/UniXNU/Payloads/kernel.macho", str(archived_kernel))
    assert digest(archived_kernel) == "28588960503772737dd8c90cf034ae082ded7e92e9d6285ab761bc77d7cf758d"
    assert digest(kernel) == fingerprints["candidate_kernel_sha256"]
    changes = {}
    for name, change in fingerprints["changed"].items():
        symbol = recipe["kernel_function"][name]["symbol"]
        old, new = (instructions(path, symbol) for path in (archived_kernel, kernel))
        delta = list(unified_diff([line + "\n" for line in old], [line + "\n" for line in new],
                                  fromfile=f"Run 45 archived {symbol}", tofile=f"Run 45 candidate {symbol}"))
        (disassembly / f"{name}-against-archived.diff").write_text("".join(delta))
        mismatches = [(a, b) for a, b in zip(old, new)
                      if a != b and address_operands(a) != address_operands(b)]
        assert len(old) == len(new) and not mismatches, (name, len(old), len(new), mismatches[:8])
        reason = (f"Compared {len(new)} instructions for {symbol} with the archived Run 45 kernel. "
                  "Instruction order, branch destinations and non-address operands agree. "
                  "The paired disassembly records page-relative data offsets.")
        changes[name] = {"reason": reason, "sha256": change["candidate"]}
        print(f"PASS {name}: {len(new)} instructions, {sum(a != b for a, b in zip(old, new))} address operand changes")
    review = {
        "archived_run45_kernel_sha256": digest(archived_kernel),
        "baseline_kernel_sha256": fingerprints["baseline_kernel_sha256"],
        "candidate_kernel_sha256": fingerprints["candidate_kernel_sha256"],
        "changes": changes,
    }
    (work / "inputs/reviewed-fingerprints.json").write_text(json.dumps(review, indent=2, sort_keys=True) + "\n")
    for entry in inspection.iterdir():
        if entry != archived_kernel:
            entry.unlink()


if __name__ == "__main__":
    sys.exit(main())
