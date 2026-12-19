# 方案 B：双仓对齐、WSL 缺口回收与构建/实测链路

- 日期 `20261219`。范围：双仓对齐、WSL `wsl_build` 170.65 MiB 缺口、`build-debug-hil.sh` 与真机采集链路。
- 主工作树 `D:\workspace\git_repo\UniXNU-elish`；scratch `C:\Users\he\.config\alma\scratch\UniXNU-elish`。
- 未执行 `fastboot flash`；未启动新的真机窗口。方案 A 的 GPU/CPU 深挖内容保持原样，未改动。

## 双仓对齐

- 主仓从 `88144ab714fcaccd9fc2a7bf958c58b0b58663bd` 本地快进到 `9a21f05a2ef5b0a577bb62c1da12a954de1f3067`：通过 `git fetch` scratch 的 `main` 合入 37 个提交（含 `9a21f05`、`00f6f1d`、`aa75acd` 等）。此前直连 `origin` 的 `git fetch` 因 `github.com:443` 超时未更新 `origin/main`，本地 `origin/main` 仍为 `88144ab`。
- 主仓工作区保留另一个 agy 会话未提交的 3 个脚本修改，未覆盖、未暂存：`scripts/elish-clean.py`、`scripts/elish_disk.py`、`scripts/simulate-elish-disk.py`（`git diff --stat`：3 files, +966/-159）。
- 从 scratch 合入主仓的已完成内容：
  - `sprints/20261218/door-slotmask/live.py`（16,483 B，SHA-256 `0edde902a9281eb6f9339807042e3d53fb9f8d3712bfaa6491a12fbc93d82bdf`），slotmask/offset 对照机器复算脚本；`py_compile` 与 `--help` 通过。
  - `sprints/20261219/live-upstream-win73sm01/`（`REPORT.md`、`results.json`、`session.json` 及 `.local/` 31 份证据，17,235,816 B）与 `sprints/20261219/live-upstream-win73base01/`（29 份证据，15,302,770 B）。复制后按 `results.json` 逐项复算 `session_sha256` 和全部 evidence SHA-256，全部一致。
  - 为保持主仓可复核，复制以下被 `.gitignore` 忽略的 `.local` 证据（不提交）：`.local/images/gfx-win73-offset-03`（200,190,146 B）、`gfx-win73-slotmask-03`（200,191,867 B）、`.local/gfx-hil/win73*`（8 场）、`.local/gfx-work/yuanshen/win-*`、`.local/win-draw-work/sm01`（2,915,233,511 B）、`.local/win-draw-work/trace73-01`（181,162,931 B）以及 `.local/hil-queue/win73*.json`。主仓 `.local` 约 13.6 GB → 19 GB，低于 68 GiB 配额与 54.4 GiB 预警线。
- 未合入、仍属方案 A 会话进行中的 scratch 内容（已标明，未改动）：
  - `sprints/20261219/door-fp16/`
  - `drivers/AdrenoMetal/bridge/translator-a650-fp16.patch`
  - scratch 工作区对 `sprints/20261218/door-trace/analyze.py` 的未提交修改
  - 说明：`scripts/wsl/door_inputs.py` 的 `reserve()` 仍要求 `ROOT` 位于 `/mnt/c`（C: 本机打包），`live.py` 复跑仍绑定 C: 工作区；代码与结果已回主仓，该复跑限制留待后续统一。
- 失效项：scratch 未发现额外失效的已跟踪改动；其他 `.local` 历史目录未复制、未删除。

## WSL 170.65 MiB 缺口

- 清理前 `wsl_build`：17,358,813,518 B（16.17 GiB），上限 20 GiB（21,474,836,480 B），4 GiB 构建预留（4,294,967,296 B），缺口 178,944,334 B（170.65 MiB）；`.local/disk-disposable.json` 不存在，无已登记候选。
- 受保护大件未动：`hil-pack` 12,710,174,345 B、`elish-cargo-ba78601ebcff239d` 2,394,763,389 B、`elish-replay-cache` 1,089,996,825 B、`hil-images` 412,273,958 B。
- 实际只删除一份非唯一副本：
  - WSL `/home/misaka/workspace/unixnu-elish-build/build/hil-pack/as1-appsync-debug-hil.img`，199,307,264 B。D 盘 `.local/images/as1/as1-appsync-debug-hil.img` 同大小且 SHA-256 同为 `6d4d613a374abf97944551d1ca504802e98351832cc3293485ba41d6df5358be`，两文件交叉核对均为 nlink=1；manifest、日志、报告及其他镜像全部保留。
  - 另在本轮构建拉回并复核 D 盘 `planb1219a-debug-hil.img`（SHA-256 `16ee2987970d960ea35dbb72f78b0e62bf6449d0a324b4e45df6664996c46fb3`）后，手工删除 WSL 同名副本（199,307,264 B），保留 WSL 的 manifest/log/xnu.series。
