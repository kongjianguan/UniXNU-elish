# 原神 7.3.0（1277）：渲染编码器创建与描述符快照

2026-12-18 07:38（UTC+8），C 盘独立工作区从 `0a2c222` 接续。`--wsl-check` 与 `build-debug-hil.sh --no-pull --dry-run` 均确认 WSL `build` 实占 17,358,813,518 字节，20 GiB 硬限扣 4 GiB 构建预留还差 178,944,334 字节。预检没有清理候选。C、D 及 WSL 的镜像目录未见先前实验对应的完整可启动镜像，未启动设备，转入离线对照。基线仍为 `door73at` 26.426 FPS，60 FPS 验收 **FAIL**。

历史 `door73at` 的 96 个 `madvise` 运行状态 PC 样本中，89 个返回地址落在系统分配器、7 个落在主模块。两份 `madvise` 期间的游标分别位于索引绘制和编码器创建相关回调，不能将全部调用归因到其中之一。新实验 `passpack` 在 `offset` 上单独尝试将渲染通道描述符直接放进命令批次，避免符合条件时跨线程复制与释放大 Block；不叠加其他实验。

07:46 首次 `win-pass-offset-01` 已构建和打包；`win-pass-pack-01` 的 Clang `-Werror` 拒绝把未声明公开协议的 `NBRenderEncoder *` 直接赋给 `id<MTLRenderCommandEncoder>`。沿用既有工厂返回 `id` 的转换边界，不改变对象或关闭告警。保留原控制包，改用新实验标签。

## 结论与范围

08:02，驱动与对照构建提交 `08a3638a824ac9085f6f459817d7a2834527f348`。`offset` / `passpack` 两个签名组件和离线包读回 **PASS**。本轮只改变渲染编码器的跨线程传递方式，未改变绘制数、着色器、采样、分辨率或温控。未构建整机镜像，未下发更新、启动或刷写设备，没有本轮的串口、截图、帧率或看门狗自动返回证据。游戏世界尚未验证，不改 DAG。

工作区 `C:\Users\he\.config\alma\scratch\UniXNU-elish`，Windows 全局 Git 身份，WSL2 Ubuntu/misaka、Python 3.12.3、LLVM 20.1.8。`D:\workspace\git_repo\UniXNU-elish` 保持只读，HEAD `88144ab`。Alma 的 Bun 入口读取 CLI 报 `EPERM`；用已安装的 Node 只读执行同一 CLI 的 `herdr workspaces`、`herdr chats` 均成功。原工作区 `hc:sp251b597c3876c4cb67e4ebde9ef16ff6` 有 1 个会话，0 空闲，未新建或抢占。

## 历史瓶颈

`pass-cost.py` 重算 D 盘 `.local/gfx-hil/{door73aq,door73ar,door73at}/` 的 `console.log`、`door-state/profile.json`、`door-samples.jsonl`、`door-window.json` 及其引用截图、`result.json`、`boot.log`。沿用 [measure.py](../../20261217/door-profile/measure.py) 对镜像、门禁、原始文件摘要、同 PID、运动、刷新率和恢复的检查。只有「档 5」按共同温控档位分组；其余来自各自完整窗口或其中抽样，不能当作新实验结果。

|历史场次|全窗 FPS|档 5 FPS|编码 CPU ms/帧|Make 样本|估计次/帧|均值 µs/次|估计 Make / End ms/帧|4+9+13 GPU 中位 ms|madvise PC / 运行样本|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|door73aq|24.911|24.832|29.440|5,415|26.96|95.241|2.567 / 5.079|16.509|143 / 1,500|
|door73ar|25.519|25.635|28.076|6,247|27.01|86.169|2.328 / 4.221|16.759|141 / 1,471|
|door73at|26.426|26.388|25.224|5,751|27.01|75.671|2.044 / 3.847|16.714|96 / 1,366|

`Make` 与 `End` 是约 1/32 批次中所有编码器创建、结束的工作线程经过时间，含执行、调度及闭包析构，不是纯分配时间，也不含调用线程创建 Block 的全部成本。`door73at` 的 33 份快照覆盖 6,813 个完成事件，`Make` 占抽样时间 7.934%。渲染通道累计增量 177,138，查询移除 171,802，保留 5,336；这不是新快照的命中数。`door73ar` 有一份历史 `SpringBoard-2026-12-17-223423.ips`，仅用于诊断，不能作为无新增报告的验收场次。

