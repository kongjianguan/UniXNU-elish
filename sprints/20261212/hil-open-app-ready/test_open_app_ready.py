#!/usr/bin/env python3
"""Offline test for elish_launch.py — proves the rc=0 path is reachable.

No device needed: FakeDevice implements the same `.call(arguments, timeout=..)
-> bytes, raise RuntimeError on device ERR` contract as hotswap.Session, and
models the observed boot-timing race:

    not ready  -> open-app raises "SBSLaunchApplicationWithIdentifier rc=11"
    ready      -> open-app returns "opened via FBSSystemService(unlock): ..."

Run:  python3 test_open_app_ready.py         (or)  python3 -m unittest -v
"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import elish_launch as L  # noqa: E402


class FakeDevice:
    """A device stand-in with a launch-service readiness state machine."""

    def __init__(self, fail_first: int = 0, never_ready: bool = False,
                 game_running: bool = False, game_pid: int = 312,
                 permanent_error: str | None = None):
        self.fail_first = fail_first
        self.never_ready = never_ready
        self.game_running = game_running
        self.game_pid = game_pid
        self.permanent_error = permanent_error
        self.open_calls = 0
        self.killed: list[str] = []

    def call(self, arguments, timeout=60.0):
        command = arguments[0]
        if command == "ps":
            lines = ["1 /sbin/launchd",
                     "27 /System/Library/CoreServices/SpringBoard.app/SpringBoard"]
            if self.game_running:
                lines.append(f"{self.game_pid} /private/var/containers/Bundle/"
                             f"Application/BanGDream.app/BanGDream")
            return ("\n".join(lines) + "\n").encode()
        if command == "open-app":
            self.open_calls += 1
            if self.permanent_error:
                raise RuntimeError(f"open-app: ERR: {self.permanent_error}")
            if self.never_ready or self.open_calls <= self.fail_first:
                raise RuntimeError(
                    "open-app: ERR: SBSLaunchApplicationWithIdentifier rc=11")
            self.game_running = True
            return b"opened via FBSSystemService(unlock): com.bilibili.star\n"
        if command == "kill":
            target = str(arguments[1])
            self.killed.append(target)
            if target in ("BanGDream", str(self.game_pid)):
                self.game_running = False
            return b"killed\n"
        return b""


class ElaunchTest(unittest.TestCase):
    def test_repro_rc11(self):
        """Regression: before the fix, a not-ready device yields rc=11."""
        dev = FakeDevice(fail_first=1)
        status, text = L.open_app_once(dev)
        self.assertEqual(status, "transient")
        self.assertIn("rc=11", text)

    def test_classify(self):
        self.assertEqual(L.classify("opened via LS: com.bilibili.star"), "ok")
        self.assertEqual(L.classify("opened com.bilibili.star"), "ok")   # mock device form
        self.assertEqual(L.classify("SBSLaunchApplicationWithIdentifier rc=0"), "ok")
        self.assertEqual(L.classify("SBSLaunchApplicationWithIdentifier rc=11"), "transient")
        self.assertEqual(L.classify("frontboard-timeout (springboard-not-ready)"), "transient")
        self.assertEqual(L.classify("fbs_err=app not found"), "permanent")

    def test_converges_when_ready(self):
        """The fix: retry until the launch service is up, then succeed."""
        dev = FakeDevice(fail_first=3)
        text = L.open_app_ready(dev, deadline=5.0, backoff=0.01, log=lambda *_: None)
        self.assertIn("opened via", text)
        self.assertTrue(dev.game_running)
        self.assertEqual(dev.open_calls, 4)          # 3 not-ready + 1 success

    def test_never_ready_times_out(self):
        """A device that never comes up must fail cleanly, not loop or false-succeed."""
        dev = FakeDevice(never_ready=True)
        with self.assertRaises(TimeoutError):
            L.open_app_ready(dev, deadline=0.3, backoff=0.02, log=lambda *_: None)
        self.assertFalse(dev.game_running)
        self.assertGreaterEqual(dev.open_calls, 1)

    def test_permanent_fails_fast(self):
        dev = FakeDevice(permanent_error="fbs_err=application not installed")
        with self.assertRaises(RuntimeError):
            L.open_app_ready(dev, deadline=5.0, backoff=0.01, log=lambda *_: None)
        self.assertEqual(dev.open_calls, 1)          # no pointless retries

    def test_restart_kills_by_process_name(self):
        """--restart app: must kill `BanGDream`, not the bundle id."""
        dev = FakeDevice(fail_first=0, game_running=True)
        text = L.restart_app(dev, log=lambda *_: None)
        self.assertIn("opened via", text)            # restart returns the launch text
        self.assertIn("BanGDream", dev.killed)       # killed by executable name
        self.assertNotIn("com.bilibili.star", dev.killed)
        self.assertTrue(dev.game_running)            # relaunched

    def test_springboard_pid_probe(self):
        dev = FakeDevice()
        self.assertEqual(L.springboard_pid(dev), 27)


if __name__ == "__main__":
    unittest.main(verbosity=2)

