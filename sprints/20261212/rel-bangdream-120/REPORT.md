# REL-BANGDREAM-120 真机验收

2026-12-12，时间采用测试主机的 UTC+08:00。设备为 Xiaomi Pad 5 Pro `elish`，序列号 `551038f4`，系统为 iPadOS 17.7.11（21H461）。本次使用带看门狗的 `p2-v11-debug-hil.img` 临时启动，保留原启动分区。节点状态为 **BLOCKED**。

## 300 秒游戏测试

18:04:13 至 18:09:13，`com.bilibili.star` 从启动到采集结束均为 PID 262，150 次进程采样和窗口前后的独立进程查询一致。游戏进程运行时间达到要求。进入应用后持续黑屏，未看到账号登录界面。

| 检查 | 要求 | 实测 | 判定 |
| --- | --- | --- | --- |
| 系统启动与恢复 | 设备身份匹配，进入系统并回到 fastboot | 18:04:12 收到 `pong`，18:10:33 确认 `551038f4` 返回 fastboot，USB `18d1:d00d` | PASS |
| 连续运行 | 至少 300 秒 | 同一 PID，最后一次进程采样为 300.367 秒，串口窗口 300.500449 秒 | PASS |
| 显示帧率 | 至少 116 FPS | 4,355 次显示完成，14.4925 FPS | FAIL |
| 平均帧间隔 | 不超过 8,600 微秒 | 68,991 微秒 | FAIL |
| 帧间隔 p99 | 不超过 12,000 微秒 | 266,103 微秒 | FAIL |
| 登录画面 | 看见账号登录界面 | 前两张为解锁过渡，其余 148 张全部为黑屏 | FAIL |
| 三款音游 | 十指触控和 BGM 同时运行，零断音 | 设备缺少三款测试应用，未取得十指和音频的同步记录 | BLOCKED |
| 混合负载 | 连续 30 分钟零崩溃 | 当前看门狗窗口 420 秒，缺少单次连续 1,800 秒的组合负载记录 | BLOCKED |
| 前置节点 | 三个直接依赖全部完成 | P1-SLEEP-ALS 已完成，P2-ZEROCOPY-SCANOUT 和 P2-VIDEO-HWDEC 仍为 pending | BLOCKED |

[游戏进程记录](bd11-02/game.log)、[启动与恢复记录](bd11-02/boot.log)、[串口采样](bd11-02/telemetry.log)、[统计结果](bd11-02/results.json)、[截图时间及哈希](bd11-02/launch.jsonl)、[采样录像](bd11-02/launch.mp4)、[中间画面](bd11-02/launch-00075.png)、[结束画面](bd11-02/launch-00149.png)。

串口的 `[c3-window]` 起止时间分别为 98,310,679 和 398,811,128 微秒。帧率使用整个窗口的显示完成次数除以窗口时长。系统切换画面也可能计入显示次数，实际游戏有效画面帧率无法从黑屏中确认。串口配置值 `hz=120` 表示目标刷新率。

4,354 个间隔中有 4,342 个超过 50 毫秒。按最近秩计算，p99 为全部间隔从小到大排列的第 4,311 个，正好是已完整记录的长间隔中第 4,299 个。该值由 `[c3-retire-gap]` 得到。用 `[c3-swap-us]` 的 `done` 时间戳独立计算得到 266,118 微秒。最长间隔为 7,225,598 微秒。

录像按截图时间编码，时长 300.347 秒。每张截图保留采集开始时间、结束时间、最大颜色值和 SHA-256。逐帧核对的时间误差不超过 1 毫秒。显示帧率取自串口。截图之间的画面无法通过录像确认。窗口结束后两次检查崩溃目录，均未看到新的邦多利崩溃报告。

[设备应用清单](bd11-02/ls-apps.txt) 共 188 条。当前计划仅写明三款音游，按提交 `253be03` 中的测试套件核查了 Phigros、Arcaea 和 Muse Dash。设备上未发现这三款应用，当前仓库和 WSL 构建区也未找到对应的可用安装包。现有单项音频、触控和短时启动记录均未计入组合负载验收。

## 安装与启动复查

- PASS。`p2-v11` 首次测试在 14:19:00 收到 `pong`，成功打开系统设置，14:25:23 回到 fastboot。见[启动日志](prior/p2-v11.hil.log)、[看门狗读数](prior/watchdog.log)和[设置截图](prior/settings.png)。这次启动没有运行游戏。
- PASS。`bd11-01` 在 17:54:48 启动，原设备应用清单没有注册邦多利。上传 125,962,860 字节，解包 580 个文件和 28 个目录，共 507,840,259 字节。游戏可执行文件读回哈希匹配，17:57:33 启动 PID 406。18:02:41 返回 fastboot。重启后 `bd11-02` 再次核对了注册路径和可执行文件。见[安装及启动记录](bd11-01/game.log)和[恢复记录](bd11-01/boot.log)。
- FAIL。首次启动出现系统通知权限请求，选择不允许。接下来的 65.451426 秒有 955 次显示完成，约 14.591 FPS，17 张连续截图全黑，PID 406 仍在运行。该短窗口独立保存。见[首次启动录像](bd11-01/launch.mp4)、[游戏画面录像](bd11-01/gameplay.mp4)、[进程记录](bd11-01/gameplay.log)、[串口采样](bd11-01/telemetry.log)和[统计结果](bd11-01/results.json)。
- PASS。历史安装验收提交 `f06d5f6` 已在本地 `main`，见 `sprints/20261212/p1-app-install/install_tcp_fallback.log` 和 `sprints/20261212/p1-v3-probe/ps_bangdream.txt`。
- FAIL。历史 `p1-v3-probe` 的 `bangdream_launch.png` 全黑，`klog_audio.txt` 第 40 行记录 PID 255 退出。取回的[崩溃报告摘录](prior/pid-255.json)显示 05:36:46 在 `UnityFramework` 出现 `EXC_BAD_ACCESS`。该记录只属于 PID 255。更早的[33 秒统计](prior/metrics.json)仅有 35 次显示完成，另有[历史全黑画面](prior/r03-10-bangdream.png)。

