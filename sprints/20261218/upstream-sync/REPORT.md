# P0-UPSTREAM-SYNC：签名图形组件来源与上游续查

2026-12-18，Windows `C:\Users\he\.config\alma\scratch\UniXNU-elish`、WSL2 Ubuntu / misaka、Python 3.12、LLVM 20。起点 `8852527ba0dcb0ecf92d07c462096f0854c8b6ee`，实现 `9da0dbd6f9a4f1bb120b823e978a01292ff6219c`。`elish-dag-dispatch.py next --offline P0-UPSTREAM-SYNC` 返回 `ready`、`batch` 均仅此项，`blocked={}`。依赖 `P0-REPO-UNIFY` 已通过。该预览不检查 Alma；未派发新会话。未调用设备，也未写 D 盘。

**阶段结果：两套图形组件来源与签名复核通过，不能签收整个节点。** 这次从固定归档和独立补丁还原源码，验证的是已有签名成品，不是从零重编 Rust、Mesa、整机镜像或重新实测 FPS。完整构建、全量每日抓取及调度仍待验证，DAG 保持 `ready`。原神 7.3.0 极高 300 秒稳定 60 FPS 仍未通过；无新串口、截图或看门狗恢复记录。

## 实际输入和缓存

以 [tablecell 对照](../door-tablecell/REPORT.md) 的两份 `build.json` 为输入，按 `door_profile.configure`、`aspect_inputs` 和 `turnip.build_inputs` 取得实际顺序。对每项核对路径与摘要。检查补丁路径和内容无重复、无多余和遗漏，分开重放旧锁与现行构建；不将 JSON 的键排序当作补丁顺序。未修改 `graphics.lock.json`（SHA-256 `8200f7a2f78e7037bb64d4cd419d4cc6edf030913f76b2d44aee4e6e961bbaaa`）。

| C 盘 `.local/gfx-work/yuanshen/` | 输入 / 受控 / 锁内 / 归档 / 收据 / 二进制 | Metal / Rust / Turnip 补丁 | Metal 源标识 |
|---|---|---|---|
| `win-cell-sparse-01` | 222 / 135 / 82 / 2 / 2 / 1 | 37 / 17 / 49 | `1bfb3308debcc5fa2a9d7048e2bc5367baa67beb2e670ed9175ff718f21d4d7e` |
| `win-cell-table-01` | 223 / 136 / 82 / 2 / 2 / 1 | 38 / 17 / 49 | `04b1488babc7fce2fe662563a5ba9db7d20a12bbb31f74e3faa7bb517bf3052e` |

- 两份收据 SHA-256 分别为 `1c58b451093fd14caf2a448da5fe6f4cb00e1199bcc0d92676f8b991153c9987`、`1f748336ffa193a159e771ca227f10c81dd3192cbce0a25d15c808de53578505`。两组已列出的输入未归类数均为 0。前者的每项都等于后者对应项，后者仅在 Metal 尾部增加 `metal-render-tablecell.patch`。不将此范围外的工具链、系统 SDK、整机依赖算成已验证。
- 从 `d029805e2514b4a6ab2dbb177c950bf4c670fd36` 只读取回 `metal-layer-light.patch`、`translator-elish-resources.patch`，对应旧 SHA-256 为 `34a878e689dc9dec38554ecf6f475c943a1d72818ccd04e98e85af2dc0850671`、`551568685f6781a7aba8dd94869569a5e8ddf91a225fb3925284ebb0706a3b3d`。该提交是本次起点的祖先，双方独有提交数 `0/151`。锁文件引入提交 `51bc202` 中两份同名文件都不匹配，不能直接用。旧 `gfx-upstream01` 的 45 份构建补丁重放后，Metal 33、Rust 13、Mesa 30 个记录目标散列全部等于旧锁；不代替旧镜像验签。
- 现行组件：锁定归档中的转译器 5,991 项、AdrenoMetal 109 项经 72 和 7 份本地差异恢复，另核对 54 个外置快照。对未动文件使用归档内摘要，落盘重放补丁涉及的文件。现行 Rust 21 个目标重放后与 6,073 项 `compiled_sources` 全表一致；Metal 33 项和 mimalloc 46 个头与收据 79 项一致。Turnip 49 份补丁实际作用于 46 个目标，两个实验的目标摘要表散列均为 `634fb7e99655a351b581b4b516139bf75aecaf15a80a05ff9e7109ea137634dc`，不是驱动二进制重编证明。
- Rust 键 `3f789dc633b279cce84a0a4a39f789f8ac2f3bd92a9d978d41da29478b53ace1`，核对 WSL 只读 `.a.gz` 和流式解压摘要；Turnip 输入键 `61b4770795025082e871e3de03f495b6f87a58ed45647b96821edbaf8f04d4c1` 与 54 项实际输入一致。供体 `.local/gfx-work/turnip-61b4770795025082/turnip.json` SHA-256 `9cd582b7da90d84dd37840f1d47c5d1722936565a60dc98a4feb5fa2d2fad3fb`，签名库 `LC_UUID` 为 `1a9023e039ea33c191422c35762f5e71`。两组的运行时、库和 GPU 缓存键相同，Metal 源标识不同。篡改键、源码或输入的负例被拒绝；未断言冷缓存命中率。
- 重新读取 Mach-O 签名、资源封印及离线包。主程序 CDHash 为 `d61cf90b1cb6e74a72f82f75da96c5e4d3ab5d18`、`a5a0632f73d268baa47d56501aec326f8d0468b4`。包 SHA-256 为 `31fb4e9323df7276b3970274fcd7ac8a5de6ad435de379c36c89a48143de6868`、`ff70604b1b61406293ec9b76ed3d0133f271b6bfa665b7e03a718e6d9adec040`，单变量校验通过。

