import argparse
import configparser
from datetime import datetime, time, timedelta
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = "ee09ea8ca53fee84c8ae0944ab54f69999084520"
ARCHIVED_PARSER = "1f48564387651ef901c46ec5fd01c024108404d7:scripts/elish-run-metrics.py"
EVIDENCE = ROOT / "sprints/20261208/hil-run45-metrics/evidence/r45-replay"
WATCHDOG_SECONDS = 600
CONTINUOUS_US = 600_000_000
WINDOW_SECONDS = 60
CLOSE_RESERVE_SECONDS = 10
QUIESCENT_SECONDS = 10
SAFETY_SECONDS = 5
READ_ONLY = frozenset({"ping", "screenshot", "klog"})
HISTORICAL_BUDGETS = (
    "--budget", "first_frame_ms=60000", "--budget", "gpu_faults=0",
    "--budget", "no_frames=0", "--budget", "long_gaps=0", "--budget", "longest_ms=50",
)


class Archive:
    def __init__(self, subdir):
        self.directory = EVIDENCE / subdir
        self.hashes = {}

    def read(self, filename):
        data = (self.directory / filename).read_bytes()
        self.hashes[filename] = hashlib.sha256(data).hexdigest()
        return data.decode()


def measure(serial, *options):
    parser = subprocess.check_output(["git", "show", ARCHIVED_PARSER], cwd=ROOT, text=True)
    result = subprocess.run(
        [sys.executable, "-B", "-c", parser, "-", *options],
        cwd=ROOT, input=serial, capture_output=True, text=True, timeout=15,
    )
    return result.returncode, json.loads(result.stdout)


def budget_from_run_start(elapsed):
    if elapsed < 0:
        raise ValueError("event predates the watchdog start")
    return WATCHDOG_SECONDS - elapsed


def recovery(command, at, active_until, close_by):
    if command in READ_ONLY and at < active_until:
        return "retry_read"
    if command == "window-end" and at < close_by:
        return "reconcile_close"
    return "stop"


def timestamped_elapsed(stamp, origin):
    moment = datetime.combine(origin.date(), time.fromisoformat(stamp), origin.tzinfo)
    return (moment - origin).total_seconds()


def one_line(text, pattern):
    matches = re.findall(pattern, text, re.MULTILINE)
    if len(matches) != 1:
        raise ValueError(f"expected one archived record for {pattern}, found {len(matches)}")
    return matches[0]


def control_run(archive):
    serial = archive.read("serial-excerpt.txt")
    pids = sorted({int(pid) for pid in re.findall(r"\[elish-debug\] open pid=(\d+) rc=0", serial)})
    return {
        "daemon_pids": pids,
        "window_markers": serial.count("[c3-window]"),
        "source_sha256": archive.hashes,
    }


