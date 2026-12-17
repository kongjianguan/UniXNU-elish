import hashlib
import json
import re
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

SPRING = "com.apple.springboard"
KERNEL_STAMP = re.compile(r"^\[\s*([0-9]+(?:\.[0-9]+)?)\]:\s*")
WATCHDOG_PATTERNS = {
    "apss_handoff": re.compile(r"\[c3-gui\] APSS handoff .* armed=1"),
    "watchdog_start": re.compile(r"\[c3-gui\] watchdog start duration=([0-9]+)"),
    "watchdog_deadline": re.compile(r"\[c3-gui\] watchdog deadline reached"),
    "early_arm": re.compile(r"\[elish-boot\] wdt early arm .* armed=1"),
}
PRIVATE_HEALTH_KEYS = (
    "cpu_valid",
    "home_visible",
    "home_covered",
    "bundle",
    "foreground_source",
    "pid",
    "battery_status",
    "screen_sequence",
)
MONITOR_READY_SECONDS = 180
MONITOR_POLL_PAUSE = 1.0
KLOG_LIMIT = "65536"


def _text(value):
    if isinstance(value, bytes):
        return value.decode()
    if isinstance(value, str):
        return value
    if isinstance(value, Path):
        return str(value)
    raise TypeError(type(value).__name__)


def _object(value):
    if isinstance(value, dict):
        return value
    return json.loads(_text(value))


def _monitor(value):
    status, separator, body = _text(value).partition("\n")
    if not separator or not re.fullmatch(r"exit=[0-9]+", status):
        raise ValueError("monitor-check response")
    return status, json.loads(body)


def _monitor_state(report):
    health = report.get("health") or {}
    if health.get("kernel") is not True or health.get("cpu_valid") != 255:
        return None
    if not (report.get("images") is True and report.get("progress") is True
            and report.get("registered") is True and report.get("registration") == 0
            and report.get("samples", 0) >= 2 and health.get("screen_sequence", 0) > 0):
        return None
    if health.get("bundle") not in (None, "", SPRING):
        return None
    return {key: health.get(key) for key in PRIVATE_HEALTH_KEYS}


def _ax_home(value):
    status = _object(value)
    return (status.get("bundle") == SPRING and status.get("locked") is False
            and status.get("pid", 0) > 1)


