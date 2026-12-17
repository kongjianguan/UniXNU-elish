# 组件热更新核查

## 结论

`gfx-budget03` 镜像的 `adrenoprobed` 包含 `hotupdate-status`、`hotupdate-begin`、`hotupdate-prepare`、`hotupdate-activate`、`hotupdate-commit`、`hotupdate-rollback`、`hotupdate-clean` 七个命令。策略文件包含 `elish-performance-app`，目标为 `live_application`，镜像 payload 包含已签名 `ElishPerformance.app`，版本为 1.0，构建号为 1，bundle CDHash 为 `d85ec710a1b53c7ba777bd77ef6dd21a392d8679`，可执行文件 SHA-256 为 `c4ca57ca5b9e60a871a72ab30d11ab381961154cabb686bc8b1cd73f4f9969db`。

通用热更新协议支持交换这个已签名应用 bundle，也具备文件哈希、代码签名、路径、版本和依赖检查。单组件更新在 `gfx-budget03` 中无法让新版本正常提供前台监测功能，`support_verdict` 为 `BLOCKED_BY_COMPANION_HASH_PINS`。

原因在配对服务 `elish-performanced`。该服务在构建时把应用的 CDHash 和可执行文件 SHA-256 写入 `EP_APP_HASH` 与 `EP_IMAGE_HASH`。运行时的 XPC 授权会核对应用进程 CDHash，`images()` 还会同时核对安装目录中的可执行文件和镜像内置 `/private/var/ngpu/apps/ElishPerformance.app/ElishPerformance`。服务启动时的 `Bootstrap.mm` 会校验源应用并重新写入安装目录。单独替换安装目录内的应用后，新进程可以启动，但无法通过采集服务授权，服务重启后旧应用还会被重新写回。

现有策略中的 `requires_installed` 只检查配对服务是否安装以及状态身份是否一致，无法表达上述构建时摘要绑定。客户端已增加 `companion_build` 与 `companion_binary` 检查，在 pins 不匹配时拒绝生成更新计划。`gfx-budget03` 当前的 1.0 应用与配对服务构建记录一致，客户端返回 `already-installed`，不会重复写入。工作区没有更高版本的已签名应用包，本轮没有执行版本升级、设备热更新或实际回滚。

`gfx-budget03` 镜像启动参数已有 `amfi_allow_any_signature=1`。客户端在计划中记录 `trust.existing_amfi_allow_any_signature` 为 `enabled`，并声明 `boot_arguments_modified` 为 `false`。本轮没有修改启动参数、AMFI 状态、entitlements、策略文件或系统权限。所有者 Ed25519 验签、`codesign --verify --strict`、代码标识符和 CDHash 固定校验保持启用。

## 失败恢复机制

`tools/adrenoprobed/ElishHotUpdate.inc` 的恢复流程包含以下步骤。

- **激活前备份** 读取旧应用的代码对象身份，复制旧 bundle 到备份目录，再验证备份身份与清单一致。
- **激活失败回滚** 原子交换后重新校验文件和代码签名，随后按 `app` 模式终止旧进程、通过 `openApp` 重启，最多尝试三次并检查新 PID 在约 1.2 秒后仍存活。健康检查失败时调用 `rollbackPendingRecord` 恢复备份并重启旧版本。
- **待提交超时** 激活成功后写入 `pending_commit`，默认提交窗口为 45 秒。超时回调根据状态是否匹配新身份决定完成提交或恢复备份。
- **启动恢复** 守护进程启动时扫描 `activating` 和 `pending_commit` 记录。状态已经匹配当前应用时完成提交，否则恢复备份、停止目标进程、清理 incoming 和备份，并写入 `rolled_back`。
- **手动回滚** `hotupdate-rollback` 同时验证当前版本和 `last_good` 身份，交换后重启并读回身份。重启失败时再次交换回当前版本。
- **回滚失败保护** 备份或读回校验失败时记录 `rollback_failed`，客户端报告 `manual_intervention_required`，不会继续覆盖应用。
- **清理保护** `hotupdate-clean` 拒绝清理处于 `activating`、`pending_commit`、`self_switching`、`self_pending` 或 `rollback_failed` 的活跃事务。

当前健康检查只确认新应用进程存活，无法发现新应用无法通过 `elish-performanced` XPC 授权的问题。客户端在发送任何更新命令前检查构建记录中的 `app_cdhash`、应用可执行文件 SHA-256、服务二进制 SHA-256 和服务身份，避免把进程存活误判为功能可用。

## 客户端改动

`scripts/elish-hotupdate/common.py` 保留原有打包、签名和校验接口，并补齐以下能力。

