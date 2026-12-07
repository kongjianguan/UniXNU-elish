# Elish 调试交接记录

2026 年 12 月 3 日，设备 `551038f4`，iPadOS `17.7.11 (21H461)`。

## 1. 热调试和统一日志

21H461 的 `OSLogStore` 在 `scope=0` 时直接返回空值，未进入权限检查。Run 27d 的 `adrenoprobed` 在没有 `NSError` 的情况下将该返回值显示为 `Permission denied`。归档中 `logd` 的断言参数为 `2`（`ENOENT`）。[OSLogStore 反汇编](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/oslog-store-scope.asm) · [logd 断言反汇编](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/logd-assertion.asm) · [Run 27d 命令输出](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/run27d-output/oslog-wifid-post.txt)

Run 28 的 `adrenoprobed` 改用 21H461 的 `LoggingSupport` 日志源，编译和签名校验通过。`elish_dbg.py` 增加了 `cat <path> [offset [limit]] -o <file>`，由主机直接保存原始字节。Python 语法和命令帮助已检查。`cat -o`、`oslog-query 180 wifid` 和 USB `reboot` 的真机验收待执行。[主机命令](/Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run27-hotdebug-gfx/elish_dbg.py:255) · [签名校验](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/log-candidate/signed/adrenoprobed-verify.txt)

| 镜像 | SHA-256 | Stage 1 | Stage 2 |
| --- | --- | --- | --- |
| Run 27d | `c1447471b8dc3b5d59dd1e97385e807d1d4ad3ae6f13070c7b9f49114c8692d0` | `PASS (0 blocks)` | `BLOCK (6 BLOCKs)` |
| Run 28 | `70de21c250d87b0dbb4d978f627285528df0e9a803c72835994d2e82007d4692` | `PASS (0 blocks)` | `BLOCK (3 BLOCKs)` |

Run 28 配方 SHA-256 为 `c035c9f0069b2f5fe95971e8c1e88cf6dd79de2d6d1991fc58fa9e4facae6218`，Run 26 基准镜像 SHA-256 为 `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f`。镜像、基准、配方哈希与 Stage 1 凭据一致。Stage 3 的暂存与上机放行待 Stage 2 通过。[Run 27d Stage 1](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/review-input/preflight/report.md) · [Run 27d Stage 2](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/run27d-stage2.md) · [Run 28 Stage 1](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/log-candidate/review-input/preflight/report.md)

Run 28 的独立审查确认三项阻塞。启动和部分调试命令会写入持久 Data。USB 缺少主机认证，TCP 会话所用的认证材料随镜像分发。高权限命令的访问范围超过本次诊断所需。Run 27d 审查还记录了按键注入失败后可能残留按键状态的问题。[Run 28 Stage 2](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/log-candidate/run28-stage2.md)

## 2. Wi-Fi、Safari 和小组件

- Run 27d 使用旧版 Wi-Fi 已知网络列表，两个保存的网络均启用，记录中的 `JOIN_EXTENDED_STATUS` 均为 `-3902`。解锁后的 `ifconfig` 只返回回环 IPv4。需要同一次冷启动的 `wifid` 和 `CoreWiFi` 记录才能定位 Auto-Join 停止的位置。自动连接和加密 LAN 调试待验收。[已知网络字段](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/wifi-state.txt) · [解锁后网络输出](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/run27d-output/ifconfig-unlocked.txt)
- Safari 第二个标签页的 MyGO 4K 静音播放、播放器与文字区域截图、帧间隔和 GPU 指标待真机验证。
- Run 27d 的主屏幕截图显示空白小组件，`staged_system_apps` 查询返回 `No such file or directory`。迁移补丁已匹配 Run 27d 的 `kern_exec.c` 并通过 `git apply --check`，补丁 SHA-256 为 `1080c5b204c69725e84c162f68f44d94fbb18975bfda4587f588c5c029730c3e`。小组件专用镜像的构建、严格启动前检查和渲染验收待执行。[主屏幕截图](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/run27d-output/after-swipe.png) · [目录查询](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/run27d-output/staged-apps.txt) · [迁移补丁](/Users/he/workspace/git_repo/UniXNU-elish/sprints/20261130/hil-run27-hotdebug-gfx/pending-stage2-widgets-data-migration.patch)
- `ipados-use` 技能待 USB、加密 LAN 和设备操作通过真机验证后编写。

## 3. 设备与存储

- Windows 的 `fastboot devices` 确认 `551038f4` 处于 Fastboot。`C:\hil-staging\` 中的 `.img` 为零，`C:\hil-runs\hil.lock` 不存在。两份过去运行的 Run 26 暂存副本在核对返回记录和归档 SHA-256 后清理。[Windows 状态](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/final-host-state.json)
- 两个受保护的 WSL 目录在构建和打包前后均符合指定基准。`wt-b2-persist` 的 `HEAD` 为 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`，工作目录无差异。`UniXNU` 的未暂存差异 SHA-256 为 `773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`，暂存区为空。[WSL 校验记录](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/final-wsl-state.txt)
- WSL `build/` 使用 `12,629,422,080` 字节（`11.76 GiB`），上限为 `15 GiB`。Windows `ext4.vhdx` 实际占用 `183,629,971,456` 字节（`171.02 GiB`），上限为 `220 GiB`。[VHDX 测量结果](/Users/he/workspace/git_repo/UniXNU-elish/.local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/handoff-20261203/final-wsl-vhdx.json)

## 4. 继续上机需要确认的范围

阶段一要满足快速检查，需要把调试程序加载和调试设置移出持久 Data。USB 和 LAN 需要单独的主机认证，高权限命令需要按验收用途限制。继续上机前需确认是否允许一并调整调试程序的加载方式、主机认证和命令范围。
