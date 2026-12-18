from copy import deepcopy
import unittest

from arm64 import BASE, STAGE, compare_specs, decode, functions, mask_path
from native import LIBRARY, ROOT, SOURCE, TARGET, checked, safe, verify_tree
from door_inputs import REPLAY, read
from door_slotmask import OLD, PATCH, PINS, bind_rust


class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = read(BASE)
        cls.control, cls.trial = [read(STAGE / mode / 'sources.json') for mode in PINS]

    def test_profile(self):
        compare_specs(self.baseline, self.control, self.trial)
        for mode, spec in zip(PINS, (self.control, self.trial), strict=True):
            inputs = dict(read(REPLAY['WORK'] / 'profile73reuse/readback/build.json')['inputs'])
            archive, receipt = bind_rust(inputs, mode, [ROOT / name for name in spec['patches']])
            self.assertNotIn(OLD + 'result.json', inputs)
            self.assertEqual(inputs[archive.relative_to(ROOT).as_posix()], receipt['sha256'])
            self.assertEqual(PATCH in inputs, mode == 'slotmask')

    def test_delta(self):
        for field in ('compiled_sources', 'inputs', 'patches', 'tools', 'env'):
            modified = deepcopy(self.trial)
            modified[field] = self.control[field] if field in ('compiled_sources', 'inputs', 'patches') else {}
            with self.subTest(field=field), self.assertRaises(ValueError):
                compare_specs(self.baseline, self.control, modified)

    def test_unpaired(self):
        for mode in ('slotmask', 'nohoist'):
            with self.assertRaises(ValueError):
                bind_rust({}, mode, [ROOT / name for name in self.control['patches']])
        with self.assertRaises(ValueError):
            checked(STAGE / 's' / TARGET / 'release' / LIBRARY, read(STAGE / 'offset/result.json')['sha256'])

    def test_inventory(self):
        for name in ('../escape', '/absolute', '.git/config', 'C:/unsafe', 'a\\b'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                safe(STAGE, name)
        with self.assertRaises(ValueError):
            verify_tree(STAGE / 'offset', {})
        with self.assertRaises(ValueError):
            checked(STAGE / 'candidate' / SOURCE, self.control['compiled_sources'][SOURCE])

    def test_machine_code(self):
        library = (STAGE / 's' / TARGET / 'release' / LIBRARY).read_bytes()
        member, start, end, _ = functions(library, 523)['draw_rebound']
        lines = decode(member, start, end)
        mask_path(lines, start)
        for offset in (0x18c4, 0x1910, 0x1924, 0x194c, 0x1960, 0x1968, 0x1970, 0x19c4, 0x19cc):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                mask_path(lines | {offset: 'nop'}, start)


if __name__ == '__main__':
    unittest.main()
