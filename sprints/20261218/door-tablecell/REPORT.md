# 原神 7.3.0（1277）：复用一张稀疏绑定表的存储

2026-12-18，C 盘独立 `main` 从 `fde78d6` 接续。`sparse` 已消除未触及槽的构造与析构，但每个启用缓存的渲染编码器仍会分配、释放一张 3,264 字节的表。本轮以 `sparse` 为控制，`tablecell` 只复用存储，不复用对象、绑定状态或强引用。不是在 `blankcache` 上叠加变量。保持画质、分辨率、采样和温控。`door73at` 基线 26.426 FPS，稳定 60 FPS 验收仍 **FAIL**。

只读 `--wsl-check` 和 `--no-pull --dry-run`：WSL `build` 占 17,358,813,518 字节，20 GiB 额度还剩 4,116,022,962，距 4 GiB 构建预留仍差 178,944,334 字节（170.65 MiB）。唯一阻塞为 `wsl_build`，`candidates=[]`、`planned_bytes=0`。未清理或移动数据，未启动设备。

## 结论

实现提交 `8064ebdf33040d22a5b08c98de5eb6456222ecdf`。`win-cell-sparse-01` / `win-cell-table-01` 两组 arm64 组件实际编译、签名、验签、打包、读回和单变量对照 **PASS**。会话恢复后独立复验两包通过。静态槽空闲时跳过堆分配和堆释放，忙时回退，所有强引用仍逐个析构。WSL 主机串行中位数仅差 2.08 ns/表，样本范围明显重叠，不能据此确认性能改善。保留为可选实验，不替换默认路径，未改 DAG。

工作区 `C:\Users\he\.config\alma\scratch\UniXNU-elish`，Ubuntu WSL2 / misaka、Python 3.12、Clang 和 LLD 20。`D:\workspace\git_repo\UniXNU-elish` 仅作只读供体，HEAD `88144ab`。Node 调用原 Alma CLI 的 `herdr workspaces` 与 `herdr chats` 可查询，原工作区 1 个会话、0 空闲，未新建或抢占。

## 实验边界和计数

- 以[稀疏表](../door-sparse/REPORT.md)为控制，顺序 `offset → sparse → tablecell`，只在末尾增加 `metal-render-tablecell.patch`。不叠加描述符、队列、索引或着色器实验。构建时检查补丁集合及顺序、标志、签名和私有符号；从 `@implementation NBEncoder` 起的源码在两边完全相同。没有改图形命令、采样、分辨率、着色器或温控。
- 在组件内部保留单个按 `NBRenderBindings` 对齐的 3,264 字节静态区。类专用分配函数用 `atomic_flag` 获取独占权，成功时返回静态区，否则直接走全局分配器，不等待其他表释放。两种来源都运行相同的新对象构造。`unique_ptr` 销毁时先完成表析构，再按地址选择归还独占权或释放堆存储。旧掩码、位移和状态不会作为新绑定命中，未初始化的位置只在首次赋值后读取。没有延长资源寿命，也没有绕过 ARC。
- `detail sparse tables=… slots=… cell=…` 只给实验组增加最后一项，统计执行 `report()` 时使用静态区的表数，包含首次取得。`heap_tables=Δtables−Δcell`，`cell_pct=100×Δcell/Δtables`。不含未 `endEncoding` 而直接销毁的表，不把它当成帧数、实际堆分配总数或设备完成计数。
- `pass-cost.py --tablecell-pair` 要求控制组只有 `sparse` 实验标识，新组再含 `tablecell`，核实补丁摘要、共同温控档、附件布局、同 PID、窗口和异常。拒绝模式混淆、分片缺失、错序、超时、计数倒退、累计或区间 `cell` 超出表数加 2 的在途容差；全窗要求 `0 < Δcell ≤ Δtables`。沿用每表最多 158 个阶段槽及与通道数对账的检查。合成 20 表中 18 次独占得到 90% 和 2 张堆表；零命中、越界和错组负例均被拒绝。旧 `door73at door73ar` 实际输入新对照时因补丁集合不符被拒绝。

## 签名 ARM64 检查

