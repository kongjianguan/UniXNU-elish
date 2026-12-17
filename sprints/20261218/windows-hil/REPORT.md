# Windows 本机构建、原神开门对照与启动前核验

## 结论

原神 7.3.0（1277）极高画质连续 300 秒稳定 60 FPS 仍为 FAIL。最后一次有效实测是 [door73at](../../20261217/live-upstream-door73at/REPORT.md)。本次生成两份可对照的图形组件，不是带新组件的完整启动镜像。[win73pre01](../live-upstream-win73pre01/REPORT.md) 完成基准镜像预检，在来源核对时停止。未启动、更新或刷写平板，未采集新帧，未验证游戏世界，也未推进 DAG 状态。

工作目录为 `D:\workspace\git_repo\UniXNU-elish`，Ubuntu 用户 `misaka` 在 `/mnt/d/workspace/git_repo/UniXNU-elish` 操作。接手提交为 `116d4ca`，机器预检提交为 `e90b239`。使用同目录的现有 herdr 工作区 `hc:sp251b597c3876c4cb67e4ebde9ef16ff6`。WSL 中的 `alma` 适配只读取既有项目的线程元数据。`autonomous-loop.py --dry-run` 返回 `alma_checked=true`，没有催办，派发表为空。项目线程查询不能替代本机 herdr 会话和设备锁检查。

## 同场景基线

原始记录在 `.local/gfx-hil/door73at/`。`console.log`、`door-window.json`、`door-samples.jsonl` 所列的 21 张截图、`door-state/profile.json`、`metrics.json`、`timing.json` 和 `result.json` 用于复算。历史实测使用 `18d8532`，镜像 SHA-256 为 `5670d5fd95c5af43027fcf399d36ac12405886218adf24cd7c55697cc9fde9c4`。

极高预设仅将帧率从 30 改为 60。画布 2560×1600，主场景 1638×1024，粒子 819×512、4 倍 MSAA。确认开门三维动画持续运动后，每 15 秒截图。同进程 300.457596 秒完成 7940 帧，平均 26.426 FPS，1% Low 18.090 FPS，0.1% Low 12.394 FPS。合成 26.430 次/秒，面板 120 Hz，不代替应用帧。21 张图均不同。历史 GPU 故障、重启、图形内存拒绝及新增崩溃报告均为零，R45 自动返回 fastboot。温控档位 5 的 `door73aq`、`door73ar`、`door73at` 分别为 24.832、25.635、26.388 FPS。

编码器每帧平均省去 311.129 次设置，纹理和采样器各命中零次。编码线程 CPU 时间从 28.076 降至 25.224 ms。`host-cost.py` 抽样估计索引绘制 14.770 ms，普通绘制 1.760 ms，结束编码 3.847 ms，创建编码器 2.044 ms，状态 2.949 ms，提交 0.228 ms。GPU 平均 29.976 ms。两者可并行，不能相加，且各自超过 16.667 ms。

| 步骤 | GPU 中位数 | `draw-times.py` 逐绘制样本 |
| --- | ---: | --- |
| 4 | 4.526 ms | `9d6a2220` 38 次共 2952.248 µs |
| 9 | 6.320 ms | `99641ee0` 28 次 2643.420 µs，`90659ffe` 6 次 1301.664 µs，`2cf0105b` 2 次 1151.488 µs |
| 13 | 5.830 ms | `da5d17b6` 1 次 1780.116 µs |

逐绘制计时有额外开销。即使每帧扣除最慢一步，其他步骤耗时合计的中位数仍有 19.819 ms。仅优化编码状态无法证明达到目标。后续仍需同温控同画质比较索引绘制、片元负载与步骤 4、9、13 的实际耗时。

## 缓冲区偏移对照

`drivers/AdrenoMetal/bridge/door_profile.py` 的 `offset` 模式叠加于 `reuse`。仅渲染编码器内同阶段同槽的同一非堆缓冲区变更偏移时改用偏移更新。对象切换、堆缓冲、解绑和内联字节各保留原有失效语义。`detail offset moves` 是仍执行的更新，不计为 `detail reuse` 省略次数。

使用 LLVM 20.1.8 和本机 iPhoneOS 17.5 SDK，读回验证 `profile73reuse` 差分，以现有 Rust 归档和 Turnip 作为共同输入。两组各 79 项源码，仅 `NativeBridgeMetalFrontend.mm` 不同。`win-reuse-01` 为 202 项输入、35 个补丁，`win-offset-02` 为 203 项输入、36 个补丁，只新增 `metal-render-offset.patch`。两个目录下的 `build.json` 分别保存输入、源码、补丁和输出摘要。未重新编译 Rust、Turnip 或整个 SDK。

