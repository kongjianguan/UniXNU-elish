# 系统内 IPA 安装界面验证记录

## 设备记录

- 原神 IPA 为 3,151,335,076 字节，解压后记录 3,630,356,854 字节。queue13 传输从偏移 1,575,552,000 继续，47 段确认回执连续覆盖 1,575,783,076 字节至文件末尾，块数、`stat.size` 与 inode 检查通过。
- queue13 两次设备回读采样分别为 95 块、6,225,920 字节与 189 块、12,386,304 字节，最终采样比例 0.393049%。
- `install.log` 在 22:32:51 记录 `installing`，在 22:34:15 的失败记录中返回签名错误。整个 `install` HIL 窗口为 263.457 秒，包含大包传输与设备安装调用。
- `metrics.json` 记录 `errors=0`、首帧 728,266 ms、`install` 窗口 99 帧、99 次 retire、80 次按时、9 次超过 50 ms 间隔、最长间隔 59,999.281 ms，GPU faults 为 0，Metal bad 为 0。
- `boot.log` 记录临时 `boot.img` 启动与 watchdog 收回，设备返回 fastboot 标识 `18d1:d00d`，`boot_ok_ns=526.757`，恢复标志为 true。

## 版本与安装服务

本次 `queue13-system-install` 使用 `183a6c1` 和 `gfx-upstream01`。系统在验签阶段返回 `installed=0` 和 `MIInstallerErrorDomain 13`。安装脚本的实际 SHA-256 为 `42ff0d530a7b8062e3f7f41fc8ba0631fa7ec3ecb7db7adddbd4438461b9fb20`。日志中的最后一次设备抽查覆盖约 0.393% 的文件。后续脚本新增的设备整包摘要校验仍待真机验证。

原始文件保存在 `.local/gfx-hil/queue13-system-install/`。安装回执来自 `install.log`，启动与恢复依据 `boot.log` 和 `console.log`。对应画面为 `store-6.png` 与 `store-15.png`，两张都停留在 App Store 连接失败页面。[原包校验和应用安装页复核](../../20261216/system-install-reload/REPORT.md)
