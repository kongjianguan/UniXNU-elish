# HIL Run 45: 启动时间线与帧间隔度量

## 1. 目标

为每一轮 HIL 生成一份可以复核的启动与帧节奏数据，替代截图和体感判定。

## 2. 改动

补丁 [boot-frame-metrics.patch](boot-frame-metrics.patch) 修改三个文件：

- `NativeLegacyDisplay.cpp` 记录四个启动时间点，并在每次帧完成时累计间隔分布、丢失刷新与最长间隔。
- `LegacyDisplayProbe.cpp` 在第一个用户客户端和第一次接受的交换到达时记录时间点。
- `ElishUfs.cpp` 在每次 GUI 探针循环输出一行 `[c3-boot]`。

度量语义：

- 时间点统一使用启动时钟的毫秒，互相相减即可得到各阶段耗时。
- 丢失刷新按 `vsync` 启动参数折算，本镜像为 60 Hz。
- 间隔达到 250 毫秒计入空档，不参与丢失刷新统计，待机界面不会每帧提交。

## 3. 产物

| 产物 | SHA-256 |
| --- | --- |
| `elish-v2-b2-persist-v4-sprint-hil-45-metrics-debug-hil.img` | `4686c6c389108827206671188a33fe23083a243b25f089da1b99aa30810eba15` |
| `elish-v2-b2-persist-v4-sprint-hil-45-metrics-nodog.img` | `da91971a7b65e37e2c5bdc4c97fe4c643fcc5bb09530b057458a4e5a34293308` |
| `kernel.macho` | `28588960503772737dd8c90cf034ae082ded7e92e9d6285ab761bc77d7cf758d` |
| `kernel.macho.gpuaddon` | `b185d5f3949bf043cc76c645ac8c70a794f9d1e75289ce485aa064fdd1df2553` |
| `kernel.macho.trustcache` | `6eb78b9703e29798ae4ce76c4f482676e689689bf40cd2d4153625e77b102028` |
| `release-recipe.toml` | `b84109757c27cf7c8dbbbf0d4ac42a63a2b29308fc4e32d7e634d8761b7fa216` |
| `pack-receipt.json` | `faf51be8b596d977ed89527316007e94ac9d40a331d8047d8da6ce1d6f773368` |

两个镜像都是 `199,307,264` 字节，启动参数分别为 971 字节和 969 字节。

## 4. 静态校验

- `-debug-hil.img`：Stage 1 `PASS (0 blocks)`，见 [report.md](preflight-debug-hil/report.md)。
- `-nodog.img`：Stage 1 `PASS (0 blocks)`，见 [report.md](preflight-nodog/report.md)。
- 内核指纹复核覆盖 6 个变化项，归一化反汇编的助记符序列一致，变化仅为数据布局的页偏移，记录在构建目录的 `inputs/reviewed-fingerprints.json`。
- 受保护代码树在构建前后一致：`wt-b2-persist` HEAD `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` 且状态干净；`UniXNU` 未暂存差异 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，暂存差异为空。
- WSL `build/` 占用 `12.27 GiB`，低于 15 GiB 上限；Mac 仓库占用 `25.4 GiB`，低于 30 GiB 上限。

## 5. 真机结果

临时 `fastboot boot` 调试镜像，串口采集 300 秒。运行器的自动回收检查返回 `fastboot_back=False`；设备在随后约两分钟内回到 Fastboot，`fastboot devices` 读到 `551038f4 fastboot`，`C:\hil-staging\run45-metrics\candidate.img` 已删除。

| 指标 | 数值 |
| --- | --- |
| 显示驱动启动到第一帧 | `47,998 ms` |
| 第一个显示客户端到第一帧 | `8,698 ms` |
| 第一次接受的交换到第一帧 | `5 ms` |
| 帧完成次数 | `88` |
| 直接扫描输出帧数 | `87` |
| CPU 拷贝帧数 | `0` |
| 拒绝的交换 | `0` |
| GPU 故障计数 | `0` |
| Metal 打开 / 授权 / 调用 | `77 / 75 / 11,380` |

帧间隔分布：77 个间隔中，准点 68，晚一个刷新 5，晚两到五个刷新 1，晚六个以上 3，250 毫秒以上空档 10；平均 `24.3 ms`，丢失刷新 42，最长间隔 `61.4 s`。最长间隔来自待机空档。

原始时间线与日志摘要见 [boot-lines.txt](evidence/boot-lines.txt)，汇总结果见 [run-metrics.json](evidence/run-metrics.json)，运行窗口见 [run-meta.txt](evidence/run-meta.txt)。

## 6. 复现

```sh
python3 scripts/elish-run-metrics.py usb-live.log --json run-metrics.json \
  --budget first_frame_ms=60000 \
  --budget gpu_faults=0
```

本次 JSON 在 `gpu_faults=0` 预算下退出码为 `0`。`first_frame_ms` 当前为 `47,998`，预算取 60 秒是为了形成可比较的基线，后续按实测收紧。

## 7. 限制

- 本次运行窗口内没有执行滚动或动画，帧间隔只描述待机桌面的呈现节奏。动画期间的采样需要在同一窗口内执行固定滚动，脚本与字段不变。
- 逐进程的 Metal 管线编译时间来自现有遥测表与管线日志，本镜像没有新增这部分计数。
- 本次只做临时 `fastboot boot`，没有执行 `fastboot flash`。
