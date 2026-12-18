# 原神 7.3.0（1277）：按需构造渲染绑定槽

2026-12-18 08:12（UTC+8），C 盘独立 main 从 `f2b03b9` 接续。`--wsl-check` 和 `build-debug-hil.sh --no-pull --dry-run` 仍因 WSL `build` 预留差 178,944,334 字节被拦截，历史 `door-73depth` 仍缺六份原件。未发现可供本轮对照的完整 HIL 镜像，没有启动设备。历史 `door73at` 26.426 FPS，稳定 60 FPS 验收 **FAIL**。

在 `offset` 上单独试验 `sparse`，不叠加 `passpack`。上轮签名控制组件显示，渲染绑定表每阶段含 31 个缓冲、32 个纹理及 16 个采样器槽，两个阶段无论访问多少个槽都执行构造、析构。`door73at` 的纹理与采样器重复绑定命中均为零，但不能据此推断没有使用这些槽，更不能直接去掉状态缓存。本轮只改变槽的生命周期，另记已报告表数和实际触及槽数。

## 结果

08:24，驱动与夹具提交 `4601fd7ace1aa9ed7a4c724115c4900ff2351e59`。两组真实 arm64 组件构建、签名、打包与读回通过。实机收益未知。没有生成整机镜像、下发热更新、启动或刷写设备，也没有新增串口、截图或看门狗恢复凭据。未改变 DAG，游戏世界未验证。

Windows 仅写 `C:\Users\he\.config\alma\scratch\UniXNU-elish` 独立仓库，WSL2 Ubuntu/misaka、Python 3.12.3、LLVM 20。只读供体 `D:\workspace\git_repo\UniXNU-elish` 仍在 `88144ab`。通过 Node 运行原 Alma CLI，`herdr workspaces`、`herdr chats` 均可查询，原工作区 `hc:sp251b597c3876c4cb67e4ebde9ef16ff6` 有 1 个会话，0 空闲。未新建或抢占会话。

## 原始证据和目标

从 D 盘 `.local/gfx-hil/{door73aq,door73ar,door73at}/` 只读复算 `console.log`、`door-state/profile.json`、`door-samples.jsonl`、`door-window.json` 及引用截图、`result.json`、`boot.log`。继承 [measure.py](../../20261217/door-profile/measure.py) 的镜像、门禁、采集摘要、应用版本、进程、运动、面板与自动返回检查。以下不是新对照结果。只有档 5 列按共同温控档位分组；线程为各自采样期间每个完成事件的 CPU 时间，不能和 GPU 时间直接相加。

|历史场次|全窗 FPS|档 5 FPS|图形线程 ms|编码线程 ms|4+9+13 GPU 同帧合计中位 ms|
|---|---:|---:|---:|---:|---:|
|door73aq|24.911|24.832|15.102|29.440|16.509|
|door73ar|25.519|25.635|14.633|28.076|16.759|
|door73at|26.426|26.388|13.822|25.224|16.714|

[door73at](../../20261217/live-upstream-door73at/REPORT.md) 全窗 300.457596 秒完成 7,940 帧，1% / 0.1% Low 18.090 / 12.394 FPS。`door73ar` 有历史 SpringBoard 报告，不能当作无新增报告的验收场次。`door73at` 的 33 个连续快照包含 6,813 个完成事件和 177,138 个渲染通道，每完成事件恰好 26 个。检查 19,461,742 次，缓冲、纹理、采样器、渲染状态命中分别为 878,877、0、0、1,240,848，合计 311.129 次/帧。前两场尚无该计数，不把缺失当作零。

目标在调用侧 `NBRenderEncoder` 初始化和 `endEncoding` 中，早于工作线程 `kind=2`，不是 `draw_resident`、`draw_rebound`、渲染通道描述符或 Rust `end_pass`。以每通道一张表估计，基线每帧两阶段共 26 × 158 = 4,108 次槽析构，快照区间为 27,987,804 次；不是这么多次真实对象释放，也不是可全部消除的次数。前端 CPU 优化不直接缩短第 4、9、13 步，GPU 全窗均值 29.976 ms 仍超 16.667 ms 预算。

## 生命周期对照

`metal-render-sparse.patch` 只接在 `metal-render-offset.patch` 后。仍由原 `LaunchProfile` 条件决定是否启用绑定表。两个阶段各三组槽分别维护 32 位生存掩码。第一次访问在原位构造 `Slot`，按原逻辑持有强引用。失效只清 `set`，不提前释放对象；`live` 与缓存命中无关，首次绑定空值和从未访问仍不同。析构只遍历置位槽，从最高位到最低位，保持原阶段、资源类型与槽的逆序。保留深度、管线、偏移、堆资源、表面纹理、转储和错误分支。未改命令队列、绘制数、着色器、分辨率、采样、精度或温控。

