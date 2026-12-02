# UniXNU Elish Sprint 安全与存储硬约束

本目录（`sprint-20261130/`）及其子目录下的所有构建、打包、审计与 HIL 任务必须严格遵守以下硬性约束（不可违背）：

## 1. 真机与 `D:` 盘红线

- **严禁 `fastboot flash`**：仅允许通过看门狗脚本临时 `fastboot boot`（设备序列号 `551038f4`）。
- **严禁向 Windows `D:` 盘写入任何文件**：仅允许只读调用 `D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1`。
- **HIL 暂存与日志路径**：强制使用 `C:\hil-staging\<run>\` 与 `C:\hil-runs\<run>\`，并显式传入 `-LockPath C:\hil-runs\hil.lock`（避免脚本默认写入 `D:`）。
- **暂存清理**：HIL 结束后确认 `fastboot_back=True`，立即删除 `C:\hil-staging\<run>\` 中的暂存 `.img`。

## 2. WSL 存储硬红线

- **WSL 虚拟磁盘真实占用**：`ext4.vhdx` 的真实磁盘占用（`SizeOnDisk` / `GetCompressedFileSizeW`）必须 `<= 220 GiB`。
- **构建目录配额**：`/home/misaka/workspace/unixnu-elish-build/build/` 总占用必须 `<= 15 GiB`（多轨共享配额，优先在已有目录原地增量复用，勿随意新建完整构建树；每次 HIL PASS 后清理过期构建目录并执行 `fstrim`）。

## 3. 受保护 WSL 代码树绝对只读

任何时候严禁修改以下两棵受保护的 WSL 代码树（构建与打包前/后均须校验一致）：

- `/home/misaka/workspace/unixnu-elish-build/wt-b2-persist`
  - `HEAD = c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`
  - `git status` 为空（干净工作区）
- `/home/misaka/workspace/unixnu-elish-build/UniXNU`
  - `git diff --binary | sha256sum = 773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`
  - staged diff 为空（`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`）

## 4. 上板前双关门禁

所有候选镜像在进入真机 HIL 验证前，必须依次通过以下双关审计，缺一不可：

1. **Stage 1（确定性不变量校验）**：`verify-release-invariants.py` 输出 `PASS (0 blocks)`。
2. **Stage 2（独立只读复审）**：全新只读沙盒 `codex exec --sandbox read-only --ephemeral` 输出 `PASS (0 BLOCKs)`。