## 上游与适用性

12:30 至 12:40（UTC+8）按 `git ls-remote --symref <公开仓库> HEAD` 固定目标，匿名请求 GitHub REST `repos/<仓库>/compare/<基线>...<目标>`。四项均验证 `base_commit.sha`、`merge_base_commit.sha` 等于基线。表内数字为目标独有 / 基线独有，不是建议更新的提交数量。

| 上游 / 默认分支 | 基线与共同祖先 | 目标 | 双向数量 |
|---|---|---|---:|
| `UniXNU/AdrenoMetal main` | `c9ebd2fb17253996f0a8d835c9ab7c2f740778e1` | `a28c12ee2abee7ad6297c43f54a2629a6c3c33d1` | 79 / 0 |
| `steelbrain/metal2vulkan master` | `46e7cc96a284150bdf19b4a6a7890b0a8bc0ef71` | `2868a1c5a469ece9941a7c93ea940999e08739cd` | 6,178 / 0 |
| `mesa/mesa main` | `85fda3b36405bcaea8bffc64aa4f2651dc90770d` | `8cd59445337e55c1d4f109cafaa34348f88fecdd` | 11,459 / 0 |
| `microsoft/mimalloc main3` | `d152301e379fd5040408a9a1f60b4b0db9811ab4` | `a959ed113802407dfc01bc6a53a5a60fc6ec6f54` | 5 / 0 |

Mesa 的 GitLab 主站和 `chaotic-cx/mesa-mirror` 的 HEAD 相同，提交数按该 GitHub 镜像复核。`ahead_by=11459` 但 `total_commits=10000`，每页 100 时第 101 页空。第 50 页第 50 项 `343da4b2c4dcf9ead2dcb571bb4017e7e2eb20ff` 将区间分成 `6409/0`、`5050/0`，各自祖先等于各自起点。用四份真实响应的提交字段在内存回放，分段结果相同，未将其当作逐条审阅。日常 Mesa 仍用 GitLab 路径过滤；此处单独验证 GitHub 比较接口。转译器、Mesa 的变更文件列表均返回 300 项，不按完整文件集合判定无冲突。

AdrenoMetal 79 条提交经真实响应回放，去重后 79 条、0 警告。重新从 codeload 获取固定版 1,684,517 字节，SHA-256 `d8f5e48ec13e02e610aff955b72e46cfa12da7ee3534143dad626b9506b367b5`。在新目录应用七份独立差异，109 项全部匹配。另取目标版 670,585 字节，SHA-256 `d47d7b1f517d0d4d3f5c0204fc8265fcebb51a5cd655d7183654c12a6f5ebe7a`。109 个锁定路径中 32 个不在新归档，44 个与本地结果不一致（含缺失）。仅测试这七份差异，不在冲突基础上应用后续构建补丁。

| 目标版检查结果 | 对应文件与判定 |
|---|---|
| 3 项应用后与锁定结果相同 | `GpuScanoutPresenter.h`、`SharedShaderCache.h`、`bridge/patches/metal2vulkan-ios-vm-read.patch` |
| 1 项能应用但结果不同 | `NativeAdrenoMetalPlugin.mm`，不能认定二进制等价 |
| 3 项 `git apply --check` 失败 | `NativeBridgeMetalFrontend.mm:1080`、`bridge/NativeMetalObjects.h:322`、`bridge/NativeMetalObjects.rs:24`，行号为旧补丁上下文 |

