# 系统安装与用户态组件更新验证

## 原神安装

`queue13-system-install` 使用 `183a6c109271709629c5c59b5efae55f277d01c4` 的 `gfx-upstream01`。系统安装服务解压了用户提供的《原神》7.2.0（1257），在代码签名验证时返回 `installed=0`、`MIInstallerErrorDomain 13`、`0xe8008019` 和 `ApplicationVerificationFailed`。此次安装失败，缺少从主屏幕启动的记录。此结果只适用于该次启动。[原始记录摘要](evidence.json)

原包大小为 3,151,335,076 字节。本机重新计算了 SHA-256，核对了 ZIP 的 858 个条目和断点后 47 段内容。最后一轮设备读回抽查了 189 块，共 12,386,304 字节。整包摘要来自本机。将两个内嵌框架分别完整解出后，`codesign --verify --deep --strict` 对 `AstrolabeCommon.framework` 和 `Telemetry.framework` 都返回 `invalid signature`。安装日志没有指明最先失败的具体代码对象。

## 安装页面

本次在 `64fa79f9a0ca8444a693c4ba390cc71b69563bde` 上构建安装页面。Mac 上使用相同的解析代码读取用户原包，得到版本 7.2.0 和构建号 1257。19 个源文件在 iPhoneOS 17.5 SDK 下链接为 arm64 iOS 17.0 可执行文件。程序为 1,193,328 字节，SHA-256 为 `eb7f3cf871fc95f0d89d5cc17da0c4ac002e9ceef15f6ff44c26031b48fae253`，链接了 `libarchive.2.dylib`。

当前监测应用的签名权限缺少直接安装授权，默认后端会禁用提交按钮。文件选择、授权安装、应用登记、点击启动与前台画面均待在具备安装权限的真机宿主中验证。测试记录位于 `.local/gfx-work/reload-link.json`。

## 用户态组件更新

`queue24-component-verify` 使用 `64fa79f9a0ca8444a693c4ba390cc71b69563bde` 的 `gfx-budget03`。USB 与加密 TCP 读取的五个组件状态一致。Metal 资源目录内有一份 163 字节的 AppleDouble 元数据。在 Mac 上使用相同的签名文件复现了添加这份元数据引起的资源校验失败。真机保留并移出该文件后，Metal 校验从 `-67054` 变为 `-66996`。此时五个组件都报告签名者信任错误。

已使用本地监测应用 1.0（1）的更新包验证传输。清单、签名和归档的摘要全部符合回执。设备准备阶段拒绝签名，随后清理了上传内容，耗时 2.725 秒，组件前后状态相同。更新包来自 `.local/scene-textures-03/ElishPerformance.app`。激活、提交、服务重连和切换后恢复仍待真机验证。设备在看门狗到期前返回 fastboot，提前返回的原因待查。

重新编译的设备服务通过本机严格签名校验，核对了 14 个构建输入。可执行文件 SHA-256 为 `9fec096d919586abf34d2de7b9784dc1708cf4d38ae2130209f13017432dd9a2`，构建记录位于 `.local/gfx-work/reload-service.json`。上述真机记录使用设备中原有的服务。

## 复核

保留 `.local/gfx-hil/queue13-system-install/` 与 `.local/gfx-hil/queue24-component-verify/` 的 `result.json`、`boot.log`、`console.log` 和对应安装与更新回执。保留 `.local/gfx-work/` 中的框架签名检查、Metal 资源检查和组件验包记录，以及 `.local/elish-hotupdate/monitor-release-03/` 的原始更新包。在仓库根目录运行以下命令。

```sh
python3 -B sprints/20261216/system-install-reload/verify.py "$HOME/Downloads/yuanshen_7.2.0.ipa"
```

[复核程序](verify.py) 校验文件摘要、版本、回执和拒绝原因。退出码为零表示现有记录可以复算。功能验收条件见[工程计划](../../../NEXT_DAG_PLAN.md)。
