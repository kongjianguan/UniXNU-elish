# Wi-Fi 自动加入修复重建配方与收据

2026-12-11 · 显示/EDB 镜像路径（`build-mainline-edb.sh` → `build-t970-wifi.py` → `pack_edb25_watchdog` 同规范打包）

## 输入

- WSL 独立副本：`/home/misaka/workspace/unixnu-elish-build/wifi-ajfix/wt`（`cp -al wt-b2-persist`，未触碰受保护树）
- 显示路径基线内核：`kernel.macho` SHA-256 `fb0626981d041884a51e0a1100d1d22bf3e7cd214160a72fb7fdcc93c40b3eda`（12-11 03:14 构建）
- 打包基线镜像：`usb-edb25-188m-boot-watchdog-debug-hil.img` SHA-256 `643ad5d9c60c56f321157fc62b9119347647acddc939a7792fd91c5ecf7de250`

## 副本内的源级改动

1. `package/T970WifiNet.cpp`：`0f32ed57…` → R45 交付版 `1efc7056…`（来源 `build/sprint-hil-45-metrics-900-fail-closed/sources/package/T970WifiNet.cpp`，即 `build-run44-kernel.py` 记录的同一文件）。
2. `tree/kits/elish/KeyStoreProbe.cpp`（装配自 `UniXNU-elish-v2/package/KeyStoreProbe.cpp`）：`fda37798…` → R45 版 `f1f0ca69…`，末尾追加 6 行 shim：`elish_ramoops_enqueue(text)` 转发 `elish_ramoops_log(text)`。
3. `build/prepare-kernel-offline.py`：`elish_debug_device.inc` 来源改为 R45 xnu-work 中的现存文件 `/home/misaka/workspace/unixnu-elish-build/wt-b2-persist/build/elish-v2/ipados-17.7.11-21H461/elish-v2/tree/.cache/xnu-work/bsd/kern/elish_debug_device.inc`（显示线程 11:32 重构后原引用路径已失效）。

完整 diff 见本目录 `wifi-ajtrace-rebuild.patch`。

## 构建

```
systemd-run --user --unit=ajfix-build2 \
  --working-directory=/home/misaka/workspace/unixnu-elish-build/wifi-ajfix \
  bash build-wifi-ajfix.sh
```

`build-wifi-ajfix.sh` = `wt-b2-persist/build/build-mainline-edb.sh` 的副本，`device` 指向独立副本；unshare 内对 `UniXNU`、`UniXNU-elish-v2`、`refs`、`wt-usb-dwc3`、`wt-b2-periph` 仍按原脚本只读绑定。注意 WSL 用户级 systemd unit 会随最后一个 WSL 会话结束被回收，构建期间需保持一个 `wsl.exe -e sleep …` 会话。

产物：`wt/build/elish-v2/ipados-17.7.11-21H461/elish-v2/kernel/kernel.macho`
SHA-256 `e0a1cedb6026618abbd7776c02f1eac9d5895fa265dac861abc9612537479f9a`，127,324,160 字节（与基线内核等长）。

## 打包

`pack-wifi-ajfix.py`：`unpack_bootimg --format=mkbootimg` 取参数 → 从基线 FAT 提取文件清单 → 替换 `EFI/UniXNU/Payloads/kernel.macho`、`unixnu.toml` args 行追加 ` t970-wifi-ajtrace=1` → `mformat -C -F -T 385024 -v ELISHESP -N 53484e47` 重建 FAT → `fsck.fat -n` → `mkbootimg` → 往返校验（bootimg 参数、外层 kernel、TOML、FAT 清单逐一比对）。

产物收据（`offline-pack.json`）：镜像 `usb-edb25-wifi-ajtrace-debug-hil.img`，SHA-256 `1fb7a4e1ece3e914c1c7dac6ea03965bf1ead879363119456e88ddecddac201f`，199,307,264 字节；gpuaddon `358ea5e0…`、trustcache、ADT、scratch-data 与基线逐字节相同。

## 离线验证原文

见 `verify-wifi-ajtrace.txt`：

- (a) `wifi-ajtrace` 字符串：新镜像 6 处 / 188m 基线 0 处 / R45 交付 11 处（差 5 条为 R45 系 XNU 补丁的接口态探针，见 REPORT）。
- (b) args 行 `smp=1 t970-wifi-ajtrace=1`：新镜像 1 处 / 基线 0 处。
- (c) `rssi_bounds{1,-100,-20,-75}` 16 字节常量：新镜像 1 处 / 基线 0 处 / R45 交付 1 处。

## 受保护树完整性

构建后 `git -C wt-b2-persist status --porcelain` 为空；原树 `kernel.macho`（`fb062698…`）、`libT970Wifi.a`（`4b0875cf…`）、`T970WifiNet.late.o` 的 SHA-256 与 mtime 均为 12-11 03:14 构建原状（副本内所有写入落在新 inode）。
