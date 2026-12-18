# 原神 7.3.0（1277）：多颜色附件的跨线程描述符快照

2026-12-18，C 盘独立 `main` 从 `3cd240d` 接续。以 `emplace` 为控制，仅对双、三颜色附件扩展快照；不改变画质、分辨率、采样、着色器、绘制或温控。目标为减少生产端回退到整份描述符 Block 的次数，不是省去 GPU 通道。历史基线 `door73at` 为 26.426 FPS，连续 300 秒稳定 60 FPS 仍 **FAIL**。

只读复核：WSL `build` 占 17,358,813,518 字节，距 20 GiB 还剩 4,116,022,962 字节，4 GiB 预留缺 178,944,334 字节（170.65 MiB）。`--no-pull --dry-run` 仅 `wsl_build` 阻塞，候选为空。历史六份原件仍缺，77 份完整调试镜像中未找到本次对照。没有可用的整机实验路径，不下发组件、不启动设备。

## 结果与适用范围

实现 `56cee581f0b029a4409da77541be7ed837f423e8`。`emplace` / `mrt` 两组 arm64 组件已真实编译、签名、验签、打包、读回及单变量比对，均 **PASS**。未生成完整启动镜像，没有新的 FPS、画面一致性或恢复结果。未修改 DAG 状态，游戏世界未验证。

工作目录 `C:\Users\he\.config\alma\scratch\UniXNU-elish`，Ubuntu WSL2 / misaka、Python 3.12、Clang 和 LLD 20。`D:\workspace\git_repo\UniXNU-elish` 是只读供体（`88144ab`）。通过 Node 运行本机 Alma CLI，`herdr workspaces` 和 `herdr chats` 可查询，原目录有 1 个会话、0 空闲，未抢占或新建。

控制组为[上轮直接入队](../door-emplace/REPORT.md)，实验组只追加 `metal-render-mrt.patch`，顺序为 `offset → passpack → emplace → mrt`。不叠加 `sparse`、`indexfast`、`noubo`、`hotorder` 或 `nohoist`，不改普通任务的队列实现。原布局在非零颜色槽启用时只能用 `encoder:make:what:format:`，把完整描述符交给 Objective-C Block。新增模式将这部分符合条件的请求也直接构造在最终槽中。

- 仍要求启用原神采样和异步编码、当前不在编码线程、无待转储项、绘制统计、转储范围或来源监视。先检查原 552 字节单色快照（也可无颜色），它不因新模式扩大。仅未命中时考虑 792 字节多目标快照。
- 多目标必须有颜色 0、1；颜色 2 可有纹理，若无纹理则不得仅有解析纹理。保留 0–2 的完整 360 字节，即使双目标时槽 2 的其他字段与槽 3 不同。槽 3 必须没有纹理和解析纹理，4–7 必须与槽 3 逐字节相等。保存槽 3 的 120 字节作为模板，不假设空槽清除值为零。再保留深度、模板 240 字节和包含可见性指针的尾部 72 字节。孔洞、第四个颜色附件、不同的空槽等均回退。
- 保留两处强引用、资源持有、提交检查、失败处理、解析副本、64 条刷新阈值及 `Make` 分类。在工作线程恢复完整描述符后再按原 acquire 逻辑判断可见性查询。新增 `dual`、`triple` 是 `packed` 的子集，表示调用侧登记，不代表 GPU 完成。

## 已签名 ARM64

`mrt-binary.py` 从已验签组件的 Mach-O 方法表、函数边界、导入桩和实际指令定位，地址仅适用于本次构建。两边创建入口均 `0x31528`。控制组完整 1,272 字节复制位于 `0x324dc`，实验组回退仍保留 `0x32480`。实验组两个入队分支已内联到创建方法。以下为槽空间检查及推进、写入和回调证据。

|路径|快照 / 闭包 / 含头和对齐的槽（字节）|槽检查、推进|两次 `_objc_retain`|回调 / `_nmb_render_encoder_new` 调用点|
|---|---|---|---|---|
|控制单色|552 / 584 / 608|`0x345d4`、`0x3467c`|`0x3479c`、`0x347c0`|`0x7b26c` / `0x7b524`|
|实验单色|552 / 584 / 608|`0x328d4`、`0x32ad4`|`0x32c14`、`0x32c2c`|`0x7b918` / `0x7bbd0`|
|实验多目标|792 / 824 / 848|`0x329e0`、`0x32c88`|`0x32d40`、`0x32d58`|`0x7b5bc` / `0x7b788`|

