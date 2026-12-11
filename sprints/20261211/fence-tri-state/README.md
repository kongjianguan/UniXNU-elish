# fence 0 二义性 → 三态

状态：**代码与验证完成，未上机、未产出 kernel.macho**（构建机 `/opt/unixnu-linux` 本轮不可达）。

- `analysis.md` —— 链路图（file:line）、上次故障分类、三态修法、上机实验判定表。副本，权威版在
  `.local/dag-bangdream/analysis/fence-tri-state.md`。
- `fence-tri-state.patch` —— `-p1`，打到 `drivers/Adreno650/`，`+122 / -15`，9 个 hunk。

## 一句话

失败提交里 `NativeAdrenoPublish.cpp` 的 `if(!snapshot)return false;` 把"publish 了但还没提交"（冷启第一屏）
判成 unknown，而显示侧唯一消费者 `gpuWrote`（`NativeLegacyDisplay.cpp:435`）对 unknown 只有 200 µs 重问、
没有超时也没有 CPU 兜底 → 第一帧永不退休 → 看起来就是内核起不来。

## 三态

| 状态 | 条件 | 读侧回答 |
|---|---|---|
| NeverPublished | `!g.published` | unknown（显示走 CPU 拷贝） |
| PublishedNotSubmitted | word == 0 | **known (0,0)**，立刻放行 |
| Submitted | submitted >= 1 | known，等 retired 追到目标 |

写侧单调、永不清零（含 `recover()`），所以 0 只有一个意思。

## 复跑验证

```bash
cd .local/dag-bangdream/fence-tri-state-harness
python3 syntax_check.py     # 驱动里那三个函数的真文本 -Wall -Wextra -Werror 通过
clang++ -std=gnu++17 -Wall -Wextra -Werror -O2 -o fence_state_model fence_state_model.cpp && ./fence_state_model
python3 verify_mirror.py    # 模型不漂移 + 4 个已知缺陷模式确实不在
```

## 上机就看一行

`[c3-fence] t=4s reads/s=<R> s0=<a> s1=<b> bad=<c> sub=<x>/<y> pub=<n> refused=<m>`

`reads/s` 个位数到几十 = 对了；≥1000 = 200 µs 轮询打转（失败版的指纹，模型里实测 5000/s）；
`bad` 或 `refused` 非 0 = 单调不变量破了，停机。

## 未决

- kernel.macho 未产出（见 `analysis.md` §4.2 的构建机命令）。
- 假设 A1（客户端不会在 `submit()` 返回前把该帧 surface 交给显示）需上机用 `bad` 恒 0 确认。
- `elish_ramoops_log` 在本 addon 的链接未在构建机上验证过（`package/GpuProbe.cpp` 同 target 已用同一符号）。