**不直接升级。** 编码器和跨语言接口均有冲突，单独替换前端可能与 Rust 布局不匹配。保持现有固定提交、画质、渲染和温控配置，不在设备下发。未运行下载归档中的程序。

## 每日检查与复现

`watch.py` 的本地输入从 267 增至 325，补齐 tablecell 之前漏掉的 54 项受控文件（包括 24 份 Mesa 补丁和 18 份间接头）。只按 Git 列出的指定路径读取 `.local`，未扫描整个缓存。`json.dumps(deps,sort_keys=True)` 的 SHA-256 为 `9e1f7fd7d8cf4c75889acab36ce623c6fbd26e1025600e43d1e6b10adc248b45`。变更记录补充现代图形补丁的组件引用；历史锁的引用不改写为当前实验顺序。

GitHub 比较失败时，旧代码写入新分支头，却未保留未完成的区间。现将完整起止 SHA、页码、已见提交和比较关系放入 `pending_comparisons`，分支不动仍能续查，同区间去重，仓库暂缺时保留任务。每个区间每轮最多读十个常规页；超出接口上限时，限已验证的快进祖先且两段计数相加吻合才拆分。有待查项返回非零，不能把半次快照当作完整结果。旧快照没有该字段时从空队列开始，无法凭空补回过去丢弃的区间。

上游专项 12 项、Windows 专项 11 项通过，含失败后跨快照恢复、重复与错页、目标缺失、分支退回、分段祖先错误、补丁隔离、签名和缓存变异。WSL `gh` 未登录，未运行需鉴权的组织、搜索、PR 和递归 Fork 全量刷新，未安装 Windows 定时任务。旧 macOS 调度记录不能代表 Windows 已值守。仍需完整每日运行和全工程冷复建才能签收。

在 C 盘副本的 WSL 根目录执行，使用 [本机离线构建前置条件](../door-draw/REPORT.md)：

```bash
set -eo pipefail
SCRIPT_DIR="$PWD/scripts"
source scripts/wsl/host.sh
src=/mnt/d/workspace/git_repo/UniXNU-elish
export TMPDIR="$PWD/.local/win-draw-work" GIT_OPTIONAL_LOCKS=0
export PYTHONPATH="$src/.local/python-wsl:$PYTHONPATH" PROJECT_DOC_LIBRARY_SCRIPTS="$src/.local/wsl-tools/docs"
python3.12 -B scripts/elish-dag-dispatch.py next --offline P0-UPSTREAM-SYNC
python3.12 -B scripts/upstream/test-profile.py
python3.12 -B scripts/wsl/test-windows.py
for label in win-cell-sparse-01 win-cell-table-01; do
    python3.12 -B scripts/upstream/verify-profile.py "$label" --donor "$src"
done
python3.12 -B sprints/20261218/door-draw/local-pair.py --experiment tablecell win-cell-sparse-01 win-cell-table-01
python3.12 -B scripts/validate-dag.py
bash scripts/check-docs.sh
```

公开归档核对：将 `curl.exe -fsSL --proto '=https' --max-time 20 --max-filesize 8388608 https://codeload.github.com/UniXNU/AdrenoMetal/tar.gz/<完整提交>` 的二进制标准输出传入上述 WSL 环境的 `python3.12 -B sprints/20261218/upstream-sync/check-metal.py <locked或head> --donor "$src"`。本次 PowerShell 7 以原生管道经 `wsl.exe --exec env` 传递，不经文本转换。

本地证据位于 C 盘 `.local/win-draw-work/`。以下各目录的 `verification.json` 只留本机，前两份含独立补丁序列、散列、目标、来源分类和预留读数。原编译和打包记录见 [tablecell](../door-tablecell/REPORT.md)。

| 目录 | 用途 | 回执 SHA-256 |
|---|---|---|
| `upstream-1mojin77` | sparse | `eeb672a298c09d6047de40550655ce6ee8856956a17315a0c290093100774c27` |
| `upstream-fw95wbns` | tablecell | `20e71655610beb5aeb4e65f61e08da8ba65a08224ab49f1f15842bce7ebe43ec` |
| `upstream-2pq32p_z` | 锁定版重新获取 | `96223fbced114d2b02187892ca03d3ff425e6b2a0d41cb2dd036eb77e615a83e` |
| `upstream-inn71vdy` | 新版冲突分析 | `769fd4a8330fd0aa9eb052c42963178ea04907b3171700a1c2ba66058c32cdd9` |

