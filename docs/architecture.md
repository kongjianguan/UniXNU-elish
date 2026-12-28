# UniXNU Elish 系统架构

目标设备为 Xiaomi Pad 5 Pro `elish`（SM8250-AC / Snapdragon 870，Wi-Fi 版），目标系统为 iPadOS 17.7.11（`21H461`）。

> 本文档已更新至 **2026 年 12 月**的源码与补丁状态。2026 年 11 月的早期 RAMDisk 探针记录已归档至 [sprints/](../sprints/) 与 [复盘记录](postmortem/2026-11-24-console-stub-investigation.md)。

## 整体分层

```text
BootShim + UEFI (基线 boot.img)
        │
        ▼  FAT32 ESP (/EFI/UniXNU/Payloads/kernel.macho + unixnu.toml)
XNU 内核 (iPadOS 17.7.11 / 21H461) + UniXNU elish-v2 补丁集
        ├── 早期看门狗 (early-watchdog.patch / elish-ufs-r45-watchdog.patch)
        ├── 显示与帧节奏 (GopFramebuffer + fence-tri-state + elish-display-pace/sync)
        ├── GPU 与图形桥接 (Adreno650 + elish-gpu-budget/application + AdrenoMetal/Turnip)
        ├── 存储与内存 (ElishUfs + elish-managed-ram + t970-memory-outside-pages)
        ├── 输入与外设 (NovatekNT36523 120Hz 触控 + UsbCdcAcm / libQcomDwc3.a)
        ├── 多媒体 (elish-venus + elish-audio-hal)
        └── 应用与签名 (ElishFairPlay + elish-appsync + 帧率监测应用)
        │
        ▼
iPadOS 用户态 (launchd / SpringBoard / 应用)
```

## 核心补丁与模块职责

完整路径、应用顺序与 SHA-256 锁定在 [scripts/elish-build-lock.json](../scripts/elish-build-lock.json) 中，由 [scripts/build-elish.py](../scripts/build-elish.py) 统一校验与组装。

| 类别 | 组件 / 补丁 | 职责 |
|---|---|---|
| 板级基线 | `c581af28` + `elish-c581af2.patch` + `wifi-ajfix-p1-all-v3.patch` | 设备树、P1 显示与 Wi-Fi 基础支持 |
| 稳定性与恢复 | `early-watchdog.patch`、`elish-ufs-r45-watchdog.patch` | 异常或早期挂死时自动复位回 `fastboot` |
| 显示链路 | `fence-tri-state.patch`、`elish-display-pace.patch`、`elish-display-sync.patch` | 三态 Fence 消除冷启动黑屏，控制帧节奏与同步 |
| 性能与内存 | `elish-performance.patch`、`elish-managed-ram.patch`、`elish-encode-prime.patch` | CPU/GPU 性能调优、受管内存与可选三簇编码软绑定 |
| 图形栈 | `elish-gpu-budget.patch`、`elish-gpu-application.patch`、`drivers/AdrenoMetal/bridge/` | GPU 预算管理、Metal-to-Vulkan/Turnip 桥接（含最新 A650 FP16 实验补丁） |
| 多媒体 | `elish-venus.patch`、`elish-audio-hal.patch` | 视频编解码与音频 HAL |
| 应用与签名 | `drivers/ElishFairPlay/`、`elish-appsync.patch` | FairPlay 设备驱动注册、AppSync 运行时与 trust cache |

## 应用安装与热更新

- **IPA 安装**：帧率监测应用（[scripts/elish-performance-app/](../scripts/elish-performance-app/)）通过系统文件选择器读取 IPA，校验信息并提交至系统安装服务。
- **自有组件热更新**：使用 [tools/adrenoprobed/hotupdate-policy.json](../tools/adrenoprobed/hotupdate-policy.json) 定义清单与依赖，经 [scripts/elish-hotupdate/transfer.py](../scripts/elish-hotupdate/transfer.py) 传输已验签更新包。
- **机型调研**：[小米平板 5 Pro 的 IPA 安装调研](research/UniXNU_iPadOS_IPA_Research_Pad5Pro.md)。

## 子系统参考

- [显示](subsystems/display.md)
- [触摸](subsystems/touch.md)
- [USB](subsystems/usb.md)
- [子系统文档索引](subsystems/README.md)

实际构建步骤见 [用户构建指南](user/guide/building.md) 与 [可复现构建与启动手册](cookbook/reproducible_build_and_boot.md)。
