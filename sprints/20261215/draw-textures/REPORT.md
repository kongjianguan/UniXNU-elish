# 邦多利抽卡贴图 Metal 纹理路径核查

## 证据

- `.local/images/gfx-storage02/readback/build.json` 记录的 `NativeBridgeMetalFrontend.mm` SHA-256 为 `c97578c93815465bc35277b10c704a48f082f35118c70d87fac138ec534229a8`，与 `.local/gfx-work/p2-display/integration-check/NativeBridgeMetalFrontend.mm` 一致，后者是本次补丁所针对的实际构建输入。现有共享补丁链在 `metal-encoding.patch` 后的基线为 `sprints/20261215/alpha-audit/work/base.mm`，SHA-256 为 `da5463345ee19c82a698b3a570e128c1c2921321c9412b4b0af802dedb7864d8`，两份文件在本次修改的纹理段落中内容一致。
- 真机截图 `.local/gfx-hil/pipeline-01-title/draw-landscape.png`（SHA-256 `4f52a18b29548fa92a2010258e47ee6d364d330c0f2d1f704e41a649ae2eb376`）与 `.local/gfx-hil/pipeline-01-title/draw02-landscape.png`（SHA-256 `74b4663d37f1644b486b233cf4b3a2385a6561213eab238f039486f7452e275e`）都显示角色周围的大面积洋红色块、横向灰色条纹矩形和下方灰色矩形。这些图像证明渲染结果存在异常，不能单独确定由哪一个 Metal 纹理格式或调用路径造成。
- `.local/gfx-hil/pipeline-01-title/console.log` 第 15193、15393、15609、18908、19117、19323 等行记录 `r1=er0 native-metal: texture (fmt` 或同一前缀的 `er1`、`er2`。该前缀对应 `newTextureWithDescriptor` 在纹理创建失败时写入的第一条问题文本，说明同一次真机运行中确实发生了多次纹理创建拒绝。
- 保存下来的拒绝记录只有 26 个字符，因为 `gameProblem()` 使用 `snprintf(line, capacity, "er%d %.26s", row, problem)`。现有日志无法恢复被拒绝纹理的格式、尺寸、级别数量和具体原因。该次运行的 `draw.trace` 和 `game.trace` 均为空，`.local/gfx-hil/pipeline-01-title/display.trace` 本轮没有完成解码，不能提供游戏纹理格式。
- `sprints/20261215/alpha-audit/REPORT.md` 已说明旧 `alphaUpload` 快照没有覆盖后续 blit、render、compute 和纹理视图共享等写入，旧 `gAlphaEqual=0` 不能证明 Alpha8 上传损坏。当前构建源码对 `A8_UNORM` 的 iOS 查询已经跳过，运行时统一使用 `AlphaInRed` 路径；本轮没有新增 Alpha 损坏的直接证据。
- 对照 SDK `MTLPixelFormat.h` 检查了 ASTC 枚举：有效值为 sRGB `186` 至 `200`、LDR `204` 至 `218`、HDR `222` 至 `236`，空洞为 `191`、`209`、`227`。Metal 没有 `ASTC_4x2` 与 `ASTC_8x4`，当前 `pixelFormatBlockHeight()` 对所有有效 ASTC 枚举返回的块高度都正确。BC、EAC、ETC2 的 `4 x 4` 块高度与 PVRTC 的独立路径也未发现新的高度表错误。
- `packedSwizzle()` 的默认值 `0x05040302` 对应恒等通道映射，并与既有真机日志 `r1=a8 ... 05040302` 一致；本轮没有发现新的 swizzle 错误。

## 已在源码中证实的问题

### PVRTC 纹理视图丢失原始格式

`NBTexture` 的 `view:` 方法旧实现复制了 handle、descriptor、parent、buffer、offset、rowBytes 和 surface，没有复制 `_pvrtc`。PVRTC 父纹理在创建时会把实际载体改为 RGBA8 或 RGBA8_sRGB，并把原始 PVRTC 格式保存在 `_pvrtc`。旧实现生成视图后，视图的 `pixelFormat` 报告 RGBA8，`replaceRegion` 也会绕过 `replacePvrtcRegion`，把调用者按 PVRTC 块排列的数据按 RGBA8 解释。三个创建视图的方法都可能触发这一缺陷。

补丁修改 `view:pvrtc:`，在三个视图入口检查格式族：PVRTC 父纹理只接受同族的 PVRTC 格式及其线性、sRGB 变体，普通纹理拒绝通过视图变成 PVRTC；合法视图继承 `_pvrtc`，因此 `pixelFormat` 和 `replaceRegion` 都保留 PVRTC 语义。

