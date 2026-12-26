#!/usr/bin/env python3
"""Build gpuopt-v14-bundle (gpuopt-v4 + universal MTLStoreActionUnknown fix for ALL Metal apps)."""
import hashlib
import tarfile
if not hasattr(hashlib, 'file_digest'):
    def _file_digest(f, alg):
        h = hashlib.new(alg)
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
        return h
    hashlib.file_digest = _file_digest
_orig_extractall = tarfile.TarFile.extractall
def _compat_extractall(self, path='.', members=None, *, numeric_owner=False, filter=None):
    return _orig_extractall(self, path=path, members=members, numeric_owner=numeric_owner)
tarfile.TarFile.extractall = _compat_extractall
import importlib.util
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import uuid as uuid_mod

ROOT = Path('/mnt/c/Users/he/.config/alma/scratch/UniXNU-elish')
DONOR = Path('/mnt/d/workspace/git_repo/UniXNU-elish')
for extra in (ROOT / '.local/python-wsl', DONOR / '.local/python-wsl'):
    if extra.is_dir():
        sys.path.append(str(extra))
sys.path[:0] = [
    str(ROOT / 'scripts/wsl'),
    str(ROOT / 'scripts/upstream'),
    str(ROOT / 'scripts'),
    str(ROOT / 'tools/adrenoprobed'),
    str(ROOT / 'drivers/AdrenoMetal/bridge'),
]

import memory_source
import metal_bundle as metal
from macho_sign import require, sign, verify_metal

RUST_STAGE = ROOT / '.local/win-draw-work/a650lse-03'
RESULT = json.loads((RUST_STAGE / 'result.json').read_bytes())
ARCHIVE = RUST_STAGE / 'libadreno_metal_bridge.a'
require(metal.digest(ARCHIVE) == RESULT['sha256'], 'Rust archive digest mismatch')

NEW_DYLIB = ROOT / '.local/win-draw-work/turnip-ir3opt-02/libvulkan_freedreno.dylib'
require(NEW_DYLIB.is_file(), f'Missing {NEW_DYLIB}')

spec = importlib.util.spec_from_file_location('vm', ROOT / 'scripts/wsl/verify-metal.py')
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)

work_root = ROOT / '.local/win-draw-work/gpuopt-v14-bundle'
if work_root.exists():
    shutil.rmtree(work_root)
work_root.mkdir(parents=True)

v2_root = ROOT / '.local/win-draw-work/gpuopt-v2-bundle'
base = v2_root / 'reference' / metal.original.name
require(base.is_dir(), f'Missing {base}')
reference = json.loads((ROOT / '.local/gfx-work/yuanshen/profile73reuse/readback/build.json').read_bytes())
vm.prepare_sources(work_root, 'cpuv3', reference)

# Universal MTLStoreActionUnknown fix for ALL Metal apps (no process-name hardcoding!)
fe = work_root / metal.frontend.name
src = fe.read_text('utf-8')
old_unk = (
    '  if(attachmentIndex<8 && out.store==MTLStoreActionUnknown && !a.resolveTexture &&\n'
    '     texture.storageMode!=MTLStorageModeMemoryless &&\n'
    '     ((texture.isDrawable && !strcmp(getprogname(),"BanGDream")) ||\n'
    '      ((texture.isDrawable || texture.surface) && !strcmp(getprogname(),"WidgetRenderer_Default"))))\n'
    '   out.store=MTLStoreActionStore;\n'
    '  if(a.resolveTexture) {\n'
    '   if(![(id)a.resolveTexture isKindOfClass:[NBTexture class]])return false;\n'
    '   NBTexture *resolve=(NBTexture *)a.resolveTexture;\n'
    '   [self own:resolve];\n'
    '   if(attachmentIndex<8 && resolve.isDrawable && (a.storeAction==MTLStoreActionMultisampleResolve ||\n'
    '      a.storeAction==MTLStoreActionStoreAndMultisampleResolve))writesDrawable=true;\n'
    '   if(resolve.surface)[_surfaces addObject:resolve];\n'
    '   const bool resolves=a.storeAction==MTLStoreActionMultisampleResolve || a.storeAction==MTLStoreActionStoreAndMultisampleResolve;\n'
    '   if(singleSample()) {\n'
    '    if(resolves) {\n'
    '     if(a.loadAction!=MTLLoadActionLoad && a.storeAction==MTLStoreActionMultisampleResolve) {\n'
)
new_unk = (
    '  if(attachmentIndex<8 && out.store==MTLStoreActionUnknown && !a.resolveTexture &&\n'
    '     texture.storageMode!=MTLStorageModeMemoryless &&\n'
    '     (texture.isDrawable || texture.surface || singleSample()))\n'
    '   out.store=MTLStoreActionStore;\n'
    '  if(a.resolveTexture) {\n'
    '   if(![(id)a.resolveTexture isKindOfClass:[NBTexture class]])return false;\n'
    '   NBTexture *resolve=(NBTexture *)a.resolveTexture;\n'
    '   [self own:resolve];\n'
    '   const MTLStoreAction effStore=(attachmentIndex<8 && singleSample() && a.storeAction==MTLStoreActionUnknown)\n'
    '     ? (texture.storageMode==MTLStorageModeMemoryless ? MTLStoreActionMultisampleResolve : MTLStoreActionStoreAndMultisampleResolve)\n'
    '     : a.storeAction;\n'
    '   if(effStore!=a.storeAction)out.store=effStore;\n'
    '   if(attachmentIndex<8 && resolve.isDrawable && (effStore==MTLStoreActionMultisampleResolve ||\n'
    '      effStore==MTLStoreActionStoreAndMultisampleResolve))writesDrawable=true;\n'
    '   if(resolve.surface)[_surfaces addObject:resolve];\n'
    '   const bool resolves=effStore==MTLStoreActionMultisampleResolve || effStore==MTLStoreActionStoreAndMultisampleResolve;\n'
    '   if(singleSample()) {\n'
    '    if(resolves) {\n'
    '     if(a.loadAction!=MTLLoadActionLoad && effStore==MTLStoreActionMultisampleResolve) {\n'
)
assert src.count(old_unk) == 1, f'MTLStoreActionUnknown anchor count={src.count(old_unk)}'
src = src.replace(old_unk, new_unk, 1)
caml_anchor = '__attribute__((constructor)) static void installAbortProbe() {'
caml_guard = (
    '#define NB_IS_CLASS(obj, Cls) ({ static Class _nbCls = nil; if(__builtin_expect(!_nbCls, 0)) _nbCls = [Cls class]; id _nbObj = (id)(obj); __builtin_expect(object_getClass(_nbObj) == _nbCls, 1) || [_nbObj isKindOfClass:_nbCls]; })\n'
    'static void (*gOrigCamlSetPf)(id, SEL, NSUInteger);\n'
    'static void nbSafeCamlSetPf(id self, SEL _cmd, NSUInteger fmt) {\n'
    ' if(!gOrigCamlSetPf) return;\n'
    ' @try { gOrigCamlSetPf(self, _cmd, fmt); } @catch (NSException *) {\n'
    '  if(fmt != 80u) { @try { gOrigCamlSetPf(self, _cmd, 80u); } @catch (NSException *) {} }\n'
    ' }\n'
    '}\n'
    '__attribute__((constructor)) static void installCamlPixelFormatGuard() {\n'
    ' Class c = objc_lookUpClass("CAMetalLayer");\n'
    ' if(!c) return;\n'
    ' Method m = class_getInstanceMethod(c, @selector(setPixelFormat:));\n'
    ' if(m && !gOrigCamlSetPf) gOrigCamlSetPf = (void (*)(id, SEL, NSUInteger))method_setImplementation(m, (IMP)nbSafeCamlSetPf);\n'
    '}\n'
    '__attribute__((constructor)) static void installAbortProbe() {'
)
assert src.count(caml_anchor) == 1, 'caml_anchor mismatch'
src = src.replace(caml_anchor, caml_guard, 1)

