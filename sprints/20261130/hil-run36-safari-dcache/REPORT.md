# Run 36：移除 NativeAdrenoMemory 导入表面缓存跳过

## 补丁

[safari-dcache-imported-clean.patch](safari-dcache-imported-clean.patch)，SHA-256 `ae0cfbda3421b85647a5200d699adf48aa4f35157af6b1ca0f6365946c6f9f51`。

补丁只修改 `wt-b2-persist/drivers/Adreno650/NativeAdrenoMemory.cpp`：

- `publishForDevice` 的 `imported_` 分支删除 `owner_uncached_ && phase==NativeAdrenoPhaseSubmit` 提前返回，并统一使用 `writes ? CleanInvalidate : Clean`。
- `acquireDeviceWrites` 删除 `imported_ && owner_uncached_` 提前返回。

补丁后的源文件 SHA-256 为 `f4f0b0bf6aef16d562bf1c97364510bf5b257a86e9f60a632aead6468b9fa2f4`。`NativeAdrenoMemory.cpp` 使用 `UniXNU/scripts/build-adreno650.py` 记录的编译参数，未打补丁时重新编译得到的目标文件与已发布内核中的 `NativeAdrenoMemory.o` 完全一致（`14e58408710316473faa6d091935fdd0cbee37d8a95542db5a0e8f709eec2a81`），确认编译参数与基线一致。

## 构建与门禁

内核由 Run 27 的 `kernel.run27.unstripped` 重新链接：替换 `libAdreno740.a` 与本轮 Wi-Fi 归档，其余输入沿用 Run 26、Run 27 与 Run 30 重建的归档。Wi-Fi 归档 `13ecbfd4317d7bf0c7d04f1b884b41686f65b14c12361286efde2c37691b358d` 与 Run 29 的 `route-wb-rssi-bounds.patch` 构建结果一致。30521 个函数参与比较，只有 `publishForDevice` 与 `acquireDeviceWrites` 的指令条数变化；Wi-Fi 侧只有 `if_ioctl` 的指令条数变化。

| 项目 | SHA-256 |
|---|---|
| 候选镜像 | `0e9fd4652f8d2aae7239c5f21079377e8ec97831d97065ca68a80353eead3aa0` |
| 候选内核 | `2e5b3833246baf6ebcd87a11205dadbb1f832d917b5fbf57c56bb1eca205896b` |
| 配方 | `d35b35761ed7e41c6ed5d7f6323754cd61527ac2c4d59fa222fdf5c5e50d6fc8` |
| Run 26 基线镜像 | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` |
| Run 26 基线内核 | `3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09` |

Stage 1 为 `PASS (0 blocks)`，Stage 3 在启动前复核镜像、基线、配方与两棵受保护的 WSL 源码树后通过。快速迭代层级（Fast-Iteration Tier）适用：改动只涉及内核 GPU 内存维护逻辑，没有持久 Data 分区写入、UFS、PMIC、电源轨或 PCIe 改动。

## 实机结果

`551038f4` 通过临时 `fastboot boot` 启动，会话 660 秒，结束时 `fastboot_back=true`。

- Wi-Fi 自动加入：未打开设置应用，`en0` 获得 `192.168.1.92`，加密 EDB2 TCP 可用。串口日志把关联与 DHCP 放在 `t=51` 与 `t=66` 两次采样之间，本轮未达到 30 秒目标。
- 视频：`4K 超高清` 处于选中状态，画面保持静音，四张定时截图两两平均绝对误差分别为 `0.028767`、`0.0268289`、`0.025677`，播放持续前进。
- GPU：173 次故障采样全部为 `f=0 st=0`，`publish_calls=0`。
- 缺陷仍然存在。暂停并滑动 100 个设备像素后立即截取的列表图像中，标题文字按 64 字节缓存行边界被截断，检测器在 `playing-playlist.png` 与 `paused-playlist.png` 各记录 5 条 `x%16==2` 的白色水平段。

| 截图 | 检测条目 |
|---|---|
| `playing-comments.png` | 1 |
| `paused-comments.png` | 1 |
| `playing-playlist.png` | 5 |
| `paused-playlist.png` | 5 |

评论区两张截图中的命中来自占位文字里的白色笔画，视觉上没有 64 字节横纹；列表两张截图对应真实的文字截断。

## 结论

仅移除 `owner_uncached_` 跳过不能消除该缺陷。现场数据没有把责任唯一指向 `write_combined_` 分支或其他单一路径，因此没有执行 run36b。截图与证据位于 `.local/elish-display/mac-night-cache/run36-safari-dcache/`。
