from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

from arm64 import check_pair, policy_call, require_policy_pair, target_function
from native import (BASE, LIBRARY, PATCH, PATCH_SHA, ROOT, SOURCE, STAGE, TARGET, apply_scope, base_spec,
                    compare_specs, digest, identity, require, safe, trial_spec, verify_tree)


class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.control = base_spec()
        cls.trial = trial_spec(cls.control)

    def test_spec_delta(self):
        compare_specs(self.control, self.trial)
        for field in ('compiled_sources', 'inputs', 'patches', 'tools', 'env', 'sources', 'target'):
            modified = deepcopy(self.trial)
            if field == 'compiled_sources':
                modified[field][SOURCE] = self.control[field][SOURCE]
            elif field == 'inputs':
                modified[field].pop(PATCH.relative_to(ROOT).as_posix())
            elif field == 'patches':
                modified[field].pop()
            elif field in ('tools', 'env', 'sources', 'target'):
                modified[field] = {}
            with self.subTest(field=field), self.assertRaises(ValueError):
                compare_specs(self.control, modified)

    def test_inventory_and_paths(self):
        self.assertEqual(len(self.control['compiled_sources']), 6073)
        self.assertEqual(len(self.control['patches']), 17)
        self.assertEqual(self.trial['patches'][-1], PATCH.relative_to(ROOT).as_posix())
        for name in ('../escape', '/absolute', '.git/config', 'C:/unsafe', 'a\\b'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                safe(STAGE, name)
        with self.assertRaises(ValueError):
            verify_tree(BASE / 'src', {})

    def test_source_contract(self):
        apply_scope()
        baseline = (STAGE / 'src' / SOURCE).read_text()
        candidate = (STAGE / 'candidate' / SOURCE).read_text()
        self.assertEqual(digest(STAGE / 'src' / SOURCE), self.control['compiled_sources'][SOURCE])
        self.assertEqual(digest(STAGE / 'candidate' / SOURCE), self.trial['compiled_sources'][SOURCE])
        self.assertNotIn('getprogname', baseline)
        self.assertEqual(candidate.count('getprogname'), 2)
        self.assertEqual(candidate.count('c"Yuanshen"'), 1)
        self.assertEqual(candidate.count('ContainmentPolicy::UnsafeOff'), 1)
        self.assertEqual(candidate.count('GuestIsolation::Off'), 1)
        self.assertIn('fn nmb_device_open_with_policy', candidate)

    def test_profile_mode(self):
        bridge = ROOT / 'drivers/AdrenoMetal/bridge'
        sys.path.insert(0, str(bridge))
        import door_profile
        original = list(door_profile.rust_bridge.patches)
        with mock.patch.object(door_profile.rust_bridge, 'patches', original.copy()):
            control_additions, control_metal = door_profile.configure('offset')
            control_patches = list(door_profile.rust_bridge.patches)
        with mock.patch.object(door_profile.rust_bridge, 'patches', original.copy()):
            trial_additions, trial_metal = door_profile.configure('unsafeoff')
            trial_patches = list(door_profile.rust_bridge.patches)
        self.assertEqual(trial_additions, [*control_additions, 'unsafeoff'])
        self.assertEqual(trial_metal, control_metal)
        self.assertEqual(trial_patches, [*control_patches, bridge / 'translator-unsafeoff.patch'])

    def test_machine_code(self):
        before, after = check_pair()
        self.assertEqual(len(policy_call(before)), 0)
        self.assertEqual(len(policy_call(after)), 1)
        damaged = dict(after, raw=after['raw'].replace('_getprogname', '_other'))
        with self.assertRaises(ValueError):
            require_policy_pair(before, damaged)
        with self.assertRaises(ValueError):
            require_policy_pair(after, after)

    def test_archive_identity(self):
        for mode in ('offset', 'unsafeoff'):
            receipt = json.loads((STAGE / mode / 'result.json').read_bytes())
            archive = STAGE / ('o' if mode == 'offset' else 'u') / TARGET / 'release' / LIBRARY
            self.assertEqual(receipt['key'], identity(json.loads((STAGE / mode / 'sources.json').read_bytes())))
            self.assertEqual(receipt['sha256'], digest(archive))
            self.assertEqual(receipt['arm64_objects'], 523)
            self.assertEqual(receipt['nmb_exports'], 202)


if __name__ == '__main__':
    unittest.main()
