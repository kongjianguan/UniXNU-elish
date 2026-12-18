# 原神 7.3.0：索引绘制单变量整机对照

2026-12-18，打包提交 `4451cb7caaef9e6ed3e3251a612ebcf259598c63`。延续 [Windows 实机逐步骤回放](../door-trace/REPORT.md)。实测 offset 在温控档 5 的索引绘制批次估算为 16.661 毫秒/帧。验证对象是 [indexfast](../door-index/REPORT.md) 的直接索引绘制排队路径，不改变图形规格、前导提升、调度或温控。普通命令从 96 缩至 64 字节的静态结果不能当作帧率收益。

## 配对和来源

`scripts/wsl/door_image.py --experiment indexfast` 只接受 `win-index-offset-01` 和 `win-index-fast-01`，构建回执 SHA-256 分别为 `b5c284c5908133f63dec0ae1dfc739afa4247d9cf4be7b42bf04a426f6d64173` 和 `ed39047bf2646b294239b6c67e8259bda584bce1df7be703c6d89ec51f417894`。控制组与此前 `win-draw-offset-03` 的签名身份不同，不互换回执。两组编译器、Rust、Turnip、基底相同，只多 `metal-render-indexfast.patch`；签名包仅 Metal 主程序、构建描述和资源签名不同。完整 FAT 仅有附加包和信任缓存改变。`door73at` 独立重放 6/6，服务 135 项，内核 SHA-256 `ff0b763720ef74a78d2a89486247c85e113d6fc7bf1efd865f6660c7f172edbe`，R45 900 秒。

以下为 C 盘仓库新增的两份超过 20 MB 的完整文件，均为 199303168 字节，不入 Git。前者为控制组，后者为实验组；各自唯一留存整机在所列目录，无独立持久整机副本。同目录保留 `release-recipe.toml`、清单和构建、不变量、Stage 1 回执。可用固定签名包、[独立供体](../door-image/REPORT.md)与本提交重建，不依赖缺失的 `door-73depth`。

| 路径 | 整机 SHA-256 | 配方 SHA-256 | 输入 / 补丁 |
|---|---|---|---:|
| `.local/images/gfx-win73-offset-02/gfx-win73-offset-02-debug-hil.img` | `39545d2104830fd59efeea91596412cc277de9ea2e611cdf41911890867af951` | `0679d31741b03eba8e21123ba7dd30d7393a57d8285d32c6a7d5c8bccf1ef3c4` | 473 / 200 |
| `.local/images/gfx-win73-indexfast-02/gfx-win73-indexfast-02-debug-hil.img` | `43814945feac8b300dd4e2c1d9c150daa657f287b22069b01d465f9305f13c68` | `46c871d02d9ded7d6c42d0cab38d34380da7abcc33a576d39b48523b7381ae39` | 474 / 201 |

复用 [WSL 环境配置](../door-image/REPORT.md)。`python3.12 -B scripts/wsl/test-door-image.py` 7 项通过。`python3.12 -B scripts/wsl/door_image.py --check` 复现两份 `01` 原始摘要；追加 `--experiment indexfast` 后输出上表新摘要。新系列正式构建命令为 `python3.12 -B scripts/wsl/door_image.py --pair 02 --experiment indexfast`，不得重用已用编号。双锁下计量 C、D 两仓 18440240128 字节，C 卷可用 185673244672 字节，独占预留 2 GiB。仅向 C 盘写入。两份成品均与内存预演相符，`fsck.fat -n`、封闭清单、实际签名、信任链和整机读回均通过，`PASS (0 blocks)`。不据此判定真机性能通过。
