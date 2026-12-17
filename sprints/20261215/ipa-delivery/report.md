# 原神 IPA 投递证据核查

核查状态：`verified`。程序与产物位于 `sprints/20261215/ipa-delivery/`，运行过程只读取指定现场文件、`inspection.json` 与原始 IPA，只写入 `evidence.json` 与 `report.md`。未访问设备，未修改原始数据，未执行 Git 写入操作。

## 文件指纹

- `install.log`：14,166 字节，67 行，SHA-256 `8034e4b2a0bb57cc5c38fd57b4e56595d6fdff025a0d6db0450f112b509774a1`。
- `boot.log`：1,338 字节，31 行，SHA-256 `df505a1a5c482ee67900f5df6fb5f1e32665be4362f2144e2c691173c6828972`。
- `console.log`：501,992 字节，5511 行，SHA-256 `f40a633706fe4f28c1012ce2307c9e3f466216aa4b2615e4fea752e0278e6c30`。
- `metrics.json`：9,154 字节，SHA-256 `7c55714d07f4e4c831ced42a2695c8017a7bbc71aba3049da9e5e911bd10ff3b`。
- `store-15.png`：4,273 字节，SHA-256 `2c72257d8500ce6292808dfbb3465aa2075ea2235a5f0f81bcc82a85bdc6ccfc`。
- `inspection.json`：1,586 字节，SHA-256 `16f4b2937980d1403d9122ccaceee2867f7e5694c5eddf201d82604223bbb7ae`。
- 本地原始 IPA `~/Downloads/yuanshen_7.2.0.ipa`：3,151,335,076 字节，整包 SHA-256 为 `8ae0654fdb26a3abcbd5cf222fd60868c0598330fb1b1c2d78793fe20d1df738`。

## 回执与区间

- `transfer` 从偏移 1,575,552,000 继续，目标总长 3,151,335,076，声明的整包 SHA-256 为 `8ae0654fdb26a3abcbd5cf222fd60868c0598330fb1b1c2d78793fe20d1df738`。
- `acknowledged` 共 47 段，首段起点 1,575,552,000，末段终点 3,151,335,076，连续覆盖 1,575,783,076 字节。区间连续性=true，块数校验=true，`stat.size` 校验=true，inode 恒定=true。
- `inspection.json` 记录 bytes=3,151,335,076，整包 SHA-256 为 `8ae0654fdb26a3abcbd5cf222fd60868c0598330fb1b1c2d78793fe20d1df738`，与 `transfer` 一致=true。
- 逐段内容散列：47/47 段与本地区间一致。
- 整包 ZIP：CRC 校验通过=true，文件数=727，解压字节=3,630,356,854，与 `inspection.json` 一致=true。
- `sampled` 两次记录分别为 95 块/6,225,920 字节与 189 块/12,386,304 字节，每块 65,536 字节。最终 189 块只占整包的 0.393049%，日志未记录抽样偏移或块级散列，不能替代整包 SHA-256。

## 系统拒绝

- `install.log` 记录安装调用返回 `installed=0`，系统错误为 `MIInstallerErrorDomain Code=13`，状态 `0xe8008019`（The application does not have a valid signature.）。
- 同步提取字段：`LibMISErrorNumber=-402620391`，`LegacyErrorString=ApplicationVerificationFailed`，`FunctionName=+[MICodeSigningVerifier _validateSignatureAndCopyInfoForURL:withOptions:error:]`。
- 本地静态检查记录 `signed=true`、`provision=false`、`encrypted_zip=0`；系统实际校验给出上述签名错误。报告保留两项记录，不推断签名失败的具体内部原因。未尝试绕过系统签名校验。

## 真机恢复

- `boot.log`：记录 2 次 fastboot 会话，临时 `boot.img` 为 194,632 KB，启动命令完成；USB 就绪=true，20 条命令顺序完整，`install` 窗口开始=true，结束=true。
- 设备结束验证后回到 fastboot，返回 USB 标识 `18d1:d00d`，`boot_ok_ns=526.757`，恢复标志=true。
- `metrics.json`：schema=2，errors=0，首帧=728,266 ms；`install` 窗口 745,060,018 至 1,008,517,182 us，持续 263,457.164 ms，retires=99，GPU faults=0，Metal bad=0。
- `console.log`：`install` 窗口起止标记与 `metrics.json` 一致=true，结束帧率为 120 Hz，watchdog 到期标记=true。

## 截图核查

- `store-15.png`：400x640，ImageMagick 解码校验=true。
- 人工目视内容：App Store“游戏”页面显示“无法连接”“请检查网络连接”和“重试”按钮，未出现原神安装成功界面。该截图只记录 App Store 无法连接状态，不能证明原神已安装。

## 判定边界

- queue11/12 属于 WiFi 大量回传提前中断，本次仅核查 queue13 的实际投递、系统返回与设备恢复记录，不把 queue11/12 用于推断本次根因，也不对签名拒绝内部原因作无证据推断。
- 原始 IPA 当前被系统权限阻断，整包 SHA-256、47 段内容散列与 ZIP 逐项 CRC 尚未取得本地复算证据。允许读取该文件后重新运行 `python3 -B sprints/20261215/ipa-delivery/analyze_evidence.py` 即可完成同一套核验。
