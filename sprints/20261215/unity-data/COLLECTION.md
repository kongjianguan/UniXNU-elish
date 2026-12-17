# 模块 14 只读采集与复算

本目录已纳入邦多利 10.1.3 build 32 的采集入口。`capture.py` 提供 `exercise(request, directory)`，供主队列在真机 USB 或 EDB2 会话中调用。代码只读取安装登记、文件元数据与 SHA-256，不打开或关闭游戏，不注入手势，不登录账号，也不重启设备。

## 主队列调用

`request` 沿用 `run-input.py` 的可变参数接口，每次调用向运行目录的 `requests.jsonl` 追加一条请求并留下编号回执。`directory` 必须是 `.local/gfx-hil/<运行名>` 下的真实目录。

```python
import runpy

capture = runpy.run_path('sprints/20261215/unity-data/capture.py')
report = capture['exercise'](request, directory)
```

若调用方提供列表接口，可传入 `lambda *words: request(list(words))`。使用 EDB2 会话时，可传入 `functools.partial(request, network=True)`。

`exercise` 先核对本机签名归档、归档 `CodeResources` 与受控结果中的版本摘要，再读取 `ls-info com.bilibili.star`、应用目录、8 个预期子目录和 Data 目录 74 个文件。正常共 160 条只读请求，请求编码最大 174 字节。文件清单共 427013457 字节。结果写入本目录的 `<运行名>-<首请求序号>-data.json`，保留逐项差异、失败项序号与回执摘要。采集前后都会核对应用路径和版本。若任一阶段失败，已经保存的明细仍会保留。

`master-manifest.json` 是可选的运行时主数据预期清单。顶层字段为 `bundle`、`version`、`build`、`resource_version`、`files`。每个条目包含相对数据容器的 `path`、正整数 `bytes` 和小写十六进制 `sha256`。当前目录没有真实运行时清单，因此报告中 `master.status` 为 `expected_manifest_required`。本机安装包只能证明包内资源，不能替代设备在登录后实际持有的运行时主数据清单。

`capture.py` 提供 `exercise_runtime(request, directory)`，调用设备端只读命令 `unity-audit <offset>` 并核对分页字段、应用登记及 `snapshot_sha256`。当前没有可信运行时预期清单，命令只接受 `offset=0`，`total` 为 `null`，`files` 为空，`resource_sha256` 为允许范围内文件集合的聚合摘要。设备端实现位于本目录的 `unity-audit.inc`，尚未纳入共享构建，也未在真机部署。

## 设备端 unity-audit 接口与接入

接口为 `Result unityAudit(std::string_view offsetText)`，放在 `NativeElishDebug.mm` 的匿名命名空间内，与 `execute` 同域。返回 JSON 顶层字段固定为 `bundle`、`version`、`build`、`resource_sha256`、`snapshot_sha256`、`offset`、`total`、`files`、`launches`。`launches` 最多三项，每项仅含 `start_sha256`、`complete`、`master_errors`、`wording_errors`、`null_configs`。

主队列需要把本目录的 `unity-audit.inc` 复制到构建临时目录，与 `ElishDiagnostics.inc`、`ElishAX.inc` 放在同一目录，并在现有两个 include 之后加入下面的代码。

```cpp
#include "unity-audit.inc"
```

在 `execute` 提取 `command`、`count`、`arg1` 后加入分发。当前入口只接受一个 `offset` 参数。

```cpp
if (command == "unity-audit" && count == 2) return unityAudit(arg1);
```

这条命令使用已有的 Foundation、CommonCrypto、动态加载 `LoggingSupport.framework` 与调试服务权限，不需要新增链接库。共享构建脚本还需要把 `unity-audit.inc` 复制进构建目录并写入构建输入摘要。设备端实现尚未进入共享源码，尚未构建镜像或真机执行。

