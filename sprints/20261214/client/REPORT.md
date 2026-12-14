# 邦多利 10.1.3 客户端准入

2026 年 12 月 14 日，Xiaomi Pad 5 Pro `551038f4` 运行 iPadOS 17.7.11 `21H461`。游戏 `com.bilibili.star` 为 10.1.3 build 32，三次启动使用同一安装包，SHA-256 为 `99edc111ba184c372a488b566618f8a3d2cf82d54e5dbc5807cbbe17b48ed333`。三次临时镜像分别通过 53 项补丁核验，480 秒看门狗到期后均返回 `551038f4`、`elish`、`18d1:d00d`。[设备与启动记录](../elish-weather-display/forecast.json)

游戏公告给出的维护时段为北京时间 13:00 至 15:00。在维护结束后的三个独立启动中，每次只轻点一次标题画面的开始按钮，均直接进入账号登录页。登录测量首尾六份控件树都读到 34 个控件，含手机号提示和“下一步”按钮。每次启动的两个登录截图都能看到登录框。版本准入采用进入账号登录页、点击后有非缓存 HTTP 200 响应、HTTP 426 为零且没有维护拦截作为联合判据。三次全部通过。网络摘要没有提供逐条请求的 URL，不能指定其中哪一条是版本接口。账号登录到选曲页面由 `LOGIN` 节点验收。[维护公告](../elish-performance/maintenance.png)

| 场景 | 构建提交 | 游戏 PID | 打开游戏 | 轻点开始 | 读到登录页 | HTTP 200 | 点击至登录前非缓存 200 | HTTP 426 |
| --- | --- | ---: | --- | --- | --- | ---: | ---: | ---: |
| perf42 | `eda790e` | 320 | 15:00:48 | 15:01:49 | 15:02:07 | 58 | 13 | 0 |
| perf43 | `0a66a15` | 333 | 15:14:09 | 15:14:44 | 15:15:05 | 58 | 11 | 0 |
| perf44 | `cae33d7` | 330 | 15:27:02 | 15:27:37 | 15:27:58 | 57 | 18 | 0 |

CFNetwork 共有 188 条摘要。除表中的 173 条 HTTP 200 外，每次启动有 4 条请求失败，状态为 −1，发生在读到登录页之前。三次 HTTP 502 分别出现在 15:03:31、15:15:41、15:28:36，均晚于当次登录页计时结束。每条摘要的时间、返回码、缓存状态和响应字节数保存在[逐请求记录](launches.json)。

下图从上到下依次为 `perf42`、`perf43` 和 `perf44`。从左到右依次为标题页、登录页计时前和计时后。

![三次独立启动的标题页和登录页](launches.png)

## 证据与复核

以下目录都包含 `boot.log`、`console.log`、`requests.jsonl` 和 `002.txt`。每张图都按设备的横屏方向转正并等比缩小。

- `.local/gfx-hil/perf42-forecast-resume/` 的 `053.png`、`058.png`、`064.png`、`059.json`、`065.json`，以及 `capture-later.jsonl` 和 `city/weather.logarchive`。
- `.local/gfx-hil/perf43-forecast-resume-wide/` 的 `047.png`、`051.png`、`055.png`、`052.json`、`056.json`，以及 `capture.jsonl` 和 `weather.logarchive`。
- `.local/gfx-hil/perf44-forecast-resume-wide-tap/` 的 `047.png`、`051.png`、`055.png`、`052.json`、`056.json`，以及 `capture.jsonl` 和 `weather.logarchive`。

在仓库根目录执行以下命令。复核程序使用原始 tracev3 和系统日志索引，按启动 UUID、进程、线程、时间戳匹配，核对系统共享缓存、应用 UUID 和 CFNetwork 记录格式。安装包使用的应用程序 UUID 为 `473CEBD2-D493-3B8C-9A85-BEEA247CAE6C`。成功输出 `CLIENT PASS 3 188 0`。

```bash
evidence=.local/elish-display/venus-hwdec/apple-evidence
env TMPDIR="$PWD/.local/gfx-work" PATH="$PWD/$evidence/tools:$PATH" python3 -B sprints/20261214/client/verify.py --decoder .local/p2-work/logdecode/target/debug/bangdream-trace --cache "$evidence/dsc-21H461/dyld_shared_cache_arm64" --output .local/gfx-work/client-check.json
cmp sprints/20261214/client/launches.json .local/gfx-work/client-check.json
```
