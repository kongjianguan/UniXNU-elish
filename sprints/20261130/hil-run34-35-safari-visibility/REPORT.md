# Elish Safari 共享表面与小组件取证

## Run 34：隔离 Metal 重复清理

- 镜像 SHA-256：`795fb007c763d005b10146d3d3c8bd2d936dcaa3db2fb788ca191a4d5fc9466e`。配方 SHA-256：`c1fbaf1f715b2ccbeae713206b4e49418bd7d0df297257b28abfa6dd8e36b1cd`。Stage 1 为 `PASS (0 blocks)`，Stage 3 核验了镜像、基准、配方与受保护的 WSL 源码。
- [Metal 补丁](safari-single-sync.patch)移除插件在提交前主动调用 `BoPublish` 的路径。内核、Turnip、Rust bridge 和 `adrenoprobed` 沿用既有版本。打包与 Stage 1 同时要求候选插件没有 `BoPublish`，并继续验证整个插件签名和资源封印。
- [画质与静音](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/mac-night-cache/run34-safari-single-sync/playing-quality-start.png)可见 `4K 超高清` 和静音图标，播放位置从 `01:04` 前进到 `01:58`，四张定时画面的内容持续变化。第 67 条视频播放时[列表左缘缺笔](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/mac-night-cache/run34-safari-single-sync/playing-playlist.png)。`02:17` 时[确认暂停](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/mac-night-cache/run34-safari-single-sync/paused-playhead-confirmed.png)，按同一方向滑动 100 个设备像素后，[列表出现大范围横纹](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/mac-night-cache/run34-safari-single-sync/paused-playlist.png)，[评论区清晰](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/mac-night-cache/run34-safari-single-sync/paused-comments.png)。约 83 秒后，[同一区域的横纹消失](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/mac-night-cache/run34-safari-single-sync/paused-settled-playlist.png)。
- COM12 的 `publish_calls` 共 199 条采样，全部为零；GPU fault 共 81 条采样，全部为零。该结果证明额外的 `BoPublish` 调用对复现并非必要。截图由调试接口读取扫描输出使用的画面缓冲区；目前没有独立的实体屏幕光学对照。
- 解锁前 `en0` 已获得地址，加密 EDB2 可用。看门狗 [返回凭据](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/mac-night-cache/run34-safari-single-sync/return.json:1)确认设备返回 Fastboot，暂存镜像和测试锁均已清除。

## 小组件基线

- Run 34 的主屏幕有白色空卡，[`staged_system_apps` 与旧重建标记均不存在](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/mac-night-cache/run34-safari-single-sync/launchservices-inspection.txt:2)。`pluginkit` 已能枚举部分扩展，进程列表包含 `lsd`、`chronod` 和 `WidgetRenderer_Default`。
- `/private/var/mobile/Containers/Data/InternalDaemon` 的 `stat` 成功，现有热调试进程枚举该目录收到 `Operation not permitted`；`/private/var/containers/Data/InternalDaemon` 无此目录。小组件镜像 `914ca026a699cb3282cfd605d965f4b09f10f0c40ffbfec4822511b700417371` 保持 Stage 2 `BLOCK (3 BLOCKs)`，未启动。
