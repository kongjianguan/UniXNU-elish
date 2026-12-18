import unittest

from compare import intervals, swap_cost


class TimelineTests(unittest.TestCase):
    window = dict(start_us=100, end_us=130000, compositor_delta=2)
    swaps = ('[c3-swap-us] n=7 submit=100 offer=300 done=400 begin=120 ready=240 mapped=250\n'
             '[c3-swap-us] n=8 submit=100100 offer=120300 done=120400 begin=100120 ready=120240 mapped=120250')
    shot = '[bd-capture] pitch=6400 scale=4 size=400x640 rgb=256000 error=0'
    frames = dict(n=42, seq=[1, 42])

    def samples(self):
        lines = []
        for seq in range(1, 43):
            lines.append(f'[elish-game-frame] pid=71 seq={seq} us={seq * 50000} schedule=116 gpu=29482 draws=196 flags=7')
            if seq % 2:
                lines.append(self.shot)
        return '\n'.join(lines)

    def test_split_previous_and_current_wait(self):
        costs = swap_cost(self.swaps, self.window)
        worst = costs['worst']
        self.assertEqual(worst['interval_us'], 120000)
        self.assertEqual(worst['fence_us'], 20120)
        self.assertEqual(worst['interval_us'], worst['submit_interval_us'] + worst['current_us'] - worst['previous_us'])
        self.assertEqual(costs['over_100ms']['long_submissions'], 1)

    def test_reject_incomplete_swaps(self):
        for text in (self.swaps.splitlines()[0], self.swaps.replace('n=8', 'n=9'), self.swaps[:-1],
                     self.swaps.replace('done=120400', 'done=130000'), self.swaps.replace('ready=240', 'ready=0')):
            with self.subTest(text=text), self.assertRaises(ValueError):
                swap_cost(text, self.window)

    def test_no_duplicate_nearby_intervals(self):
        data = intervals(self.samples(), 71, self.frames)
        self.assertEqual(data['near_capture'], dict(n=41, over_50ms=0, over_100ms=0))
        self.assertEqual(data['away_from_capture']['n'], 0)
        self.assertEqual(data['over_50ms'], dict(n=0))

    def test_reject_damaged_capture_and_pid_changes(self):
        for old, new in ((self.shot, ''), ('error=0', 'error=1'), ('pid=71', 'pid=72'), ('seq=9', 'seq=8'),
                         ('flags=7', 'flags=4'), ('draws=196', 'draws=0')):
            with self.subTest(old=old), self.assertRaises(ValueError):
                intervals(self.samples().replace(old, new, 1), 71, self.frames)


if __name__ == '__main__':
    unittest.main()