def rep_fe(text, old, new, label):
    c = text.count(old)
    assert c == 1, f'FE anchor mismatch ({c}) for {label}'
    return text.replace(old, new, 1)

# 1. Gate heavy GPU/CPU diagnostic profiling (ELISH_DRAW_TIMES, ELISH_PASS_COUNTERS, SHENG_DIAG,
#    gCaptureFrames trace I/O, watchProgress 10Hz timer, sampleWorker thread_suspend, observe dladdr)
#    behind opt-in file /private/var/ngpu/debug/profile-metal while KEEPING all performance paths
#    (ELISH_OPTIMIZED_HDR, ELISH_INLINE_COLOR, ELISH_PUSH_STORAGE, ELISH_DIRECT_ASPECT,
#     ELISH_PIPELINE_FETCH, NATIVE_METAL_FLOW=6, gEncodeThread, nmb_encode_begin, _bindings dedup,
#     _unusedVisibility elision)!
src = rep_fe(
    src,
    'static bool enabled;\n',
    'static bool enabled;\nstatic bool profileActive() { static const bool on = access("/private/var/ngpu/debug/profile-metal", F_OK) == 0; return on; }\n',
    'LaunchProfile::profileActive helper',
)

src = rep_fe(
    src,
    '  if(!applies())return;\n'
    '  enabled=true;\n'
    '  if(pthread_main_np())mainThread.store(pthread_mach_thread_np(pthread_self()));\n'
    '  write("start");\n'
    '  watchProgress();\n'
    '  dispatch_after(dispatch_time(DISPATCH_TIME_NOW,152*NSEC_PER_SEC),dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{sampleWorker();});\n'
    '  dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{observe();});\n',
    '  if(!applies())return;\n'
    '  enabled=true;\n'
    '  if(!profileActive())return;\n'
    '  if(pthread_main_np())mainThread.store(pthread_mach_thread_np(pthread_self()));\n'
    '  write("start");\n'
    '  watchProgress();\n'
    '  dispatch_after(dispatch_time(DISPATCH_TIME_NOW,152*NSEC_PER_SEC),dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{sampleWorker();});\n'
    '  dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{observe();});\n',
    'gate LaunchProfile background profiler threads',
)

# 2. Gate EncodeThread HostSample (every 32nd batch), per-batch Pool::trim, and raise batch cap 256->512
src = rep_fe(
    src,
    '     if(LaunchProfile::enabled)nmb_encode_batch();\n',
    '     if(LaunchProfile::enabled && LaunchProfile::profileActive())nmb_encode_batch();\n',
    'skip frequent Pool::trim in production',
)
src = rep_fe(
    src,
    '      if(LaunchProfile::enabled && (batch->serial*11400714819323198485ull>>59)==0) {\n',
    '      if(LaunchProfile::enabled && LaunchProfile::profileActive() && (batch->serial*11400714819323198485ull>>59)==0) {\n',
    'gate EncodeThread HostSample',
)
src = rep_fe(
    src,
    ' if(tBatch->count>=256)encodeFlush();\n',
    ' if(tBatch->count>=512)encodeFlush();\n',
    'raise EncodeBatch cap 256->512',
)

# 3. Gate LaunchProfile::Activity & commit/render os_log counters behind profileActive()
src = rep_fe(
    src,
    '  if(!enabled)return;\n'
    '  tag=(uint64_t(threadIdLow())<<32)|(index&0xffffff);\n',
    '  if(!enabled || !profileActive())return;\n'
    '  tag=(uint64_t(threadIdLow())<<32)|(index&0xffffff);\n',
    'gate Activity CAS scan',
)
src = rep_fe(
    src,
    ' if(LaunchProfile::enabled && !(self.commitIndex%32)) {\n',
    ' if(LaunchProfile::enabled && LaunchProfile::profileActive() && !(self.commitIndex%32)) {\n',
    'gate commitIndex%32 os_log',
)

