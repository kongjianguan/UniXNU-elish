# R45 900 秒调试镜像源材料

宿主驱动基于 `182404643ac38ee302ab0b47cd5eac5d2e724024`。设备端仅在 `elish-r45-watchdog=1`、`elish-debug=1` 和 `elish-gui-probe-seconds=900` 同时成立时启用 900 秒档位。给出专用参数时，任何其他取值触发原有的启动失败机制。未选择该档位时，原有的 30–600 秒范围及零值语义保持原样。APSS 硬件看门狗的喂狗机制和超时复位路径保持原样。

## 构建输入和应用顺序

1. 在 `build/sprint-hil-45-metrics-900` 准备独立构建目录。复用 `ee09ea8ca53fee84c8ae0944ab54f69999084520:sprints/20261208/hil-run45-metrics/` 的 `build/` 脚本和补丁，以及该次构建保留的 Run 26 基线、其他供体、图形和调试守护程序输入。`build/` 内的脚本放在独立构建目录的根部。在该目录执行 `git apply --check --whitespace=error`，再执行 `git apply --whitespace=error`，输入均为本包的 `r45-build-watchdog-900.patch`。在 Mac 本地嵌套目录复验时，用指向副本父目录的 `GIT_CEILING_DIRECTORIES` 阻止 Git 向上发现外层工作树。受保护源码、旧工作目录和签名供体保持只读。
2. 将 `elish-ufs-r45-watchdog.patch` 放到独立构建目录的 `inputs/`。`bash run44-wsl.sh kernel` 在历史内核补丁之后核对 `ElishUfs.cpp` 的原始 SHA-256，应用此补丁，再核对应用后的 SHA-256。`evidence/kernel-build-receipt.json` 的 `sources["ElishUfs.cpp"]` 记录实际编译输入的哈希。构建前后按项目规则运行状态门禁。
3. 用归档入口核对图形和守护程序输入，按原签名流程准备签名制品。运行 `bash run44-wsl.sh fingerprints` 后，为新内核生成 `inputs/reviewed-fingerprints.json`。归档 `fingerprint-review` 入口需要旧参考内核 `tmp/run45-v1/kernel.macho`，SHA-256 为 `28588960503772737dd8c90cf034ae082ded7e92e9d6285ab761bc77d7cf758d`。它也能从旧参考镜像提取该内核，但要求旧镜像 SHA-256 为 `4686c6c389108827206671188a33fe23083a243b25f089da1b99aa30810eba15`。构建方须提供其一，并保留新内核的指纹与反汇编对照；旧指纹回执绑定旧内核。
4. `bash run44-wsl.sh pack` 只生成 `images/elish-v2-b2-persist-v4-sprint-hil-45-metrics-900-debug-hil.img`，使镜像启动参数和 `release-recipe.toml` 都选择 900 秒档位。候选 `elish-hil-run=b2da7a0000000459`。打包器将内核补丁的路径和哈希纳入封闭补丁清单和构建回执，并绑定打包脚本、内核构建回执和应用后的源码哈希。
5. 用当前候选的正式校验器运行 `bash run44-wsl.sh stage1 gate-tools/verify-release-invariants.py`。Stage 1 核对镜像里的参数、内核标记和完整补丁清单。运行 `bash collect-run45-evidence.sh` 汇集构建材料。然后用完整 `tier_2` 流程执行 `pre_review`、独立 Stage 2 和 `pre_boot`。本包属于源材料，构建和发布状态须由实际制品与对应阶段的回执填写。

## SHA-256 绑定

| 输入 | SHA-256 |
| --- | --- |
| Run 26 基线镜像 | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` |
| 归档 `ElishUfs.cpp`，与 `ee09ea8` 的内核构建回执一致 | `582dec973004061757e9f48275e962b0f5b426c351b745d8dfa5046a4df0bfaf` |
| `elish-ufs-r45-watchdog.patch` | `8013fc7d45feaaef30ab4135d014638906435935d3c13518240c5b7b93d89cc3` |
| 应用补丁后的 `ElishUfs.cpp` | `6953e6f5830ae7c6b0695b1349ff85220eb7b816698d9f3a2f40bd02c8cccbf4` |
| `r45-build-watchdog-900.patch` | `e0451ef8c127ee9e965165b80d5e532eb8e34852b26e270993d4e04a75ea920f` |

构建方记录本包的 Git 提交与审查基线，补齐实际的内核、镜像、配方、`build-receipt-debug-hil.json`、`pack-receipt.json`、Stage 1 报告和 `invariants-receipt.json` 的 SHA-256。审查交接附完整 `patch-root` 和新的指纹复核记录。

R45 宿主运行器和驱动使用 900 秒预算，其中开机与准备 200 秒、同一窗口连续滚动 600 秒、关窗与静默 25 秒、安全余量 75 秒。设备计时从 GUI 探针启动计算，宿主计时从 Windows 运行锁记录计算。后续真机证据须分别核对这两个时间点。