## 磁盘和保护范围

只读取得供体与工作区的非阻塞独占锁后，按 `du -sk` 合计并预留 128 MiB。最后一次审计前合计 16,394,095,616 字节，低于 68 GiB 上限。三次源码重放各 22,128 KiB（初次验证目录 `upstream-ui6p3eqy` 也保留），两次公开归档检查分别 2,340、1,464 KiB。无新增超过 20 MB 文件。原有 305,923,270 字节转译器 `.local/upstream/46e7cc96a284150bdf19b4a6a7890b0a8bc0ef71.tar.gz` 只读 D 盘副本，Mesa `.local/dag-bangdream/turnip-build/mesa-85fda3.tar.gz` 用已有 C 盘副本，均按 `graphics.lock.json` 原提交和归档摘要复核，不重新下载大文件。

`python3.12 -B scripts/elish_disk.py --wsl-check /home/misaka/workspace/unixnu-elish-build` 前后 `used=17358813518`、`allowed=false`、`deficit=178944334`（170.65 MiB），未触发压力不代表满足 4 GiB 预留。未对该目录新增构建、清理或移动。旧图形补丁恢复不能替代缺失的六份 `door-73depth` 整机原件。

## 续查：离线依赖图和巡检恢复

2026-12-18，起点 `874fb663150a5f00acb4995475d435ae8ced288f`，实现 `eb2ec4b0bb689bc1f1b2dd5d0bb861b74a349d88`。本段更新前次阶段状态。**只读回放通过，节点改为 `blocked`，未完成全工程验收。** 唯一同时满足 `ready` 和 `test_mode=offline` 的节点为 `P0-UPSTREAM-SYNC`。调度预览的 `--offline` 只表示不查询 Alma，不能据此把真机节点当成纯离线任务。

### 真实输入与签名对照

从 `profile73reuse/readback/build.json`（SHA-256 `bdcbe3660add00c8df6aa5183efd9a3dc4089b243000982678eb8fcbd677b432`）开始，验证 202 个基础输入、18 个间接头以及实验补丁和链接顺序文件。对 `profile73depth` 图形组件基底和四份差分逐项验摘要，用已固定的 `zstd` 输出到内存，五份文件与参考清单相符。参考主程序 / 驱动 CDHash 分别为 `2f52f94e62dab6fd06c121c7f7c65bf35cd052cd` / `ba4cc023452a3cba2e33ea9c9d41fce39fd92c65`。这是已有组件的差分读回，不能替代缺失的 `door-73depth` 整机原件。

本地证据根为 C 盘 `.local/gfx-work/yuanshen/`。每个场次逐项核对 `build.json`、`NativeAdrenoMetal.bundle/` 及 `offline-package/{manifest.json,manifest.sig,payload.tar.gz,receipt.json}`。用策略中的公钥验 Ed25519，流式核对每个归档成员的 SHA-256、字节数与模式，核对 Mach-O 代码页、资源封印、主程序和驱动身份以及构建和打包回执。用 `sparse` 收据检查实际 `tablecell` 包，按预期拒绝于 `code objects`。只用于来源复核，不替代发布与安装入口。

| 实验 | 控制场次 | 实验场次 |
|---|---|---|
| nohoist | `win-draw-offset-03` | `win-draw-nohoist-03` |
| indexfast | `win-index-offset-01` | `win-index-fast-01` |
| noubo | `win-render-offset-01` | `win-render-noubo-01` |
| hotorder | `win-render-offset-01` | `win-render-hotorder-01` |
| passpack | `win-pass-offset-01` | `win-pass-pack-02` |
| sparse | `win-sparse-offset-01` | `win-sparse-slots-01` |
| emplace | `win-place-pack-01` | `win-place-direct-01` |
| mrt | `win-mrt-place-01` | `win-mrt-wide-01` |
| blankcache | `win-blank-mrt-01` | `win-blank-cache-02` |
| tablecell | `win-cell-sparse-01` | `win-cell-table-01` |

两组共用 `win-render-offset-01`，共 19 份有效对照包。第 20 份 `win-blank-cache-01` 是[已停用的诊断版](../door-blankcache/REPORT.md)，签名有效并不代表适合上机。用现行补丁在内存还原缺少 `workspace()` 隐藏属性的旧版本，SHA-256 `4f9af2a20ac5268a086abd48135205d575c7cf36644f2f2a0022af830917c16e`，不改工作树。`hotorder` 仅改变链接布局，其他实验按控制组逐项核对唯一新增补丁。没有对这些实验补做真机计时。

