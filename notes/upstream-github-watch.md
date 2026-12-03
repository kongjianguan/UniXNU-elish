# Upstream GitHub Watch Log (`UniXNU-elish`)

Rolling daily diff log compared against the baseline snapshot in [upstream-github-survey-2026-12-02.md](file:///Users/he/workspace/git_repo/UniXNU-elish/notes/upstream-github-survey-2026-12-02.md) (captured `2026-12-02T15:56Z`).

---

## 2026-12-03

Checked at `2026-12-03T01:01Z` across all 12 official `UniXNU` repositories, 12 tracked `elish`/SM8250 community repositories, fork trees, and GitHub repository search (`UniXNU`, `elish`, `sm8250`, `AdrenoMetal`, `Ath12kWifi`, `metal2vulkan`, `QcaBluetooth`, `GopFramebuffer` pushed `>= 2026-12-02`).

### New Activity After `2026-12-02T15:56Z`

1. **`leoforney/AdrenoMetal` (`cynix` branch) — Worth Cherry-Picking for `elish` (`21H461`)**
   - Commit: [`8f685ee85b`](https://github.com/leoforney/AdrenoMetal/commit/8f685ee85b898fdb2fe322acda3c632ca971003f) (`2026-12-02T22:55:42Z`): `frontend: compute block-compressed row counts in replaceRegion and getBytes`
   - What changed: Adds `pixelFormatBlockHeight()` in `NativeBridgeMetalFrontend.mm` for BC1–BC7 (`130..153`, height 4), EAC/ETC2 (`170..180`, height 4), and ASTC (`186..236`, heights 4/5/6/8/10/12), dividing `r.size.height` by block height (`(r.size.height + bh - 1) / bh`) when computing `length` / `bytesPerImage` in `replaceRegion` and `getBytes`.
   - Reusability verdict for `elish` (`21H461`): **Directly cherry-pickable** into `drivers/AdrenoMetal/NativeBridgeMetalFrontend.mm`. Without this, compressed texture uploads/readbacks (heavily used by Unity/iPadOS games and UI assets) multiply `bytesPerRow` by pixel height instead of block-row count, over-reading 4x–12x past guest buffers.

2. **`steelbrain/metal2vulkan` (upstream parent of `UniXNU/metal2vulkan`) — Reference Only**
   - Commits (`2026-12-03T00:23Z`–`00:25Z`, pushed `00:46:42Z`): [`15898e612e`](https://github.com/steelbrain/metal2vulkan/commit/15898e612e421cefde8640b25c2c7cdc74f7e442), [`c50fd04219`](https://github.com/steelbrain/metal2vulkan/commit/c50fd042193fe9d469d0fe3e840b1d7e2b030ca5), [`082248f947`](https://github.com/steelbrain/metal2vulkan/commit/082248f9479eb52010bc04a3b6fffe746a638c41), [`a3fb852de3`](https://github.com/steelbrain/metal2vulkan/commit/a3fb852de399786ae4ec7161df1e1f1ac16ea97d), plus 16 translator/conformance commits.
   - What changed: Adds `drawIndexedPatches` tessellation support, in-place heap texture buffers (`a3fb852de3`), and translator bounds/branch/store-coalescing fixes. Not yet merged into `UniXNU/metal2vulkan` (`2026-12-01`).
   - Reusability verdict for `elish` (`21H461`): **Reference only** until `elish` upgrades from `AdrenoMetal` `c9ebd2fb` to `metal2vulkan` v2 (`SubmitManifest`).

3. **Official `UniXNU` PRs & `Allenwdk/UniXNU-uke` & Other SM8250 Repos — Not Actionable / Docs Only**
   - [`UniXNU/NativeMetal#64`](https://github.com/UniXNU/NativeMetal/pull/64) (open, created `2026-12-02T17:02:30Z`): Adreno 740/750 & Cyberpunk 2077 fixes on `2077` branch — **Not reusable** (`NativeMetal` has no Adreno 650 backend).
   - [`UniXNU/LLM-Docs#8`](https://github.com/UniXNU/LLM-Docs/pull/8) (open, updated `2026-12-02T17:06:30Z`): Records `NativeMetal` `#61`–`#64` and `Adreno740` `#33`–`#34` macOS verification — **Reference only**.
   - [`Allenwdk/UniXNU-uke@bd38a84149`](https://github.com/Allenwdk/UniXNU-uke/commit/bd38a841496a1e2359e1d00f33b4459f5b92623b) (`2026-12-02T17:16:30Z`): Updates `porting.toml` status to `device-verified` for SM7675 keyboard-cover auth and backlight — **Not reusable** (`elish` uses USB1 Pogo + KTZ8866).
   - [`yecw/UniXNU-kebab-4k@d8a47852a4`](https://github.com/yecw/UniXNU-kebab-4k/commit/d8a47852a479e39ed6df4ebb4bab0b5166afafa4) (`2026-12-02T18:41:39Z`): Docs-only commit following repo rename from `UniXNU-kebab`; [`yecw/UniXNU-kebab-ios16`](https://github.com/yecw/UniXNU-kebab-ios16) (`pushed_at=2026-12-02T17:58:26Z`, last commit `15cd6d4f00` at `15:53:49Z`, iOS 16.7.16 notes); [`ht94911/UniXNU-cas`](https://github.com/ht94911/UniXNU-cas) (`pushed_at=2026-12-02T20:27:33Z`, head `5cba1411b7` from `2026-10-26`, XNU untested) — **Skip**.
   - All other tracked `UniXNU/*` org repos (`UniXNU/UniXNU`, `AdrenoMetal`, `metal2vulkan`, `Ath12kWifi`, `QcaBluetooth`, `GopFramebuffer`, `ArmCpu`, `UniXNU-sheng`, `DarwinBoot`, `QcomDwc3`) and community repos (`kmu1757/UniXNU-t970`, `rui12366B/UniXNU-gts7xlwifi`, `crystalWinter666/UniXNU-elish`, `crystalWinter666/uefi-elish`, `hpadmx/UniXNU-elish`, `AnRainStu/UniXNU-elish`, `FFT-infra/UniXNU-alioth`, `FFT-infra/AdrenoMetal`, `FFT-infra/UniXNU-sm8250-common`, `K1ym/wuji-gpu-addon-builder`, `Ken-u/UniXNU-rk3588-common`): **No new commits, PRs, or issues after `2026-12-02T15:56Z`**.

### Newly Surfaced SM8250 `21H461` Repo (Just Before `15:56Z` Baseline, Not in `2026-12-02` Survey)

- [`moluanshanhe/UniXNU-tb371fc-hajimi`](https://github.com/moluanshanhe/UniXNU-tb371fc-hajimi) (pushed `2026-12-02T14:27:03Z`, Lenovo TB371FC / SM8250 / iPadOS `21H461`):
  - [`bba7b63e18`](https://github.com/moluanshanhe/UniXNU-tb371fc-hajimi/commit/bba7b63e18fde97029d5e3fb25a893759762bde6) (`2026-12-02T14:26:58Z`): Fixes Bluetooth A2DP audio by extending XNU `bsd/kern/kern_priv.c` (`patches/xnu/j716f-bluetooth-runtime-mount.patch`) so `bluetoothd` (UID 501) and `audiomxd` (`_coreaudiod`, UID 202) are permitted to create Skywalk user pipes / low-latency channels (`nxprov_create()`) instead of failing with `EPERM`; also adds `kRssiBounds = 106` and `J716fWifiScan*` helpers in `package/wifi/J716fWifiNet.cpp`, plus `21H461` AppSync patches.
  - [`40778de47f`](https://github.com/moluanshanhe/UniXNU-tb371fc-hajimi/commit/40778de47f6c3466f0d8bfaf5786c980da8fd301) (`2026-12-02T10:02:19Z`): Updates `scripts/patch-tb371-bluetoothd-ios17.py` to bypass `kern.hv_vmm_present` (`0x10037792c`) and fix LE random address refresh on `21H461`.
  - Reusability verdict for `elish` (`21H461`): **Worth cross-checking** `kern_priv.c` Skywalk privilege grant when verifying Bluetooth A2DP audio on `elish` `21H461`, and `kRssiBounds` (`106`) if `wifid` queries RSSI bounds.
