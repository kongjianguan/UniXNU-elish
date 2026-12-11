#!/usr/bin/env python3
"""Force a NativeAdrenoMetal render pass attachment's MTLStoreAction to DontCare.

Byte-level, no rebuild. See .local/dag-bangdream/analysis/binary-patch-store.md.

What the patch does, in one sentence: the frontend reads the attachment's
`storeAction` property from the app's MTLRenderPassDescriptor and stores it into
the NmbPassAttachment that goes to the GPU runtime; the patch replaces that one
`str x0, [x22, #0x28]` with `str xzr, [x22, #0x28]`, so the value handed to the
runtime is the constant 0 = MTLStoreActionDontCare (Metal.framework
MTLRenderPass.h: MTLStoreActionDontCare = 0, MTLStoreActionStore = 1).

This patch is GLOBAL for the binary: every colour/depth/stencil attachment of
every pass is stored as DontCare, not only memoryless ones. Read the analysis
doc before flashing.

Every site is anchored by 32 bytes of surrounding code; the anchor must occur
exactly once in the whole file or the tool refuses to touch it.

Usage:
  patch_storeaction.py --input BIN --output NEW
  patch_storeaction.py --input BIN --output NEW --revert
  patch_storeaction.py --input BIN --check          # report state, write nothing
  patch_storeaction.py --list
"""

import argparse
import hashlib
import json
import os
import struct
import sys

# --- sites ------------------------------------------------------------------
# file offsets are valid for the build at
#   sha256 4aa30335016dfde11341bf37e03e48412fb6992b49059d8faea07436d278d3 (v0)
# Every other build of this bundle lays its code out differently; a site
# carries the anchor bytes so a wrong/other build is rejected, never mispatched.
SITES = [
    {
        "name": "render-pass-attachment-store",
        # -[NBMetalCommandBuffer renderCommandEncoderWithDescriptor:] ,
        # NativeBridgeMetalFrontend.mm:3466  out.store = a.storeAction
        "symbol_context": "-[NBMetalCommandBuffer renderCommandEncoderWithDescriptor:]",
        "anchor_offset": 0x4D9A4,
        # adrp x8,0x17ef000 / ldr x26,[x8,#0xb20] ("storeAction")
        #   / mov x0,x21 / mov x1,x26 / bl objc_msgSend
        #   / str x0,[x22,#0x28]   <- patched
        #   / adrp x8,0x17ef000 / ldr x1,[x8,#0xaf0]
        "anchor_hex": "08bd00d01a9145f9e00315aae1031aaa64325094c01600f908bd00d0017945f9",
        "patch_rel": 0x14,           # 0x4d9b8 - 0x4d9a4
        "original_hex": "c01600f9",  # str x0,  [x22, #0x28]
        "patched_hex": "df1600f9",   # str xzr, [x22, #0x28]   (0 = DontCare)
        "note": "str x0 -> str xzr: the attachment store becomes the constant 0",
    },
]

MAGIC_64 = 0xFEEDFACF


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def hexbytes(s):
    return bytes.fromhex(s)


def check_macho(data):
    """Cheap structural check: header, load commands, and __TEXT,__text bounds.

    This is not a substitute for otool; it is the check the tool itself can run
    so a truncated or mis-offset write never leaves the tool unnoticed.
    """
    problems = []
    if len(data) < 32:
        return {"ok": False, "problems": ["file shorter than a mach header"]}
    magic, cputype, cpusub, filetype, ncmds, sizeofcmds, flags, _res = struct.unpack_from("<IiiIIIII", data, 0)
    if magic != MAGIC_64:
        return {"ok": False, "problems": ["magic %#x is not MH_MAGIC_64" % magic]}
    off = 32
    text = None
    sig = None
    for _ in range(ncmds):
        if off + 8 > len(data):
            problems.append("load command table runs past EOF")
            break
        cmd, size = struct.unpack_from("<II", data, off)
        if size < 8 or off + size > len(data):
            problems.append("load command %d has size %d past EOF" % (cmd, size))
            break
        if cmd == 0x19:  # LC_SEGMENT_64
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", data, off + 24)
            if fileoff + filesize > len(data):
                problems.append("segment %s extends past EOF" % data[off + 8:off + 24].rstrip(b"\0").decode())
            nsects = struct.unpack_from("<I", data, off + 64)[0]
            so = off + 72
            for _i in range(nsects):
                sname = data[so:so + 16].rstrip(b"\0").decode()
                segname = data[so + 16:so + 32].rstrip(b"\0").decode()
                addr, sz, offset, _align, _reloff, _nreloc, _f = struct.unpack_from("<QQIIIII", data, so + 32)
                if segname == "__TEXT" and sname == "__text":
                    text = (addr, sz, offset)
                so += 80
        elif cmd == 0x1D:  # LC_CODE_SIGNATURE
            sig = struct.unpack_from("<II", data, off + 8)
        off += size
    if text is None:
        problems.append("no __TEXT,__text section")
    return {"ok": not problems, "problems": problems, "text": text, "code_signature": sig}


