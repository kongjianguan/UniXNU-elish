from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'tools/adrenoprobed'),
                str(ROOT / 'drivers/AdrenoMetal/bridge'),
                str(ROOT / 'scripts/wsl')]

import performance_payload as perf


class KernelArgsTests(unittest.TestCase):
    def test_delta_is_validated_and_recorded(self):
        identity = dict(
            args=['serial=3', 'elish-encode-prime=1', 'elish-r45-watchdog=1'],
            args_delta=['elish-encode-prime=1'])
        manifest = dict(args=identity['args'], args_delta=identity['args_delta'])
        self.assertEqual(perf.kernel_args_delta(identity), ['elish-encode-prime=1'])
        self.assertEqual(perf.verify_kernel_args(manifest, identity), ['elish-encode-prime=1'])

    def test_delta_rejects_invalid_tokens(self):
        cases = [
            None,
            'elish-encode-prime=1',
            [''],
            ['elish encode=1'],
            ['elish-encode-prime='],
            ['=1'],
            ['elish-encode-prime=1', 'elish-encode-prime=1'],
            ['elish-gui-probe-seconds=900'],
            ['elish-usb-log=1'],
            ['elish-r45-watchdog=1'],
            ['elish-debug=1'],
            ['elish-hil-run=0000000000000000'],
            ['memory-outside-floor=0x85e00000'],
            ['elish-encode-prime=1', 'missing=1'],
        ]
        identity = dict(args=['serial=3', 'elish-encode-prime=1', 'elish-r45-watchdog=1',
                              'elish-gui-probe-seconds=900', 'elish-usb-log=1', 'elish-debug=1',
                              'elish-hil-run=0000000000000000', 'memory-outside-floor=0x85e00000'],
                        args_delta=[])
        for delta in cases:
            identity['args_delta'] = delta
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                perf.kernel_args_delta(identity)

    def test_delta_must_match_kernel_identity(self):
        identity = dict(args=['serial=3', 'elish-encode-prime=1'], args_delta=['elish-encode-prime=0'])
        with self.assertRaises(ValueError):
            perf.kernel_args_delta(identity)

    def test_merge_appends_without_reordering_or_duplicates(self):
        base = ['serial=3', 'elish-gui-probe-seconds=900', 'elish-r45-watchdog=1']
        extra = ['elish-encode-prime=1']
        self.assertEqual(perf.merge_kernel_args(base, extra),
                         [*base, 'elish-encode-prime=1'])
        self.assertEqual(perf.merge_kernel_args([*base, 'elish-encode-prime=1'], extra),
                         [*base, 'elish-encode-prime=1'])
        self.assertEqual(base, ['serial=3', 'elish-gui-probe-seconds=900', 'elish-r45-watchdog=1'])

    def test_merge_rejects_conflicting_value(self):
        with self.assertRaisesRegex(ValueError, 'conflict'):
            perf.merge_kernel_args(['elish-encode-prime=1'], ['elish-encode-prime=0'])

    def test_verify_rejects_missing_or_duplicate_receipt(self):
        identity = dict(args=['serial=3', 'elish-encode-prime=1'], args_delta=['elish-encode-prime=1'])
        for manifest in (
            dict(args=identity['args']),
            dict(args=identity['args'], args_delta=[]),
            dict(args=[*identity['args'], 'elish-encode-prime=1'], args_delta=identity['args_delta']),
        ):
            with self.subTest(manifest=manifest), self.assertRaises(ValueError):
                perf.verify_kernel_args(manifest, identity)


if __name__ == '__main__':
    unittest.main()
