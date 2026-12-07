**Checks**
- `shasum -a 256 -c sha256-manifest.txt`: all 57 entries pass.
- Candidates: debug `8baf3a50...` and nodog `4af848b7...`; both are `199,307,264` bytes, below `201,326,592`.
- Boot header: `ANDROID!`, version 1, page size 4096, header size 1648, ramdisk size `197,132,288` bytes. Raw ESP hashes are `90583f6f...` and `b8734ddd...`, matching `pack-receipt.json`.
- ESP: FAT32 reports exactly 385,024 sectors and 197,132,288 bytes. The two mounted filesystems contain the same six payload files. `diff -rq` reports only `EFI/UniXNU/unixnu.toml` as different.
- Boot arguments: debug is 971 bytes with `elish-gui-probe-seconds=600` and `elish-debug=1`; nodog is 969 bytes with `0` and `0`. Both use `elish-hil-run=b2da7a000000041a`.
- Artifact cross-check: kernel `318411d6...`, gpuaddon `5f5836c1...`, trustcache `71f5fd2f...`, recipe `9bc0d8ce...`, adrenoprobed `5968f1c8...`, and NativeAdrenoMetal `bc1e5db1...` match the pack receipt, build receipts, and preflight reports.
- adrenoprobed: embedded bytes match `signed/adrenoprobed`; CDHash is `b69c9668...`; CodeDirectory page shift is 12; the signature is valid. Its entitlement blob is `c46c91ac...`, byte-for-byte equal to the certified Run 40 baseline. The Run 26 baseline has the same entitlement dictionary using an older XML serialization (`e26173b8...`), with no added keys.
- Trust cache: `b69c9668...` and `fbc86af0...` are present; old `f60d7fc2...` and `430b46ea...` are absent.
- `force-migration` has no boot-time call. The command is reachable only through the explicit request dispatcher, and `elish-debug=0` in nodog prevents `nativeElishDebugStart()` from creating the debug server.
- Stage 1 reports: both are `PASS (0 blocks)`. Protected-tree receipts remain clean with the required hashes; mount receipts report read-only mounts.

**BLOCK 1**
- The `force-migration` command leaks its `dlopen` handle on success and on the `dlsym` failure path. In `NativeElishDebug.mm:1157`, `dm` is loaded but never passed to `dlclose`; `nm` shows `_dlopen` and `_dlsym` imports with no `_dlclose` import. The debug daemon remains resident through `dispatch_main()` at `sources/NativeAdrenoProbeDaemon.cpp:43`, so repeated authenticated requests accumulate library references. The command should either load the framework once or release the handle on every exit path.

VERDICT: BLOCK (1 BLOCKs)