- `test_sparse_binding_lifetime` 从实际应用后的两份前端抽取绑定表，用 `slots.mm` 编译运行。两份源码从 `@implementation NBEncoder` 起逐字节相等，所有调用处的上下界与失效规则未改。主机 Clang 20 使用 Objective-C++ ARC，夹具提供 `objc_retain` / `objc_release` 计数替身，不模拟完整 iPadOS 运行库。
- 161 张合成表分别覆盖 158 个单槽、空表、满表和间隔 7 的混合表，含第 31 号纹理槽、空绑定、重复命中、失效重绑、替换和逆序销毁。触及 339 个阶段槽，销毁时两组非空释放顺序完全相同，引用余额均为零；夹具期间销毁空引用的调用从 25,099 降至 0。额外给该夹具编译命令添加 `-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer` 重跑，ASan 和 UBSan 均通过。生产组件没有这些测试参数。夹具选择的稀疏分布不代表原神实际绑定密度。
- `sparse-binary.py` 验证签名与回执后从 ObjC 方法表定位渲染编码器，按函数起点、导入桩与直接调用核对。控制组 `init` / `endEncoding` 位于 `0x1bdb0` / `0x1c1d4`，`0x1be48` 分配 3,208 字节。`0x1c2f8` 删除前两次调用 `0x74928`，每阶段有 79 个直接 `_objc_release`，加载偏移从 1,248 到 0，步长 16。实验组 `0x1be64` / `0x1c274`，`0x1bef8` 分配 3,264 字节。`0x1c468` 删除前调用 `0x74890`，除管线和深度外有六个以 `clz` 定位、按位更新并条件回跳的释放循环，逆序读取与初始化对应的六个掩码。另复核旧 `passpack` 二进制通过。
- 代价是每表多 56 字节（含掩码、对齐和两项计数），每次槽访问有掩码检查，上报增加位计数和原子累加。满表并不省析构，触及后最终绑定空值的槽仍可发生空释放。不能把指令数、表大小或合成数据折算成 FPS。

## 构建文件

两份组件共用同一 `noearlypreamble`、基础组件、编译器、Rust 库 `d2331ca16824c6f4116af764cff69740576c088146df169ed4d672a6a64946c2` 和 Turnip `92d0852d64d17446dabb89fcb3dee3831de452f52ebabdd0e5ccc93f25e57fe2`（CDHash `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`）。分别核对 221 / 222 项输入，36 / 37 份补丁。79 项源码中仅 `NativeBridgeMetalFrontend.mm` 变化，SHA-256 为 `9a7bd46aa56b8f009a0f5e8c57b7eedef177fc44a508d177f4060a1676fe4bb1` / `a3681a11d06fa2863f5a003c5cee86ce075ceaac898e631b47cba720c3bbf94d`。

|C 盘 `.local/gfx-work/yuanshen/` 标签|主程序 SHA-256|CDHash|压缩副本 SHA-256|
|---|---|---|---|
|`win-sparse-offset-01`|`f0d1228e16641d2b9b89db1cf89251b28746548497f503d3e8782a4798b999a9`|`4d9694a13233e1d65776bbc59ae1feb29e94cc57`|`fc959fccb9edc6717fa02e4d5793209ea2f67e17104327a850ffc716f33f32f2`|
|`win-sparse-slots-01`|`2db0aca9999fbbb893b15c126b8fe95375b3075a76a859a0aadb6eb32a6170a1`|`e9080e52608e4a80eb3c8aaf29351c00425f7edf`|`9e052bd1b180253dc68cc9d1a2a2f8f95e545e1a72968182a78b67654c042324`|

新增超过 20 MB 的持久文件仅这两个标签各自的 `NativeAdrenoMetal.bundle/NativeAdrenoMetal`，每个 32,033,936 字节，分别用于控制和实验。同标签 `offline-package/payload.tar.gz` 是压缩副本，另存 `build.json`。按对应提交、固定输入和差分基底、合法 SDK、LLVM 20、真实签名工具和本机授权密钥，用新标签重建。UUID 与签名不保证重复。组件、包、密钥和原始记录均不入库。

## 预留与真机阻塞

