from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import errno
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SPRINT = "sprints/20261208/hil-run45-metrics"
ARCHIVE = "ee09ea8ca53fee84c8ae0944ab54f69999084520"
ATTEMPT = "5982f80d81e440839219465bdf7d8603"
BOOT = datetime.fromisoformat("2026-12-08T19:33:21.283+08:00")
POINTS = [500, 800, 500, 300]


def load_driver():
    spec = spec_from_file_location("run45_driver", ROOT / SPRINT / "build/run45_hil_driver.py")
    driver = module_from_spec(spec)
    spec.loader.exec_module(driver)
    return driver


class OfflineClock:
    def __init__(self, elapsed):
        self.monotonic_value = 10_000.0
        self.wall_value = BOOT + timedelta(seconds=elapsed)

    def monotonic(self):
        return self.monotonic_value

    def now(self, zone):
        return self.wall_value.astimezone(zone)

    def sleep(self, seconds):
        self.monotonic_value += seconds
        self.wall_value += timedelta(seconds=seconds)


class OfflineDebug:
    def __init__(self, clock, drop_once=(), *, expire_on_drop=False, timed=False,
                 fault_after=0, reply_delay=None):
        self.clock = clock
        self.drop_once = list(drop_once)
        self.expire_on_drop = expire_on_drop
        self.timed = timed
        self.fault_after = BOOT + timedelta(seconds=fault_after)
        self.reply_delay = reply_delay or {}
        self.calls = []
        self.call_times = []
        self.acks = []
        self.connections = []
        self.closed_at = []
        self.refuse_until = 0

    def EncryptedTcpClient(self, _address, _token):
        return OfflineConnection(self)


class OfflineConnection:
    def __init__(self, debug):
        self.debug = debug
        self.closed = False

    def connect(self, deadline):
        now = self.debug.clock.monotonic()
        self.debug.connections.append((now, deadline))
        assert now < deadline
        if now < self.debug.refuse_until:
            raise ConnectionRefusedError(errno.ECONNREFUSED, "offline daemon restart")

    def responses(self, sequence, args, *, deadline):
        assert not self.closed
        now = self.debug.clock.monotonic()
        assert now < deadline
        command = args[0]
        self.debug.calls.append((sequence, tuple(args), deadline))
        self.debug.call_times.append(now)
        fault_active = self.debug.clock.now(timezone.utc) >= self.debug.fault_after
        if fault_active and self.debug.drop_once and self.debug.drop_once[0] == command:
            self.debug.drop_once.pop(0)
            self.debug.refuse_until = now + 2
            yield b"DATA", b"incomplete"
            if self.debug.expire_on_drop:
                self.debug.clock.sleep(deadline - now)
            raise ConnectionResetError(errno.ECONNRESET, "offline daemon lost the reply")
        if self.debug.timed:
            delay = {"tap": 0.08, "window-start": 0.03, "window-end": 0.03}.get(command, 0)
            if command == "swipe":
                delay = int(args[-1]) / 1000 + 0.016
            if fault_active:
                delay = self.debug.reply_delay.get(command, delay)
            if now + delay >= deadline:
                self.debug.clock.sleep(deadline - now)
                raise TimeoutError("offline command exceeded its transport deadline")
            self.debug.clock.sleep(delay)
        self.debug.acks.append((sequence, self.debug.clock.monotonic()))
        yield b"OK", b"pong pid=58 uptime_ms=515905" if command == "ping" else b"ack"

    def close(self):
        self.closed = True
        self.debug.closed_at.append(self.debug.clock.monotonic())


def invoke_main(state_root, elapsed, *, drop_once=(), attempt=ATTEMPT,
                continuous=False, runner_seconds=None, fault_after=0, reply_delay=None):
    driver = load_driver()
    clock = OfflineClock(elapsed)
    debug = OfflineDebug(clock, drop_once, timed=continuous,
                         fault_after=fault_after, reply_delay=reply_delay)
    if runner_seconds is None:
        runner_seconds = 900 if continuous else 600
    argv = ["--tcp", "offline:4822", "--token-file", str(state_root / "unused"),
            "--run-name", "run45-metrics-v6", "--attempt-id", attempt,
            "--portrait-open", "400", "500", "--portrait-swipe", *map(str, POINTS)]
    if continuous:
        argv.append("--continuous-600")
    else:
        argv.extend(["--landscape-swipe", *map(str, POINTS), "--keep-awake", "100", "100"])
    driver.ROOT = state_root
    driver.time = clock
    driver.datetime = SimpleNamespace(now=clock.now, fromisoformat=datetime.fromisoformat)
    saved_sys = driver.sys
    driver.sys = SimpleNamespace(stdin=SimpleNamespace(isatty=lambda: not continuous))
    driver.load_client = lambda: debug
    driver.confirm_landscape = lambda *_: None
    image = rf"C:\hil-staging\run45-metrics-v6\{ATTEMPT}\candidate.img"
    meta_path = rf"C:\hil-runs\run45-metrics-v6\{ATTEMPT}\run-meta.txt"

    def read_windows(command):
        if command == r"Get-Content -LiteralPath 'C:\hil-runs\hil.lock' -Raw":
            return f"pid=138048 image={image} start={BOOT.isoformat()}"
        if command == f"Test-Path -LiteralPath '{meta_path}'":
            return str(clock.now(timezone.utc) >= BOOT + timedelta(seconds=runner_seconds))
        if command == f"Get-Content -LiteralPath '{meta_path}'":
            return f"serial=551038f4\nfastboot_back=True\nimage={image}\nelapsed_sec={runner_seconds}\n"
        raise AssertionError(f"unexpected Windows request: {command}")

    driver.win_ps_text = read_windows
    stdout = StringIO()
    original_argv = saved_sys.argv
    with redirect_stdout(stdout):
        try:
            saved_sys.argv = [str(ROOT / SPRINT / "build/run45_hil_driver.py"), *argv]
            driver.main()
        except (RuntimeError, driver.CommandLost, driver.DeadlineReached, FileExistsError, ValueError) as error:
            return debug, stdout.getvalue(), type(error).__name__
        finally:
            saved_sys.argv = original_argv
    return debug, stdout.getvalue(), None


