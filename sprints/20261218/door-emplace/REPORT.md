# 原神 7.3.0（1277）：直接在编码队列中构造通道快照

2026-12-18 08:33（UTC+8），C 盘独立 main 从 `caee65f` 接续。WSL `build` 占用 17,358,813,518 字节，`--no-pull --dry-run` 仍因 4 GiB 预留缺 178,944,334 字节被拦截，候选为空。六份历史原件仍缺，77 份完整调试镜像中未找到可用对照。未启动设备，`door73at` 基线 26.426 FPS，60 FPS 验收仍为 **FAIL**。

本轮对照 `passpack` 与 `emplace`，不叠加 `sparse`。保留同一快照格式、触发条件、查询规则和回退。验证能否在最终批次槽构造 584 字节闭包，去掉 552 字节快照从局部对象到临时闭包再到槽的中间复制，不以静态指令差值估算实机收益。

两组组件已完成编译、签名和验包。首次主机夹具链接时，Clang 为全局 `std::vector` 初始化生成自动释放池调用，而 Linux 夹具没有对应的 Objective-C 运行库。将此容器改为函数内静态初始化，不增加空操作的池实现，不修改已构建的组件或关闭告警。

## 本轮结果

实现提交 `13b8e7fd56ea85204562db8162db48e7d2d45367`。`passpack` / `emplace` 两份 arm64 组件实际编译、签名、打包、读回及单变量比较 **PASS**。新路径从输入描述符直接写最终队列槽；工作线程还原到创建编码器调用前的 174 条指令逐字相同。仍需将描述符内容写入槽并在工作线程还原，不能称为零复制。没有实机收益或画面一致性结论，未改 DAG。

工作区 `C:\Users\he\.config\alma\scratch\UniXNU-elish`，WSL2 Ubuntu/misaka、Python 3.12、Clang/LLD 20。`D:\workspace\git_repo\UniXNU-elish` 只读供体 HEAD `88144ab`。Node 执行原 Alma CLI 的 `herdr workspaces` 与 `herdr chats` 可查询，原工作区有 1 个会话、0 空闲。没有新建或抢占。

## 路径与验证

以 [passpack](../door-pass/REPORT.md) 为控制，不再以 `offset` 直接和新组比较。仅在 `metal-render-passpack.patch` 后加 `metal-render-emplace.patch`。保留强引用、资源持有、提交状态检查、可见性查询 acquire、错误与解析副本、`Make` 计时和 64 条刷新阈值。未改变摄像机、绘制、着色器、分辨率、采样、精度或温控。`sparse`、`indexfast`、`hotorder`、`noubo` 和 `nohoist` 均未叠加。

队列在分配好最终槽后立即调用工厂，借用的生产线程引用只存在于同步调用期间，绝不把工厂排入队列。返回的 C++17 闭包按值持有快照与所需参数，直接构造在槽中，ARC 保留编码器和命令缓冲。其他任务通过转发原来的左值或右值构造，不引入一次额外的值返回。未开编码线程或已位于工作线程的普通任务仍直接运行。新模式改动通用队列构造模板，可能改变其他闭包的内联和指令布局，因此即使实测变快也要同时检查其他任务耗时。

### 已签名 ARM64

`emplace-binary.py` 复用原签名、方法表、函数边界与导入桩检查，重新核对单补丁差异。地址均为这两份本地组件的相对地址，不适用于历史实机版本。

|检查|`win-place-pack-01`|`win-place-direct-01`|
|---|---|---|
|创建入口 / 回退 1,272 字节复制|`0x31528` / `0x324dc`|`0x31528` / `0x324dc`|
|快照临时复制 / 入队辅助函数|`0x328e8` / `0x34624`|无 552 字节 `_memcpy` / `0x344f4`|
|608 字节槽检查、推进|`0x34880`、`0x34a04`|`0x345d4`、`0x3467c`|
|回调入口 / 还原起点|`0x7bb30` / `0x7b6fc`|`0x7b26c` / `0x7b26c`|
|调用 `_nmb_render_encoder_new`|`0x7b9b4`|`0x7b524`|

