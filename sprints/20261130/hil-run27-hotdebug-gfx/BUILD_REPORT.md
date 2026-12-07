# Run 27b-fast hot-debug graphics build (Fast-Iteration Tier)

December 3, 2026. This Run 27b-fast build closes all 7 non-Widgets BLOCK findings from Stage 2 Round 1 (`BLOCK 1, 2, 3, 4, 6, 7, 8`), adds live framebuffer capture (`screenshot`, `screenshot-crop`) and HID input injection (`tap`, `swipe`, `key`) under `ELISH_DEBUG_HIL` + `elish-debug=1`, and removes all persistent Data APFS write/delete/migration changes from `kern_exec.c` and `unixnu.toml` to comply strictly with the Fast-Iteration Tier policy in `AGENTS.md`. The previously staged Widgets migration changes (with BLOCK 5 fixed) are archived separately in `pending-stage2-widgets-data-migration.patch` and are not applied to this image.

The Clang 24 build and macOS strict 4096-byte codesign checks passed with zero warnings, zero DIT instructions, and zero unresolved imports. The original Stage 1 verifier (`verify-release-invariants.py`) exited `0` with `PASS (0 blocks)` across **685** checks against Run 26 Round 3 and the original `21H461` donor cache.

## Image identity

| Artifact | SHA-256 |
| --- | --- |
| `elish-v2-b2-persist-v4-sprint-hil-27-hotdebug-gfx-debug-hil.img` | `a2969f4187d89a8ed3ef60ba2f54b4941684dc1e085856c66c4f551e7415f2bb` |
| Run 26 Round 3 baseline image | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` |
| Run 26 Round 3 baseline recipe | `1bcf1d8387794aaba2a9e9a1696bf8a099fc0e739bd116646f7e3969ae1a7768` |
| `release-recipe.toml` | `543961ad45b3dd28768f000bd7228ab3de4afd74662e67b214617126b82d1392` |
| `build-receipt.json` | `1989eccac12170b1c5178f0bfef70a37be8163117ec26bcf66342f32083997f6` |
| `pack-receipt.json` | `a922a08887202ae41aa0c0f0fdf832c58dea1afa00a4d713128dab40380a0e93` |
| `kernel.macho` | `45d89a0c4d51afde2f6d165d2f6b205ddd8951d7e888ce5dc8738c1d3e324c63` |
| `kernel.macho.gpuaddon` | `7a6a8be8f354180eb54a5f61aaa5cb08913481a7d6a79e07b31310bb967974fa` |
| `kernel.macho.trustcache` | `bee13e3c29d0927f6da4e2ae4753a800a4cbdae037dfc5720730e1252d63988f` |
| Signed `NativeAdrenoMetal` | `c5e35735d7d41225898dc58d2148ae276b2cf12ec819380389491e0edd092282` |
| Signed `adrenoprobed` | `51414db18c4d135948c985fb49f7fae88382707e2970225c73088abb57d32300` |
| `board.toml` | `23cbca4f266d848317626810e00e6337db09b61d3189ce304c29f217d8354b59` |
| `unixnu.toml` | `66103c243b2785752a408a6938c144020591e2c0c6efc6aa48cd745d3c5ea66d` |
| FAT payload | `5b8e365ae09b3e5a39c11dc3ef9f2ce4e410d8db687301adb84bd688e00d0805` |
| DarwinBoot | `c76e9f0bd0377f077e07899a748d480fa06af16c2d23dd6e9290dff1b9802a58` |

| Executable | Run 26 CDHash | Run 27b-fast CDHash | CodeDirectory page bytes |
| --- | --- | --- | --- |
| `org.blu-sharky.NativeAdrenoMetal` | `430b46ea233b9d93928c048a046b25867760784c` | `4af305b30b17ec86b1d5c85ed2d01377b0a3792f` | 4096 |
| `org.blu-sharky.adrenoprobed` | `11009900fee2780b253d1cfb520a4199d28bc61c` | `33460cdfa6b43bce3d02d90ee807a8252b44251e` | 4096 |

The packed addon contains 81 entries. The signed launchd job and cache, Turnip dylib, ADT, and Data seed match Run 26 byte for byte. Canonical owner trust module index `4` contains the two replacement CDHashes; all other owner trust modules match Run 26. `signed/adrenoprobed-entitlements.plist` matches all five baseline entitlements.

The packed boot arguments total **971 bytes** (`<= 1000` bytes). `elish-debug=1` is present, `staged-apps=1` is absent, `elish-gui-probe-seconds=600`, `elish-hil-run=b2da7a0000000027`, and `memory-outside-floor=2836M`.

## Fast-Iteration Tier compliance

- `kern_exec.c` is restored verbatim to Run 26 Round 3 except for the 4-line `#if defined(ELISH_DEBUG_HIL) && ELISH_DEBUG_HIL` include of `elish_debug_device.inc` before `native_owner_data_prepare`.
- Zero changes to persistent Data APFS writes, deletes, or migrations (`native_staged_apps_prepare` and `native_ls_store_drop` are untouched from Run 26, and `staged-apps=1` is removed from `unixnu.toml`).
- Zero changes to UFS storage/persist bounds, PMIC, power rails, or PCIe low-level control. All 6 changed controlled kernel fingerprints (`bo_publish_selector_19`, `ufs_persist_uses_guard`, `wifi_op12_tkip_and_wpa1`, `launchd_mount_order`, `mounts_prepared`, `union_readonly`) were verified via per-function disassembly diffs to contain only relocation offset shifts (and `+4` `__LINE__` immediates in `launchd_mount_order`).