- 修正现有策略加载问题。真实策略中应用的 `code_objects` 使用 bundle 根路径，原实现会把它判定为不存在的文件路径并直接失败。
- 对清单长度、归档长度、文件数量、归档成员路径与模式实施上限检查，禁止符号链接和重复成员。
- 对解包文件逐个校验长度和 SHA-256，对归档总量实施上限检查。
- 从内存字节验证 Ed25519 签名，避免验签阶段直接信任未检查文件。保留所有者私钥权限与公钥策略一致性检查。
- 校验应用 `Info.plist` 的 bundle 标识符、版本、构建号、可执行文件名和可执行权限，限制 `Info.plist` 大小。
- 校验 `live_application` 路径必须位于 `/private/var/containers/Bundle/Application/<36 字符容器标识>/ElishPerformance.app`，拒绝路径穿越、规范化后不同的路径和错误前缀。
- 校验 `status` 的格式、所有者公钥标识、七个必需命令和 AMFI 状态字段。
- 校验 `requires_installed` 以及清单 `dependencies` 中的 SHA-256 和最低版本约束。
- 实现版本比较，拒绝降级，拒绝同版本不同内容，相同版本相同内容返回 `already-installed`。
- 增加配对服务构建记录与二进制身份检查。`elish-performance-app` 必须提供 `companion_build` 和 `companion_binary`，服务身份必须与 `status` 一致，应用 CDHash 与二进制 SHA-256 必须与配对服务构建时固定值一致。
- 增加恢复规划，分别输出 `complete_commit`、`wait_automatic_rollback`、`healthy`、`manual_intervention_required` 和 `not_installed` 等状态。
- 将打包和校验的磁盘预留由固定 64 MiB 调整为载荷两倍加 8 MiB 的估算值，仍由 `scripts/elish_disk.py` 执行配额检查。当前应用载荷约 1.10 MiB，实际临时目录峰值低于 2 MiB，配额预检通过。

`scripts/elish-hotupdate/client.py` 提供离线命令行入口，包含 `policy-check`、`pack`、`verify`、`app-check`、`plan` 和 `recovery`。该入口不调用设备工具，不修改安装器。

## 验证结果

`sprints/20261215/hotupdate/verify.py` 运行结果为 `PASS`，`support_verdict` 为 `BLOCKED_BY_COMPANION_HASH_PINS`。完整结果保存在 `sprints/20261215/hotupdate/verification.json`。

- 真实 `ElishPerformance.app` 打包成功，清单签名、Ed25519 验签、归档 SHA-256、逐文件 SHA-256、代码签名、bundle 标识符、版本 1.0、构建号 1 和回执校验全部通过。
- 当前 1.0 应用计划结果为 `already-installed`，配对构建记录中的 CDHash `d85ec710a1b53c7ba777bd77ef6dd21a392d8679`、二进制 SHA-256 `c4ca57ca5b9e60a871a72ab30d11ab381961154cabb686bc8b1cd73f4f9969db`、服务二进制 SHA-256 `82ac1406c5d654440831fd35e209178cebce9544468f08e4925be40336dc7d71` 及服务身份 `0ab57abb36dbca57b61f8e6430b9f3d6ffc25f1d66cd12bcf66455a3a2b862cc` 均通过核对。
- 12 个负例全部按预期拒绝，覆盖清单签名篡改、归档哈希篡改、逐文件哈希篡改、清单版本与 `Info.plist` 不一致、缺失配对构建记录、错误应用容器路径、路径穿越、缺失必需依赖、依赖哈希不匹配、依赖最低版本不满足、配对应用 CDHash 不匹配以及配对服务身份不匹配。
- 恢复状态矩阵覆盖实际未托管健康状态、待提交且状态匹配、待提交且状态不匹配、`activating`、`rollback_failed`、存在 `last_good` 的健康状态和事务标识不匹配。
- `gfx-budget03` 静态证据核对通过。镜像清单 SHA-256、报告 SHA-256、守护进程二进制 SHA-256、`ElishHotUpdate.inc` 与策略文件输入哈希、应用二进制 SHA-256 和 CDHash、服务二进制 SHA-256 及 CDHash 全部一致。
- `queue15-textures`、`queue16-reports`、`queue17-textures` 的请求记录分别为 6、2、25 条，热更新命令次数均为 0，因此这些队列没有提供真机热更新成功或回滚证据。

## 验证命令

完整离线核查命令如下。脚本会在 `.local/gfx-work/hot-resume/` 下创建临时目录，测试结束后删除该临时目录。

```sh
python3 -B sprints/20261215/hotupdate/verify.py
```

单独运行客户端检查命令如下。执行 `pack` 前需要确保输出目录不存在。

```sh
python3 -B scripts/elish-hotupdate/client.py policy-check
python3 -B scripts/elish-hotupdate/client.py pack --component elish-performance-app --artifact .local/scene-app/ElishPerformance.app --version 1.0 --build 1 --transaction hu-gfx-budget03-probe --output-package .local/gfx-work/hot-resume/pkg-performance --output sprints/20261215/hotupdate/package-receipt.json
python3 -B scripts/elish-hotupdate/client.py verify .local/gfx-work/hot-resume/pkg-performance --output sprints/20261215/hotupdate/package-verification.json
python3 -B scripts/elish-hotupdate/client.py plan .local/gfx-work/hot-resume/pkg-performance --status sprints/20261215/hotupdate/gfx-budget03-status-projection.json --app-info sprints/20261215/hotupdate/gfx-budget03-app-info.json --companion-build .local/scene-app/build.json --companion-binary .local/scene-app/elish-performanced --output sprints/20261215/hotupdate/plan-current-package.json
```

## 未验证范围

本轮没有连接设备，没有执行 `hotupdate-status`、`hotupdate-begin`、`hotupdate-activate`、`hotupdate-commit` 或 `hotupdate-rollback`，没有重启应用，没有构建新版本应用，也没有修改 `tools/`、内核、安装器或公共构建。`gfx-budget03-status-projection.json` 与 `gfx-budget03-app-info.json` 属于依据镜像清单、构建记录和既有 HIL 路径记录生成的静态规划输入，设备实时输出尚未采集。真实设备上的版本升级、XPC 授权失败、启动恢复和回滚仍需在获得设备授权后验证。