| 标签 | NativeAdrenoMetal SHA-256 | CDHash |
| --- | --- | --- |
| `win-reuse-01` | `5df4973f1cbf76d1f18bd17d4884c141405dc5f84f508419678ae8d1a9eb7a90` | `704a79de4187e880286bcc00b13abab95a177087` |
| `win-offset-02` | `21920eefa764e181bb824a4e695c5f7df99583855559f832b2aadb5baa45931b` | `6a838974542ce65d69d2c4b04650655dce6f5f3a` |

两组 Turnip CDHash 均为 `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`。最终 `win-offset-02/offline-package/receipt.json` 对应归档 16,780,964 字节，SHA-256 为 `1a5c2f9fc3902c9bf00d085f23265eb1775273d413572b1be90b64799be12241`。使用已有 WSL 授权密钥经 `--key` 离线签署，`client.py verify` 的代码签名、依赖、摘要、清单、路径、策略、签名和版本检查通过。未下发。

## 本机复验

在 WSL 的 D 盘仓库根目录执行。`scripts/wsl/prepare-host.sh` 用于首次准备工具，须先通过预留。此处只列复验命令。两个 `verify-metal.py` 构建标签已用，重编必须另取新标签。

```bash
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
build_root=/home/misaka/workspace/unixnu-elish-build
python3.12 -B scripts/validate-dag.py
python3.12 -B scripts/elish-live-test.py list --json
python3.12 -B scripts/autonomous-loop.py --dry-run
sha256sum --quiet -c .local/windows-inputs.sha256
python3.12 -B scripts/wsl/test-windows.py
python3.12 -B scripts/test-gates.py
python3.12 -B scripts/wsl/verify-xnu-inputs.py "$build_root" "$build_root/build/hil-pack/win1218fp01.manifest.json"
python3.12 -B scripts/wsl/verify-windows.py "$build_root/build/hil-pack/win1218fp01-debug-hil.img" 3718e80ec3ca5833f37c67a28871520cbe8ab6d704cc735ae4e684d2987a6b68
python3.12 -B scripts/wsl/verify-windows.py .local/images/fairplay1217c/fairplay1217c-debug-hil.img 758088ed165b1446a16f3735403bfbb2acaa89fde5abf073d297c7b120b3a46b
python3.12 -B scripts/elish-hotupdate/client.py verify .local/gfx-work/yuanshen/win-offset-02/offline-package
python3.12 -B scripts/wsl/audit-reuse.py
```

`audit-reuse.py` 预期非零退出。473 项配方与清单一致，当前路径 461 项匹配，其中 Git 181 项、本机 280 项。四项旧受控文件可从 `18d8532` 取回，两份历史脚本在 `.local/images/hotapp02/inputs/door-ram02/scripts/` 有匹配副本。`.local/images/door-73depth/` 仍缺 `door-73depth-debug-hil.img`、`release-recipe.toml`、`door-73depth.manifest.json`、`build-receipt.json`、`report.json` 和 `invariants-receipt.json`。不得用新编文件替代历史原件。`frozen.json` 和 `canvas22-src.json` 的旧提交在本机 Git 不可达，四份历史来源样本里的 Mac 绝对路径只作取证。

103 个原未跟踪的配方补丁中，74 个与只读 `wt-b2-persist` 匹配，24 个 Mesa 补丁有跟踪副本，旧 `elish-ax.patch` 在 Git 对象 `be5112c5e4ad31ca32bba0a5ef31942a3ec972d7` 可取，其余四个按摘要纳管。原有 81 个 `.local` 受控文件及 `scripts/upstream/graphics.lock.json` 不能代替授权安装包、SDK、历史证据、签名组件、密钥和令牌。完整冷启动重建未验证。

门禁回归 50 项通过，WSL 专项 4 项通过，覆盖代码页与权限篡改、COM 日志镜像、锁传递和提取真实前端代码的绑定边界。Windows 实际 COM 连接与 EDB2 尚未上机。只读 Windows 采集器的计时早于内核看门狗，若缺最后采样或到期事件必须拒绝验收。DAG 为 50 节点、必需 11/46、13 项前置就绪、8 个套件。

## 独立 FairPlay 构建