`cell-binary.py` 从 Mach-O 方法表、函数边界、导入桩和指令定位，以下地址仅适用于本次成品。控制组 `init` / `endEncoding` 为 `0x1be64` / `0x1c274`，`0x1bef8` 调用 3,264 字节分配，`0x1c468` 调用按大小删除。实验组 `init` 位于 `0x1be80`，静态区 `0x1d1b130`，独占标志 `0x1e4079c`。

1. `0x1bf18` 的 `ldaxrb` 与 `stxrb` 及失败重试执行原子交换。`0x1bf30` 检查原标志，空闲直接跳至 `0x1bf4c`，忙时执行 `0x1bf40` 的 `__Znwm(0xcc0)`。两路共同清空六个稀疏掩码、管线和深度槽、状态有效位及计数。`0x1c854` 先比较表地址，只对独占表累加 `cell`。导出表无 `NBRenderBindings`。
2. `endEncoding` 清除表指针，`0x1c318` 调用析构，之后才比较存储地址。堆对象在 `0x1c32c` 调用 `__ZdlPv`，静态区在 `0x1c33c` 用 `stlrb` 归还。父类 `.cxx_destruct` 未正常结束时对应 `0x19800`、`0x19814`、`0x19824`。初始化替换原对象的分支在 `0x1bf98` 析构，`0x1bfa8` 释放堆或 `0x1bfb0` 归还静态区。
3. 控制 `0x74890` 与实验 `0x74948` 的析构体均 388 字节。核实 8 个直接调用均到各自 `_objc_release` 桩后，仅规范化这些调用，97 条指令全部一致。两处固定释放加六个倒序掩码循环，并非每表只释放八次。三个负例测试组覆盖错原子语义、条件反转、错误大小、未清掩码、归还地址不一致、漏析构和 ARC 目标漂移。这是 LLVM 20 特定输出检查，不是完整运行时证明。

## 主机夹具与计时

`test_binding_cell` 用真实打补丁源码抽取表，C++17 / Objective-C++ ARC 编译，主机以计数函数替代对象运行库。161 张串行合成表共触及 339 个阶段槽，两组都是 3,264 字节，所有非空释放次序一致，引用余额为零，实验组 161 次独占。覆盖满表、空表、单槽、混合槽、失效重绑和对象替换。额外检查重叠表、析构中重入走堆、跨线程销毁、无上报销毁和重复使用后状态清空。8 个线程同时持表仅 1 个取得静态区。`test_binding_cell` 与旧 `test_sparse_binding_lifetime` 另启 ASan 和 UBSan 通过，不将检测开关加入生产组件；未做 TSan 验证。

`bench.py` 先将抽取的两份前端与本轮 `build.json` 逐项核对，再用 `bench.mm` 在 WSL x86_64 逻辑 CPU 0 上计时。每表绑定 8 个阶段槽及管线和深度，包含构造、上报、模拟 ARC 和析构。预热 2,000 次后计时 200,000 次，10 对进程交替先后。串行全部独占；占用场景另持一张表使实验组全部走堆，不模拟多核竞争。表内计数和引用余额均断言。单位为 ns/表。

|模式|10 次进程平均值|中位数|
|---|---|---:|
|串行，sparse|58.410, 59.714, 58.299, 59.685, 62.747, 60.753, 58.980, 58.384, 64.295, 59.003|59.344|
|串行，tablecell|62.827, 74.102, 57.181, 57.304, 65.826, 57.020, 57.078, 67.639, 57.022, 57.224|57.264|
|占用，sparse|58.543, 58.899, 57.819, 58.552, 67.628, 60.162, 66.609, 63.357, 61.193, 59.824|59.993|
|占用，tablecell|70.855, 58.989, 58.681, 63.877, 62.684, 59.082, 58.410, 58.399, 58.822, 60.745|59.0355|

占用时也有约 0.96 ns 中位差，串行实验组部分样本慢于控制。该微基准不代表 iPadOS 分配器、真实资源、线程争用或 SM8250。额外原子交换、缓存行争用、计数和静态区常驻都是成本。不能由此外推 FPS。首次计量遇到并行门禁临时仓库的 `index.lock` 已消失，`du` 非零后按规则停止，等门禁结束才重测并运行；未改锁、未忽略读数错误。中断前机器门禁会话未取到退出状态，以恢复后完整复跑为准。

