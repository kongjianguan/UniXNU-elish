# A8 文字与贴图读回诊断

补丁文件为 `drivers/AdrenoMetal/bridge/metal-alpha-audit.patch`。补丁的基线为现有完整补丁链应用 `metal-encoding.patch` 之后的 `NativeBridgeMetalFrontend.mm`，正确插入位置在 `metal-encoding.patch` 之后。

## 现有证据

证据来自 `.local/gfx-hil/pipeline-01-title/console.log`。

- 第 8416 行：`r1=a8 14073 132 05040302`。A8 片段绑定累计 14073 次，`replaceRegion` 累计 132 次，swizzle 为 identity。
- 第 8986 行：`r1=ag 01000100 000003e8 00020018`。纹理尺寸为 256x256。CPU 上传样本的 coverage 为 solid=0、edge=1000，与均匀 `0xcd` 初始清除内容一致；GPU 读回 coverage 为 solid=2、edge=24，与字形写入之后以 0 和 255 为主的内容一致。
- 第 9235 行：`r1=ah 00ff0061 b9d7658e 185 0`。GPU 读回包含 185 个灰度值，范围覆盖 0 到 255，`gAlphaEqual=0`。
- 第 9472 行：`r1=ab 00000001 3 0 6 0`。`gAlphaChecks=3`，`gAlphaFailed=0`。
- 第 5536、9511、13368 行：`r1=ac 3 0 215 0`、`r1=ac 4 0 216 0`、`r1=ac 15 0 2162 0`。A8 blit 次数由 215 增长到 2162，`gAlphaPartial` 与 `gAlphaRejected` 全部为 0。
- 第 12939、16840、20761 行重复出现 `gAlphaEqual=0`。

结合 14073 次 A8 绑定、215 到 2162 次 A8 blit 与 coverage 差异，现有读回在纹理经历大量写入之后仍然沿用 `replaceRegion` 阶段的 `0xcd` 样本，因此 `gAlphaEqual=0` 无法判定 GPU 上传路径存在数据损坏。

## 根因分析

- `fullAlphaUpload` 与 `alphaUpload` 只在 `replaceRegion` 中更新。后续 `copyFromTexture`、`copyFromBuffer`、render attachment、resolve attachment、compute ShaderWrite、`useResource` 写用途、mipmap 生成、purgeable 状态变化、`makeAliasable` 以及纹理视图共享存储等路径都没有清除这个状态。
- `gAlphaBlits` 是全局累计值，无法证明具体某一张纹理被写入。
- `checkAlphaRead` 在源 command buffer 提交之后才读取 `alpha.fullAlphaUpload` 与 `alpha.alphaUpload`，后续完整上传会替换快照，无法证明读回对应源 command buffer 使用的那一次上传。
- 候选纹理按全局 `gAlphaSources` 序号选择，条件为 `n<2 || n==5000 || n==10000`。这个条件可能选中尚未上传或已经修改的纹理，并且在 10000 次绑定之后停止采样。
- `gAlphaChecks` 在任意读回完成时累加，包括 `fullAlphaUpload=NO`、`gAlphaCpu=UINT32_MAX` 的情况，因此这个计数混入了无法比较的样本。
- 原有 `measureAlpha` 只读取 64 行并且只计算 32 位 FNV hash。局部区域写入或没有采样到的行可能被遗漏。
- `copyFromBuffer` 写入 A8 时只增加 `gAlphaBlits`，没有建立 CPU 上传快照，这个写入路径不能作为“同一次上传”的比较依据。
- 纹理视图、`MTLHeap` 纹理、buffer-backed 纹理以及 IOSurface-backed 纹理可能与其他资源共享存储。缺少别名跟踪时，父纹理的快照无法可靠代表读回时的存储内容。

## 实现

