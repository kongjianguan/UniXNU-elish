from pathlib import Path
import runpy
import unittest

TOOLS = runpy.run_path(str(Path(__file__).with_name('cell-binary.py')))


class CellTests(unittest.TestCase):
    def test_acquire_and_initialize(self):
        masks = [2816, 2552, 2032, 1280, 1016, 496]
        code = ['adrp x20, 0x2000', 'add x20, x20, #0x40', 'mov w8, #0x1', 'ldaxrb w9, [x20]',
                'stxrb w10, w8, [x20]', 'cbnz w10, 0xc', 'adrp x21, 0x1000', 'add x21, x21, #0x80',
                'mov x8, x21', 'tbz w9, #0x0, 0x40', 'mov x19, x0', 'mov x22, x0', 'mov w0, #0xcc0',
                'bl 0x900', 'mov x8, x0', 'mov x0, x22',
                *[f'str wzr, [x8, #{offset:#x}]' for offset in reversed(masks)],
                'str xzr, [x8, #0xc00]', 'strb wzr, [x8, #0xc08]', 'str xzr, [x8, #0xc10]',
                'strb wzr, [x8, #0xc18]', 'add x9, x8, #0xc98', 'str wzr, [x8, #0xcb8]',
                'movi.16b v0, #0x0', 'stp q0, q0, [x9]']
        self.assertEqual(TOOLS['allocation'](code, 0, 0x900, masks), (12, 0x1080, 0x2040))
        for index, bad in [(3, 'ldxrb w9, [x20]'), (5, 'cbnz w10, 0x0'), (7, 'add x21, x21, #0x81'),
                           (9, 'tbnz w9, #0x0, 0x40'), (12, 'mov w0, #0xc00'), (16, code[17]), (29, 'nop')]:
            with self.assertRaises(ValueError):
                TOOLS['allocation'](code[:index] + [bad] + code[index+1:], 0, 0x900, masks)

    def test_dispose(self):
        code = ['bl 0x800', 'adrp x8, 0x1000', 'add x8, x8, #0x80', 'cmp x0, x8', 'b.eq 0x1c',
                'bl 0x900', 'b 0x28', 'adrp x8, 0x2000', 'add x8, x8, #0x40', 'stlrb wzr, [x8]']
        args = (0, 0x800, 0x900, 0x1080, 0x2040)
        self.assertEqual(TOOLS['disposal'](code, *args)['release'], '0x24')
        for index, bad in [(0, 'nop'), (1, 'adrp x8, 0x2000'), (4, 'b.ne 0x1c'), (5, 'bl 0x800'),
                           (6, 'b 0x1c'), (8, 'add x8, x8, #0x41'), (9, 'strb wzr, [x8]')]:
            with self.assertRaises(ValueError):
                TOOLS['disposal'](code[:index] + [bad] + code[index+1:], *args)

    def test_arc_relocation_only(self):
        raw = b''.join((0x94000000 + (36 - site)//4).to_bytes(4, 'little') for site in range(0, 32, 4))
        args = ({0: 32}, {'_objc_release': 36}, 0)
        self.assertEqual(TOOLS['arc_sequence'](raw, *args), [b'ARC'] * 8)
        for first in ('08000094', '1f2003d5'):
            with self.assertRaises(ValueError):
                TOOLS['arc_sequence'](bytes.fromhex(first) + raw[4:], *args)


if __name__ == '__main__':
    unittest.main(verbosity=2)
