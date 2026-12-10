# R45 页面入口与 pogo host 停止路径修复

## 证据来源

- 运行 E 原始证据：`.local/r45-delivery/r45-diag-900-20261210t0521z/`
- 同轮汇总报告：`.local/r45-delivery/R45-LIVE-RESULT.md`
- 驱动实现：[run45_hil_driver.py](../20261208/hil-run45-metrics/build/run45_hil_driver.py)
- 窗口度量报告：[hil-run45-metrics/REPORT.md](../20261208/hil-run45-metrics/REPORT.md)

## 门禁与裁决绑定

- `tier_2` `pre_boot` 返回 `PREGATE_STATUS=PASS`，回执为 `.local/r45-delivery/pre-boot-20261210T051809Z/pregate-tier2-preboot.json`，`ready_for_hil=true`。
- 本轮绑定 HEAD `895e06def3895896f8ff40a9d0881c38107a40a7`，candidate `04fa713ac3668e893d16bc873ff346448492947f60e23127c0b5dbaf23054b07`，baseline `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f`，recipe `afb6e7bcbef21f34e42c9337ac07f2c4d16e8357b51f5b1028f4d71d9d81eeee`。
- 协调线程指定的裁决线程在本机 Alma 解析为 `exists:false` 并返回 404，没有可读的原始回执。`pre_boot` 改用同一候选绑定的归档 PASS 回执 `.local/r45-delivery/stage2-verdict-895e06d.json`，`verdict=PASS`、`blocks=0`，SHA-256 `481fd8639e5c66f75e633b68cbdafa7623ed0a2aeaef6b1ec284bbf1a946adc0`；线程标识与替换过程见 `.local/r45-delivery/R45-LIVE-RESULT.md`。该回执已由协调线程确认适用，本次上机的 `alma_review.thread_id` 与归档回执一致。

## 运行 E 事实

- attempt `05dd19a7ef9a4ec69e73d3cbec1ac814`，锁记录 `2026-12-10T13:19:36.149+08:00`。
- runner `total_bytes=230257`、`elapsed_sec=900`、`fastboot_back=True`，暂存已清理。
- `key home` 解锁成功，点击 `(1252,968)` 后 `preopen.png` 与 `portrait-before.png` 都是只有状态栏的空白页。
- 驱动在 `confirm_page_step` 拒绝确认并退出 1；退出证据采集全部返回 `Debug connection budget exhausted`。
- 串口最后一条 `[c3-gui]` 为 `t=180`，随后是 `[pogo-host] SMMU teardown verification failed`、`[pogo-host] stop failed rc=-2`、`[elish-pogo] USB1 stop failed rc=-2`。

## 指标

- `display_start_to_first_frame=44201ms`，`first_client_to_first_frame=6753ms`，`first_swap_to_first_frame=10ms`。
- `retired=303`，`direct=302`，`blank=1`，`cpu=0`，`gpu=0`。
- `long_gaps=18`，`longest_us=55318862`，`missed_refreshes=7375`。
- Metal `calls=13611`、`bad=0`；GPU 故障 0；swaps `accepted=303`、`retired=303`、`rejected=0`、`copied=0`。
- 45 条 `[c3-retire-gap]` 记录带 `start_us`、`end_us`、`from`、`to`，全部为 `window=-`；`window-start` 从未发出，600 秒窗口不成立。

## 定因

页面确认期间没有触摸事件，设备自动睡眠。`sources/package/ElishPogo.cpp` 在睡眠时调用 `elish_pogo_host_stop()`；`pogo-xhci-bringup-v3.patch` 的 SMMU teardown 校验失败后设置 `gSmmuPoisoned`，保留 DMA buffer 并禁用 USB1 host，设备提前返回 Fastboot。Wi-Fi 调试与 USB1 host 同阶段失效，launchd 退出状态与 crash/Jetsam 没有取到。

## 本次实施

- 页面入口：驱动新增 `open_target_page`。解锁后点击入口并采集页面，按内容行数判定空白页；空白时保留 `entry-N.png`，发送 `key home` 返回主屏后重试，最多三次，仍然空白就以明确错误退出，不再把空白页交给操作者确认。判定跳过顶部 10% 状态栏与底部 4% 指示条，统计每行偏离主色的像素。
- 确认阶段保活：`confirm_page_step` 在等待终端输入时按 18 秒间隔向惰性点发送点击，截止时间照常生效。两次确认都在 `window-start` 之前，点击不计入窗口。连续模式默认惰性点为状态栏中央 `(800, 20)`，`--keep-awake` 可以覆盖。
- pogo host 停止路径：[pogo-sleep-stop.patch](pogo-sleep-stop.patch) 把停止动作移到 `kIOMessageCanSystemSleep`。系统询问能否睡眠时，`powerMessage` 记录回执并请求工作线程停止 USB1；工作线程在硬件仍然可访问时执行 `elish_pogo_host_stop()`，关闭外部供电后确认睡眠。`kIOMessageSystemWillSleep` 只记录回执。停止失败时记录 rc、关闭外部供电并确认睡眠，不再每 20 毫秒重复停止。`CanSystemSleep` 与 `WillSleep` 使用各自的回执指针，避免覆盖。

## 离线验证

- `scripts/e2e-r45-driver.py` 的入口检查使用运行 E 的空白截图与运行 B 的锁屏截图构造 ESCR 负载，经真实 TCP 客户端和回环连接驱动重试。前两次尝试保留 `entry-1.png`、`entry-2.png`（2876 字节），第三次内容页 `entry-3.png` 为 343320 字节，请求序列为 `tap`、`screenshot`、`key`、`tap`、`screenshot`、`key`、`tap`、`screenshot`。
- 确认保活检查在 0.805 秒等待内发送 5 次惰性点击，点击间隔 0.15 秒。
- pogo 补丁对 `sha256 9f6a2ddcab188760e9f3a06ae1e892c7be14113bb3e5a4e3fd640b792c46fa92` 的 `package/ElishPogo.cpp` 以 `git apply --check --whitespace=error` 通过，补丁后文件为 `9fcbc600a887430fd0512ef7f2f656bd0238fe5943f57117641689df652576e1`。在 WSL 用记录的命令行与 `clang-24` 重新编译，返回 0，产物为 arm64 Mach-O `80e03d0399170b53ac741b8ef0870f65bc17c1573798f8cf373b464c39deabc4`，包含 `gStopRequested`、`gWorkerReady`、`gStopReference` 符号。
- 仓库门禁：`DOCS PASS`、`DAG PASS (49 nodes, Markdown synchronized)`、`test-gates` 41 项通过、`test-r45-revision.py` 6 项通过。
- `tier_2 pre_review` 回执为 `.local/r45-delivery/pregate-display-path-20261210T071631Z/pregate-tier2-prereview.json`，7 项检查全部 PASS，`stage3_status=PASS`。回执绑定本次提交，封闭清单 168/168 针对冻结候选镜像；新增的 pogo 补丁不在该清单内，镜像重建后才能由新清单覆盖。

## 未完成

- 当前冻结候选镜像早于本次改动。重建需要把 `ElishPogo` 加入 run45 构建单元的归档替换，并在 WSL 构建配额 14.5/15 GiB 下清理已结束的旧构建；随后重跑 Stage 1 回执与新的独立裁决。
- 以上完成前不启动真机。
