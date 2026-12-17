# docs/overnight —— 过夜交付与证据（2026-12-12）

原始素材原本全在 `.local/dag-bangdream/`，**在 `.gitignore` 里，随时可能被清理**。
这里是抢救后的、自足的副本：

| 文件 | 内容 | 行数 |
|---|---|---|
| `DELIVERY-20261212.md` | **主文档**：目标 vs 实际、实测数字表、今晚真解决了什么、未解决+卡点、下一步排序、可信度声明 | ~250 |
| `REDTEAM-SUMMARY.md` | 五支红队 **83 条**发现（A10 / B13 / C9 / D21 / E30），每条一句 + 置信度 | ~200 |
| `EVIDENCE-RAW.md` | 关键 raw 日志**逐字**摘录：黑屏出帧、20 fps 滑动、触摸、WiFi、灭屏、pass 计数、闸门凭据 | ~230 |

## 怎么读

1. 只有 5 分钟：读 `DELIVERY-20261212.md` 的 §0（三句话）+ §1（验收 5 条）。
2. 要核对某个数字：先看 §2 的"来源"列，再到 `EVIDENCE-RAW.md` 找原始行。**找不到原始行 = 未验证。**
3. 要接着干：读 §5（下一步排序，第 0 项是改一行 boot-arg）。

## 三条不可忘的边界

- **五条验收零条达到**，最好的是桌面滑动 20.0 fps（目标 110）。
- 今晚的代码成果**几乎全在分支上**（`fix/p0-tool-trust` / `elish/invariants-asserts`），main 没有；
  `feat/perf-harness` 只有 5311 行计划，**没有实现文件**。
- 三个测量工具（hotswap / matrix / fidelity）的假 PASS 已修，但**一次真机都没跑过**；
  所以本文的任何结论都没用它们的 VERDICT。

## 已知缺口的诚实记录

- `analysis/wifi-msi-rootcause.md` 在素材清单里被点名，磁盘上是 **0 字节占位**。
- `tools/perf.sh`、`tools/patch_storeaction.py` **不存在**（清单点名 ≠ 实物存在）。
- `17.9 fps`（桌面空闲）是用户口径，全仓 + `.local` 搜 `17.9` **无命中** → 标未验证。
