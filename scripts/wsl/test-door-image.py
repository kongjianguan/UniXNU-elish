from unittest.mock import patch
import unittest

import door_image as image


class DoorImageTests(unittest.TestCase):
    def test_reject_unpaired_graphics(self):
        inventory = image.Inventory(False)
        for mode, experiment in [('nohoist', 'indexfast'), ('indexfast', 'nohoist'), ('offset', 'unknown')]:
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, 'unpaired'):
                image.graphics(inventory, mode, experiment)

    def test_control_receipts_are_not_interchangeable(self):
        inventory = image.Inventory(False)
        control = image.REPLAY['PAIRS']['nohoist'][0]
        with patch.dict(image.REPLAY['PAIRS'], indexfast=(control, 'unused')):
            with self.assertRaises(ValueError):
                image.graphics(inventory, 'offset', 'indexfast')

    def test_reject_wrong_watchdog(self):
        args = 'elish-debug=1 elish-usb-log=1 elish-gui-probe-seconds=420'
        with self.assertRaisesRegex(ValueError, '看门狗'):
            image.configuration(f'[[entry]]\nid="xnu"\nargs="{args}"'.encode())

    def test_reject_non_graphics_delta(self):
        base = dict(image.ORIGINAL)
        for key in (image.KERNEL, image.CONFIG, image.KERNEL + '.adt', 'extra'):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'non-graphics'):
                image.check_pair(base, base | {image.ADDON: 'changed', image.TRUST: 'changed', key: 'changed'})

    def test_reject_unbound_patch(self):
        template = dict(schema_version=1, safety={}, payload={}, boot_args={'variant': {}})
        inventory = image.Inventory(False)
        inventory.inputs['extra.patch'] = 'a' * 64
        with self.assertRaisesRegex(ValueError, 'patch coverage'):
            image.recipe_for(template, inventory)

    def test_reject_missing_and_escaping_input(self):
        inventory = image.Inventory(False)
        with self.assertRaises(ValueError):
            inventory.source('../elsewhere', '0' * 64, (image.KERNEL,))
        with self.assertRaises(ValueError):
            inventory.bind(image.SCRIPTS / 'elish_disk.py', (image.CONFIG,), '0' * 64)
        inventory.pending['file'] = 1
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            inventory.verify()

    def test_trust_and_modes_are_immutable(self):
        first = {image.ADDON: b'first', image.TRUST: b'1'}
        second = {image.ADDON: b'second', image.TRUST: b'2'}
        names = ('NativeAdrenoMetal', '_CodeSignature/CodeResources', 'gpu-build.json')
        def parse(data):
            return [dict(name=image.PREFIX + name, raw=data, mode=0o755) for name in names]
        with patch.dict(image.TOOLS, parse_addon=parse, parse_trust=lambda data: [b'same', data]):
            image.check_pair(first, second)
        with patch.dict(image.TOOLS, parse_addon=parse, parse_trust=lambda data: [data, data]):
            with self.assertRaisesRegex(ValueError, 'trust delta'):
                image.check_pair(first, second)
        with patch.dict(image.TOOLS, parse_addon=lambda data: [dict(row, mode=data) for row in parse(data)]):
            with self.assertRaisesRegex(ValueError, 'addon inventory'):
                image.check_pair(first, second)


if __name__ == '__main__':
    unittest.main()