`start_sha256` 由固定前缀 `elish-unity-launch-v1`、启动 UUID、PID、启动事件微秒时间、线程标识与 trace 标识计算 SHA-256 得到，仅返回十六进制摘要。`complete` 为真要求同一系统和进程内只有一次 `TitleController:GameStart(`，并且此后、下一次启动前观察到首次 `ScreenLayerHome:OnInitComponent(`。`master_errors` 统计启动至首次主页之间包含 `master data load error.` 的事件，`wording_errors` 再要求同条事件包含 `CE.MasterDataManager:LoadMasterData(`、`CE.MasterDataManager:GetMasterWordingCollections(` 和 `CE.WordingManager:LoadWordData(`，`null_configs` 统计包含已知 `commonConfigTypeがnullです` 的事件。启动未完成时，错误数只是当前观察到的下限。

`resource_sha256` 的输入为 `elish-unity-resources-v1\n`、文件数与总字节数一行，以及按相对路径排序的逐文件行。每行包含相对路径的 SHA-256、文件字节数和文件内容的 SHA-256，最终再次取 SHA-256。没有匹配文件时为 `null`。摘要代表本次观察到的资源集合，不能替代游戏发布的资源版本，也不能在缺少可信预期清单时计算覆盖率。`snapshot_sha256` 覆盖版本、`resource_sha256` 和上述三项启动统计，主机端 `capture.py` 会从返回字段复算并比对。

日志读取限定 `process == "BanGDream"`，再核对当前应用路径、主程序 UUID、UnityFramework UUID 与 Unity 格式标识 `0x80011978`。读取范围为最近 72 小时，最多扫描 500000 条相关进程记录并保存 100000 条诊断事件，超限或流未正常结束都会返回错误。系统日志的私有字段会显示为 `<private>` 或 `<mask.hash:...>`。历史样本中标记为公开的 Unity 记录仍包含 URL、路径和长数字，因此 `composedMessage` 只在回调内存中做固定短语匹配，随后立即丢弃，不写入结果、文件或错误文本，也不打印。返回体和错误信息不包含原始日志、PID、系统启动 UUID、应用登记路径、容器路径、账号字段或凭据。

资源扫描先核对 `com.bilibili.star` 的版本为 `10.1.3`、构建号为 `32`，再核对主程序与 UnityFramework 的已知摘要，以及应用和容器登记路径。只检查容器内 `Documents`、`Library/Caches`、`Library/Application Support` 三个顶层目录，只进入名称以 `master`、`masterdata` 或 `master_data` 开头的目录，并允许 `cacheStorage` 后接一层上述目录。目录和文件逐级使用 `openat`、`O_NOFOLLOW`、`fstatat`，不跟随符号链接，不读取隐藏文件，不读取姓名、账号、认证、会话、令牌、密码、凭据等路径。单个文件上限 1 GiB，总文件数上限 20000，总字节上限 2 GiB。读取前后核对设备号、inode、大小、修改时间与状态变化时间，发现文件变化会直接失败。

## 手势与重启界面约束

采集器只发送文件查询，不负责把游戏切到前台、等待加载结束、确认对话框、完成登录或回到目标页面。主队列必须在没有手势执行、没有其他调试请求占用会话时调用 `exercise`。`Session` 会核对 `requests.jsonl` 偏移和连续序号，检测到并发请求或序号中断时立即中止。

应用重启或完全退出重开后，系统可能给应用分配新的路径。`exercise` 每次重新读取 `ls-info`，只要求当前登记为 `com.bilibili.star` 10.1.3 build 32，并在本次采集前后保持一致。主队列需要先完成重启和打开游戏，并用截图或控件树确认当前界面，再调用采集。`exercise` 无法判断当前是标题、维护、账号选择、选曲还是谱面，也无法确认重启后是否进入指定页面。`verify-collection.py --events` 只核对标题启动至首次 `ScreenLayerHome:OnInitComponent` 的日志窗口，不能替代 `LOGIN`、`RHYTHM` 或 `REL-BANGDREAM-120` 的界面与有效帧验收。

