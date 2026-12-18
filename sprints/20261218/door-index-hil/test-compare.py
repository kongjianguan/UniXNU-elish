from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

from compare import HOT, indexed, programs, recurring, retirement


COST = runpy.run_path(str(Path(__file__).with_name('profile-cost.py')))


class CostTests(unittest.TestCase):
    def test_retained_counters(self):
        rows = [dict(ticks=number * 100, detail=f'detail {name} commits={number} refused=0')
                for number in (1, 2, 3) for name in ('repeat', 'setZero', 'graphics', 'vkHeap', 'pushStorage', 'pages')]
        self.assertEqual(COST['counts'](rows)['commits'], 2)
        for bad in (rows[:-1], rows[:6] + rows[:6] + rows[12:], rows[:6] + rows[12:] + rows[6:12],
                    rows[:-1] + [dict(rows[-1], ticks=3000000)]):
            with self.assertRaises(ValueError):
                COST['counts'](bad)

    def test_ambiguous_members_are_not_unique(self):
        code = bytes(range(144))
        table = {name: {0: [name]} for name in ('one', 'two')}
        functions = dict(run={len(code): [(128, 3, code)]})
        resolve = COST['resolve']
        with patch.dict(resolve.__globals__, symbols=lambda _: table, objects=lambda _: [('one', code), ('two', code)]), \
                patch.dict(COST['PC'], text_section=lambda data: (data, set())):
            self.assertEqual(len(resolve(b'', functions, 2)['run'][128]), 2)

    def test_archive_truncation(self):
        for data in (b'', b'!<arch>\nshort', b'!<arch>\n' + b' ' * 48 + b'        12`\ntruncated'):
            with self.assertRaises(ValueError):
                list(COST['objects'](data))


class IndexTests(unittest.TestCase):
    def counters(self):
        events = []
        for index in range(1, 4):
            events.append(dict(ticks=index * 1920, detail=f'detail offset moves={index}'))
            events.append(dict(ticks=index * 1920 + 1, detail=f'detail indexed compact={index * 4} fallback={index}'))
        return events

    def test_coverage(self):
        lines = '\n'.join(f'[elish-game-frame] pid=3 seq={number} us={number * 100} schedule=1 gpu=1 draws=1 flags=7'
                          for number in range(1, 5))
        events = self.counters()
        data = indexed(events, lines, 3, True)
        self.assertEqual((data['frames'], data['compact'], data['fallback'], data['per_frame']), (2, 8, 2, 4))
        self.assertIsNone(indexed(events[::2], lines, 3, False))
        with self.assertRaises(ValueError):
            indexed(events, lines, 3, False)
        for bad in (events[1:], events[::-1], events[:3] + [dict(events[3], detail='detail indexed compact=3 fallback=2')] + events[4:]):
            with self.assertRaises(ValueError):
                indexed(bad, lines, 3, True)

    def probes(self, first=54):
        rows = ['detail sliceStatus claimed=4095 published=4095 emitted=4095']
        for slot in range(12):
            _, width, height, counts = HOT['TARGETS'][slot % 4]
            count = first if slot == 0 else counts[-1]
            rows.append(f'detail slicePass slot={slot} seq={slot} width={width} height={height} ns=70000')
            for draw in range(count):
                keys = f'slot={slot} seq={slot} draw={draw} hash=abcd'
                rows.append(f'detail slice {keys} count={count} flags=8 vertices=3 tiles=1 seen=1 peak=1000 ns=1000')
                rows.append(f'detail code {keys} early=0')
        return [dict(detail=text) for text in rows]

    def test_only_match_complete_slots(self):
        left, baseline, _ = programs(self.probes(55))
        right, modified, _ = programs(self.probes())
        matches = recurring(left, right, baseline, modified)
        self.assertEqual(matches[9]['slots'], [4, 8])
        self.assertEqual(matches[9]['top'][0]['control_us'], 55)
        modified[4][0] = (8, 4, 1000)
        self.assertFalse(recurring(left, right, baseline, modified)[9]['top'])
        modified[4][0] = (9, 3, 1000)
        self.assertNotIn(9, recurring(left, right, baseline, modified))

    def test_reject_bad_probes(self):
        rows = self.probes()
        for bad in (rows[:-1], rows + rows[-1:], self.probes(53), rows[1:]):
            with self.assertRaises(ValueError):
                programs(bad)
        for old, new in (('early=0', 'early=1'), ('hash=abcd', 'hash=1234'), ('seq=11', 'seq=12')):
            with self.assertRaises(ValueError):
                programs(rows[:-1] + [dict(detail=rows[-1]['detail'].replace(old, new))])

    def test_pending_is_not_retired(self):
        lines, events = [], []
        for index in range(2):
            gui = (f'[c3-gui] t={index * 3} clients=1 client_status=0 client_pid=1 client_type=0 scale=2 '
                   f'validation=0 accepted={index + 1} rejected=0 reason=0 transfer=0 copied=0 retired={index}')
            lines.extend([gui, f'[c3-boot] probe=1ms start=1ms open=1ms swap=1ms frame=1ms retires={index} '
                          'on=0 one=0 multi=0 stall=0 long=0 missed=0 max_us=0 mean_us=0'])
            events.append(dict(line=gui, host_ns=index + 10))
        raw = '\n'.join(lines)
        data = retirement(raw, events, 20)
        self.assertEqual((data['pending'], data['covered_next'], data['final_retired']), (2, 1, 1))
        for bad in (raw.replace('retires=1', 'retires=0'), raw.replace('t=3 ', 't=9 '), raw[:-1]):
            with self.assertRaises(ValueError):
                retirement(bad, events, 20)
        with self.assertRaises(ValueError):
            retirement(raw, events, 11)


if __name__ == '__main__':
    unittest.main()