- 控制组辅助函数有 `0x346f0`、`0x34a3c`、`0x34b48` 三个 552 字节复制点，属于不同分支，不能按每次执行三次计算。普通槽写入为 `0x34a3c`。实验组辅助函数未直接调用 `_memcpy` 或 `_objc_retainBlock`，`0x3479c`、`0x347c0` 两次 `_objc_retain` 保留。
- 对新组 `0x346ac` 起的 58 条读写及地址计算指令逐字节跟踪：输入 `[0,240)` 的颜色 0 与空槽模板、`[960,1272)` 的深度、模板和尾部，恰好映射到槽 `[16,568)`，无重复写入、写到头部或漏写。解析器针对这里的 LLVM 20 指令形式，未识别的指令应拒绝，不把缺少符号当成优化证据。合成负例覆盖错源、漏写、重复、成对寄存器交换及越界。
- 按推进槽位之后的 `ADR` 定位工作线程回调。控制组通过包装回调进入还原体，新组直接进入；到真正创建调用之前两边连续 696 字节完全一致。该检查不覆盖整个函数、调度、错误分支或 GPU 输出。

### 跨线程夹具

`test_pass_emplacement` 从打补丁后的真实源码抽取 `EncodeBatch`、`NBPassSnapshot`、普通转发和工厂入队代码，另核对快照定义、查询至创建处理和回退源码不变。`batch.mm` 在主机使用真实 C++17 / ARC 编译，提供引用计数、时钟、批次交接替身，不模拟完整 iPadOS 或真实 GPU。两轮各 129 次快照、跨越批次和 16 KiB 块边界；清空生产者源对象后在独立线程逐字节还原。工厂同步构造，工作线程按序运行，258 个 `Make` 和两个只可移动的普通任务全部执行，批次复用、内联分支、单采样和四倍采样及引用余额断言均通过。另加 `-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer` 复跑通过。检测参数未进入两份生产组件。

## 历史复算

从只读供体 `.local/gfx-hil/{door73aq,door73ar,door73at}/` 复核 `console.log`、`door-state/profile.json`、`door-window.json`、`door-samples.jsonl` 及引用截图、`result.json`、`boot.log`。使用原镜像、门禁、摘要、同 PID、动画、面板、故障及自动返回检查。只有档 5 列按共同温控筛选。`Make` 是约 1/32 批次内所有编码器创建的工作线程经过时间估计值，不等于本次瞄准的生产线程复制时间。

|历史场次|全窗 FPS|档 5 FPS|图形 CPU ms/帧|编码 CPU ms/帧|Make ms/帧|GPU 均值 ms|4+9+13 同帧 GPU 中位 ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|door73aq|24.911|24.832|15.102|29.440|2.567|29.550|16.509|
|door73ar|25.519|25.635|14.633|28.076|2.328|30.111|16.759|
|door73at|26.426|26.388|13.822|25.224|2.044|29.976|16.714|

[door73at](../../20261217/live-upstream-door73at/REPORT.md) 300.457596 秒完成 7,940 帧，1% / 0.1% Low 为 18.090 / 12.394 FPS。33 个快照间 6,813 帧共 177,138 个渲染通道。三场每 26 步仅最多 20 步符合附件布局，第 3、4、5、13、15、17 步仍回退；未使用颜色槽的全部字段和诊断开关还可能进一步限制。历史没有实际 `passpack` 或 `emplace` 命中数，不能推算新 FPS。第 4、13 步不进快路，GPU 与编码线程仍各自超过 16.667 ms 预算。`door73ar` 有历史 SpringBoard 报告，不用作零新增报告的验收。

## 文件和回执

控制与实验分别 222 / 223 个输入、37 / 38 份补丁；79 项源码仅 `NativeBridgeMetalFrontend.mm` 变化，摘要 `fa92ae1878ca8180ef3465a887e6e44fa6bc14e54526da79f0efb9459d16d6b4` / `29edf7a550884396c0c763691328605a8888aebdc29592afd3e405e41957d94f`。两边共用 Rust 库 `d2331ca16824c6f4116af764cff69740576c088146df169ed4d672a6a64946c2`、Turnip `92d0852d64d17446dabb89fcb3dee3831de452f52ebabdd0e5ccc93f25e57fe2`（CDHash `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`）、基础组件与 `noearlypreamble`。

|C 盘 `.local/gfx-work/yuanshen/` 标签|字节|主程序 SHA-256|CDHash|压缩副本 SHA-256|
|---|---:|---|---|---|
|`win-place-pack-01`|32,033,952|`87168329b9c64d8daa8db2c7afc06c7b98e7db615e1d5ae15ecc5ba1cdbaf2e5`|`8e7a93f415c63cc081a2263d20f100ebe88c4943`|`5658d8d122f84f11851e176ac29b327cd956602a876742b2da139fb09edea418`|
|`win-place-direct-01`|32,033,936|`377fdf2680fa7b5fbe49788bf1fdbc3eff8229aea44000e406da3749638bb876`|`6ef867c24fdf285ca3ad3ddb1d54c02eac0b8ff0`|`acf32e1d8edc76489bb7c81eebcccaa4647d6fa05727bf0c23c701796a730350`|

