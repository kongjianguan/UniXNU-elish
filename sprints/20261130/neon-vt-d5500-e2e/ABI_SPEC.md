# AppleD5500 bridge ABI for iPadOS 17.7.11

This specification targets iPadOS build `21H461`, the `iPad7,1` donor kernel and its `H264H8.videodecoder`. All offsets are relative to the start of the named structure. Multi-byte wire fields are little-endian. The source declarations are in [`ElishD5500Abi.h`](work/src/drivers/ElishVenus/ElishD5500Abi.h).

## Service and authorization

`elish-d5500=1` enables the `AppleD5500` service and its built-in `IOCoreSurfaceRoot` provider. A provider installed before the boot entry point takes precedence. `H264H8` matches the service at `0x201874e1c` and reads `HEVCSupported` near `0x201874ecc`. The service publishes the following properties.

| Property | Value |
| --- | --- |
| `HEVCSupported` | `kOSBooleanTrue` |
| `H264DecoderCanDo444` | `kOSBooleanFalse` |
| `H264DecoderCanDo422` | `kOSBooleanFalse` |
| `H264DecoderSupportsTileDecode` | `kOSBooleanFalse` |
| `NativeSandboxGrantProcess` | OSString `videocodecd,mediaserverd` |

Connection type `1` opens `AppleD5500UserClient`. The client task must equal the current task and run a platform binary at `/usr/libexec/videocodecd` or `/usr/sbin/mediaserverd`. It needs `com.apple.videotoolbox.hardwarevideodecoder` equal to `kOSBooleanTrue` and an entry for `AppleD5500UserClient` in `com.apple.security.exception.iokit-user-client-class`. The service counts at most 32 live user clients. The Venus device permits four live decoder sessions across those clients.

## External methods

| Selector | Method | Input bytes | Output bytes |
| --- | --- | ---: | ---: |
| 0 | `CreateDecoder` | `0x110` | `0x48` |
| 1 | `DestroyDecoder` | `0x04` | `0x84` |
| 2 | `DecodeFrameFig` | `0x858` | `0x410` |
| 3 | `MapPixelBuffer` | `0x08` | `0x04` |
| 4 | `UnmapPixelBuffer` | `0x04` | `0x04` |
| 5 | `SetCryptSession` | `0x18` | `0x04` |
| 6 | `GetDeviceType` | `0x04` | `0x04` |
| 7 | `SetCallback` | `0x10` | `0x04` |

Gaps between the fields listed below are reserved. The driver zeroes reserved output bytes.

### Selector 0

| `CreateInput` offset | Type | Field |
| --- | --- | --- |
| `0x00` | `u32` | `width` |
| `0x04` | `u32` | `height` |
| `0x08` | `u32` | `framing` |
| `0x0c` | `u32` | `naluLengthSize` |
| `0x10` | `u8` | `codecType` |
| `0x11` | `u8` | `powerMode` |
| `0x14` | `u32` | `ooldEnable` |
| `0x18` | `u32` | `disableSkipToIdr` |
| `0x1c` | `u32` | `scalerEnabled` |
| `0x20` | `u32` | `scalerExtra` |
| `0x24` | `u32` | `vraTypeIs2` |
| `0xa0` | `u32` | `ringId` |

`framing & 0x00ffffff` is the byte count of codec parameters at shared-ring offset zero. When `naluLengthSize` is zero, the high byte of `framing` supplies the length size. The accepted sizes are `0`, `1`, `2` and `4`. Codec `0` selects legacy detection, `2` selects AVC, and `3` selects HEVC. Codec `1` returns `kIOReturnUnsupported`. An explicit codec must match any supplied extradata. The bridge accepts progressive 8-bit 4:2:0 up to `4096x2304` and checks visible dimensions against the SPS when present.

| `CreateOutput` offset | Type | Field |
| --- | --- | --- |
| `0x00` | `u32` | `pictureBuffers` |
| `0x08` | `u32` | `deviceType`, `0x0a` |
| `0x10` | `u32` | `widthMbs` |
| `0x14` | `u32` | `heightMbs` |
| `0x18` | `u32` | `cropFlag` |
| `0x1c` | `u32` | `cropLeft` |
| `0x20` | `u32` | `cropRight` |
| `0x24` | `u32` | `cropTop` |
| `0x28` | `u32` | `cropBottom` |
| `0x2c` | `u32` | `sequenceFlags` |
| `0x30` | `u32` | `chromaFormat`, `1` |
| `0x34` | `u32` | `lumaMinus8`, `0` |
| `0x38` | `u32` | `chromaMinus8`, `0` |
| `0x3c` | `u32` | `codedWidth` |
| `0x40` | `u32` | `codedHeight` |