- 清理后 `wsl_build`：17,159,522,366 B（15.98 GiB）。
  - `python3 -B scripts/elish_disk.py --wsl-check /home/misaka/workspace/unixnu-elish-build` → `allowed: true`、`deficit: 0`、`used: 17159522366`。
  - `bash scripts/build-debug-hil.sh --no-pull --dry-run` → exit 0，`blocked_by: []`，`mac` / `wsl_build` / `vhdx` 均 `allowed: true`；相对 4 GiB 预留余量 20,346,818 B（19.4 MiB）。
  - 未调整任何配额边界。

## 构建与实测链路

### 构建

- 清理缺口后实际运行 `bash scripts/build-debug-hil.sh --tag planb1219a --jobs 12`（exit 0，未 flash），产物 `.local/images/planb1219a/`：
  - `planb1219a-debug-hil.img` 199,307,264 B，SHA-256 `16ee2987970d960ea35dbb72f78b0e62bf6449d0a324b4e45df6664996c46fb3`，与 manifest 一致。
  - `planb1219a.manifest.json`：基线 `usb-edb25-188m-boot-watchdog-debug-hil.img`（`643ad5d9...`），启动参数含 `elish-gui-probe-seconds=900`、`elish-r45-watchdog=1`；`planb1219a.build.log`。
  - 内核 `kernel.macho` 127,741,952 B，SHA-256 `a0459a92172db6a5a4ef158fda638756e93f9d999ae66f0d8a4c90e30c919b42`，magic `cffaedfe`；`adrenoprobed` SHA-256 `95cfa83ad076b61d85663014fa0233f1dbcf7f7eca317671d6ad124577c34ab9`，CDHash `f5a57c6b44a7fd6363388c5102b66b58a04f9617`；验包命中 `[c3-fence]`、`publishFenceProgress`、`[elish-fairplay] registered`。
- 本轮修改 `scripts/build-debug-hil.sh`：默认拉回路径验证本地镜像后（非符号链接、SHA-256 与 manifest 及本地文件一致），自动删除 WSL 中同 tag 的 `-debug-hil.img` 副本，避免下一次构建因 19.4 MiB 余量不足再次卡在 `wsl_build`；`--no-pull` 与校验失败路径不删除。验证：`bash -n` 通过；`--no-pull --dry-run` 通过；在 WSL 用临时文件合成复跑清理片段，摘要匹配时删除，摘要不符时 exit 1 且保留文件。补丁后未再跑全量构建，以免打断方案 A 正在进行的 WSL 计量窗口。

### 实测链路预检与剩余阻塞