def check_restart(state_root, first_deadline):
    result = subprocess.check_output(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--restart-probe", str(state_root)],
        cwd=ROOT, text=True,
    )
    report = json.loads(result)
    assert report == {"error": "FileExistsError", "commands": ["ping"], "deadline": first_deadline - 35}


def check_driver_entry(state_root):
    first, output, error = invoke_main(state_root / "normal", 104, drop_once=("ping",))
    assert error is None, (output, error)
    assert "fastboot_back=True" in output
    assert [call[1][0] for call in first.calls[:3]] == ["ping", "ping", "swipe"]
    assert first.calls[0][2] == first.calls[1][2] == 10_481.0
    assert first.connections[:4] == [
        (10_000.0, 10_010.0), (10_000.0, 10_010.0), (10_001.0, 10_011.0), (10_002.0, 10_012.0),
    ]
    default_windows = ("portrait-scroll", "landscape-scroll")
    markers = [(index, *call[1]) for index, call in enumerate(first.calls)
               if call[1][0] in ("window-start", "window-end")]
    assert [marker[1:] for marker in markers] == [
        (command, name) for name in default_windows for command in ("window-start", "window-end")
    ]
    acks = dict(first.acks)
    durations = [
        first.call_times[end] - acks[first.calls[start][0]]
        for (start, _, _), (end, _, _) in zip(markers[::2], markers[1::2])
    ]
    assert durations == [60, 60]
    print(json.dumps({"mode": "default", "windows": dict(zip(default_windows, durations))}, sort_keys=True))

    check_restart(state_root / "normal", first.calls[0][2])
    late, _, error = invoke_main(state_root / "late", 151)
    assert not late.calls and error == "DeadlineReached"
    wrong, _, error = invoke_main(state_root / "wrong", 104, attempt="0" * 32)
    assert not wrong.calls and not wrong.connections and error == "ValueError"

    lost, output, error = invoke_main(state_root / "lost", 104, drop_once=("window-start", "window-end"))
    assert error == "CommandLost" and "fastboot_back" not in output
    assert [c[1][0] for c in lost.calls[-2:]] == ["window-start", "window-end"]
    assert len([c for c in lost.calls if c[1][0] == "window-start"]) == 1
    assert len([c for c in lost.calls if c[1][0] == "window-end"]) == 1
    check_restart(state_root / "lost", lost.calls[0][2])


