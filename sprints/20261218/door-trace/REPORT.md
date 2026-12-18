# 原神开门：Windows 本机逐步骤回放与 offset 实测

2026-12-18，`P0-UPSTREAM-GFX`，采集提交 `fc7ebd2d5023864ad5af711e0399c334369acdc0`。**稳定 60 FPS：FAIL。** [win73trace01](../live-upstream-win73trace01/REPORT.md) 在 301.930617 秒完成 7722 帧，平均 25.575 FPS，1% Low 13.625，0.1% Low 7.891。使用[前一组](../door-image/REPORT.md)相同的 offset 镜像，不是新驱动或新性能纪录。完整读回证实偏移分支确实执行，但未显示相对历史 reuse 的整帧收益。不改默认驱动，不降低画质、分辨率、采样或温控标准。

## Windows 采集与复建

工作区 `C:\Users\he\.config\alma\scratch\UniXNU-elish`，Ubuntu WSL2 `misaka`，D 盘只读。`scripts/elish-hil/run.py add` 的 `--door-trace` 仅用于本机原神独占任务。在游戏启动前列一次崩溃目录。设备窗口结束且保存 21 张定时截图后才开始读取统一日志。检查窗口、进程、认证通道、剩余时间和读回长度，单份最多 20000000 字节，合计最多 25 MiB，保留看门狗收尾时间。读取的是 `stat` 时已存在的前缀，不宣称包含此后尚在缓冲区的日志。若有新 `.ips`，仅登记名称并报告异常，不读报告内容。

本场 `win73trace01` 的 [实测报告](../live-upstream-win73trace01/REPORT.md) 列出了串口、截图和自动归还凭据。`.local/gfx-hil/win73trace01/result.json` SHA-256 `ddc98f4e02bc11c26f14ed612dd1e023dc434778f67e3c145bfde84632fb48f4`。其 `files` 逐项绑定了请求响应、`door-state/source.json`、`door-state/new-reports.json` 和 4 个时钟及日志文件。合计 22372064 字节，无单项超过 20 MB。508 次请求均成功。未发现新增 `.ips`，也没有 GPU 故障、重启、SMMU 故障、VM 失败或显存拒绝。未测试游戏世界、账号登录和邦多利；不外推为系统全程无崩溃。

`tier_2 pre_review` 通过 200 项补丁，准备 450.812 秒。设备占用 965.724 秒，任务执行 541.160 秒，队列分析 1.782 秒。`COM5` 收到完整到期行。`t=900` 的接收、退休和全局退休计数均为 18909；看门狗自动归还唯一 `551038f4`、`elish`、`18d1:d00d`。已检查锁释放和本场暂存清理。只读 `finalize upstream` 通过证据核验，`pass_nodes=[]`、`applied=false`，没有用采集成功替代节点验收。

### 固定解码器

[door_trace.py](../../../scripts/wsl/door_trace.py) 使用 Git 已纳入的 `.local/gfx-work/weather-trace/src/main.rs`，不使用外部未跟踪程序。以 `scripts/bangdream-trace/Cargo.toml` 和 `Cargo.lock` 固定依赖，`macos-unifiedlogs` 0.7.0，锁文件 SHA-256 `30967efc7be25ec8a2c1438edb36eeb92f88acac847073f504b483c4f194d5a1`。从完整 `timesync` 条目中取最后一次启动标识并核实 625/12 时基，代替 macOS `/usr/bin/log`。只取同一启动及游戏 PID，保留图形字段，过滤敏感值和本机路径。原始日志不写入 Git。

WSL 中执行 `rustup run 1.100.0 cargo fetch --locked --target x86_64-unknown-linux-gnu`，41 份源码归档共 4459342 字节。随后 `cargo build --frozen`，本机解码器 SHA-256 `ab8929fc398cff36e93edef808916680382fec482e1b5ab7a8f2764562fedf30`。三份历史对照从原始日志和时钟独立解码，只用回执中的摘要作最终比对，22119 条记录的序列化结果逐字节相同。

| 场次 | PID | tracev3 数 | 事件 / 渲染 / 附件 | profile SHA-256 |
|---|---:|---:|---|---|
| door73aq | 367 | 4 | 7335 / 3120 / 45 | `3f50a6877d32330dd61ac4184019d36cf6237576eaeaa03046abd1b07231dcce` |
| door73ar | 391 | 3 | 7511 / 3051 / 45 | `d0a8a2d9fa5425b377b72805335be3e7498538a3b85bdfc87a5752bc4e01f07d` |
| door73at | 380 | 4 | 7273 / 2996 / 45 | `b4c8a781a10d6a9bbc30bc40f96d866ea37712a3f95c1439794ef70f407ad151` |
| win73trace01 | 365 | 3 | 7124 / 2885 / 45 | `859224f8b93f699ca6f56755b0a9314194c2c6417272440f6858b4b4eacb4111` |

原始历史文件：D 盘仓库 `.local/gfx-hil/<场次>/door-state/{timesync,Persist,Special}/`。新场次同结构在 C 盘。派生 profile 仅在 C 盘 `.local/win-draw-work/trace73-01/win73trace01-profile.json`，不更改已归档的场次。双仓非阻塞独占预留 2 GiB 后执行；最后一次实测合计 18429895680 字节，C 卷可用 185815064576。解码目录最大文件 8831104 字节。未写 WSL `build`，其 4 GiB 预留缺口仍为 178944334 字节，不做清理。

