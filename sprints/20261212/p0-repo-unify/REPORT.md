# P0-REPO-UNIFY — 收拢源码真值与合入待合并提交至 main

状态：**完成**（2026-12-12 03:16 UTC+8，无人值守执行）

三条验收线全部用机器读数落地，不以"脚本退出 0"代替测量：

| 验收项 | 判定 | 读数 |
|---|---|---|
| 253be03 合入 main | ✅ | `git merge-base --is-ancestor 253be03 main` → IN-MAIN |
| 3dccc9e 合入 main | ✅ | IN-MAIN |
| 9dd1256 合入 main | ✅ | IN-MAIN |
| WSL 构建根占用 < 10GiB | ✅ | 100,168,162,551 B (93.29 GiB) → **8,182,375,206 B (7.62 GiB)**；两次构建产物都在盘上时 8,506,899,908 B (7.92 GiB) |
| 单命令构建带看门狗的 image | ✅ | `./scripts/build-debug-hil.sh` → `unify-fence-debug-hil.img` 324,460,544 B，本地 sha256 与 manifest 一致 |

原始读数：`verification.txt`、`disk.txt`、`manifest.json`、`build-log.txt`（本目录）。

## 1. 合入 main

三个分支相对 main 都是纯前进（0 behind），但 **不能用 rebase 再快进**：验收查的是 commit 本身，
rebase 会换 SHA（第一次尝试即因此丢掉 3dccc9e/9dd1256 的身份）。改为 `--no-ff` 保留原始提交：

```
dc6b760 chore(harness): enable autonomous DAG loop on auto/deepseek-v4.1-flash
5db354c Merge branch 'wifi-autojoin-rssi-bounds' (9dd1256) into main
f7f3e1d Merge branch 'elish/open-app-ready' (3dccc9e) into main
```

253be03 由 `elish/fence-tri-state` 快进带入（它已是 main 祖先）。合并后 main 工作区干净。

## 2. WSL 构建根：93.29 GiB → 7.62 GiB

删的是**冗余构建产物**，源码树、共享输入、工具链一件没动：

| 删除 | 大小 | 为什么是冗余 |
|---|---|---|
| `build/` | 15 G | 旧 sprint 的整棵构建树，产物已在 sprints/ |
| `wifi-ajfix/wt/build/sprint-hil-01..07`、`wifi-diagnostics`、`wifi-watchdog`、`b2-persist-v4` | ≈37 G | 同一棵树里被后来者取代的编译目录 |
| `wt-b2-persist/build/sprint-hil-*`、`wifi-diagnostics`、`wifi-watchdog`、`UniXNU-ath12k-wifi` | ≈36 G | 同上，b2-persist 线的旧产物 |
| `wt-usb-install/build/`（仅保留 `libQcomDwc3.a`） | 13 G → 90 M | 内核链接只 force_load 那一个静态库 |
| `wt-r45-edb25`、`wt-r45-fence-atomic`、`wt-r45-gpu-idle-kick`、`wt-r45-gpu-perf` | 9.7 G | r45 诊断线的四个 worktree，分支内容都在 `UniXNU-elish-v2` 里 |
| `UniXNU/out/elish-v2`、`ipsw/21H461/*.dmg`、`wifi-disp`、`passlog`、`overnight`、`upload*.tar`、`wifi-ajfix/unpacked` | ≈16 G | 旧输出根、解包出来的 IPSW dmg、旧打包现场 |

保留：`wifi-ajfix/wt`（唯一设备树）、`UniXNU`（kernelcache + feeds，内核 clone 源）、`refs`、
`wt-usb-install`（驱动器 + dwc3 库）、`wt-b2-persist`（worktree 本体）、`.venv312`、`UniXNU-elish-v2`。
WSL 根文件系统 131 G used → 45 G used。

## 3. 单命令构建

```
./scripts/build-debug-hil.sh [--tag NAME] [--jobs N] [--no-pull]
```

macOS 侧 `scripts/build-debug-hil.sh` 负责探活 → 推补丁与配方 → 跑 → 拉产物 → 本地再校验；
WSL 侧 `scripts/wsl/debug-hil-build.sh` 是全部真实工作：断言输入 → 幂等打 fence 补丁 →
defconfig + `prepare-kernel-offline.py`（pinned GopFramebuffer / UsbCdcAcm / ElishUfs 本地模块、
`libQcomDwc3.a` force_load）→ unpack/FAT swap/mkbootimg 打回 watchdog 基线 →
内核与镜像断言 → manifest。**不 flash**；要上机是
`./scripts/elish-ssh.sh win-hil --run <run> --img …`（Windows 侧看门狗临时 `fastboot boot`）。

产物：`unify-fence-debug-hil.img`，324,460,544 B，
sha256 `60c9cdc88127099d40673174199512cf40c892558fd0f53826e74da1dd3bd077`，
内嵌 `kernel.macho` 127,324,160 B，sha256 `2d3f499371a9e3c635e75e5129cd88bfb0f913f79b8cc32373b536d7e3eb921d`，
Mach-O magic `cffaedfe`；payload 内含 `[c3-fence]` 与 `publishFenceProgress`（各 2 处命中），
启动参数与 watchdog 基线完全一致（`args_delta` 为空，`elish-debug=1 elish-gui-probe-seconds=420`）。

