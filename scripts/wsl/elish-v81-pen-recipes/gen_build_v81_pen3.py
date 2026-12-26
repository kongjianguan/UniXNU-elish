#!/usr/bin/env python3
"""Generate build_v81_pen3.py: minimal surgical fix on proven v81-pen (kPenLiftJumpRaw=4800, 52ms grace, 2-step clean lift)."""
from pathlib import Path

SCRATCH = Path(r'C:\Users\he\.gemini\antigravity-cli\brain\64877d48-a6ac-4afa-bae0-a7f5d08b750f\scratch')
V81 = (SCRATCH / 'build_v81_pen.py').read_text(encoding='utf-8')

# 1. Raise kPenLiftJumpRaw 320 -> 4800 (600 px) and grace 48 -> 52 ms
assert "constexpr uint64_t kPenGlitchGraceMs = 48ULL;" in V81
assert "constexpr uint32_t kPenLiftJumpRaw = 320u;" in V81
v3 = V81.replace(
    "constexpr uint64_t kPenGlitchGraceMs = 48ULL;",
    "constexpr uint64_t kPenGlitchGraceMs = 52ULL;",
    1
).replace(
    "constexpr uint32_t kPenLiftJumpRaw = 320u;",
    "constexpr uint32_t kPenLiftJumpRaw = 4800u;",
    1
)

# 2. 2-step clean lift in sendPenReleaseLocked: ALWAYS send (tip=0, range=1) before (tip=0, range=0) if gPenTipDown
old_rel = (
    "    const uint64_t packed =\n"
    "        static_cast<uint64_t>(gLastPenX & 0x7fffu) |\n"
    "        (static_cast<uint64_t>(gLastPenY & 0x7fffu) << 15);\n"
    "    elishPenPublish(packed);"
)
new_rel = (
    "    const uint64_t base =\n"
    "        static_cast<uint64_t>(gLastPenX & 0x7fffu) |\n"
    "        (static_cast<uint64_t>(gLastPenY & 0x7fffu) << 15);\n"
    "    if (gPenTipDown) {\n"
    "        // Step 1: explicit tip-up while still in range so IOHIDEventDriver/PencilKit always closes the stroke\n"
    "        elishPenPublish(base | (1ULL << 58));\n"
    "    }\n"
    "    // Step 2: leave range\n"
    "    elishPenPublish(base);"
)
assert old_rel in v3
v3 = v3.replace(old_rel, new_rel, 1)

# 3. Output distinct v81-pen3 images & patch
v3 = v3.replace("elish-clpc-sched-power-v81-pen.patch", "elish-clpc-sched-power-v81-pen3.patch")
v3 = v3.replace("elish-clpc-v81-pen/", "elish-clpc-v81-pen3/")
v3 = v3.replace("elish-clpc-v81-pen-debug-hil.img", "elish-clpc-v81-pen3-debug-hil.img")
v3 = v3.replace("elish-clpc-v81-pen-nodog.img", "elish-clpc-v81-pen3-nodog.img")
v3 = v3.replace("PACKED_V81_PEN_HIL=", "PACKED_V81_PEN3_HIL=")
v3 = v3.replace("PACKED_V81_PEN_NODOG=", "PACKED_V81_PEN3_NODOG=")

out_p = SCRATCH / 'build_v81_pen3.py'
out_p.write_text(v3, encoding='utf-8')
print(f'WROTE {out_p} ({len(v3)} bytes)')
