import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HIL = ROOT / ".local/gfx-hil"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def receipt(folder, session):
    log = (folder / "boot.log").read_text()
    assert session["image"]["sha256"] in log and "Booting" in log
    assert log.count("fastboot 551038f4 product: elish") == log.count("18d1:d00d") == 2
    assert log.rindex("fastboot 551038f4") > log.index("Booting")
    elapsed, = re.findall(r"returned (\d+\.\d+)", log)
    requests = [json.loads(line) for line in (folder / "requests.jsonl").read_text().splitlines()]
    for row in requests:
        assert row["file"] == Path(row["file"]).name
        assert digest(folder / row["file"]) == row["sha256"]
        assert row["argv"][0] != "reboot"
    serial = folder / "console.log"
    text = serial.read_text(errors="replace")
    marker = "[c3-gui] watchdog deadline reached"
    assert text.count(marker) == 1
    deadline = session["image"]["watchdog_seconds"]
    assert deadline == 480 and text.index(f"[c3-gui] t={deadline} ") < text.index(marker)
    accepted, retired = re.findall(r"\[c3-gui\] t=480 .*accepted=(\d+) .*retired=(\d+)", text)[-1]
    proc = subprocess.run([sys.executable, "-B", ROOT / "scripts/elish-run-metrics.py", serial,
                           "--budget", "gpu_faults=0"], capture_output=True, check=False)
    report = json.loads(proc.stdout)
    archived = json.loads((folder / "metrics.json").read_bytes())
    for key in ("gpu", "pacing", "windows", "errors"):
        assert report[key] == archived[key], (folder.name, key)
    assert int(retired) == report["pacing"]["retires"]
    assert proc.returncode == (2 if folder.name == "play-1411" else 0)
    windows = [{k: row[k] for k in ("name", "duration_ms", "frames_in_window", "mean_us", "longest_us")}
               for row in report["windows"]]
    return dict(requests=len(requests), deadline_s=deadline, returned_s=float(elapsed),
                accepted=int(accepted), retired=int(retired), gpu_faults=report["gpu"]["faults"],
                metrics_exit=proc.returncode, errors=report["errors"], windows=windows)


def keyboard(folder):
    def nodes(number):
        response = json.loads((folder / f"{number:03d}.json").read_bytes())
        assert response["bundle"] == "com.apple.Preferences"
        return response["nodes"]

    def layout(number):
        data = {key["identifier"]: key for key in nodes(number) if key["type"] == "KeyboardKey"}
        assert len(data) == 38
        assert {key["label"].lower() for key in data.values()} >= set("abcdefghijklmnopqrstuvwxyz")
        assert sum(key["label"] == "numbers" and key["enabled"] for key in data.values()) == 2
        return data

    boards = {step: layout(step) for step in (9, 14, 18, 21, 28, 32)}
    old, new = boards[14], boards[18]
    assert all(boards[9][key]["frame"] == item["frame"] for key, item in old.items())
    shifts = {tuple(a - b for a, b in zip(old[key]["frame"], new[key]["frame"])) for key in old}
    assert shifts == {(16, 0, 0, 0)}
    taps = []
    for before, step, after in ((14, 16, 18), (18, 19, 21), (21, 27, 28)):
        value = (folder / f"{step:03d}.txt").read_text().strip()
        match = re.fullmatch(r"tap ok x=(\d+) y=(\d+) hold_ms=(\d+)", value)
        px, py, hold = map(int, match.groups())
        keys = [key for key in boards[before].values() if key["label"] == "numbers"]
        if step == 27:
            assert [key["frame"] for key in nodes(26)] == [key["frame"] for key in keys]
        hits = []
        for side, item in zip(("left", "right"), keys):
            x, y, w, h = item["frame"]
            if x <= px / 2 < x + w and y <= py / 2 < y + h:
                hits.append(side)
        target, = hits
        taps.append(dict(step=step, side=target, pixels=[px, py], hold_ms=hold,
                         first_key=boards[after]["0:0"]["label"]))
    field, = nodes(24)
    assert field["type"] == "SearchField" and field["value"] == "Q" and field["editing"]
    action = json.loads((folder / "031.json").read_bytes())
    assert action["action"] == "press" and action["dispatched"] and action["ref"] == nodes(30)[0]["ref"]
    assert nodes(30)[0]["label"] == "numbers"
    return dict(key_count=len(old), horizontal_shift_pt=next(iter(shifts))[0], taps=taps,
                ax_first_key=boards[32]["0:0"]["label"], letter_control_verified=True)


def measure():
    session = json.loads((HERE / "session.json").read_bytes())
    play, keys = HIL / "play-1411", HIL / "keys-1412"
    info = json.loads((play / "002.txt").read_bytes())
    assert info["identifier"] == "com.bilibili.star" and "rc=11" in (play / "003.txt").read_text()
    assert info["identifier"] in (play / "006.txt").read_text()
    ax = json.loads((play / "017.json").read_bytes())
    assert ax["bundle"] == info["identifier"] and not ax["nodes"]
    files = [directory / name for directory in (play, keys)
             for name in ("boot.log", "console.log", "metrics.json", "requests.jsonl")]
    return dict(game=dict(version=info["version"], build=info["build"], pid=ax["pid"], ax_matches=ax["count"]),
                play=receipt(play, session), keys=receipt(keys, session), keyboard=keyboard(keys),
                local_sha256={str(path.relative_to(ROOT)): digest(path) for path in files})


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("请启用 Python 断言")
    result = json.loads((HERE / "results.json").read_bytes())
    report = (HERE / "REPORT.md").read_text()
    assert digest(HERE / "session.json") == result["session_sha256"] and result["session_sha256"] in report
    assert result["recovery"] == "watchdog" and result["human_observation"] in report
    assert all(not row["verdict"] for row in result["nodes"].values())
    assert result["offline_review"] == measure()
    print("play-1411、keys-1412 离线复核一致，已核对两次看门狗到期、恢复、显示统计和键盘操作。")