def state_of(data, site):
    """Return ('original'|'patched'|'unknown', offset_or_None)."""
    anchor = hexbytes(site["anchor_hex"])
    patched_anchor = bytearray(anchor)
    rel = site["patch_rel"]
    patched_anchor[rel:rel + len(hexbytes(site["patched_hex"]))] = hexbytes(site["patched_hex"])
    patched_anchor = bytes(patched_anchor)

    n_orig = data.count(anchor)
    n_patch = data.count(patched_anchor)
    if n_orig == 0 and n_patch == 1:
        off = data.find(patched_anchor) + rel
        if data[off:off + 4] == hexbytes(site["patched_hex"]):
            return "patched", off
    if n_orig == 1 and n_patch == 0:
        off = data.find(anchor) + rel
        if data[off:off + 4] == hexbytes(site["original_hex"]):
            return "original", off
    return "unknown(%d original anchors, %d patched anchors)" % (n_orig, n_patch), None


def apply_site(data, site, revert):
    anchor = hexbytes(site["anchor_hex"])
    rel = site["patch_rel"]
    src_hex, dst_hex = (site["patched_hex"], site["original_hex"]) if revert else (site["original_hex"], site["patched_hex"])
    # locate by anchor; for revert the anchor holds the patched bytes
    search = bytearray(anchor)
    search[rel:rel + len(hexbytes(src_hex))] = hexbytes(src_hex)
    search = bytes(search)
    hits = data.count(search)
    if hits != 1:
        raise SystemExit("REFUSED: %s: anchor matches %d times (must be exactly 1)" % (site["name"], hits))
    at = data.find(search)
    off = at + rel
    if data[off:off + len(hexbytes(src_hex))] != hexbytes(src_hex):
        raise SystemExit("REFUSED: %s: bytes at %#x do not match expected %s" % (site["name"], off, src_hex))
    out = bytearray(data)
    out[off:off + len(hexbytes(dst_hex))] = hexbytes(dst_hex)
    return bytes(out), off, hits


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="binary to read")
    ap.add_argument("--output", help="binary to write (must differ from --input unless --in-place)")
    ap.add_argument("--in-place", action="store_true", help="write back onto --input")
    ap.add_argument("--revert", action="store_true", help="restore the original bytes")
    ap.add_argument("--check", action="store_true", help="report the state of --input, write nothing")
    ap.add_argument("--list", action="store_true", help="print the patch table and exit")
    ap.add_argument("--force", action="store_true", help="overwrite an existing --output")
    ap.add_argument("--json", help="write a receipt (sha256 before/after, offsets) to this path")
    args = ap.parse_args()

    if args.list:
        for s in SITES:
            print("%-32s anchor %#x patch +%#x  %s -> %s  (%s)" % (
                s["name"], s["anchor_offset"], s["patch_rel"], s["original_hex"], s["patched_hex"], s["note"]))
        return 0

    if not args.input:
        ap.error("--input is required")

    data = open(args.input, "rb").read()
    before = sha256(data)
    macho_before = check_macho(data)

    receipt = {
        "input": os.path.abspath(args.input),
        "input_bytes": len(data),
        "sha256_before": before,
        "macho_before": macho_before,
        "sites": [],
    }

    if args.check:
        for s in SITES:
            st, off = state_of(data, s)
            print("%-32s %-28s %s" % (s["name"], st, ("%#x" % off) if off is not None else ""))
        print("sha256 %s  mach-o %s" % (before, "OK" if macho_before["ok"] else macho_before["problems"]))
        return 0

    out = data
    for s in SITES:
        out, off, hits = apply_site(out, s, args.revert)
        receipt["sites"].append({
            "name": s["name"],
            "context": s["symbol_context"],
            "file_offset": off,
            "vm_address": off,  # __TEXT,__text has fileoff == vmaddr in this bundle
            "bytes_before": s["patched_hex"] if args.revert else s["original_hex"],
            "bytes_after": s["original_hex"] if args.revert else s["patched_hex"],
            "anchor_hits": hits,
        })
        print("%s: %s at file offset %#x  %s -> %s  (anchor hits %d)" % (
            s["name"], "reverted" if args.revert else "patched", off,
            receipt["sites"][-1]["bytes_before"], receipt["sites"][-1]["bytes_after"], hits))

    # prove nothing else moved
    diff = [i for i in range(min(len(data), len(out))) if data[i] != out[i]]
    expected = 0
    for s in SITES:
        a = hexbytes(s["patched_hex"] if args.revert else s["original_hex"])
        b = hexbytes(s["original_hex"] if args.revert else s["patched_hex"])
        expected += sum(1 for x, y in zip(a, b) if x != y)
    print("differing bytes: %d (expected %d)" % (len(diff), expected))
    if len(diff) != expected:
        raise SystemExit("REFUSED: patched %d bytes, expected %d" % (len(diff), expected))

    macho_after = check_macho(out)
    receipt["macho_after"] = macho_after
    receipt["sha256_after"] = sha256(out)
    receipt["differing_bytes"] = len(diff)
    print("sha256 before %s" % before)
    print("sha256 after  %s" % sha256(out))
    print("mach-o after: %s" % ("OK" if macho_after["ok"] else macho_after["problems"]))

    if args.in_place:
        target = args.input
    else:
        if not args.output:
            ap.error("--output is required unless --in-place")
        target = args.output
        if os.path.exists(target) and not args.force:
            raise SystemExit("REFUSED: %s exists (use --force)" % target)
    if os.path.abspath(target) == os.path.abspath(args.input) and not args.in_place:
        raise SystemExit("REFUSED: --output equals --input (use --in-place)")
    with open(target, "wb") as f:
        f.write(out)
    receipt["output"] = os.path.abspath(target)
    print("wrote %s (%d bytes)" % (target, len(out)))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(receipt, f, indent=2)
            f.write("\n")
        print("receipt %s" % args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