1. 检查两种槽头的 `(长度, Make)` 分别为 `(608, 1)` 和 `(848, 1)`。多目标 `0x32d14` 仍有一次 `_memcpy`，从描述符起始 `sp+0x638` 把 `[0,480)` 写到槽 `[16,496)`。逐字节核对其余读写，输入 `[960,1200)` 与 `[1200,1272)` 写到 `[496,736)` 与 `[736,808)`。这段没有整份描述符或中间 792 字节副本，不能称为零复制。
2. 回调 `0x7b5fc` 的 `_memcpy` 从快照还原前三槽 360 字节。随后指令将 `[360,480)` 重复到槽 3–7，将 `[480,792)` 还原为深度、模板和尾部。复核至查询分支前全部 1,272 字节，再检查 `ldarb`、清空查询的分支和创建调用参数。单色回调至创建前的 174 条指令中 172 条逐字相同，另两条为计数器偏移各增加 16 字节，并非两份程序完全相同。
3. 这是 LLVM 20 当前输出的针对性检查，不是全函数等价证明。`test-mrt.py` 覆盖错误长度、头部覆盖、漏写、重复、错源、越界和缺查询加载。`test_pass_emplacement` 还从真实打补丁源码抽取批次、快照及入队模板，核对查询到创建处理与回退源码一致。主机 C++17 / ARC 夹具使用模拟引用计数和批次交接；两组各两轮 129 个快照，实验组共 86 个单色、86 个双目标、86 个三目标，混排跨 16 KiB 块和 64 条阈值，清空源对象后由另一线程按序逐字节还原。覆盖非零空槽、解析、深度模板、查询、单采样与四倍采样、无效布局拒绝、批次复用和引用余额。两组夹具另加 `-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer` 通过；检测参数未进入组件。

## 历史复算

只读数据位于供体 `.local/gfx-hil/{door73aq,door73ar,door73at}/` 的 `console.log`、`boot.log`、`result.json`、`door-state/profile.json`、`door-window.json`、`door-samples.jsonl` 和引用截图，沿用原场次摘要、进程、运动、面板、异常与自动返回检查。共同温控档为 5，仅档 5 列按档位筛选。两列同帧 GPU 时间均排除有计数器或绘制探针的整帧，先在帧内求和再取中位数。

|历史场次|全窗 / 档 5 FPS|图形 / 编码 CPU ms/帧|Make 估计 ms/帧|GPU 均值 ms|净帧数|4+9+13 GPU ms|六步多目标 GPU ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|door73aq|24.911 / 24.832|15.102 / 29.440|2.567|29.550|88|16.509|13.3925|
|door73ar|25.519 / 25.635|14.633 / 28.076|2.328|30.111|77|16.759|13.6890|
|door73at|26.426 / 26.388|13.822 / 25.224|2.044|29.976|80|16.714|13.6855|

三场 26 步附件布局一致，双目标为第 3、5、13、15、17 步，三目标为第 4 步。第 9 步只有颜色 0 加深度和模板。按布局，快照候选上限从 20 步增至 26 步。若这六步全部命中，仅比较描述符负载，六份 1,272 字节改为六份 792 字节，少 2,880 字节；这不是总内存流量，未计比较、还原和调度开销。六步与 4+9+13 有重叠，不可相加，更不可从帧时间中扣除。`Make` 是工作线程抽样估计，不是生产端复制计时。额外空槽比较、计数器及代码布局变化都可能抵消收益。

[door73at](../../20261217/live-upstream-door73at/REPORT.md) 在 300.457596 秒完成 7,940 帧，平均间隔 37.836 ms，P99 48.895 ms，1% / 0.1% Low 为 18.090 / 12.394 FPS。33 个统计快照涵盖 6,813 帧、177,138 个渲染通道，不等于整个验收窗。历史没有新模式命中证据。`door73ar` 有一份历史 SpringBoard 报告，不能用于零新增报告验收。GPU 和编码 CPU 均仍超过每帧 16.667 ms 的预算，不能将二者直接相加。

## 构建回执与大文件

控制 / 实验分别 223 / 224 个输入、38 / 39 份补丁。79 份源码仅 `NativeBridgeMetalFrontend.mm` 变化，摘要 `29edf7a550884396c0c763691328605a8888aebdc29592afd3e405e41957d94f` / `1b3d39b4a769b243624029dc547e83451f03905f75a0a27537ab058df1abb737`。共用 Rust `d2331ca16824c6f4116af764cff69740576c088146df169ed4d672a6a64946c2`，Turnip `92d0852d64d17446dabb89fcb3dee3831de452f52ebabdd0e5ccc93f25e57fe2`（CDHash `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`）、相同差分基底和 `noearlypreamble`。组件文件只允许主程序、`gpu-build.json` 和 `_CodeSignature/CodeResources` 变化；两个签名包解包后的文件摘要均与各自组件逐项一致。

|C 盘 `.local/gfx-work/yuanshen/` 标签|主程序 SHA-256|CDHash|压缩副本 SHA-256|
|---|---|---|---|
|`win-mrt-place-01`|`37dccdfb72a8b765dcbefb68eacbb11556fba85d15334e6559eedaab91ed096a`|`94e65196ce2a0ca92320be79d700ceca201c67de`|`a0ab3bc81ffefb5279a483634811dfcd1794e21b729c725f498ba1db10d3ca9b`|
|`win-mrt-wide-01`|`a47957a3118d4e0783c34d9e0eba02b9bc3c26391deb4e39342d954f6829951e`|`c55326731871e59bcbc30ce9088c68bd5d3da0cc`|`4195b1540d7c3c626dfb805d2d7c3e2a32d7a11cdbebb21648efb0da9c258d91`|