`metal-door-depth.patch` 在第 1、65 … 个 `k.madvise` PC 抽样时保存游标。按 [worker-pc.py](../door-index/worker-pc.py) 的差分与摘要读回 `door73at` 组件 `8a1865132019f66071f9fe91f0b63b414dbd503dfb5eace489deebdbfa4a2589`。游标 `m88d80` 的 `0x88df8` 调用 `_nmb_render_draw_indexed`；`m8b754` 调用 `0x8b5a4` 后释放多个对象，该辅助函数间接调用 Block 并有 `_nmb_last_error` 错误处理，与原工厂行为一致。LR 指向分配器的样本三场分别为 133、134、89，指向主模块为 10、7、7。PC、LR 和异步游标不是同一指标，不能认定全由 Block 或 Rust 引起。

[door73at](../../20261217/live-upstream-door73at/REPORT.md) 的 300.457596 秒内完成 7,940 帧，1% / 0.1% Low 为 18.090 / 12.394 FPS，帧间隔 P50 / P99 为 39.472 / 48.895 ms。GPU 均值 29.976 ms；剔除探针后 80 个完整帧逐帧合计第 4、9、13 步再取中位。编码 CPU 与 GPU 可并行，但各自都超过 16.667 ms。此实验不能消除 GPU 瓶颈。

## 单变量与反证

`passpack` 在 `offset` 后仅增加 `metal-render-passpack.patch`。只对启用原神采样、跨线程排队、无待转储附件、未开绘制统计、转储或来源监视的请求考虑快路。槽 1 必须没有纹理和解析纹理，槽 2–7 要与槽 1 逐字节相同。否则进入原 `encoder:make:what:format:`。保留资源持有、命令提交检查、错误处理、解析副本、队列顺序与 `Make` 计时。工作线程按原 acquire 读取 `_unusedVisibility`，不在生产线程提前决定是否保留查询。

历史附件表中，第 3、4、5、13、15、17 步使用非零颜色槽，必须回退；第 6 步只有深度，第 9 步为颜色 0、深度、模板。每个 26 步布局最多 20 步具备候选资格，并非实际命中率。空槽的清除值等字节、运行开关和其他命令仍会影响命中。第 4、13 步的多目标绘制不经过快路，不应归因于本次改动。

- 描述符为 1,272 字节，快照为四个 120 字节附件（颜色 0、空槽模板、深度、模板）及 72 字节尾部。工作线程还原全部字段。Clang 20 以 `-O2 -Wall -Werror` 从实际补丁后源码抽取结构和查询分支，用 257 组描述符延迟还原，覆盖空槽非零数据、源对象清空、容器扩容、单采样及四倍采样。两种查询状态逐字节核对，实际保留与移除各 171 次。逐一改动槽 1–7 的纹理、解析纹理或存储动作均拒绝快路。不是 GPU 画面等价证明。
- `pass-binary.py` 验证签名和回执，按相对 ObjC 方法表、函数起点、导入桩解析两组 ARM64 指令。控制组 `0x314cc` 的 `0x32398` 调用 `_memcpy`（1,272），工厂 `0x30860` 的 `0x30960` 调用 `_objc_retainBlock`。实验组入口 `0x31528`，回退 `0x324dc` 仍拷贝 1,272 字节，快照 `0x328e8` 拷贝 552 字节，入队辅助函数 `0x34624` 未直接调用 `_objc_retainBlock`，有三个不同分支的 552 字节复制点。静态调用点数不是每次执行次数。
- 闭包编译期断言为 584 字节，普通队列槽含头与对齐共 608 字节，`0x34880`、`0x34a04` 对应空间检查和推进。比只保存 Block 引用时占更多队列空间，另有比较、重建和原子统计成本。不能把 1,272 与 552 的差值当成实际节省流量或帧时间。若同档位实测退化或无命中，保留 `offset`，不推广该路径。
- `detail passPack packed=… fallback=…` 统计调用侧登记，不是完成事件。`--pair` 只接受对应版本的 `offset` 与 `passpack`，检查其他已知实验、同布局、共同温控档、无新增报告和内存拒绝。渲染与快照计数必须在 100 ms 内配对且单调；每段及首尾差分允许最多 2 次在途偏差，必须有实际命中。用 `door73at door73ar` 作负对照，按预期因缺同版本 `metal-render-offset.patch` 被拒绝。

