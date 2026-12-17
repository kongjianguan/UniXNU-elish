# 图形上游输入审计

目标镜像 `gfx-upstream01`，SHA-256 `e7f8a82b5a5fecd7ff3b35a8de839a1a64a72d36af4887626a155514d21487bf`。
锁文件 `scripts/upstream/graphics.lock.json`，SHA-256 `8200f7a2f78e7037bb64d4cd419d4cc6edf030913f76b2d44aee4e6e961bbaaa`。

## 验证结果

- `translator`：归档 `.local/upstream/46e7cc96a284150bdf19b4a6a7890b0a8bc0ef71.tar.gz`，`d8be749ef8bef0bbb5e84b4da7162ff161391572a55a7fc5ba07c24579be94c2`。共 5991 个输入，与归档一致 5919 个，修改 67 个，新增 5 个，按记录顺序应用 72 个本地差异补丁，再应用 5 个构建补丁。
- `adrenometal`：归档 `.local/upstream/c9ebd2fb17253996f0a8d835c9ab7c2f740778e1.tar.gz`，`d8f5e48ec13e02e610aff955b72e46cfa12da7ee3534143dad626b9506b367b5`。共 109 个输入，与归档一致 102 个，修改 6 个，新增 1 个。外置 frontend 为 `.local/elish-display/mac-night-cache/run34-safari-single-sync/sources/NativeBridgeMetalFrontend.mm`，外置 plugin 为 `.local/elish-display/sprint-20261130/hil-run26-gfx-wifi/work/metal/drivers/AdrenoMetal/NativeAdrenoMetalPlugin.mm`。
- `mesa`：基线 `85fda3b36405bcaea8bffc64aa4f2651dc90770d`，归档 `44457ab703f3141ca699095f2f4e0c6e4259f86b005d2ade0b41b14b8e751b0f`。仅提取 30 个补丁涉及的文件，并按实际顺序应用。
- 外置输入快照 54 个，共 249169 字节，保存在 `scripts/upstream/patches/external/`。
- 构建补丁共 45 个，实际顺序见 `patch-order.json` 与 `graphics.lock.json`。Metal 33 个源文件重建后与镜像收据一致。
- 稀疏还原验证期间持有 `scripts/elish_disk.py` 独占锁并执行 `--dry-run --peak-mib 64`，预检允许，当前用量 70003650560 字节。

## 上游与许可

- `translator` 固定提交 `46e7cc96a284150bdf19b4a6a7890b0a8bc0ef71`，归档根目录 `LICENSE` 标注 `GPL-2.0-or-later OR LGPL-3.0-or-later`，并附有 GPL-2.0、GPL-3.0 与 LGPL-3.0 全文。
- `adrenometal` 固定提交 `c9ebd2fb17253996f0a8d835c9ab7c2f740778e1`，归档根目录 `LICENSE` 为 MIT 许可证。
- `mesa` 固定提交 `85fda3b36405bcaea8bffc64aa4f2651dc90770d`，归档 `docs/license.rst` 说明核心以 MIT 为主且逐文件适用各自许可证。30 个补丁目标中，25 个文件带 `SPDX-License-Identifier: MIT`，4 个新增文件在补丁中标注 MIT，`src/util/cache_ops_aarch64.c` 文件头为完整 MIT 许可文本。
- `scripts/upstream/patches/external/` 的 54 个快照中，44 个 C/C++ 文件带 `SPDX-License-Identifier: MIT`，其余为生成文件、Cargo 清单、构建配置或本地脚本。外置快照保留原有许可证与版权文本，锁文件记录其本地来源路径与 SHA-256。

## 主代理接入

- 校验当前缓存与上游输入：`python3 -B scripts/upstream/sources.py verify`。
- 校验镜像与构建收据：`python3 -B scripts/upstream/graphics.py gfx-upstream01`。
- 从归档还原输入并应用本地差异：`python3 -B scripts/upstream/sources.py restore --component translator --destination <目录>`，组件可选 `translator`、`adrenometal`、`external`、`all`。
- 按记录顺序应用构建补丁：`python3 -B scripts/upstream/sources.py apply --sequence turnip --root <Mesa源码目录>`。`turnip` 的根目录是 Mesa 源码根目录，`metal` 的根目录是还原出的 `adrenometal` 目录，`translator` 的根目录需同时包含 `translator/` 与 `drivers/AdrenoMetal/bridge/`。
- 真机构建继续沿用 `drivers/AdrenoMetal/bridge/build-display.py` 的磁盘锁与预检；本次未编译、未启动真机、未修改共享构建脚本。

## 还原边界与提交范围

- `restore` 直接使用锁文件记录的本地归档路径，并在解包前核对 SHA-256。新环境需先准备同名归档，当前命令不会自动下载归档。`mesa` 的还原验证使用锁定基线文件和 30 个补丁顺序，实际 Turnip 构建仍需完整 Mesa 源码树。
- 本轮受控文件适合提交，包括 `scripts/upstream/sources.py`、`scripts/upstream/graphics.py`、`scripts/upstream/graphics.lock.json`、`scripts/upstream/patches/` 以及本目录三份审计文件。`.local/upstream/` 归档、`.local/upstream/source-audit/`、`.local/gfx-work/` 构建产物和 `.local/images/` 镜像属于本机缓存与运行证据，保持忽略。
- Turnip 构建顺序的前 24 个补丁位于被忽略的 `.local/dag-bangdream/turnip-build/inputs/mesa/`，后 6 个位于 `drivers/AdrenoMetal/bridge/`。在无本机缓存的新检出中执行 `apply --sequence turnip` 前，需先将前 24 个补丁移入受控路径并同步更新锁文件与顺序记录。

## 证据

- `.local/upstream/source-audit/verification.json`
- `.local/upstream/source-audit/gfx-upstream01.graphics.json`
- `sprints/20261215/upstream-inputs/manifest.json`
- `sprints/20261215/upstream-inputs/patch-order.json`