# 4. Gate ELISH_DRAW_TIMES, ELISH_PASS_COUNTERS, SHENG_DIAG, and gCaptureFrames behind profileActive()!
src = rep_fe(
    src,
    ' const bool capture=(nativeIsRenderServer() || game) && !gCacheRoot.empty();\n'
    ' if(LaunchProfile::applies()) {\n'
    '  setenv("ELISH_OPTIMIZED_HDR","1",1);\n'
    '  if(setenv("ELISH_INLINE_COLOR","1",1))abort();\n'
    '  if(setenv("ELISH_DRAW_TIMES","1",1) || setenv("ELISH_PASS_COUNTERS","1",1))abort();\n'
    '  if(setenv("IR3_SHADER_DEBUG","noearlypreamble",1) || setenv("ELISH_PUSH_STORAGE","1",1))abort();\n'
    '  if(setenv("ELISH_DIRECT_ASPECT","1",1) || setenv("ELISH_PIPELINE_FETCH","1",1))abort();\n'
    '  gEncodeThread=access("/private/var/ngpu/debug/no-encode-thread",F_OK)!=0;\n'
    '  if(gEncodeThread && setenv("NATIVE_METAL_FLOW","6",1))abort();\n'
    ' }\n'
    ' if(capture || LaunchProfile::applies())setenv("SHENG_DIAG","1",1);\n',
    ' const bool profOn=LaunchProfile::profileActive();\n'
    ' const bool capture=profOn && (nativeIsRenderServer() || game) && !gCacheRoot.empty();\n'
    ' if(LaunchProfile::applies()) {\n'
    '  setenv("ELISH_OPTIMIZED_HDR","1",1);\n'
    '  if(setenv("ELISH_INLINE_COLOR","1",1))abort();\n'
    '  if(profOn && (setenv("ELISH_DRAW_TIMES","1",1) || setenv("ELISH_PASS_COUNTERS","1",1)))abort();\n'
    '  if(setenv("IR3_SHADER_DEBUG","noearlypreamble",1) || setenv("ELISH_PUSH_STORAGE","1",1))abort();\n'
    '  if(setenv("ELISH_DIRECT_ASPECT","1",1) || setenv("ELISH_PIPELINE_FETCH","1",1))abort();\n'
    '  gEncodeThread=access("/private/var/ngpu/debug/no-encode-thread",F_OK)!=0;\n'
    '  if(gEncodeThread && setenv("NATIVE_METAL_FLOW","6",1))abort();\n'
    ' }\n'
    ' if(capture || (profOn && LaunchProfile::applies()))setenv("SHENG_DIAG","1",1);\n',
    'gate Turnip SHENG_DIAG + DRAW_TIMES + PASS_COUNTERS + capture',
)

# 5. gpuopt-v9: Gate per-call atomic stores (currentCall/currentBatch), noteFormats mutex lock,
#    gRhythm A8 diagnostic readback, and enable universal _bindings dedup + _unusedVisibility elision
#    + batched range setters (buffers/textures/samplers) for ALL Metal apps!
src = rep_fe(
    src,
    '    if(LaunchProfile::enabled)LaunchProfile::currentCall.store((uintptr_t)header.run,std::memory_order_relaxed);\n',
    '    if(LaunchProfile::enabled && LaunchProfile::profileActive())LaunchProfile::currentCall.store((uintptr_t)header.run,std::memory_order_relaxed);\n',
    'gate currentCall atomic store',
)
src = rep_fe(
    src,
    '      if(LaunchProfile::enabled)LaunchProfile::currentBatch.store(batch->serial,std::memory_order_relaxed);\n',
    '      if(LaunchProfile::enabled && LaunchProfile::profileActive())LaunchProfile::currentBatch.store(batch->serial,std::memory_order_relaxed);\n',
    'gate currentBatch atomic store',
)
src = rep_fe(
    src,
    '      if(LaunchProfile::enabled) {\n'
    '       LaunchProfile::currentCall.store(0,std::memory_order_relaxed);\n'
    '       LaunchProfile::currentBatch.store(0,std::memory_order_relaxed);\n'
    '      }\n',
    '      if(LaunchProfile::enabled && LaunchProfile::profileActive()) {\n'
    '       LaunchProfile::currentCall.store(0,std::memory_order_relaxed);\n'
    '       LaunchProfile::currentBatch.store(0,std::memory_order_relaxed);\n'
    '      }\n',
    'gate currentCall/Batch clear',
)
src = rep_fe(
    src,
    ' if(self && LaunchProfile::enabled && !gDrawStats && !dumpRange().first && !gWatchSources)\n'
    '  _bindings=acquireBindings();\n',
    ' if(self && !gDrawStats && !dumpRange().first && !gWatchSources)\n'
    '  _bindings=acquireBindings();\n',
    'universal NBRenderBindings dedup',
)
src = rep_fe(
    src,
    ' if(_bindings){_bindings->report();releaseBindings(std::move(_bindings));}\n'
    ' if(LaunchProfile::enabled && !_calledVisibility)_unusedVisibility.store(true,std::memory_order_release);\n',
    ' if(_bindings){if(LaunchProfile::profileActive())_bindings->report();releaseBindings(std::move(_bindings));}\n'
    ' if(!_calledVisibility)_unusedVisibility.store(true,std::memory_order_release);\n',
    'gate bindings report + universal unusedVisibility',
)
src = rep_fe(
    src,
    '  if(LaunchProfile::enabled && pass.visibility) {\n'
    '   if(current->_unusedVisibility.load(std::memory_order_acquire)) {\n'
    '    ++LaunchProfile::unusedQueries;\n',
    '  if(pass.visibility) {\n'
    '   if(current->_unusedVisibility.load(std::memory_order_acquire)) {\n'
    '    if(LaunchProfile::profileActive())++LaunchProfile::unusedQueries;\n',
    'universal unusedVisibility check in make',
)
src = rep_fe(
    src,
    ' noteFormats(self.passKey|((uint64_t)((NBRenderPipeline *)state).stateFormat<<32));\n',
    ' if(LaunchProfile::profileActive() || traceWanted())noteFormats(self.passKey|((uint64_t)((NBRenderPipeline *)state).stateFormat<<32));\n',
    'gate noteFormats mutex lock',
)
src = rep_fe(
    src,
    ' if(stage==2 && texture && gRhythm.load(std::memory_order_relaxed)) {\n',
    ' if(stage==2 && texture && LaunchProfile::profileActive() && gRhythm.load(std::memory_order_relaxed)) {\n',
    'gate gRhythm A8 diagnostic readback',
)

