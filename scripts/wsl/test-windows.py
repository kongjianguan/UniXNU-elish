from contextlib import ExitStack
import errno
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import macho_sign
import windows_hil


ROOT = windows_hil.ROOT
sys.path.insert(0, str(ROOT / 'scripts/elish-hil'))
import device


@unittest.skipUnless(device.WINDOWS, 'requires local Windows controller')
class WindowsTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(dir=ROOT / '.local', prefix='windows-test-')
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)

    def test_locks_and_inherited_descriptors(self):
        locks = [self.folder / name for name in ('queue.lock', 'board.lock')]
        with patch.object(windows_hil, 'LOCKS', locks), patch.dict(os.environ, ELISH_HIL_LOCKS=''):
            with device.exclusive(locks[0]), device.exclusive(locks[1]), ExitStack() as stack:
                with self.assertRaises(BlockingIOError):
                    windows_hil.reserve(stack)
                descriptors = [device.HELD[path] for path in locks]
                env = dict(os.environ, ELISH_HIL_LOCKS=' '.join(map(str, descriptors)))
                code = ('from contextlib import ExitStack; from pathlib import Path; import windows_hil, sys; '
                        'windows_hil.LOCKS=list(map(Path,sys.argv[1:])); windows_hil.reserve(ExitStack())')
                subprocess.run(['bash', '-c', '"$@"', 'test', sys.executable, '-B', '-c', code, *locks],
                               env=env, cwd=Path(__file__).parent, pass_fds=descriptors, check=True)
                os.environ['ELISH_HIL_LOCKS'] = ' '.join(map(str, reversed(descriptors)))
                with self.assertRaisesRegex(ValueError, 'lock file changed'):
                    windows_hil.reserve(stack)

    def test_console_readback(self):
        source = self.folder / 'usb-live.log'
        source.write_bytes(b'[c3-wifi] wifi-net: en0 address 127.0.0.1, test\r\n'
                           b'[c3-wifi] wifi-net: en0 address 192.168.1.92, test\r\n'
                           b'[c3-gui] watchdog deadline reached\r\n')
        with device.Console(self.folder) as console:
            console.runner = Mock()
            console.runner.poll.return_value = 0
            console.source = source
            self.assertTrue(console.ready.wait(5))
            self.assertTrue(console.watchdog.wait(5))
            self.assertEqual(console.endpoint, '192.168.1.92:4822')
            self.assertEqual(source.read_bytes(), console.log.read_bytes())
            self.assertFalse(console.problems)

    def test_debug_token_path(self):
        path = self.folder / 'local-test'
        with patch.object(device, 'token', path):
            path.touch()
            self.assertEqual(device.debug_token(), path)
        link = self.folder / 'link'
        link.symlink_to(path)
        with patch.object(device, 'token', link), self.assertRaises(ValueError):
            device.debug_token()

    def test_tail_retries_without_skipping_or_replaying(self):
        file = self.folder / 'stream'
        file.write_bytes(b'previous\nnext\n')
        transient = OSError(errno.ENODATA, 'no data')
        with file.open('rb', buffering=0) as stream:
            stream.seek(9)
            with patch.object(os, 'pread', side_effect=[transient, b'next\n']) as reader:
                self.assertEqual(device.tail_block(stream), b'next\n')
                self.assertEqual([call.args[2] for call in reader.call_args_list], [9, 9])
            with patch.object(os, 'pread', side_effect=transient):
                self.assertEqual(device.tail_block(stream), b'')
            stream.seek(0)
            with patch.object(os, 'pread', side_effect=transient), self.assertRaises(OSError):
                device.tail_block(stream)
            with patch.object(os, 'pread', side_effect=PermissionError), self.assertRaises(PermissionError):
                device.tail_block(stream)
            self.assertEqual(stream.tell(), 0)

    def test_door_recognition_rejects_static_or_partial_frames(self):
        tools = runpy.run_path(str(ROOT / 'scripts/elish-hil/door-confirm.py'))
        frame = tools['np'].zeros((640, 400, 3), dtype='float32')
        for top, left in ((500, 45), (299, 20), (30, 30)):
            frame[top:top + 10, left:left + 10] = 255
        self.assertTrue(tools['match']('door', frame, frame))
        changed = frame.copy()
        changed[299:309, 20:30] = 0
        self.assertFalse(tools['match']('door', changed, frame))
        self.assertFalse(tools['moving'](frame, frame))
        changed[50:245, 205:380] = 12
        self.assertFalse(tools['moving'](frame, changed))
        changed[380:585, 205:380] = 12
        self.assertTrue(tools['moving'](frame, changed))

    def test_dynamic_wallpaper_lock_and_desktop_recognition(self):
        tools = runpy.run_path(str(ROOT / 'scripts/elish-hil/door-confirm.py'))
        np = tools['np']
        def lock(background, blocks):
            frame = np.empty((640, 400, 3), dtype='float32')
            frame[:] = background
            frame[52:60, 160:250] = 255
            for left, right in blocks:
                frame[78:128, left:right] = 255
            frame[610:617, 158:242:4] = 255
            return frame
        first = lock((20, 40, 30), ((105, 113), (150, 158), (195, 203), (240, 248), (280, 288)))
        daylight = lock((120, 180, 140), ((112, 122), (154, 162), (198, 206), (236, 246), (276, 286)))
        self.assertTrue(tools['match']('lock', daylight, first))
        hidden = daylight.copy()
        hidden[610:617, 158:242] = 0
        self.assertFalse(tools['match']('lock', hidden, first))
        shifted = daylight.copy()
        shifted[40:140, 60:350] = (120, 180, 140)
        shifted[100:130, 150:250] = 255
        self.assertFalse(tools['match']('lock', shifted, first))
        desktop = np.empty((640, 400, 3), dtype='float32')
        desktop[:] = (10, 30, 60)
        for top in (230, 290, 350, 410, 470, 530):
            for left in (55, 135, 215, 295):
                desktop[top:top + 40, left:left + 40:3] = 240
                desktop[top:top + 40:3, left:left + 40] = 240
        desktop[610:630, 20:380:8] = 230
        changed = desktop.copy()
        changed[0:150] = (150, 190, 120)
        changed[212:640] += 15
        self.assertTrue(tools['match']('desktop', changed, desktop))
        changed[212:640] = (150, 190, 120)
        self.assertFalse(tools['match']('desktop', changed, desktop))

    def test_code_and_entitlement_tampering(self):
        original = (ROOT / '.local/dag-bangdream/staging/adrenoprobed').read_bytes()
        identity, _ = macho_sign.signature(original)
        self.assertEqual(identity['cdhash'], 'a69ed31baa8e26e3e6e21c978303779b41397481')
        for position in (4096, original.rindex(b'</plist>')):
            with self.subTest(position=position):
                damaged = bytearray(original)
                damaged[position] ^= 1
                with self.assertRaisesRegex(ValueError, 'hash slot'):
                    macho_sign.signature(damaged)

    def test_metal_dependencies(self):
        tools = runpy.run_path(str(ROOT / 'scripts/wsl/verify-metal.py'))
        self.assertEqual(len(tools['indirect_headers']()), 18)
        header = self.folder / 'bridge header.h'
        header.write_text('valid')
        deps = self.folder / 'unit.d'
        deps.write_text('unit.o: \\\n ' + str(header).replace(' ', '\\ ') + '\n')
        sources = {header.name: tools['metal'].digest(header)}
        check = tools['check_dependencies']
        check(deps, self.folder, sources, {}, {})
        with self.assertRaisesRegex(ValueError, 'unrecorded compiler input'):
            check(deps, self.folder, {}, {}, {})
        header.write_text('changed')
        with self.assertRaisesRegex(ValueError, 'unrecorded compiler input'):
            check(deps, self.folder, sources, {}, {})

    def test_render_variants_isolated(self):
        tools = runpy.run_path(str(ROOT / 'scripts/wsl/verify-metal.py'))
        profile = tools['door_profile']
        receipt = json.loads((ROOT / '.local/gfx-work/yuanshen/profile73reuse/readback/build.json').read_bytes())
        results = {}
        with profile.reserve(16):
            for mode in ('offset', 'nohoist', 'noubo', 'hotorder'):
                folder = self.folder / mode
                folder.mkdir()
                with patch.object(profile.rust_bridge, 'patches', profile.rust_bridge.patches.copy()):
                    patches = tools['prepare_sources'](folder, mode, receipt)
                    source = (folder / tools['metal'].frontend.name).read_bytes()
                    results[mode] = patches, source, profile.rust_bridge.patches
        control, before, rust = results['offset']
        self.assertEqual(results['hotorder'], results['offset'])
        self.assertEqual(before.count(b'"noearlypreamble"'), 1)
        for mode, option in [('nohoist', b'nopreamble'), ('noubo', b'nouboopt')]:
            experiment, after, updated = results[mode]
            self.assertEqual(experiment, [*control, tools['BRIDGE'] / f'metal-render-{mode}.patch'])
            self.assertEqual(rust, updated)
            self.assertEqual(after, before.replace(b'"noearlypreamble"', b'"noearlypreamble,' + option + b'"'))

    def test_pass_snapshot(self):
        tools = runpy.run_path(str(ROOT / 'scripts/wsl/verify-metal.py'))
        profile = tools['door_profile']
        receipt = json.loads((ROOT / '.local/gfx-work/yuanshen/profile73reuse/readback/build.json').read_bytes())
        with profile.reserve(16):
            with patch.object(profile.rust_bridge, 'patches', profile.rust_bridge.patches.copy()):
                patches = tools['prepare_sources'](self.folder, 'passpack', receipt)
            self.assertEqual([path.name for path in patches[-2:]],
                             ['metal-render-offset.patch', 'metal-render-passpack.patch'])
            source = (self.folder / tools['metal'].frontend.name).read_text()
            snapshot = source[source.index('struct NBPassSnapshot {'):source.index('struct NBRenderBindings {')]
            start = source.index(' if(LaunchProfile::enabled && gEncodeThread && !onEncodeQueue() && !_dumpPending.count')
            branch = source[start:source.index('  made=[self encoder:current make:^{', start)]
            self.assertIn('NBPassSnapshot::fits(pass)', branch)
            self.assertIn('if(self.committed)', branch)
            self.assertIn('current.commandBuffer=self;', branch)
            self.assertIn('current.handle=created;', branch)
            self.assertIn('encodeLater(std::move(create),__func__,__LINE__,0,LaunchProfile::Make)', branch)
            self.assertNotIn('[make copy]', branch)
            start = branch.index('   auto desc=snapshot.restore();')
            query = branch[start:branch.index('   NmbEncoder *created=', start)]
            program = '''
#include <array>
#include <atomic>
#include <cassert>
#include <cstring>
#include <type_traits>
#include <vector>
#include "bridge/NativeMetalObjects.h"
''' + snapshot + '''
namespace LaunchProfile { unsigned unusedQueries=0,pendingQueries=0; }
struct Encoder { std::atomic_bool _unusedVisibility{false}; };
static NmbRenderPassDescriptor execute(const NBPassSnapshot &snapshot,Encoder *current) {
''' + query + '''
 return desc;
}
int main() {
 Encoder encoder;
 std::vector<NBPassSnapshot> queued;
 std::vector<NmbRenderPassDescriptor> original;
 for(unsigned number=0;number<257;++number) {
  NmbRenderPassDescriptor pass{};
  auto *bytes=reinterpret_cast<unsigned char *>(&pass);
  for(size_t position=0;position<sizeof(pass);++position)bytes[position]=(position*73+number*11)%256;
  pass.samples=(number%2)?1:4;
  pass.visibility=(number%3)?reinterpret_cast<NmbBuffer *>(&encoder):nullptr;
  pass.colors[1].texture=nullptr;
  pass.colors[1].resolve_texture=nullptr;
  for(unsigned index=2;index<8;++index)pass.colors[index]=pass.colors[1];
  assert(NBPassSnapshot::fits(pass));
  original.push_back(pass);
  queued.emplace_back(pass);
  for(unsigned index=1;index<8;++index) {
   auto changed=pass;
   changed.colors[index].texture=reinterpret_cast<NmbTexture *>(&encoder);
   assert(!NBPassSnapshot::fits(changed));
   changed=pass;
   changed.colors[index].resolve_texture=reinterpret_cast<NmbTexture *>(&encoder);
   assert(!NBPassSnapshot::fits(changed));
   changed=pass;
   changed.colors[index].store^=1;
   assert(!NBPassSnapshot::fits(changed));
  }
  memset(&pass,0,sizeof pass);
 }
 for(size_t index=0;index<queued.size();++index) {
  auto expected=original[index];
  for(bool unused:{false,true}) {
   encoder._unusedVisibility.store(unused,std::memory_order_release);
   if(unused)expected.visibility=nullptr;
   auto restored=execute(queued[index],&encoder);
   assert(!memcmp(&restored,&expected,sizeof restored));
  }
 }
 assert(LaunchProfile::unusedQueries==171 && LaunchProfile::pendingQueries==171);
}
'''
            executable = self.folder / 'passpack'
            subprocess.run(['clang++-20', '-std=c++17', '-O2', '-Wall', '-Werror', '-I', self.folder,
                            '-x', 'c++', '-', '-o', executable], input=program, text=True, check=True,
                           env=dict(os.environ, TMPDIR=str(self.folder)))
            subprocess.run([executable], cwd=self.folder, check=True)

    def test_index_draw_abi(self):
        tools = runpy.run_path(str(ROOT / 'scripts/wsl/verify-metal.py'))
        profile = tools['door_profile']
        receipt = json.loads((ROOT / '.local/gfx-work/yuanshen/profile73reuse/readback/build.json').read_bytes())
        with profile.reserve(16):
            with patch.object(profile.rust_bridge, 'patches', profile.rust_bridge.patches.copy()):
                patches = tools['prepare_sources'](self.folder, 'indexfast', receipt)
            self.assertEqual([path.name for path in patches[-2:]],
                             ['metal-render-offset.patch', 'metal-render-indexfast.patch'])
            source = (self.folder / tools['metal'].frontend.name).read_text()
            helper = source[source.index('struct NBIndexDraw {'):source.index('struct NBRenderBindings {')]
            start = source.index(' if(_bindings && NBIndexDraw::fits')
            body = source[start:source.index(' ENCODE_KIND(Indexed,', start)]
            self.assertIn('if(!args.run(self.handle,[(NBBuffer *)b handle]))', body)
            self.assertIn('[self check:false what:"drawIndexedPrimitives"]', body)
            self.assertEqual(body.count('encodeLater('), 1)
            self.assertEqual(source.count('ENCODE_KIND(Indexed,[self check:nmb_render_draw_indexed('), 1)
            capture = body[body.index('const NBIndexDraw'):body.index('auto draw=')]
            fields = dict(zip('t k o n i v bi'.split(), 'primitive type offset count instances base first'.split()))
            capture = re.sub(r'\b\w+\b', lambda token: fields.get(token[0], token[0]), capture)
            program = '''
#include <cassert>
#include <cstdint>
#include <initializer_list>
#include <tuple>
struct NmbEncoder {} encoder;
struct NmbBuffer {} buffer;
using Call = std::tuple<NmbEncoder*,uint64_t,uint32_t,uint64_t,NmbBuffer*,uint64_t,uint32_t,int32_t,uint32_t>;
Call observed;
unsigned calls=0;
bool nmb_render_draw_indexed(NmbEncoder *handle,uint64_t primitive,uint32_t count,uint64_t type,
                             NmbBuffer *indices,uint64_t offset,uint32_t instances,int32_t base,uint32_t first) {
 observed={handle,primitive,count,type,indices,offset,instances,base,first};
 ++calls;
 return indices!=nullptr;
}
''' + helper + '''
int main() {
 const uint64_t wide=uint64_t{1}<<32;
 assert(!NBIndexDraw::fits(wide,0) && !NBIndexDraw::fits(0,wide));
 for(uint64_t primitive:{0u,3u,UINT32_MAX})for(uint64_t type:{0u,1u,UINT32_MAX})
 for(uint64_t offset:{uint64_t{0},wide+3,UINT64_MAX})for(int64_t base:{INT32_MIN,-7,0,INT32_MAX}) {
  assert(NBIndexDraw::fits(primitive,type));
  const uint64_t count=offset, instances=wide+4, first=wide+9;
''' + capture + '''
  const unsigned before=calls;
  assert(args.run(&encoder,&buffer));
  assert(observed==Call(&encoder,primitive,uint32_t(count),type,&buffer,offset,4,int32_t(base),9));
  assert(!args.run(&encoder,nullptr));
  assert(calls==before+2);
 }
}
'''
            executable = self.folder / 'indexed'
            subprocess.run(['clang++-20', '-std=c++17', '-x', 'c++', '-', '-o', executable],
                           input=program, text=True, check=True, env=dict(os.environ, TMPDIR=str(self.folder)))
            subprocess.run([executable], cwd=self.folder, check=True)

    def test_pass_emplacement(self):
        tools = runpy.run_path(str(ROOT / 'scripts/wsl/verify-metal.py'))
        profile = tools['door_profile']
        receipt = json.loads((ROOT / '.local/gfx-work/yuanshen/profile73reuse/readback/build.json').read_bytes())
        program = (ROOT / 'sprints/20261218/door-emplace/batch.mm').read_text()
        with profile.reserve(16):
            for mode in ('passpack', 'emplace', 'mrt', 'blankcache'):
                folder = self.folder / mode
                folder.mkdir()
                with patch.object(profile.rust_bridge, 'patches', profile.rust_bridge.patches.copy()):
                    patches = tools['prepare_sources'](folder, mode, receipt)
                source = (folder / tools['metal'].frontend.name).read_text()

                def section(start, stop):
                    begin = source.index(start)
                    return source[begin:source.index(stop, begin)]

                multi = mode in ('mrt', 'blankcache')
                cached = mode == 'blankcache'
                prefix = 'template<unsigned Count> struct NBPassPrefix {' if multi else 'struct NBPassSnapshot {'
                snapshot = section(prefix, 'struct NBRenderBindings {')
                body = section('   NmbEncoder *created=snapshot.withDescriptor(' if cached else '   auto desc=snapshot.restore();',
                               '   current.handle=created;')
                fallback = section('  made=[self encoder:current make:^{', '  ((NBRenderEncoder *)made).resolveCopies')
                if mode == 'passpack':
                    baseline = patches, snapshot, body, fallback
                    continue
                if mode == 'emplace':
                    self.assertEqual(patches, [*baseline[0], tools['BRIDGE'] / 'metal-render-emplace.patch'])
                    self.assertEqual((snapshot, body, fallback), baseline[1:])
                    self.assertIn('return [=,snapshot=NBPassSnapshot(pass)]{', source)
                    self.assertIn('enqueueFactory(factory,LaunchProfile::Make);', source)
                    direct = patches
                else:
                    self.assertEqual(patches, [*direct, tools['BRIDGE'] / f'metal-render-{mode}.patch'])
                    direct = patches
                    if cached:
                        query = baseline[2].splitlines()[1:7]
                        self.assertEqual(body.splitlines()[1:7], [' ' + line for line in query])
                        self.assertIn('return nmb_render_encoder_new(handle,&desc);', body)
                        self.assertEqual(body.split('if(!created)')[1], baseline[2].split('if(!created)')[1])
                    else:
                        self.assertEqual(body, baseline[2])
                    self.assertEqual(fallback, baseline[3])
                    self.assertIn('return [=,snapshot=Snapshot(pass)]{', source)
                    self.assertIn('const bool multi=queuePass && !compact && NBMrtSnapshot::fits(pass);', source)
                    for name in ('single', 'wide'):
                        self.assertIn(f'enqueueFactory({name},LaunchProfile::Make);', source)
                batch = section('class EncodeBatch {', 'struct EncodeThread {')
                queue = section('template<class Factory> static void enqueueFactory', 'static void encodeDrain()')
                fixture = program.replace('#include "batch.inc"', batch + snapshot).replace('#include "queue.inc"', queue)
                executable = folder / 'batch'
                checks = ['-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-fno-omit-frame-pointer'] \
                    if os.environ.get('ELISH_BATCH_SANITIZE') == '1' else []
                subprocess.run(['clang++-20', '-std=c++17', '-O2', '-Wall', '-Werror', '-fobjc-arc',
                                '-fobjc-runtime=macosx-10.15', '-fno-exceptions', '-pthread', '-I', folder, *checks,
                                '-DTEST_MRT=' + str(int(multi)), '-DTEST_BLANKCACHE=' + str(int(cached)),
                                '-x', 'objective-c++', '-', '-o', executable],
                               input=fixture, text=True, check=True, env=dict(os.environ, TMPDIR=str(folder)))
                subprocess.run([executable], cwd=folder, check=True)

    def test_sparse_binding_lifetime(self):
        self.check_binding_lifetime('offset', 'sparse')

    def test_binding_cell(self):
        self.check_binding_lifetime('sparse', 'tablecell')

    def check_binding_lifetime(self, control, experiment):
        tools = runpy.run_path(str(ROOT / 'scripts/wsl/verify-metal.py'))
        profile = tools['door_profile']
        receipt = json.loads((ROOT / '.local/gfx-work/yuanshen/profile73reuse/readback/build.json').read_bytes())
        program = (ROOT / 'sprints/20261218/door-sparse/slots.mm').read_text()
        cell = experiment == 'tablecell'
        if cell:
            extra = (ROOT / 'sprints/20261218/door-tablecell/cell.mm').read_text()
            program = program.replace('#include "cell.inc"', extra)
        with profile.reserve(16):
            for mode in (control, experiment):
                folder = self.folder / mode
                folder.mkdir()
                with patch.object(profile.rust_bridge, 'patches', profile.rust_bridge.patches.copy()):
                    patches = tools['prepare_sources'](folder, mode, receipt)
                source = (folder / tools['metal'].frontend.name).read_text()
                if mode == control:
                    baseline = patches, source
                else:
                    self.assertEqual(patches, [*baseline[0], tools['BRIDGE'] / f'metal-render-{experiment}.patch'])
                    self.assertEqual(source.split('@implementation NBEncoder', 1)[1],
                                     baseline[1].split('@implementation NBEncoder', 1)[1])
                kinds = source[source.index('enum BindingKind'):source.index('static void drawTimes()')]
                prefix = 'struct __attribute__((visibility("hidden"))) NBRenderBindings' if mode == 'tablecell' else 'struct NBRenderBindings {'
                table = source[source.index(prefix):source.index('@implementation NBEncoder')]
                role = 'control' if mode == control else 'experiment'
                program = program.replace(f'#include "{role}.inc"', 'namespace LaunchProfile {\n' + kinds + '}\n' + table)
            executable = self.folder / 'slots'
            checks = ['-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-fno-omit-frame-pointer'] \
                if os.environ.get('ELISH_BATCH_SANITIZE') == '1' else []
            subprocess.run(['clang++-20', '-std=c++17', '-O2', '-Wall', '-Werror', '-fobjc-arc',
                            '-fobjc-runtime=macosx-10.15', '-fno-exceptions', '-pthread', *checks,
                            '-DTEST_CELL=' + str(int(cell)), '-x', 'objective-c++', '-',
                            '-o', executable], input=program, text=True, check=True,
                           env=dict(os.environ, TMPDIR=str(self.folder)))
            subprocess.run([executable], cwd=self.folder, check=True)

    def test_render_binding_transitions(self):
        tools = runpy.run_path(str(ROOT / 'scripts/wsl/verify-metal.py'))
        profile = tools['door_profile']
        metal = tools['metal']
        with profile.reserve(16):
            receipt = ROOT / '.local/gfx-work/yuanshen/profile73reuse/readback/build.json'
            with patch.object(profile.rust_bridge, 'patches', profile.rust_bridge.patches.copy()):
                tools['prepare_sources'](self.folder, 'offset', json.loads(receipt.read_bytes()))
            source = (self.folder / metal.frontend.name).read_text()

            def section(first, last):
                start = source.index(first)
                return source[start:source.index(last, start)]

            kinds = section('enum BindingKind', 'static void drawTimes()')
            cache = section('struct NBRenderBindings {', '@implementation NBEncoder')
            bind = section(' if(_bindings && (stage==1 || stage==2) && index<31)', ' if(buffer)[_commandBuffer own:buffer]')
            bind = bind.replace('buffer.heap', 'buffer->heap')
            move = section('- (void)offset:(NSUInteger)offset index:', ' id bound=_dumpBound').split('{', 1)[1]
            invalidate = section('- (void)bytes:(const void *)bytes length:', ' if(dumpMaybe(_commandBuffer))').split('{', 1)[1]
            program = '''
#include <array>
#include <atomic>
#include <cassert>
#include <cstring>
#include <cstdint>
struct Object { bool heap; } first{false}, second{false}, heapBuffer{true};
using id=Object*;
using NSUInteger=uint64_t;
#define __strong
#define nil nullptr
#define ENCODE(...) ++moves
namespace LaunchProfile {
''' + kinds + '}\n' + cache + '''
NBRenderBindings bindings;
auto *_bindings=&bindings;
unsigned moves=0, full=0, offsets=0;
void bind(id buffer, NSUInteger offset, unsigned stage=1, unsigned index=0) {
''' + bind + '''
 ++full;
}
void move(NSUInteger offset, unsigned stage=1, unsigned index=0) {
''' + move + '''
 ++offsets;
}
void bytes(unsigned stage=1, unsigned index=0) {
''' + invalidate + '''
}
int main() {
 bind(&first,0); bind(&first,0); bind(&first,64);
 assert(full==1 && moves==1);
 move(64); move(128); bind(&first,128);
 assert(offsets==1 && full==1 && moves==1);
 bind(&second,128); bind(&first,128,2); bind(&first,128,1,30);
 assert(full==4 && moves==1);
 bytes(); move(128); bind(&second,128);
 bind(nullptr,0); move(32); bind(&second,128);
 bind(&heapBuffer,0); bind(&heapBuffer,64); bind(&second,128);
 assert(full==10 && moves==1 && offsets==3);
 bind(&second,256,0); bind(&second,256,3); bind(&second,256,1,31);
 assert(full==13 && moves==1 && offsets==3);
 assert(bindings.counts[LaunchProfile::Buffer]==3);
 assert(bindings.counts[LaunchProfile::OffsetMove]==1);
}
'''
            executable = self.folder / 'bindings'
            subprocess.run(['clang++-20', '-std=c++17', '-x', 'c++', '-', '-o', executable],
                           input=program, text=True, check=True, env=dict(os.environ, TMPDIR=str(self.folder)))
            subprocess.run([executable], cwd=self.folder, check=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
