# Run 38 证据记录

全部数据取自 2026-12-05 真机 `551038f4` 的临时 `fastboot boot` 与 WSL 构建目录 `/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-38-usb-ceiling`。

## 产物哈希（evidence/artifact-sha256.txt）

| 文件 | SHA-256 |
|---|---|
| `images/elish-v2-b2-persist-v4-sprint-hil-38-usb-ceiling-debug-hil.img` | `f0c04984c1113866027320f46dda09be38c4634ea139bfe62aad18261755fb75` |
| `images/kernel.macho` | `3f22daccbee88e8a8a064f741150416a03af1e3aa5cd89a493a06b1c2c035c26` |
| `images/kernel.macho.gpuaddon` | `acbb06f569b56e094f97e242a1b8595c7a2191d83333d3601ef03c7db574d957` |
| `images/kernel.macho.trustcache` | `4cad51099d6edae01b2de6e571901d80ee5a0be0079c2c8054d26fdaf1674fa7` |
| `images/release-recipe.toml` | `64c6cc49562384b66213aa4573304b99f4a92bf27736559d13c90af5e23840bc` |
| `images/board.toml` | `750364dd61426b9b373442fb51052c4aaa90c83a49f189d97261fd82c3ccf3fd` |
| `images/unixnu.toml` | `3b5c5cb4f9d3ee6c33780b439b2653d80e092f274cf56decbdb1130df14c7f44` |
| `images/build-receipt.json` | `66c9eb86a95e124b2bcc3251862823c31ded5c0e9c129f6524074e7951a071b1` |
| `images/pack-receipt.json` | `b96f1d0611eda748001321dc414d24fac40831e93d78b485f7b90655d86c463e` |
| `signed/NativeAdrenoMetal.bundle/NativeAdrenoMetal` | `bc1e5db15fccf271257819033588b7f1500fcaa65ef57ecc41b07de2437e5d7f` |
| `signed/adrenoprobed` | `5c6df77086e4299f215798c06e8169a96739d5c19e5d283c56a3a685027ab65d` |
| Run 26 基线镜像 | `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f` |

## 内核构建凭证（evidence/kernel-build-receipt.json 摘要）

- `kernel_sha256` `3f22daccbee88e8a8a064f741150416a03af1e3aa5cd89a493a06b1c2c035c26`
- `unstripped_sha256` `5e1b7ccf7501529dafb01042a7501c896455f0355001f47c231744902524f190`
- `baseline_kernel_sha256` `3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09`
- `run27_kernel_sha256` `2623d25c1fc10872e457d16c7230aa35da5580da7e4adcf30f8f7989a41c5f79`
- `run37_kernel_sha256` `c41689ad08615d4ef0de708e8a5a2d3efd20edc944cedab487f753424d4a8fb9`
- `functions_compared` 30455
- 归档：`libShengUfs.a` `ec12d9b324b8e6f03a6b15915f502b77c05ee676d369167185d565113f05b554`，`libUsbCdcAcm.a` `c577033d7f25d1b7f7d64d99b6bdd1596b01e1e469af1fdd38715cd22b04d582`，`libT970Wifi.a` `13ecbfd4317d7bf0c7d04f1b884b41686f65b14c12361286efde2c37691b358d`
- 对象：`QcomDwc3.o` `d09b512eade4bbc39aacf78a9b656b0d80433ebdc15da5d1935ece10588c516c`，`ElishUfs.o` `eb799383674c4da3297d94611c138ee1829579ba213c2c7f0f829fd03c040c19`，`ElishUfs.late.o` `f1763f071614816d2ca68821abafb9f70de7cfc734315ad702a5add67f3a5677`，`kern_exec.o` `22ebe43f8f959b741469a9b88c7af5083ef358dbc7e862b2ed3de3521c93e268`
- `usb_functions_changed`：`__ZL17elishUsbLogWorkerPvi`、`__ZN12_GLOBAL__N_112endpointHaltEjb`、`__ZN12_GLOBAL__N_112inspectSetupEv`、`__ZN12_GLOBAL__N_113configureDataEb`、`__ZN12_GLOBAL__N_113startTransferEjPKvjj`、`__ZN12_GLOBAL__N_115startControllerEv`、`__ZN12_GLOBAL__N_117restartControllerEv`、`__ZN12_GLOBAL__N_16notifyEv`、`__ZN12_GLOBAL__N_17commandEjjjj`、`__ZN12_GLOBAL__N_17serviceEv`、`_elish_usb_cdc_start`、`_elish_usb_cdc_stop`、`_usb_cdc_write`
- `kern_exec_functions_changed`：`_elish_debug_close`、`_elish_debug_device_peek`、`_elish_debug_device_receive`、`_elish_debug_device_sent`、`_elish_debug_device_start`、`_elish_debug_open`、`_elish_debug_write`

