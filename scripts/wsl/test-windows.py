from contextlib import ExitStack
import json
import os
from pathlib import Path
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

    def test_nohoist_isolated(self):
        tools = runpy.run_path(str(ROOT / 'scripts/wsl/verify-metal.py'))
        profile = tools['door_profile']
        receipt = json.loads((ROOT / '.local/gfx-work/yuanshen/profile73reuse/readback/build.json').read_bytes())
        results = []
        with profile.reserve(16):
            for mode in ('offset', 'nohoist'):
                folder = self.folder / mode
                folder.mkdir()
                with patch.object(profile.rust_bridge, 'patches', profile.rust_bridge.patches.copy()):
                    patches = tools['prepare_sources'](folder, mode, receipt)
                    source = (folder / tools['metal'].frontend.name).read_bytes()
                    results.append((patches, source, profile.rust_bridge.patches))
        (control, before, rust), (experiment, after, updated) = results
        self.assertEqual(experiment, [*control, tools['BRIDGE'] / 'metal-render-nohoist.patch'])
        self.assertEqual(rust, updated)
        self.assertEqual(before.count(b'"noearlypreamble"'), 1)
        self.assertEqual(after, before.replace(b'"noearlypreamble"', b'"noearlypreamble,nopreamble"'))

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