Crop offsets on the wire are the SPS code values. For 4:2:0 AVC, `CropUnitX` is 2 and `CropUnitY` is `2 * (2 - frame_mbs_only_flag)`. For 4:2:0 HEVC, both conformance-window units are 2. The bridge converts accepted progressive streams to pixel coordinates for Venus. AVC coded dimensions come from the macroblock dimensions. HEVC preserves the coded luma dimensions and rounds up separately for the macroblock fields.

`H264H8` copies crop offsets and sequence data at `0x20188c7a4`–`0x20188c7e4`. It uses the coded dimensions in calculating extended pixel padding near `0x201877cb8`. A coded `1920x1088` surface for `1920x1080` and a coded `3840x2176` surface for `3840x2160` can satisfy the Venus plane layout. The actual IOSurface strides, offsets and extent determine whether the DMA path is available.

### Selector 1

The input is a `u32`. The reply starts with two `u16` counts.

| `DestroyOutput` offset | Type | Field |
| --- | --- | --- |
| `0x00` | `u16` | `secondaryReleaseCount` |
| `0x02` | `u16` | `releaseSlotCount` |
| `0x04` | `u16[32]` | `releaseSlots` |
| `0x44` | `u16[32]` | `secondarySlots` |

The primary list reports only outstanding output slots, with at most 32 entries. A slot becomes outstanding when a frame is accepted for queueing. It stops being outstanding only after both the completion record has been made visible and the six-argument asynchronous notification has been accepted. A decoded frame error still delivers its completion record and releases its picture slot, so it is not returned by `DestroyDecoder`.

`DestroyDecoder` rejects new work, drains queued frames, waits for the active worker callback to finish, copies the outstanding mask into `releaseSlots`, and then releases the decoder and surfaces. The internal tracker covers the 128 picture slots `0..0x7f`. The wire reply exposes the first 32 outstanding slots. If completion publication or the asynchronous notification fails, the active and queued slots remain outstanding, the queue is stopped, and later decode, unmap and callback submissions are rejected with busy or not-ready status. This preserves the picture references that the userspace decoder must release from `DestroyOutput`.

`clientDied()` enters the same teardown path for an abruptly terminated process. Teardown first requests cancellation of the resident decode, then stops and waits for the user-client worker, releases the callback, task reference and decoder state, and releases the service client count only after the worker and resident decoder are quiescent.

### Selector 2

| `DecodeInput` offset | Type | Field |
| --- | --- | --- |
| `0x00` | `u32` | `bytes` |
| `0x04` | `u32` | `sequence` |
| `0x08` | `u32` | `slot` |
| `0x0c` | `u32` | `slot1` |
| `0x10` | `u32` | `bitstreamOffset` |
| `0x14` | `u32` | `recordsOffset` |
| `0x18` | `u32` | `frameRate` |
| `0x1c` | `u8` | `disableSkipToIdr` |
| `0x1e` | `u8` | `vraType` |
| `0x20` | `u32` | `vraActiveWidth` |
| `0x24` | `u32` | `vraActiveHeight` |
| `0x28` | `u8` | `hasCryptScheme` |
| `0x2c` | `u32` | `decodeFlags` |
| `0x844` | `u8` | `externalPixelBufferFlag` |
| `0x848` | `u32` | `externalStride` |
| `0x84c` | `u32` | `externalHeight` |
| `0x850` | `u8` | `enableIOFence` |
| `0x854` | `u8` | `handleCRAAsBLA` |

The synchronous reply has `rejected` at `0x88`. A set `hasCryptScheme` returns `0x13b` in that field. The ring validates the bitstream range, all 16 completion records, the absence of overlap and a usable picture slot. An invalid or busy output surface cannot enter the decode queue. HEVC `handleCRAAsBLA` requests a session flush and parameter-set reinjection before sending the access unit.

### Selectors 3–7