## 门禁与提交

| 检查 | 判定 | 证据 |
| --- | --- | --- |
| 历史镜像检查 | PASS | [44 项检查](prior/overnight-gate.json)仅对应清单中列出的旧镜像 |
| 当前候选镜像身份 | PASS | Mac 和 WSL 的 SHA-256 一致，199,303,168 字节，两个整合补丁在实际构建树通过反向应用检查 |
| 发布清单 | FAIL | [原始校验结果](prior/p2-v11-invariants.json)有 5 项阻断。启动参数缺少调试镜像定义，常规镜像缺少 USB 日志设置。两份启动服务补丁哈希不匹配，完整清单仅通过 89/91 |
| `tier_2` 发布预检 | FAIL | [原工作区](prior/tier2.json)有未提交内容。[干净提交 5c1fef5](prior/tier2-main.json)缺少对应的 Stage 1 报告和构建来源证明 |
| 计划文件一致性 | PASS | `scripts/validate-dag.py` 校验 12 个节点及对应 Markdown，当前节点状态为 `blocked` |
| 仓库门禁测试 | FAIL | [41 项记录](prior/test-gates.log)中 40 项通过。`scripts/test-gates.py` 第 808 行仍引用旧计划的 `R45-METRICS-BASELINE`，在[起始提交 b65bb6d](prior/initial-gate.log)独立复现 |
| 发布 | BLOCKED | `REL-BANGDREAM-120` 的交付物为录像、统计和压测报告。未发布镜像，未写入设备启动分区 |

`elish-bluetooth-launchd.patch` 与 `wt-b2-persist` 的文件一致，清单记录的是 `UniXNU-elish-v2` 文件的哈希。`elish-launchd-policy.patch` 在实际构建树根据 `t970-sensors` 选择是否启用 `locationd`，与清单对应的基线有差异。校验使用构建树里的实际文件，保留原始发布规则。

`39d285a` 记录测试镜像构建输入，`5c1fef5` 记录真机启动、游戏采集和统计脚本，`21a0008` 记录进程连续性和录像时间校验。这三个提交都在本地 `main`。复核时 `git ls-remote origin refs/heads/main` 返回 `511dae2bff08e256410c3b0c651d9e74314a5e00`。本次没有推送远端。

## 原始输入与复查

原始串口路径为 `.local/p2-work/p2-v11/console.log`、`.local/p2-work/bd11-01/console.log`、`.local/p2-work/bd11-02/console.log`。原始截图分别位于 `.local/p2-work/bd11-01/game-175733/`、`.local/p2-work/bd11-01/gameplay/` 和 `.local/p2-work/bd11-02/game-180413/`。入库的 `telemetry.log` 保留看门狗、显示、故障、游戏进程和逐帧记录。两轮的完整串口文件哈希见各自的 `results.json`。

| 文件 | SHA-256 |
| --- | --- |
| `p2-v11-debug-hil.img` | `ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42` |
| `kernel.macho` | `6829dc37b7ee200cb489699ceef7084d45db9e7f9ec65c22d3c4000f0b7f9769` |
| `.local/dag-bangdream/staging/bangdream-bundle.tar.gz` | `0b22cb0dc5e8419a501039cac71b9c84661374e4b05bc9b519978c4894e85a9d` |
| `BanGDream.app/BanGDream` | `d1017c4f7a88dbf64a7f0915d27536141c9f3d9fb6fc232e8efde59bb65d6b0b` |
| `.local/p2-work/bd11-01/BanGDream-2026-12-12-053646.ips` | `7346e98eefbb75513ba8b19321140aeab854a0587d8e8afe51bc13bc0bd89430` |

使用现有测试镜像、原始串口和截图，在仓库根目录复算。命令会将两个版本的结果输出到独立目录。

```bash
python3 scripts/bangdream-report.py .local/p2-work/bd11-01 .local/p2-work/replayed
python3 scripts/bangdream-report.py .local/p2-work/bd11-02 .local/p2-work/replayed
python3 scripts/validate-dag.py
```

发布清单复查使用 WSL 构建区内 `wifi-ajfix/wt/release-recipe.toml`。将 [verify_inventory.py](prior/verify_inventory.py) 与本仓库的 `scripts/verify-release-invariants.py` 放在同一检查目录，在 WSL 构建区根目录使用 `.venv312/bin/python` 执行 `verify_inventory.py`。显式路径按清单读取，上游补丁来自 `patches/xnu/upstream/`。
