import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EVIDENCE = ROOT / ".local/gfx-hil"
OUTPUT = Path(__file__).resolve().parent / "queue15-17-evidence.json"
IMAGE_MANIFEST = ROOT / ".local/images/gfx-budget03/gfx-budget03.manifest.json"
DEVICE = ROOT / "scripts/elish-hil/device.py"
DEBUG_CLIENT = ROOT / "sprints/20261130/hil-run27-hotdebug-gfx/elish_dbg.py"

RUN_PATHS = {
    "queue15": EVIDENCE / "queue15-textures",
    "queue16": EVIDENCE / "queue16-reports",
    "queue17": EVIDENCE / "queue17-textures",
}

PANIC_PATTERNS = {
    "panic": re.compile(r"\bpanic(?:\(|\b)", re.I),
    "data_abort": re.compile(r"\bdata abort\b", re.I),
    "kernel_trap": re.compile(r"\bkernel trap\b", re.I),
    "assertion": re.compile(r"\bassert\w*\b", re.I),
    "bug": re.compile(r"^BUG:", re.M),
    "debugger": re.compile(r"\bDebugger message\b", re.I),
    "oops": re.compile(r"\bOops\b"),
    "unable_to_handle": re.compile(r"\bUnable to handle kernel\b", re.I),
    "call_trace": re.compile(r"^Call trace:", re.M),
}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(path):
    data = path.read_bytes()
    return {
        "path": str(path.relative_to(ROOT)),
        "bytes": len(data),
        "lines": len(data.splitlines()),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def load_json(path):
    return json.loads(path.read_text())


def load_json_lines(path):
    rows = []
    for line in path.read_text().splitlines():
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def last_match(pattern, text):
    matches = list(re.finditer(pattern, text, re.M))
    require(matches, f"missing console pattern: {pattern}")
    return matches[-1]


def parse_boot(path):
    text = path.read_text()
    image = re.search(r"\b([0-9a-f]{64})\b", text)
    returned = re.search(r"(?m)^(\d\d:\d\d:\d\d)\s+returned\b.*$", text)
    return {
        "image_sha256": image.group(1) if image else None,
        "returned_wall_time": returned.group(0)[:8] if returned else None,
        "returned_line": returned.group(0) if returned else None,
        "host_reboot_requested": bool(re.search(r"\breboot\b", text, re.I)),
        "fastboot_launch_count": sum("Sending 'boot.img'" in line for line in text.splitlines()),
    }


def parse_events(events):
    gui = []
    for row in events:
        match = re.match(r"^\[c3-gui\] t=(\d+)\b", row["line"])
        if match:
            gui.append((int(match.group(1)), row["host_ns"]))
    require(gui, "events.jsonl has no [c3-gui] sample")
    return {
        "count": len(events),
        "last_host_ns": events[-1]["host_ns"],
        "last_line": events[-1]["line"],
        "last_gui_t": gui[-1][0],
        "last_gui_host_ns": gui[-1][1],
    }


def parse_debug_procs(text):
    opened = [
        {"pid": int(match.group(1)), "rc": int(match.group(2))}
        for match in re.finditer(r"\[elish-debug\] open pid=(\d+) rc=(\d+)", text)
    ]
    snapshots = {}
    for match in re.finditer(r"^\[c3-procs\] t=(\d+)\b(.*)$", text, re.M):
        found = [int(pid) for pid in re.findall(r"\b(\d+):adrenoprobed\b", match.group(2))]
        if found:
            snapshots.setdefault(int(match.group(1)), set()).update(found)
    return {
        "opened": opened,
        "proc_snapshots": [
            {"t": stamp, "adrenoprobed_pids": sorted(snapshots[stamp])}
            for stamp in sorted(snapshots)
        ],
    }


def parse_console(path):
    text = path.read_text()
    lines = text.splitlines()
    packets = last_match(
        r"wifi-net: en0 address \S+, packets in (\d+) out (\d+); frames to the stack (\d+), refused (\d+)",
        text,
    )
    tx = last_match(r"wifi-net: tx tx err (\d+) (\d+) (\d+) misc (\d+)", text)
    stalls = last_match(
        r"wifi-net: input stalls (\d+), kicks (\d+), cleared after a kick (\d+), longest (\d+) s",
        text,
    )
    no_buffer = last_match(r"wifi-net: rx no buffer (\d+), chained (\d+), longest frame (\d+)", text)
    bpf = last_match(r"wifi-net: bpf on tapped (\d+) dropped (\d+)", text)
    buffers = last_match(r"wifi-net: buffers live (\d+) peak (\d+) dma-alloc (\d+) failed (\d+)", text)
    pool = last_match(r"wifi-net: dma pool hits (\d+) misses (\d+) cached (\d+) bytes in (\d+) blocks", text)
    rx_bulk = last_match(r"wifi-net: rx bulk allocations (\d+) pressure retries (\d+)", text)
    stage6 = last_match(
        r"stage 6: (\d+) MSIs, vectors ([0-9a-f]+); DMA used (\d+) peak (\d+) of (\d+), failures (\d+)",
        text,
    )
    generations = [int(value) for value in re.findall(r"\[c3-usb\] edb .*? gen=(\d+)", text)]
    gen_changes = []
    for index, value in enumerate(generations, 1):
        if not gen_changes or gen_changes[-1]["gen"] != value:
            gen_changes.append({"sample": index, "gen": value})
    packets_in = int(packets.group(1))
    packets_out = int(packets.group(2))
    direction = (
        "device_to_host"
        if packets_out > packets_in * 2
        else "host_to_device"
        if packets_in > packets_out * 2
        else "balanced"
    )
    return {
        "lines": len(lines),
        "last_line": lines[-1],
        "watchdog_deadline_count": text.count("[c3-gui] watchdog deadline reached"),
        "queue_full_count": text.count("a frame was dropped (queue full)"),
        "receive_queue_full_count": text.count("wifi-net: receive queue full"),
        "panic_markers": {
            name: len(pattern.findall(text))
            for name, pattern in PANIC_PATTERNS.items()
        },
        "packets": {
            "in": packets_in,
            "out": packets_out,
            "frames_to_stack": int(packets.group(3)),
            "refused": int(packets.group(4)),
            "direction": direction,
        },
        "tx_errors": {
            "by_ring": [int(tx.group(index)) for index in range(1, 4)],
            "misc": int(tx.group(4)),
        },
        "input_stalls": {
            "stalls": int(stalls.group(1)),
            "kicks": int(stalls.group(2)),
            "cleared_after_kick": int(stalls.group(3)),
            "longest_s": int(stalls.group(4)),
        },
        "rx_no_buffer": {
            "no_buffer": int(no_buffer.group(1)),
            "chained": int(no_buffer.group(2)),
            "longest_frame": int(no_buffer.group(3)),
        },
        "bpf": {"tapped": int(bpf.group(1)), "dropped": int(bpf.group(2))},
        "buffers": {
            "live": int(buffers.group(1)),
            "peak": int(buffers.group(2)),
            "dma_allocations": int(buffers.group(3)),
            "failed_allocations": int(buffers.group(4)),
        },
        "dma_pool": {
            "hits": int(pool.group(1)),
            "misses": int(pool.group(2)),
            "cached_bytes": int(pool.group(3)),
            "cached_blocks": int(pool.group(4)),
        },
        "rx_bulk": {
            "allocations": int(rx_bulk.group(1)),
            "pressure_retries": int(rx_bulk.group(2)),
        },
        "stage6": {
            "msis": int(stage6.group(1)),
            "vectors_hex": stage6.group(2),
            "dma_used": int(stage6.group(3)),
            "dma_peak": int(stage6.group(4)),
            "dma_limit": int(stage6.group(5)),
            "dma_failures": int(stage6.group(6)),
        },
        "edb_generation_changes": gen_changes,
        "debug": parse_debug_procs(text),
    }


def parse_requests(path, timing):
    rows = load_json_lines(path)
    origin = timing["boot_start_ns"]
    indexed = []
    for row in rows:
        start_ns, end_ns = timing["requests"][str(row["seq"])]
        indexed.append({
            "seq": row["seq"],
            "argv": row["argv"],
            "transport": row["transport"],
            "status": row["status"],
            "ms": row["ms"],
            "start_s": round((start_ns - origin) / 1_000_000_000, 6),
            "end_s": round((end_ns - origin) / 1_000_000_000, 6),
        })
    return {
        "rows": indexed,
        "count": len(indexed),
        "statuses": {
            status: sum(row["status"] == status for row in indexed)
            for status in sorted({row["status"] for row in indexed})
        },
        "transports": {
            transport: sum(row["transport"] == transport for row in indexed)
            for transport in sorted({row["transport"] for row in indexed})
        },
    }


def parse_failure(folder):
    failure_path = folder / "failure.log"
    text = failure_path.read_text() if failure_path.exists() else ""
    retries_path = folder / "retries.jsonl"
    retries = load_json_lines(retries_path) if retries_path.exists() else []
    requested_timeout = re.search(r"'texture-residency'[^\n]*timeout=(\d+)", text)
    return {
        "last_line": text.splitlines()[-1] if text.splitlines() else None,
        "has_cdc_timeout": "CDC response timed out" in text,
        "has_tcp_closed": "TCP connection closed prematurely" in text,
        "has_none_script": "runpy.run_path(str(script))" in text
        and "FileNotFoundError" in text
        and "/None'" in text,
        "requested_texture_timeout_s": int(requested_timeout.group(1))
        if requested_timeout
        else None,
        "retries": retries,
    }


def analyze_run(name, folder, manifest_watchdog):
    required = (
        "result.json",
        "timing.json",
        "boot.log",
        "console.log",
        "events.jsonl",
        "requests.jsonl",
        "failure.log",
        "metrics.json",
        "stages.json",
    )
    files = {}
    for entry in required:
        require((folder / entry).is_file(), f"{name}: missing {entry}")
        files[entry] = digest(folder / entry)
    for optional in ("retries.jsonl",):
        if (folder / optional).exists():
            files[optional] = digest(folder / optional)

    result = load_json(folder / "result.json")
    job = result["job"]
    timing = load_json(folder / "timing.json")
    boot = parse_boot(folder / "boot.log")
    events = load_json_lines(folder / "events.jsonl")
    event_info = parse_events(events)
    console = parse_console(folder / "console.log")
    requests = parse_requests(folder / "requests.jsonl", timing)
    failure = parse_failure(folder)
    stages = [
        {
            "task": row["task"],
            "duration_s": round((row["end_ns"] - row["start_ns"]) / 1_000_000_000, 6),
        }
        for row in load_json(folder / "stages.json")
    ]

    origin = timing["boot_start_ns"]
    returned = timing["returned_ns"]
    elapsed = (returned - origin) / 1_000_000_000
    last_event_s = (event_info["last_host_ns"] - origin) / 1_000_000_000
    last_gui_s = (event_info["last_gui_host_ns"] - origin) / 1_000_000_000
    silence = (returned - event_info["last_host_ns"]) / 1_000_000_000
    require(job["watchdog"] == manifest_watchdog, f"{name}: watchdog differs from manifest")
    require(not boot["host_reboot_requested"], f"{name}: host reboot requested")

    retry_times = []
    for retry in failure["retries"]:
        previous = [
            row for row in requests["rows"]
            if origin + row["end_s"] * 1_000_000_000 <= retry["host_ns"]
        ]
        require(previous, f"{name}: no previous request for retry")
        retry_s = (retry["host_ns"] - origin) / 1_000_000_000
        previous_end_s = previous[-1]["end_s"]
        retry_times.append({
            "operation": retry["operation"],
            "attempt": retry["attempt"],
            "relative_s": round(retry_s, 6),
            "error": retry["error"],
            "previous_request_seq": previous[-1]["seq"],
            "previous_request_argv": previous[-1]["argv"],
            "elapsed_since_previous_end_s": round(retry_s - previous_end_s, 6),
        })

    deadline_reached = console["watchdog_deadline_count"] == 1
    returned_before_watchdog = elapsed < manifest_watchdog
    premature = (
        job["recovery"] == "returned"
        and returned_before_watchdog
        and not deadline_reached
    )
    witness = {
        "run_id": name,
        "evidence_dir": str(folder.relative_to(ROOT)),
        "image_sha256": job["sha256"],
        "files": files,
        "job": {
            "state": job["state"],
            "active_s": job["active_s"],
            "test_s": job["test_s"],
            "watchdog_s": job["watchdog"],
            "recorded_seconds": job["seconds"],
            "recovery": job["recovery"],
            "problems": job["problems"],
            "scripts": job["scripts"],
        },
        "timing": {
            "origin_ns": origin,
            "returned_ns": returned,
            "elapsed_to_return_s": round(elapsed, 6),
            "last_event_elapsed_s": round(last_event_s, 6),
            "last_gui_t": event_info["last_gui_t"],
            "last_gui_elapsed_s": round(last_gui_s, 6),
            "silence_since_last_event_s": round(silence, 6),
            "returned_before_configured_watchdog": returned_before_watchdog,
        },
        "boot": boot,
        "events": {
            "count": event_info["count"],
            "last_line": event_info["last_line"],
        },
        "console": console,
        "requests": requests,
        "failure": failure,
        "retries_relative": retry_times,
        "stages": stages,
        "premature_return": premature,
        "watchdog_return": job["recovery"] == "watchdog" and deadline_reached,
    }
    return witness


def main():
    require(IMAGE_MANIFEST.is_file(), "missing gfx-budget03 manifest")
    manifest = load_json(IMAGE_MANIFEST)
    manifest_watchdog = next(
        int(value.split("=", 1)[1])
        for value in manifest["args"]
        if value.startswith("elish-gui-probe-seconds=")
    )
    require(manifest_watchdog == 300, "gfx-budget03 watchdog changed")
    runs = {
        name: analyze_run(name, folder, manifest_watchdog)
        for name, folder in RUN_PATHS.items()
    }
    q15, q16, q17 = (runs[name] for name in ("queue15", "queue16", "queue17"))
    device = digest(DEVICE)
    device_text = DEVICE.read_text()
    debug_client = digest(DEBUG_CLIENT)
    debug_client_text = DEBUG_CLIENT.read_text()
    device_matches_jobs = all(
        run["job"]["scripts"]["scripts/elish-hil/device.py"] == device["sha256"]
        for run in (q15, q17)
    )
    usb_ignores_deadline = (
        "responses=tcp.responses(seq,wire,deadline) if tcp else self.usb.responses(seq,wire)"
        in device_text
        and "def responses(self, sequence, arguments):" in debug_client_text
        and "def command_timeout(arguments):" in debug_client_text
        and "return 40.0" in debug_client_text
    )

    checks = {
        "three_runs_share_gfx_budget03_image": len({run["image_sha256"] for run in runs.values()}) == 1
        and all(run["image_sha256"] == manifest["image_sha256"] for run in runs.values()),
        "effective_watchdog_is_300_in_manifest_and_jobs": all(
            run["job"]["watchdog_s"] == manifest_watchdog == 300 for run in runs.values()
        ),
        "recorded_seconds_is_480_in_all_jobs": all(
            run["job"]["recorded_seconds"] == 480 for run in runs.values()
        ),
        "queue15_premature_return_without_deadline_or_reboot": q15["premature_return"]
        and q15["timing"]["elapsed_to_return_s"] < 300
        and q15["timing"]["last_gui_t"] == 189
        and q15["console"]["watchdog_deadline_count"] == 0
        and not q15["boot"]["host_reboot_requested"],
        "queue15_wifi_balanced_and_fault_counters_zero": q15["console"]["packets"]["direction"] == "balanced"
        and q15["console"]["packets"]["in"] == 1878
        and q15["console"]["packets"]["out"] == 2071
        and q15["console"]["tx_errors"]["by_ring"] == [0, 0, 0]
        and q15["console"]["tx_errors"]["misc"] == 0
        and q15["console"]["buffers"]["failed_allocations"] == 0
        and q15["console"]["stage6"]["dma_failures"] == 0
        and q15["console"]["queue_full_count"] == 0,
        "queue15_usb_timeout_40s_while_request_asked_80s": q15["failure"]["has_cdc_timeout"]
        and q15["failure"]["requested_texture_timeout_s"] == 80
        and q15["retries_relative"][0]["previous_request_argv"] == ["klog", "65536"]
        and abs(q15["retries_relative"][0]["elapsed_since_previous_end_s"] - 40.016) < 0.002,
        "queue15_debug_pid_changed_and_old_pid_absent_later": [
            item["pid"] for item in q15["console"]["debug"]["opened"]
        ] == [58, 158]
        and q15["console"]["debug"]["proc_snapshots"] == [
            {"t": 60, "adrenoprobed_pids": [158]},
            {"t": 150, "adrenoprobed_pids": [158]},
        ],
        "queue16_host_none_script_failure_before_transfer": q16["failure"]["has_none_script"]
        and q16["requests"]["count"] == 2
        and q16["requests"]["rows"][-1]["argv"] == ["ping"]
        and all(stage["duration_s"] < 0.001 for stage in q16["stages"]),
        "queue16_watchdog_return": q16["watchdog_return"]
        and not q16["premature_return"]
        and q16["timing"]["last_gui_t"] == 300,
        "queue17_tcp_control_closed_prematurely": q17["failure"]["has_tcp_closed"]
        and len(q17["retries_relative"]) == 1
        and q17["retries_relative"][0]["operation"] == "texture-residency"
        and abs(q17["retries_relative"][0]["elapsed_since_previous_end_s"] - 0.761) < 0.002,
        "queue17_debug_service_pid_replaced": [
            item["pid"] for item in q17["console"]["debug"]["opened"]
        ] == [58, 336]
        and q17["console"]["debug"]["proc_snapshots"] == [
            {"t": 60, "adrenoprobed_pids": [58]},
            {"t": 150, "adrenoprobed_pids": [336]},
        ],
        "queue17_usb_stayed_responsive_and_watchdog_returned": q17["watchdog_return"]
        and not q17["premature_return"]
        and q17["timing"]["last_gui_t"] == 300
        and q17["requests"]["rows"][-2]["seq"] == 24
        and q17["requests"]["rows"][-2]["argv"] == ["ping"]
        and q17["requests"]["rows"][-2]["status"] == "OK"
        and q17["requests"]["rows"][-2]["transport"] == "usb"
        and q17["requests"]["rows"][-1]["argv"] == ["window-end", "textures"]
        and q17["requests"]["rows"][-1]["status"] == "OK",
        "current_device_py_matches_recorded_jobs_and_usb_timeout_default_40s": device_matches_jobs
        and usb_ignores_deadline,
        "panic_markers_absent_in_all_three_logs": all(
            sum(run["console"]["panic_markers"].values()) == 0 for run in runs.values()
        ),
    }
    for name, passed in checks.items():
        require(passed, f"check failed: {name}")

    data = {
        "schema": "elish.transfer-reliability.queue15-17.v1",
        "scope": {
            "device_access": False,
            "git_operations": False,
            "writes_only_to": ["sprints/20261215/transfer-reliability/"],
            "output": str(OUTPUT.relative_to(ROOT)),
        },
        "image": {
            "tag": "gfx-budget03",
            "sha256": manifest["image_sha256"],
            "manifest": digest(IMAGE_MANIFEST),
            "effective_watchdog_s": manifest_watchdog,
        },
        "device_client": {
            "source": device,
            "matches_recorded_jobs": device_matches_jobs,
            "serial_transport": debug_client,
            "usb_path_ignores_call_deadline": usb_ignores_deadline,
        },
        "checks": checks,
        "runs": runs,
        "confirmed_findings": {
            "early_returns_including_queue15": ["queue11", "queue12", "queue15"],
            "early_reset_root_cause_proven": False,
            "sustained_wifi_tx_not_common_condition": True,
            "usb_request_timeout_ignored": True,
            "queue17_tcp_control_closed_during_debug_process_change": True,
            "queue16_host_dispatch_failed_before_device_task": True,
            "watchdog_controls": ["queue10", "queue13", "queue16", "queue17"],
        },
    }
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"output": str(OUTPUT.relative_to(ROOT)), "checks": checks}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