## 历史复算

只读供体 `.local/gfx-hil/{door73aq,door73ar,door73at}/` 下 `console.log`、`boot.log`、`result.json`、`door-state/profile.json`、`door-window.json`、`door-samples.jsonl` 及引用截图，复用原摘要、运动、面板、异常及自动返回检查。仅档 5 列按共同温控档筛选。4+9+13 列剔除有计数器或绘制探针的整帧后，同帧求和再取中位。

|场次|全窗 / 档 5 FPS|图形 / 编码 CPU ms/帧|Make / End 估计 ms/帧|GPU 均值 ms|4+9+13 中位 ms|
|---|---:|---:|---:|---:|---:|
|door73aq|24.911 / 24.832|15.102 / 29.440|2.567 / 5.079|29.550|16.509|
|door73ar|25.519 / 25.635|14.633 / 28.076|2.328 / 4.221|30.111|16.759|
|door73at|26.426 / 26.388|13.822 / 25.224|2.044 / 3.847|29.976|16.714|

[door73at](../../20261217/live-upstream-door73at/REPORT.md) 300.457596 秒完成 7,940 帧，1% / 0.1% Low 为 18.090 / 12.394 FPS，帧间隔中位 39.472 ms、P99 48.895 ms。33 个统计快照覆盖 6,813 个完成事件和 177,138 个渲染通道，即每事件 26 个。绑定检查 19,461,742 次，其中缓冲命中 878,877、渲染状态 1,240,848，纹理和采样器命中均为 0。`door73ar` 有历史 SpringBoard 报告，不作无新增报告验收。

按每通道一张稀疏表的假设，最多每帧避开 26 对堆操作，对应 84,864 字节申请量，不是实际物理写入、常驻内存减少或实测命中。历史没有 `tablecell` 数据。分配和归还主要在调用端，不等同于工作线程 `Make` / `End` 估计。GPU 与编码 CPU 分别高于 16.667 ms 预算，不能直接相加。未验证游戏世界。

## 构建与本地大文件

控制 / 实验为 222 / 223 个输入、37 / 38 份补丁，79 份源码仅 `NativeBridgeMetalFrontend.mm` 变化，SHA-256 分别 `a3681a11d06fa2863f5a003c5cee86ce075ceaac898e631b47cba720c3bbf94d` / `e9e20ed654eddbc3c2d8ee3a64da5a873f04136b70f854528dd1b5faeeec7219`。新增补丁 `3a23e12fb33280230ddf63e17007afd4125a882c68a98b4e924bb02249278b05`。共用 Rust 库 `d2331ca16824c6f4116af764cff69740576c088146df169ed4d672a6a64946c2`、Turnip `92d0852d64d17446dabb89fcb3dee3831de452f52ebabdd0e5ccc93f25e57fe2`（CDHash `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`）、差分基底和 `noearlypreamble`。包内仅主程序、`gpu-build.json` 和 `_CodeSignature/CodeResources` 变化。

|C 盘 `.local/gfx-work/yuanshen/` 标签|主程序字节|主程序 SHA-256|CDHash|压缩副本 SHA-256|
|---|---:|---|---|---|
|`win-cell-sparse-01`|32,033,936|`1d28ad6bb724845f1ad5075862c16357f480ce04501bac49f48d347581797bad`|`d61cf90b1cb6e74a72f82f75da96c5e4d3ab5d18`|`31fb4e9323df7276b3970274fcd7ac8a5de6ad435de379c36c89a48143de6868`|
|`win-cell-table-01`|32,033,968|`8b3786d132b121598bd24e7a073e058d859a4fc0d68f1d4adee8ce0fb3ba72fd`|`a5a0632f73d268baa47d56501aec326f8d0468b4`|`ff70604b1b61406293ec9b76ed3d0133f271b6bfa665b7e03a718e6d9adec040`|