# 6. Range-batched buffer/texture/sampler setters (single ENCODE closure per range!)
old_range = (
    '- (void)setVertexBuffers:(const id<MTLBuffer> __unsafe_unretained [])b offsets:(const NSUInteger [])o withRange:(NSRange)r {\n'
    ' for(NSUInteger k=0;k<r.length;k++)[self buffer:b[k] offset:o[k] index:r.location+k stage:1];\n'
    '}\n'
    '- (void)setFragmentBuffers:(const id<MTLBuffer> __unsafe_unretained [])b offsets:(const NSUInteger [])o withRange:(NSRange)r {\n'
    ' for(NSUInteger k=0;k<r.length;k++)[self buffer:b[k] offset:o[k] index:r.location+k stage:2];\n'
    '}\n'
    '- (void)setVertexBytes:(const void *)p length:(NSUInteger)n atIndex:(NSUInteger)i {[self bytes:p length:n index:i stage:1];}\n'
    '- (void)setFragmentBytes:(const void *)p length:(NSUInteger)n atIndex:(NSUInteger)i {[self bytes:p length:n index:i stage:2];}\n'
    '- (void)setVertexTexture:(id<MTLTexture>)t atIndex:(NSUInteger)i {[self texture:t index:i stage:1];}\n'
    '- (void)setFragmentTexture:(id<MTLTexture>)t atIndex:(NSUInteger)i {[self texture:t index:i stage:2];}\n'
    '- (void)setFragmentTextures:(const id<MTLTexture> __unsafe_unretained [])t withRange:(NSRange)r {\n'
    ' for(NSUInteger k=0;k<r.length;k++)[self texture:t[k] index:r.location+k stage:2];\n'
    '}\n'
    '- (void)setVertexSamplerState:(id<MTLSamplerState>)s atIndex:(NSUInteger)i {[self sampler:s index:i stage:1];}\n'
    '- (void)setFragmentSamplerState:(id<MTLSamplerState>)s atIndex:(NSUInteger)i {[self sampler:s index:i stage:2];}\n'
    '- (void)setVertexSamplerState:(id<MTLSamplerState>)s lodMinClamp:(float)a lodMaxClamp:(float)b atIndex:(NSUInteger)i {[self sampler:s lodMin:a max:b index:i stage:1];}\n'
    '- (void)setFragmentSamplerState:(id<MTLSamplerState>)s lodMinClamp:(float)a lodMaxClamp:(float)b atIndex:(NSUInteger)i {[self sampler:s lodMin:a max:b index:i stage:2];}\n'
    '- (void)setVertexSamplerStates:(const id<MTLSamplerState> __unsafe_unretained [])s withRange:(NSRange)r {\n'
    ' for(NSUInteger k=0;k<r.length;k++)[self sampler:s[k] index:r.location+k stage:1];\n'
    '}\n'
    '- (void)setFragmentSamplerStates:(const id<MTLSamplerState> __unsafe_unretained [])s withRange:(NSRange)r {\n'
    ' for(NSUInteger k=0;k<r.length;k++)[self sampler:s[k] index:r.location+k stage:2];\n'
    '}\n'
)
new_range = (
    '- (void)buffersBatch:(const id<MTLBuffer> __unsafe_unretained [])b offsets:(const NSUInteger [])o range:(NSRange)r stage:(uint32_t)stage {\n'
    ' if(r.length<=1 || r.length>31 || !gEncodeThread || onEncodeQueue() || gDrawStats || dumpRange().first) {\n'
    '  for(NSUInteger k=0;k<r.length;k++)[self buffer:b[k] offset:o[k] index:r.location+k stage:stage];\n'
    '  return;\n'
    ' }\n'
    ' struct BufOp { NmbBuffer *buf; uint64_t off; uint32_t idx; uint32_t offsetOnly; };\n'
    ' BufOp ops[31]; uint32_t n=0; NBCommandBuffer *cb=self.commandBuffer;\n'
    ' for(NSUInteger k=0;k<r.length;k++) {\n'
    '  id<MTLBuffer> buffer=b[k]; NSUInteger offset=o[k]; NSUInteger index=r.location+k;\n'
    '  if(buffer && !NB_IS_CLASS(buffer, NBBuffer)){[cb refuse:@"foreign buffer"];return;}\n'
    '  if(_bindings && index<31) {\n'
    '   auto &table=_bindings->stages[stage-1]; auto &slot=table.buffers[index];\n'
    '   if(buffer && buffer.heap)slot.set=false;\n'
    '   else {\n'
    '    const bool bound=slot.bind(buffer);\n'
    '    const bool same=bound && table.offsets[index]==offset;\n'
    '    table.offsets[index]=offset;\n'
    '    if(_bindings->record(LaunchProfile::Buffer,same))continue;\n'
    '    if(bound && buffer) {\n'
    '     ++_bindings->counts[LaunchProfile::OffsetMove];\n'
    '     ops[n++]={nullptr,offset,(uint32_t)index,1};\n'
    '     continue;\n'
    '    }\n'
    '   }\n'
    '  }\n'
    '  if(buffer)[cb own:buffer];\n'
    '  ops[n++]={buffer?[(NBBuffer *)buffer handle]:nullptr,offset,(uint32_t)index,0};\n'
    ' }\n'
    ' if(!n)return;\n'
    ' const BufOp *inlined=static_cast<const BufOp *>(encodeAllocData(ops,n*sizeof(BufOp)));\n'
    ' ENCODE(for(uint32_t i=0;i<n;i++){\n'
    '  if(inlined[i].offsetOnly)[self check:nmb_encoder_set_buffer_offset(self.handle,stage,inlined[i].off,inlined[i].idx) what:"setBufferOffset"];\n'
    '  else [self check:nmb_encoder_set_buffer(self.handle,stage,inlined[i].buf,inlined[i].off,inlined[i].idx) what:"setBuffer"];\n'
    ' });\n'
    '}\n'
    '- (void)texturesBatch:(const id<MTLTexture> __unsafe_unretained [])t range:(NSRange)r stage:(uint32_t)stage {\n'
    ' if(r.length<=1 || r.length>32 || !gEncodeThread || onEncodeQueue() || gDrawStats || dumpRange().first || gWatchSources || LaunchProfile::profileActive() || traceWanted()) {\n'
    '  for(NSUInteger k=0;k<r.length;k++)[self texture:t[k] index:r.location+k stage:stage];\n'
    '  return;\n'
    ' }\n'
    ' struct TexOp { NmbTexture *tex; uint32_t idx; };\n'
    ' TexOp ops[32]; uint32_t n=0; NBCommandBuffer *cb=self.commandBuffer;\n'
    ' for(NSUInteger k=0;k<r.length;k++) {\n'
    '  id<MTLTexture> texture=t[k]; NSUInteger index=r.location+k;\n'
    '  if(texture && !NB_IS_CLASS(texture, NBTexture)){[cb refuse:@"foreign texture"];return;}\n'
    '  if(_bindings && index<32) {\n'
    '   auto &slot=_bindings->stages[stage-1].textures[index];\n'
    '   if(texture && (texture.heap || [(NBTexture *)texture surface]))slot.set=false;\n'
    '   else if(_bindings->record(LaunchProfile::Texture,slot.bind(texture)))continue;\n'
    '  }\n'
    '  if(texture) {\n'
    '   [cb own:texture];\n'
    '   if([(NBTexture *)texture surface])[cb.surfaces addObject:texture];\n'
    '  }\n'
    '  ops[n++]={texture?[(NBTexture *)texture handle]:nullptr,(uint32_t)index};\n'
    ' }\n'
    ' if(!n)return;\n'
    ' const TexOp *inlined=static_cast<const TexOp *>(encodeAllocData(ops,n*sizeof(TexOp)));\n'
    ' ENCODE(for(uint32_t i=0;i<n;i++)[self check:nmb_encoder_set_texture(self.handle,stage,inlined[i].tex,inlined[i].idx) what:"setTexture"];);\n'
    '}\n'
    '- (void)samplersBatch:(const id<MTLSamplerState> __unsafe_unretained [])s range:(NSRange)r stage:(uint32_t)stage {\n'
    ' if(r.length<=1 || r.length>16 || !gEncodeThread || onEncodeQueue() || gDrawStats || dumpRange().first) {\n'
    '  for(NSUInteger k=0;k<r.length;k++)[self sampler:s[k] index:r.location+k stage:stage];\n'
    '  return;\n'
    ' }\n'
    ' struct SmpOp { NmbSampler *smp; uint32_t idx; };\n'
    ' SmpOp ops[16]; uint32_t n=0; NBCommandBuffer *cb=self.commandBuffer;\n'
    ' for(NSUInteger k=0;k<r.length;k++) {\n'
    '  id<MTLSamplerState> sampler=s[k]; NSUInteger index=r.location+k;\n'
    '  if(sampler && !NB_IS_CLASS(sampler, NBSampler)){[cb refuse:@"foreign sampler"];return;}\n'
    '  if(_bindings && index<16 && _bindings->record(LaunchProfile::Sampler,_bindings->stages[stage-1].samplers[index].bind(sampler)))continue;\n'
    '  if(sampler)[cb own:sampler];\n'
    '  ops[n++]={sampler?[(NBSampler *)sampler handle]:nullptr,(uint32_t)index};\n'
    ' }\n'
    ' if(!n)return;\n'
    ' const SmpOp *inlined=static_cast<const SmpOp *>(encodeAllocData(ops,n*sizeof(SmpOp)));\n'
    ' ENCODE(for(uint32_t i=0;i<n;i++)[self check:nmb_encoder_set_sampler(self.handle,stage,inlined[i].smp,inlined[i].idx) what:"setSamplerState"];);\n'
    '}\n'
    '- (void)setVertexBuffers:(const id<MTLBuffer> __unsafe_unretained [])b offsets:(const NSUInteger [])o withRange:(NSRange)r {\n'
    ' [self buffersBatch:b offsets:o range:r stage:1];\n'
    '}\n'
    '- (void)setFragmentBuffers:(const id<MTLBuffer> __unsafe_unretained [])b offsets:(const NSUInteger [])o withRange:(NSRange)r {\n'
    ' [self buffersBatch:b offsets:o range:r stage:2];\n'
    '}\n'
    '- (void)setVertexBytes:(const void *)p length:(NSUInteger)n atIndex:(NSUInteger)i {[self bytes:p length:n index:i stage:1];}\n'
    '- (void)setFragmentBytes:(const void *)p length:(NSUInteger)n atIndex:(NSUInteger)i {[self bytes:p length:n index:i stage:2];}\n'
    '- (void)setVertexTexture:(id<MTLTexture>)t atIndex:(NSUInteger)i {[self texture:t index:i stage:1];}\n'
    '- (void)setVertexTextures:(const id<MTLTexture> __unsafe_unretained [])t withRange:(NSRange)r {\n'
    ' [self texturesBatch:t range:r stage:1];\n'
    '}\n'
    '- (void)setFragmentTexture:(id<MTLTexture>)t atIndex:(NSUInteger)i {[self texture:t index:i stage:2];}\n'
    '- (void)setFragmentTextures:(const id<MTLTexture> __unsafe_unretained [])t withRange:(NSRange)r {\n'
    ' [self texturesBatch:t range:r stage:2];\n'
    '}\n'
    '- (void)setVertexSamplerState:(id<MTLSamplerState>)s atIndex:(NSUInteger)i {[self sampler:s index:i stage:1];}\n'
    '- (void)setFragmentSamplerState:(id<MTLSamplerState>)s atIndex:(NSUInteger)i {[self sampler:s index:i stage:2];}\n'
    '- (void)setVertexSamplerState:(id<MTLSamplerState>)s lodMinClamp:(float)a lodMaxClamp:(float)b atIndex:(NSUInteger)i {[self sampler:s lodMin:a max:b index:i stage:1];}\n'
    '- (void)setFragmentSamplerState:(id<MTLSamplerState>)s lodMinClamp:(float)a lodMaxClamp:(float)b atIndex:(NSUInteger)i {[self sampler:s lodMin:a max:b index:i stage:2];}\n'
    '- (void)setVertexSamplerStates:(const id<MTLSamplerState> __unsafe_unretained [])s withRange:(NSRange)r {\n'
    ' [self samplersBatch:s range:r stage:1];\n'
    '}\n'
    '- (void)setFragmentSamplerStates:(const id<MTLSamplerState> __unsafe_unretained [])s withRange:(NSRange)r {\n'
    ' [self samplersBatch:s range:r stage:2];\n'
    '}\n'
)
src = rep_fe(src, old_range, new_range, 'range-batched buffer/texture/sampler setters')

