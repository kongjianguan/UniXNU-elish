# ElishPerformance 应用热更新真机验证

## 同次开机的更新与回滚

2026-12-16 在 Xiaomi Pad 5 Pro（elish，iPadOS 17.7.11，21H461）上，`reload02` 通过 `adrenoprobed` 将 1.0（1）更新至 1.1（2），确认应用收到样本后提交，再手动回滚到 1.0（1）。[复算结果](verification.json)中的 `support_verdict=PASS` 只覆盖这项应用热更新。

系统启动 UUID 始终为 `BA8757BE-CD90-46D7-9F66-91FC050FEACC`，采集服务 PID 始终为 `239`，采集会话 `epoch` 始终为 `A0F01E55-1EBB-4B36-984B-8F192AD83119`。设备运行时间依次为 254945、271510、272027、278098 毫秒。提交、手动回滚和临时文件清理均在看门狗到期之前完成。

| 阶段 | 版本（构建号） | 应用 PID | 应用确认的样本序号 | 采集服务 next | 原始证据 |
| --- | --- | --- | --- | --- | --- |
| 更新前 | 1.0（1） | 271 | 2、6 | 5、9 | [采样](../live-upstream-reload02/transaction/before.json) · [截图](../live-upstream-reload02/transaction/before.png) |
| 激活后、提交前 | 1.1（2） | 305 | 50、54 | 53、57 | [事务及提交前采样](../live-upstream-reload02/transaction/apply.json) |
| 提交后 | 1.1（2） | 305 | 68、72 | 71、75 | [采样](../live-upstream-reload02/transaction/committed.json) · [截图](../live-upstream-reload02/transaction/committed.png) |
| 手动回滚后 | 1.0（1） | 324 | 92、96 | 95、99 | [采样](../live-upstream-reload02/transaction/restored.json) · [截图](../live-upstream-reload02/transaction/restored.png) |

应用在下次 XPC 请求中回传上次收到的 `epoch` 与 `after`。只有两者和服务发出的采样会话及序号一致，服务才更新 `acknowledged`。八次检查中，前台 bundle 均为 `local.elish.Performance`，前台 PID 与通过授权的客户端一致，内核返回值均为 0，线程增量计数均大于 0。更新前后及回滚后的安装路径和数据容器均相同。

## 发布包与设备操作

构建机用 iPhoneOS 17.5 SDK 编译应用，按现有权限进行代码签名，单独签发 [1.1 清单](manifest.json)和 [Ed25519 签名](manifest.sig)。事务为 `hu-20261216-050502-c429535b`。归档 `.local/hot-live/candidate/payload.tar.gz` 共 430047 字节，SHA-256 为 `45e89c60e6ed3a0a980328e283df6dc64cda9dafa514bddc7beb3238a1eeff25`。

1. `hotupdate-status` 确认应用与采集服务已安装。校验配对服务的构建回执、签名和设备摘要后，`hotupdate-begin` 创建事务，上传清单、签名和归档并逐项读回 SHA-256。
2. `hotupdate-prepare` 返回 `verified`。`hotupdate-activate` 原子交换应用目录，重新启动应用并返回 `pending_commit`。客户端核对新进程身份和两次递增的采样确认。
3. `hotupdate-commit` 返回 `committed`，再次核实版本、采集和旧版本凭据。[手动回滚](../live-upstream-reload02/transaction/rollback.json)调用 `hotupdate-rollback elish-performance-app`，返回 `rolled_back`。恢复 1.0 后，`last_good` 指向 1.1。[清理回执](../live-upstream-reload02/transaction/clean.json)记录 `hotupdate-clean` 返回 `cleaned`。

| 实际装载的组件 | CDHash | 可执行文件 SHA-256 |
| --- | --- | --- |
| 内置与恢复的 1.0 | `7f563b4fe05313444a6ad46a6dc2496a6ffe3699` | `4a29cbfd2e1a68c2fc7405cff9ae68f1638338051d7c10c27d8c3b1bacfac5fa` |
| 热更新的 1.1 | `891ee7a0267e34452d3af51ebd08623632a80ec4` | `e2759b7606e88c6616a6ca9c6bf97c605f73ef53abfe80d61efe3c5febd164e9` |
| elish-performanced | `948d125399c9240c3278a401bc08a0587dc6c316` | `ace2088d2112703fe4045687068f291daeb48d3179343157f3f95b108a205cda` |

## 授权边界

采集服务不再编入应用的 `EP_APP_HASH` 和 `EP_IMAGE_HASH`。服务与调试程序使用同一所有者公钥核验[内置应用凭据](ElishPerformance.receipt)或热更新签名清单。私钥仅保留在构建机。凭据存入应用目录的 `local.elish.performance.authorization` 扩展属性，随 APFS 目录交换和恢复。注册与更新共用文件锁。`Bootstrap.mm` 保留通过核验的已更新应用。此次实测保持采集服务连续运行，未另外强制重启该服务。

每条 XPC 消息仍检查 audit token、UID 501、PID、进程路径、MCM 容器、`CS_VALID`、`CS_PLATFORM_BINARY` 和进程 CDHash。进程 CDHash 必须与当前应用代码签名及所有者清单相同。服务对照固定权限、bundle 标识符、可执行文件名、版本、构建号及五个文件的属主、模式、大小和 SHA-256。进程或文件身份变化后重新验签。root 自检仅允许与服务同路径及同 CDHash 的进程采样。

