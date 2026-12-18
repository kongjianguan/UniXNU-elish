from pathlib import Path
import runpy
import unittest

TOOLS = runpy.run_path(str(Path(__file__).with_name('blank-binary.py')))


def copy_words(source, target, count, register):
    code = []
    for offset in range(0, count, 8):
        code.extend([f'ldr x11, [x19, #{source+offset:#x}]', f'str x11, [{register}, #{target+offset:#x}]'])
    return code


class BlankTests(unittest.TestCase):
    def test_byte_ranges(self):
        for count in (1, 3):
            limit = 120 * count
            active = copy_words(0, 0, limit, 'x1')
            blank = [line for slot in range(count, 8) for line in copy_words(limit, slot*120, 120, 'x8')]
            suffix = copy_words(limit + 120, 960, 312, 'x8')
            result = TOOLS['verify_segments'](count, active, blank, suffix)
            self.assertEqual(result['hit_bytes'] + result['bypassed_bytes'], 1272)
            for bad in ((active[2:], blank, suffix), (active, blank[2:], suffix), (active, blank, suffix[:-2]),
                        (active, ['ldr x11, [x19]', *blank[1:]], suffix), (active, blank + blank[:2], suffix),
                        (active, blank, suffix[:-1] + ['str x11, [x8, #0x4f8]'])):
                with self.assertRaises(ValueError):
                    TOOLS['verify_segments'](count, *bad)

    def test_hit_branch(self):
        code = ['tbnz w22, #0x0, 0x34', 'ldrb w9, [x20, #0x4f8]', 'mov x8, x20', 'cmp w9, #0x1',
                'b.ne 0x34', 'add x0, x20, #0x78', 'mov x21, x1', 'add x1, x19, #0x78', 'mov w2, #0x78',
                'bl 0xabc', 'mov x1, x21', 'mov x8, x20', 'cbz w0, 0x68', 'str x11, [x8, #0x78]',
                'tbnz w22, #0x0, 0x44', 'mov w8, #0x1', 'strb w8, [x20, #0x4f8]', 'adrp x8, 0x1000',
                'add x8, x8, #0x20', 'ldxr x9, [x8]', 'add x9, x9, #0x7', 'stxr w10, x9, [x8]',
                'cbnz w10, 0x4c', 'cmp w22, #0x0', 'add x8, sp, #0x30', 'csel x8, x8, x20, ne',
                'adrp x8, 0x1000', 'add x8, x8, #0x28', 'b 0x4c']
        self.assertEqual(TOOLS['verify_branch'](code, 0, 9, 1), (13, 14, 26, 26))
        for index, instruction in ((0, 'nop'), (4, 'b.eq 0x34'), (8, 'mov w2, #0x70'), (12, 'cbnz w0, 0x68'),
                                   (12, 'cbz w0, 0x34'), (20, 'add x9, x9, #0x5'), (27, code[18]), (28, 'b 0x34')):
            with self.assertRaises(ValueError):
                TOOLS['verify_branch'](code[:index] + [instruction] + code[index+1:], 0, 9, 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