超过 20 MB 的新增持久文件是上述两个标签下各自的 `NativeAdrenoMetal.bundle/NativeAdrenoMetal`，各 32,033,936 字节，分别为控制及多目标实验。每份在同目录 `offline-package/payload.tar.gz` 保留压缩副本，另有 `build.json` 回执。重建需对应实现提交、固定输入、差分基底、合法 SDK、LLVM 20、真实签名工具和本机授权密钥；使用新标签，不保证 UUID 和签名重现。均未提交。

## 只读阻塞核查

- `scripts/elish_disk.py --wsl-check` 组件构建前后均 `allowed=false`，`/home/misaka/workspace/unixnu-elish-build/build` 占用未变。`pressure=false` 不等于允许构建。`--no-pull --dry-run` 为 `candidates=[]`、`planned_bytes=0`。[此前核对的四对镜像](../door-pass/REPORT.md) 及增量缓存都是保护对象，不计入可回收量。没有不删历史、不移动目录且保留完整预留的解法。未清理、压缩或迁移数据。
- 预检时最大 VHDX 实占 161,654,767,616 字节，距 220 GiB 上限 74,568,433,664，宿主卷可用 187,326,033,920，虚拟盘可用 951,312,240,640。C+D 合并独占复测 15,991,854,080，距 68 GiB 上限 57,022,589,952 字节。独立组件仅在 C 盘构建，不用其他卷余量抵扣 WSL 缺口。
- `audit-reuse.py` 复查 473 项：181 受控、280 本机、4 历史 Git、2 匹配副本、6 缺失、0 变化。`.local/images/door-73depth/` 仍缺 `door-73depth-debug-hil.img`、`release-recipe.toml`、`door-73depth.manifest.json`、`build-receipt.json`、`report.json`、`invariants-receipt.json`。不能从现有组件恢复这些历史原件。C、D `.local/images` 和 WSL `build/hil-{images,pack}` 中没有本次对应的完整对照镜像。无新串口、截图或自动返回证据。

## 复现与上机判据

在 C 盘副本的 WSL 根目录执行，前置条件见[本机离线构建](../door-draw/REPORT.md)。`local-pair.py` 下列用法只验包；重建须换新标签，另加 `--build --key` 并指定本机授权密钥文件，保留独占预留和计量。

```bash
set -eo pipefail
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH"
export MAGICK_TEMPORARY_PATH="$TMPDIR" PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs"
suite=sprints/20261218
python3.12 -B "$suite/door-draw/local-pair.py" --experiment mrt win-mrt-place-01 win-mrt-wide-01
python3.12 -B "$suite/door-mrt/mrt-binary.py" win-mrt-place-01 win-mrt-wide-01
python3.12 -B "$suite/door-pass/pass-cost.py" --root "$src" door73aq door73ar door73at
for name in mrt emplace pass sparse render index; do
    python3.12 -B "$suite/door-$name/test-$name.py"
done
python3.12 -B "$suite/door-draw/test-hotspots.py" -v
python3.12 -B scripts/wsl/test-windows.py
python3.12 -B scripts/test-gates.py
python3.12 -B scripts/validate-dag.py
bash scripts/check-docs.sh
```

多目标 2、原位 2、快照 9、稀疏 4、渲染 5、索引 4、绘制 3、Windows 专项 10、机器门禁 50，共 89 项通过。DAG 50 节点与 Markdown 同步。旧 `door73at door73ar` 传给 `--mrt-pair` 时因实验补丁集合不符被拒绝。

有效对照用 `pass-cost.py --mrt-pair <emplace场次> <mrt场次>`。两边都要 `inplace=1`，只有实验组有 `dual`、`triple` 且均有实际增量。检查补丁摘要、快照配对、时间、计数单调及守恒（允许两次在途）、相同附件布局和共同温控档、无新增报告及图形内存拒绝。比较图形 CPU、队列等待、编码 CPU、完成帧间隔和低分位帧率，不用登记数推算 FPS。若无改善则保留控制组。

完整镜像及预留满足后仍需 preflight、scaffold、tier_2、独占和巡检。只由 `win-hil` 临时启动带 R45 900 秒看门狗的 `-debug-hil.img`，核实同一 `551038f4 / elish / 18d1:d00d` 自动返回。极高预设仅将帧率调至 60，2560×1600 画布、1638×1024 主场景、819×512 四倍采样粒子均不变。确认开门动画持续运动后连续至少 300 秒，每 15 秒截图，按同 PID 的实际完成帧验收。