## 构建与保留文件

控制 `win-pass-offset-01`，实验 `win-pass-pack-02`。输入 221 / 222、补丁 36 / 37，79 项源码中只有 `NativeBridgeMetalFrontend.mm` 改变，摘要分别为 `9a7bd46aa56b8f009a0f5e8c57b7eedef177fc44a508d177f4060a1676fe4bb1` 和 `fa92ae1878ca8180ef3465a887e6e44fa6bc14e54526da79f0efb9459d16d6b4`。同一 Rust 库 `d2331ca16824c6f4116af764cff69740576c088146df169ed4d672a6a64946c2`，Turnip `92d0852d64d17446dabb89fcb3dee3831de452f52ebabdd0e5ccc93f25e57fe2`、CDHash `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`，均为 `noearlypreamble`，不叠加其他实验。逐项核对组件、输入、包签名、构建身份与包内文件摘要。

|C 盘 `.local/gfx-work/yuanshen/` 标签|主程序字节|主程序 SHA-256|CDHash|压缩副本 SHA-256|
|---|---:|---|---|---|
|`win-pass-offset-01`|32,033,936|`6a0ae30937cf72a095b016faab3fde918da18eff633b3d8053ba9f81126c684c`|`b18dd0c1bd23f8d0882e1cc7e8dff2a9ef1f9f4f`|`89cb4951d2129a01f55d5428b18e946fa791e02895898d2474154a9400f1fa06`|
|`win-pass-pack-02`|32,033,952|`79e34bf13f806dd056e17a6860d2febca6a17fc81aa64bf0fb3f88ee5668798c`|`ec70c6b28e38325e1501b7e005726ff2f78c96d5`|`78970dd5a3ca53b64fc35aacefedfd6f97d9cc3c857fa0f94a78081a3b3445c7`|

超过 20 MB 的新增持久文件为上表两目录各自的 `NativeAdrenoMetal.bundle/NativeAdrenoMetal`，分别用于基线与快照实验。同标签 `offline-package/payload.tar.gz` 各存一份压缩副本，另有 `build.json`。重建需本轮源码、固定的输入与差分基底、合法 SDK、LLVM 20、真实签名工具和本机授权密钥。用新标签重建不保证 UUID 和签名重复。这些文件均不提交。

## WSL 只读复核

`/home/misaka/workspace/unixnu-elish-build/build` 再测仍为 17,358,813,518 字节。`--wsl-check` 的 `pressure=false` 不表示 `allowed=true`：硬限 21,474,836,480 减去实占只剩 4,116,022,962，小于 4,294,967,296 字节的独占预留，缺 **178,944,334 字节（170.65 MiB）**。`--no-pull --dry-run` 的唯一阻塞为 `wsl_build`，`candidates=[]`、`planned_bytes=0`。无既不删历史、也不挪目录或改变计量的释放方案。整个 `build` 的 `.log` 合计 581,922 字节也不足，未将其计入余量。

- 本轮 C+D 合计在独占检查时为 15,593,754,624 字节，距 68 GiB 上限 57,420,689,408，宿主可用 187,383,042,048。最大 VHDX 实占 161,632,288,768，距上限 74,590,912,512，WSL 可用 951,273,541,632。这些余量均不能抵扣 `build` 缺口。仅在 C 盘的 `.local` 进行独立组件构建，不在 WSL `build` 暂存。
- `hil-pack` 12,710,174,345 字节（61 份镜像），`hil-images` 412,273,958（2 份），`elish-cargo-ba78601ebcff239d` 2,394,763,389，`elish-replay-cache` 1,089,996,825。后两项为受保护缓存。WSL 两个镜像目录内未发现相同镜像；与 D 盘同大小文件比对 SHA-256，有下表四对不同文件系统、链接数各为 1 的副本。均属受保护输入，**仅登记，不是获准清理量**。