| Selector | Input fields | Output |
| --- | --- | --- |
| 3 | `u32 slot` at `0x00`, `u32 surfaceId` at `0x04` | `u32` |
| 4 | `u32 slot` at `0x00` | `u32` |
| 5 | `0x18` opaque crypt-session bytes | `u32`. The bridge returns `kIOReturnUnsupported`. |
| 6 | `u32` at `0x00` | `u32 deviceType`, `0x0a` |
| 7 | `u64 function` at `0x00`, `u64 context` at `0x08` | `u32`. The wake port arrives in the IOKit async arguments. |

Picture slots range from `0x00` through `0x7f`. Slot `0x80` designates the shared ring and cannot be used as a picture. Unmap refuses slots in active or queued work. Ring lifetime is bound to the decoder.

## Completion record and async notification

The shared result ring has 16 records of `0x410` bytes each, for a span of `0x4100`. The bridge advances its record index modulo 16 after successful delivery. Stock selects `frameNum & 0x0f` at `0xfffffff006364278`. The plug-in uses the index sent in the callback to select the record.

| Offset | Type | Field |
| --- | --- | --- |
| `0x00` | `u32` | Magic `0x0abcdeff` |
| `0x04` | `u16` | `secondaryReleaseCount`, `0` |
| `0x06` | `u16` | `pictureCount`, `1` |
| `0x08` | `u16` | `pictureSlot`, the first primary release slot |
| `0x88` | `u32` | `frameError`, the decode status |
| `0x8c` | `u32` | `decryptError`, `0` |
| `0x90` | `u32` | `frameNum` |
| `0x94` | `u32` | `bufferSlot` |
| `0x98` | `u32` | `bufferSlot1` |
| `0x9c` | `u32` | `bitstreamOffset` |
| `0xa0` | `u32` | `bitstreamBytes` |

The primary release slot is present on both success and failure. `H264H8` reads `frameError` at `0x20187fc58` and releases the `pictureCount` slots at `0x20187fcc0`–`0x20187fcdc`. `frameError` is the zero-extended 32-bit `IOReturn` returned by the backend decode operation. Statuses with the `0xe0000000` high bit are preserved, while the zero status remains zero.

The driver makes the record visible before `sendAsyncResult64(callback, kIOReturnSuccess, arguments, 6)` with `{frameNum, status, index, 0, 0, 0}`. Each field is zero-extended to 64 bits as checked by the plug-in near `0x2018827e8`. The notification uses the standard non-droppable path. The outstanding slot is cleared only after both record publication and callback submission succeed. A failure leaves that slot available to the `DestroyOutput` list.

## IOSurface ownership and plane layout

The built-in provider searches `IOCoreSurfaceRoot` once and retains the matching service in a long-lived `OSSharedPtr<IOService>`. A dedicated lazily initialized cache lock guards the one-time lookup. The cache reference is copied out before the client-table and root locks are acquired, so cache initialization cannot participate in the IOSurface table lock cycle. The layouts below come from the donor and are checked in [`ElishIosurfaceLayout.h`](work/src/drivers/ElishVenus/ElishIosurfaceLayout.h).

| Object | Offset | Field |
| --- | --- | --- |
| `IOCoreSurfaceRoot` | `0x0d0` | surface table pointer |
| | `0x0d8` | `u32` surface count |
| | `0x138` | root mutex pointer |
| | `0x400` | client-table mutex pointer |
| | `0x408` | `u64` client count |
| | `0x418` | two MRU entries |
| | `0x440` | client table pointer |
| `IOSurfaceRootUserClient` | `0x0d8` | client mutex pointer |
| | `0x100` | per-client surface table pointer |
| | `0x108` | `u32` per-client surface count |
| | `0x110` | `task_t` client task |
| per-client surface entry | `0x010` | `task_t` entry task |
| `IOSurface` | `0x00c` | `u32` retain state |
| | `0x010` | `u32` surface ID |
| | `0x170` | `task_t` owning task |
| | `0x180` | plane table pointer |
| | `0x188` | `u32` plane allocation count |
| | `0x3b0` | `u32` flags |
| `IOSurfacePlane` | `0x000` | `u64 width` |
| | `0x008` | `u64 height` |
| | `0x010` | `u64 offset` |
| | `0x018` | `u64 baseOffset` |
| | `0x020` | `u64 bytesPerRow` |
| | `0x028` | `u64 allocSize` |

A client-table entry is a task pointer followed by a client pointer. An IOSurface plane occupies `0x38` bytes. The plane-base accessor at `0xfffffff005b9ed10` reads `baseOffset` from `+0x18`. The bridge uses that value as the descriptor-relative pixel offset. It checks descriptor length, allocation length, the plane and row extents, and overlap before copying or mapping.