Security.framework 仍执行严格代码签名检查。仅当 ad hoc 签名报告签发者不受信任（`-66996`）时，应用另须通过所有者签名和完整文件核验，已安装服务另须匹配固定路径及编入调试程序的服务 SHA-256。其他签名错误拒绝。[配对检查](../live-upstream-reload02/transaction/companion.json)另行核实构建回执、服务二进制和设备身份。系统能启动一个应用本身不足以取得采集权限。

## 两场看门狗 HIL

两场均执行预检、建档、`tier_2 pre_review`、启动前复查和设备独占。状态时效、设备和配额、不变量、Stage 3、文档、DAG、门禁回归七项全部通过。Mac 直连设备，均使用 `fastboot boot` 临时启动 300 秒看门狗镜像，无分区刷写。看门狗到期后均重新确认原设备序列号、型号 `elish` 和 USB 标识 `18d1:d00d`。

| 会话 | 测试提交 | 镜像与内核 | 补丁 | 启动完成到自动返回 |
| --- | --- | --- | --- | --- |
| [reload01](../live-upstream-reload01/REPORT.md) | `b4fbda10` | [hotapp01](../live-upstream-reload01/hotapp01.manifest.json) · perf-k47 | [61/61](../live-upstream-reload01/pregate.json) | [346.668 秒](../live-upstream-reload01/boot.log) |
| [reload02](../live-upstream-reload02/REPORT.md) | `49b80e8b` | [hotapp02](../live-upstream-reload02/hotapp02.manifest.json) · door-k01 | [157/157](../live-upstream-reload02/pregate.json) | [346.805 秒](../live-upstream-reload02/boot.log) |

首场使用原有 `amfi_allow_any_signature=1` 环境。开机初期主机验包遇到磁盘锁占用，随后在同一次开机内完成上传和验包。[激活回执](../live-upstream-reload01/verify01/failure.json)记录 FrontBoard 启动失败，设备自动恢复 1.0 并清理事务。采集服务 PID 240 未变，应用 PID 从 341 变为 350，[恢复后](../live-upstream-reload01/recovered.txt)确认样本 573。未取得本次启动失败对应的内核拒绝记录，无法唯一归因。主机现可在同一线程的独占预留下验包，每次仍复核空间。

第二场沿用首场的应用、采集服务、调试服务和启动服务配置，因此调试服务 `build_id` 仍为 `hotapp01`。合成镜像使用仓库已有的 `door-ram02` 内核、启动配置及 54 个 AppSync 文件，保留 `appsync=1`，看门狗配置为 300 秒。镜像 SHA-256 为 `bdcba4be82437583321726465e3e94bd4a385b7195083ac012bc4ad071e1b80c`。两场均未把 1.1 的 CDHash 加入启动信任模块。成功结论限于具备运行期签名登记能力的实测环境，旧镜像需要先具备对应的系统与服务支持。

原始串口在 `.local/gfx-hil/reload01/console.log` 与 `.local/gfx-hil/reload02/console.log`，含设备网络信息，保留在验证机。提交了对应的 SHA-256、[首场事件](../live-upstream-reload01/events.jsonl)、[第二场事件](../live-upstream-reload02/events.jsonl)、请求记录、截图和门禁回执。两场都记录了 `watchdog=1`、`t=300` 及 `watchdog deadline reached`。串口缺少早期的 `APSS handoff ... armed=1` 和 `watchdog start duration=300`，通用 `check_telemetry` 未通过。两场均按实测范围执行 [finalize](../live-upstream-reload02/finalize.json)，未使用 `--apply`。[完整队列验证](../hil-pipeline/REPORT.md)使用修复后的串口客户端重新采集提前重启与自动归还两场，已按规则完成 `P0-HIL-PIPELINE` 验收。

## 复算

在仓库根目录执行。第一条使用提交的原始签名和 HIL 记录，核对两场门禁、设备返回、首场自动恢复、第二场事务及八次采集确认。第二条复核 [macOS 交换记录](macOS.json)及错误凭据拒绝结果。macOS 使用 [gfx-budget03 基线](baseline.json)，其内置 1.0 与真机重新编译的 1.0 分别记录。

```sh
python3 -B sprints/20261216/hotupdate/verify_hil.py
python3 -B sprints/20261216/hotupdate/verify.py --recorded
```

验证机保留原始镜像、构建来源、更新归档和完整串口时，可进一步核对实际 FAT 内容、信任模块、服务和应用文件、所有原始日志摘要及通用遥测检查结果。

```sh
export DEVELOPER_DIR=/Library/Developer/CommandLineTools
.local/dag-bangdream/turnip-build/venv/bin/python -B sprints/20261216/hotupdate/verify_hil.py --local
```

[单独构建和签发应用](../../../scripts/elish-performance-app/README.md#单独更新应用)使用新的事务编号。重新实测时，在通过门禁并独占设备的看门狗窗口内，等待应用和采集服务注册成功。将 `endpoint` 设为当场设备地址，`collector` 设为所用镜像的采集服务构建目录，`out` 设为新的证据目录。[采集程序](capture.py)会执行更新、提交、回滚和清理。

```sh
python3 -B sprints/20261216/hotupdate/capture.py "$out" --capture --tcp "$endpoint" apply .local/monitor-release-1.1 --companion-build "$collector/build.json" --companion-binary "$collector/elish-performanced"
python3 -B sprints/20261216/hotupdate/capture.py "$out"
```
