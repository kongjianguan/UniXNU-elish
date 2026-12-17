# elish 21H461 FairPlay 服务与调试镜像

## 内核与用户进程

XNU 在启动 launchd 前通过 IOResources 发布两项服务。IOKit 通过实际类名匹配 com_apple_driver_FairPlayIOKit 和 AvpFairPlayDriver，并按各自的 IOUserClientClass 创建连接。/product 的 udid-version 使用值为 2 的四个字节。型号取自 21H461 构建配置的 iPad7,1。

内核使用 XNU 的 SHA-256 和 corecrypto HMAC。软件身份使用 iDroid PR #2294 的公开常量，设备身份、限定范围的签名、硬件信息、设备类型和配置帧分别为 104、140、24、16、144 字节。selector 40 在没有 CryptoRPC 提供程序时返回 kIOReturnUnsupported，输出长度为零。描述符输入上限为 1 MiB。

21H461 的 launchd 缓存已有 identityservicesd、fairplayd.A2、fairplaydeviceidentityd、akd、accountsd、appstored 和 amsaccountsd。内核生成的 disabled.plist 已移除 com.apple.identityservicesd。项目自有的 adrenoprobed 在启动时打开两项服务，分别调用 selector 23 和 26，输出实际返回码、长度和内容校验结果。签名清单按该进程的 CDHash 登记。Apple 平台守护进程注入和 AMFI 绕过未实施。

## 宿主机验证

在仓库根目录执行，第二条命令的参数为 iDroid 源码的 kernel 目录。参考源码来自 tiann/iDroid PR #2294 的原始差异，提交为 76165dcfaa5b2867b44ef09297a07b14756f237b。脚本核对 fairplay.cpp 和 fairplay.h 的 Git 对象编号后编译参考实现。

~~~sh
bash drivers/ElishFairPlay/tests/run.sh
bash drivers/ElishFairPlay/tests/run.sh .local/fairplay-hil/pr/kernel
~~~

macOS arm64 使用 AddressSanitizer 和 UndefinedBehaviorSanitizer。固定向量覆盖 RFC 4231、KeySeed、IdentityBlob 和 ScopedBlob。边界检查覆盖 selector 0 至 5、7、8、21、22、23、26、40、100，硬件查询类型 1 至 20，短缓冲区状态字、无效参数、逐字节篡改和并发计数。对照测试将两端型号设为 iPad7,1，逐次比较返回码、实际输出字节及成功返回的长度。

~~~text
PASS RFC4231 SHA256/HMAC, selectors 0-5/7/8/21/22/23/26/40/100, kinds 1-20, 898 calls + 16000 concurrent calls
PASS 36950 calls with identical results against tiann/iDroid PR 2294
~~~

## WSL 构建与读回

~~~sh
scripts/build-debug-hil.sh --tag fairplay1217c --no-pull
~~~

重建时使用新的标签。WSL 目录为 /home/misaka/workspace/unixnu-elish-build/build/hil-pack/。镜像带 900 秒 R45 看门狗，大小为 199,307,264 字节。独立运行 scripts/wsl/verify-xnu-inputs.py 验证了 XNU 提交 d8b80295118ef25ac3a784134bcf95cd8e88109f、82 份补丁的顺序与 SHA-256、显示构建产物和内核。构建进程在自己的挂载环境中追加补丁，使用独立的 ElishFairPlay 本地模块。

- fairplay1217c-debug-hil.img 的 SHA-256 为 758088ed165b1446a16f3735403bfbb2acaa89fde5abf073d297c7b120b3a46b。
- fairplay1217c.manifest.json 的 SHA-256 为 f597fe4a0599e4b2dbaf8ae4aabcf6acca39a4e25a9aa6c6a0ed732d9076e885。
- fairplay1217c.build.log 的 SHA-256 为 fe3461d3d0e6971319ae8790f3bf5446fb7551da610fac59c5acfa1c05680410。
- fairplay1217c.xnu.series 的 SHA-256 为 53f96227430987d146cb0d2c8a40ff167c8ad1bfad3a48c89a659c1224931c6d。
- kernel.macho 的 SHA-256 为 75476f4749ddf92c48a969858141ceffc7f6ea30f67e373a42af3c4e21c16e3c。
- adrenoprobed 的 SHA-256 为 e4bd4a92afa9977def8d43cb21792f6cbf2004ea9f807d4a5740e0e9fdd0cef9，CDHash 为 68e60c4227827c3bf5c5cacb94a7bae7e2b102b2。

六项符号检查覆盖初始化入口、两个服务类、两个客户端和 selector 分发。打包后重新解包，核对 BootShim、内核、启动配置、gpuaddon 和 trustcache。取回 WSL 中的小型客户端执行 codesign --verify --strict，签名有效，entitlements 与原始 adrenoprobed 一致。

## 真机状态

本次未启动 FairPlay 镜像。hc:t28 连续使用平板执行 door73z 和 door73aa。07:23 UTC 复核时，进程 9034 正在运行 live-local-bindfix.py door73aa 并持有 .local/p2-work/board.lock，串口记录显示 900 秒看门狗已启动。占用证据位于 .local/gfx-hil/door73aa/boot.log 和 .local/gfx-hil/door73aa/console.log 第 6 行。

两项服务的真机注册、Apple 进程能否打开连接、identityservicesd 的运行状态及 Weather 的 AMSFairPlayGetHardwareInfo 和 AMSFairPlayGetDeviceType 是否仍返回 -42184 均待实测。核对 [elish-fairplay] 日志时应按进程名区分 adrenoprobed 自检与 Weather 或 fairplayd 的实际调用。历史错误见[天气实测报告](../../20261214/elish-weather-display/REPORT.md)。