def replay(archive, recovered):
    driver = archive.read("driver.log")
    host = archive.read("win-hil.log")
    meta = configparser.ConfigParser(interpolation=None)
    meta.read_string("[watchdog]\n" + archive.read("run-meta.txt"))
    watchdog = meta["watchdog"]
    archived_metrics = json.loads(archive.read("run-metrics-v4.json"))
    archived_status = int(archive.read("run-metrics-v4.status").splitlines()[0].removeprefix("exit_code="))
    serial = archive.read("serial-excerpt.txt")
    metrics_status, metrics = measure(serial, *HISTORICAL_BUDGETS)
    metrics_match = metrics_status == archived_status and all(
        metrics[field] == archived_metrics[field]
        for field in ("windows", "errors", "budget_violations")
    )
    started_at, image = one_line(host, r"^\[([^]]+)\] Temporary fastboot boot: (.+)$")
    origin = datetime.fromisoformat(started_at)
    attempt_id = one_line(driver, r"^\[\+\d+\.\ds\] Discovered attempt_id=([0-9a-f]+)$")
    if (watchdog["serial"] != "551038f4" or image != watchdog["image"]
            or attempt_id != image.split("\\")[-2]
            or watchdog.getint("elapsed_sec") != WATCHDOG_SECONDS or not watchdog.getboolean("fastboot_back")):
        raise ValueError("watchdog receipt does not match the archived driver attempt")

    starts = re.findall(r"^\[([0-9:]+)\] window-start ([\w-]+)$", driver, re.MULTILINE)
    stamp, name = starts[-1]
    opened = timestamped_elapsed(stamp, origin)
    active_until = min(
        opened + WINDOW_SECONDS,
        WATCHDOG_SECONDS - QUIESCENT_SECONDS - SAFETY_SECONDS - CLOSE_RESERVE_SECONDS,
    )
    close_by = active_until + CLOSE_RESERVE_SECONDS
    old_uptime_ms = int(one_line(driver, r"^Kernel uptime_ms=(\d+); estimated watchdog_at in .+$"))
    if "TCP connection closed prematurely" not in driver or "Connection refused" not in driver:
        raise ValueError("archived driver loss and failed reconnect are required")

    after_reconnect = None
    close_confirmed = False
    if recovered:
        finish = archive.read("finish_v6.log")
        close_pattern = r"^window-end: window-end ([\w-]+)$"
        closed_name = one_line(finish, close_pattern)
        before_close = re.split(close_pattern, finish, maxsplit=1, flags=re.MULTILINE)[0]
        reconnect_stamp = one_line(
            before_close, r"^\[([0-9:]+)\] reconnect 1 after TCP connection closed prematurely$",
        )
        reconnect_at = timestamped_elapsed(reconnect_stamp, origin)
        close_confirmed = closed_name == name and any(
            window["name"] == name for window in metrics["windows"]
        ) and not metrics["errors"]
        after_reconnect = {
            "elapsed": round(reconnect_at, 3),
            "run_remaining": round(budget_from_run_start(reconnect_at), 3),
            "retry_inside_window": recovery("ping", reconnect_at, active_until, close_by),
            "close_inside_reserve": recovery("window-end", reconnect_at, active_until, close_by),
        }

    longest_marker_us = max(
        (window["end_us"] - window["start_us"] for window in metrics["windows"]),
        default=0,
    )
    blockers = []
    if not close_confirmed:
        blockers.append("missing confirmed close of the interrupted window")
    if after_reconnect and after_reconnect["retry_inside_window"] == "stop":
        blockers.append("observed reconnect was past the scrolling window deadline")
    if longest_marker_us < CONTINUOUS_US:
        blockers.append("no single window spans 600 seconds")
    blockers.append("archive lacks continuous fixed-scroll activity evidence")
    if metrics_status:
        blockers.append("archived metrics did not pass")

    return {
        "attempt_id": attempt_id,
        "watchdog_elapsed": watchdog.getint("elapsed_sec"),
        "elapsed_at_window_open": round(opened, 3),
        "run_remaining_at_open": round(budget_from_run_start(opened), 3),
        "old_run_remaining_at_ping": round(WATCHDOG_SECONDS - old_uptime_ms / 1000, 3),
        "window_name": name,
        "recovery_policy_at_open": {
            command: recovery(command, opened, active_until, close_by)
            for command in ("ping", "swipe", "window-start", "window-end")
        },
        "close_policy_at_active_deadline": recovery("window-end", active_until, active_until, close_by),
        "read_policy_at_active_deadline": recovery("ping", active_until, active_until, close_by),
        "close_policy_at_close_deadline": recovery("window-end", close_by, active_until, close_by),
        "after_reconnect": after_reconnect,
        "close_confirmed_in_archive": close_confirmed,
        "longest_marker_us": longest_marker_us,
        "windows": metrics["windows"],
        "metrics_exit": metrics_status,
        "metrics_errors": metrics["errors"],
        "matches_archived_metrics": metrics_match,
        "budget_violations": metrics["budget_violations"],
        "continuous_600_seconds": not blockers,
        "blockers": blockers,
        "source_sha256": archive.hashes,
    }


