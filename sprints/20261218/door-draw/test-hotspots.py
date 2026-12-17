from copy import deepcopy
from pathlib import Path
import runpy
import unittest

import hotspots

PAIR = runpy.run_path(str(Path(__file__).with_name('local-pair.py')))


class DrawTests(unittest.TestCase):
    def test_whole_frame_exclusion(self):
        frames = [[dict(seq=base + index, begin=base + index * 110, end=base + index * 110 + 100, mode=0)
                   for index in range(26)] for base in (1, 101, 201)]
        meters = {index: {'binUs': 10} for index in (104, 109, 113)}
        result = hotspots.gpu_budget(frames, meters, {2, 226})
        self.assertEqual((result['clean'], result['complete']), (1, 3))
        self.assertEqual(result['medians']['span_us'], 2850)
        self.assertEqual(result['medians']['rest_us'], 2550)
        self.assertEqual(result['medians']['after_bin_us'], 270)
        with self.assertRaises(ValueError):
            hotspots.gpu_budget(frames, meters, {2, 101, 226})
        meters[109]['binUs'] = 101
        with self.assertRaises(ValueError):
            hotspots.gpu_budget(frames, meters, {2, 226})

    def test_repeated_hash_distinct_state(self):
        slices = []
        for slot in range(12):
            _, width, height, counts = hotspots.TARGETS[slot % 4]
            shaders = [dict(hash='one', flags=state, us=cost, vertices=3, draws=[state], fs=4, regs=1,
                            tex=0, sy=0, ss=0, program=dict(early=0, preamble=1, nops=2, group=64, waves=8))
                       for state, cost in enumerate((30, 10))]
            slices.append(dict(slot=slot, count=counts[0], step=None, us=40, shaders=shaders,
                               capture=dict(width=width, height=height, ns=50000)))
        result = hotspots.draw_groups(slices)
        self.assertEqual(result[9]['slots'], [0, 4, 8])
        self.assertEqual([row['share_pct'] for row in result[9]['recurring']], [75, 25])
        changed = deepcopy(result)
        changed[9]['recurring'][0].update(shader='new', preamble=0)
        changed[9]['recurring'][1]['vertices'][2] += 1
        matched = hotspots.match_programs(result, changed)[9]
        self.assertEqual(matched['unmatched_control'], [['one', 1]])
        self.assertEqual(matched['matched'][0]['delta']['preamble'], -1)
        slices[8]['shaders'][0]['program']['early'] = 1
        with self.assertRaises(ValueError):
            hotspots.draw_groups(slices)
        with self.assertRaises(ValueError):
            hotspots.draw_groups(slices[:4])

    def test_pair_rejects_hidden_delta(self):
        control = dict(rust='rust', compiler='clang', driver='turnip', reference={}, inputs={'base': 1},
                       patches={'base': 1}, sources={'NativeBridgeMetalFrontend.mm': 1, 'other': 2},
                       files={'NativeAdrenoMetal': 1, 'gpu-build.json': 1, '_CodeSignature/CodeResources': 1})
        experiment = deepcopy(control)
        for key in ('inputs', 'patches'):
            experiment[key][PAIR['EXPERIMENT']] = 2
        experiment['sources']['NativeBridgeMetalFrontend.mm'] = 2
        experiment['files'] = dict.fromkeys(control['files'], 2)
        PAIR['compare'](control, experiment)
        for section, key in [('inputs', 'base'), ('patches', 'extra'), ('sources', 'other'), ('files', 'extra')]:
            changed = deepcopy(experiment)
            changed[section][key] = 3
            with self.subTest(section=section), self.assertRaises(ValueError):
                PAIR['compare'](control, changed)


if __name__ == '__main__':
    unittest.main()