src = rep_fe(
    src,
    ' if(gDrawStats)[self noteState:kDSSampler key:stage<<8|(uint32_t)index object:(__bridge const void *)sampler value:0];\n'
    ' ENCODE([self check:nmb_encoder_set_sampler(self->_handle,stage,sampler?[(NBSampler *)sampler handle]:nullptr,(uint32_t)index) what:"setSamplerState"]);\n',
    ' if(sampler)[_commandBuffer own:sampler];\n'
    ' if(gDrawStats)[self noteState:kDSSampler key:stage<<8|(uint32_t)index object:(__bridge const void *)sampler value:0];\n'
    ' NmbSampler *rawSmp=sampler?[(NBSampler *)sampler handle]:nullptr;\n'
    ' ENCODE([self check:nmb_encoder_set_sampler(self->_handle,stage,rawSmp,(uint32_t)index) what:"setSamplerState"]);\n',
    'avoid cross-thread ARC retain/release on sampler',
)
src = rep_fe(
    src,
    ' id bound=_dumpBound[@(stage<<8|(uint32_t)index)];\n'
    ' if(gDrawStats)[self noteState:kDSOffset key:stage<<8|(uint32_t)index object:nullptr value:offset];\n'
    ' if([bound isKindOfClass:[NSArray class]])[self dumpBind:@[bound[0],@(offset)] index:index stage:stage];\n',
    ' if(gDrawStats)[self noteState:kDSOffset key:stage<<8|(uint32_t)index object:nullptr value:offset];\n'
    ' if(_dumpBound) {\n'
    '  id bound=_dumpBound[@(stage<<8|(uint32_t)index)];\n'
    '  if([bound isKindOfClass:[NSArray class]])[self dumpBind:@[bound[0],@(offset)] index:index stage:stage];\n'
    ' }\n',
    'skip NSNumber boxing in offset: when dump off',
)
src = rep_fe(
    src,
    ' struct Slot {\n'
    '  id __strong object=nil;\n'
    '  bool set=false;\n'
    '  bool bind(id next) {\n'
    '   if(set && object==next)return true;\n'
    '   object=next;set=true;return false;\n'
    '  }\n'
    ' };\n'
    ' struct Stage {\n'
    '  Slot buffers[31],textures[32],samplers[16];\n'
    '  NSUInteger offsets[31];\n'
    ' } stages[2];\n',
    ' struct Slot {\n'
    '  id __strong object=nil;\n'
    '  bool set=false;\n'
    '  bool bind(id next) {\n'
    '   if(set && object==next)return true;\n'
    '   object=next;set=true;return false;\n'
    '  }\n'
    ' };\n'
    ' struct RawSlot {\n'
    '  const void *object=nullptr;\n'
    '  bool set=false;\n'
    '  bool bind(id next) {\n'
    '   const void *p=(__bridge const void *)next;\n'
    '   if(set && object==p)return true;\n'
    '   object=p;set=true;return false;\n'
    '  }\n'
    ' };\n'
    ' struct Stage {\n'
    '  RawSlot buffers[31],textures[32],samplers[16];\n'
    '  NSUInteger offsets[31];\n'
    ' } stages[2];\n',
    'NBRenderBindings RawSlot zero-ARC dedup',
)
src = rep_fe(
    src,
    ' void clear() {\n'
    '  for(auto &st:stages) {\n'
    '   for(auto &s:st.buffers){s.object=nil;s.set=false;}\n'
    '   for(auto &s:st.textures){s.object=nil;s.set=false;}\n'
    '   for(auto &s:st.samplers){s.object=nil;s.set=false;}\n'
    '  }\n',
    ' void clear() {\n'
    '  memset(stages,0,sizeof stages);\n',
    'NBRenderBindings fast memset clear',
)
src = rep_fe(
    src,
    ' std::vector<std::pair<IOSurfaceID,IOSurfaceRef>> _countedSurfaces;\n',
    ' std::vector<std::pair<IOSurfaceID,IOSurfaceRef>> _countedSurfaces;\n'
    ' const void *_ownCache[64];\n',
    'NBCommandBuffer _ownCache ivar',
)
src = rep_fe(
    src,
    '- (void)own:(id)resource {\n'
    ' const NSUInteger before=_resourceOwners.count;\n'
    ' [_resourceOwners addObject:resource];\n'
    ' if(_resourceOwners.count==before)return;\n',
    '- (void)own:(id)resource {\n'
    ' const void *p=(__bridge const void *)resource;\n'
    ' const unsigned s=(unsigned)((((uintptr_t)p>>4)*2654435761u)&63u);\n'
    ' if(_ownCache[s]==p || _ownCache[(s+1)&63u]==p)return;\n'
    ' const NSUInteger before=_resourceOwners.count;\n'
    ' [_resourceOwners addObject:resource];\n'
    ' if(!_ownCache[s])_ownCache[s]=p;else _ownCache[(s+1)&63u]=p;\n'
    ' if(_resourceOwners.count==before)return;\n',
    'NBCommandBuffer own: 2-way 64-slot fast filter',
)
src = rep_fe(
    src,
    ' if(buffer && ![(id)buffer isKindOfClass:[NBBuffer class]]){[_commandBuffer refuse:@"foreign buffer"];return;}\n',
    ' if(buffer && !NB_IS_CLASS(buffer, NBBuffer)){[_commandBuffer refuse:@"foreign buffer"];return;}\n',
    'buffer: NB_IS_CLASS',
)
src = rep_fe(
    src,
    ' if(texture && ![(id)texture isKindOfClass:[NBTexture class]]){[_commandBuffer refuse:@"foreign texture"];return;}\n',
    ' if(texture && !NB_IS_CLASS(texture, NBTexture)){[_commandBuffer refuse:@"foreign texture"];return;}\n',
    'texture: NB_IS_CLASS',
)
src = rep_fe(
    src,
    ' [self dumpBind:texture index:index stage:stage+4];\n',
    ' if(dumpMaybe(_commandBuffer))[self dumpBind:texture index:index stage:stage+4];\n',
    'texture: guard dumpBind',
)
src = rep_fe(
    src,
    ' if(sampler && ![(id)sampler isKindOfClass:[NBSampler class]]){[_commandBuffer refuse:@"foreign sampler"];return;}\n'
    ' if(_bindings && (stage==1 || stage==2) && index<16 &&\n'
    '    _bindings->record(LaunchProfile::Sampler,_bindings->stages[stage-1].samplers[index].bind(sampler)))return;\n'
    ' [self dumpBind:sampler index:index stage:stage+8];\n',
    ' if(sampler && !NB_IS_CLASS(sampler, NBSampler)){[_commandBuffer refuse:@"foreign sampler"];return;}\n'
    ' if(_bindings && (stage==1 || stage==2) && index<16 &&\n'
    '    _bindings->record(LaunchProfile::Sampler,_bindings->stages[stage-1].samplers[index].bind(sampler)))return;\n'
    ' if(dumpMaybe(_commandBuffer))[self dumpBind:sampler index:index stage:stage+8];\n',
    'sampler: NB_IS_CLASS + guard dumpBind',
)
src = rep_fe(
    src,
    ' if(![(id)state isKindOfClass:[NBRenderPipeline class]]){[self.commandBuffer refuse:@"foreign render pipeline"];return;}\n'
    ' if(_bindings && _bindings->record(LaunchProfile::RenderState,_bindings->pipeline.bind(state)))return;\n'
    ' if(dumpRange().first)self.dumpPipeline=state;\n'
    ' if(LaunchProfile::profileActive() || traceWanted())noteFormats(self.passKey|((uint64_t)((NBRenderPipeline *)state).stateFormat<<32));\n'
    ' if(gDrawStats)[self noteState:kDSPipeline key:0 object:(__bridge const void *)state value:0];\n'
    ' ENCODE([self check:nmb_render_set_pipeline(self.handle,[(NBRenderPipeline *)state handle]) what:"setRenderPipelineState"]);\n',
    ' if(!NB_IS_CLASS(state, NBRenderPipeline)){[self.commandBuffer refuse:@"foreign render pipeline"];return;}\n'
    ' if(_bindings && _bindings->record(LaunchProfile::RenderState,_bindings->pipeline.bind(state)))return;\n'
    ' [self.commandBuffer own:state];\n'
    ' if(dumpRange().first)self.dumpPipeline=state;\n'
    ' if(LaunchProfile::profileActive() || traceWanted())noteFormats(self.passKey|((uint64_t)((NBRenderPipeline *)state).stateFormat<<32));\n'
    ' if(gDrawStats)[self noteState:kDSPipeline key:0 object:(__bridge const void *)state value:0];\n'
    ' NmbRenderPipeline *rawPipe=[(NBRenderPipeline *)state handle];\n'
    ' ENCODE([self check:nmb_render_set_pipeline(self.handle,rawPipe) what:"setRenderPipelineState"]);\n',
    'setRenderPipelineState: NB_IS_CLASS + zero-ARC rawPipe',
)
src = rep_fe(
    src,
    ' if(state && ![(id)state isKindOfClass:[NBDepthStencil class]]){[self.commandBuffer refuse:@"foreign depth/stencil state"];return;}\n'
    ' if(_bindings && _bindings->record(LaunchProfile::RenderState,_bindings->depth.bind(state)))return;\n'
    ' if(dumpRange().first)self.dumpDepth=state;\n'
    ' if(gDrawStats)[self noteState:kDSDepth key:0 object:(__bridge const void *)state value:0];\n'
    ' ENCODE([self check:nmb_render_set_depth_stencil(self.handle,state?[(NBDepthStencil *)state handle]:nullptr) what:"setDepthStencilState"]);\n',
    ' if(state && !NB_IS_CLASS(state, NBDepthStencil)){[self.commandBuffer refuse:@"foreign depth/stencil state"];return;}\n'
    ' if(_bindings && _bindings->record(LaunchProfile::RenderState,_bindings->depth.bind(state)))return;\n'
    ' if(state)[self.commandBuffer own:state];\n'
    ' if(dumpRange().first)self.dumpDepth=state;\n'
    ' if(gDrawStats)[self noteState:kDSDepth key:0 object:(__bridge const void *)state value:0];\n'
    ' NmbDepthStencil *rawDs=state?[(NBDepthStencil *)state handle]:nullptr;\n'
    ' ENCODE([self check:nmb_render_set_depth_stencil(self.handle,rawDs) what:"setDepthStencilState"]);\n',
    'setDepthStencilState: NB_IS_CLASS + zero-ARC rawDs',
)
src = rep_fe(
    src,
    '- (void)drawPrimitives:(MTLPrimitiveType)t vertexStart:(NSUInteger)s vertexCount:(NSUInteger)n instanceCount:(NSUInteger)i baseInstance:(NSUInteger)b {\n'
    ' if([self skipDraw])return;\n'
    ' gDraws++;self.commandBuffer->encodedWork.draws++;if(gDrawStats)[self noteDraw];[self noteDrawArea];\n',
    '- (void)drawPrimitives:(MTLPrimitiveType)t vertexStart:(NSUInteger)s vertexCount:(NSUInteger)n instanceCount:(NSUInteger)i baseInstance:(NSUInteger)b {\n'
    ' static const bool gHasSkip=getenv("NATIVE_METAL_SKIP_DRAWS")!=nullptr;\n'
    ' if(__builtin_expect(gHasSkip,0) && [self skipDraw])return;\n'
    ' gDraws++;self.commandBuffer->encodedWork.draws++;if(__builtin_expect(gDrawStats,0))[self noteDraw];if(__builtin_expect(_targetW!=0,0))[self noteDrawArea];\n',
    'drawPrimitives: fast skipDraw + noteDrawArea',
)
src = rep_fe(
    src,
    ' if(![(id)b isKindOfClass:[NBBuffer class]]){[self.commandBuffer refuse:@"foreign index buffer"];return;}\n'
    ' [self.commandBuffer own:b];\n'
    ' if([self skipDraw])return;\n'
    ' gDraws++;self.commandBuffer->encodedWork.draws++;if(gDrawStats)[self noteDraw];[self noteDrawArea];\n',
    ' if(!NB_IS_CLASS(b, NBBuffer)){[self.commandBuffer refuse:@"foreign index buffer"];return;}\n'
    ' [self.commandBuffer own:b];\n'
    ' static const bool gHasSkip=getenv("NATIVE_METAL_SKIP_DRAWS")!=nullptr;\n'
    ' if(__builtin_expect(gHasSkip,0) && [self skipDraw])return;\n'
    ' gDraws++;self.commandBuffer->encodedWork.draws++;if(__builtin_expect(gDrawStats,0))[self noteDraw];if(__builtin_expect(_targetW!=0,0))[self noteDrawArea];\n',
    'drawIndexedPrimitives: NB_IS_CLASS + fast skipDraw + noteDrawArea',
)
src = rep_fe(
    src,
    ' } else [self dumpDraw:@"indexed"];\n'
    ' ENCODE_KIND(Indexed,[self check:nmb_render_draw_indexed(self.handle,t,(uint32_t)n,k,[(NBBuffer *)b handle],o,(uint32_t)i,(int32_t)v,(uint32_t)bi) what:"drawIndexedPrimitives"]);\n',
    ' } else if(dumpMaybe(self.commandBuffer))[self dumpDraw:@"indexed"];\n'
    ' NmbBuffer *rawIdx=[(NBBuffer *)b handle];\n'
    ' ENCODE_KIND(Indexed,[self check:nmb_render_draw_indexed(self.handle,t,(uint32_t)n,k,rawIdx,o,(uint32_t)i,(int32_t)v,(uint32_t)bi) what:"drawIndexedPrimitives"]);\n',
    'drawIndexedPrimitives: guard dumpDraw + zero-ARC rawIdx',
)
src = rep_fe(
    src,
    ' if(![(id)buffer isKindOfClass:[NBBuffer class]]){[self.commandBuffer refuse:@"foreign indirect buffer"];return;}\n'
    ' [self.commandBuffer own:buffer];\n'
    ' gDispatches++;self.commandBuffer->encodedWork.dispatches++;\n'
    ' const std::array<uint64_t,3> g={group.width,group.height,group.depth};\n'
    ' ENCODE([self check:nmb_compute_dispatch_indirect(self.handle,[(NBBuffer *)buffer handle],offset,g.data()) what:"indirect dispatch"]);\n',
    ' if(!NB_IS_CLASS(buffer, NBBuffer)){[self.commandBuffer refuse:@"foreign indirect buffer"];return;}\n'
    ' [self.commandBuffer own:buffer];\n'
    ' gDispatches++;self.commandBuffer->encodedWork.dispatches++;\n'
    ' const std::array<uint64_t,3> g={group.width,group.height,group.depth};\n'
    ' NmbBuffer *rawInd=[(NBBuffer *)buffer handle];\n'
    ' ENCODE([self check:nmb_compute_dispatch_indirect(self.handle,rawInd,offset,g.data()) what:"indirect dispatch"]);\n',
    'dispatchIndirect: NB_IS_CLASS + zero-ARC rawInd',
)
fe.write_text(src, encoding='utf-8')
print('PATCHED NativeBridgeMetalFrontend.mm (gpuopt-v9: universal dedup/vis + zero-lock noteFormats + batched range setters)', flush=True)

