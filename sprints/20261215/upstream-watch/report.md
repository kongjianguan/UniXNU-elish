# 上游检查恢复验证报告

## 当前状态

- 最后一次完整快照为 `.local/upstream/watch/2026-12-15T154002-0000.json`，包含 2942 个仓库、37068 个分支、518 个开放 PR、26 个缺失仓库，0 个错误、0 个警告；`.local/upstream/watch/latest.json` 与该快照内容一致。
- 本次未重跑整轮抓取。新增逻辑使用 13:32、15:20、15:40 三份真实快照离线回放，并用两个单仓库 GraphQL 请求核实字段与解析结果。
- 现有 LaunchAgent 为 `gui/501/local.elish.upstream-watch`，已注册，计划每天 09:00 在本地时区运行 `/opt/homebrew/opt/python@3.15/bin/python3.15 -B scripts/upstream/watch.py`，当前状态为未运行、运行次数 0。本次未修改调度配置。
- 实际部署命令为 `python3 -B scripts/upstream/install-daily.py`。回读命令为 `launchctl print gui/$(id -u)/local.elish.upstream-watch`。

## 抓取机制

- 发现来源包括 `UniXNU` 与 `elish-XNU` 两个组织的全部分页仓库、递归 fork 树，以及 `UniXNU`、`AdrenoMetal`、翻译器三类名称搜索。搜索受 GitHub 1000 条上限约束时按 `created` 日期递归分区，并在每个叶窗口核对返回数量。
- 仓库详情使用 GraphQL 批量查询，覆盖 100 个分支的游标分页、开放 PR、开放 issue 与 fork。PR、issue、fork 超过 100 条时回退 REST 全分页；REST issue 结果会过滤其中混杂的 PR。
- 分支头变化调用 GitHub compare 展开提交。接口失败、分页中断或结果截断时保留已取回的提交，补充分支头提交，并把原因写入 `warnings`。Mesa 使用 GitLab 的 `src/freedreno`、`src/compiler/nir`、`src/compiler/spirv` 路径过滤提交，并分页跟踪相关开放合并请求。`mesa/mesa` 会从 GitHub 查询集合中排除，GitLab 临时失败时进入 `error` 状态并保留旧快照。
- GraphQL 部分响应按别名拆分处理。仓库级错误进入 `failed`，字段级错误仅重试对应仓库，`NOT_FOUND` 进入 `missing`。组织发现、搜索发现、REST 或 GitLab 失败会保留旧值，并把暂时错误写入 `errors`、返回退出码 1。
- 缺失仓库若曾成功抓取则保留最后一次成功内容，状态写入 `status.state=missing` 与 `unavailable`，保留 `first_seen` 与 `last_success`，不阻塞快照写入和退出码。恢复后生成 `recovered` 变化。当前 26 个缺失条目均从未成功抓取，因此 `last_success` 为 `null`，`first_seen` 完整。
- 执行前使用 `scripts/elish_disk.py --dry-run --peak-mib 64` 做空间检查。`watch.lock` 使用非阻塞独占锁阻止任务重叠，并发进程返回退出码 2。

## 变化识别与修复关联

- PR 只比较编号、标题、头提交、目标分支和草稿状态。`updatedAt` 单独变化不再生成 PR 更新事件；issue 使用相同规则，只比较编号与标题，开放集合负责识别新增、关闭与重新打开。
- 上一个快照的分支头与已记录提交会预先进入去重集合。分支合并、快进或新建分支指向已观察提交时，只记录分支变化，不再重复生成提交新增。新建分支头早于上次检查水位时，也不计为新增提交。
- Mesa 主分支只输出路径过滤后的真实提交。未命中跟踪路径的主分支移动仅记录分支头更新，不再生成缺少标题与路径的占位提交。
- 依赖输入从 57 个扩展到 191 个，加入 `scripts/upstream/graphics.lock.json`、`scripts/upstream/patches/` 下的 79 个补丁与 54 个外置输入快照。`build_sources` 记录三个构建来源的固定提交、补丁路径、摘要与目标文件。
- `AdrenoMetal`、`Mesa`、翻译器及其父级匹配的变化带有 `fix_refs`，依赖变化若命中构建锁或补丁路径也带有对应 `fix_refs`。当前关联为 AdrenoMetal 17 条补丁记录、Mesa 30 条、翻译器 77 条。
- 规则补充 `mesa`、`kernel`、`bootstrap`、`atomic_private`、`sched_`、`macos`，使真实 Mesa 与内核提交可以关联到现有 DAG 节点。

## 验证结果

- 历史快照保留完整，13:32 的 1228 个仓库全部存在于最终快照，15:20 的 2850 个仓库全部存在。
- 最终快照保留 26 个缺失状态、0 个暂时错误与 0 个警告；26 个缺失条目均保留 `first_seen`。
- 真实快照离线回放中，15:20 至 15:40 的 4 条 PR 变化缩减为 2 条有效变化，即 `cyjin-yl/UniXNU-tb371fc#162` 草稿状态变化与 `mesa/mesa!47364` 头提交变化。Mesa 主分支更新保留，占位提交不再出现；`arzaanxeng/mesa` 新分支及其当日提交仍分别记录为分支新增与提交新增。
- 13:32 快照中已位于另一分支头的 `6b02ca6a745d3a524534b986be40b3775163b824` 命中预置去重集合。最终快照对自身重放得到 0 条变化与 0 条警告。
- 单仓库 GraphQL 查询中，`UniXNU/UniXNU` 返回 17 个分支、54 个开放 PR、21 个开放 issue，0 错误、0 警告；`UniXNU/AdrenoMetal` 返回 21 个分支、11 个开放 PR、0 个 issue，0 错误、0 警告。
- 新旧依赖输入比较得到 134 条新增与 4 条已跟踪文件修改，其中 80 条带有 `fix_refs`。详细结果见 `sprints/20261215/upstream-watch/resume-verify.json`。
- 本次没有执行新的完整抓取，因此最终快照尚未包含 issue 基线，也没有按新规则重新生成每日变化文件。下一次正常执行会写入 issue 基线，并记录上述新增依赖输入。
