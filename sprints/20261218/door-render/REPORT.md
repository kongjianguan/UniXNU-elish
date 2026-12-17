# 原神 7.3.0：绘制函数布局与 UBO 对照

2026-12-18（UTC+8），C 盘独立 main 从 `d8af219` 继续。实测仍是 [door73at](../../20261217/live-upstream-door73at/REPORT.md) 的 26.426 FPS，不把离线结果当成 60 FPS 验收。未新启动设备。

基于[编码线程定位](../door-index/REPORT.md)，从同一个 `offset` 分出两个独立实验，不叠加 `indexfast` 或 `nohoist`。驱动与构建脚本提交 `1f3b24bff6a8b7d07493a673cccd77c195b6107b`。两份对照均通过编译、签名读回及离线包核验。保持游戏预设、分辨率、采样、温控与原绘制顺序。没有新真机帧时间或画面证据。

## 编码：只改变链接布局

`hotorder` 只在 `scripts/wsl/verify-metal.py` 的本地组件链接入口使用 `ld64.lld-20 -order_file`。与 `offset` 同为 79 项源码、36 份补丁，唯一新增输入是 `drivers/AdrenoMetal/bridge/render-hot.order`，纳入构建身份。没有重编 Rust、修改 `draw_resident` / `draw_rebound` 的算法、跳过资源检查、复用裸句柄或减少绘制。布局对照检验代码分散是否影响取指，不假定大函数本身已经变快。普通 `door_profile.py offset` 不会自动应用此布局。

`layout.py` 用已校验的历史 `door73at` 组件、`cgu.7` 对象和 `LC_FUNCTION_STARTS` 定位函数。八个目标是 `draw`、`refresh_changed`、`draw_rebound`、`set_textures`、`draw_resident`、`refresh_reading`、`settle_draw`、`routed_draw`。读回两份签名二进制，分别核对 40,976 条非重定位指令，另核对组内 12 个 AArch64 直接 `B`/`BL` 位置、类型和目标。此检查不覆盖所有外部重定位或间接调用。两组函数字节之和均为 172,336。

|布局|首地址到末地址跨度（字节）|八函数实际涉及 16 KiB 页|历史 140 个 PC 投影页|
|---|---:|---:|---:|
|offset|615,496|15|14|
|hotorder|172,336|11|11|

跨度含间隙，不是文件体积。历史 140 个样本来自原 `reuse` 驱动，按函数内偏移分别投影，包含 `draw_resident` 55 项与 `draw_rebound` 26 项。页数不是 I-cache、iTLB 未命中次数或 CPU 耗时。上机应对照同档位 FPS、帧间隔、编码线程 CPU、`kind=3` 区间耗时和 `repeat`/`setZero` 计数。若按本版本重做 PC 归因，须读新二进制与布局，不套用历史地址。

## GPU：单独关闭 UBO 范围提升

历史第 4、9、13 步同帧 GPU 时间合计中位 16.714 ms，其中分箱后 15.7705 ms，仍含同步、分块和存储等工作。三组耗时领先的片段程序 `9d6a2220/5639`、`99641ee0/1537`、`da5d17b6/1541` 分别有 493、527、1,075 条静态前导指令，不能认定都是 UBO 加载或与时间成比例。第 26 步 `f43c5e56/1792` 无前导，作为漂移参考。原始记录见 [door-draw](../door-draw/REPORT.md) 和 D 盘 `.local/gfx-hil/{door73at,door73aq}/` 下的 `console.log`、`door-state/profile.json`、`door-samples.jsonl`、截图、`result.json` 与 `boot.log`。

`noubo` 仅将原神进程的 `IR3_SHADER_DEBUG` 从 `noearlypreamble` 改为 `noearlypreamble,nouboopt`。保留普通前导，其余源码、Rust/Turnip、参数表和八个函数布局均不变。固定 Mesa `85fda3b36405bcaea8bffc64aa4f2651dc90770d` 的 `tu_device.cc` 开启 `push_ubo_with_preamble`，`ir3_nir.c` 在非分箱变体分析 UBO 区间。`NOUBOOPT` 会在清空提升计划后提前返回。相反，独立的全局常量优化与 `nodescprefetch` 所针对的描述符预取仅用于第七代及以上，不能作为 A650 的同类实验。没有启用曾发生重启的 `thread64`，没有降低精度。关闭提升也可能增加正文加载、寄存器压力和停顿，必须保留退化结果。