### PVRTC 2-bit mode 1 调制规则为近似实现

旧 `pvrtcDecode` 对 2-bit mode 1 的棋盘异色格只使用水平存储值的平均，并且使用浮点双线性插值。`run43-bridge-work/translator/crates/.../bind/pvrtc_decode.rs` 记录的 Metal 规则要求：

- mode 0 直接读取每个 texel 的 1-bit 索引。
- mode 1 的 `x + y` 为偶数格保存 2-bit 索引；奇数格在调制字 bit 0 为 0 时取上下左右四邻格平均值加 2 后除以 4，在 bit 0 为 1 时由 bit 20 选择上下两邻格或左右两邻格的平均值，邻格跨块环绕。
- 读取前，在 bit 0 为 1 时把 bit 21 复制到 bit 20，再把 bit 1 复制到 bit 0。
- 颜色端点和 `4 x 4`、`8 x 4` 块插值使用整数权重和参考实现给出的宽化、punchthrough 规则。

补丁把 `pvrtcDecode` 改为与运行时参考实现一致的整数 PVRTC1 解码，并让 `pvrtcLevelBytes` 使用向上取整的块行列数。目标安装包中属于 PVRTC 的 `Texture2D` 有 3 个，格式均为 `PVRTC_RGB4`，没有 2-bit PVRTC，也没有 `PVRTC_RGBA`，因此该修正尚不能解释抽卡画面的洋红色块与灰色条纹。

### PVRTC `getBytes` 把块缓冲区按 RGBA8 长度传入

PVRTC 纹理的内部 `_descriptor.format` 是 RGBA8 carrier。旧 `getBytes` 没有检查 `_pvrtc`，先按载体格式计算 `row * height`，再把这个长度交给 Rust 的 `nmb_texture_get_bytes` 构造可写切片。调用者按 PVRTC 块格式提供缓冲区时，传入长度大于实际缓冲区容量，存在越界写入和切片长度不实的风险。补丁改为立即记录拒绝并返回，保留内存安全边界；PVRTC 块编码回读仍未实现，若后续证明游戏依赖该接口，需要补齐编码器。

### 拒绝文本被截断，无法确定被拒绝的纹理格式

`gameProblem()` 只保留 26 个字符，正好止于 `native-metal: texture (fmt`。补丁将其放宽到 59 个字符，仍能放入现有 `char line[64]`，并让 `[c3-gpu-metal] r1=er0` 记录保留格式编号、尺寸和级别数量的开头部分。该修改只提升诊断信息完整性，不改变渲染行为。

## 补丁检查

补丁文件为 `drivers/AdrenoMetal/bridge/metal-draw-textures.patch`，SHA-256 为 `21b16aaea7fffa0dcfbc6f5547a9398d8c86046f4f2d9cbba1f93cd6f1f6427e`。在 `.local/gfx-work/draw-resume/chain/NativeBridgeMetalFrontend.mm` 和 `.local/gfx-work/draw-resume/build/NativeBridgeMetalFrontend.mm` 两份原样副本上分别执行：

`patch --dry-run -p1 -F0 -i drivers/AdrenoMetal/bridge/metal-draw-textures.patch`

两次都返回 `patching file NativeBridgeMetalFrontend.mm`。基线是 `metal-encoding.patch` 之后的源码，未与尚未合入的 `metal-alpha-audit.patch` 联合检查。本补丁没有编译、链接或在设备上运行，PVRTC 解码结果与视图行为的运行时表现仍待真机验证。

## 下一步最短真机取证

无需重新构建镜像的路径是使用现有 `gfx-storage02-debug-hil.img`，保留 `pipeline-01-title` 相同的游戏启动条件并增加 `gpu-trace=1`。插件会把 `SHENG_GPU_TRACE=1` 传入进程，现有 `noteProblem()` 会把每条完整拒绝文本按 event 65 以 88 字符一片、最多四片送入内核 GPU trace。按分片编号重组该记录，即可读取完整的 `native-metal: texture (fmt <format> <width>x<height>, <levels> levels) refused: <reason>`，其中已确认发生的第一条记录就是本次需要定位的纹理创建拒绝。

如果内核 GPU trace 的读取成本高于一次构建，则应用本补丁后重新构建一次并运行相同的游戏流程，直接读取串口或控制台中的 `[c3-gpu-metal] ... r1=er0` 行。59 字符足以显示格式编号、宽高和级别数量，随后可根据 `MTLPixelFormat.h` 的编号判断是否进入 ASTC、PVRTC、BC、EAC 或 ETC2 路径，并结合拒绝原因决定下一项源码修复。
