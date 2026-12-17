from pathlib import Path
import runpy
import unittest

INDEX = runpy.run_path(str(Path(__file__).with_name('index-cost.py')))
WORKER = runpy.run_path(str(Path(__file__).with_name('worker-pc.py')))


class IndexTests(unittest.TestCase):
    def test_compact_counter(self):
        counts = INDEX['compact_counts']
        self.assertIsNone(counts([], False))
        with self.assertRaises(ValueError):
            counts([], True)
        events = [dict(ticks=index, detail=f'detail indexed compact={index * 3} fallback={index}')
                  for index in range(3)]
        self.assertEqual(counts(events, True)['compact_pct'], 75)
        for last in [dict(events[2], ticks=1), dict(events[2], detail='detail indexed compact=0 fallback=2'),
                     dict(events[2], detail='detail indexed compact=6')]:
            with self.assertRaises(ValueError):
                counts(events[:2] + [last], False)

    def test_intervals(self):
        rows = [dict(time=index * 8, end=index * 8 + 1, sample=dict(num=125, den=3),
                     method={3: dict(calls=index * 5, ticks=120 * index * index)}) for index in range(3)]
        self.assertEqual(INDEX['intervals'](rows),
                         dict(calls=10, intervals=2, min_us=1, median_us=2, max_us=3))
        rows[1]['end'] = rows[2]['time']
        with self.assertRaises(ValueError):
            INDEX['intervals'](rows)

    def test_pc_not_link_register(self):
        events = [dict(detail='detail worker start=2 end=10 samples=3 idle=2045 unavailable=0 rows=2'),
                  dict(detail='detail workerPC part=0 m100/m110 v108/m112'),
                  dict(detail='detail workerPC part=1 k.madvise/m222')]
        _, modules, pcs = WORKER['worker'](events, 1, 11)
        self.assertEqual(modules, {'m': 1, 'v': 1, 'k.madvise': 1})
        self.assertEqual(pcs, [0x100])
        for incomplete in (events[:-1], events[::-1]):
            with self.assertRaises(ValueError):
                WORKER['worker'](incomplete, 1, 11)
        with self.assertRaises(ValueError):
            WORKER['worker'](events, 3, 11)

    def test_instruction_matching(self):
        code = bytes(range(144))
        text = b'head' + b'link' + code[4:]
        self.assertEqual(WORKER['match'](code, text, 4, {4}), 35)
        self.assertEqual(WORKER['match'](code, text, 4, set()), 0)
        self.assertEqual(WORKER['match'](code, text[:-1] + b'!', 4, {4}), 0)
        self.assertEqual(WORKER['match'](code[:128], text, 4, {4}), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