## Stage 2 Round 1 BLOCK resolutions

- **BLOCK 1 (Wi-Fi TCP mutual authentication + encryption)**: Replaced plaintext `AUTH <token>` with binary `EDB2` mutual-authentication handshake using `auth_key = SHA256(token)` (never sending the raw token on the wire). Client sends 16B `client_nonce`; tablet replies with 16B `server_nonce` + `HMAC-SHA256(auth_key, "srv"||client_nonce||server_nonce)`; client verifies server MAC in constant time before sending `HMAC-SHA256(auth_key, "cli"||client_nonce||server_nonce)`. Directional AES-256-CTR + HMAC-SHA256 (Encrypt-then-MAC) keys (`c2s-enc`, `c2s-mac`, `s2c-enc`, `s2c-mac`) encrypt and authenticate every TCP record using native CommonCrypto (`<CommonCrypto/CommonHMAC.h>`, `<CommonCrypto/CommonCryptor.h>`) in `NativeElishDebug.mm` and `ctypes` `/usr/lib/libSystem.B.dylib` (`CCCryptorCreateWithMode`) with pure-Python fallback in `elish_dbg.py`. Verified via `python3 elish_dbg.py --self-test` (NIST SP 800-38A F.5.5 vectors, loopback handshake, wrong-server-MAC rejection, tampered-ciphertext MAC rejection).
- **BLOCK 2 (USB disconnect `EPIPE -> SIGPIPE` termination)**: `elish_debug_device.inc` returns `ECONNRESET` (never `EPIPE`) on stale USB link generation and enforces explicit generation binding (`ELISH_DEBUG_BIND_EPOCH`) under `elish_debug_device_lock` before and after `uiomove`. Both `NativeAdrenoProbeDaemon.cpp` (`main()`) and `NativeElishDebug.mm` (`nativeElishDebugStart()`) ignore `SIGPIPE`.
- **BLOCK 3 (CDC DTR reopen stranding bulk OUT)**: `QcomDwc3.cpp` checks `!g.endpoints[kBulkOut].active` inside `armRx()` and rearms bulk OUT on both DTR drop (after `resetDataStream()`) and DTR assert whenever the device is configured, unstalled, and inactive, preserving the existing TRB transfer fence.
- **BLOCK 4 (`release-recipe.toml` daily variant isolation)**: Restored `[boot_args.variant."-nodog.img"]` (`elish-gui-probe-seconds=0`, `elish-debug=0`), scoped `[boot_args.variant."-debug-hil.img"]` (`elish-debug=1`), marked `boot_args.consumer.elish-debug` as `optional = true` with `variant_only = "-debug-hil.img"`, and tagged debug binary rules with `debug_variant = "-debug-hil.img"`.
- **BLOCK 5 (Widgets migration deferred)**: Fixed the `ENOENT` directory-count bug and archived the Widgets migration separately in `pending-stage2-widgets-data-migration.patch` for future Strict Dual-Gate review; excluded from Run 27b-fast.
- **BLOCK 6 (Safari `commitAndWaitUntilSubmitted` UI stall risk)**: Reverted `commitAndWaitUntilSubmitted` in `NativeBridgeMetalFrontend.mm` to the Run 26 non-blocking implementation while retaining `MTLResourceUsageSample`, plural `useResources` overloads, and `-[NBTexture iosurfacePlane]`.
- **BLOCK 7 (Plural `useResources` null array dereference)**: Added `if(!count || !resources)return;` guards to all three plural `useResources` overloads (compute and both render variants).
- **BLOCK 8 (`OSLog` ARC initializer double-release)**: Declared typed Objective-C category `NSObject (ElishPrivateLoggingSupport)` for `-initWithSource:` and `-initWithLiveSource:` in `NativeElishDebug.mm`. Disassembly of signed `adrenoprobed` confirms `_objc_alloc` flows directly into `-[x0 initWithLiveSource:]` / `-[x0 initWithSource:]` with zero `_objc_claimAutoreleasedReturnValue` and zero redundant release of the pre-init receiver.