- 设备当前 `551038f4 elish 18d1:d00d`（fastboot）；`bash scripts/elish-status.sh --gate --require-clean-hil` 返回 `ELISH_GATE PASS`。
- 从主仓执行 `python3 -B scripts/elish-live-test.py preflight upstream --img .local/images/gfx-win73-slotmask-03/gfx-win73-slotmask-03-debug-hil.img --json`：`go=true`、`missing=[]`、`ready=["P0-UPSTREAM-GFX","P0-UPSTREAM-CORE"]`、`fastboot_host=win`；镜像 `watchdog_seconds=900`、SHA-256 `6efbb118c1b39334a0ec473596d88f7411603c5a65842aaf58913e16a5c4de82`，manifest/report/recipe 摘要匹配；`hil.staging=clean` 且锁均 free；配额 mac 18.61 GiB / wsl_build 15.98 GiB / vhdx 150.41 GiB。
- `python3 -B scripts/elish-hil/run.py status` 正常列出 8 个队列任务（`win73sm01 captured`、`win73base01 blocked` 等）；`bash scripts/elish-ssh.sh win-hil --run planbcheck --img .local/images/gfx-win73-slotmask-03/gfx-win73-slotmask-03-debug-hil.img --max-seconds 900 --dry-run` 正常输出暂存、看门狗调用与 `elish-status` 门禁步骤。
- 未实际启动新的真机窗口，原因均为可核实阻塞且未绕过：
  1. 主仓当前有另一个 agy 会话未提交的 3 个已跟踪脚本修改；`scripts/wsl/windows_hil.py` 的 `check_run()` 要求 `git status --porcelain --untracked-files=no` 为空，需该会话提交后再执行正式 `win-hil`。
  2. `build-debug-hil.sh` 直接产出的 `planb1219a` 缺少 Stage 1 的 `report.json`、`release-recipe.toml`、`build-receipt.json`，且基线为 `usb-edb25...` 而非 `p2-v11`，不能通过 `inspect_image()` / `elish-hil prepare()`。方案 A 改造上机时走 `scripts/build-performance-kernel.sh <kernel-tag>`（内部调用 `build-debug-hil.sh --no-pull` 并产出 kernel tag 的 manifest/xnu/source/provenance）→ `drivers/AdrenoMetal/bridge/build-display.sh --tag <gfx-tag> --kernel-tag <kernel-tag> --watchdog-seconds 900` → `elish-live-test.py scaffold` → `elish-hil/run.py add/run` 的链路。
  3. 设备已就绪、HIL 锁空闲；未执行 `fastboot flash`。

## 真机结果（本轮对齐）

- `win73sm01`（`gfx-win73-slotmask-03`）：`P0-UPSTREAM-GFX` **FAIL**。开门窗口 302.415995 s、7794 帧、25.772 FPS（1% Low 17.342，0.1% Low 14.075），26 步、2560×1600 / 1638×1024 / 819×512 四倍采样；温控档 5 有 3706 个间隔、25.718 FPS、GPU 均值 29.515 ms；自动归还；未达到连续 300 秒稳定 60 FPS，未进入游戏世界。
- `win73base01`（`gfx-win73-offset-03` 同批 offset 对照）：`P0-UPSTREAM-GFX` **FAIL**。窗口 26.025 FPS；串口最后 `t=897` 未收到到期行，严格检查失败，队列 `blocked`；`t=207` 有 1218/1216 异常；自动归还已核实。
- 证据：`sprints/20261219/live-upstream-win73sm01/`、`sprints/20261219/live-upstream-win73base01/` 及其 `.local/`；原始场次 `.local/gfx-hil/win73sm01/`、`.local/gfx-hil/win73base01/`；镜像与 Stage 1 在 `.local/images/gfx-win73-slotmask-03/`、`.local/images/gfx-win73-offset-03/`。
- `NEXT_DAG_PLAN.json` 中 `P0-UPSTREAM-GFX` 保持 `ready`，未标记 `done`。

## 校验

- `python3 -B scripts/validate-dag.py` → `DAG PASS (50 nodes, Markdown synchronized)`。
- `bash scripts/check-docs.sh` → `DOCS PASS`。
- `bash scripts/build-debug-hil.sh --no-pull --dry-run` → exit 0，`blocked_by: []`。
- `python3 -B scripts/elish-live-test.py preflight upstream --img .local/images/gfx-win73-slotmask-03/gfx-win73-slotmask-03-debug-hil.img --json` → `go=true`。

## 本目录 hook 清理

- 按用户要求删除 `.agents/hooks.json` 与 `.codex/hooks.json`，并清理由旧 hook 产生的
  `.local/elish-hook-state/quota-cache.json` 和空目录；`.git/hooks/` 中 Git 自带
  `*.sample` 保持不动。
- 同步更新门禁清单：`scripts/elish-preflight-stage3.py` 的 `GATE_SCRIPTS` 移除
  `.agents/hooks.json`、`.codex/hooks.json`；`scripts/test-gates.py` 删除依赖 hook
  配置的解析测试，并将子目录未跟踪门禁文件负例改为 `scripts/wsl/host.sh`。
- 复验：`python3.12 -B scripts/test-gates.py -k test_tier0_baseline_and_complete_gate_scripts`
  （WSL）通过；全仓 `rg` 已无 `.agents/hooks.json` / `.codex/hooks.json` 残留引用。
