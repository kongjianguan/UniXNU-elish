# 来源记录

原始网络响应、补丁与归档位于 `.local/upstream/core/raw/`、`.local/upstream/core/work/repos/` 与 `.local/upstream/core/*.json`。本目录只保存可复验记录与候选补丁。

## 官方仓库快照

实时状态保存在 `.local/upstream/core/live-prs.json`，查询时间为 `2026-12-15T15:40:38+00:00`。下表为默认分支当时提交：

| 仓库 | 默认分支提交 |
| --- | --- |
| `UniXNU/UniXNU` | `46e733132a52b16fb92f12802cfbe244814e6f2b` |
| `UniXNU/GopFramebuffer` | `f39d82b40cab5a77c9f54c78585e58a6b46dc28e` |
| `UniXNU/ShengUfs` | `c0da442d4ff7fe8c10075dc9b9f802ec8eaf99f9` |
| `UniXNU/ArmCpu` | `071fc8efce52268918ce8d839c6a2721ab3d8bbf` |
| `UniXNU/DarwinBoot` | `59fcf5d493a579d1a8a81b758a06686ff23f3910` |
| `UniXNU/ArmDTPlatform` | `e8bd8d5de395c6cbc00d762c1bef57dbd15a448d` |
| `UniXNU/RamBlock` | `6064725b51e8fcb810558a54d0f2e5e460570ae3` |
| `UniXNU/AdrenoMetal` | `bfb49d4e7230e03898a51dea0d51c2ba79e69645` |
| `UniXNU/Ath12kWifi` | `1846d2db2bc0adba9ce5a3de7283a958544ef94c` |
| `UniXNU/QcaBluetooth` | `745fa8722f8c65e7f63bdd84e4158e7d58d7bfcd` |

## 原始 PR 补丁

所有补丁来自 `gh pr diff`。SHA-256、检查目标与退出码记录在 `verification.json`。

| 逻辑编号 | head SHA | `.local/upstream/core/raw/` 文件名 |
| --- | --- | --- |
| `ShengUfs#18` | `18eb14887fbc7a36f5da73207b752e6d444b5b2e` | `ShengUfs-18.patch` |
| `ShengUfs#11` | `1f9c8622d599c1b32d408ddae52ff3fdd03b455f` | `ShengUfs-11.patch` |
| `UniXNU#371` | `f450a9897849e88bd4b6c35a6f95337d58ccc99c` | `UniXNU-371.patch` |
| `DarwinBoot#9` | `791cce3658405a0a5595c2cd85635537291fba06` | `DarwinBoot-9.patch` |
| `UniXNU#248` | `aa3ce2b05811523db18c1b734d3cd9bd3ddbff24` | `UniXNU-248.patch` |
| `RamBlock#7` | `e073e0609c52d11b3e5980c9dc606ab11c2841c0` | `RamBlock-7.patch` |
| `DarwinBoot#6` | `037c25db52326f4077ace82103d2a7f2b4a725d6` | `DarwinBoot-6.patch` |
| `GopFramebuffer#10` | `e71166662503d647bc14d596fcacb907fe93f61f` | `GopFramebuffer-10.patch` |
| `AdrenoMetal#85` | `d24bda941127f15f64d352aeb3d3038f72d71ad6` | `AdrenoMetal-85.patch` |
| `UniXNU#376` | `785ed61febf06d7f3c36e62756e2765baf8d5334` | `UniXNU-376.patch` |
| `AdrenoMetal#87` | `d5aa0a56bd75427da741182ff32c74be81719f02` | `AdrenoMetal-87.patch` |
| `AdrenoMetal#88` | `c50c839a17cfb0c6a003210a14772f7d54c27a14` | `AdrenoMetal-86.patch` |
| `AdrenoMetal#89` | `b077ca6e4ea58119f12c3a5ace4075f52132b988` | `AdrenoMetal-89.patch` |
| `AdrenoMetal#90` | `09429d0bbe306374030c4e6010be85065436d476` | `AdrenoMetal-90.patch` |
| `ArmCpu#11` | `6cbd162015e59ea2c547e7318fe39e50a70b0356` | `ArmCpu-11.patch` |
| `ShengUfs#17` | `2c1780a742f718a2946a5da8ed6d5349d4121e8d` | `ShengUfs-17.patch` |
| `UniXNU#374` | `e95456f4acdce56fb81c99a4935e33cfb795f2bd` | `UniXNU-374.patch` |
| `ArmDTPlatform#2` | `108b843579da51550394b124052367637ddfcabc` | `ArmDTPlatform-2.patch` |
| `ArmDTPlatform#3` | `ae789e168b3da7b3ae7489aed1ecb3fc70baaf36` | `ArmDTPlatform-3.patch` |
| `GopFramebuffer#16` | `33e1ccbdc01a468db634ec8f6241743b627ede19` | `GopFramebuffer-16.patch` |
| `AdrenoMetal#86` | `33d40bd421812ca72a95c5ae9aed14f1f6b1e8b9` | `AdrenoMetal-88.patch` |
| `UniXNU#249` | `f1418d816c1d86bec040a21449ebaf9e507eba80` | `UniXNU-249.patch` |
| `UniXNU#377` | `0532c9526afec64bee00f88ffd97603ea73bcd13` | `UniXNU-377.patch` |
| `ArmCpu#10` | `a46eb5f39c0082df6cca1007ce3a656c5dcead7d` | `ArmCpu-10.patch` |

