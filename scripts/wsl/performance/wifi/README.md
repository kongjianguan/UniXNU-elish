# EDB2 TCP 回传证据分析

`analyze_transfer.py` 读取 `.local/gfx-hil` 下的 queue11、queue12、queue13 与 queue10 install 原始记录，核对镜像和源码哈希，提取传输区间、看门狗时间线、末次无线计数器，并在 `sprints/20261215/transfer-reliability/` 生成 `evidence.json` 与 `report.md`。

运行方式为 `python3 -B scripts/wsl/performance/wifi/analyze_transfer.py`。分析过程不连接设备，只读取本地原始证据，只写入上述结果目录；任一预期事实与实读记录不一致时程序直接失败退出。
