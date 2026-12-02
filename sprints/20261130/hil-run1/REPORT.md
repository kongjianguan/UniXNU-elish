# Elish 联合构建与真机验证

2026 年 11 月 30 日，设备 `551038f4`，iPadOS 17.7.11（`21H461`）。

## 构建与发布检查

五份输入补丁按温控、Wi-Fi 接口通知、Wi-Fi 诊断、音频、SMB5 的顺序应用。在 WSL 的 `build/sprint-hil-01/candidate` 中重建内核。`unshare -Urnm --propagation private` 把补丁副本及核心仓挂成只读。编译器使用本轮独有的输出、状态文件和构建依赖副本。打包使用 v4 HIL 基线的 FAT 内容，只替换 `kernel.macho`，并在原引导参数后追加 `t970-wifi-ajtrace=1`。原参数保留 `elish-gui-probe-seconds=300` 和 `data-persist=2`，合计 894 字节。 [构建日志](kernel-build.log) · [打包凭据](review-input/pack-receipt.json)

- Stage 1 返回 `PASS (0 blocks)`，各项目共 384 条检查。打包前后校验确认 DarwinBoot、ADT、驱动附加包、信任缓存及 Data 种子哈希一致。原有 11 处 dyld 文本修正的顺序和原始字节通过检查。 [预检报告](review-input/preflight/report.md) · [构建凭据](review-input/build-receipt.json) · [受控函数反汇编](review-input/fingerprints/)
- Stage 2 由全新 `codex exec` 会话使用 `auto/deepseek-v4.1-flash`、`ultra` 和只读沙箱执行，返回 `PASS (0 BLOCKs)`。启动前采用会话 `01a22b35-ba70-7620-bba4-f372c88c4ee0` 的裁决，另一个只读会话也给出相同裁决。 [独立审查裁决](stage2-accepted.md) · [会话记录](stage2-direct.log) · [复核裁决](auditor-bounded-verdict.md)
- Stage 3 在复制镜像前和启动前分别校验镜像、基线、构建配方、内核及 Windows 端镜像。原工作树 HEAD 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，`git status --porcelain` 为空，核心仓暂存差异为空。 [启动前核验](run-output/stage3-before-boot.json)

| 对象 | SHA-256 |
| --- | --- |
| 候选镜像 | `4cbf1ad37612e7222d7c5ed4b867c192d83fa3d0a05896c62b78cc162925bb19` |
| v4 HIL 基线镜像 | `8454444590ad6d293fab2f839aeb5205cfeb712029174226e0b5828ab0edef51` |
| 候选配方 | `defbbd2cce19fcffb4afb67ea81940eb3a5175108b3800f0821b15344888d144` |
| 候选内核 | `46dd2f13784b0cd7923958ed0e07a2a401f6891bcc4ff67a2b79d4d30ced21fc` |
| UniXNU 受保护差异 | `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd` |

## 临时启动与恢复

