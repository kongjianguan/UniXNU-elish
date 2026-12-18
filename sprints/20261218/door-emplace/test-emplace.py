from pathlib import Path
import runpy
import unittest

verify = runpy.run_path(str(Path(__file__).with_name('emplace-binary.py')))['verify_snapshot']


class EmplaceTests(unittest.TestCase):
    def setUp(self):
        self.code = []
        for index, source in enumerate([*range(0, 240, 8), *range(960, 1272, 8)]):
            self.code.extend([f'ldr x10, [x8, #{source:#x}]', f'str x10, [x22, #{16 + index * 8:#x}]'])

    def test_source_and_destination(self):
        self.assertEqual(verify(self.code), 552)
        for rows in (self.code[:-2], self.code + self.code[:2], ['ldr x10, [x8, #0x8]', *self.code[1:]],
                     [self.code[0], 'str x10, [x22, #0x0]', *self.code[2:]], ['bl 0x1234', *self.code]):
            with self.assertRaises(ValueError):
                verify(rows)

    def test_paired_stores_and_aliases(self):
        first = ['add x9, x22, #0x10', 'ldp q1, q2, [x8]', 'stp q1, q2, [x9]']
        self.assertEqual(verify(first + self.code[8:]), 552)
        first[-1] = 'stp q2, q1, [x9]'
        with self.assertRaises(ValueError):
            verify(first + self.code[8:])


if __name__ == '__main__':
    unittest.main(verbosity=2)
