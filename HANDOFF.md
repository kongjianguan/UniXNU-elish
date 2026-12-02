# UniXNU Elish 会话交接单（迁移至独立工作区）

生成时间：2026-12-03
前序完整会话：[88351d08-f267-4574-89c7-54bc26bbd69d](conversation://88351d08-f267-4574-89c7-54bc26bbd69d)（可直接在新会话中按需查阅）

---

## 1. 新工作区与关联仓库

- **本仓库（板级移植文档、规范、补丁记录与规格书）**：`/Users/he/workspace/git_repo/UniXNU-elish`
  - 根目录约束：[AGENTS.md](AGENTS.md)（已更新：确认镜像无误后允许 `fastboot flash`；WSL `build/` 顶到 15 GiB 红线自动清理；受保护 WSL 代码树哈希；双关门禁；主动检索 GitHub 与参考 iPadOS Code Wiki）。
  - 预检技能：[SKILL.md](.agents/skills/elish-release-preflight/SKILL.md)
  - 本地 31 GB 供体与历史 HIL 缓存已迁入 `.local/elish-display`（已在 `.gitignore` 中排除；原 `/Users/he/workspace/agentspace/.scratch/elish-display` 保留软链兼容旧脚本）。
- **独立 iPadOS `21H461` 上游逆向 Code Wiki**：`/Users/he/workspace/git_repo/iPadOS-21H461-wiki`
  - 已完成全部两波构建（共 27 篇文档 / 5,989 行 / 727 KB，涵盖 **17 个核心子系统** + 升级版 `docs/architecture.md` + 离线逆向手册 + 系统复盘），以及 4 份确定性机器生成目录（3,354 条 `dsc-21H461` 镜像、779 条 `J120` Jetsam、**31 个独立守护进程二进制 + 523 份 LaunchDaemons plist** 提取的 `daemons-entitlements.md`、供体哈希溯源）。
  - 全部通过 `verify_project_docs.py`、`lint_prose.py` 与 `git diff --check`，且已用真实 `securityd`、`keybagd`、`chronod`、`pkd`、`lsd`、`thermalmonitord`、`timed`、`BlueTool`、`lockdownd`、`locationd`、`mediaserverd`、`dietapplecamerad`、`amfid` 二进制完成服务端回填。
- **WSL 编译与受保护基线（`ssh -T Laptop-Misaka` -> `wsl -d Ubuntu`）**：
  - 受保护只读树（严禁修改）：
    - `/home/misaka/workspace/unixnu-elish-build/wt-b2-persist`（`HEAD = c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，干净）
    - `/home/misaka/workspace/unixnu-elish-build/UniXNU`（diff SHA-256 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，staged diff 为空）
  - `/home/misaka/workspace/unixnu-elish-build/build/` 当前已清理 `sprint-hil-09b`，总占用约 `13G`（低于 `15 GiB` 红线）。
  - 真机 `551038f4` 当前安全处于 Fastboot，Windows `C:\hil-staging\sprint-hil-25-manual\` 已清空。

---

## 2. 已落盘的良定义问题规格书与上游调研（下一会话直接审定后即可派 Codex 施工）

1. **Wi-Fi 自动连接良定义规格书**：[specs/wifi-autojoin-spec.md](specs/wifi-autojoin-spec.md)
   - 基于 `21H461` `wifid` + `CoreWiFi` + `MobileWiFi` + `IO80211` 完整反汇编与 Run 25a 解锁实测日志（`.local/elish-display/sprint-20261130/re-20261202/run25a-manual-usb-live.log`）。
   - 已彻底排除重复补丁误区，解释了 `service xpc mount 0/-1`（陈旧弱符号）与 `[wifi-ajprefs]` 零输出（`/dev/console` 被 `_disableConsoleOutput` 丢弃，必须走 `elish_ramoops_log` -> `COM12`），锁定 `wifid` 3 个精确用户态检查点及上游 `kmu1757/UniXNU-t970` 对照项。
2. **桌面小组件与 Safari 渲染良定义规格书**：[specs/widget-and-safari-rendering-spec.md](specs/widget-and-safari-rendering-spec.md)
   - 确认 Run 25a 桌面小组件仍为黑块，并静态证实 7 项具体缺陷（**W1** `NativeAdrenoMetalPlugin.mm:278-328` 缓存失败抑制 cache-optional 重试、**W2** `NativeBridgeMetalFrontend.mm:3442-3454` encoder 失败返回 stub 导致黑图入队、**W3** XR10 `550..555` 与 `dup2`、**W4** `BoPublish` 失败吞错与 `useResource` 空实现、**W5** `NativeTurnipDebug` 未接线、**W6** 上游 `UniXNU#247` + `AdrenoMetal#76/#77/#79`、**W7** `QuartzCore` `fc_framebuffer_fetch` 路径）。
3. **GitHub 上游 UniXNU 调研报告**：[notes/upstream-github-survey-2026-12-02.md](notes/upstream-github-survey-2026-12-02.md)
   - 汇总了 `kmu1757/UniXNU-t970`、`K1ym/wuji-gpu-addon-builder@3c68e07`、`UniXNU/UniXNU#247`、`UniXNU/AdrenoMetal#73-#79`、`UniXNU/Ath12kWifi#9/#13`、`FFT-infra/AdrenoMetal@6313e38f`、`Ken-u/UniXNU-rk3588-common@969e04b` 等高价值可复用补丁。
   - 已设置每日 `09:00` 后台定期巡检任务，后续增量更新将写入 `notes/upstream-github-watch.md`。

---

## 3. Sprint 2026-11-30 真机状态速查

- **已通过双关 + 真机 HIL 验证**：
  - Run 18b Unified RC、Run 19b 常驻 `AppleD5500`、Run 20 Haptics/Stylus、Run 23 PM8150B Haptics 主动驱动（`elish-haptics=2`）、Run 25a ALS 环境光 + `KTZ8866` 背光（其中 Wi-Fi 自动连接与桌面小组件经 12-02 晚间手测确认尚未解决，Safari 渲染待连网实测）。
- **尚未过关（不可直接合入日用版）**：
  - Run 21 Pogo IOHID（Stage 2 BLOCK + 实机端口断开）、Run 22 Venus 编码器 `AppleAVE2`（`HFI=0x21001 error=0x100e`，可对照 `Ken-u/UniXNU-rk3588-common@969e04b` `+0x3a8` 复核）、Run 24 Camera Stage-C0 CCI（`stage=-1 err=0xb02c`）、Run 25b Wi-Fi PCIe0（Stage 2 2 个 BLOCK：teardown BAR0 顺序 + 可能误清蓝牙共享 RPMh 投票）。
- **待合入确认项**：CPU 温控阈值上调至 `90 / 95 / 84 °C`（`CpuFreqProbe.cpp`）。

---

## 4. 新会话开场建议步骤

1. 在 Antigravity 中打开 `/Users/he/workspace/git_repo/UniXNU-elish` 工作区并阅读 `AGENTS.md` 与本文件。
2. 审定 [specs/widget-and-safari-rendering-spec.md](specs/widget-and-safari-rendering-spec.md) 与 [specs/wifi-autojoin-spec.md](specs/wifi-autojoin-spec.md) 的改动范围，决定是否连同温控 `90 / 95 / 84 °C` 一并派发 Codex 实施修复与双关预检。
3. 待上述三项（Wi-Fi 自动连接、桌面小组件、Safari 渲染）均真机实测通过后，再合流 Run 19b + Run 23 + Run 25a 生成无看门狗 `-nodog.img` 日用版，经终验确认无误后执行 `fastboot flash`。
