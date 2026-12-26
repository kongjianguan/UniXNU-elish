#!/usr/bin/env python3
"""Generate build_v87_kernel.py from proven build_v83_iauth_kernel.py:
- Keeps 100% proven 8-OPP Adreno 650 GPU table (305..670 MHz @ lvl=320, zero gx=80 / zero ust / zero flt).
- Keeps ALL v83-pen4 stylus zero-tail, CLPC/PSCI/IFPC, 8x CS35L41, FastCharge-v2, and Anti-Cheat invariants.
- Expands kern_exec.c k_targets[] with iCloud Photos/Drive/Stream/Reminders/CalDAV daemons:
  cloudphotod, assetsd, photolibraryd, mstreamd, fmfd, remindd, dataaccessd.
"""
from pathlib import Path

SRC = Path('/mnt/c/Users/he/.gemini/antigravity-cli/brain/64877d48-a6ac-4afa-bae0-a7f5d08b750f/scratch/build_v83_iauth_kernel.py')
DST = Path('/mnt/c/Users/he/.gemini/antigravity-cli/brain/64877d48-a6ac-4afa-bae0-a7f5d08b750f/scratch/build_v87_kernel.py')

txt = SRC.read_text(encoding='utf-8').replace('\r\n', '\n')


def rep(old: str, new: str, label: str):
    global txt
    cnt = txt.count(old)
    assert cnt == 1, f'Anchor mismatch ({cnt}) for {label}'
    txt = txt.replace(old, new, 1)


rep(
    "WORK = Path('/tmp/elish-v83-iauth-build')",
    "WORK = Path('/tmp/elish-v87-build')",
    'workdir',
)

rep(
    r'''    '\t\t"AuthKitUIService", "cdpd", "cloudd", "bird", "apsd",\n'
    '\t\t"ind", "familycircled", "identityservicesd", "mobileactivationd",\n''',
    r'''    '\t\t"AuthKitUIService", "cdpd", "cloudd", "bird", "apsd",\n'
    '\t\t"cloudphotod", "assetsd", "photolibraryd", "mstreamd", "fmfd",\n'
    '\t\t"remindd", "dataaccessd",\n'
    '\t\t"ind", "familycircled", "identityservicesd", "mobileactivationd",\n''',
    'kern_exec k_targets icloud full suite',
)

rep(
    "out_hil = REPO / '.local/images/elish-clpc-v83-iauth-kbase/elish-clpc-v83-iauth-kbase-debug-hil.img'",
    "out_hil = REPO / '.local/images/elish-clpc-v87-kbase/elish-clpc-v87-kbase-debug-hil.img'",
    'kbase output path',
)
rep(
    "print(f'PACKED_V83_IAUTH_KBASE_HIL={out_hil} sha256={sha_hil}')",
    "print(f'PACKED_V87_KBASE_HIL={out_hil} sha256={sha_hil}')",
    'kbase print tag',
)

DST.write_text(txt, encoding='utf-8')
print(f'WROTE {DST} ({len(txt)} bytes)')
