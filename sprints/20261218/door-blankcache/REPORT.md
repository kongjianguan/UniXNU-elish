# 原神 7.3.0（1277）：编码工作线程的空颜色槽复用

2026-12-18，C 盘独立 `main` 从 `b436352` 接续。以 `mrt` 作控制，实验组 `blankcache` 仅改变工作线程恢复描述符的方式。单色和多目标分别每次写入 7 和 5 个相同空槽；本次尝试跳过相邻同类快照中未变化的空槽写入。保留所有活动附件、查询、画质、分辨率、采样、绘制与温控。历史 `door73at` 为 26.426 FPS，稳定 60 FPS 仍 **FAIL**。

`--wsl-check` 与 `--no-pull --dry-run` 只读复测：WSL `build` 仍占 17,358,813,518 字节，20 GiB 上限减实占余 4,116,022,962 字节，距 4 GiB 构建预留还差 178,944,334 字节（170.65 MiB）。唯一阻塞 `wsl_build`，`candidates=[]`，`planned_bytes=0`。不清理、移动或压缩历史数据，不启动设备。

首组 `win-blank-mrt-01` / `win-blank-cache-01` 实际编译、签名与验包通过，Windows 专项 10 项通过。检查 Mach-O 导出表时发现两个 `workspace` 局部静态对象以 `weak_def, per-thread` 导出。为避免跨组件合并，将 `workspace()` 限定为隐藏可见性，并增加导出表门禁。首版实验包保留作诊断，不用于上机，修订版使用新标签。初版补丁 SHA-256 `4f9af2a20ac5268a086abd48135205d575c7cf36644f2f2a0022af830917c16e`，相对于修订版仅少 `workspace()` 声明前的 `__attribute__((visibility("hidden"))) `。

## 结论

实现 `1af5d2658419b926a85bc6a4bf1bc5883814742a`。最终对照为 `win-blank-mrt-01` / `win-blank-cache-02`，两组真实 arm64 编译、签名、验签、打包、独立读回和单变量比对 **PASS**。单色和多目标命中分别跳过 840 和 600 字节空槽写入。WSL x86_64 主机微基准每 26 次恢复的中位耗时在模板稳定时下降 31.28%，每次变化时反而增加 35.61%。因此只提供可选实验，不替换默认路径。没有新的实机 FPS 或画面证据，不修改 DAG。

工作目录 `C:\Users\he\.config\alma\scratch\UniXNU-elish`，Ubuntu WSL2 / misaka、Python 3.12、Clang / LLD 20，`D:\workspace\git_repo\UniXNU-elish` 仅作只读供体。Node 调用原 Alma CLI，`herdr workspaces` 和 `herdr chats` 可查询，原目录有 1 个会话、0 空闲，未新建或抢占。

## 改动边界

- [mrt](../door-mrt/REPORT.md) 每次从 552 或 792 字节的队列快照恢复 1,272 字节 `NmbRenderPassDescriptor`。原方案已经压缩了跨线程传递，本次只针对消费端重复展开的空颜色槽。`offset → passpack → emplace → mrt → blankcache` 仅末项为新变量，没有叠加 `sparse`、`indexfast`、`noubo`、`hotorder` 或 `nohoist`。
- 两个模板实例各自使用每线程独立工作区。先写当前前缀（单色 1 槽，多目标 3 槽，双目标的槽 2 原样保留）。首次使用填满其余槽，随后仅当保存的第一个空槽与本次快照模板全部 120 字节相等才跳过填充。原布局检查已保证该后缀中各槽完全相同，不把空槽当作全零，保留负零等位模式。不同则重填全部空槽。
- 所有资源指针、深度、模板、尾部 72 字节及可见性查询在每次调用前重写，绝不把上次的活动资源当作命中。`nmb_render_encoder_new` 同步接收只读描述符，沿用原栈描述符的调用期约束。查询按原 acquire 规则按需清空；不提前判定。重入选择独立栈副本且强制填满，作用域退出恢复 `busy`，不覆盖外层。错误处理、强引用、解析副本、队列刷新阈值和诊断回退没有变化。
- `filled` / `kept` 以工作线程实际填充 / 跳过的**槽数**计，单次加 7 或 5。`pass-cost.py --blankcache-pair` 验证模式、同版本补丁、字段完整、时间配对、累计单调、入队守恒、双目标和三目标命中以及 `kept` 有增量。累计已消费槽数不得超过 `7 × packed − 2 × (dual + triple)` 加 14 槽的异步读数容差。区间内入队与消费边界会错开，分列 `issued_slots` 和消费增量，不强制二者相等；`avoided_bytes=120 × Δkept` 不等于实际内存总流量或 GPU 时间。

