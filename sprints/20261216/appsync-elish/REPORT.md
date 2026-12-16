# elish AppSync 移植与镜像构建报告

日期：2026-12-16\
目标设备：Xiaomi Pad 5 Pro Wi-Fi（`elish`，SM8250）\
目标系统：iPadOS 17.7.11（`21H461`）\
参考实现：`UniXNU/UniXNU-sheng` 的 AppSync 用户态、内核信任登记与公共 `scripts/appsync/`\
基线提交：`64fa79f`

## 范围与结果

本任务把 sheng 的实现路径移植到 elish，并补齐用户态运行组件、签名修复器、IPA 安装器、内核信任缓存登记、独立 AppSync 挂载入口、启动参数、NGPUADD2 addon 与 engineering trust cache 的打包接入。`appsync=1` 启用功能，`appsync=0` 或未设置启动参数时关闭功能。

已完成并验证以下环节：

- 用户态 6 个最终签名组件的构建、签名、entitlements 与 identifier 校验，以及 54 个运行文件的归档。
- 宿主机真实生产源码测试，包括 hook 选项切换、65536 条信任登记上限、并发去重、IPA ZIP 安全限制和签名修复。
- XNU 补丁在完整内核构建中编译通过，最终镜像完成回读校验。
- WSL 上 `verify-elish-source.sh` 与 `verify-xnu-inputs.py` 全部通过。
- 最终调试镜像已取回 Mac 并完成 SHA-256、大小、manifest、运行报告、CDHash 与 addon 条目校验。

后续在更新设备调试服务的 `ipa-service01` 镜像上完成[原神真机安装与启动验证](INSTALLATION.md)。系统安装与跨启动保留通过，游戏启动失败。

## 实现文件

- `scripts/appsync/AppSync.m`、`Signing.m`、`Signing.h`：安装校验 hook、FrontBoard 信任 hook、签名预检、递归修复与再次校验。
- `scripts/appsync/ldid-library.cpp`、`ldid-adhoc.patch`、`signer.py`、`signer-sources.json`：构建并调用 `libunixnu-ldid.dylib`。
- `scripts/appsync/appinst.m`、`ipa_archive.c`、`ipa_archive.h`、`ipa-sources.json`：IPA ZIP 读取与 `LSApplicationWorkspace` 安装入口。
- `scripts/appsync/build.py`、`fetch_sdk.py`、`sdk-sources.json`、`fetch_os.py`：构建 `21H461` 运行组件并校验 44 个原始系统文件。
- `scripts/appsync/make_tar.py`、`verify_final.py`、`tests/`：确定性归档、最终产物校验与宿主机集成测试。
- `scripts/wsl/patches/elish-appsync.patch`：XNU 信任登记、用户代码路径范围、platform 状态清除、`appsync=1` 独立安装与挂载入口、运行组件就绪状态。
- `scripts/wsl/pack-appsync.py`：合并 NGPUADD2 addon、追加独立 trust cache 模块、改写 `unixnu.toml` 启动参数并执行回读校验。
- `scripts/build-appsync-hil.sh`、`scripts/wsl/appsync-hil-build.sh`、`scripts/wsl/update-appsync-stamp.py`：端到端构建、WSL 打包与本地取回校验。
- `scripts/build-debug-hil.sh`、`scripts/wsl/debug-hil-build.sh`、`scripts/wsl/verify-elish-source.sh`、`scripts/wsl/verify-xnu-inputs.py`、`scripts/build-venus-hil.sh`、`scripts/build-bangdream-metal.sh`、`scripts/build-performance-kernel.sh`：把 AppSync 内核补丁与输入校验接入现有构建流程。
- `docs/research/UniXNU_iPadOS_IPA_Research_Pad5Pro.md`：记录 elish 移植状态、验证结果和剩余真机验证范围。

## 构建产物

- 镜像：`.local/images/as1/as1-appsync-debug-hil.img`
- 镜像 SHA-256：`6d4d613a374abf97944551d1ca504802e98351832cc3293485ba41d6df5358be`
- 镜像大小：`199307264` 字节，低于 195 MiB 上限 `204472320` 字节
- 内核 SHA-256：`566300f8f1a4d82dcaf0f128cb43881cb60618193090c1f69f2e3bf046ca340c`
- 清单：`.local/images/as1/as1.manifest.json`，SHA-256 `2a28d07d68c4927245603a73aa942ff5d9c10a13bdc0f75adcff4201a7f7b4ea`
- 运行报告：`.local/images/as1/as1.appsync-runtime-report.json`，SHA-256 `3e45b2d8bb1ad311f721e2bec8a64f5162a348a7c6c8cc77b8dbf4eeb1e61227`
- WSL 回读结果：`.local/images/as1/as1.appsync-verify.json`
- Mac 本地校验结果：`.local/images/as1/as1.appsync-verify-local.json`，SHA-256 `28dee3d7255d3c862abeac78eb334c9a82ee9794f51aef84fa452d7d1662a161`
- 源码校验摘要：`.local/images/as1/as1.source.verify.txt`，337 行，SHA-256 `a3a85bd8b4a040464803ad59344756e5cc3497a3dad2b858fbcd1512084e1e35`
- XNU 输入校验结果：`.local/images/as1/as1.xnu.verify.json`，SHA-256 `a2f781d84cb0bac6a9d6d1c8b0e9f80248cccf64ba5b152e9a5b40adaf055511`
- 构建日志：`.local/images/as1/as1.build.log`
- 宿主机测试报告：`.local/appsync-test/artifacts/report.json`，SHA-256 `21e93c6b12447eddeeefa6a00b07ac892358d32bb813843bda4c341ba8a08703`
- 测试产物：`.local/appsync-test/artifacts/Repaired.app`、`.local/appsync-test/artifacts/Repaired.ipa`

