from pathlib import Path
import runpy
import unittest

TOOLS = runpy.run_path(str(Path(__file__).with_name('pass-cost.py')))
BINARY = runpy.run_path(str(Path(__file__).with_name('pass-binary.py')))


class PassTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        for index in range(3):
            self.events.extend([dict(ticks=index * 10, detail=f'detail occlusion passes={10 * index} buffers=0'),
                                dict(ticks=index * 10 + 1, detail=f'detail passPack packed={8 * index} fallback={2 * index}')])

    def test_coverage(self):
        counters = TOOLS['snapshots'](self.events, True)
        self.assertEqual((counters['passes'], counters['packed'], counters['packed_pct']), (20, 16, 80))
        self.assertNotIn('packed', TOOLS['snapshots'](self.events[::2], False))
        with self.assertRaises(ValueError):
            TOOLS['snapshots'](self.events, False)

    def test_reject_drift_and_missing(self):
        last = self.events[-1]
        middle = dict(self.events[3], detail='detail passPack packed=4 fallback=2')
        for events in (self.events[:-1], self.events[::2], self.events[::-1], self.events + [last],
                       self.events[:3] + [middle] + self.events[4:],
                       self.events[:-1] + [dict(last, ticks=2_000_021)],
                       self.events[:-1] + [dict(last, detail='detail passPack packed=1 fallback=19')],
                       self.events[:-1] + [dict(last, detail='detail passPack packed=19 fallback=5')]):
            with self.assertRaises(ValueError):
                TOOLS['snapshots'](events, True)

    def test_no_hits(self):
        for number in range(3):
            self.events[number * 2 + 1]['detail'] = f'detail passPack packed=0 fallback={number * 10}'
        with self.assertRaises(ValueError):
            TOOLS['snapshots'](self.events, True)

    def test_emplace_identity(self):
        direct = [dict(row, detail=row['detail'] + ' inplace=1') if 'passPack' in row['detail'] else row
                  for row in self.events]
        result = TOOLS['snapshots'](direct, True, True)
        self.assertTrue(result['inplace'])
        self.assertEqual(result['packed_pct'], 80)
        for rows, inplace in ((self.events, True), (direct, False), (direct[:-1] + self.events[-1:], True)):
            with self.assertRaises(ValueError):
                TOOLS['snapshots'](rows, True, inplace)

    def test_direct_calls(self):
        data = bytes.fromhex('02000094 01000014 feffff97 c0035fd6')
        self.assertEqual(BINARY['calls'](data, 0, len(data)), {0: 8, 8: 0})

    def test_attachment_limits(self):
        layouts = [[8], [0, 8, 9], [0, 1, 8], [7], [0, 2]]
        steps = [dict(index=index, attachments=[dict(slot=slot) for slot in slots])
                 for index, slots in enumerate(layouts, 1)]
        result = TOOLS['attachment_limits'](steps)
        self.assertEqual(result['forced_fallback'], [3, 4, 5])
        self.assertEqual(result['max_eligible'], 2)
        steps[0]['attachments'][0]['slot'] = 10
        with self.assertRaises(ValueError):
            TOOLS['attachment_limits'](steps)

    def test_return_address_is_not_current_pc(self):
        events = [dict(detail='detail worker start=4 end=9 samples=4 idle=2044 unavailable=0 rows=1'),
                  dict(detail='detail workerPC part=0 k.madvise/a k.madvise/m234 m100/k.madvise k.madvise/a')]
        result = TOOLS['advice'](events, 1, 10)
        self.assertEqual(result, dict(samples=4, madvise=3, returns={'a': 2, 'm': 1}))


if __name__ == '__main__':
    unittest.main(verbosity=2)
