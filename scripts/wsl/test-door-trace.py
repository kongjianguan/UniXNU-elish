from contextlib import nullcontext
import json
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock

import door_trace


sys.path.insert(0, str(door_trace.ROOT / 'scripts/elish-hil'))
import door_state
from device import read, save


class TraceTests(unittest.TestCase):
    def test_clock_boundaries(self):
        header = struct.pack('<HHI16sII16x', 0xBBB0, 48, 0, bytes(range(16)), 625, 12)
        record = struct.pack('<I28x', 0x207354)
        self.assertEqual(door_trace.boot_uuid(header + record + header + record), bytes(range(16)).hex().upper())
        for data in (b'', header[:-1], record, header + record[:-1], header + b'bad', header[:24] + bytes(24)):
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                door_trace.boot_uuid(data)

    def test_filter_and_process_binding(self):
        rows = [dict(pid=12, ticks=19, pc=17, public=['render seq=5', 'detail account=0', 'ignored']),
                dict(pid=12, ticks=15, pc=18, public=['detail host /var/path', 'sample ms=2 https://example.org'])]
        decoded = door_trace.graphics(map(json.dumps, rows), 12)
        self.assertEqual([item['detail'] for item in decoded], ['detail host [本机路径]', 'render seq=5'])
        with self.assertRaises(ValueError):
            door_trace.graphics(map(json.dumps, rows), 19)
        with self.assertRaises(ValueError):
            door_trace.graphics(map(json.dumps, rows[1:]), 12)

    def setUp(self):
        self.device = Mock(seconds=900, probe_deadline=time.monotonic() + 90)
        self.device.usb.problems = []
        self.device.usb.watchdog.is_set.return_value = False
        self.device.download.side_effect = nullcontext

    def test_time_and_watchdog_guards(self):
        self.device.probe_deadline = time.monotonic() + 42
        with self.assertRaises(ValueError):
            door_state.inventory(self.device)
        self.device.probe_deadline = time.monotonic() + 90
        self.device.usb.watchdog.is_set.return_value = True
        with self.assertRaises(ValueError):
            door_state.inventory(self.device)
        self.device.request.assert_not_called()

    def test_limit_and_strict_names(self):
        self.device.request.side_effect = ['../0000000000000001.timesync']
        with self.assertRaises(ValueError):
            door_state.inventory(self.device)
        self.device.request.side_effect = ['0000000000000001.timesync', 'size=20000001']
        with self.assertRaises(ValueError):
            door_state.inventory(self.device)
        self.device.request.side_effect = ['0000000000000001.timesync', 'size=16000000',
                                           '0000000000000001.tracev3', 'size=14000000']
        with self.assertRaises(ValueError):
            door_state.inventory(self.device)

    def test_short_read_and_truncation(self):
        for replies in ([b'x'], [b'abc', 'size=2']):
            self.device.request.side_effect = replies
            with self.assertRaises(ValueError):
                door_state.read_prefix(self.device, 'clock', 3)

    def test_snapshot_and_reconnect(self):
        self.device.request.side_effect = [b'x' * 65536] * 12 + [b'y', 'size=786450']
        data = door_state.read_prefix(self.device, 'clock', 786433)
        self.assertEqual(data, b'x' * 786432 + b'y')
        self.assertEqual(self.device.download.call_count, 2)

    def test_capture_only_after_completed_window(self):
        with tempfile.TemporaryDirectory(dir=door_trace.ROOT / '.local/win-draw-work') as folder:
            self.device.folder = door_trace.Path(folder)
            window = dict(window='yuanshen-door', pid=9, duration_s=300, watchdog_s=900, samples=[dict(pid=9)] * 21)
            save(self.device.folder / 'door-window.json', window)
            with self.assertRaises(ValueError):
                door_state.capture(self.device, 9, set(), lambda: [10])
            self.device.request.assert_not_called()
            self.device.request.side_effect = ['0000000000000001.timesync', 'size=1', '0000000000000002.tracev3',
                                               'size=1', '0000000000000003.tracev3', 'size=1', b'x', 'size=1',
                                               b'y', 'size=1', b'z', 'size=1', 'old.ips\nnew.ips']
            with self.assertRaisesRegex(ValueError, '崩溃报告'):
                door_state.capture(self.device, 9, {'old.ips'}, lambda: [9])
            root = self.device.folder / 'door-state'
            self.assertEqual(read(root / 'new-reports.json'), ['new.ips'])
            self.assertEqual(len(read(root / 'source.json')['files']), 3)


if __name__ == '__main__':
    unittest.main()