## 候选补丁来源

- `AdrenoMetal#85`：`AdrenoMetal-85.patch`，SHA-256 `7257b79557d4b6b191b93cfca68997ec26337209d4b8f46ee1b4f3edac39e8a9`，1275 字节。
- `AdrenoMetal#87`：`AdrenoMetal-87.patch`，SHA-256 `8c75b4724787d5aff6b7632480ab82ad5f2841b4903befbfb24847a61521a6c0`，2589 字节。
- `AdrenoMetal#90-perf-k47`：`AdrenoMetal-90-perf-k47.patch`，SHA-256 `6284c45ebfad7a899012b3a689400430d19e54b14a31f330f345b9ede82f0ab8`，2573 字节。
- `ArmDTPlatform#2`：`ArmDTPlatform-2.patch`，SHA-256 `b0e3c4742de4b0126a6a4509aacb20a205eccdc76e70da1c49110d18c4f30dd4`，3434 字节。
- `ArmDTPlatform#3`：`ArmDTPlatform-3.patch`，SHA-256 `b460bdbc3412464ba3c60de3f8b565520b61aa8d716712c64cb35bed8ffeff1d`，4544 字节。
- `UniXNU#376-xnu-10063-only`：`UniXNU-376-xnu-10063.patch`，SHA-256 `4af5cbd1141d3c319fc5998a34424ea5cadcf7e35f12ddc0e9e1693d7a6bafd4`，856 字节。

`AdrenoMetal-90-perf-k47.patch` 根据 `AdrenoMetal#90` 的三处等义替换，按 `perf-k47` 使用的 AdrenoMetal 源码文件重新生成统一差异。

`UniXNU-376-xnu-10063.patch` 从 `UniXNU#376` 原始补丁中只保留 `patches/xnu/native-4k-bootstrap-capacity.patch` 部分。

## 观察快照

`.local/upstream/watch/2026-12-15T133218-0000.json` 是仓库原有观察脚本生成的快照，包含 1228 个仓库，检查时间为 `2026-12-15T13:32:18+00:00`。该快照的 `errors.discovery` 说明搜索结果不完整，且实时查询已发现其滞后期间新增的 `UniXNU#377` 等 PR。

最新拉取的 `.local/upstream/watch/2026-12-15T154002-0000.json` 检查时间为 `2026-12-15T15:40:02+00:00`，覆盖 2942 个仓库，无错误。所选 10 个官方仓库的默认分支提交和开放 PR 数量与 `live-prs.json` 一致。