|相对 WSL `build/` 的路径|字节|D 盘 `.local/images/` 副本|SHA-256|用途和恢复条件|
|---|---:|---|---|---|
|`hil-images/be310a2e0b72ba18b7cece2d6ac9713af3ff061a5d2b6e321b2de1d6f9b3475c/door-73waves-debug-hil.img`|199,303,168|`door-73waves/door-73waves-debug-hil.img`|`be310a2e0b72ba18b7cece2d6ac9713af3ff061a5d2b6e321b2de1d6f9b3475c`|reuse 差分供体，D 盘清单匹配，WSL 同目录无同名清单|
|`hil-pack/as1-appsync-debug-hil.img`|199,307,264|`as1/as1-appsync-debug-hil.img`|`6d4d613a374abf97944551d1ca504802e98351832cc3293485ba41d6df5358be`|多份配方引用的基底；WSL 清单名为 `as1.manifest.json`|
|`hil-pack/door-k73ledger-debug-hil.img`|199,307,264|`door-k73ledger/door-k73ledger-debug-hil.img`|`6aa69ea87664740469a806c60bb2a008e9d6d8de154a4daedc248234c1593b7d`|内核和诊断服务读回基底，两侧清单匹配|
|`hil-pack/fairplay1217c-debug-hil.img`|199,307,264|`fairplay1217c/fairplay1217c-debug-hil.img`|`758088ed165b1446a16f3735403bfbb2acaa89fde5abf073d297c7b120b3a46b`|FairPlay 真机待测，两侧清单匹配|

恢复同一镜像需要保留同摘要副本及原清单和回执，仅凭可重编源码不能保证结果相同。只读 `audit-reuse.py` 复查 473 项：181 受控、280 本机、4 项由历史 Git `18d8532` 匹配、2 项由 `.local/images/hotapp02/inputs/door-ram02/scripts/` 副本匹配，0 项变更、6 项缺失，按预期非零退出。仍缺 `.local/images/door-73depth/` 下的 `door-73depth-debug-hil.img`、`release-recipe.toml`、`door-73depth.manifest.json`、`build-receipt.json`、`report.json`、`invariants-receipt.json`。没有用旧组件伪造这些原件。C、D 的 `.local/images` 与 WSL 两个目录再查共 0、14、2、61 个 `-debug-hil.img`，没有本轮或前几组实验对应的已验证完整镜像。未删除、压缩或迁移历史文件。

## 复算与验收

从 C 盘独立仓库的 WSL 根目录运行，前置输入按[绘制对照](../door-draw/REPORT.md) 准备。`local-pair.py` 下列命令只验包；如需重建，换两个未用标签并额外传 `--build --key "$HOME/.local/share/UniXNU-elish/owner-key.pem"`。先取得独占和重新测量，不复用旧标签。

```bash
set -eo pipefail
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH"
export MAGICK_TEMPORARY_PATH="$TMPDIR" PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs"
suite=sprints/20261218/door-pass
python3.12 -B sprints/20261218/door-draw/local-pair.py --experiment passpack win-pass-offset-01 win-pass-pack-02
python3.12 -B "$suite/pass-binary.py" win-pass-offset-01 win-pass-pack-02
python3.12 -B "$suite/pass-cost.py" --root "$src" door73aq door73ar door73at
python3.12 -B "$suite/test-pass.py"
python3.12 -B sprints/20261218/door-render/test-render.py
python3.12 -B sprints/20261218/door-index/test-index.py
python3.12 -B sprints/20261218/door-draw/test-hotspots.py -v
python3.12 -B scripts/wsl/test-windows.py
python3.12 -B scripts/test-gates.py
python3.12 -B scripts/validate-dag.py
bash scripts/check-docs.sh
```

快照分析 6、渲染 5、索引 4、绘制 3、Windows 专项 8、机器门禁 50，共 76 项通过。另有实际签名包、ARM64 指令、三场历史复算与误配拒绝验证。DAG 50 节点保持同步。

后续只在历史原件、整镜像、空间预留和完整门禁满足时采样。按 `preflight upstream`、scaffold、tier_2、`board:551038f4` 与 `windows:hil` 独占和巡检要求，使用 `win-hil` 临时启动带 R45 900 秒看门狗的 `-debug-hil.img`，核实同一 `551038f4 / elish / 18d1:d00d` 自动返回。原神极高仅将帧率调到 60，画布 2560×1600、主场景 1638×1024、粒子 819×512 四倍采样。确认开门三维动画持续运动后连续至少 300 秒、每 15 秒截图，按同 PID 完成帧及相同温控档位比较。用 `pass-cost.py --pair <offset场次> <passpack场次>` 核对命中、回退、Make / End、编码 CPU、GPU 和低帧，另查画面、故障和恢复，不得以离线检查代替真机验收。
