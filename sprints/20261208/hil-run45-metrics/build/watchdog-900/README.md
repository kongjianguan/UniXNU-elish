# R45 900 秒调试镜像源材料

宿主驱动基于 `182404643ac38ee302ab0b47cd5eac5d2e724024`。900 秒档位要求 `elish-r45-watchdog=1`、`elish-debug=1` 和 `elish-gui-probe-seconds=900`。根设备发布前同步映射 APSS 寄存器并确认启用值、bark 和 bite 的回读。成功后将映射的持有权交给 GUI 探测线程。映射、回读或线程创建失败会记录原因并请求 PSCI `SYSTEM_RESET`，如果固件返回则触发内核 panic。探测线程每 3 秒喂狗，到期配置短周期复位。

## 构建输入和应用顺序

1. 在 WSL `build/` 下准备独立构建目录。使用冻结提交中 `sprints/20261208/hil-run45-metrics/` 的脚本和补丁，并复用 Run 26 基线、归档供体、图形和签名输入。`build/` 内的脚本放在独立构建目录的根部。在该目录执行 `git apply --check --whitespace=error`，再执行 `git apply --whitespace=error`，输入均为本包的 `r45-build-watchdog-900.patch`。在 Mac 本地嵌套目录复验时，用指向副本父目录的 `GIT_CEILING_DIRECTORIES` 阻止 Git 向上发现外层工作树。受保护源码、旧工作目录和签名供体保持只读。
2. 将 `elish-ufs-r45-watchdog.patch` 放到独立构建目录的 `inputs/`。`bash run44-wsl.sh kernel` 在历史内核补丁之后核对 `ElishUfs.cpp` 的原始 SHA-256，应用此补丁，再核对应用后的 SHA-256。`evidence/kernel-build-receipt.json` 的 `sources["ElishUfs.cpp"]` 记录实际编译输入的哈希。构建前后按项目规则运行状态门禁。
3. 用归档入口核对图形和守护程序输入，按原签名流程准备签名制品。运行 `bash run44-wsl.sh fingerprints` 后，为新内核生成 `inputs/reviewed-fingerprints.json`。归档 `fingerprint-review` 入口需要旧参考内核 `tmp/run45-v1/kernel.macho`，SHA-256 为 `28588960503772737dd8c90cf034ae082ded7e92e9d6285ab761bc77d7cf758d`。它也能从旧参考镜像提取该内核，但要求旧镜像 SHA-256 为 `4686c6c389108827206671188a33fe23083a243b25f089da1b99aa30810eba15`。构建方须提供其一，并保留新内核的指纹与反汇编对照；旧指纹回执绑定旧内核。
4. `bash run44-wsl.sh pack` 生成 `images/elish-v2-b2-persist-v4-sprint-hil-45-metrics-900-fail-closed-debug-hil.img`，镜像启动参数和 `release-recipe.toml` 均选择 900 秒档位。候选 `elish-hil-run=b2da7a000000045a`。打包器将内核补丁的路径和哈希纳入封闭补丁清单和构建回执，并绑定打包脚本、内核构建回执和应用后的源码哈希。
5. 用当前候选的正式校验器运行 `bash run44-wsl.sh stage1 gate-tools/verify-release-invariants.py`。Stage 1 核对镜像里的参数、内核标记和完整补丁清单。运行 `bash collect-run45-evidence.sh` 汇集构建材料及各阶段的 `mounts-<phase>.txt`。保存本轮原始状态 JSON，用同一份状态执行并保留 `tier_2 pre_review` 与独立的 Stage 3 验前输出、退出码和 JSON 回执。通过 `pre_review` 后交给 Alma 独立审查，并将裁决绑定在后续 `pre_boot`。

## SHA-256 绑定

| 输入 | SHA-256 |
| --- | --- |
| Run 26 基线镜像 | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` |
| 归档 `ElishUfs.cpp`，与 `ee09ea8` 的内核构建回执一致 | `582dec973004061757e9f48275e962b0f5b426c351b745d8dfa5046a4df0bfaf` |
| `elish-ufs-r45-watchdog.patch` | `6bb831b742c8404fb279633b3085efe18c5ea909929041fb43215f937f303401` |
| 应用补丁后的 `ElishUfs.cpp` | `74ab69ad7245da852ef2323527fa76167059d440f49fc243cee60fefca88ea6f` |
| `r45-build-watchdog-900.patch` | `dd5009891ddd12551d9a2a7039b0ab4847b0c2e553d83a8d49b2b568c768612f` |

构建方记录本包的 Git 提交与审查基线，补齐实际的内核、镜像、配方、`build-receipt-debug-hil.json`、`pack-receipt.json`、Stage 1 报告和 `invariants-receipt.json` 的 SHA-256。审查交接附完整 `patch-root` 和新的指纹复核记录。

R45 宿主运行器和驱动使用 900 秒预算，其中开机与准备 200 秒、同一窗口连续滚动 600 秒、关窗与静默 25 秒、安全余量 75 秒。设备计时从 GUI 探针启动计算，宿主计时从 Windows 运行锁记录计算。后续真机证据须分别核对这两个时间点。

连续运行须在终端内用 `--evidence-dir` 指定工作树 `.local/` 中的新目录。窗口打开前，操作者根据两张截图确认目标页面及一次验证滑动的实际效果。验证滑动发生在窗口之外。窗口关闭或失败后，驱动在现有截止时间内尽力保存 launchd 状态、统一日志、内核日志及本轮 crash/Jetsam 报告，缺件原因记录在 `exit-evidence/collection.log`。Windows 运行器独立负责 Fastboot 返回和暂存清理。