## 已签名 ARM64

`blank-binary.py` 复用方法表、函数边界、调用桩、入队写入检查和包来源比对，针对当前 LLVM 20 输出核对冷热分支。两组渲染入口均为 `0x31528`，完整回退复制点 `0x32480`，多目标 480 字节入队复制仍在 `0x32d14`。单色 / 多目标槽长度为 608 / 848，仍各有两次强引用和 `Make` 分类。地址仅指本次本地签名成品。

|检查|单色（含无颜色）|多目标|
|---|---|---|
|控制回调 / 创建调用|`0x7b918` / `0x7bbd0`|`0x7b5bc` / `0x7b788`|
|修订版回调 / 创建调用|`0x7ba74` / `0x7bdb4`|`0x7b5d0` / `0x7b8cc`|
|120 字节 `_memcmp` / 相同跳转目标|`0x7bb1c` / `0x7bf1c`|`0x7b6e0` / `0x7ba34`|
|不同或重入填充起点|`0x7bb2c`|`0x7b6f0`|
|跳过的空槽区间与指令数|`[120,960)`，97 条|`[360,960)`，54 条|
|命中仍写 / 跳过（字节）|432 / 840|672 / 600|
|TLS 描述符 / 存储偏移|`0x1d12af0` / 2,208|`0x1d12ad8` / 928|

控制组逐字节覆盖 1,272 字节，含多目标 `0x7b5fc` 的 360 字节 `_memcpy`。修订版前缀改为内联加载和存储，不意味着消除这 360 字节。复核前缀、空槽填充与 `[960,1272)` 的写入来源，命中分支越过填充后汇入计数与后缀恢复；同时检查首用、重入、查询、创建和 `busy` 恢复指令。两个工作区相隔 1,280 字节，`__thread_bss` 从 449 增至 3,009 字节，每线程增加 2,560 字节。最终导出表不含 `NBPassPrefix`。上述数值是特定指令块的静态差别，未扣除 TLS、比较和原子计数开销，不是整函数等价证明或设备加速比。

## 夹具与主机计时

`test_pass_emplacement` 从真实打补丁源码抽取批次、快照、工厂及普通任务转发，核对查询、错误和回退。`batch.mm` 的主机 C++17 / ARC 夹具模拟引用计数和批次交接，混排单色、双目标和三目标，清空源对象后在独立线程逐字节核对。两轮各 129 次，跨 16 KiB 块和 64 条刷新边界；实验组每轮实际填充 132 槽、跳过 599 槽。额外覆盖同线程重入、另一线程首次使用、创建返回空指针、正负零、查询清空后重新赋值、逐个改变空槽 104 个非指针字节并重复确认命中。原布局负例覆盖纹理和解析指针。ASan / UBSan 复跑通过，未将检测选项加入 iOS 组件。

`bench.py` 核对两份前端源码及 ABI 头与对应 `build.json` 一致后，编译 `restore.cc`，绑定 WSL x86_64 逻辑 CPU 0。使用历史 26 步颜色数量顺序和合成字段，每组先逐字节还原核验，预热 2,000 轮后计时 100,000 轮，10 对进程交替先后。只测恢复至不可内联的读取屏障，包含新计数器；不含真实 Rust 创建、队列、GPU 和系统负载控制。两种输入均断言实验消费的 17,000,000 个空槽全部符合预期。单位为每 26 次恢复的纳秒，依次列出 10 个进程平均值和中位数。

|合成模式|10 次测量（ns）|中位 ns|
|---|---|---:|
|稳定，控制|362.096, 332.349, 365.000, 358.835, 364.114, 348.046, 362.700, 342.190, 368.114, 330.019|360.4655|
|稳定，实验|238.422, 252.149, 249.997, 260.300, 245.414, 242.943, 244.851, 243.298, 252.832, 251.219|247.7055|
|每次变化，控制|364.762, 361.039, 479.094, 330.627, 366.878, 345.621, 340.041, 334.385, 341.188, 381.593|353.3300|
|每次变化，实验|502.446, 478.494, 479.777, 459.297, 456.648, 489.729, 475.379, 482.012, 481.338, 459.656|479.1355|

即使全命中，主机中位数也只差 112.76 ns/26 次。没有依据把该差值外推到 SM8250，更不能把它当成毫秒级帧率瓶颈已解决的证据。若上机命中不足或实际帧时间无改善则保留 `mrt`。

## 历史复算

