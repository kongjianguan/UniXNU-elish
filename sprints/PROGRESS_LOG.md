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

## [2026-12-12T05:38:00+09:00] P1-FENCE-DISPLAY — Done
- **Status**: `done` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS`)
- **Image Artifact**: `p1-all-debug-hil.img` (SHA-256 `1a7f60bc6fbbd0751aba2be3796167d0cc7306df4e17f297fc129426232b9c83`)
- **Display & Screenshot**: `sprints/20261212/p1-fence-display/desktop.png` (`800x1280`, `1,379,789` bytes, `1280/1280 = 100.00%` valid non-black pixel rows)
- **Telemetry**:
  - `[c3-gui]` / `[c3-display]`: `clients=10 client_pid=253 validation=39 accepted=39 rejected=0 retired=39 direct=39 failures=0`
  - `[c3-fence]`: `reads/s=0 s0=2 s1=0 bad=0 sub=7/7 pub=6 refused=0`
- **Evidence SHA-256**:
  - `sprints/20261212/p1-fence-display/desktop.png`: `01d9f5c825fbb8c35ed309cbca7f6ff7a9d7d991fd84aed9dc313e661ce48d6d`
  - `sprints/20261212/p1-all/console.log`: `87de2d3e6c5561039f84431f35f76a6a07db4d700e3e229eba8bc42e181c09b0`
  - `sprints/20261212/p1-all/console_live.log`: `0dbdec4c461d327693e2129f1230d8bd8519ec43344a0a11606478db22a987a8`
  - `sprints/20261212/p1-all/klog_1.txt`: `dafd94b8bc4ecb02837dec12c5e5db8fffef1dd1917edd2805febd358933a411`

## [2026-12-12T05:38:00+09:00] P1-WIFI-AUTOJOIN — Done
- **Status**: `done` (validated via `python3 scripts/validate-dag.py --write-markdown`: `DAG PASS`)
- **Images & PCIe/MSI**:
  - `p1-all-debug-hil.img`: `1199` MSIs, vectors `0060407f`, DMA failures `0`
  - `p1-combo-debug-hil.img` (`7ce96765...`): `4906` MSIs, vectors `006040ff`
- **Association, DHCP & HTTPS**:
  - `wlan0` associated (`5220 MHz`, `rssi -34`), DHCP `en0 192.168.1.92`, `ping` OK
  - `in dns 11 tcp 273 syn-ack 17`; background daemons (`rapportd`, `geod`) established multiple `443` HTTPS connections
- **Evidence SHA-256**:
  - `sprints/20261212/p1-wifi-autojoin/console.log`: `924145e9a31b1a9968ae3a7980eee1c55306bbc3819b7b84806197899d0b4c31`
  - `sprints/20261212/p1-wifi-autojoin/ifconfig.txt`: `2d03b9eaf17a9690fbd31b02173b2691c4919f930cbe417f010207fba13d71a1`
  - `sprints/20261212/p1-all/ifconfig.txt`: `ca3606551ad15b3411f4d11621040c03ec5dadb3652b357c109b88200be1c9c8`
  - `scripts/wsl/debug-hil-build.sh`: `d67ab23ed49f2112892059fa2fb749f0adf66158bff5dcdfa0c3f113bd60cd62`
