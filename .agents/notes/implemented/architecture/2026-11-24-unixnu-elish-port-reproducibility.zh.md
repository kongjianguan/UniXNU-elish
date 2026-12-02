# Agent Note: UniXNU elish 可复现性

Status: implemented

[English](2026-11-24-unixnu-elish-port-reproducibility.md) | 中文

## Problem

移植使用本地修改、离线二进制补丁和板级产物；这些内容的来源决定能否重新构建和解释镜像。

## Decision

在[架构参考文档](../../../../docs/architecture.zh.md)维护基线、补丁清单和证据链接，并在[操作指南](../../../../docs/cookbook/reproducible_build_and_boot.zh.md)保留具体命令和产物检查。每个新镜像记录源码版本、未提交修改、输入、原始与替换字节、构建命令、哈希和观察结果。构建验证与硬件证据分别记录。

## Alternatives considered

现有记录没有给出可核实的其他决策选项。

## Consequences

需要保持原始实验和输入可访问。[补丁审查](../../../../tasks/unixnu_hw_probe_execve_launchd/CONSOLE_RESTORE_AND_FULL_AUDIT_REPORT.md)记录六处 DIT 偏移和字节。控制台入口 `0xfffffff00bf91ea8` 和图形接入位置 `0xfffffff00b9cdd44` 仅适用于已识别的内核。APFS 根挂载、信任接受、PID 1 和显示输出仍缺少硬件证据。
