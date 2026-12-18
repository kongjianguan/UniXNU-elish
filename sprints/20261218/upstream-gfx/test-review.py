import hashlib
import struct
import unittest
from unittest.mock import patch

import review


class MetalTests(unittest.TestCase):
    def setUp(self):
        self.constants = {'required': ('B16@0:8', 16), 'setRequired:': ('v20@0:8B16', 32)}
        self.device = {'supportsCounterSampling:': ('B24@0:8Q16', 48), 'supportsPlacementSparse': ('B16@0:8', 56),
                       'newSharedEventWithOptions:': ('@24@0:8q16', 64)}
        field = ['adrp x8, 0x2000', 'ldrsw x8, [x8, #0x20]']
        self.code = {16: field + ['ldrb w0, [x0, x8]', 'ret'], 32: field + ['strb w2, [x0, x8]', 'ret'],
                     48: ['mov w0, #0x0', 'ret'], 56: ['mov w0, #0x0', 'ret']}

    def abi(self):
        return review.abi(self.constants, self.device, self.code.__getitem__)

    def test_matching_abi(self):
        self.assertEqual(self.abi()['required'], '0x10')

    def test_different_field(self):
        self.code[32][1] = 'ldrsw x8, [x8, #0x24]'
        with self.assertRaisesRegex(ValueError, 'storage'):
            self.abi()

    def test_legacy_getter(self):
        self.constants['isRequired'] = self.constants['required']
        with self.assertRaisesRegex(ValueError, 'storage'):
            self.abi()

    def test_wrong_signedness(self):
        self.device['newSharedEventWithOptions:'] = ('@24@0:8Q16', 64)
        with self.assertRaisesRegex(ValueError, 'newSharedEvent'):
            self.abi()

    def test_false_capability(self):
        for site in (48, 56):
            with self.subTest(site=site):
                with patch.dict(self.code, {site: ['mov w0, #0x1', 'ret']}):
                    with self.assertRaisesRegex(ValueError, 'supports'):
                        self.abi()

    def test_dynamic_branch(self):
        data = b'\0B24@0:8q16\0'
        code = ['cmp w8, #0x4', 'b.ne 0x124', 'adr x2, 0x800', 'nop', 'adrp x3, 0x0', 'add x3, x3, #0x1',
                'b 0x11c', 'mov x0, x21', 'bl 0x400']
        self.assertEqual(review.check_dynamic(code, 0x100, data, 0x400), '0x100')
        for index, value in [(0, 'cmp w8, #0x3'), (1, 'b.ne 0x120'), (6, 'b 0x11d'), (8, 'bl 0x404')]:
            with self.subTest(index=index), self.assertRaises(ValueError):
                review.check_dynamic(code[:index] + [value] + code[index + 1:], 0x100, data, 0x400)
        with self.assertRaises(ValueError):
            review.check_dynamic(code, 0x100, data.replace(b'q', b'Q'), 0x400)

    def test_shared_event(self):
        code = ['adrp x8, 0x0', 'ldr x1, [x8, #0x8]', 'b 0x400']
        data = struct.pack('<QQ', 0, 16) + b'newSharedEvent\0'
        review.check_forward(code, data, (8, 16), 0x400)
        for payload, refs, stub in [(data[:-1] + b':', (8, 16), 0x400), (data, (0, 8), 0x400), (data, (8, 16), 0x404)]:
            with self.subTest(refs=refs, stub=stub), self.assertRaises(ValueError):
                review.check_forward(code, payload, refs, stub)


class TranslatorTests(unittest.TestCase):
    def test_blob(self):
        self.assertEqual(review.blob(b'hello\n'), 'ce013625030ba8dba906f756967f9e9ca394464a')

    def test_tree(self):
        paths = [f'file-{index:02d}' for index in range(20)]
        values = {name: review.blob(name.encode()) for name in paths}
        digest = hashlib.sha256('\n'.join(name + ' ' + values[name] for name in paths).encode()).hexdigest()
        with patch.object(review, 'TREE', digest):
            review.check_tree(values, paths)
            for changed in [dict(list(values.items())[1:]), values | {paths[3]: values[paths[2]]}]:
                with self.assertRaisesRegex(ValueError, 'translator blobs'):
                    review.check_tree(changed, paths)


if __name__ == '__main__':
    unittest.main()