`NBTexture` 增加了 `_alphaGeneration`、`_alphaUploadGeneration`、`_alphaPristine`、`_alphaShared` 与 `_alphaSample`，这些状态在 `@synchronized(self)` 保护下读写。只有满足以下条件的 `replaceRegion` 调用会建立新的有效快照：上传成功，mipmap level 为 0，slice 为 0，origin 为 0，区域覆盖完整纹理，纹理类型为 `MTLTextureType2D`，深度、采样数、数组长度全部为 1，行跨度足以覆盖宽度，并且 `width*height <= 1 MiB`。局部上传会清除有效状态。

`alphaSnapshot` 接受的纹理范围限定为尚未共享存储、尺寸不小于 64x64、不超过 1 MiB 的独立 A8 纹理。存在纹理视图父对象、buffer、IOSurface、`MTLHeap` 归属、`_alphaShared` 标记、非 2D 类型、多采样、memoryless 存储、drawable 或 framebuffer-only 状态的纹理都不参与干净样本比较。创建纹理视图与调用 `makeAliasable` 会将父纹理标记为共享存储，`setPurgeableState` 请求状态变化时会使快照失效。

所有 A8 目的写入路径都调用 `alphaInvalidate`：非空区域 `copyFromTexture` blit、非空区域 `copyFromBuffer` blit、render color/depth/stencil attachment、resolve attachment、带 `MTLTextureUsageShaderWrite` 的 compute 纹理绑定、带 `MTLResourceUsageWrite` 的 compute 与 render `useResource`，以及 `generateMipmapsForTexture`。

片段纹理绑定时，只有通过 `alphaSnapshot` 的纹理才增加 `gAlphaEligible`。被选中的样本会把上传代次与完整快照保存到 `NBCommandBuffer`。`checkAlphaRead` 在提交读回 command buffer 之前检查纹理代次、有效状态与快照；读回完成回调再次执行相同检查。完成回调同时验证 command buffer 状态为 `MTLCommandBufferStatusCompleted`、读回宽高等于原纹理宽高、每像素字节数为 1、缓冲区长度足够。

读回逻辑为 A8 诊断新增 `@"full":@YES` 标记，`dumpEncodeReads` 会复制全部行，并在读回描述中写入 `encoded` 标记以记录 blit encoder 是否创建成功。完成回调验证 `encoded` 为真，避免将创建失败的空读回计为有效样本。`measureAlpha` 遍历全部像素，同时计算 coverage、range、32 位 hash 与 64 位 FNV digest。只有通过代次与快照检查的同一次上传比较才增加 `gAlphaChecks`；只有 32 位 hash 与 64 位 digest 都相同时才增加 `gAlphaEqual`。在读回前或读回完成前失效的样本增加 `gAlphaSkipped`，这个数值作为 `ac` 输出的第五个字段。

`gAlphaFailed` 继续用于 command buffer 创建失败、读回执行失败或读回参数验证失败。`copyFromBuffer` 写入 A8 时仍然增加 `gAlphaBlits`，同时使上传快照失效，并且不会建立新的 CPU 上传快照。

## 验证结果

离线验证脚本为 `sprints/20261215/alpha-audit/verify.py`，验证结果保存在 `sprints/20261215/alpha-audit/verification.json`。

- 基线源码 SHA-256 为 `da5463345ee19c82a698b3a570e128c1c2921321c9412b4b0af802dedb7864d8`。
- 新补丁 SHA-256 为 `dc1ba58056e9bf023a4b159efecdd582d09220d667b59d7c5d10e59ef2ad198a`。
- 应用新补丁之后的源码 SHA-256 为 `dc01b7cfe0a916010dd18e4ef8f4127d1684274eb739ee8c007307ec2c86a0ff`。
- `patch --dry-run -p1 -F0 -i drivers/AdrenoMetal/bridge/metal-alpha-audit.patch sprints/20261215/alpha-audit/work/base.mm` 退出状态为 0。
- `verify.py` 使用 `.local/gfx-work/p2-display/source.py` 的零容错补丁应用逻辑完成完整补丁链重建，并且确认新补丁只修改 `NativeBridgeMetalFrontend.mm`。
- `metal-layer-light.patch` 的 SHA-256 保持为 `34a878e689dc9dec38554ecf6f475c943a1d72818ccd04e98e85af2dc0850671`。
- `metal-encoding.patch` 的 SHA-256 保持为 `94970183f33e10fce87e9a17543dd1ac76d6e09bbbaea83aed502dccb000a066`。
- `metal-display-pass.patch` 的 SHA-256 保持为 `39d7499fc0454ab4ce697875e86ee10a26e5e3e3118fe4632c12c195a23442a5`。
- `build-display.py` 的 SHA-256 保持为 `70af27f5c24469d461a6fc75c8297069353cf9dd73dad0b69fd30c2ecdfbaffe`。
- `git diff --check` 退出状态为 0。

