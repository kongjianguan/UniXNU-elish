# UniXNU-elish Progress Log

## [2026-12-12T04:18:00+09:00] P0-REPO-UNIFY — Done
- **Status**: `done` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS (12 nodes, Markdown synchronized)`)
- **Main Commits**: `253be03` (fence tri-state), `3dccc9e` (`open-app`), `9dd1256` (Wi-Fi autojoin) all verified in `main`; unified build recipe and evidence landed in `d39bb68`.
- **WSL2 Build Root (`/home/misaka/workspace/unixnu-elish-build`)**: Cleaned from `93.29 GiB` down to `7.62 GiB` (`du -sh`: `7.9G`, `< 10 GiB`).
- **Image Artifact**: `.local/images/unify-fence/unify-fence-debug-hil.img`
  - **Size**: `324,460,544` bytes
  - **SHA-256**: `60c9cdc88127099d40673174199512cf40c892558fd0f53826e74da1dd3bd077`
  - **Verification**: Android boot magic `ANDROID!`, Mach-O `cffaedfe` at `0x1000` (kernel SHA-256 `2d3f499371a9e3c635e75e5129cd88bfb0f913f79b8cc32373b536d7e3eb921d`), `[c3-fence]` at `0x191c5b` (2 lines), `publishFenceProgress` (2 lines), `-debug-hil` watchdog suffix verified.
- **Evidence**: `sprints/20261212/p0-repo-unify/REPORT.md`, `verification.txt`, `disk.txt`, `manifest.json`, `build-log.txt`.

## [2026-12-12T05:06:00+09:00] P0-WATCHDOG-AMFI — Done
- **Status**: `done` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS`)
- **AMFI Boot-Args A/B Root Cause**: `sprints/20261212/p0-watchdog-amfi/ab-probe.log` (`run_ab_probe.py`)
  - **S1** (`edb25-amfi-debug-hil.img`): `+15.0s` 枚举 `1209:0001 (CDC)` 并稳定响应 `EDB2 ping`（`buf_len=19519`）。
  - **S2** (`edb25-hot-args-debug-hil.img`, 含 `cs_enforcement_disable=1`): `+15.1s` 离开 `18d1:d00d` 后至 `150.7s` 超时无 CDC 枚举，确认 `cs_enforcement_disable=1` 导致卡死并已从 `scripts/build-debug-hil.sh` 与 `scripts/wsl/debug-hil-build.sh` 剥离。
- **Early Watchdog Verification**: `sprints/20261212/p0-watchdog-amfi/early-watchdog.patch` & `early-wdt-test.log` (`run_wdt_and_fence.py`)
  - 将看门狗提前至 `EARLY_BOOT` 初始化后，`watchdog-hang-test-debug-hil.img` 在 `+15.4s` 脱离 fastboot 并于 **`+73.8s`** 自动复位回到 `fastboot 18d1:d00d`（`551038f4`，`WDT_RETURNED_TO_FASTBOOT`）。
- **Evidence SHA-256**:
  - `sprints/20261212/p0-watchdog-amfi/ab-probe.log`: `321185a4dba3f52a5d1a5e05d89b324c734138b5c5ec0fba00f2d09ac1a8a69e`
  - `sprints/20261212/p0-watchdog-amfi/early-watchdog.patch`: `9b06262d4e1852483bd35bc168311769b6d072ff1c2dd08e6a4002355d283ebc`
  - `sprints/20261212/p0-watchdog-amfi/early-wdt-test.log`: `0d408ff7f0af0e29dc5e23f437e10e45043cc3c401f03ba183d4c40417570638`
  - `sprints/20261212/p0-watchdog-amfi/run_ab_probe.py`: `8f9242d0719f5fb679e06d0b1472a634cb53827b08f679439166c8e4c2b041f1`
  - `sprints/20261212/p0-watchdog-amfi/run_wdt_and_fence.py`: `727e62f75b5aa9f5f626103737923ff04e48a557fec9e05d52f0b8eb8300547c`
