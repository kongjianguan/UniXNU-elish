# UniXNU Elish

Xiaomi Pad 5 Pro（`elish`）原生 iPadOS 17.7.11（`21H461`）移植的 Mac 工作区，保存文档、规格、发布检查脚本和实验记录。

- [工作区规则](AGENTS.md) 记录设备、构建、存储与发布边界。
- [工程计划](NEXT_DAG_PLAN.md) 记录节点依赖、验收条件和现有证据。机器可读来源为 [NEXT_DAG_PLAN.json](NEXT_DAG_PLAN.json)。
- [并行研发与现场测试设计](docs/research/elish-dag-overhaul-and-live-test-plan.md) 说明六个方向的推进顺序。[任务交接与实测手册](docs/cookbook/dag-execution-handoffs.md) 说明如何选择测试包、采集证据和登记结果。
- 用户在平板旁边准备配合时，使用 [elish-live-test](.agents/skills/elish-live-test/SKILL.md)。运行 `python3 -B scripts/elish-live-test.py list` 查看可测项目和缺少的前提。
- [架构](docs/architecture.md)、[子系统](docs/subsystems/README.md) 与 [运行度量](docs/cookbook/run_metrics.md) 记录实现和操作方法。
- [发布检查](.agents/skills/elish-release-preflight/SKILL.md) 和 [调试平板操作](.agents/skills/ipados-use/SKILL.md) 描述检查与真机流程。
- [Agent Notes](.agents/notes/README.md)、[规格](specs/) 与 [历史证据](sprints/) 保存决策、反馈与验证结果。大型镜像、供体缓存和原始真机日志保存在 Git 忽略的 `.local/`。

验证文档、计划和脚本时运行 `./scripts/check-docs.sh`、`python3 scripts/validate-dag.py` 与 `python3 scripts/test-gates.py`。