超过 20 MB 的新增持久文件为上表两个标签各自的 `NativeAdrenoMetal.bundle/NativeAdrenoMetal`，用于稀疏控制与独占存储实验；各以同目录 `offline-package/payload.tar.gz` 留压缩副本，并保留 `build.json`。重建需要实现提交、固定输入、差分基底、合法 SDK、LLVM 20、真实签名工具及本机授权密钥；换用新标签，UUID 和签名不保证重复。均不提交。

## 整机阻塞

预检时最大 VHDX 实占 161,673,248,768 字节，距 220 GiB 上限 74,549,952,512，宿主可用 186,694,627,328，虚拟盘可用 951,310,872,576。C+D 合并独占复测 16,323,572,736，距 68 GiB 硬限 56,690,871,296 字节。独立组件只在 C 盘构建，不以其他卷余量抵扣 WSL `build` 缺口。

`/home/misaka/workspace/unixnu-elish-build/build` 复查占用未变。`hil-pack` 12,710,174,345 字节、`hil-images` 412,273,958 字节，全体 `.log` 仅 581,922 字节。[曾核验的四对副本](../door-pass/REPORT.md) 和增量缓存仍属于保护对象，未发现不删历史、不移动目录且满足预留的解法。

`audit-reuse.py` 只读核对 473 项：181 受控、280 本机、4 历史 Git、2 匹配副本、0 变化、6 缺失。仍缺 `.local/images/door-73depth/` 下 `door-73depth-debug-hil.img`、`release-recipe.toml`、`door-73depth.manifest.json`、`build-receipt.json`、`report.json`、`invariants-receipt.json`。C、D `.local/images` 与 WSL 两镜像目录共 77 份完整调试镜像，未见本次整机对照。未下发组件、启动或刷写设备，无新串口、截图与看门狗自动返回证据。

## 复现与验收

在 C 盘副本的 WSL 根目录运行，前置条件见[本机离线构建](../door-draw/REPORT.md)。下列 `local-pair.py` 只验包，重建需要新标签并添加 `--build --key` 指定本机授权密钥文件。`bench.py` 固定核对本次两份回执。

```bash
set -eo pipefail
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH"
export MAGICK_TEMPORARY_PATH="$TMPDIR" PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs"
suite=sprints/20261218
python3.12 -B "$suite/door-draw/local-pair.py" --experiment tablecell win-cell-sparse-01 win-cell-table-01
python3.12 -B "$suite/door-tablecell/cell-binary.py" win-cell-sparse-01 win-cell-table-01
python3.12 -B "$suite/door-tablecell/test-cell.py"
python3.12 -B "$suite/door-tablecell/bench.py"
python3.12 -B "$suite/door-pass/pass-cost.py" --root "$src" door73aq door73ar door73at
for name in sparse mrt emplace pass render index; do
    python3.12 -B "$suite/door-$name/test-$name.py"
done
python3.12 -B "$suite/door-blankcache/test-blank.py"
python3.12 -B "$suite/door-draw/test-hotspots.py" -v
python3.12 -B scripts/wsl/test-windows.py
ELISH_BATCH_SANITIZE=1 python3.12 -B scripts/wsl/test-windows.py WindowsTests.test_binding_cell WindowsTests.test_sparse_binding_lifetime
python3.12 -B scripts/test-gates.py
python3.12 -B scripts/validate-dag.py
bash scripts/check-docs.sh
```

独占存储 3、稀疏计数 6、多目标 2、原位 2、快照 10、渲染 5、索引 4、空槽 2、绘制 3、Windows 专项 11、机器门禁 50，共 98 项通过。检测器重复运行不另计。

整机需先满足预留、完整镜像、preflight、scaffold、tier_2、独占及巡检。仅由 `win-hil` 临时启动带 R45 900 秒看门狗的 `-debug-hil.img`，核实同一 `551038f4 / elish / 18d1:d00d` 自动返回。极高仅调帧率到 60，保持 2560×1600 画布、1638×1024 主场景和 819×512 四倍采样粒子。动画持续运动后连续至少 300 秒，每 15 秒截图，同 PID 统计实际完成帧。用 `pass-cost.py --tablecell-pair <sparse场次> <tablecell场次>` 比较同布局和共同温控档的表命中率、图形线程 CPU、编码 CPU、完成帧间隔和低分位；无改善时保留控制方案。