source = metal.base / 'drivers/AdrenoMetal'
pm4 = metal.base / 'kits/AdrenoPM4'
memory, memory_options = memory_source.prepare(work_root)

identity = hashlib.sha256((RESULT['key'] + 'a650lse-v6-emptyguards-ir3opt-v2-cpuv3-v14-fastcls-zeroarc-a82lse-o3').encode()).hexdigest()
flags = ['-target', 'arm64-apple-ios17.0', '-isysroot', str(metal.sdk), '-O3', '-march=armv8.2-a+lse+rcpc+dotprod', '-mtune=cortex-a77', '-Wall', '-Wextra', '-Werror',
         '-fstack-protector-strong', f'-ffile-prefix-map={work_root}=AdrenoMetal']
include = [metal.header.parents[1], source, source.parent / 'Adreno740', pm4, metal.base / 'include',
           ROOT / 'scripts/wsl/performance', ROOT / 'drivers/AdrenoMetal/bridge']
objc = ['-std=c++17', '-fobjc-arc', '-Wno-deprecated-declarations',
        '-DMTLMathModeSafe=0', '-DMTLMathModeRelaxed=1', '-DMTLMathModeFast=2',
        '-DMTLMathFloatingPointFunctionsFast=0', '-DMTLMathFloatingPointFunctionsPrecise=1',
        f'-DNATIVE_METAL_BUILD_ID="{identity}"', *['-I' + str(p) for p in include]]