def _save(directory, document):
    (directory / "capture.json").write_text(
        json.dumps(document, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + "\n"
    )


def _rows(directory):
    path = directory / "requests.jsonl"
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _read_row(directory, row):
    if not isinstance(row, dict):
        return None
    name = row.get("file")
    if not isinstance(name, str) or not name or Path(name).name != name:
        return None
    path = directory / name
    if not path.is_file():
        return None
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != row.get("sha256"):
        return None
    return raw.decode(errors="replace")


def _source_rows(directory, source):
    if source["kind"] == "console":
        path = directory / "console.log"
        if not path.is_file():
            source["valid"] = False
            return []
        raw = path.read_bytes()
        source["snapshot_sha256"] = hashlib.sha256(raw).hexdigest()
        source["bytes"] = len(raw)
        source["valid"] = True
        return raw.decode(errors="replace").splitlines()
    path = directory / source["file"]
    if not path.is_file():
        source["valid"] = False
        return []
    raw = path.read_bytes()
    source["valid"] = hashlib.sha256(raw).hexdigest() == source["sha256"]
    if not source["valid"]:
        return []
    return raw.decode(errors="replace").splitlines()


def scan_watchdog_evidence(directory):
    directory = Path(directory)
    sources = []
    if (directory / "console.log").is_file():
        sources.append({"kind": "console", "file": "console.log", "lines": None})
    for row in _rows(directory):
        if row.get("status") == "OK" and row.get("argv") and row["argv"][0] == "klog":
            name = row.get("file", "")
            if Path(name).name == name and name:
                sources.append({
                    "kind": "klog",
                    "seq": row["seq"],
                    "file": name,
                    "sha256": row["sha256"],
                    "argv": row["argv"],
                    "lines": None,
                })
    grouped = {key: {} for key in WATCHDOG_PATTERNS}
    scan = []
    for source in sources:
        raw_lines = _source_rows(directory, source)
        source["lines"] = len(raw_lines)
        scan.append({key: source[key] for key in (
            "kind", "file", "bytes", "lines", "snapshot_sha256", "sha256", "seq", "valid"
        ) if key in source})
        if not source["valid"]:
            continue
        for number, line in enumerate(raw_lines, 1):
            stamp = KERNEL_STAMP.match(line)
            canonical = line[stamp.end():] if stamp else line
            for key, pattern in WATCHDOG_PATTERNS.items():
                if pattern.fullmatch(canonical):
                    reference = {
                        "source": source["kind"],
                        "file": source["file"],
                        "line": number,
                        "raw": line,
                        "kernel_time": float(stamp[1]) if stamp else None,
                    }
                    if source["kind"] == "klog":
                        reference["seq"] = source["seq"]
                    grouped[key].setdefault(canonical, []).append(reference)
    markers = {}
    for key, lines in grouped.items():
        markers[key] = [
            {"canonical": canonical, "references": references}
            for canonical, references in lines.items()
        ]
    durations = sorted({int(WATCHDOG_PATTERNS["watchdog_start"].fullmatch(item["canonical"])[1])
                        for item in markers["watchdog_start"]})
    has_handoff = bool(markers["apss_handoff"])
    has_start = len(durations) == 1 and durations[0] > 0
    evidence = {
        "schema_version": 1,
        "kind": "watchdog-evidence",
        "sources": scan,
        "markers": markers,
        "watchdog_durations": durations,
        "required_present": bool(has_handoff and has_start),
        "note": "只收录串口与已校验 klog 原始行，按规范行去重并保留来源位置、行号和摘要，未改写或补齐缺失行。",
    }
    return evidence


def collect_watchdog_evidence(directory):
    directory = Path(directory)
    evidence = scan_watchdog_evidence(directory)
    path = directory / "watchdog-evidence.json"
    path.write_text(json.dumps(evidence, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + "\n")
    return evidence


def _fatal_transport(error):
    return isinstance(error, RuntimeError) and str(error) == "HIL exited"


def exercise(request, directory):
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError("evidence directory")
    document = {
        "schema_version": 1,
        "kind": "boot-stability-capture",
        "started_ns": time.monotonic_ns(),
        "calls": [],
        "monitor_attempts": [],
        "desktop": None,
        "errors": [],
        "klog_reads": [],
        "limitations": [
            "启动命令和自动返回的主机时标由主队列提供，exercise 不能自行推算",
            "最终准确性由 audit.py 对原始请求、串口日志和截图复算",
            "klog 是独立额外来源，缺失原文时不补齐，没有原始证据时保持未通过",
        ],
    }
    calls = document["calls"]
    _save(directory, document)

    def call(*words, allow_failure=False, trace=None):
        before = len(_rows(directory))
        sent = time.monotonic_ns()
        value = None
        error = None
        try:
            value = request(*words)
        except (RuntimeError, TimeoutError, OSError) as exc:
            error = exc
        done = time.monotonic_ns()
        after = _rows(directory)
        new_rows = after[before:]
        for row in new_rows:
            calls.append({"argv": row["argv"], "sent_ns": sent, "done_ns": done, "seq": row["seq"]})
        row = new_rows[-1] if len(new_rows) == 1 else None
        if trace is not None:
            trace.update({
                "sent_ns": sent,
                "done_ns": done,
                "seqs": [item["seq"] for item in new_rows],
                "row": row,
                "error": error,
            })
        if error is not None:
            document["errors"].append({
                "argv": list(words),
                "type": type(error).__name__,
                "message": str(error)[:500],
            })
        _save(directory, document)
        if error is not None and not allow_failure:
            raise error
        return value, row, error

    def read_klog(label, attempts=3):
        for attempt in range(1, attempts + 1):
            _, row, error = call("klog", KLOG_LIMIT, allow_failure=True)
            document["klog_reads"].append({
                "label": label,
                "attempt": attempt,
                "ok": error is None,
                "seq": row.get("seq") if isinstance(row, dict) else None,
                "file": row.get("file") if isinstance(row, dict) else None,
            })
            evidence = collect_watchdog_evidence(directory)
            document["watchdog_required_present"] = evidence["required_present"]
            _save(directory, document)
            if error is None:
                return
            if _fatal_transport(error):
                raise error
            if attempt < attempts:
                time.sleep(0.5)

    def monitor_state(value, row):
        candidates = []
        if value is not None:
            candidates.append(value)
        if row is not None:
            text = _read_row(directory, row)
            if text is not None:
                candidates.append(text)
        for candidate in candidates:
            try:
                _, report = _monitor(candidate)
            except (ValueError, TypeError):
                continue
            state = _monitor_state(report)
            if state is not None:
                return state
        return None

    def ax_state(value):
        try:
            return _ax_home(value)
        except (ValueError, TypeError):
            return False

    def poll_monitor(limit, label):
        deadline = time.monotonic() + limit
        last_error = None
        attempt = 0
        while time.monotonic() < deadline:
            attempt += 1
            trace = {}
            value, row, error = call("monitor-check", allow_failure=True, trace=trace)
            trace_error = trace.get("error")
            if trace_error is not None:
                last_error = trace_error
            document["monitor_attempts"].append({
                "label": label,
                "attempt": attempt,
                "sent_ns": trace.get("sent_ns"),
                "done_ns": trace.get("done_ns"),
                "seqs": trace.get("seqs", []),
                "ok": error is None,
                "error": None if error is None else f"{type(error).__name__}: {str(error)[:240]}",
            })
            _save(directory, document)
            if error is not None and _fatal_transport(error):
                raise error
            monitor = monitor_state(value, row)
            if monitor is not None:
                return monitor, last_error
            pause = min(MONITOR_POLL_PAUSE, max(0, deadline - time.monotonic()))
            if pause > 0:
                time.sleep(pause)
        return None, last_error

    def poll_ax(limit):
        deadline = time.monotonic() + limit
        last_error = None
        while time.monotonic() < deadline:
            value, _, error = call("ax", "status", allow_failure=True)
            if error is not None and _fatal_transport(error):
                raise error
            if error is not None:
                last_error = error
            elif ax_state(value):
                return _object(value), last_error
            time.sleep(min(1, max(0, deadline - time.monotonic())))
        return None, last_error

    deadline = time.monotonic() + MONITOR_READY_SECONDS
    ready = None
    while time.monotonic() < deadline:
        _, _, ping_error = call("ping", allow_failure=True)
        if ping_error is not None:
            if _fatal_transport(ping_error):
                raise ping_error
            time.sleep(min(2, max(0, deadline - time.monotonic())))
            continue
        if not document["klog_reads"]:
            read_klog("early")
        monitor, _ = poll_monitor(min(30, max(1, deadline - time.monotonic())), "boot")
        if monitor is not None:
            read_klog("ready", attempts=1)
            ax, _ = poll_ax(min(6, max(1, deadline - time.monotonic())))
            if ax is not None:
                ready = {"monitor": monitor, "ax": {
                    key: ax.get(key) for key in ("bundle", "locked", "pid", "enabled")
                }}
                break
    if ready is None:
        if not document.get("watchdog_required_present"):
            read_klog("deadline", attempts=1)
        document["status"] = "desktop_not_confirmed"
        document["finished_ns"] = time.monotonic_ns()
        _save(directory, document)
        raise RuntimeError(f"未在 {MONITOR_READY_SECONDS} 秒内确认解锁桌面")

    call("window-start", "desktop")
    window_open = True
    try:
        call("ping")
        final_monitor, _ = poll_monitor(30, "desktop")
        if final_monitor is None:
            raise RuntimeError("桌面监测自检未就绪")
        _, shot_row, _ = call("screenshot", "--scale", "2", "-o", "home.png")
        final_ax, _ = poll_ax(12)
        if final_ax is None or not ax_state(final_ax):
            raise RuntimeError("桌面 AX 未确认")
        call("ping")
        call("storage-info")
        document["desktop"] = {
            "monitor": final_monitor,
            "ax": {key: final_ax.get(key) for key in ("bundle", "locked", "pid", "enabled")},
            "screenshot": shot_row.get("file") if isinstance(shot_row, dict) else None,
        }
        call("ax", "close")
        call("window-end", "desktop")
        window_open = False
        read_klog("desktop")
        evidence = collect_watchdog_evidence(directory)
        document["status"] = "captured"
        document["finished_ns"] = time.monotonic_ns()
        document["watchdog_required_present"] = evidence["required_present"]
        _save(directory, document)
        return {
            "status": "captured",
            "requests": len(calls),
            "desktop": document["desktop"],
            "capture": str(directory / "capture.json"),
            "watchdog_evidence": str(directory / "watchdog-evidence.json"),
        }
    finally:
        if window_open:
            try:
                call("ax", "close")
            except Exception:
                pass
            try:
                call("window-end", "desktop")
            except Exception:
                pass
            _save(directory, document)


def finalize_timing(directory, boot_start_ns, boot_ok_ns, returned_ns, earlier_calls=()):
    directory = Path(directory)
    document = json.loads((directory / "capture.json").read_text())
    rows = [json.loads(line) for line in (directory / "requests.jsonl").read_text().splitlines()]
    calls = list(earlier_calls) + document["calls"]
    if len(calls) != len(rows):
        raise ValueError("请求时标数量与 requests.jsonl 不一致")
    if not all(type(value) is int and value > 0 for value in (boot_start_ns, boot_ok_ns, returned_ns)):
        raise ValueError("主机单调时钟")
    if not boot_start_ns < boot_ok_ns < returned_ns:
        raise ValueError("主机单调时钟顺序")
    previous = boot_ok_ns
    requests = {}
    for call, row in zip(calls, rows):
        sent, done = call["sent_ns"], call["done_ns"]
        if call.get("argv") != row["argv"]:
            raise ValueError("请求顺序不一致")
        if not (type(sent) is int and type(done) is int and previous <= sent <= done <= returned_ns):
            raise ValueError("请求单调时钟顺序")
        requests[str(row["seq"])] = [sent, done]
        previous = done
    timing = {
        "boot_start_ns": boot_start_ns,
        "boot_ok_ns": boot_ok_ns,
        "returned_ns": returned_ns,
        "requests": requests,
    }
    (directory / "timing.json").write_text(
        json.dumps(timing, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + "\n"
    )
    collect_watchdog_evidence(directory)
    return timing
