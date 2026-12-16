# 原神真机安装与版本更新

## 7.3.0 系统内更新

2026-12-16，系统安装服务在 elish 上将原神从 7.2.0（1257）更新到 7.3.0（1277）。安装程序只提交一次请求，返回 `installed=1`，耗时 189.937 秒。安装前后保持同一个应用数据容器身份，系统更换了目录名称。两版安装日志都出现数据保护错误 72，尚未验证存档和登录状态。

原包共 3,375,861,666 字节，870 个 ZIP 条目的 CRC 全部通过。设备上的暂存文件与原包的 SHA-256 一致。安装后检查了主程序签名中的分页摘要，核对了 `__text`、`__const`、`__cstring` 和 `Info.plist`。安装完成后尚未启动 7.3.0。

上传与安装的原始记录位于 `.local/gfx-hil/update73a/` 和 `.local/gfx-hil/update73b/`。两次会话均由 600 秒看门狗自动返回 fastboot。第二次会话打开设置失败，随后通过同一设备上的系统安装服务完成更新。复核命令会检查两个会话的 72 份原始文件。

```sh
python3 -B sprints/20261216/appsync-elish/verify-update.py "$HOME/Downloads/yuanshen_7.3.0.ipa"
```

## 7.2.0 首次安装

2026-12-16 在小米平板 5 Pro Wi-Fi（elish）上验证。iPadOS 17.7.11（21H461）已安装原神 7.2.0（1257），重启后保留。两次启动均在进入游戏前退出，无法采集游戏帧率。

## 系统安装

原包 `yuanshen_7.2.0.ipa` 共 3,151,335,076 字节。858 个 ZIP 条目通过 CRC 校验，Mac 与设备上的整包 SHA-256 一致。安装前系统查询结果为空。原包通过运行中的系统安装服务提交，游戏文件未打入启动镜像。主机发起安装，未测试平板独立选取 IPA 的交互。

设备时间 06:47:19，MobileInstallation 写入 `Install Successful`。系统耗时 224.59 秒，其中准备 78.84 秒，预检 6.71 秒，验证 136.48 秒。客户端在 225.439 秒收到 `OK installed=1`。这些时长不包含传输。应用与数据容器均已建立。

安装命令的等待时间现为 360 秒。客户端按应用标识、版本和构建号识别已安装的应用。相同版本再次提交会报告 `already-installed`，不会重新传输。可选的 `--launch` 在约第 4、12、20 秒检查同一路径的唯一进程及 PID，`running` 只表示进程通过三次抽查。

## 真机记录

原始文件均相对于本机 `.local/gfx-hil/`。每次临时启动对应的检查凭据位于 `.local/images/ipa-service01/<场次>/pregate.json`。测试镜像为 `ipa-service01-debug-hil.img`，沿用 as1 内核并更新设备调试服务。未刷写启动分区。

| 场次 | 观测 | 主要证据 |
| --- | --- | --- |
| ipa32 | 安装成功。首次打开后白屏退出。看门狗到期后回到 fastboot。 | `install-state.json`、`package-digest.json`、`008.txt`、`039.txt` 第 61 行、`install-reply.json`、`application.json`、`046.png`、`048.png`、`049.txt` |
| ipa33 | 跨启动登记一致。桌面第二页找到唯一可见的原神图标，激活后白屏退出。看门狗到期后回到 fastboot。 | `application.json`、`020.json`、`icon-launch.json`、`desktop/after-wide.png`、`023.png`、`025.png`、`027.png`、`028.txt` |
| ipa34 | 无障碍请求等待 USB 回复超时，228.394 秒后提前回到 fastboot。没有看门狗到期记录，原因未明，未计入正常返回。 | `failure.log`、`timing.json`、`console.log`、`boot.log` |
| ipa35 | 重复请求识别为已安装，前后两次读取的应用和数据目录与首次安装相同。竖屏桌面可见图标。设置应用通过启动检查。看门狗正常返回。 | `registered-before.json`、`install-client.jsonl`、`registered-after.json`、`desktop-page2/after.png`、`launch-control.json`、`019.txt` |

完整串口记录和返回时间分别在各场次的 `console.log` 和 `boot.log`。三次正常返回分别用时 465.920、465.472、465.498 秒。四场共核验 154 份清单内的文件。原始截图、进程列表、安装包和崩溃报告保留在本机。

## 启动故障

`ipa33/Yuanshen-2026-12-16-064744.ips` 和 `ipa33/Yuanshen-2026-12-16-065615.ips` 对应 PID 499 和 301。进程分别运行 6.7518 和 8.2214 秒，主线程均收到 `SIGABRT`。两份报告的主程序 UUID 与包内可执行文件相符。异常记录的前三个游戏代码偏移相同，依次为 49420、97716、281364372。

首个偏移对应 `UnityAppController+Rendering.mm` 第 157 行的断言。Unity 在选择渲染接口前读取了接口类型。两次进程都已加载 `NativeAdrenoMetal` 和 `libvulkan_freedreno.dylib`。内核均记录该进程打开 `AGXDeviceUserClient` 时遭到拒绝，见 `ipa32/049.txt` 第 272 行和 `ipa33/028.txt` 第 212 行。尚未证明该拒绝是触发断言的唯一原因。

## 复核

在保留上述原始文件和镜像的工作区，从仓库根目录执行以下命令。默认只读，计算结果须与 [安装记录](installation.json) 一致。

```sh
python3 -B sprints/20261216/appsync-elish/verify-install.py "$HOME/Downloads/yuanshen_7.2.0.ipa"
```
