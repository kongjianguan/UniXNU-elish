from pathlib import Path
import runpy
import unittest

TOOLS = runpy.run_path(str(Path(__file__).with_name('mrt-binary.py')))


def copy_words(source, target, offsets):
    code = []
    for read, write in offsets:
        code.extend([f'ldr x10, [{source}, #{read:#x}]', f'str x10, [{target}, #{write:#x}]'])
    return code


class MrtTests(unittest.TestCase):
    def test_enqueue(self):
        depth = copy_words('x26', 'x27', [(index, index + 496) for index in range(0, 240, 8)])
        prefix = ['add x0, x27, #0x10', 'add x1, sp, #0x638', 'mov w2, #0x1e0', 'bl 0xabc']
        tail = ['ldr x9, [sp, #0x70]', *copy_words('x9', 'x27', [(index, index + 736) for index in range(0, 72, 8)])]
        code = depth + prefix + tail
        self.assertEqual(TOOLS['producer'](code, True, 0xabc), 792)
        for invalid in (code[:-2], depth[2:] + prefix + tail, depth + prefix[:2] + ['mov w2, #0x168', 'bl 0xabc'] + tail,
                        depth + ['add x0, x27, #0x0'] + prefix[1:] + tail, code + tail[1:3]):
            with self.assertRaises(ValueError):
                TOOLS['producer'](invalid, True, 0xabc)

    def test_restore(self):
        prefix = ['mov x19, x0', 'add x20, sp, #0x30', 'add x0, sp, #0x30', 'mov x1, x19', 'mov w2, #0x168', 'bl 0xabc']
        sources = list(range(360, 480, 8)) * 5 + list(range(480, 792, 8))
        copies = copy_words('x19', 'x20', zip(sources, range(360, 1272, 8), strict=True))
        query = ['ldr x8, [sp, #0x500]', 'ldarb w8, [x8]', 'str xzr, [sp, #0x500]', 'add x1, sp, #0x30']
        self.assertEqual(TOOLS['restore'](prefix + copies + query, 0xabc), 1272)
        for invalid in (copies[2:] + query, copies + query[:1] + query[2:], ['ldr x10, [x19]'] + copies[1:] + query,
                        copies[:-1] + ['str x10, [x20, #0x4f8]'] + query):
            with self.assertRaises(ValueError):
                TOOLS['restore'](prefix + invalid, 0xabc)


if __name__ == '__main__':
    unittest.main(verbosity=2)