Windows 运行器取得设备锁后，在 14:50:10 执行一次 `fastboot boot`，发送和启动均返回 `OKAY`。运行器打开 COM12，420 秒检查窗口结束时，在 14:57:10 确认 `fastboot_back=True`。锁释放后又用 `fastboot devices -l` 看到 `551038f4`，并重新核对原工作树与核心仓。 [运行器日志第 24 行](run-output/windows-runner.log#L24) · [启动结果第 1–6 行](run-output/run-meta.txt#L1) · [启动后核验](run-output/stage3-after-boot.json)

串口第 5 行记录 `watchdog start duration=300`。串口共 476 行、37,238 字节，最后一次内核进度为第 472 行的 `t=30`，第 476 行后无更多输出。记录中无 panic 或看门狗到期消息。运行器在检查时已看到设备回归，无法用本次日志确定串口停止原因、实际复位时刻及后续内核状态。同一天 12:12 的 v4 诊断镜像串口曾记录到 `t=297`，本轮串口观测窗口明显缩短。 [本轮串口第 5 行](run-output/usb-live.log#L5) · [本轮串口第 472 行](run-output/usb-live.log#L472) · [历史串口第 2841 行](../../mac-hil/runs/b2-persist/v4-wifi-watchdog-exec-20261130-1212/usb-live.log#L2841)

运行器只发送临时启动镜像，未刷写分区。内核第 100 行记录 `seed=match header=reuse-existing-store generation=1`，第 83、98、99、101 行的 GPT 检查均为 `gpt=0`。来宾复用了既有 Data，最后一次同步报告该持久化存储已执行 47 次写入和 8 次刷新。 [串口第 83 行](run-output/usb-live.log#L83) · [串口第 98 行](run-output/usb-live.log#L98) · [串口第 464 行](run-output/usb-live.log#L464)

## Wi-Fi 自动加入

本次没有观测到自动连上。第 453–454 行确认 MHI 进入 M0，ath11k station 注册。第 455 行确认 `[wifi-ajtrace] enabled`，第 456 行为 `[wifi-ajtrace] sifflags en0 rc=0 up=1`，第 457 行确认 `en0 is up`。因此补发通知已执行，内核返回成功。 [串口第 453 行](run-output/usb-live.log#L453)

这两条是原始日志中全部 `[wifi-ajtrace]` 记录。第 1–476 行没有 `type 20 SET`、`RX AssocResp`、`type 21`、IPv4 或 DHCP，也没有 wifid 的 `ifflags` 查询、`scan-result`、`aks` 或 `vn_open` 记录。证据停在内核发出通知，尚不能确定 wifid 是否收到通知、是否读取过已保存网络，或是否在串口停止之后发起关联。 [完整串口](run-output/usb-live.log)

## SMB5 寄存器与电池电流

三个采样周期各读取 39 个寄存器，共 117 项成功。五组 `failed` 和 `uncollected` 掩码均为 `0x0000`，三轮原始值完全相同。下表按采样代码中的地址顺序排列，CSV 中每项都有原始串口行号。 [完整寄存器 CSV](run-output/smb5-registers.csv) · [采样补丁](inputs/battery-smb5-diag.patch)

| 组 | 地址和值 | 串口行 |
| --- | --- | --- |
| CHGR | `1006=03 1007=08 100B=99 100D=00 1042=01 1043=00` | [47](run-output/usb-live.log#L47)、[209](run-output/usb-live.log#L209)、[269](run-output/usb-live.log#L269) |
| DCDC | `1106=0A 1107=0A 1108=0A 110A=41 110B=95` | [48](run-output/usb-live.log#L48)、[210](run-output/usb-live.log#L210)、[270](run-output/usb-live.log#L270) |
| USBIN | `1307=11 1308=01 1309=01 1310=10 1340=00 1342=00 1362=18 1363=38 1365=B5 1366=03 1370=0A 1380=D4 1381=00 1384=00` | [52](run-output/usb-live.log#L52)、[211](run-output/usb-live.log#L211)、[271](run-output/usb-live.log#L271) |
| Type-C | `1506=02 1507=00 1508=00 1509=23 150B=AB 150D=04` | [53](run-output/usb-live.log#L53)、[212](run-output/usb-live.log#L212)、[272](run-output/usb-live.log#L272) |
| MISC | `1607=00 1608=00 1609=00 160A=00 1610=08 1651=62 1653=0C 1661=02` | [55](run-output/usb-live.log#L55)、[213](run-output/usb-live.log#L213)、[273](run-output/usb-live.log#L273) |

- **本轮 `charging=1`，且后两轮净放电。** 第 38、208、268 行均为 `external=1 online=1 charging=1`。`1006=0x03` 表示 `FULLON_CHARGE`，`100B=0x99` 的全速充电阶段使能位置位，`1042=0x01` 的充电使能命令置位，`1043=0x00` 的暂停命令清零。第一轮两块电池合计 `+63 mA`，第二轮 `−484 mA`，第三轮 `−527 mA`。`charging` 来自充电器的阶段和使能位，电池的净电流来自电量计，两者在本轮给出了不同状态。 [串口第 36 行](run-output/usb-live.log#L36) · [串口第 206 行](run-output/usb-live.log#L206) · [串口第 266 行](run-output/usb-live.log#L266) · [充电状态位](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-reg.h#L30)
- **本轮净放电与 500 mA USB 输入限流一致。** `1370=0x0A` 的配置限流与 `1108=0x0A` 的 AICL 限流均按 50 mA 每步换算为 500 mA。`110A=0x41` 表示软限流和 AICL 完成，`110B=0x95` 表示 USB 输入被选中、有效、未暂停。`1307=0x11` 表示 APSD 和枚举完成，`1308=0x01` 判定为 SDP，`1310=0x10` 只有插入位，过压、欠压和输入塌陷位均清零。USB 输入受限时，两块电池补足系统负载。实际 USB 电流、电压及 PD 合约未采集，无法核算输入功率或进一步确定 500 mA 档位由哪一层设置。 [串口第 270 行](run-output/usb-live.log#L270) · [串口第 271 行](run-output/usb-live.log#L271) · [PM8150B 限流换算](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/qpnp-smb5.c#L126)
- **Type-C 公布档位和实际限流不同。** `1506=0x02` 对应供电端公布 `Rp 3 A`。`150B=0xAB` 确认平板作为受电端、CC 已附着、方向位为 1、去抖完成，VBUS 错误位清零。该原始值的 bit 7 置位，参考头文件将其定义为水检状态，本次采样无法验证它的触发原因。实际限流仍以本次 `1370/1108` 读到的 500 mA 为准。 [串口第 272 行](run-output/usb-live.log#L272) · [Type-C 状态位](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-reg.h#L347)
- **历史 `charging=0` 由充电阶段禁用直接解释。** 12:00 历史运行第 38 行为 `state=0x47 enabled=0x98`，阶段低三位为 7，即 `DISABLE_CHARGE`，三个阶段使能位均清零。本轮 `1651=0x62` 显示插入时启用 SMB5 看门狗并打开 bark 中断，`1653=0x0C` 的 bit 7 清零，未配置 bite 禁用充电。该读数为本轮配置快照，历史环节触发 `DISABLE_CHARGE` 的原因仍缺现场证据。 [历史串口第 38 行](../../mac-hil/runs/b2-persist/v4-wifi-watchdog-exec-20261130-1200/usb-live.log#L38) · [本轮串口第 273 行](run-output/usb-live.log#L273) · [SMB5 看门狗位](../../b27-implementation/build/android_kernel_xiaomi_elish-fcead7a2c04aaa7854d173e5a24e490844950317/drivers/power/supply/qcom/smb5-reg.h#L529)

## 温控和音频

- **温控采样和调频正常启动。** 串口第 112–471 行共有 14 次 `thermal_valid=1 throttle=0`，记录了三个 CPU 域的频率，最高温度为第 463、469 行的 `62.3 °C`。候选内核反汇编第 164–166 行包含低于 `84 °C` 的恢复判断，第 567–571 行包含达到 `90 °C` 时降频和达到 `95 °C` 时加倍降频的判断。真机采样未跨过阈值，因此尚未验证降频触发和恢复。 [串口第 112 行](run-output/usb-live.log#L112) · [串口第 463 行](run-output/usb-live.log#L463) · [内核反汇编第 164 行](thermal-linked.asm#L164) · [内核反汇编第 567 行](thermal-linked.asm#L567)
- **音频完成启动和服务发布。** 第 105 行 HAL overlay 挂载成功，第 106–110 行 ADSP、GLINK、APR 和 DMA 就绪，第 113、120、121、123、145、196、198、199 行的八颗功放均 `configured=1`，第 200 行发布 `T970Audio IOService`。异步功放线程创建成功是发布调用的前置条件。串口观测范围内没有音频失败或 panic 记录。日志中没有播放、音量更新或停播证据，无法判定流式 APR 竞态、音量更新时序和实际出声是否有回归。 [串口第 105 行](run-output/usb-live.log#L105) · [串口第 196 行](run-output/usb-live.log#L196) · [线程创建和发布路径](review-input/audio-call-context.txt#L14)

## 原始日志校验

本机保存的 `usb-live.log` 和 `run-meta.txt` 与 Windows 原文件 SHA-256 一致。

| 文件 | SHA-256 |
| --- | --- |
| [usb-live.log](run-output/usb-live.log) | `c0e243c87600378f9036063ab728a64c49acb2773a2ad8eb63024c27fb1c2858` |
| [run-meta.txt](run-output/run-meta.txt) | `3f735d8b65ed237617867f63ffe278989a793cdd28e951e5dd0a0c63df0cffa5` |
