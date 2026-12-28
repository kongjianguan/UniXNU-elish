# 构建最新镜像指南

本指南面向克隆本仓库的外部开发者，提供不依赖维护者私有环境的构建步骤。

## 1. 环境准备

### Ubuntu / Debian / WSL2（推荐）

```bash
sudo apt update
sudo apt install -y git python3 patch clang lld llvm mtools dosfstools
```

### 检查工具链与仓库补丁

```bash
git clone https://github.com/kongjianguan/UniXNU-elish.git
cd UniXNU-elish
python3 -B scripts/build-elish.py doctor
python3 -B scripts/build-elish.py verify-patches
```

## 2. 准备构建输入

完整构建需要本地备齐以下输入项（具体字段与校验信息见 [scripts/elish-build-lock.json](../../../scripts/elish-build-lock.json)）：

| 输入项 | 说明 |
|---|---|
| `elish` 板级基线树 | 上游 `hpadmx/UniXNU-elish`，检出至固定 commit `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` |
| `UniXNU` 主框架 | `https://github.com/UniXNU/UniXNU` 编译出的 `unixnu` 工具 |
| `kernelcache.decompressed` | 从 iPadOS 17.7.11（`21H461`）IPSW 解压得到的内核缓存 |
| `data_ramdisk` | 对应版本的 data ramdisk（如 `skip-setup-21H461-85GiB.dbr`） |
| `base_boot_img` | 带 BootShim + UEFI 的基线启动镜像 |
| 本地驱动模块 | `GopFramebuffer`、`UsbCdcAcm`、`libQcomDwc3.a` |
| Android bootimg 脚本 | `unpack_bootimg.py`、`mkbootimg.py` |

## 3. 应用最新补丁集

```bash
python3 -B scripts/build-elish.py prepare-source \
  --base /path/to/elish-base-c581af28 \
  --out  /path/to/elish-prepared
```

该命令会按固定顺序校验并应用本仓库中已跟踪的全部内核/板级补丁（包括三态 Fence、早期看门狗、显示帧节奏、性能调优、GPU 预算、R45 看门狗、AppSync、受管 RAM、三簇编码软绑定与 FairPlay 驱动）。

## 4. 生成配置并构建

```bash
python3 -B scripts/build-elish.py init-config --out elish-build.toml
```

编辑 `elish-build.toml` 填好路径后执行：

```bash
python3 -B scripts/build-elish.py doctor --config elish-build.toml --strict
python3 -B scripts/build-elish.py build  --config elish-build.toml --dry-run
python3 -B scripts/build-elish.py build  --config elish-build.toml --tag elish-latest --jobs 8
```

产物将输出到 `out_dir`（默认 `./.local/build-out/`）：

- `elish-latest-debug-hil.img`
- `elish-latest.manifest.json`

## 5. 常见问题

- **`patch` / `mcopy` / `fsck.fat` 缺失（Windows）**：推荐在 WSL2（Ubuntu 24.04）中运行 `scripts/build-elish.py`，Windows 仅执行 `fastboot boot`。
- **基线 commit 不匹配**：确认 `--base` 仓库位于 `c581af28b1be8bb5b2e68ddf3bfb6106c57c1058` 且工作树干净。
- **需要启用三簇编码线程软绑定**：在 `build` 命令中追加 `--encode-prime`。