游戏实际游玩期间应避免这类只读查询与注入手势重叠。日志事件投递数只表示 UIKit 排队和投递情况，不能换算成物理触点数或音符命中数。需要核对重启后的安装数据时，主队列应把采集安排在稳定页面或长测前，并保留真实用户操作与注入操作的来源记录。

## 离线复算

在仓库根目录执行以下命令。`--offline` 复算真实安装归档、历史安装登记回执、160 条请求编码与五份真实游戏事件摘要，并写出 `offline-results.json`。`--events` 只读取真实 `game-summary.json` 的游戏事件，按时间戳合并同进程多份采集，以 `TitleController:GameStart` 为零点，截止首次主页初始化。退出码 0 表示所选范围通过，1 表示发现明确错误，2 表示证据尚不足以判断完整启动结果。

```sh
python3 -B sprints/20261215/unity-data/verify-collection.py --offline
python3 -B sprints/20261215/unity-data/verify-collection.py --run owner-1412 --events current
python3 -B sprints/20261215/unity-data/verify-collection.py --run owner-1412 --events restart draw
python3 -B sprints/20261215/unity-data/verify-collection.py --run sound-1412 --events launch live
python3 -B sprints/20261215/unity-data/verify-collection.py --run sound-1412 --events launch
```

本轮真实复算结果如下。

- `offline-results.json` 的结果指纹为 `67abea5a4ff09bf87623384364dad5605cb501fb7bead5fe04bbcc4287c21476`。74 项安装资源、8 个子目录、427013457 字节、160 条计划请求与最大 174 字节编码均复现。历史三次到达主页的启动记录分别有 15、0、0 条明确主数据错误。
- `owner-1412-eed6b4427376215d-events.json` 记录 15 条主数据错误，全部涉及文案，退出码为 1。
- `owner-1412-56a58db882fbfdb8-events.json` 合并 `restart` 与 `draw` 后到达主页，记录 0 条错误，退出码为 0。
- `sound-1412-7a4eff22e43d790e-events.json` 合并 `launch` 与 `live` 后到达主页，记录 0 条错误，退出码为 0。
- `sound-1412-ae43fab4a51ac5e0-events.json` 只含 `launch`，未观察到主页初始化，退出码为 2，已见错误数为 0，完整错误数保持未定。

真实设备采集完成后，可用下列命令从保存的回执偏移开始重新核对请求、编号文件、SHA-256、序号与最终 JSON，要求结果逐字节一致。

```sh
python3 -B sprints/20261215/unity-data/verify-collection.py --replay "$report_name" --run "$run_name"
```

`pipeline-01-title` 的请求 007 至 166 与 `queue02-ready` 的请求 011 至 170 已在本模块分别复算。保存的真实报告为 `pipeline-01-title-007-data.json` 与 `queue02-ready-011-data.json`，复算结果均与原文件逐字节一致，SHA-256 分别为 `fe278e804b77c55fdd9cd6a8bd34f4ac49deaa8367eed49f8c5a5072fb494c30` 和 `a7229bba486ee3c6f57150a48ef7967658387183956d82b847de0e201f22bab9`。两次的 160 条回执全部通过，8 个目录未发现额外、缺失或不可读项目，74 个 `Data` 文件的大小与 SHA-256 全部匹配，合计 427013457 字节。退出码为 2，原因是缺少可信运行时主数据预期清单，安装包资源核验本身通过。

## 当前限制

`unity-audit.inc` 已通过 iOS 17 SDK 的严格语法检查，但尚未合入共享构建，也没有真机回执。可信运行时主数据预期清单与 500 个真机字形测量仍缺证据。正式节点 `UNITY-DATA` 仍以 `results.json` 的结论为准，状态为 `FAIL`，历史启动加载错误下限为 15，运行时清单覆盖率、缺失项、缺字数和轮廓匹配率保持未测。
