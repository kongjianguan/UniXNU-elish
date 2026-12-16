# UniXNU elish AppSync

本目录提供小米平板 5 Pro Wi-Fi（`elish`，SM8250）iPadOS 17.7.11（`21H461`）的应用安装适配层。实现参考公开仓库 `UniXNU/UniXNU-sheng` 的 AppSync 运行时、安装修复器与 XNU 信任登记路径，使用本仓库的 `21H461` 原始系统文件重新构建。

## 功能范围

- 覆盖所有用户应用包，包括新的安装、更新、安装暂存目录、`PlugIns`、`Extensions`、嵌套 Framework 与 dylib。
- 安装校验优先调用系统原始 `MICodeSigningVerifier`。原始校验失败时，在 `installd` 进程内用 `libunixnu-ldid.dylib` 对安装副本重新签名，保留原 entitlements，重建资源封套，移除过期 provisioning profile，再次执行系统校验。
- `FBSSignatureValidationService trustStateForApplication:` 对用户应用返回可信状态，系统应用继续走原始逻辑。
- XNU 在 `ubc_cs_blob_add` 完成签名结构校验后，把用户代码的 CodeDirectory 哈希登记到本次启动的 engineering trust cache。每次启动最多登记 65536 个条目，锁内去重，重启后重新登记。
- `load_machfile` 在装载完成后清除用户 `.app` 主可执行文件的 platform 状态，使用户应用按第三方进程身份运行。
- 默认关闭。启动参数 `appsync=1` 才会安装并挂载 AppSync 组件、启用信任登记；`appsync=0` 或未设置启动参数时保持系统原始行为。

本功能不提供 FairPlay 解密，也不提供 App Store 账户授权。含加密 Mach-O 的 IPA 会被拒绝，应用仍需兼容目标 iPadOS 版本与硬件。

## 目录内容

- `AppSync.m`、`Signing.m`、`Signing.h`：安装校验 hook、FrontBoard 信任 hook 与签名修复入口。
- `ldid-library.cpp`、`ldid-adhoc.patch`、`signer.py`、`signer-sources.json`：从 Procursus ldid、OpenSSL、libplist 的固定来源构建 `libunixnu-ldid.dylib`。
- `appinst.m`、`ipa_archive.c`、`ipa_archive.h`、`ipa-sources.json`：使用 minizip 读取顶层 `Payload/<App>.app/Info.plist`，通过 `LSApplicationWorkspace` 安装 IPA。
- `build.py`、`fetch_sdk.py`、`sdk-sources.json`：构建 `UniXNUAppSync.dylib`、签名器、`unixnu-appinst`，以及 `installd`、MobileInstallation helper、SpringBoard 的用户态运行副本。
- `fetch_os.py`：从官方 `21H461` IPSW 按范围提取 44 个原始系统文件并校验目录摘要。
- `make_tar.py`、`verify_final.py`：生成确定性运行文件归档，以及校验取回后的最终镜像与清单。
- `tests/`：在宿主机运行真实生产源码的集成测试，覆盖用户态 hook、内核信任登记、IPA 读取与签名修复。
- `NOTICE`、`LICENSE`：来源与许可证说明。

内核侧与打包侧代码位于仓库其他路径：

- `scripts/wsl/patches/elish-appsync.patch`：XNU 信任登记、用户代码路径判定、AppSync 挂载入口与运行组件就绪状态。
- `scripts/wsl/pack-appsync.py`：把运行文件合并进 NGPUADD2 addon，追加独立的 engineering trust cache 模块，写入 `appsync=1`，并执行回读校验。
- `scripts/wsl/appsync-hil-build.sh`、`scripts/wsl/update-appsync-stamp.py`、`scripts/build-appsync-hil.sh`：WSL 构建、封装、取回与本地校验流程。

## 输入与前置条件

- macOS 与 Xcode 命令行工具，提供 `xcrun clang`、`codesign`、`install_name_tool`、`lipo`、`otool` 与 `shasum`。
- Python 3.11 或更新版本。
- 官方 iPadOS 17.7.11 `21H461` IPSW。当前固定 URL 与 `044-76040-038.dmg` 的摘要记录在 `fetch_os.py`。
- 安装 `ipsw` 3.1.762 或更新版本并支持 `--ranged` 参数，用于远程范围提取；该流程不下载完整 DMG。
- WSL 构建环境按仓库现有 `scripts/build-debug-hil.sh` 与 `scripts/elish_disk.py` 的约定准备，包含 Python 3.12 环境。