在构建预留通过后执行 `bash scripts/build-debug-hil.sh --no-pull --tag win1218fp01 --jobs 8`。这是利用现有增量目录的 Windows 本机构建。记录在 `$build_root/build/hil-pack/win1218fp01.build.log` 和同名前缀的 `.manifest.json`。内核 SHA-256 为 `17991fbd746a6b04d8ff5879af98a0e34edaad7752017f4765e3075103aca6e0`。显示输入和产物核实，XNU 补丁 82 项，共同项顺序一致，`elish-launchd-policy` 和 `elish-bluetooth-launchd` 与基础配方摘要不同。增量树现在对应新内核，不能再拿它当旧内核的同一副本。

新旧两份镜像中的 R45 900 秒参数、内核标记、FAT 内诊断服务、权限模板、代码页和 trustcache 均经读回核对。新 CDHash 为 `f5a57c6b44a7fd6363388c5102b66b58a04f9617`，旧为 `68e60c4227827c3bf5c5cacb94a7bae7e2b102b2`。`fairplay1217c` 的 `preflight upstream` 因缺 `report.json` 返回 `go=false`。新构建同样只有基础清单。注册、`identityservicesd`、Weather 与 `fairplayd` 调用以及 `-42184` 均待单独实测，不能用 `adrenoprobed` 自检替代。

## 空间和未提交的大文件

原本机 `.local/windows-inputs.tsv` 共 39,071 项，超过 20 MB 的 186 项保留原登记。715 份接力文件 SHA-256 复核通过。构建后 `--no-pull --dry-run` 的仓库用量为 14,325,239,808 字节，距上限 58,689,204,224 字节。最大 VHDX 实占 161,586,872,320 字节，距上限 74,636,328,960 字节，宿主卷可用 190,050,078,720 字节。WSL `build` 为 17,358,813,518 字节，距上限 4,116,022,962 字节，4 GiB 预留缺 178,944,334 字节。构建检查拒绝下一次 WSL 构建，候选为空。`elish-clean.py --dry-run` 仅支持 Mac。未清理、移动或压缩任何历史输入。

下表列出新增和本次重写的大文件。`G` 为 `.local/gfx-work/yuanshen`，`W` 为 `/home/misaka/workspace/unixnu-elish-build`，`E` 为 `W/wifi-ajfix/wt/build/elish-v2/ipados-17.7.11-21H461/elish-v2`，`B` 为 `E/tree/build`，`X` 为 `B/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837`。图形重建需对应的本机差分、Rust、SDK、LLVM 20 和 rcodesign。内核重建需通过新预留，保留同源树、受保护供体、补丁、增量缓存和签名输入。无已核实副本的条目不能当作清理候选。

| 路径 | 字节 | 用途、副本和重建条件 |
| --- | ---: | --- |
| `.local/wsl-tools/rcodesign` | 29775664 | 签名工具，已有同目录 `apple-codesign-0.29.0.tar.gz`，按 `prepare-host.sh` 验摘要提取 |
| `G/win-offset-01/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | 32033936 | 首次实验，副本在同场 `offline-package`。源标识计算与最终版不同，仅留对照 |
| `G/win-reuse-01/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | 32033936 | 同工具链基线，无独立副本，`verify-metal.py reuse` 重编 |
| `G/win-offset-02/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | 32033936 | 偏移实验，副本在同场 `offline-package`，`verify-metal.py offset` 重编 |
| `W/build/hil-pack/win1218fp01-debug-hil.img` | 199307264 | 独立诊断镜像，无独立副本，按本场内核构建条件重新打包 |
| `E/kernel/kernel.macho` | 127741952 | 已封装内核，可从新镜像 FAT 读回 |
| `B/xnu-prelink/native-owner-mobile-graphics-candidate.macho` | 127741952 | 预链接候选，摘要与 `fairplay1217c` 中内核一致，非新镜像最终内核 |
| `X/mach.development.bcm2837` | 90706680 | XNU 链接结果，无已核实副本，按本场条件重链 |
| `X/mach.development.bcm2837.unstripped` | 94897224 | 符号内核，下行同摘要，按本场条件重链 |
| `X/mach.development.bcm2837.unstripped.noctf` | 94897224 | 链接中间件，与上行同摘要，未认定为独立备份 |
| `X/mach.development.bcm2837.link/mach.development.bcm2837.a` | 126339696 | 目标归档，无已核实副本，保留增量输入重链 |
| `B/verified-root-os-xnu-bundle/libVerifiedRootProbe.a` | 73308488 | 策略归档，无已核实副本，需相同 VerifiedRoot 源码和策略输入重编 |
| `B/verified-root-os-xnu-bundle/policies.o` | 73288112 | 策略对象，无已核实副本，需相同 VerifiedRoot 输入重编 |