## 使用说明与限制

`build-display.py` 当前补丁列表在 `metal-encoding.patch` 结束。集成时需要在 `metal-encoding.patch` 之后追加 `metal-alpha-audit.patch`。

后续运行日志中，`ab` 的第二个字段 `gAlphaChecks` 表示已经确认没有修改并且属于同一次上传的有效比较次数，`ah` 的第四个字段 `gAlphaEqual` 表示其中内容一致的次数，`ac` 的第五个字段 `gAlphaSkipped` 表示样本在读回前被失效的次数。`gAlphaChecks` 大于 0 同时 `gAlphaEqual` 小于 `gAlphaChecks` 时，才能确认存在真实的 A8 上传与读回差异。`gAlphaChecks` 为 0 时，需要结合 `ac` 中 blit 计数与 `gAlphaSkipped` 判断是否存在干净样本。

超过 1 MiB 或小于 64x64 的 A8 纹理、`MTLHeap` 纹理、buffer-backed 纹理、IOSurface-backed 纹理以及纹理视图都会被排除在干净样本之外，因此这些纹理不会增加 `gAlphaChecks`。本任务没有执行编译与真机运行，也没有产生新的 A8 运行日志，真实设备上的 A8 上传一致性仍需要集成补丁后通过新日志确认。

## queue15 与 queue17 复核

- `.local/images/gfx-budget03` 的 `build-receipt.json` 与 `readback/build.json` 均未列出 `metal-alpha-audit.patch`，构建产物时间早于补丁创建时间；`NativeAdrenoMetal` 二进制只包含旧的四字段格式字符串 `ac %u %u %u %u`，没有五字段格式。当前 `drivers/AdrenoMetal/bridge/build-display.py` 的补丁列表仍止于 `metal-encoding.patch`。
- `queue15-textures` 与 `queue17-textures` 均运行同一 `gfx-budget03` 镜像，任务状态均为 `failed`。`queue15` 记录 `CDC response timed out` 且缺少看门狗到期记录；`queue17` 的 `texture-residency` 记录 `TCP connection closed prematurely`，没有取得纹理测试结果。
- 两份 `console.log` 均未出现 `r1=(a8|ag|ah|ab|ac) ` 行，只有 `r1=adrenopro` 与 `r1=P4`，没有 A8 上传、读回或 `gAlphaEqual` 读数。
- 镜像内 `tools/adrenoprobed/TextureResidency.mm` 只创建 36 张 2048x2048 `MTLPixelFormatRGBA8Unorm` 私有纹理，通过 blit 上传并读回 576 MiB，未产生 A8 样本。
- 当前共享代码中的 `metal-layer-light.patch` 哈希仍为 `34a878e689dc9dec38554ecf6f475c943a1d72818ccd04e98e85af2dc0850671`，仍保留旧的四字段诊断逻辑。`work/base.mm` 哈希仍为 `da5463345ee19c82a698b3a570e128c1c2921321c9412b4b0af802dedb7864d8`，`patch --dry-run` 仍成功。
- 结论：新补丁尚未进入实际运行镜像，queue15 与 queue17 也没有产生 A8 比较结果，真实设备上的 A8 上传读回是否损坏仍无可信新证据。旧日志中的 `gAlphaEqual=0` 仍只能说明样本被后续 blit 修改，不能作为 GPU 上传损坏的证据。