新增超过 20 MB 的持久文件为上表两目录的 `NativeAdrenoMetal.bundle/NativeAdrenoMetal`，用于控制及直接构造实验。各自以同标签 `offline-package/payload.tar.gz` 保留压缩副本和 `build.json` 回执。重建需对应提交、固定输入和差分基底、合法 SDK、LLVM 20、真实签名工具及本机授权密钥，改用未使用过的新标签，UUID 与签名不保证重复。均不提交。

## 只读预留核查

`/home/misaka/workspace/unixnu-elish-build/build` 前后均剩 4,116,022,962 字节，低于 4,294,967,296 字节独占预留，缺 **170.65 MiB**。`--no-pull --dry-run` 只有 `wsl_build` 阻塞，`planned_bytes=0`。`hil-pack` 12,710,174,345 字节，`hil-images` 412,273,958 字节，全部 `.log` 仅 581,922 字节。即便仅按大小也不足。[此前核对的四对镜像](../door-pass/REPORT.md) 仍属保护对象，不能计作可释放量。未发现不删除历史、不挪目录且保持完整预留的解法。最大 VHDX 实占 161,644,085,248，距上限 74,579,116,032；预检宿主可用 186,782,978,048，虚拟盘可用 951,314,165,760。C+D 独占复测时合计 15,859,129,344，距 68 GiB 上限 57,155,314,688 字节。独立组件只在 C 盘构建，不以其他卷余量抵扣 WSL 缺口。

`audit-reuse.py` 复查 473 项，181 受控、280 本机、4 历史 Git、2 匹配副本、6 缺失。缺口仍为 `.local/images/door-73depth/` 的 `door-73depth-debug-hil.img`、`release-recipe.toml`、`door-73depth.manifest.json`、`build-receipt.json`、`report.json`、`invariants-receipt.json`。未清理、迁移或压缩历史数据。没有完整实验镜像，不以旧镜像或单独组件代替。未下发热更新，未启动或刷写设备，本轮没有新串口、截图或自动返回证据。游戏世界未验证。

## 复算与上机判据

从 C 盘独立仓库的 WSL 根目录运行，前置输入见[本地构建](../door-draw/REPORT.md)。下列 `local-pair.py` 仅验包；重建使用新标签，另加 `--build --key` 并指定本机授权密钥文件，保留独占与预留检查。

```bash
set -eo pipefail
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH"
export MAGICK_TEMPORARY_PATH="$TMPDIR" PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs"
suite=sprints/20261218
python3.12 -B "$suite/door-draw/local-pair.py" --experiment emplace win-place-pack-01 win-place-direct-01
python3.12 -B "$suite/door-emplace/emplace-binary.py" win-place-pack-01 win-place-direct-01
python3.12 -B "$suite/door-pass/pass-cost.py" --root "$src" door73aq door73ar door73at
python3.12 -B "$suite/door-emplace/test-emplace.py"
python3.12 -B "$suite/door-pass/test-pass.py"
python3.12 -B "$suite/door-sparse/test-sparse.py"
python3.12 -B "$suite/door-render/test-render.py"
python3.12 -B "$suite/door-index/test-index.py"
python3.12 -B "$suite/door-draw/test-hotspots.py" -v
python3.12 -B scripts/wsl/test-windows.py
python3.12 -B scripts/test-gates.py
python3.12 -B scripts/validate-dag.py
bash scripts/check-docs.sh
```

原位构造 2、快照 7、稀疏 4、渲染 5、索引 4、绘制 3、Windows 专项 10、机器门禁 50，共 85 项通过。用 `--emplace-pair` 输入旧 `door73at door73ar` 时，因补丁集合不匹配被拒绝，未当成新实验。

新场次用 `pass-cost.py --emplace-pair <passpack场次> <emplace场次>`，仅实验组的 `detail passPack` 带 `inplace=1`。两场都必须有实际命中，检查同版补丁、相同附件布局、计数守恒、相同温控档和无新增报告、拒绝等异常。关注图形线程 CPU、队列等待、编码 CPU 和实际帧间隔；不能将调用侧登记当作完成事件。若无改善则保留控制组。

整机镜像及预留满足后仍需预检、scaffold、tier_2、独占和巡检。仅由 `win-hil` 临时启动带 R45 900 秒看门狗的完整 `-debug-hil.img`，核实同一 `551038f4 / elish / 18d1:d00d` 自动返回。极高仅调帧率到 60，2560×1600 画布、1638×1024 主场景、819×512 四倍采样粒子均不变。确认动画持续运动后连续至少 300 秒，每 15 秒截图，按同 PID 完成帧验收。