## 门禁输出（evidence/stage3-final.txt）

```
f0c04984c1113866027320f46dda09be38c4634ea139bfe62aad18261755fb75  images/elish-v2-b2-persist-v4-sprint-hil-38-usb-ceiling-debug-hil.img
72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f  sprint-hil-26-gfx-wifi/images/elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img
64c6cc49562384b66213aa4573304b99f4a92bf27736559d13c90af5e23840bc  images/release-recipe.toml
3f22daccbee88e8a8a064f741150416a03af1e3aa5cd89a493a06b1c2c035c26  images/kernel.macho
66c9eb86a95e124b2bcc3251862823c31ded5c0e9c129f6524074e7951a071b1  images/build-receipt.json
f316fa1df6f68f2ad5766789cd3243be0d0003aa8d56a52f8adfc70b89c43e38  preflight/report.json
receipt kernel 3f22daccbee88e8a8a064f741150416a03af1e3aa5cd89a493a06b1c2c035c26
receipt image f0c04984c1113866027320f46dda09be38c4634ea139bfe62aad18261755fb75
receipt recipe 64c6cc49562384b66213aa4573304b99f4a92bf27736559d13c90af5e23840bc
preflight PASS (0 blocks) PASS blocks=0
wt_head=c581af28b1be8bb5b2e68ddf3bfb6106c57c1058
wt_status=clean
core_diff=773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd
core_staged=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
stage3=PASS utc=2026-12-05T12:40:29Z
```

Stage 1 日志尾部（evidence/stage1.log）：`PASS (0 blocks) preflight/report.md`；`preflight/report.json` 的 `verdict` `PASS`、`summary` `PASS (0 blocks)`、`blocks` 0。

## 受保护源码树（每阶段前后各一次）

kernel、daemon、fingerprints、pack、stage1 五个阶段的 `evidence/protected-<phase>-{before,after}.txt` 头部四行完全一致：

```
wt_head=c581af28b1be8bb5b2e68ddf3bfb6106c57c1058
wt_status=clean
core_diff=773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd
core_staged=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
```

## 实机测量原始输出（探针耗时行）

最终镜像 `f0c04984` 三轮，`C:\hil-runs\run38-usb2-ceiling\bench.log` 与 `bench\raw-probe8.bin` 对应：

```
1 MiB :  WAIT_PING 10 raw 35507 / 20 raw 43211 / 30 raw 59547 / 40 raw 75642
         USB_PING OK raw 77887
         BINMODE b'OK' seconds 0.019 raw 77916
         BENCH b'OK' seconds 0.131 raw 1048843
         THROUGHPUT 7.61 MiB_PER_S
4 MiB :  WAIT_PING 10 raw 33002 / 20 raw 40581 / 30 raw 56880
         USB_PING OK raw 66721
         BINMODE b'OK' seconds 0.025 raw 66873
         BENCH b'OK' seconds 0.509 raw 4195988
         THROUGHPUT 7.87 MiB_PER_S
16 MiB:  WAIT_PING 10 raw 33060 / 20 raw 40635 / 30 raw 57104 / 40 raw 66350
         USB_PING OK raw 66350
         BINMODE b'OK' seconds 0.013 raw 66379
         BENCH b'OK' seconds 0.939 raw 16783732
         THROUGHPUT 17.05 MiB_PER_S
```

更早镜像的对照测量：`8f3d4e4e` 16 MiB `BENCH b'OK' seconds 0.797 raw 16781193` 20.08 MiB/s、4 MiB `seconds 0.322` 12.43 MiB/s、1 MiB `HDR (42, 0, 131072, 347512356)` `BENCH b'ERR' seconds 2.281`；`ea51cb37` 1 MiB 10.71 MiB/s、4 MiB 21.65 MiB/s。

## 每轮 HIL 收尾

```
1 MiB : {"serial":"551038f4","fastboot_back":true,"staged_image_exists":false,"digest":"f0c04984...","port":"COM12","checked_at":"2026-12-05T12:51:39Z","lock_exists":false}
16 MiB: {"serial":"551038f4","fastboot_back":true,"staged_image_exists":false,"digest":"f0c04984...","port":"COM12","checked_at":"2026-12-05T13:02:59Z","lock_exists":false}
4 MiB : {"serial":"551038f4","fastboot_back":true,"staged_image_exists":false,"digest":"f0c04984...","port":"COM12","checked_at":"2026-12-05T13:14:11Z","lock_exists":false}
```

## 配额

- Mac 仓库 `/Users/he/workspace/git_repo/UniXNU-elish` 26.31 GiB（上限 30 GiB）
- WSL `build/` 8257571875 字节 = 7.69 GiB（上限 15 GiB）
- WSL 根文件系统已用 114345046016 字节（容量 1007 GiB）