objects = []
units = [
    (work_root / metal.frontend.name, 'clang++-20', objc),
    (work_root / metal.plugin.name, 'clang++-20', objc),
    (pm4 / 'AdrenoPM4.c', 'clang-20', []),
    (memory, 'clang-20', memory_options),
]
for unit, compiler, options in units:
    obj = work_root / (unit.stem + '.o')
    print('CC', obj.name, flush=True)
    subprocess.run([compiler, *flags, *options, '-c', str(unit), '-o', str(obj)], check=True)
    objects.append(obj)

bundle_dir = work_root / base.name
bundle_dir.mkdir()
shutil.copy2(base / 'Info.plist', bundle_dir / 'Info.plist')

dylib = bundle_dir / 'libvulkan_freedreno.dylib'
shutil.copy2(NEW_DYLIB, dylib)
subprocess.run(['/usr/bin/llvm-strip-20', '-x', str(dylib)], check=True)
sign(dylib, 'org.blu-sharky.turnip')
uuid_out = subprocess.check_output(['/usr/bin/llvm-dwarfdump-20', '--uuid', str(dylib)], text=True).split()
require(uuid_out[0] == 'UUID:' and uuid_out[2] == '(arm64)', f'bad uuid {uuid_out}')
turnip_uuid = uuid_mod.UUID(uuid_out[1]).hex

