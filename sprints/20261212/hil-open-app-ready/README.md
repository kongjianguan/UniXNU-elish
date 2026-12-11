# hil-open-app-ready — `open-app` rc=11 修复（就绪门控 + 按名 kill）

线程 #38。关联分析文档：`.local/dag-bangdream/analysis/open-app-fix.md`（gitignore）。

## 一句话

`SBSLaunchApplicationWithIdentifier rc=11` 是**设备刚起、FrontBoard/SpringBoard 启动服务
还没接客**的瞬态失败，不是没装 / 装错 / 缺 entitlement。同一 daemon 在设备更成熟那次
（`boot-20261212T000631`，uptime 462 s）里 open-app 成功、游戏量到 16.583 fps；刚起那次
（`boot-20261211T234949`，uptime 127 s）连 3 次 rc=11。另有一个隐藏 bug：`--restart app:` 用
bundle id `com.bilibili.star` 去 `kill`，而进程名是 `BanGDream` → ESRCH。

## 文件

| 文件 | 作用 | 能否今晚生效 |
|---|---|---|
| `elish_launch.py` | host 侧就绪门控 + 重试 + 按进程名 kill（纯 stdlib） | ✅ 立刻（host 脚本） |
| `test_open_app_ready.py` | 离线单测（`FakeDevice` 模拟 rc=11→就绪），无需设备 | ✅ 立刻 |
| `adrenoprobed-open-app-ready.patch` | device 侧 `openApp()` 加固（FBS 超时不静默跌 SBS、SBS 非 0 标瞬态、新增 `springboard-ready` 命令） | ❌ 需重编 daemon + 刷机，下次顺带 |
| `README.md` | 本文件 | — |

## 用法（host 侧，今晚）

```bash
# 1) 离线验证修复逻辑（不连设备）
python3 sprints/20261212/hil-open-app-ready/test_open_app_ready.py

# 2) 运维脚本已就地接入（.local/dag-bangdream/tools/）
#    把 elish_launch.py 放到 tools/ 同目录，boot-queue.py / hotswap.py 会 import 它
tools/hotswap.sh <dylib> /private/var/ngpu/addons/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib \
    --restart app:com.bilibili.star --window 30
```

`--restart app:<bundle>` 现在内部是：`kill BanGDream`（按进程名，容忍未运行）→
`open_app_ready(bundle)`（等就绪 + 退避重试，默认 180 s 上限）→ 采集。

## device 侧 patch（下次重建 daemon 时）

```bash
# 在 daemon source 目录（含 NativeElishDebug.mm）里：
git apply --check .../adrenoprobed-open-app-ready.patch
git apply         .../adrenoprobed-open-app-ready.patch
```

本机已用 `clang -target arm64-apple-ios17.0 -isysroot <iPhoneOS17.5.sdk> -Wall -Wextra -Werror
-fsyntax-only` 验证该 patch 后的 `.mm` 编译通过（exit 0）。

## 离线测试覆盖

- 复现：未就绪 → open-app 得 `rc=11`（transient）。
- 修复：`open_app_ready` 重试到就绪后成功（`opened via …`），且首次 open-app 在就绪之后。
- 永远不就绪 → `TimeoutError`（不死循环、不误报成功）。
- 永久错（如 `app not found`）→ 立即 `RuntimeError`，不做无谓重试。
- `restart_app` 按进程名 `BanGDream` kill（不是 bundle id）。
</content>
