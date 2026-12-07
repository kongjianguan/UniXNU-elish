# Agent Notes

Agent Note 保存会影响后续工作的决策、替代方案和验证要求。路径采用 `{lifecycle}/{class}/yyyy-mm-dd-topic-title.md`，日期是首次提出的日期。

## 生命周期与类别

- `proposed` 保存待决提案，`implemented` 保存已经交付的决策，`rejected` 保存仍有参考价值的否决记录，`archived` 保存冻结的已实现记录。
- 类别限于 `feature`、`bug-fix`、`simplification`、`architecture`、`process`、`testing`，分别记录功能、缺陷修复、简化、架构、流程和测试。
- 更新已有记录时保留决策动机。一个新决策完整取代旧决策时，保留旧记录独有的理由、验证条件及缺口，再修复引用。部分取代时保留两份文件并互相引用。

## 文件格式

前三行为 `# Agent Note: 中文标题`、空行与状态行。状态行使用 `Status: proposed`、`Status: implemented` 或 `Status: rejected — 单行理由`，与目录一致。归档记录保留已实现状态并追加 `Archived: YYYY-MM-DD`。

| 生命周期 | 必需的二级标题 |
| --- | --- |
| `proposed` | 问题、提案、考虑过的替代方案、验收标准、风险 |
| `implemented`、`archived` | 问题、决策、考虑过的替代方案、影响 |
| `rejected` | 保留提案的章节，状态行注明裁决 |

替代方案仅记录实际考虑过的选择和取舍。已实现记录用现在时说明交付的机制与边界。归档操作遵循 [归档规则](archived/AGENTS.md)。

运行 [文档检查](../../scripts/check-docs.sh) 验证记录。工作依赖和验收条件维护在 [工程计划](../../NEXT_DAG_PLAN.md)。