metadata = json.loads((base / 'gpu-build.json').read_bytes())
key = RESULT['key']
metadata.update(
    runtime=key[:32],
    component=key[:40],
    bridge_component=key[:40],
    turnip_uuid=turnip_uuid,
    turnip_sha256=hashlib.sha256(dylib.read_bytes()).hexdigest(),
    cache_build=key[:32] + '-' + turnip_uuid,
    rust_bridge_sha256=RESULT['sha256'],
    metal_source_sha256=identity,
)
(bundle_dir / 'gpu-build.json').write_text(json.dumps(metadata, indent=2) + '\n')

binary = bundle_dir / 'NativeAdrenoMetal'
frameworks = ['Foundation', 'Metal', 'IOSurface', 'CoreGraphics']
print('LD NativeAdrenoMetal', flush=True)
subprocess.run([
    'ld64.lld-20', '-arch', 'arm64', '-platform_version', 'ios', '17.0', '17.5',
    '-syslibroot', str(metal.sdk), '-bundle', '-no_adhoc_codesign', '-dead_strip',
    '-o', str(binary), *[str(o) for o in objects], str(ARCHIVE),
    *[arg for name in frameworks for arg in ('-framework', name)], '-lc++', '-lSystem', '-lobjc',
], check=True)
subprocess.run(['llvm-strip-20', '-x', str(binary)], check=True)

raw = binary.read_bytes()
for marker in (b'tu_darwin_turn_plane_region', metadata['runtime'].encode(), b'NativeAdrenoMetal CB dump'):
    require(marker in raw, f'Missing marker {marker}')

resources = bundle_dir / '_CodeSignature/CodeResources'
resources.parent.mkdir()
sealed = plistlib.loads((base / '_CodeSignature/CodeResources').read_bytes())
for name in sealed['files']:
    sealed['files'][name] = hashlib.sha1((bundle_dir / name).read_bytes()).digest()
for name in sealed['files2']:
    sealed['files2'][name] = {'hash2': hashlib.sha256((bundle_dir / name).read_bytes()).digest()}
resources.write_bytes(plistlib.dumps(sealed))
sign(binary, 'org.blu-sharky.NativeAdrenoMetal', '--info-plist-file', bundle_dir / 'Info.plist',
     '--code-resources-file', resources)
main_sig, drv_sig = verify_metal(bundle_dir)
print('GPUOPT_V14_BUNDLE_VERIFIED', main_sig['cdhash'][:16], drv_sig['cdhash'][:16], flush=True)