## 同场景结果

对照为 [door73at](../../20261217/live-upstream-door73at/REPORT.md) 的历史窗口，并非同日交错多次实验。[analyze.py](analyze.py) 复用既有逐步时序和编码分析。核对同一场次全部 PID、21 张截图摘要、运动、视图与请求帧率。两组 26 步的尺寸和采样向量逐项相同，主场景 1638×1024、粒子 819×512 四倍采样、画布 2560×1600。按槽位及绘制序号对齐 441 条 `detail code`，去掉跨场变化的 `seq` 后全部字段相同，`early=0`，归一化摘要 `f0d8d0ea068329e88a49568fc44381c609bbdbc2a05865f798fb057b93695184`。仅覆盖抽到的绘制，不能当作所有着色器或游戏内设置菜单的逐项验证。

同档位比较使用有效传感器读数夹住的连续档 5 区间，相邻温度取样跨度不超过 4 秒。方法计数只取首尾快照均完整落入该区间的批次差，按原抽样比例 32 倍估算；线程统计只取完整覆盖的快照，按每段完成数归一后取均值。GPU 仅选本帧所有步骤的记录时间均在同一稳定区间内的样本，排除带绘制探针或硬件计数的帧。三个样本集覆盖不同，耗时不能相加。时间单位为毫秒。

| 温控档 5 | 完成间隔数 / FPS | 方法区间 / 帧数 | 编码 CPU 样本 / 每帧均值 | 索引绘制 | 创建 / 结束编码 | 状态及其他 |
|---|---|---|---|---:|---|---:|
| reuse | 3810 / 26.388 | 17 / 3616 | 35 / 25.356 | 14.785 | 2.079 / 3.885 | 2.975 |
| offset | 4384 / 25.929 | 15 / 3130 | 37 / 27.396 | 16.661 | 2.212 / 4.018 | 3.128 |

| 温控档 5 | 保留 / 完整帧 | 第 4 / 9 / 13 步 | 三步合计 | 分箱后合计 | 全步骤跨度 | 扣除最慢一步 |
|---|---|---|---:|---:|---:|---:|
| reuse | 43 / 46 | 4.484 / 6.365 / 5.802 | 16.651 | 15.720 | 27.786 | 21.447 |
| offset | 45 / 48 | 4.423 / 6.359 / 5.680 | 16.507 | 15.584 | 27.419 | 21.084 |

全窗口 33 对状态与偏移快照覆盖 6594 帧，检查 18840109 次，跳过 850626 次缓冲区设置及 1203720 次渲染状态设置，每帧合计 311.548 次。另有 3728204 次同对象只改偏移，平均每帧 565.393 次。这些调用仍执行 `setBufferOffset`，不是省去 565 次调用。编码 CPU 全窗口均值 27.987，索引绘制抽样估计每帧 186.43 次、每次 91.916 微秒，共 17.136 毫秒，占批次耗时 59.076%。历史 reuse 同口径为 14.770 毫秒。不能从单次非同期对照断言差异全部由 offset 导致。

offset 全窗口应用间隔均值 / P50 / P99 为 39.099 / 40.125 / 57.844，GPU 均值 29.471，最小值 28.112。7721 个完成间隔中没有一个 ≤16667 微秒。合成每秒 25.579 次，面板 120 Hz。超过 100 毫秒的 6 个应用间隔均不在截图标记前后 5 个间隔内；显示 `Δdone` 超过 100 毫秒的 7 个间隔全部伴随 `Δsubmit` 超过 50 毫秒。最慢的 `n=7823` 两次提交相隔 310.488，当前围栏段仅 2.203。没有证据支持降低截图频率或放宽围栏。

去除计数和绘制探针后，全窗口保留 75/81 帧，三步逐帧合计中位数 16.513，跨度中位数 27.511。即使每帧完全扣除最慢一步，剩余跨度中位数仍有 21.129。若仅压缩这三步的分箱后工作，其余固定，逐帧达到 16.667 的必要削减比例中位数为 69.442%，并非预期收益。下一项可检验的对照是保持前导、相同图形规格和温控，单独核对索引绘制紧凑路径命中、退回与线程 CPU，并同步记录三步耗时。不能直接把已有的多项叠加构建当成单变量，或再次盲启动相同镜像。

## 离线复核

在 C 盘仓库的 WSL 根目录执行。首次补依赖在 `door_trace.py` 命令追加 `--fetch`，正常复算不联网。`test-door-trace.py` 7 项通过，覆盖时钟、PID、数据过滤、剩余时间、短读、截断、重连、配额和新增报告。`host-cost.py` 的新路径参数不改变默认值，`aq/ar/at` 三份历史完整返回值与 `fc7ebd2` 一致。`analyze.py` 标准输出 SHA-256 `a2b0cd8dccbcf5107dde0c51cf08f5c1c92f051aa08c7801387674ca6983facf`。

```bash
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
export TMPDIR="$PWD/.local/win-draw-work"
export PYTHONPATH="/mnt/d/workspace/git_repo/UniXNU-elish/.local/python-wsl:$PYTHONPATH"
python3.12 -B scripts/wsl/test-door-trace.py
python3.12 -B scripts/wsl/door_trace.py trace73-01 --run win73trace01
python3.12 -B sprints/20261218/door-image/compare.py win73trace01
python3.12 -B sprints/20261218/door-trace/analyze.py
```