- `ubo.py` 核对锁定的 Mesa 归档、缓存键和签名 Turnip 的实际选项表。`nouboopt`、`nopreamble`、`noearlypreamble` 表项偏移分别为 `0xf048a0`、`0xf04900`、`0xf04948`，实际位号 9、13、17。两组掩码 `0x20000` / `0x20200`。选项存在不证明游戏程序使用了可提升 UBO。
- `ir3-ranges.py` 在 C 盘受控夹具中抽取原始缓存键、区间查找、合并、收集、分配和分析函数，应用 `turnip-guarded-descriptors.patch` 中对应源码的真实补丁。Clang 20 编译运行，通过。第六代合成夹具的两个缓冲区、四个相邻或分离的读区间在控制组提升 64 字节，合并后保留不可提前读取限制；实验组清空旧计划、提升 0 字节。控制组按提升偏移读取的 16 个 32 位字与直接读取逐位一致，包括负零和 NaN 位模式。夹具替代 NIR 遍历和输入提取，不是完整 IR3 编译器、游戏着色器重放或像素一致性证明。
- `door73at` 对 `door73aq` 仅作历史负对照。按槽位、绘制位置、状态、顶点总数、分块数和绘制数匹配，步骤 4/9/13/26 分别匹配 3/2/3/3 槽，步骤 9 的槽 8 因 55 对 54 次绘制排除。四组均未误报程序变化。`--require-change` 拒绝把旧镜像当成本次对照。真机诊断须用同版 `offset` 对 `noubo`，以相同槽的程序散列和静态指令统计同时变化为有效差异；没有变化不能归因。槽内时间不外推为整帧 FPS。

## 构建与文件

独立工作区 `C:\Users\he\.config\alma\scratch\UniXNU-elish`，WSL2 Ubuntu/misaka，Python 3.12.3，Clang/LLD 20。三组都使用 Rust 库 `d2331ca16824c6f4116af764cff69740576c088146df169ed4d672a6a64946c2`，Turnip SHA-256 `92d0852d64d17446dabb89fcb3dee3831de452f52ebabdd0e5ccc93f25e57fe2`，CDHash `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`。输入数 221 / 222 / 222，分别读回签名、文件清单、构建身份、驱动元数据和 7.3.0 包载荷。两组比较均 PASS。

|`.local/gfx-work/yuanshen/` 标签|主程序 SHA-256|CDHash|压缩副本 SHA-256|
|---|---|---|---|
|`win-render-offset-01`|`13b51edfd81bb99e872ec8c2fe83a22dc3f28a1c6f30f267bd4aea30791e0696`|`96030459e9a301a73ba2d5b1f5a1751944a3bda0`|`bdd57e8e9421fbcc613b490fb2988b371f2e43c90ee9f334de2668cb5efa4f49`|
|`win-render-hotorder-01`|`38fb6072a05a20d040cdebd355ef97264911a1d1146a1af5e61ca09d59321169`|`fd44d85046614b94699e199f8793497bd290031b`|`74147c66f88ec64cb4275cdfa420c9f1b0a7ad3bb069c08a770dd1b0e4346350`|
|`win-render-noubo-01`|`bba34c609f40107cede2f2895d3f6080b635145f3d33f025d32137c0733974a3`|`7889890cd18f34c0853a02a5a4e86dcbcd16284b`|`6cc1fad269749c643275a2db74e0fb8c24d427dcc9d959ec48d509d7853e5f5d`|

