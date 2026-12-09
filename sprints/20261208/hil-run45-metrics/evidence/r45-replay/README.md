# Run 45 历史回放输入

来源提交为 `ee09ea8ca53fee84c8ae0944ab54f69999084520`，原目录为 `sprints/20261208/hil-run45-metrics/evidence/run45-metrics-v6/`。本目录保存用于回放的历史证据。驱动、运行器和报告文件统一使用 LF 换行。

| 原串口归档 | 原始 SHA-256 |
| --- | --- |
| `attempt1-no-driver/usb-live.log` | `6587a04f3199b4e69951f58d4ae78b11f393ee2f09df7d449b652566c5450a8e` |
| `attempt2-v5/usb-live.log` | `7e19f0ea7c00a8ad3ea4c77f0671b32c4a461b3134a3878297a66226ee3f9596` |
| `usb-live.log` | `8962e2442b6eba8b9fc94dbd8f4fb265c10c7b69b9d5b58c4905c8b65dffcedf` |

每份 `serial-excerpt.txt` 保留回放所需的原始记录及出现顺序，统一使用 LF 换行。v4 对照提取 `[elish-debug] open pid=… rc=0` 及 `[c3-window]` 记录。v5 和 v6 提取以 `[c3-boot`、`[c3-window`、`[c3-gui`、`[c3-display`、`[c3-gpu-fault`、`[c3-open`、`[c3-gpu-metal` 开头的行。
