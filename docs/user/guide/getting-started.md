# 快速上手

欢迎使用 **UniXNU Elish**！本指南帮助你快速了解项目目标、当前可用功能以及应该从哪里开始。

## 目标设备

- 型号：Xiaomi Pad 5 Pro Wi-Fi 版（代号 `elish`）
- SoC：Qualcomm Snapdragon 870（SM8250-AC）
- 目标系统：iPadOS 17.7.11（`21H461`）

> 5G 版代号为 `enuma`，非 Pro 版代号为 `nabu`，分区布局与外设不同，请勿混用镜像。

## 开始之前

1. 日常测试请使用带看门狗的 `-debug-hil.img` 执行临时 `fastboot boot`，不要在未充分验证前执行 `fastboot flash`。
2. 查看 [README.md](../../../README.md) 中的当前进度表和 [NEXT_DAG_PLAN.md](../../../NEXT_DAG_PLAN.md) 了解哪些能力已验收、哪些仍在推进。
3. 准备好构建所需的本地环境与输入文件（详见 [构建指南](building.md)）。

## 下一步

- 想从源码构建最新镜像：阅读 [构建指南](building.md)。
- 想了解系统分层与驱动补丁：阅读 [系统架构](../../architecture.md)。
- 想参与贡献或提交反馈：阅读 [CONTRIBUTING.md](../../../CONTRIBUTING.md)。