本次超过 20 MB 的新增持久文件为上述三目录各自的 `NativeAdrenoMetal.bundle/NativeAdrenoMetal`，均 32,033,936 字节，分别为控制、链接布局、UBO 实验组件。各自在同一标签下保留 `offline-package/payload.tar.gz` 及 `build.json`。均不入库。重建需对应提交与固定 Rust 库、原有基底、合法 SDK、LLVM 20、真实签名工具和本地授权密钥，使用新标签，不承诺 UUID 或签名重复。三个压缩包、签名和本地原件均不提交。

## 复算

从 C 盘仓库的 WSL 根目录运行，准备条件见[上轮本地组件说明](../door-draw/REPORT.md)。`local-pair.py` 不加 `--build` 仅复核；重建时另加 `--build --key "$HOME/.local/share/UniXNU-elish/owner-key.pem"` 并更换三个标签。D 盘仅作只读输入，不在 WSL `build` 写入。

```bash
set -eo pipefail
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH"
archive=/home/misaka/workspace/unixnu-elish-build/build/elish-rust-3f789dc633b279cc/libadreno_metal_bridge.a.gz
suite=sprints/20261218/door-render
python3.12 -B sprints/20261218/door-draw/local-pair.py --experiment render win-render-offset-01 win-render-hotorder-01 win-render-noubo-01
python3.12 -B "$suite/layout.py" --root "$src" --archive "$archive" win-render-offset-01 win-render-hotorder-01
python3.12 -B "$suite/ir3-ranges.py" --root "$src"
python3.12 -B "$suite/ubo.py" --root "$src" --labels win-render-offset-01 win-render-noubo-01 --runs door73at door73aq
python3.12 -B "$suite/test-render.py"
python3.12 -B sprints/20261218/door-index/test-index.py
python3.12 -B sprints/20261218/door-draw/test-hotspots.py -v
python3.12 -B scripts/wsl/test-windows.py
PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs" python3.12 -B scripts/test-gates.py
python3.12 -B scripts/validate-dag.py
```

07:34 复核：渲染 5、索引 4、绘制热点 3、Windows 专项 7、机器门禁 50，共 69 项通过；另有 Mesa 函数级夹具、签名读回、历史负对照通过。文档与 DAG 校验通过，50 个节点状态未改。此前 `nohoist` 的源码单项检查已扩为四模式隔离检查，继续覆盖原有选项。

## 真机阻塞

`--no-pull --dry-run` 仍只因 WSL `build` 受阻：实占 17,358,813,518 字节，20 GiB 上限扣 4 GiB 预留还差 178,944,334 字节（170.65 MiB），候选为空。C+D 合计检查为 15,461,066,752 字节，距 68 GiB 上限 57,553,377,280。最大 VHDX 实占 161,631,305,728，距上限 74,591,895,552；宿主卷可用 187,701,862,400，虚拟盘可用 951,277,244,416。没有删除、迁移或压缩历史数据。

复查历史 473 项输入：181 受控、280 本机、4 历史 Git、2 匹配副本、6 缺失。缺口均在 `.local/images/door-73depth/`：`door-73depth-debug-hil.img`、`release-recipe.toml`、`door-73depth.manifest.json`、`build-receipt.json`、`report.json` 和 `invariants-receipt.json`。源码候选 `18d8532` 和 `.local/images/hotapp02/inputs/door-ram02/scripts/` 不替代这些原件。C、D 和 WSL 的 HIL 目录未发现对应实验的完整可启动镜像。没有下发热更新、没有启动或刷写，没有新增串口、截图、自动返回证据。仍为 **FAIL**，不更改 DAG。

放行需要完整构建配方和预留、带 R45 900 秒看门狗的完整 `-debug-hil.img`、preflight、scaffold、tier_2、独占和巡检。仅由 `win-hil` 临时启动，结束核实 `551038f4 / elish / 18d1:d00d` 自动返回。保持原神 7.3.0（1277）极高预设仅调到 60 FPS，画布 2560×1600、主场景 1638×1024、粒子 819×512 四倍采样。确认三维夜景运动后持续至少 300 秒，每 15 秒截图，按同 PID 完成事件、同温控档位核对帧率、低帧、故障、重启、内存拒绝和新增报告。不得把离线对照或单槽差值当成达标。游戏世界未验证。
