from collections import Counter
import csv
import hashlib
from itertools import pairwise
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys

import cv2
import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RUN = ROOT / ".local/gfx-hil/owner-1412"
DRAW = RUN / "draw"
AUDIO = ROOT / ".local/audio-1412/draw"
RATE = 19_200_000
LOW, HIGH = 4165 * RATE, 4387 * RATE


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def recovery():
    session = read(HERE / "session.json")
    assert session["attended_no_watchdog"] and session["image"]["watchdog_seconds"] == 0
    log = (RUN / "boot.log").read_text()
    assert session["image"]["sha256"] in log and log.count("551038f4 elish 18d1:d00d") == 2
    assert log.index("Booting") < log.index("orderly reboot") < log.index("returned")
    elapsed, = re.findall(r"returned (\d+\.\d+) 551038f4 elish 18d1:d00d", log)
    requests = [json.loads(line) for line in (RUN / "requests.jsonl").read_text().splitlines()]
    for row in requests:
        assert row["file"] == Path(row["file"]).name and digest(RUN / row["file"]) == row["sha256"]
    assert requests[-1]["argv"] == ["reboot"] and requests[-1]["status"] == "OK"
    assert read(RUN / "056.json")["pid"] == 299 and "pid=299" in (RUN / "071.txt").read_text()
    assert [r["seq"] for r in requests if r["argv"] == ["open-app", "com.bilibili.star"]] == [31, 76]
    return dict(requests=len(requests), returned_s=float(elapsed), reboot_acknowledged=True)


def geometry():
    points = read(RUN / "geometry.json")
    matrix = cv2.getPerspectiveTransform(np.float32(points["panel_corners"]),
                                         np.float32([[0, 0], [1280, 0], [1280, 800], [0, 800]]))
    corners = cv2.perspectiveTransform(np.float32(points["key_corners"]), matrix)[0]
    assert np.allclose(corners, points["logical_corners"], atol=0.001, rtol=0)
    left, right = round(float(corners[0, 0]), 2), round(1280 - float(corners[3, 0]), 2)
    assert (left, right) == (points["first_key_left"], points["right_margin"])
    return dict(left_pt=left, right_pt=right, center_offset_pt=round((left - right) / 2, 3))


def performance(recording, pid, *options):
    data = subprocess.check_output([
        sys.executable, "-B", ROOT / "scripts/elish-performance-app/analyze.py", recording,
        "--pid", str(pid), "--target-fps", "120", *options,
    ])
    result = json.loads(data)
    assert set(result["samples"]) == {"com.bilibili.star"}
    frames = {}
    for name in ("app", "screen"):
        row = result["frames"][name]
        times = row["interval_us"]
        frames[name] = dict(intervals=row["intervals"], fps=row["fps"], duration_us=row["duration_us"],
                            mean_us=times["mean"], p99_us=times["p99"], max_us=times["maximum"])
    summary = dict(pid=pid, start_us=result["start_us"], end_us=result["end_us"],
                   samples=result["selected_samples"], segments=result["segments"], frames=frames)
    if not options:
        summary["recording"] = result["recording"]
        summary["end_us"] = summary["start_us"] + result["recording"]["duration_us"]
    return summary


def recordings():
    records = {}
    for path in RUN.glob("*.elishperf"):
        archived = read(Path(str(path) + ".app.json"))
        pid = archived["selection"]["pid"]
        assert pid not in records
        summary = performance(path, pid)
        assert summary["recording"] == archived["recording"]
        summary["file_sha256"] = digest(path)
        records[pid] = summary
        if pid == 3166:
            origin = summary["start_us"]
            window = performance(path, pid, "--start", str(4165 - origin / 1e6), "--end", str(4387 - origin / 1e6))
            extended = performance(path, pid, "--start", "560", "--end", "1120")
            assert [window["start_us"], window["end_us"]] == [4165000000, 4387000000]
            reference = read(DRAW / "performance.json")
            assert extended["frames"]["app"]["intervals"] == reference["frames"]["app"]["intervals"]
            assert extended["frames"]["app"]["fps"] == reference["frames"]["app"]["fps"]
    assert set(records) == {299, 3166}
    return dict(recordings=[records[299], records[3166]], draw=window, extended=extended)


