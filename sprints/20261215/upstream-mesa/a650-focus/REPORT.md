# A650 重点上游修复补丁（0030-0051）

## 核实结果

- 既有 29 个补丁（`../patches/0001-0029`）在独立副本中按顺序前向应用 29/29 成功，反向撤销 29/29 成功，结果与 `.local/upstream/mesa/work-baseline` 的 21 个改动文件逐字节一致。
- 真实 Meson 构建目录为 `.local/dag-bangdream/turnip-build/`，源码基线为 `85fda3b36405bcaea8bffc64aa4f2651dc90770d`（`inputs/adreno-compiler-inputs.json` 记录的 commit），构建脚本为 `scripts/upstream/patches/external/turnip-build/build-ios.sh`。
- `drivers/AdrenoMetal/bridge/turnip.py` 当前生成 Turnip 产物时使用的补丁集合为 24 个 profile 补丁加 6 个本地桥接补丁，共 30 个；既有 29 个上游补丁与本目录新增 22 个补丁都没有接入该入口。当前 `.local/gfx-work/turnip-1fc6684885039f3e/` 产物的 UUID 为 `f1d894b94303313fa093877a429cd203`，`turnip.json` 记录 35 个输入哈希。
- 旧收据 `.local/gfx-work/turnip-fedcba1a9e449db8/` 与当前 `turnip-turn-plane.patch` 已经不再匹配，不能作为本次补丁集合的构建依据。

## 新增补丁

本目录只包含既有 29 个补丁没有覆盖的 22 个上游修复，按顺序接在 `../patches/0001-0029` 之后。逐项元数据见 `manifest.json`，包含上游完整 commit、文件、字节数、SHA-256 与适配说明。

### 压缩纹理

- `patches/0030-tu-compressed-block-texel-view-flag.patch`（`ddd0c5516894`）：压缩纹理块视图兼容检查改用 `pCreateInfo->flags`。A650 默认没有 `supports_linear_mipmap_threshold_in_blocks`，该分支会处理类型化压缩纹理的线性回退。
- `patches/0031-tu-compressed-formats-no-buffer-support.patch`（`42d6332b720d`）：块压缩格式不再声明 `bufferFeatures`，修正格式属性查询。

### 渲染目标、LRZ、清空与解析

- `patches/0032-fdl-lrz-fdm-extra-size-rewrite.patch`（`92b3cca824fd`，已适配）：让 `fdl6_lrz_get_max_fdm_extra_size` 通过构建临时布局计算大小；基线函数顺序不同，补丁增加前向声明。
- `patches/0033-fdl-lrz-fast-clear-size.patch`（`77dbd3f4c2e4`）：按硬件 macrotile 布局计算 LRZ fast-clear 层间距与总大小。A650 开启 `enable_lrz_fast_clear`。
- `patches/0034-tu-lrz-dir-write-only-with-z-write.patch`（`74865282cf8e`）：未写入深度时不写 LRZ 方向位。A650 开启 `has_lrz_dir_tracking`。
- `patches/0035-tu-lrz-disable-depth-resolve-dst.patch`（`84d36193fdfe`，已适配）：深度解析目标在解析完成后禁用 LRZ。补丁把 `resolve_depth_stencil` 循环放在 `tu_lrz_begin_renderpass` 中 `tu_lrz_begin_resumed_renderpass` 之前；基线没有后续提交中的 `custom_resolve` 循环。
- `patches/0036-tu-lrz-partial-render-area-no-reuse.patch`（`0cd184e94fc4`，已适配）：部分 render area 清空深度后，禁止下一个 render pass 复用 LRZ。补丁包含 `tu_render_pass_state` 字段、`tu_render_pass_state_merge` 传播与 `tu_lrz_tiling_end` 消费点，并按基线把 `view->vk.extent` 适配为 `view->image->vk.extent`。
- `patches/0037-tu-separate-ds-resolve-implicit-dep.patch`（`5ece56a815c9`）：独立深度模板解析的隐式依赖检查由 `has_external_src` 修正为 `has_external_dst`。
- `patches/0038-tu-clear-attachments-blit-write-access.patch`（`a995eaeda433`）：`CmdClearAttachments` 的通用清空路径记录 `TU_ACCESS_BLIT_WRITE_GMEM`。
- `patches/0039-tu-gmem-resolve-packed-4444-1555.patch`（`51b547df5051`，已适配）：4444 与 1555 打包格式禁用 GMEM blit-event resolve，修正 MSAA 解析结果。补丁去除与源码无关的 zink 失败清单改动。
- `patches/0040-tu-clear-r64-non-generic-path.patch`（`a933c4fc2682`）：非通用清空路径把 R64 格式映射为 R32G32，避免断言失败。
- `patches/0041-tu-clear-msaa-e5b9g9r9-format.patch`（`cf2c11b5eeab`）：只有 r2d 路径把 E5B9G9R9 清空替换为 R32_UINT；MSAA 的 r3d 清空改用原始格式。
- `patches/0042-tu-imported-depth-disable-lrz.patch`（`50623f710a36`）：带外部平面布局的深度图像禁用 LRZ，避免追加 LRZ 空间越界写入。Darwin 无条件公开 `VK_EXT_image_drm_format_modifier`；显式布局导入路径是否在翻译层实际使用，尚未在设备上验证。