def verify_window_budgets(serial, windows):
    bounds = (("522319.969", "582333.856"), ("585454.417", "692277.404"))
    expected = [("portrait-scroll-1", 638, 6, 1650816), ("portrait-scroll-2", 1987, 71, 2050337)]
    if [(w["name"], w["retires"], w["long_gaps"], w["longest_us"]) for w in windows] != expected:
        return False
    for (start, end), (name, _, gaps, peak) in zip(bounds, expected):
        for metric, value in (("long_gaps", gaps), ("longest_us", peak)):
            for limit, expected_exit in ((value, 0), (value - 1, 1)):
                status, report = measure(
                    serial, "--start-ms", start, "--end-ms", end, "--budget", f"{metric}={limit}",
                )
                if (status != expected_exit or report["errors"]
                        or [w["name"] for w in report["windows"]] != [name]
                        or len(report["budget_violations"]) != expected_exit):
                    return False
    status, report = measure(serial, "--start-ms", bounds[0][0], "--end-ms", bounds[1][1])
    return status == 2 and not report["windows"] and bool(report["errors"])


def verify(v4, v5, v6):
    checks = {
        "daemon_restarted_in_control_without_windows": (
            v4["daemon_pids"] == [58, 375, 412, 420] and v4["window_markers"] == 0
        ),
        "run_origin_v5": v5["run_remaining_at_open"] == 474.007,
        "run_origin_v6": v6["run_remaining_at_open"] == 442.283,
        "device_uptime_does_not_set_deadline": v6["old_run_remaining_at_ping"] == 84.095,
        "read_and_write_recovery_boundaries": all(
            run["recovery_policy_at_open"] == {
                "ping": "retry_read", "swipe": "stop",
                "window-start": "stop", "window-end": "reconcile_close",
            }
            and run["read_policy_at_active_deadline"] == "stop"
            and run["close_policy_at_active_deadline"] == "reconcile_close"
            and run["close_policy_at_close_deadline"] == "stop"
            for run in (v5, v6)
        ),
        "late_reconnect_only_proves_close": (
            v6["after_reconnect"] == {
                "elapsed": 255.717, "run_remaining": 344.283,
                "retry_inside_window": "stop", "close_inside_reserve": "stop",
            } and v6["close_confirmed_in_archive"] and not v5["close_confirmed_in_archive"]
        ),
        "archived_windows_and_budgets": (
            v5["matches_archived_metrics"] and v6["matches_archived_metrics"]
            and v5["metrics_exit"] == 2 and not v5["windows"]
            and v6["metrics_exit"] == 1 and len(v6["budget_violations"]) == 4
            and [w["end_us"] - w["start_us"] for w in v6["windows"]] == [60_013_887, 106_822_987]
        ),
        "window_selection_and_budget_boundaries": verify_window_budgets(
            (EVIDENCE / "serial-excerpt.txt").read_text(), v6["windows"],
        ),
        "watchdog_does_not_certify_continuity": all(
            run["watchdog_elapsed"] == 600 and run["longest_marker_us"] < CONTINUOUS_US
            and not run["continuous_600_seconds"] for run in (v5, v6)
        ),
    }
    return checks


def main():
    parser = argparse.ArgumentParser(description="Replay Run 45 driver timing, recovery and metrics from archived excerpts")
    parser.add_argument("--verify", action="store_true", help="check the expected archived failure and recovery")
    args = parser.parse_args()
    v4 = control_run(Archive("attempt1-no-driver"))
    v5 = replay(Archive("attempt2-v5"), recovered=False)
    v6 = replay(Archive(""), recovered=True)
    checks = verify(v4, v5, v6)
    print(json.dumps({"archive_commit": ARCHIVE, "v4": v4, "v5": v5, "v6": v6, "checks": checks}, indent=2))
    if args.verify:
        return int(not all(checks.values()))
    return int(not v6["continuous_600_seconds"])


if __name__ == "__main__":
    raise SystemExit(main())