从只读供体 `.local/gfx-hil/{door73aq,door73ar,door73at}/` 的 `console.log`、`boot.log`、`result.json`、`door-state/profile.json`、`door-window.json`、`door-samples.jsonl` 及引用截图复算。沿用原窗口、镜像摘要、同 PID、运动、异常与恢复检查。档 5 列只比较共同温控档；4+9+13 在剔除计数器、绘制探针所在完整帧后同帧求和取中位。

|场次|全窗 / 档 5 FPS|图形 / 编码 CPU ms/帧|Make 估计 ms/帧|GPU 均值 ms|4+9+13 中位 ms|
|---|---:|---:|---:|---:|---:|
|door73aq|24.911 / 24.832|15.102 / 29.440|2.567|29.550|16.509|
|door73ar|25.519 / 25.635|14.633 / 28.076|2.328|30.111|16.759|
|door73at|26.426 / 26.388|13.822 / 25.224|2.044|29.976|16.714|

三场均为 20 个单色候选（含第 6 步纯深度）和 6 个多目标候选。若全部符合快照要求且工作区已预热、空槽始终相同，单帧上限为 `20 × 7 + 6 × 5 = 170` 槽，即 20,400 字节。历史日志无法证明全部空槽相同，更没有实际 `kept` 或 `filled`。`Make` 是所有编码器创建的工作线程抽样估计，仅其中一段为描述符恢复。

[door73at](../../20261217/live-upstream-door73at/REPORT.md) 300.457596 秒完成 7,940 帧，1% / 0.1% Low 18.090 / 12.394 FPS，帧时间中位 39.472 ms、P99 48.895 ms。33 个统计快照覆盖 6,813 个完成事件与 177,138 个通道。`door73ar` 的历史 SpringBoard 报告不作零新增报告的验收凭据。GPU 与编码 CPU 仍分别超过 16.667 ms 预算，不能相加；游戏世界未验证。

## 构建回执与大文件

控制 / 最终实验分别为 224 / 225 个输入、39 / 40 份补丁，79 份源码仅 `NativeBridgeMetalFrontend.mm` 改变，SHA-256 为 `1b3d39b4a769b243624029dc547e83451f03905f75a0a27537ab058df1abb737` / `b9aaea8a68f5683a3a153a643e47a1219b224abce1282f9a6b2b43fca607e403`。首版前端为 `75fb4700774e34c3b9b4e8eb6c784ab974cfae527ee71830d7519d79f995bdcb`。最终新增补丁 `metal-render-blankcache.patch` 摘要 `7f4ae61daa47a4b131aff1fa1ddda5af8d85a38ce4cf23178abbcba9a49ac1e6`。共用 Rust 库 `d2331ca16824c6f4116af764cff69740576c088146df169ed4d672a6a64946c2`、Turnip `92d0852d64d17446dabb89fcb3dee3831de452f52ebabdd0e5ccc93f25e57fe2`（CDHash `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`）、差分基底和 `noearlypreamble`。包内只有主程序、`gpu-build.json` 和 `_CodeSignature/CodeResources` 变化。

|C 盘 `.local/gfx-work/yuanshen/` 标签|字节|主程序 SHA-256|CDHash|压缩副本 SHA-256|
|---|---:|---|---|---|
|`win-blank-mrt-01`|32,033,936|`f5024a771cab5dcadba31b5558bd275aa5ed3f89d80bf0c4e41036511131ae3b`|`b46e7bea0803e478ddf7e97e263b5c980da5d94f`|`6d8570b7d04ff194741160b987712a525f9033e941da0a9e7d2ca61a90e4dff6`|
|`win-blank-cache-01`|32,034,272|`88e4cd9843fd408b7cb3d45e6dbd394d33705e8a8dd165ecaad27bcbd07935c5`|`9b1d76f3eeeaa9dab5551dcebc7dd08081201483`|`035949f6872ca8b44ebe759fc1dfad89f34abf817d51bf3b0a59490e7b83efe2`|
|`win-blank-cache-02`|32,033,936|`d3091f4b67164074126bfa17d2b1245d34b49c3177a1acfbce1372daaed6fa77`|`2d8c41eb1cd7beb1ee3600cb00fc4843c3679f8a`|`838b8e70307fc2664d523c81110c7e58fe9ffeee28f0da2f0f8197264562460e`|

超过 20 MB 的新增持久文件为上述三个标签下的 `NativeAdrenoMetal.bundle/NativeAdrenoMetal`，依次用于控制、首版诊断、最终实验。每份保留同目录 `offline-package/payload.tar.gz` 压缩副本及 `build.json` 回执。重建需要本轮受控源码、固定输入、合法 SDK、LLVM 20、差分基底、真实签名工具和本机授权密钥，必须用新标签。首版另需上述旧补丁并复现初版导出条件，只用于溯源；新 UUID 与签名不保证相同。三份均未提交。