`build_root=/home/misaka/workspace/unixnu-elish-build`。`build` 前后均为 17,358,813,518 字节，距 20 GiB 上限仅余 4,116,022,962，所需预留 4,294,967,296，缺 **170.65 MiB**。`--no-pull --dry-run` 唯一阻塞为 `wsl_build`，候选为空，计划释放 0。全部 `.log` 仅 581,922 字节，且不具备清理授权。最大 VHDX 实占 161,645,854,720，距上限 74,577,346,560；预检时宿主可用 187,297,775,616，虚拟盘可用 951,272,308,736。独立离线构建按 C+D 合计重新测量，专项回归预留时合计 15,726,576,640 字节，距 68 GiB 上限 57,287,867,392。上述余量不能抵扣 WSL 缺口。

重新按大小与 SHA-256 比对 WSL `hil-pack`、`hil-images` 的 61、2 份及 D 盘 14 份镜像。`door-73waves`、`as1-appsync`、`door-k73ledger`、`fairplay1217c` 四对与[上次登记的路径、用途和摘要](../door-pass/REPORT.md) 一致，跨文件系统、链接数均为 1。WSL 内部没有重复镜像。四对均为受保护输入，不是获准释放量。没有合规的只读释放方案，未清理、迁移或压缩数据。

`audit-reuse.py` 的 473 项中，181 受控、280 本机、4 历史 Git、2 匹配副本、6 缺失，按预期非零退出。缺口仍在 `.local/images/door-73depth/`：`door-73depth-debug-hil.img`、`release-recipe.toml`、`door-73depth.manifest.json`、`build-receipt.json`、`report.json`、`invariants-receipt.json`。历史提交和其他脚本副本不能替代缺失原件。没有本轮可供真机临时启动的已验证完整镜像。

## 复算与放行

从 C 盘仓库对应的 WSL 根目录运行，已有输入见[绘制对照](../door-draw/REPORT.md)。下列 `local-pair.py` 只验包；重建另加 `--build --key "$HOME/.local/share/UniXNU-elish/owner-key.pem"` 并使用两个新标签，先取得独占预留并重测。

```bash
set -eo pipefail
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH"
export MAGICK_TEMPORARY_PATH="$TMPDIR" PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs"
suite=sprints/20261218
python3.12 -B "$suite/door-draw/local-pair.py" --experiment sparse win-sparse-offset-01 win-sparse-slots-01
python3.12 -B "$suite/door-sparse/sparse-binary.py" win-sparse-offset-01 win-sparse-slots-01
python3.12 -B "$suite/door-pass/pass-binary.py" win-pass-offset-01 win-pass-pack-02
python3.12 -B "$suite/door-pass/pass-cost.py" --root "$src" door73aq door73ar door73at
python3.12 -B "$suite/door-sparse/test-sparse.py"
python3.12 -B "$suite/door-pass/test-pass.py"
python3.12 -B "$suite/door-render/test-render.py"
python3.12 -B "$suite/door-index/test-index.py"
python3.12 -B "$suite/door-draw/test-hotspots.py" -v
python3.12 -B scripts/wsl/test-windows.py
python3.12 -B scripts/test-gates.py
python3.12 -B scripts/validate-dag.py
bash scripts/check-docs.sh
```

稀疏统计 4、快照 6、渲染 5、索引 4、绘制 3、Windows 专项 9、机器门禁 50，共 81 项通过。另有两组签名组件读回、历史复算、ARC 检测器复跑和负对照。`pass-cost.py --sparse-pair` 以 `door73at door73ar` 输入时按预期因缺同版 `metal-render-offset.patch` 拒绝。历史 `--pair` 仍指向 `passpack`。

新场次以 `pass-cost.py --sparse-pair <offset场次> <sparse场次>` 检查同版补丁、共同温控档、相同附件布局、无新报告与内存拒绝。`detail sparse tables=… slots=…` 对应已上报表和累计触及槽，不是完成事件。绑定计数与通道计数须在 100 ms 内配对且单调，每段和首尾表数与通道数允许最多 2 次在途偏差。关注每表触及数、图形线程 CPU、编码线程 CPU、GPU、FPS 及低帧。满表或退化也必须记录，不能直接推广。

整机预留与输入齐备后仍需完整 R45 900 秒看门狗 `-debug-hil.img`、preflight、scaffold、tier_2、独占和巡检，仅经 `win-hil` 临时启动，核实 `551038f4 / elish / 18d1:d00d` 自动返回。保持极高预设仅改到 60 FPS、2560×1600 画布、1638×1024 主场景和 819×512 四倍采样粒子。确认开门三维动画持续运动后至少 300 秒、每 15 秒截图，按同 PID 完成帧及同档温控比较，另核验画面、故障与恢复。离线验证不替代这些条件。