## New hot-debug capabilities (`ELISH_DEBUG_HIL` + `elish-debug=1`)

- **Live framebuffer capture (`screenshot [scale=2|4]`, `screenshot-crop <x> <y> <w> <h>`)**: `ELISH_DEBUG_SCREENSHOT` ioctl on root-only `0600` `/dev/elish_dbg` calls `elish_debug_capture_screen()` in `ElishUfs.cpp`, which invokes `native_legacy_direct_snapshot()` on `NativeLegacyDisplay`'s `IOWorkLoop` gate (race-free for both DPU direct scanout and GOP boot framebuffer), converts BGRA to RGB24 row-by-row with a small row buffer (zero large kernel allocations), and copies out to `adrenoprobed`. `NativeElishDebug.mm` compresses via `zlib` (`compress2`), and `elish_dbg.py` decodes and writes standard 8-bit RGB `.png` files using only Python stdlib (`zlib` + `struct`).
- **Virtual touch and key injection (`tap <x> <y> [hold_ms]`, `swipe <x1> <y1> <x2> <y2> [dur_ms]`, `key <power|volup|voldown> [hold_ms]`)**: `ELISH_DEBUG_TOUCH` and `ELISH_DEBUG_KEY` ioctls call `elish_debug_inject_touch()` (queuing `ElishTouchFrame` into `elishTouchQueueFrame()` in native `0..1599 x 0..2559` coordinates with non-colliding contact id `9` and high lifetime) and `elish_debug_inject_key()` (maintaining separate `debugButtons` ORed with hardware `buttons` on `NativeHidInput`'s `IOWorkLoop`).
- **Sandbox exec exemption and `devfs` readiness retry**: `security/mac_vfs.c` `t970_service_exec_exempt()` exempts `/private/var/ngpu/bin/adrenoprobed` from `Sandbox` `mpo_vnode_check_exec` when `ELISH_DEBUG_HIL` and `elish-debug=1` are active. `elish_debug_device_start()` caches its `cdevsw` major and returns `EAGAIN` when called before `devfs_ready`, while `runUsbCdcProbe()` retries every ~100 ms until `devfs_make_node` succeeds, logging `[elish-debug] devfs /dev/elish_dbg ready` and the first 4 `[elish-debug] open pid=<pid> rc=<err>` events via `elish_ramoops_enqueue`.

## Protected inputs and storage

| Check | Verified value |
| --- | --- |
| `wt-b2-persist` HEAD | `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` |
| `wt-b2-persist` status | Clean before and after build, pack, and Stage 1 |
| `UniXNU` unstaged binary diff SHA-256 | `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd` |
| `UniXNU` staged binary diff SHA-256 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| WSL `build/` total usage | `11448995840` bytes, 10.66 GiB (`<= 15 GiB`) |
| Windows `C:` WSL VHDX compressed size (`GetCompressedFileSizeW`) | `183062495232` bytes, 170.49 GiB (`<= 220 GiB`) |