首次构建运行组件时会下载 `sdk-sources.json` 固定的 iPhoneOS 17 SDK、`signer-sources.json` 固定的 ldid、OpenSSL、libplist 源码，以及 `ipa-sources.json` 固定的 zlib/minizip 源码。下载内容按 SHA-256 校验并缓存在 `.local/`。

## 构建

先准备并校验 `21H461` 系统文件片段：

```sh
python3 -B scripts/appsync/fetch_os.py --output .local/appsync-os/21H461__iPad7,1
```

或者只校验已有输入：

```sh
python3 -B scripts/appsync/fetch_os.py --verify-only --output .local/appsync-os/21H461__iPad7,1
```

构建用户态运行组件：

```sh
python3 -B scripts/appsync/build.py --os-root .local/appsync-os/21H461__iPad7,1 --output .local/appsync/21H461
```

构建完整内核与 AppSync 调试镜像：

```sh
./scripts/build-appsync-hil.sh --tag <tag> --jobs 12
```

`--dry-run` 只执行磁盘预检，`--no-pull` 在 WSL 完成构建与回读校验后保留镜像。该命令会编译带 AppSync 补丁的内核，把 54 个运行文件合并进 NGPUADD2 addon，把 6 个最终签名产物的 CDHash 追加为独立 trust cache 模块，写入 `appsync=1`，然后再次解包检查内核、addon、原 trust 模块字节、启动参数和镜像大小。

## 设备端使用

在通过仓库 HIL 门禁并临时启动验证镜像后，把 IPA 传输到设备并执行：

```sh
/usr/libexec/unixnu-appinst /path/on/device/Example.ipa
```

原有可选格式 `unixnu-appinst BUNDLE_ID FILE.ipa` 也受支持。工具会把 IPA 复制给原生安装流程，不修改用户传入的原始 IPA。安装过程由 `installd` 的校验 hook 处理签名修复。

本仓库把 AppSync 运行文件放在现有 NGPUADD2 插件负载中。内核的 `native_gpu_addon_prepare` 在 `appsync=1` 时会单独安装该负载的 `/private/var/ngpu/appsync` 文件并挂载四个 AppSync 联合视图，不依赖 `gpu-addon=1`。`build-appsync-hil.sh` 生成的调试镜像为了保留现有 GPU 与显示功能，同时保留 `gpu-addon=1`。

## 校验

运行宿主机集成测试：

```sh
python3 -B scripts/appsync/tests/run.py --output .local/appsync-test
```

该测试编译并运行真实生产源码，验证以下内容：

- `MICodeSigningVerifier` 与 FrontBoard hook 的选项切换和恢复。
- 内核用户代码路径范围、就绪门控、并发去重、失败回滚与 65536 条目上限。
- IPA ZIP 读取的压缩方式、路径穿越拒绝、大小上限与损坏输入拒绝。
- 真实签名器的递归修复、entitlements 保留、双架构 Mach-O、并发修复、越界符号链接拒绝与加密代码拒绝。

构建流程还会执行以下校验：

- WSL 上运行 `verify-elish-source.sh` 与 `verify-xnu-inputs.py`，核对源码树、XNU 输入补丁顺序、内核构建产物与镜像清单。
- `pack-appsync.py --verify-image` 从最终镜像解包回读，确认 BootShim+UEFI 未改变、内核哈希一致、54 个 AppSync 文件存在且内容一致、原有 81 个 addon 条目字节保持、原有 7 个 trust cache 模块字节保持、新增 trust 模块包含 6 个最终 CDHash、启动参数为预期的完整列表、镜像不超过 195 MiB。
- `verify_final.py` 在 Mac 上核对取回文件的 SHA-256、大小、manifest、运行报告、CDHash 列表与 addon 条目。

截至 2026-12-16，`21H461` 已完成构建与回读校验。原神通过系统安装，重启后保留，启动时退出。安装日志、桌面截图和崩溃报告见[真机验证](../../sprints/20261216/appsync-elish/INSTALLATION.md)。运行组件日志及常规签名 IPA 回归范围见[移植报告](../../sprints/20261216/appsync-elish/REPORT.md)。

## 许可证

Objective-C AppSync 适配与 IPA 安装工具使用 GPL-3.0-or-later。`libunixnu-ldid.dylib` 包装与修改后的 ldid 源码使用 AGPL-3.0-or-later；OpenSSL 使用 Apache-2.0；libplist 使用 LGPL-2.1-or-later；minizip 来自 zlib 1.3.1。上游依赖的完整许可证文件与项目 `NOTICE` 随 `appsync/licenses` 进入运行负载，源码归档与哈希见 `signer-sources.json` 和 `ipa-sources.json`，来源说明见 `NOTICE` 与 `LICENSE`。
