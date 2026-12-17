from copy import deepcopy
import struct
import unittest

import layout
import ubo


def slots():
    result = []
    for slot in range(12):
        step = ubo.hotspots.TARGETS[slot % 4][0]
        shader, flags = ubo.TARGETS[step]
        program = dict(preamble=17, nops=4, cat6=0, ldp=0, stp=0, waves=8, group=64, early=0)
        row = dict(hash=shader, flags=flags, draws=[0], vertices=3, fs=100, regs=8, tex=2, sy=1, ss=4,
                   us=1000, program=program)
        result.append(dict(slot=slot, tiles=20, count=1, shaders=[row]))
    return result


class RenderTests(unittest.TestCase):
    def test_forward_and_backward_branches(self):
        code = struct.pack('<IIII', 0x94000002, 0xd503201f, 0x17fffffe, 0x94000008)
        blocks = {'resident': [0, 8], 'rebound': [8, 8]}
        self.assertEqual(layout.direct_edges(code, blocks),
                         {('resident', 0, 37): 'rebound', ('rebound', 0, 5): 'resident'})

    def test_occupied_pages_not_address_span(self):
        page = layout.PAGE
        blocks = {'resident': [page - 4, 8], 'rebound': [page * 4, page]}
        offsets = {'resident': [0, 0], 'rebound': [4]}
        self.assertEqual(layout.footprint(blocks, offsets), dict(span_bytes=4 * page + 4, pages=3, sampled_pages=2))
        for offset in (-4, 1, 8):
            with self.assertRaises(ValueError):
                layout.footprint(blocks, dict(offsets, resident=[offset]))

    def test_layout_isolation(self):
        order = layout.PAIR['ORDER']
        names = (layout.ROOT / order).read_text().splitlines()
        control = dict(rust=1, compiler=2, driver=3, reference=4, inputs={}, patches={}, sources={'source': 1},
                       layout={name: [index * 8, 4] for index, name in enumerate(names)},
                       files={'NativeAdrenoMetal': 1, 'gpu-build.json': 1, '_CodeSignature/CodeResources': 1})
        experiment = dict(control, files=dict.fromkeys(control['files'], 2), inputs={order: 2},
                          layout={name: [index * 4, 4] for index, name in enumerate(names)})
        compare = layout.PAIR['compare']
        compare(control, experiment, order)
        for field, key, value in [('patches', 'other', 3), ('sources', 'source', 2), ('inputs', 'extra', 7),
                                  ('layout', names[1], [16, 4]), ('layout', names[-1], [28, 8])]:
            changed = deepcopy(experiment)
            changed[field][key] = value
            with self.assertRaises(ValueError):
                compare(control, changed, order)

    def test_driver_masks(self):
        driver = bytearray(256)
        for name, bit, position in [(b'nouboopt', 9, 64), (b'nopreamble', 13, 160), (b'noearlypreamble', 17, 232)]:
            struct.pack_into('<QQ', driver, position, len(driver) + 1, 1 << bit)
            driver.extend(b'\0' + name + b'\0')
        self.assertEqual(ubo.options(driver)['nouboopt'], 64)
        driver[73] ^= 2
        with self.assertRaises(ValueError):
            ubo.options(driver)

    def test_program_change_requires_code_and_hash(self):
        before = slots()
        after = deepcopy(before)
        for slot in (0, 4, 8):
            after[slot]['shaders'][0].update(hash='changed', us=900)
        self.assertFalse(ubo.compare_slots(before, after)[9]['changed'])
        for slot in (0, 4, 8):
            after[slot]['shaders'][0]['program']['cat6'] += 1
        after[8]['count'] += 1
        report = ubo.compare_slots(before, after)[9]
        self.assertTrue(report['changed'])
        self.assertEqual(report['excluded'], [8])
        self.assertEqual(report['median_delta_us'], -100)
        for field, value in [('draws', [1]), ('vertices', 6), ('flags', 0)]:
            bad = deepcopy(after)
            bad[4]['shaders'][0][field] = value
            with self.assertRaises(ValueError):
                ubo.compare_slots(before, bad)
        after[4]['shaders'][0]['program']['early'] = 1
        with self.assertRaises(ValueError):
            ubo.compare_slots(before, after)


if __name__ == '__main__':
    unittest.main(verbosity=2)