修订版首次尝试在本地 512 MiB 预检子进程非零退出时停止，未生成目标，子进程未透出具体原因。独立复查 `--dry-run --peak-mib 512` 允许后，保留原独占和预检重试通过。第一次单独签包时抑制输出的管道提前关闭，预留打印遇到 `BrokenPipeError`，尚未开始打包。确认目标包不存在后改为完整消费输出，再次独占预检、打包和独立验包均通过。没有绕过门禁、覆盖或删除已有组件。

## 空间与整机阻塞

预检最大 VHDX 实占 161,651,490,816 字节，距 220 GiB 硬限 74,571,710,464，宿主可用 187,061,440,512，虚拟盘可用 951,311,396,864。C+D 独占复测合计 16,190,852,096，距 68 GiB 硬限 56,823,591,936 字节。组件在 C 盘构建，不用其他卷余量抵扣 WSL `build` 缺口。

`/home/misaka/workspace/unixnu-elish-build/build` 的 `hil-pack` 12,710,174,345 字节、`hil-images` 412,273,958 字节，所有 `.log` 仅 581,922 字节。[此前核对的四对副本](../door-pass/REPORT.md) 和增量缓存仍受保护。未发现不删历史、不移动目录且满足完整预留的解法。

`audit-reuse.py` 只读复查 473 项：181 受控、280 本机、4 历史 Git、2 匹配副本、0 变化、6 缺失。`.local/images/door-73depth/` 仍缺 `door-73depth-debug-hil.img`、`release-recipe.toml`、`door-73depth.manifest.json`、`build-receipt.json`、`report.json`、`invariants-receipt.json`。C、D `.local/images` 与 WSL 两个镜像目录共 77 份完整调试镜像，没有对应的 `mrt` / `blankcache` 对照镜像。未下发组件、启动或刷写设备，本轮无新串口、截图和看门狗恢复凭据。

## 复现与验收

在 C 盘副本的 WSL 根目录执行，前置输入见[离线构建](../door-draw/REPORT.md)。下列 `local-pair.py` 只验包，重建使用新标签并加 `--build --key` 指定本机授权密钥文件。`bench.py` 固定绑定本次两份回执。

```bash
set -eo pipefail
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH"
export MAGICK_TEMPORARY_PATH="$TMPDIR" PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs"
suite=sprints/20261218
python3.12 -B "$suite/door-draw/local-pair.py" --experiment blankcache win-blank-mrt-01 win-blank-cache-02
python3.12 -B "$suite/door-blankcache/blank-binary.py" win-blank-mrt-01 win-blank-cache-02
python3.12 -B "$suite/door-blankcache/test-blank.py"
python3.12 -B "$suite/door-blankcache/bench.py"
python3.12 -B "$suite/door-pass/pass-cost.py" --root "$src" door73aq door73ar door73at
for name in mrt emplace pass sparse render index; do
    python3.12 -B "$suite/door-$name/test-$name.py"
done
python3.12 -B "$suite/door-draw/test-hotspots.py" -v
python3.12 -B scripts/wsl/test-windows.py
ELISH_BATCH_SANITIZE=1 python3.12 -B scripts/wsl/test-windows.py WindowsTests.test_pass_emplacement
python3.12 -B scripts/test-gates.py
python3.12 -B scripts/validate-dag.py
bash scripts/check-docs.sh
```

空槽 2、多目标 2、原位 2、快照 10、稀疏 4、渲染 5、索引 4、绘制 3、Windows 专项 10、机器门禁 50，共 92 项通过。旧组 `door73at door73ar` 输入 `--blankcache-pair` 时按预期因补丁集合不符被拒绝。DAG 50 节点和 Markdown 同步。

上机需先满足完整镜像、预留、preflight、scaffold、tier_2、独占与巡检要求。只经 `win-hil` 临时启动带 R45 900 秒看门狗的 `-debug-hil.img`，核实同一 `551038f4 / elish / 18d1:d00d` 自动返回。极高仅调帧率至 60，保持 2560×1600 画布、1638×1024 主场景和 819×512 四倍采样粒子。动画持续运动后观测至少 300 秒，每 15 秒截图，同 PID 统计实际完成帧。用 `pass-cost.py --blankcache-pair <mrt场次> <blankcache场次>` 比较同布局、共同温控档的跳过率、编码 CPU、队列等待、完成帧率及低分位；仍需无新增报告、拒绝或 GPU 故障。
