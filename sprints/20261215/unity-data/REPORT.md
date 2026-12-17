# UNITY-DATA · 邦多利 10.1.3 build 32

**验收未通过。** 真机 `pipeline-01-title` 与 `queue02-ready` 均已复算安装资源 74/74，合计 427013457 字节，失败项为 0。历史三次启动至首次主页初始化分别记录 15、0、0 条明确的主数据加载错误，首次的 15 条均涉及游戏文案。设备运行时主数据预期清单与 500 个真机字形的完整证据仍缺失。[正式条件](../../../NEXT_DAG_PLAN.md#unity-data--unity-主数据字体图集与字形覆盖) · [脱敏结果](results.json)

## 安装资源与版本差异

真机 `play-1411` 的 `002.txt` 由 `ls-info` 返回，登记为 10.1.3 build 32。三次完整启动与四次标题启动的进程路径均匹配这份登记。核对启动镜像、门禁、安装包及执行文件摘要。旧版登记为 9.4.3 build 22。[旧版登记](../../20261212/rel-bangdream-120/bd24-repeat/installed.json) · [客户端准入](../../20261214/client/REPORT.md)

- 真机 `pipeline-01-title` 请求 007 至 166 与 `queue02-ready` 请求 011 至 170 分别经 `verify-collection.py --replay` 逐字节复算。两次均核对 160 条回执、8 个目录及 74 个 `Data` 文件，未发现额外、缺失、不可读或摘要不符项目，累计 427013457 字节全部匹配。两份脱敏报告的 SHA-256 分别为 `fe278e804b77c55fdd9cd6a8bd34f4ac49deaa8367eed49f8c5a5072fb494c30` 与 `a7229bba486ee3c6f57150a48ef7967658387183956d82b847de0e201f22bab9`。复算退出码均为 2，表示缺少可信运行时主数据预期清单，安装包资源核验完整通过。[首次真机报告](pipeline-01-title-007-data.json) · [第二次真机报告](queue02-ready-011-data.json)
- 旧版 IPA、安装归档和历史清单 71/71 一致。目标版独立核查原始 IPA、原包 `CodeResources` 的 SHA-1 与 SHA-256、签名归档及归档 `CodeResources` 的 SHA-256，`Data` 共 74/74 一致，合计 427013457 字节。归档共 594 项，含 590 个与原包相同的文件、2 个签名程序和 2 份封存清单。[历史清单](../../20261212/rel-bangdream-120/prior/data.json) · [资源核验](resources.py)
- 71 个历史路径中，36 个内容相同、35 个内容改变、删除 0 个。新增 3 个音频文件。`packages.delta` 按旧清单路径排序，从 1 开始列出对应序号。
- 目标版 31 个 Unity 容器的 111 个外部引用均可解析。资源索引共 4167 项，4162 个非空引用均找到对象。5 个空引用中，3 个着色器路径与旧版相同，2 个预制件路径为新增。709 段纹理与 1 段网格的外部读取范围均在文件内。
- 本地文案 414 项增至 434 项，新增 20 项，已有内容变更和删除均为 0，两版共用 1 个空值。索引中名称含 `master` 的唯一项目指向纹理。包内未查到 `AssetBundleManifest` 对象。运行时预期主数据总量及设备持有情况仍未知，`manifest_coverage_pct`、`missing_data` 保留 `null`。

## 启动日志

按设备启动标识、游戏进程、线程和时间核对 `tracev3` 与系统日志索引，再核对应用、Unity 组件、事件地址和历史摘要。两次系统启动中有三个独立游戏进程。`owner-1412` 请求 071、072 确认前一进程退出，076 重新启动。五份采集共 1991 条，去重后 1763 条。首条可核实 Unity 事件至首次主页初始化共 438 条。时间以 `TitleController.GameStart` 为零点。[启动核验](startup.py)

| 运行与请求 | 采集目录 | 启动范围内事件 | 主页时间 | 主数据错误 |
|---|---|---|---|---|
| `owner-1412` 031 | `current` | 200 | 431.269 秒 | 15 |
| `owner-1412` 076 | `restart`、`draw` | 119 | 88.108 秒 | 0 |
| `sound-1412` 035 | `launch`、`live` | 119 | 176.742 秒 | 0 |

首次启动在 9.366 至 15.962 秒出现 4 条错误，142.012 至 143.326 秒出现 11 条。15 条均经过 `LoadMasterData`、`GetMasterWordingCollections` 和 `LoadWordData`。每条在同一线程伴随主数据可能丢失和未加载的提示。按明确的 `master data load error.` 计数，15 为错误下限，缺失文件数量未知。

三次启动在主数据后处理阶段均提示相同的 3 个配置编号类型为空，首次涉及保存，后两次涉及下载。首次提示出现在 152.958 秒，晚于最后一条文案加载错误。每次另有 2 条脚本引用缺失提示。旧版四份进程日志各有 4 条主数据错误。[旧版日志](../../20261212/rel-bangdream-120/unity/pid-406.log)

`input23-region`、`audio24-title`、`ram31-title`、`ram32-title` 各有 48 条 Unity 记录，止于标题初始化。三份 `CLIENT` 准入记录覆盖登录页。以上记录均缺少到达主页的完整启动区间。

## 字形与灰块

两版各有 9 份不同的嵌入字体，文件摘要集合相同。目标版共 13 个字面，10 个非空字体纹理引用均可解析。用 fontTools 逐项检查字符映射及轮廓边界，本地文案的 579 个汉字、86 个平假名、90 个片假名、52 个英文字母和 10 个数字共 817 个码位均至少有一个字面提供非空轮廓。

标题提示排除标点后抽查 48 个字位。取字格中央约 76% 的宽高，RGB 各通道在 128 至 155 且极差至多 8 的像素占 90% 以上，记为命中历史灰块特征。`perf12` 命中 44/48，`perf21a` 命中 0/48。四次后续标题截图各为 0/48，文字区域像素完全一致，仅计同一组 48 个位置。抽查范围限于该灰块特征。[像素核验](glyphs.py) · [字体图集实测](../../20261214/elish-performance/REPORT.md) · [画面比例记录](../../20261214/elish-weather-display/REPORT.md)

## 补采需求

1. 将 [unity-audit.inc](unity-audit.inc) 纳入受控构建并在真机到达主页后执行只读采集，在同一资源版本下保存可信主数据预期清单和运行时资源摘要。每项保留可匹配的脱敏标识、长度和摘要，核对覆盖率 100% 与缺失 0 项。接入方式见 [COLLECTION.md](COLLECTION.md)。
2. 资源更新结束后保留缓存和现有登录状态。连续三次完全退出并重开游戏进入主页。每次保留启动前后进程表、启动回执、时钟及完整 Unity 日志，检查文案与配置后处理，要求加载错误 0。
3. 采集覆盖中日英、数字与系统字体的至少 500 个编号字形。逐项关联实际字体、字号、缩放、参考轮廓和同尺寸真机测量。`glyphs`、`missing_glyphs`、`gray_blocks`、`outline_match_pct` 待测，要求缺字与灰块均为 0、轮廓匹配率至少 99%。

## 离线复算

在仓库根目录使用本机 Python 3.14、UnityPy 1.25.2、fontTools 4.64.0、Pillow 13.0.0、macOS 日志工具和已有的 `.local/gfx-work/weather-trace/target/debug/bangdream-trace`。程序按流读取两份安装包及归档，结果仅含统计与摘要。[入口](verify.py) · [凭据检查](evidence.py)

```sh
env TMPDIR="$PWD/.local/gfx-work/unity-data" PYTHONPATH="$PWD/.local/gfx-work/asset-deps" \
  python3.14 -B sprints/20261215/unity-data/verify.py \
  --legacy-ipa "$HOME/Downloads/BanG Dream!-9.4.3.ipa" \
  --target-ipa "$HOME/Downloads/com.bilibili.star-10.1.3-Decrypted.ipa"
```

默认逐字节比对 `results.json`，`--write` 重新生成脱敏结果。输出 `reproduced` 表示复算一致。当前 `FAIL` 和退出码 1 对应实测加载错误。结果 SHA-256 为 `1b4417b727017e73d6be7162f7d6793f74f34c67ca5b542775beec9020e40b4e`。

真机安装报告复算入口如下。两份报告均已复现，运行与结果摘要保存在 [STATUS.json](STATUS.json)。

```sh
python3 -B sprints/20261215/unity-data/verify-collection.py --replay pipeline-01-title-007-data.json --run pipeline-01-title
python3 -B sprints/20261215/unity-data/verify-collection.py --replay queue02-ready-011-data.json --run queue02-ready
```

原始归档在 `.local/dag-bangdream/staging/bangdream-bundle.tar.gz` 和 `.local/elish-ipa/<目标包摘要>/`。真机记录在 `.local/gfx-hil/<运行名>/` 的 `boot.log`、`requests.jsonl`、编号回执、采集清单及表中子目录的 `weather.logarchive`、`game-summary.json`。四次标题采集使用 `diagnostics/`，对应截图依次为 020、027、029、029。镜像及门禁凭据在 `.local/images/<镜像标签>/`。
