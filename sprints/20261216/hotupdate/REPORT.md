# ElishPerformance 应用热更新验证

## 真机门禁

**真机验收受阻。** 2026-12-16 05:38 UTC 确认 Mac 直连的 elish 处于 fastboot，USB 标识为 `18d1:d00d`，Windows 暂存目录干净，锁均空闲。将[当时的状态](status.json)交给 `main` 提交 `90915e8` 的门禁，退出码为 1。

```text
ELISH_GATE OVER mac: 71232110592 > 70866960384 bytes
```

[构建预留复查](quota.json) 时仓库占用 71,233,748,992 字节。按本次 66 GiB 上限计算，计入 896 MiB 本地打包峰值后，缺口为 1,306,312,704 字节。工作区另有未合入本次提交的 68 GiB 配额修改。清理预检找到 0 个删除候选、75 个透明压缩候选和 73 个共享副本候选。候选示例与 SHA-256 见 `quota.json`。没有执行清理，也没有计入预计节省的空间。

本次未构建新的看门狗镜像，未启动平板或写入分区。真机上的准备、激活、提交、采集确认、回滚及看门狗返回均尚无本次实测证据。`P0-HIL-PIPELINE` 状态未变。

## 授权和回滚

提交 `433dab4840bff3aff8dfb830ca1eb7590f3baf4d` 将采集服务对应用的授权依据改为所有者签名清单。提交 `90915e8d1d0d0430ba87806a43130311dafd9c18` 增加了包容量检查和采样证据核查。

内置版本由构建机签发 `ElishPerformance.receipt`。更新版本沿用热更新协议的 Ed25519 签名。私钥仅保留在构建机。两个服务均使用策略指定的所有者公钥。凭据保存在应用目录的 `local.elish.performance.authorization` 扩展属性中，随 APFS 目录一起交换和恢复。服务启动注册和热更新共用文件锁，注册时保留通过核验的热更新版本。

采集服务按每条 XPC 消息检查 audit token、UID、PID、进程路径、MCM 容器、`CS_VALID`、`CS_PLATFORM_BINARY` 和该进程的 CDHash。当前应用的代码签名和所有者签名清单必须给出同一个 CDHash。签名权限、bundle 标识符、可执行文件名、版本、构建号和五个文件的大小、权限及 SHA-256 必须一致。进程或文件身份变化后重新验证。root 自检仍要求调用方路径和 CDHash 与采集服务一致。调试服务固定核验采集服务的 SHA-256，客户端再核对服务的签名、CDHash、构建记录与设备读数。

Security.framework 保持严格签名检查。iPadOS 的 `errSecCSSignatureUntrusted`（`-66996`）表明签名有效但签发者未受系统信任。仅对 ad hoc 签名额外核对信任依据。应用须通过所有者授权和完整文件检查，已安装的采集服务须匹配固定路径和服务摘要。其他签名错误拒绝。没有更改内核、启动参数或应用签名权限。

## 本机实测

使用 iPhoneOS 17.5 SDK 编译、链接并验证了两个服务的签名。构建检查结果见 [signatures.json](signatures.json)。[baseline.json](baseline.json) 记录了对原始 `gfx-budget03` 的独立核查。258 个输入、102 个附加文件、10 个信任模块和 61 个补丁通过核验。内核为 `perf-k47`，看门狗时长 300 秒，原有启动参数包含 `amfi_allow_any_signature=1`。原始镜像的信任模块中没有 1.1 应用的 CDHash。

事务 `hu-20261216-050502-c429535b` 使用 [清单](manifest.json) 和 [签名](manifest.sig)。更新包为 430,047 字节，SHA-256 为 `45e89c60e6ed3a0a980328e283df6dc64cda9dafa514bddc7beb3238a1eeff25`。本机归档位于 `.local/hot-live/candidate/payload.tar.gz`。

| macOS 实测阶段 | 版本与构建号 | CDHash | 可执行文件 SHA-256 |
| --- | --- | --- | --- |
| 初始安装 | 1.0（1） | `d85ec710a1b53c7ba777bd77ef6dd21a392d8679` | `c4ca57ca5b9e60a871a72ab30d11ab381961154cabb686bc8b1cd73f4f9969db` |
| 交换后 | 1.1（2） | `891ee7a0267e34452d3af51ebd08623632a80ec4` | `e2759b7606e88c6616a6ca9c6bf97c605f73ef53abfe80d61efe3c5febd164e9` |
| 恢复后 | 1.0（1） | `d85ec710a1b53c7ba777bd77ef6dd21a392d8679` | `c4ca57ca5b9e60a871a72ab30d11ab381961154cabb686bc8b1cd73f4f9969db` |

[macOS.json](macOS.json) 保存 `clonefile` 和 `renamex_np(RENAME_SWAP)` 前后六份记录。恢复后文件与凭据均匹配初始版本。将 1.0 的有效凭据放在 1.1 应用上时，核验程序拒绝了该组合。

## 复算

在仓库根目录核对已提交的 Ed25519 签名、授权文件清单和交换记录。该命令不需要私钥或设备。

```sh
python3 -B sprints/20261216/hotupdate/verify.py --recorded
```

使用当时的提交和状态复算门禁结果，预期退出码为 1。

```sh
export DEVELOPER_DIR=/Library/Developer/CommandLineTools
git show 90915e8:scripts/elish_status_gate.py | python3 -B - sprints/20261216/hotupdate/status.json --require-clean-hil
```

使用本机原始镜像、对应源码、SDK、签名密钥与更新归档复查基线并重新执行 APFS 交换。

```sh
export DEVELOPER_DIR=/Library/Developer/CommandLineTools
.local/dag-bangdream/turnip-build/venv/bin/python -B sprints/20261216/hotupdate/baseline.py "$HOME/.codex/worktrees/elish-gfx-control/UniXNU-elish"
python3 -B sprints/20261216/hotupdate/verify.py --base .local/scene-app/ElishPerformance.app --package .local/hot-live/candidate
```

## 真机验收条件

[capture.py](capture.py) 采集初始版本、提交前、提交后、回滚后的应用采样确认。每个阶段要求两次递增的 `acknowledged` 和 `next`。应用通过下一次请求的 `epoch` 和 `after` 确认接收上次返回的样本。自检还要求内核、刷新率、前台进程和线程增量正常。四个阶段的采集服务 PID 与 epoch 必须一致，三次应用启动的 PID 必须不同。设备启动 UUID 须保持一致，运行时间须递增。回滚后核对旧版本、CDHash、二进制摘要、应用路径和数据容器，并核查事务日志与 `last_good`。