1. Lock the root client table, look up and retain the requester's client, then unlock the table.
2. Lock that client's mutex if the client exists. Acquire the root mutex second, following `0xfffffff005baa758`–`0xfffffff005baa764`.
3. Verify a nonzero in-bounds ID and matching object ID. Reject the surface flag `0x80000`.
4. Require the requester's ownership or a matching task in its per-client entry for the ID. The per-client entry permits a legitimate imported surface.
5. Acquire a reference with an atomic conditional retain under the root lock. A nonzero count below `UINT32_MAX` is incremented with compare-and-swap. A zero count is dying and cannot be resurrected. A count of `UINT32_MAX` is rejected as overflow. All retain-count loads and updates use atomic operations. Unlock the root and client mutexes in reverse order, then release the client reference.
6. Set `OwnedSurface.owner` to the validated task pointer before returning. Platform and user-client code check this owner again, including for surfaces accepted through a valid XPC-imported client-table entry.

## Venus output and lifetime

NV12 uses a stride aligned to 128 bytes, luma rows aligned to 32 and chroma rows aligned to 16. HFI `OUTPUT2` advertises `alignUp(layout.bytes, 4096)`. Direct output requires zero top and left crop, matching Y and UV strides, Y at offset zero, UV at `stride * yRows`, and enough rows and page-aligned allocation in both the IOSurface and its descriptor.

The direct path prepares and flushes the IOSurface descriptor before the exclusive IOVA mapping. The session queues the external FTB before its ETB. The driver waits for EBD, the matching output and release of any firmware reference. It then unmaps and synchronizes SMMU translations, invalidates CPU cache lines, completes the descriptor and publishes the completion record. The copy path uses a validated internal NV12 buffer. It copies two full planes when the spans permit it, or active bytes row by row, then cleans the destination cache lines.

### Access-unit normalization

`stream::frameAccessUnitNoAud(codec, bitstream, length, nalLengthBytes, parameters, parameterBytes, output, capacity)` accepts the AVC and HEVC codec identifiers declared in `D5500Stream.h`.

When the input begins with an Annex B start code, the access unit is copied unchanged after any cached parameter sets. A length-prefixed input is converted unit by unit to four-byte Annex B start codes. AVC units require at least one byte and a valid NAL header. HEVC units require at least two bytes, the forbidden bit clear, and a nonzero `nuh_temporal_id_plus1`. The function does not append an AUD NAL and does not remove HEVC slice NAL units. A zero NAL length, trailing partial length, capacity overflow, invalid codec, or unsupported three-byte length field is rejected.

Resident sessions use `kDecodeOrder = 0x1000002`. Each submitted frame is matched to its original sequence and slot for VideoToolbox. Separate resident sessions use unique HFI tokens and share the device queues under one lock.

HFI 6xx setup advertises `kCores` at property `0x2002` and work route `4`. Work mode is `1` through 3,600 macroblocks and `2` above that threshold. The host computes buffer requirements and omits the `GET_PROPERTY(0x202001)` request, input `kSizeMinimum`, and type `8` `SET_BUFFERS`. The parser accepts the two-word `kBitDepth`, five-word `kDpbCounts` and the supported `UNBIND_DONE` reply lengths.

### Session sizing and arena segments

`SessionOptions` contains `token`, `dpbCount`, `output2Count`, `inputBytes`, `allowResize` and `externalOutput`. A zero numeric field uses the documented default, while a zero token allocates the next local session token. `sessionArenaBytes(geometry, codec)` retains the default-budget overload. The options overload sizes input, DPB and internal OUTPUT2 spans from the requested counts.

The coded-dimension ceiling is `4096x2304`. Every internal OUTPUT2 span is `alignUp(layout.bytes, 4096)`. Input spans start at `inputBytes` and can grow lazily to 4 MiB when an `addArena` callback is available. The grown input span is recorded in the stable high-water cursor before another resize can allocate from the same arena region.

An arena has at most 16 independently mapped segments, including the initial segment. Logical span offsets resolve through the segment table to the corresponding CPU and IOVA addresses. Growth batches resize provisioning using the larger of the immediate allocation and `sessionArenaBytes(currentGeometry, codec, options)`, limited by the 512 MiB backing cap. The optional callback is appended to `AvcIo` with a default empty value.