运行组件共 54 个文件，其中 6 个最终签名产物的 CDHash 为：

- `libunixnu-ldid.dylib`：`496df870f9e3d979729b0da2f84457af7bd383ed`
- `com.apple.MobileInstallationHelperService`：`b1d84dbad1e1670f7b4600eb8a8a1a927be5da00`
- `SpringBoard`：`dc12f770c1f2bad736dfb4f4b568907f177ed18c`
- `installd`：`e61b7aec18fb2f67948914463993afa54711341d`
- `UniXNUAppSync.dylib`：`eed0ffe24e388aca7553b58c68d287e5e1e21eb9`
- `unixnu-appinst`：`f3c7972b14419dbeb93eacdd22820a8d4ac227cd`

## 验证记录

### 宿主机集成测试

命令：

```sh
python3 -B scripts/appsync/tests/run.py --output .local/appsync-test
```

结果：全部用例通过。`report.json` 记录以下状态：

- `runtime_hooks`：PASS，覆盖 `installd`、MobileInstallation helper、SpringBoard 三个进程与 60 次 hook 选项切换。
- `kernel_trust`：PASS，覆盖路径范围、就绪门控、失败回滚、并发去重和 65536 条上限。
- `ipa_archive`：PASS，接受 deflate、stored、前导斜杠路径，拒绝嵌套路径、超过 16 MiB 与损坏输入。
- `signature_repair`：PASS，覆盖无签名修复、嵌套 Framework/PlugIn/ExtensionKit、资源封套、entitlements 保留、双架构 Mach-O、CMS 转 ad-hoc、并发修复、越界符号链接拒绝和加密代码拒绝。

### 原始系统文件校验

命令：

```sh
python3 -B scripts/appsync/fetch_os.py --verify-only --output .local/appsync-os/21H461__iPad7,1
```

结果：44 个文件通过校验，树摘要为 `5cbd7d3f3f629848c3800853f1d983b474eabd840544e2a2746b6f782bf2941c`。`SystemVersion.plist` 摘要为 `154896a8472c28ad361274eea6cbf8c979f6a9de246843db83b8720e4b94bf4f`。

### 完整内核与镜像构建

命令：

```sh
./scripts/build-appsync-hil.sh --tag as1 --jobs 12
```

结果：退出码 0。阶段日志见 `.local/images/as1/as1.build.log`。

- 内核编译成功，内核 SHA-256 为 `566300f8f1a4d82dcaf0f128cb43881cb60618193090c1f69f2e3bf046ca340c`。
- 输出镜像 SHA-256 为 `6d4d613a374abf97944551d1ca504802e98351832cc3293485ba41d6df5358be`，大小 `199307264` 字节。
- 镜像内启动参数包含且仅包含一个 `appsync=1`，同时保留原有 `gpu-addon=1` 与其余参数。
- 最终镜像回读确认 NGPUADD2 addon 共 135 个条目，其中 54 个为 AppSync 文件，原有 81 个条目字节保持。
- trust cache 从 7 个模块增加到 8 个模块，原有 7 个模块字节保持，新增 version 2 模块包含 6 个最终签名文件的 CDHash，条目类型均为 `2`（SHA-256）。

### WSL 源码与 XNU 输入校验

命令：

```sh
bash "$ROOT/build/appsync-verify/verify-elish-source.sh" "$ROOT"
"$ROOT/.venv312/bin/python" -B "$ROOT/build/appsync-verify/verify-xnu-inputs.py" "$ROOT" "$ROOT/build/hil-pack/as1.manifest.json"
```

结果：两条命令均退出码 0。

- `verify-elish-source.sh` 输出 337 行文件摘要，见 `.local/images/as1/as1.source.verify.txt`。
- `verify-xnu-inputs.py` 记录 81 个 XNU 补丁，`additional` 列表包含 `elish-appsync`，最终镜像与内核摘要和清单一致，见 `.local/images/as1/as1.xnu.verify.json`。

### Mac 本地校验

`scripts/appsync/verify_final.py` 对取回文件执行以下校验，全部返回 `true`：

- `image_sha256_matches_manifest`
- `image_size_within_195mib`
- `runtime_report_matches_manifest`
- `boot_args_appsync_and_gpu`
- `trust_cdhashes_match_signed_files`
- `appsync_addon_matches_runtime_report`
- `wsl_payload_readback_recorded`

结果文件：`.local/images/as1/as1.appsync-verify-local.json`。

## 真机安装与启动

真机四次启动的镜像、门禁、系统安装日志、桌面截图、进程和返回情况见[原神真机记录](INSTALLATION.md)。在 `.local/gfx-hil/ipa32/049.txt` 第 243 至 245 行和 `.local/gfx-hil/ipa33/028.txt` 第 109 至 111 行，`[appsync-trust]` 均记录了主程序、Telemetry 和 AstrolabeCommon 三个文件。原始构建产物 `as1` 与实际验证镜像的摘要不同，真机使用的摘要见[核验结果](installation.json)。

## 剩余事项

- 尚未确认 `[appsync-runtime] ready=1` 明文日志。原神在 Unity 初始化渲染接口时退出。
- 真机正常签名 IPA 的原始安装路径尚未做回归测试。
- FairPlay 加密应用不属于本功能范围，安装校验会拒绝加密 Mach-O。
- 当前运行组件输入固定为 iPadOS 17.7.11 `21H461`；其他系统版本需要重新核对二进制摘要、符号、ABI 与签名页大小。
- `enuma` 不在本任务范围内。

## 安全与操作边界

真机使用带看门狗的调试镜像临时启动。应用由系统安装服务写入数据卷，启动分区保持原样。临时文件位于仓库 `.local/` 忽略目录或 WSL 构建目录。