### 内存与生命周期

- `patches/0043-tu-descriptor-layout-fail-unref.patch`（`579368895ab0`）：`vkCreateDescriptorSetLayout` 失败路径改用 `vk_descriptor_set_layout_unref`，修正内存泄漏与释放路径不匹配。
- `patches/0044-tu-inline-uniform-update-offset.patch`（`812098cb7e97`）：内联 uniform 更新去掉残留的 `FDL6_TEX_CONST_DWORDS` 指针偏移和大小扣减，避免从错误位置读取数据。
- `patches/0045-tu-descriptor-template-immutable-sampler-uaf.patch`（`59bb32c15b3e`）：`VkDescriptorUpdateTemplate` 创建时复制不可变采样器的 flags 与 descriptor 数据，移除指向原描述符布局的 `tu_sampler` 指针，修复布局销毁后的 use-after-free。
- `patches/0046-tu-3d-subresource-layout-size.patch`（`f8e5a587b99b`，已适配）：3D 图像的 `subresourceLayout.size` 使用当前 mip 的深度，host memcpy 大小同步使用该值。
- `patches/0047-tu-suballoc-error-dangling-bo.patch`（`cfc8789c4469`）：`tu_suballoc_bo_alloc` 在 `tu_bo_map` 失败并完成 BO 销毁后清空 `suballoc->bo`，避免后续重复释放。
- `patches/0048-tu-memory-budget-heap-usage-atomic.patch`（`ea735758c4d8`）：`memory_budget_props->heapUsage` 使用原子读取，并与 `heapBudget` 使用同一次读取结果，消除数据竞争。
- `patches/0049-tu-device-mutex-destroy-leaks.patch`（`f75d8bcd2863`，已适配）：设备销毁时补齐 `vis_stream_mtx`、`vis_stream_suballocator_mtx`、`softfloat_mutex` 的 `mtx_destroy`。
- `patches/0050-tu-vis-stream-patchpoint-ref-leak.patch`（`4f6314dc9cb1`）：`resolve_vis_stream_patchpoints` 对 `get_vis_stream_patchpoint_cs()` 返回的局部 `tu_cs` 调用 `tu_cs_finish`，释放额外持有的 BO 引用。
- `patches/0051-tu-pass-stack-array-attachment-count.patch`（`9bd3a9cb432f`，已适配）：由 `attachment_count` 决定的数组改用 `STACK_ARRAY`，在附件数量较大时改走堆分配，避免 stack overflow。

## 复验记录

- 临时独立副本位于 `.local/gfx-work/mesa-resume/scratch`（验证完成后已经移除）。从基线重新材料化 32 个相关文件后顺序应用全部补丁：既有 29 个前向通过、新增 22 个前向通过、新增 22 个反向通过、既有 29 个反向通过，`git apply` 没有输出警告或错误，往返后全部文件 SHA-256 一致。
- 既有 29 个补丁应用后的 21 个文件与 `.local/upstream/mesa/work-baseline` 逐字节一致。`verification.json` 记录每个新增补丁的正向与反向结果、文件 SHA-256 与字节数。
- 本轮没有执行构建、设备操作、缓存修改、清理、Git 提交或推送。

## 剩余依赖

- 将 `../patches/0001-0029` 与本目录 `0030-0051` 接入 `drivers/AdrenoMetal/bridge/turnip.py` 及对应编译输入清单，使用 `scripts/upstream/patches/external/turnip-build/build-ios.sh` 重新构建，并核对新产物的 UUID、符号与 `turnip.json` 输入哈希。
- 在真实 Meson 构建中确认 7 个适配补丁（0032、0035、0036、0039、0046、0049、0051）以及共享头改动可以编译，重点关注 `tu_cmd_buffer.h` 新增字段、`freedreno_lrz_layout.h` 前向声明和 `tu_pass.cc` 的 `STACK_ARRAY` 转换。
- 在真机图形测试中验证压缩纹理块视图与格式属性、深度解析后的 LRZ、部分 render area 后的 LRZ 复用、4444/1555 与 E5B9G9R9/R64 清空、3D `subresourceLayout.size`、描述符模板生命周期、内联 uniform 更新和 suballoc 错误路径。
- 更多 LRZ 状态机修复（`adca1f255f`、`7a1eea0517`、`8e71240ad6` 等）依赖一组尚未纳入的状态跟踪改动，本目录没有拆分移植。`50623f710a36` 在 Darwin 上实际命中的显式平面布局导入路径需要单独确认。