def check_continuous_entry(state_root):
    name = "portrait-scroll-600"
    full_elapsed = 186.5
    full, output, error = invoke_main(
        state_root / "continuous", full_elapsed, continuous=True,
        reply_delay={"window-start": 9.99, "window-end": 14.99},
    )
    assert error is None, (output, error)
    assert "continuous_scroll_seconds=600 " in output
    assert "fastboot_back=True" in output
    commands = [call[1] for call in full.calls]
    assert commands.count(("window-start", name)) == commands.count(("window-end", name)) == 1
    assert commands[2][0] == "tap" and commands[-1] == ("window-end", name)
    start = commands.index(("window-start", name))
    end = commands.index(("window-end", name))
    acks = dict(full.acks)
    start_ack = acks[full.calls[start][0]]
    end_ack = acks[full.calls[end][0]]
    origin = 10_000 - full_elapsed
    assert origin + 199.9 < start_ack <= full.calls[start][2] <= origin + 200
    assert full.call_times[end] - start_ack >= 600
    assert origin + 814.9 < end_ack <= full.calls[end][2] <= origin + 815
    assert len(full.closed_at) == 1
    assert end_ack + 10 <= full.closed_at[0] <= origin + 825 <= origin + 900 - 75
    assert all(command[0] == "swipe" for command in commands[start + 1:end])
    event_times = [start_ack, *full.call_times[start + 1:end], full.call_times[end]]
    longest_gap = max(right - left for left, right in zip(event_times, event_times[1:]))
    assert longest_gap < 0.7 and end - start - 1 > 1000

    cases = [
        ("late", 188, {}, "DeadlineReached"),
        ("start-timeout", 180, {"reply_delay": {"window-start": 10.01}}, "CommandLost"),
        ("disconnected", 180, {"drop_once": ("swipe",), "fault_after": 450}, "CommandLost"),
        ("stalled", 180, {"reply_delay": {"swipe": 1.2}, "fault_after": 450}, "CommandLost"),
        ("end-timeout", 180, {"reply_delay": {"window-end": 15.01}}, "CommandLost"),
        ("short-watchdog", 180, {"runner_seconds": 850}, "RuntimeError"),
    ]
    failures = {}
    for case, elapsed, options, expected in cases:
        debug, output, error = invoke_main(state_root / case, elapsed, continuous=True, **options)
        assert error == expected and "continuous_scroll_seconds=" not in output, (case, output, error)
        commands = [call[1] for call in debug.calls]
        if case == "late":
            assert not commands and not debug.connections
        else:
            assert commands.count(("window-start", name)) == commands.count(("window-end", name)) == 1
            assert commands[-1] == ("window-end", name)
        if case in ("disconnected", "stalled"):
            last_swipe, close = debug.calls[-2:]
            assert last_swipe[1][0] == "swipe" and last_swipe[0] not in dict(debug.acks)
            assert dict(debug.acks)[close[0]] - 10_000 + elapsed < 600
        failures[case] = error
    print(json.dumps({
        "mode": "--continuous-600",
        "clock": "offline watchdog-relative",
        "start_ack_seconds": round(start_ack - origin, 3),
        "active_seconds": round(full.call_times[end] - start_ack, 3),
        "end_ack_seconds": round(end_ack - origin, 3),
        "debug_closed_seconds": round(full.closed_at[0] - origin, 3),
        "max_swipe_gap_seconds": round(longest_gap, 3),
        "acknowledged_swipes": end - start - 1,
        "rejections": failures,
    }, sort_keys=True))


def check_transport_and_window():
    driver = load_driver()
    clock = OfflineClock(104)
    driver.time = clock
    debug = OfflineDebug(clock, ("ping", "screenshot", "klog"))
    session = driver.DebugSession(debug, "offline", None)
    with redirect_stdout(StringIO()):
        for command in ("ping", "screenshot", "klog"):
            deadline = clock.monotonic() + 5
            response = session.call(command, deadline=deadline)
            assert b"incomplete" not in response
            assert [c[2] for c in debug.calls[-2:]] == [deadline, deadline]
    assert [c[1][0] for c in debug.calls] == ["ping", "ping", "screenshot", "screenshot", "klog", "klog"]

    expired = OfflineDebug(clock, ("ping",), expire_on_drop=True)
    session = driver.DebugSession(expired, "offline", None)
    try:
        with redirect_stdout(StringIO()):
            session.call("ping", deadline=clock.monotonic() + 1)
    except driver.DeadlineReached:
        assert len(expired.calls) == len(expired.connections) == 1
    else:
        raise AssertionError("expired read was retried")

    interrupted = OfflineDebug(clock, ("swipe",))
    session = driver.DebugSession(interrupted, "offline", None)
    start = clock.monotonic()
    output = StringIO()
    try:
        with redirect_stdout(output):
            driver.scroll_window(session, "portrait-scroll", POINTS, start + 80)
    except driver.CommandLost:
        assert [c[1][0] for c in interrupted.calls] == ["window-start", "swipe", "window-end"]
        assert [c[2] - start for c in interrupted.calls] == [10, 60, 10]
        assert "window-end portrait-scroll swipes=" not in output.getvalue()
    else:
        raise AssertionError("an unacknowledged swipe was counted as completed scrolling")


def main():
    (ROOT / ".local").mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="r45-driver-e2e-", dir=ROOT / ".local") as scratch:
        check_driver_entry(Path(scratch))
        check_continuous_entry(Path(scratch))
    check_transport_and_window()
    acceptance = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/replay-r45-driver.py")],
        cwd=ROOT, check=False, capture_output=True, text=True,
    )
    assert acceptance.returncode == 1, acceptance.stderr
    report = json.loads(acceptance.stdout)
    assert not report["v6"]["continuous_600_seconds"]
    assert report["archive_commit"] == ARCHIVE
    print("PASS: actual driver uses the same Windows lock origin across restart and does not repeat gestures")
    print("PASS: actual driver retries reads within the deadline and stops on unknown action receipts")
    print("PASS: an interrupted window fails and the historical archive is rejected for 600 s continuity")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--restart-probe"]:
        debug, _, error = invoke_main(Path(sys.argv[2]), 139)
        print(json.dumps({"error": error, "commands": [c[1][0] for c in debug.calls],
                          "deadline": debug.calls[0][2]}))
    else:
        main()
