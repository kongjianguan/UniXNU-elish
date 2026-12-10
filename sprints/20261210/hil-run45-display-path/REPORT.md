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

## 修复范围

- 页面入口：`(1252,968)` 在当前 Home 页面得到空白页；下一次启动前需要固定可用的 Settings 入口，或在驱动中增加可验证的页面导航。
- 确认阶段保活：`continuous_scroll` 在 `confirm_scrollable_page` 等待人工确认时没有 keep-awake 点击；需要在不计入窗口的前提下周期性发送惰性点击。
- pogo host 停止路径：修复 SMMU teardown 失败路径，或者保证睡眠不会在该路径上复位设备。
- 以上修复完成并取得新的独立裁决前，不启动真机。