def game_and_audio():
    sources = read(AUDIO / "inputs.json")
    local = {ROOT / path: sha for path, sha in sources.items() if path.startswith(".local/gfx-hil/owner-1412/draw/")}
    assert len(local) == 10
    for path, checksum in local.items():
        assert path.resolve().is_relative_to(DRAW) and digest(path) == checksum
    timeline = {}
    for pid, folder in ((299, RUN / "current"), (3166, DRAW)):
        methods = {}
        for row in read(folder / "game-summary.json")["game"]:
            for key in ("TitleController:OnSDKLogin", "ScreenLayerHome:OnInitComponent", "ScreenLayerGachaTop:OnExiting"):
                if key in row["methods"]:
                    methods.setdefault(key, row["ticks"])
        timeline[pid] = methods
    failures = {299: [], 3166: []}
    indexed = set()
    responses = Counter()
    with (DRAW / "decoded.jsonl").open() as stream:
        for row in map(json.loads, stream):
            pid, tick = row["pid"], row["timestamp"]
            if pid not in failures:
                continue
            assert row["boot"] == "8AD0EFE8579C4408ACC00046D3F28D86"
            indexed.add((pid, tick))
            if row["pc"] == 2079694064 and row["fields"].get("audio") == 1852797029:
                failures[pid].append(tick)
            if pid == 3166 and LOW <= tick <= HIGH and "response_status" in row["fields"]:
                responses[str(row["fields"]["response_status"])] += 1
    for pid, methods in timeline.items():
        assert all((pid, tick) in indexed for tick in methods.values())
    audio = read(AUDIO / "audio.json")
    assert sorted(failures[3166]) == [e["tick"] for e in audio if e["pc"] == 2079694064]
    stages = [2079692972, 916815268, 916821972, 916829180, 916829680, 914844064, 620183696, 2079694064]
    attempts = []
    for end in sorted(failures[3166]):
        events = {e["pc"]: e for e in audio if 0 <= end - e["tick"] < RATE // 10}
        assert all(events[a]["tick"] < events[b]["tick"] for a, b in pairwise(stages))
        assert events[916815268]["device"] == "T970AudioDevice"
        assert len({events[key]["context"] for key in (916815268, 916829180, 916829680)}) == 1
        assert events[620183696]["client_pid_matched"] and events[620183696]["clients_running"] == 0
        assert events[2079694064]["status"] == "nope" and events[916829180]["io_frames"] == 0
        attempts.append(dict(end_s=round(end / RATE, 6), io_frames=events[916829180]["io_frames"]))
    return dict(methods_s={str(pid): {name: round(tick / RATE, 6) for name, tick in methods.items()}
                           for pid, methods in timeline.items()},
                first_start_errors=len(failures[299]), second_attempts=attempts, start_io_error=1852797029,
                last_failure_before_window_s=round((LOW - max(failures[3166])) / RATE, 6),
                window_audio_events=sum(LOW <= row["tick"] <= HIGH for row in audio),
                http_statuses=dict(responses))


def heartbeat():
    with (AUDIO / "heartbeat.csv").open() as stream:
        beats = {int(row["ticks"]): int(row["countdown_s"]) for row in csv.DictReader(stream)}
    seen = set()
    window_events = 0
    last_tick = 0
    with (DRAW / "session-events.ndjson").open() as stream:
        for event in map(json.loads, stream):
            if event.get("processID") != 3166:
                continue
            assert event["bootUUID"].replace("-", "") == "8AD0EFE8579C4408ACC00046D3F28D86"
            tick = event["machTimestamp"]
            last_tick = max(tick, last_tick)
            window_events += LOW <= tick <= HIGH
            if event["senderProgramCounter"] == 18423816:
                assert event["senderImageUUID"] == "CF2BBD8D-BFF4-38CA-A3ED-57CF11641CA1"
                seen.add(tick)
    assert seen == beats.keys()
    ticks = sorted(t for t in seen if LOW <= t <= HIGH)
    assert all((beats[a] - 1) % 60 == beats[b] for a, b in pairwise(ticks))
    intervals = [(b - a) / RATE for a, b in pairwise(ticks)]
    stats = read(AUDIO / "result.json")
    assert stats["rate"] == RATE and stats["heartbeat"]["window_calls"] == len(ticks)
    assert window_events == stats["window_index_events"] and last_tick / RATE == stats["last_pid_event_s"]
    catalog = read(AUDIO / "coverage.json")["coverage"]
    assert catalog["pid-3166"]["last_s"] == last_tick / RATE
    return dict(window_events=window_events, window_beats=len(ticks), last_game_event_s=round(last_tick / RATE, 6),
                catalog_last_s=round(catalog["all"]["last_s"], 6), uncovered_game_s=round((HIGH - last_tick) / RATE, 6),
                first_s=round(ticks[0] / RATE, 6), last_s=round(ticks[-1] / RATE, 6),
                median_s=round(statistics.median(intervals), 6), max_s=round(max(intervals), 6),
                countdown_wraps=sum(beats[t] == 0 for t in ticks))


def measure():
    files = [RUN / name for name in ("boot.log", "requests.jsonl", "geometry.json", "keyboard-photo.png",
                                    "current/game-summary.json", "draw/performance.json")]
    files.extend(AUDIO / name for name in ("inputs.json", "result.json", "audio.json", "heartbeat.csv",
                                         "coverage.json", "heartbeat-symbol.txt", "formats.json"))
    return dict(boot=recovery(), keyboard=geometry(), performance=recordings(), audio_and_game=game_and_audio(),
                heartbeat=heartbeat(), local_sha256={str(path.relative_to(ROOT)): digest(path) for path in files})


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("请启用 Python 断言")
    result = read(HERE / "results.json")
    report = (HERE / "REPORT.md").read_text()
    assert digest(HERE / "session.json") == result["session_sha256"] and result["session_sha256"] in report
    assert result["recovery"] == "manual" and result["human_observation"] in report
    assert all(not row["verdict"] for row in result["nodes"].values())
    assert result["offline_review"] == measure()
    print("owner-1412 离线复核一致，已核对横屏键盘、两份性能录制、游戏事件、音频和主动恢复。")