- 20 份回执共有 4,448 条输入引用、231 个路径、232 个路径与摘要组合。现行 231 项中，144 项与 Git `HEAD` 对象一致、82 项来自锁定清单、2 项归档、2 项 Rust 收据、1 项驱动二进制。该集合内未归类 0，诊断旧摘要单列，未将 SDK 或整机来源计入。
- 复核共享 Rust 和 Turnip 构建记录、GPU 缓存键和 Metal 源标识。20 包共享 1 个 GPU 缓存键，12 个源标识，重复控制组的源标识稳定。未测冷暖缓存性能。
- 两次回放的依赖图摘要均为 `7f5b6bffa5cf4596c2cd9f9accf7c883a2ac44d0b42b6c5ba05bd79d029a3c12`，场次指纹表摘要均为 `5a1a26f7585c3d4ed7bc373fbee2e6943d80e7ab9d07a26ae296f90637ac45e8`。`--graph` 在校验成功后将清单写到标准输出末行，`inputs` 按路径、摘要列出消费场次，`builds` 依次记录构建收据摘要、主程序 CDHash、Metal 源标识、归档摘要。使用 `remote_rust.identity` 计算两表指纹，未提交原始采集。

### 本机巡检与异常恢复

新入口 `watch.py --local-only` 不联网、不创建或更新每日快照。对 325 个监控输入检查出 230 份补丁，无同内容重复。历史锁 124 份引用中 122 份一致、0 份缺失、2 份已修改，故严格比较预期退出 1。两项旧摘要均与 `d029805` 的 Git 对象一致，该提交与本次起点双向独有数为 0 / 155。`metal-layer-light.patch` 现行 SHA-256 为 `49d9770d78da9defd3d9cb33f86bc4449d88f7c1dec3c807b058681b6b5a375c`，`translator-elish-resources.patch` 为 `532f8c1e69b1d3fc3b87882f4e0eddf1b2a81536499234d60434ea115756d073`，均与实际组件输入吻合。保留历史锁，不用新版本冒充旧版本。

旧实现将缺少节点与分页信息的四个空连接当成成功空仓库。新增回归在旧实现复现重复分支、条数漂移、空尾页和重复游标漏检。现在按 GraphQL 总数校验每页，检查分支游标、唯一条目及 REST 回退后的实际数量。组织与搜索发现不接受缺项或变动总数。Mesa 同一查询内拒绝重复页，不同源码路径命中同一提交则合并。日常模式保留历史锁与当前摘要，两份快照文件都列出差异。锁定补丁缺失计入错误，修改或重复记录警告，不把依赖路径放入仓库重试队列。

上游专项 25 项、图形专项 9 项通过。残缺分页的模拟快照只产生 `error` 和 `recovered`，无误报删除。组织、GraphQL、REST、GitLab 故障和恢复使用内存样本，不是最新上游实测。两份本机副本均未发现旧 `.local/upstream/watch` 快照目录，没有生成虚构的在线基线。

```bash
export TMPDIR="$PWD/.local/win-draw-work" GIT_OPTIONAL_LOCKS=0
export PYTHONPATH=/mnt/d/workspace/git_repo/UniXNU-elish/.local/python-wsl
python3.12 -B scripts/upstream/test-profile.py
python3.12 -B sprints/20261218/upstream-gfx/test-review.py
python3.12 -B sprints/20261218/upstream-sync/replay.py --graph
python3.12 -B scripts/upstream/watch.py --local-only
python3.12 -B scripts/elish_disk.py --wsl-check /home/misaka/workspace/unixnu-elish-build
python3.12 -B scripts/elish-dag-dispatch.py next --offline P0-UPSTREAM-SYNC AUDIT SKU-UNSUPPORTED
```

### 剩余条件与队列

只读复测 `used=17358813518`、`limit=21474836480`、`peak=4294967296`、`allowed=false`，构建仍缺 178,944,334 字节（170.65 MiB）。未触发 WSL 构建或清理，没有新大文件、设备操作、串口、截图或恢复记录。原神 60 FPS 仍未通过。

在预留恢复、整机原件和合法上游访问条件具备后，需重新核对输入，从干净目录复建并验证签名、产物和缓存失效，完成 Windows 每日全量巡检与续查实测，才可签收。没有安装定时任务或改动认证。`AUDIT` 还有 12 个未验收依赖，`SKU-UNSUPPORTED` 仍受机型限制，未绕过这两项。其他可调度节点均需真机，不在此轮纯离线范围内。
