from pathlib import Path
import runpy
import unittest

TOOLS = runpy.run_path(str(Path(__file__).resolve().parent.parent / 'door-pass/pass-cost.py'))


class SparseTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for index in range(3):
            details = [f'detail occlusion passes={10 * index}',
                       f'detail reuse checked={100 * index} buffers={3 * index} textures=0 samplers=0 states={4 * index}',
                       f'detail offset moves={2 * index}', f'detail sparse tables={10 * index} slots={200 * index}']
            self.rows.extend(dict(ticks=10 * index + part, detail=text) for part, text in enumerate(details))

    def parse(self, rows, mode='sparse'):
        return TOOLS['bindings'](rows, mode, dict(passes=20, snapshots=3))

    def test_partial_and_full(self):
        result = self.parse(self.rows)
        self.assertEqual((result['slots_per_table'], result['untouched']), (20, 2760))
        self.rows[7]['detail'] = 'detail sparse tables=10 slots=1580'
        self.rows[11]['detail'] = 'detail sparse tables=20 slots=3160'
        self.assertEqual(self.parse(self.rows)['untouched'], 0)

    def test_legacy_and_crossed_modes(self):
        control = [row for row in self.rows if not row['detail'].startswith('detail sparse ')]
        legacy = [row for row in control if not row['detail'].startswith('detail offset ')]
        self.assertEqual(self.parse(control, 'offset')['moves'], 4)
        self.assertEqual(self.parse(control, 'passpack')['checked'], 200)
        self.assertNotIn('slots', self.parse(legacy, 'reuse'))
        for rows, mode in [(legacy, 'offset'), (control, 'sparse'), (self.rows, 'offset')]:
            with self.assertRaises(ValueError):
                self.parse(rows, mode)

    def test_bad_samples(self):
        for rows in (self.rows[:-1], self.rows + self.rows[-1:], self.rows[::-1],
                     self.rows[:-1] + [dict(self.rows[-1], ticks=1_920_021)]):
            with self.assertRaises(ValueError):
                self.parse(rows)
        for tables, slots in [(20, 199), (17, 400), (20, 1781)]:
            last = dict(self.rows[-1], detail=f'detail sparse tables={tables} slots={slots}')
            with self.assertRaises(ValueError):
                self.parse(self.rows[:-1] + [last])

    def test_invalid_hits(self):
        self.rows[9]['detail'] = 'detail reuse checked=105 buffers=6 textures=0 samplers=0 states=8'
        with self.assertRaises(ValueError):
            self.parse(self.rows)

    def test_cell_counts(self):
        rows = self.rows.copy()
        for index in range(3):
            row = rows[index*4+3]
            rows[index*4+3] = dict(row, detail=row['detail'] + f' cell={9*index}')
        result = self.parse(rows, 'tablecell')
        self.assertEqual((result['cell'], result['heap_tables'], result['cell_pct']), (18, 2, 90))
        with self.assertRaises(ValueError):
            self.parse(rows)
        for invalid in (self.rows, rows[:-1]+self.rows[-1:]):
            with self.assertRaises(ValueError):
                self.parse(invalid, 'tablecell')

    def test_cell_drift(self):
        for counts in ((0, 0, 0), (0, 9, 8), (0, 4, 18), (0, 11, 21), (100, 110, 120)):
            rows = self.rows.copy()
            for index, count in enumerate(counts):
                row = rows[index*4+3]
                rows[index*4+3] = dict(row, detail=row['detail'] + f' cell={count}')
            with self.assertRaises(ValueError):
                self.parse(rows, 'tablecell')


if __name__ == '__main__':
    unittest.main(verbosity=2)