```cpp
bool (*addArena)(void *, uint32_t minimumBytes, AvcArena &out){};
```

The callback returns a page-aligned `AvcArena`. Its IOVA must be inside the live aperture and must not overlap an existing segment. The platform owns the segment mapping and retains it until the session reports `settled()` or is quarantined and subsequently settled. Sessions without a callback remain single-segment.

### External output and fallback ownership

`submitWithOutput(..., externalIova, externalBytes)` validates that the external range is page aligned, inside `[0x25c00000, 0xe0000000)`, and disjoint from every backing segment and live external mapping. In external mode, startup queues DPB buffers only. One host-owned internal OUTPUT2 is queued with each fallback ETB. Completed internal OUTPUT2 buffers are not requeued automatically.

The external IOVA zero form selects the minimal-copy path and uses an internal OUTPUT2 span. External `FILL_DONE` requires `stream == 1`, a zero extra-data address, an allocated length no larger than the advertised OUTPUT2 size, valid filled and crop fields, and an external mapping owned by firmware. The driver aborts the session if an ETB send fails after its FTB has been committed, including on command-ring backpressure.

The session tracks committed fallback ETBs and firmware-owned FTBs independently. A matching internal FBD completes the fallback request when it contains pixel data or sets EOS. A zero-byte FBD without EOS returns the output buffer to host ownership and leaves the frame pending.

External completion delivers `nv12 == nullptr`, `zeroCopyIova == externalIova`, and an optional `referenceIova`. Firmware keeps the reference to a read-only result until `RELEASE_REFERENCE`. `canUnmap(iova)` requires ownership to have returned to the host. Quarantine keeps mappings pinned until verified teardown.

### Resize, display order and resume

HEVC resize is enabled by the codec. AVC resize and AVC left or top crop require `allowResize`. Both codecs resize through output flush, scratch unbinding, reprovisioning and `kContinue`. Firmware-owned spans still pending after `FLUSH_OUTPUT_DONE` remain mapped with their original geometry and layout. If a fallback FTB returns empty during the flush, the session queues a replacement at the new dimensions after `kContinue`. If the buffer returns empty after `kContinue`, the session queues the replacement when it processes that FBD.

Display-order sessions require strictly increasing PTS values. An equal or lower timestamp is rejected for both AVC and HEVC. Decode-order sessions preserve one-to-one input and output ordering for VideoToolbox.

`resume(nowUs)` is valid from the `flushed` state. It requeues host-owned DPBs and, in standalone mode, internal OUTPUT2 spans. It resets display PTS and end-of-stream bookkeeping and returns to `running` after `FLUSH ALL`. HEVC CRA-as-BLA handling can reinject cached VPS, SPS and PPS after this transition.

Live IOVAs use the 4 KiB-aligned aperture `[0x25c00000, 0xe0000000)` with a 512 MiB live-memory budget. The static HFI queue region starts at `0x25800000`. The live bank uses the encoded `SCTLR` value `0x1067`. Sessions release their mappings after firmware confirms close or abort. If firmware or the SMMU leaves DMA ownership uncertain, the driver quarantines and retains the affected allocations until verified hardware teardown.

## Evidence

The local donor dumps are [`work/re-kernel/`](work/re-kernel/) and [`work/re-userspace/H264H8.disass.txt`](work/re-userspace/H264H8.disass.txt). The matching kernel excerpts include `sel_wrappers.asm`, `sel0_create.asm`, `sel1_destroy.asm`, `sel2_decode.asm`, `sel7_setcb.asm`, `iosurf_lookup.asm`, `iosurf_all_stubs.asm` and `d5500_iosurface_planes.asm`.

The host verification exercises the production wire, stream, output and session logic with HFI test packets and FFmpeg-derived bitstreams and pixel references. Hardware execution, firmware DMA, iPadOS client lifecycle and physical display output require a separate device validation.

The WSL build uses [`work/verify-compile-link.py`](work/verify-compile-link.py) with the compiler flags from the Run 11g command record. It builds the nine driver objects and links a Mach-O bundle per candidate against the import names verified in that candidate's kernel. The evidence includes the full compiler and linker commands, per-object hashes and DIT checks. The host runner is [`tests/run-neon-vt-d5500-tests.sh`](tests/run-neon-vt-d5500-tests.sh). It takes a WSL output directory and uses the existing fixtures selected by `ELISH_LEGACY_FIXTURES`.