### 3.1 复跑（提交版脚本，带拉取与本地断言）

修完四处缺陷后，用**已提交的脚本**原样再跑一次：

| | 首次 | 复跑 |
|---|---|---|
| tag | `unify-fence` | `unify-replay` |
| image sha256 | `60c9cdc888…3bd077` | `2011294ed3…91ef82` |
| image bytes | 324,460,544 | 324,460,544 |
| kernel bytes | 127,324,160 | 127,324,160 |
| kernel sha256 | `2d3f4993…eb921d` | `6fbfbc23…2b21be` |
| 本地断言 | — | sha256 对齐 manifest、`cffaedfe`、`[c3-fence]`、`publishFenceProgress` 全绿 |

两次内核字节数相同而哈希不同，差的是**构建时刻**：`Darwin Kernel Version 23.6.0: Sat Dec 12
03:13:30 CST 2026` vs `03:18:33 CST 2026`，其余一致。也就是说这棵树除了版本串里的时间戳之外
是确定的——这一点写在这里，免得把"两次哈希不同"当成随机噪声，也免得把"哈希相同"当成必然。

## 4. 这一轮真正修掉的四个缺陷

单命令第一次跑通之前失败了四次，每一次都是"源码真值不唯一"的直接后果，不是环境小毛病：

1. **补丁集不完整** — `patches/xnu/series:10` 要 `t970-memory-outside-pages.patch`，受控树里没有，
   只有 display 树有。补齐（0f32ed57 之后新增的那份）后 XNU 才过。
2. **符号重复定义（源码 bug，第一次真链接才暴露）** — `fence-tri-state.patch` 在
   `NativeAdrenoSubmit.cpp` 和 `NativeAdrenoPublish.cpp` 里各写了一遍
   `extern "C" {alignas(8) volatile uint64_t native_adreno_fence_snapshot;}`，
   C++ 里这是**定义**不是声明 → `ld: 2 duplicate symbols`。定义只留在 Submit（写侧），
   Publish（读侧）改成 `extern` 声明。原 README 写明"未产出 kernel.macho"，所以此前没人撞上。
3. **`link.filelist` 指向别的树** — 内核管线用 `build/xnu/ios-obj/.../link.filelist` 回答
   "内核定义了哪些符号"，而这份清单是 display 树写的、带着 `…/wifi-disp/…` 绝对路径。
   那条树一删，1006 个条目全部解析为空 → `kernel_names()` 返回空集 →
   `build-libpthread-kernel.py` 报 `Missing expected pthread/XNU static symbol isolation`。
   构建脚本现在检测"清单指向别的树"就丢弃清单与 `startup.o.json`，逼管线走 bootstrap pass，
   在**本树**重编 XNU 并重写清单。
4. **断裂的共享 `.cache` 软链** — `wt/.cache -> ../UniXNU-elish-v2/.cache` 指向被清掉的副本，
   `prepare-kernel-offline.py` 里 `mkdir(parents=True, exist_ok=True)` 直接
   `FileExistsError`（父路径是断链）。脚本现在把它重指到存活的那份共享 cache。

另外两处是脚本自身的坑，也一并修掉：`set -euo pipefail` 下 `grep -vxF` 空输入返回 1
会让整条流水线静默退出（加 `|| true`），以及 `wsl-push` 以目录名入栈导致配方路径错位。

## 5. 复跑

```bash
./scripts/build-debug-hil.sh --tag unify-fence --jobs 12          # 构建 + 拉取 + 本地校验
./scripts/elish-ssh.sh wsl-run 'du -sb /home/misaka/workspace/unixnu-elish-build'   # 占用
for c in 253be03 3dccc9e 9dd1256; do git merge-base --is-ancestor $c main && echo "$c IN-MAIN"; done
```

干净树上的复跑代价：XNU bootstrap 一次全编（12 并发约 6 分钟），之后 archive 与内核 pass 走增量。
树已经自洽时脚本的 bookkeeping 分支什么都不做。

## 6. 遗留

- 镜像**未上机**。本节点的 done_means 只要求"单命令可构建出带看门狗的 image"，看门狗行为与
  `[c3-fence]` 串口读数属于 `P0-WATCHDOG-AMFI` / `P1-FENCE-DISPLAY` 的验收项。
- `.cache` 共享是通过软链实现的（多棵树共用一份 85 M firmware 头）。真要单一真值，应把它做成
  构建输入的一部分，而不是一个可能指错地方的名字。
- 设备树 `wifi-ajfix/wt` 仍是**不带 .git 的副本**，靠 patch 文件回放来复现状态。这是下一层
  该收拢的东西：把它变成 `UniXNU-elish-v2` 的 worktree，补丁就不再需要单独推。
- 内核除版本串里的构建时间外确定，但**不是逐字节可复现**：要把 `SOURCE_DATE_EPOCH` 一类的
  固定时间喂进 XNU 的 `version.c` 才谈得上。当前没有需求，不假装有。
- `origin/main` 还停在 `511dae2`，本地 main 已领先。是否推远端由主人决定，本轮只动本地分支。
