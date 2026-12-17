import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
EVIDENCE = ROOT / ".local/gfx-hil"
OUTPUT = ROOT / "sprints/20261215/transfer-reliability"
SOURCE_MANIFEST = ROOT / ".local/images/perf-k46/perf-k46.source.sha256"
COMPILED = ROOT / ".local/review/r45-stage2-alma-a938b7df/compiled/sources/package"
ATH12K = ROOT / ".local/elish-display/b21-wifi-work/service/sources/Ath12kWifi"
GTS7 = ROOT / ".local/refs/gts7xlwifi/package"

RUNS = {
    "queue11": {
        "path": EVIDENCE / "queue11-system-install",
        "case": "device_to_host_readback_early_reset",
        "expect_readback": True,
    },
    "queue12": {
        "path": EVIDENCE / "queue12-system-install",
        "case": "device_to_host_readback_early_reset",
        "expect_readback": True,
    },
    "queue13": {
        "path": EVIDENCE / "queue13-system-install",
        "case": "host_to_device_upload_watchdog_return",
        "expect_readback": False,
    },
    "queue10": {
        "path": EVIDENCE / "queue10-side-p2-landscape/install",
        "case": "control_task_watchdog_return",
        "expect_readback": False,
        "image_boot": EVIDENCE / "queue10-side-p2-landscape/boot.log",
    },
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


def digest_file(path):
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
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as error:
            raise SystemExit(f"{path}:{number}: invalid JSON: {error}")
    return rows


def git_output(repo, *args):
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def last_match(pattern, text, flags=0):
    matches = list(re.finditer(pattern, text, flags))
    return matches[-1] if matches else None


def parse_events(events):
    gui = []
    for row in events:
        match = re.match(r"^\[c3-gui\] t=(\d+)\b", row["line"])
        if match:
            gui.append({
                "host_ns": row["host_ns"],
                "t": int(match.group(1)),
                "line": row["line"],
            })
    require(gui, "events.jsonl has no [c3-gui] sample")
    first = gui[0]
    last = gui[-1]
    return {
        "total": len(events),
        "first_host_ns": events[0]["host_ns"],
        "last_host_ns": events[-1]["host_ns"],
        "last_line": events[-1]["line"],
        "first_gui": first,
        "last_gui": last,
        "gui_t0_host_ns": first["host_ns"] - first["t"] * 1_000_000_000,
        "watchdog_deadline_in_events": any(
            "[c3-gui] watchdog deadline reached" in row["line"] for row in events
        ),
    }


def parse_boot(path):
    text = path.read_text()
    image = re.search(r"\b([0-9a-f]{64})\b", text)
    returned = re.search(r"(?m)^(\d\d:\d\d:\d\d)\s+returned\b(.*)$", text)
    lines = text.splitlines()
    return {
        "image_sha256": image.group(1) if image else None,
        "returned_wall_time": returned.group(1) if returned else None,
        "returned_line": returned.group(0) if returned else None,
        "host_reboot_requested": bool(re.search(r"\breboot\b", text, re.I)),
        "fastboot_launch_count": sum("Sending 'boot.img'" in line for line in lines),
        "usb_command_count": sum(" usb [" in line for line in lines),
    }


def parse_wifi_console(console_text, lines):
    patterns = {
        "packets": r"wifi-net: en0 address \S+, packets in (\d+) out (\d+); frames to the stack (\d+), refused (\d+)",
        "tx_errors": r"wifi-net: tx tx err (\d+) (\d+) (\d+) misc (\d+)",
        "input_stalls": r"wifi-net: input stalls (\d+), kicks (\d+), cleared after a kick (\d+), longest (\d+) s",
        "rx_no_buffer": r"wifi-net: rx no buffer (\d+), chained (\d+), longest frame (\d+)",
        "bpf": r"wifi-net: bpf on tapped (\d+) dropped (\d+)",
        "buffers": r"wifi-net: buffers live (\d+) peak (\d+) dma-alloc (\d+) failed (\d+)",
        "dma_pool": r"wifi-net: dma pool hits (\d+) misses (\d+) cached (\d+) bytes in (\d+) blocks",
        "rx_bulk": r"wifi-net: rx bulk allocations (\d+) pressure retries (\d+)",
        "stage6": r"stage 6: (\d+) MSIs, vectors ([0-9a-f]+); DMA used (\d+) peak (\d+) of (\d+), failures (\d+)",
        "link": r"link freq (\d+) rssi (-?\d+) tx ([0-9.]+) Mbps flags ([0-9a-f]+) mcs (\d+) nss (\d+) bw-code (\d+) gi (\d+)",
    }
    values = {}
    for key, pattern in patterns.items():
        match = last_match(pattern, console_text)
        require(match, f"console.log has no {key} counter")
        if key == "packets":
            values[key] = {
                "packets_in": int(match.group(1)),
                "packets_out": int(match.group(2)),
                "frames_to_stack": int(match.group(3)),
                "refused": int(match.group(4)),
            }
        elif key == "tx_errors":
            values[key] = {
                "by_ring": [int(match.group(index)) for index in range(1, 4)],
                "misc_fail": int(match.group(4)),
            }
        elif key == "input_stalls":
            values[key] = {
                "stalls": int(match.group(1)),
                "kicks": int(match.group(2)),
                "cleared_after_kick": int(match.group(3)),
                "longest_s": int(match.group(4)),
            }
        elif key == "rx_no_buffer":
            values[key] = {
                "no_buffer": int(match.group(1)),
                "chained": int(match.group(2)),
                "longest_frame": int(match.group(3)),
            }
        elif key == "bpf":
            values[key] = {
                "tapped": int(match.group(1)),
                "dropped": int(match.group(2)),
            }
        elif key == "buffers":
            values[key] = {
                "live": int(match.group(1)),
                "peak": int(match.group(2)),
                "dma_allocations": int(match.group(3)),
                "failed_allocations": int(match.group(4)),
            }
        elif key == "dma_pool":
            values[key] = {
                "hits": int(match.group(1)),
                "misses": int(match.group(2)),
                "cached_bytes": int(match.group(3)),
                "cached_blocks": int(match.group(4)),
            }
        elif key == "rx_bulk":
            values[key] = {
                "allocations": int(match.group(1)),
                "pressure_retries": int(match.group(2)),
            }
        elif key == "stage6":
            values[key] = {
                "msis": int(match.group(1)),
                "vectors_hex": match.group(2),
                "dma_used": int(match.group(3)),
                "dma_peak": int(match.group(4)),
                "dma_limit": int(match.group(5)),
                "dma_failures": int(match.group(6)),
            }
        elif key == "link":
            values[key] = {
                "freq_mhz": int(match.group(1)),
                "rssi_dbm": int(match.group(2)),
                "rate_mbps": float(match.group(3)),
                "flags_hex": match.group(4),
                "mcs": int(match.group(5)),
                "nss": int(match.group(6)),
                "bandwidth_code": int(match.group(7)),
                "guard_interval": int(match.group(8)),
            }

    gui_timeline = []
    for number, line in enumerate(lines, 1):
        match = re.match(r"^\[c3-gui\] t=(\d+)\b", line)
        if match:
            gui_timeline.append((number, int(match.group(1))))

    drops = []
    for number, line in enumerate(lines, 1):
        if "a frame was dropped (queue full)" not in line:
            continue
        before = [value for row, value in gui_timeline if row < number]
        after = [value for row, value in gui_timeline if row > number]
        drops.append({
            "line": number,
            "text": line,
            "previous_gui_t": before[-1] if before else None,
            "next_gui_t": after[0] if after else None,
        })

    packets = values["packets"]
    direction = (
        "device_to_host"
        if packets["packets_out"] > packets["packets_in"] * 2
        else "host_to_device"
        if packets["packets_in"] > packets["packets_out"] * 2
        else "balanced"
    )
    values["direction"] = direction
    values["queue_full_log_count"] = len(drops)
    values["queue_full_occurrences"] = drops
    values["watchdog_deadline_reached"] = any(
        "[c3-gui] watchdog deadline reached" in line for line in lines
    )
    values["panic_markers"] = {
        name: len(pattern.findall(console_text))
        for name, pattern in PANIC_PATTERNS.items()
    }
    values["driver_faults_absent_at_last_sample"] = (
        all(value == 0 for value in values["tx_errors"]["by_ring"])
        and values["tx_errors"]["misc_fail"] == 0
        and values["input_stalls"]["stalls"] == 0
        and values["rx_no_buffer"]["no_buffer"] == 0
        and values["buffers"]["failed_allocations"] == 0
        and values["stage6"]["dma_failures"] == 0
    )
    return values


def parse_install(path, run_id, timing, job):
    if not path.exists():
        return None
    text = path.read_text()
    events = []
    for line in text.splitlines():
        if not line.startswith("{"):
            break
        events.append(json.loads(line))

    result = {
        "event_counts": {},
        "failure_has_timeout": "TimeoutError" in text and "recv_record" in text,
        "failure_has_signature_rejection": "installed=0" in text and "0xe8008019" in text,
    }
    for event in events:
        name = event["event"]
        result["event_counts"][name] = result["event_counts"].get(name, 0) + 1

    epoch_origin_ns = None
    if all(key in timing for key in ("boot_start_ns", "returned_ns")) and job and "ended_ns" in job:
        epoch_origin_ns = job["ended_ns"] - (timing["returned_ns"] - timing["boot_start_ns"])

    def relative_host_s(event):
        if epoch_origin_ns is None:
            return None
        return round((event["time"] * 1_000_000_000 - epoch_origin_ns) / 1_000_000_000, 6)

    if run_id in ("queue11", "queue12"):
        readback = next(event for event in events if event["event"] == "readback")
        checked = [event for event in events if event["event"] == "checked"]
        require(checked, f"{run_id}: no checked events")
        bytes_checked = [event["bytes"] for event in checked]
        require(
            all(left < right for left, right in zip(bytes_checked, bytes_checked[1:])),
            f"{run_id}: checked bytes are not strictly increasing",
        )
        first = checked[0]
        last = checked[-1]
        duration = last["time"] - readback["time"]
        confirmed = last["bytes"] - readback["offset"]
        result["readback"] = {
            "offset": readback["offset"],
            "end": readback["end"],
            "start_host_s": relative_host_s(readback),
            "first_checked": first["bytes"],
            "first_checked_host_s": relative_host_s(first),
            "last_checked": last["bytes"],
            "last_checked_host_s": relative_host_s(last),
            "checked_count": len(checked),
            "confirmed_since_start": confirmed,
            "confirmed_mib": round(confirmed / 1024**2, 3),
            "remaining_to_end": readback["end"] - last["bytes"],
            "duration_s": round(duration, 6),
            "confirmed_mib_per_s": round(confirmed / 1024**2 / duration, 3),
            "complete": False,
            "failure_is_host_timeout": result["failure_has_timeout"],
        }
    elif run_id == "queue13":
        samples = [event for event in events if event["event"] == "sampled"]
        require(len(samples) == 2, "queue13: expected two sampled events")
        for sample in samples:
            require(
                sample["blocks"] * 65536 == sample["bytes"],
                "queue13: sampled block arithmetic mismatch",
            )
        acknowledged = [event for event in events if event["event"] == "acknowledged"]
        transfer = next(event for event in events if event["event"] == "transfer")
        result["sampled_readback"] = {
            "events": [
                {
                    "size": event["size"],
                    "bytes": event["bytes"],
                    "blocks": event["blocks"],
                    "block_size": 65536,
                    "host_s": relative_host_s(event),
                }
                for event in samples
            ],
            "total_bytes": sum(event["bytes"] for event in samples),
            "total_blocks": sum(event["blocks"] for event in samples),
            "total_mib": round(sum(event["bytes"] for event in samples) / 1024**2, 3),
            "complete": True,
        }
        tail_start = transfer["offset"]
        require(acknowledged[0]["start"] == tail_start, "queue13: upload tail does not start at transfer offset")
        require(acknowledged[-1]["end"] == transfer["size"], "queue13: upload tail does not reach transfer size")
        require(
            all(left["end"] == right["start"] for left, right in zip(acknowledged, acknowledged[1:])),
            "queue13: upload tail segments are not contiguous",
        )
        result["upload_tail"] = {
            "offset": tail_start,
            "size": transfer["size"],
            "covered_bytes": sum(event["end"] - event["start"] for event in acknowledged),
            "segments": len(acknowledged),
            "contiguous": True,
            "complete": True,
        }
        result["failure_is_signature_rejection"] = result["failure_has_signature_rejection"]
    return result


def parse_requests(path):
    rows = load_json_lines(path)
    return {
        "count": len(rows),
        "statuses": {
            status: sum(row.get("status") == status for row in rows)
            for status in sorted({row.get("status") for row in rows})
        },
        "last_commands": [row["argv"][0] for row in rows[-5:]],
        "host_ns_first": rows[0].get("start_ns"),
        "sha256": digest_file(path)["sha256"],
    }


def analyze_run(run_id, spec):
    path = spec["path"]
    require(path.is_dir(), f"missing evidence directory: {path}")
    files = {}
    for name in (
        "result.json",
        "timing.json",
        "boot.log",
        "console.log",
        "events.jsonl",
        "install.log",
        "requests.jsonl",
    ):
        candidate = path / name
        if candidate.exists():
            files[name] = digest_file(candidate)
    for required in ("timing.json", "boot.log", "console.log", "events.jsonl", "requests.jsonl"):
        require(required in files, f"{run_id}: missing {required}")

    timing = load_json(path / "timing.json")
    events = load_json_lines(path / "events.jsonl")
    event_info = parse_events(events)
    boot = parse_boot(path / "boot.log")
    if spec.get("image_boot"):
        boot["image_sha256"] = parse_boot(spec["image_boot"])["image_sha256"]
    job = None
    if "result.json" in files:
        job = load_json(path / "result.json")["job"]

    console_text = (path / "console.log").read_text()
    console_lines = console_text.splitlines()
    wifi = parse_wifi_console(console_text, console_lines)
    install = parse_install(path / "install.log", run_id, timing, job)
    requests = parse_requests(path / "requests.jsonl")

    require(
        event_info["last_line"].strip() in {line.strip() for line in console_lines},
        f"{run_id}: last timestamped event is absent from console.log",
    )
    console_last_gui = re.findall(r"^\[c3-gui\] t=(\d+)\b", console_text, re.M)
    require(
        not console_last_gui or int(console_last_gui[-1]) == event_info["last_gui"]["t"],
        f"{run_id}: GUI t sample disagrees between console and events",
    )

    origin_ns = timing.get("boot_start_ns", timing.get("resumed_ns"))
    origin_kind = "boot_start_ns" if "boot_start_ns" in timing else "resumed_ns"
    require(origin_ns is not None, f"{run_id}: timing has no origin")
    returned_ns = timing.get("returned_ns")
    require(returned_ns is not None, f"{run_id}: timing has no returned_ns")
    elapsed_return = (returned_ns - origin_ns) / 1_000_000_000
    last_event_elapsed = (event_info["last_host_ns"] - origin_ns) / 1_000_000_000
    silence_before_return = (returned_ns - event_info["last_host_ns"]) / 1_000_000_000
    require(silence_before_return >= 0, f"{run_id}: returned_ns precedes last event")

    watchdog_s = job.get("watchdog") if job else None
    recovery = job.get("recovery") if job else None
    if watchdog_s is not None:
        require(job.get("seconds") == watchdog_s, f"{run_id}: job seconds and watchdog differ")
    returned_before_watchdog = (
        elapsed_return < watchdog_s if watchdog_s is not None else None
    )
    premature = (
        recovery == "returned"
        and returned_before_watchdog is True
        and not wifi["watchdog_deadline_reached"]
        and not boot["host_reboot_requested"]
    )

    if install and "readback" in install:
        readback = install["readback"]
        readback["last_checked_to_last_event_s"] = round(
            last_event_elapsed - readback["last_checked_host_s"], 6
        )
        readback["last_checked_to_return_s"] = round(
            elapsed_return - readback["last_checked_host_s"], 6
        )
        readback["last_event_to_return_s"] = round(silence_before_return, 6)

    return {
        "run_id": run_id,
        "case": spec["case"],
        "evidence_dir": str(path.relative_to(ROOT)),
        "image_sha256": (job.get("sha256") if job else None) or boot["image_sha256"],
        "tag": job.get("tag") if job else "gfx-upstream01",
        "job": {
            "state": job.get("state") if job else None,
            "active_s": job.get("active_s") if job else None,
            "watchdog_s": watchdog_s,
            "recovery": recovery,
            "early": job.get("early") if job else None,
            "problems": job.get("problems") if job else None,
        },
        "timing": {
            "origin_kind": origin_kind,
            "origin_ns": origin_ns,
            "boot_start_ns": timing.get("boot_start_ns"),
            "boot_ok_ns": timing.get("boot_ok_ns"),
            "usb_ready_ns": timing.get("usb_ready_ns"),
            "returned_ns": returned_ns,
            "elapsed_to_return_s": round(elapsed_return, 6),
            "last_event_elapsed_s": round(last_event_elapsed, 6),
            "silence_before_return_s": round(silence_before_return, 6),
            "returned_before_configured_watchdog": returned_before_watchdog,
        },
        "boot": boot,
        "events": {
            "total": event_info["total"],
            "last_line": event_info["last_line"],
            "last_gui_t": event_info["last_gui"]["t"],
            "last_gui_host_ns": event_info["last_gui"]["host_ns"],
            "gui_t0_host_ns_estimate": event_info["gui_t0_host_ns"],
            "watchdog_deadline_in_events": event_info["watchdog_deadline_in_events"],
        },
        "console": {
            "lines": len(console_lines),
            "last_line": console_lines[-1],
            "watchdog_deadline_reached": wifi["watchdog_deadline_reached"],
        },
        "premature_return_during_silence": premature,
        "install": install,
        "requests": requests,
        "wifi": wifi,
        "files": files,
    }


def source_audit():
    require(SOURCE_MANIFEST.exists(), "missing kernel source manifest")
    manifest = {}
    for line in SOURCE_MANIFEST.read_text().splitlines():
        match = re.match(r"^([0-9a-f]{64})\s+(.+)$", line)
        if match:
            manifest[match.group(2).strip()] = match.group(1)
    keys = (
        "package/T970WifiNet.cpp",
        "package/T970WifiStack.cpp",
        "package/T970Ath11k.c",
        "package/T970WifiProbe.cpp",
    )
    compiled = {}
    for key in keys:
        require(key in manifest, f"manifest missing {key}")
        path = COMPILED / Path(key).name
        require(path.exists(), f"missing compiled source {path}")
        entry = digest_file(path)
        entry["manifest_sha256"] = manifest[key]
        entry["matches_manifest"] = entry["sha256"] == manifest[key]
        require(entry["matches_manifest"], f"compiled source differs from manifest: {path}")
        compiled[key] = entry

    references = {}
    for label, path in {
        "gts7xlwifi/T970WifiNet.cpp": GTS7 / "T970WifiNet.cpp",
        "gts7xlwifi/T970WifiStack.cpp": GTS7 / "T970WifiStack.cpp",
        "gts7xlwifi/T970Ath11k.c": GTS7 / "T970Ath11k.c",
        "Ath12kWifi/src/nw_mainline.c": ATH12K / "src/nw_mainline.c",
        "Ath12kWifi/src/nw_netdev.c": ATH12K / "src/nw_netdev.c",
        "Ath12kWifi/src/nw_net.c": ATH12K / "src/nw_net.c",
        "Ath12kWifi/shim/src/lx_rt.c": ATH12K / "shim/src/lx_rt.c",
        "Ath12kWifi/shim/include/lx.h": ATH12K / "shim/include/lx.h",
    }.items():
        require(path.exists(), f"missing reference source {path}")
        references[label] = digest_file(path)

    net_text = (COMPILED / "T970WifiNet.cpp").read_text()
    netdev_text = (ATH12K / "src/nw_netdev.c").read_text()
    net_reference_text = (ATH12K / "src/nw_net.c").read_text()
    mainline_text = (ATH12K / "src/nw_mainline.c").read_text()
    findings = {
        "compiled_has_async_bpf_tap": "void tap_drain(" in net_text
        and "thread_call_enter(gTapCall)" in net_text,
        "compiled_has_chunked_rx_copy": "for (mbuf_t n = m; n; n = mbuf_next(n))" in net_text
        and "const size_t take =" in net_text,
        "compiled_drop_log_conflates_tx_errors": 'if (nw_wifi_tx_packet(m, length, mbuf_read, mbuf_release)) log(6, "wifi-net: a frame was dropped (queue full)")'
        in net_text,
        "reference_has_64_work_budget": "budget < 64" in netdev_text,
        "reference_has_2ms_napi_deadline": "lx_now_ms() + 2;" in net_reference_text,
        "reference_has_buffer_failure_counter": "allocation_failures" in net_reference_text,
        "reference_has_transmit_work_budget": "budget < 64" in mainline_text,
    }
    require(findings["compiled_has_async_bpf_tap"], "compiled source lacks asynchronous BPF tap")
    require(findings["compiled_has_chunked_rx_copy"], "compiled source lacks chunked RX copy")
    require(
        findings["compiled_drop_log_conflates_tx_errors"],
        "compiled TX drop log differs from expected source",
    )
    for key in (
        "reference_has_64_work_budget",
        "reference_has_2ms_napi_deadline",
        "reference_has_buffer_failure_counter",
        "reference_has_transmit_work_budget",
    ):
        require(findings[key], f"Ath12kWifi static finding changed: {key}")
    return {
        "manifest": digest_file(SOURCE_MANIFEST),
        "compiled_sources": compiled,
        "reference_sources": references,
        "compiled_findings": findings,
        "reference_revisions": {
            "Ath12kWifi_head": git_output(ATH12K, "rev-parse", "HEAD"),
            "Ath12kWifi_fix_wake_branch": git_output(
                ATH12K, "rev-parse", "origin/fix/wifi-wake-reconnect"
            ),
            "gts7xlwifi_head": git_output(GTS7.parent, "rev-parse", "HEAD"),
        },
    }


def verify(runs, sources):
    image_shas = {run["image_sha256"] for run in runs.values()}
    require(len(image_shas) == 1 and None not in image_shas, "four runs do not share one image hash")
    q10, q11, q12, q13 = (runs[key] for key in ("queue10", "queue11", "queue12", "queue13"))

    for run, gap_range in ((q11, (15, 25)), (q12, (15, 25))):
        require(run["premature_return_during_silence"], f"{run['run_id']}: return was not premature during silence")
        require(run["job"]["recovery"] == "returned", f"{run['run_id']}: recovery is not returned")
        require(run["timing"]["returned_before_configured_watchdog"], f"{run['run_id']}: did not return before host watchdog")
        require(not run["boot"]["host_reboot_requested"], f"{run['run_id']}: host reboot was requested")
        require(not run["wifi"]["watchdog_deadline_reached"], f"{run['run_id']}: deadline marker exists")
        require(gap_range[0] <= run["timing"]["silence_before_return_s"] <= gap_range[1], f"{run['run_id']}: return gap outside expected freeze window")
        require(run["wifi"]["direction"] == "device_to_host", f"{run['run_id']}: direction mismatch")
        require(run["wifi"]["driver_faults_absent_at_last_sample"], f"{run['run_id']}: last Wi-Fi counters contain faults")
        require(sum(run["wifi"]["panic_markers"].values()) == 0, f"{run['run_id']}: panic marker exists")
        readback = run["install"]["readback"]
        require(not readback["complete"], f"{run['run_id']}: readback unexpectedly complete")
        require(readback["failure_is_host_timeout"], f"{run['run_id']}: failure is not host timeout")
        require(readback["last_checked_to_last_event_s"] > 0, f"{run['run_id']}: console stopped before last check")
        require(readback["last_event_to_return_s"] > 10, f"{run['run_id']}: no silent return gap")

    require(q11["install"]["readback"]["confirmed_since_start"] == 772276224, "queue11 readback bytes changed")
    require(q11["install"]["readback"]["checked_count"] == 24, "queue11 checked count changed")
    require(q11["job"]["watchdog_s"] == 480, "queue11 watchdog changed")
    require(q11["wifi"]["queue_full_log_count"] == 1, "queue11 queue-full count changed")
    require(q11["wifi"]["queue_full_occurrences"][0]["previous_gui_t"] == 192, "queue11 drop position changed")
    require(q11["wifi"]["queue_full_occurrences"][0]["next_gui_t"] == 195, "queue11 drop position changed")

    require(q12["install"]["readback"]["offset"] == 772276224, "queue12 readback offset changed")
    require(q12["install"]["readback"]["confirmed_since_start"] == 704905216, "queue12 readback bytes changed")
    require(q12["install"]["readback"]["checked_count"] == 22, "queue12 checked count changed")
    require(q12["job"]["watchdog_s"] == 480, "queue12 watchdog changed")
    require(q12["wifi"]["queue_full_log_count"] == 0, "queue12 queue-full count changed")

    require(q13["job"]["recovery"] == "watchdog", "queue13 recovery is not watchdog")
    require(q13["wifi"]["watchdog_deadline_reached"], "queue13 has no watchdog deadline marker")
    require(q13["wifi"]["direction"] == "host_to_device", "queue13 direction mismatch")
    require(q13["wifi"]["driver_faults_absent_at_last_sample"], "queue13 last Wi-Fi counters contain faults")
    require(q13["install"]["sampled_readback"]["total_bytes"] == 18612224, "queue13 sampled bytes changed")
    require(q13["install"]["sampled_readback"]["total_blocks"] == 284, "queue13 sampled blocks changed")
    require(q13["install"]["sampled_readback"]["total_mib"] == 17.75, "queue13 sampled MiB changed")
    require(q13["install"]["upload_tail"]["covered_bytes"] == 1575783076, "queue13 upload bytes changed")
    require(q13["install"]["upload_tail"]["segments"] == 47, "queue13 upload segments changed")
    require(q13["install"]["failure_is_signature_rejection"], "queue13 signature rejection marker missing")

    require(q10["install"] is None, "queue10 unexpectedly has install.log")
    require(q10["wifi"]["watchdog_deadline_reached"], "queue10 has no watchdog deadline marker")
    require(q10["wifi"]["direction"] == "host_to_device", "queue10 direction mismatch")
    require(q10["wifi"]["driver_faults_absent_at_last_sample"], "queue10 last Wi-Fi counters contain faults")
    require(q10["requests"]["count"] == 4, "queue10 request count changed")
    require(q13["timing"]["silence_before_return_s"] > 20, "queue13 watchdog return gap changed")
    require(q10["timing"]["silence_before_return_s"] > 20, "queue10 watchdog return gap changed")
    require(sources["compiled_findings"]["compiled_drop_log_conflates_tx_errors"], "source audit failed")
    revisions = sources["reference_revisions"]
    require(revisions["Ath12kWifi_head"].startswith("28de7b91d7a8"), "Ath12kWifi reference revision changed")
    require(
        revisions["Ath12kWifi_fix_wake_branch"].startswith("f087c7d"),
        "Ath12kWifi wake branch revision changed",
    )
    require(revisions["gts7xlwifi_head"].startswith("88b34f97100a"), "gts7xlwifi reference revision changed")

    return {
        "one_image_for_four_runs": True,
        "queue11_premature_return_during_silence": True,
        "queue12_premature_return_during_silence": True,
        "queue11_readback_bytes_verified": 772276224,
        "queue12_readback_bytes_verified": 704905216,
        "queue13_sampled_readback_bytes_verified": 18612224,
        "queue13_signature_rejection_verified": True,
        "queue10_watchdog_control_verified": True,
        "host_reboot_absent_in_queue11_queue12": True,
        "driver_fault_counters_zero_at_last_sample_all_runs": True,
        "compiled_sources_match_manifest": True,
    }


def build_report(data):
    q10, q11, q12, q13 = (data["runs"][key] for key in ("queue10", "queue11", "queue12", "queue13"))
    sources = data["sources"]
    manifest = sources["manifest"]
    compiled = sources["compiled_sources"]
    lines = [
        "# EDB2 TCP 大容量回传提前复位证据核查",
        "",
        "## 证据版本",
        f"- 镜像 SHA-256 为 `{q11['image_sha256']}`，四轮记录一致。",
        f"- 内核源码清单 `{manifest['path']}` 共 {manifest['bytes']} 字节，SHA-256 为 `{manifest['sha256']}`。",
    ]
    for key in (
        "package/T970WifiNet.cpp",
        "package/T970WifiStack.cpp",
        "package/T970Ath11k.c",
        "package/T970WifiProbe.cpp",
    ):
        entry = compiled[key]
        lines.append(
            f"- 编译输入 `{key}` 为 `{entry['sha256']}`，与清单一致。"
        )
    for name in ("queue11", "queue12", "queue13", "queue10"):
        run = data["runs"][name]
        fingerprints = []
        for file_name in ("console.log", "install.log", "result.json", "timing.json"):
            entry = run["files"].get(file_name)
            if entry:
                fingerprints.append(f"`{file_name}` `{entry['sha256']}`")
        lines.append(f"- {name}：{'，'.join(fingerprints)}。")

    lines.extend(["", "## 时间线与回传量"])
    for run in (q11, q12):
        rb = run["install"]["readback"]
        lines.extend([
            f"- {run['run_id']}：任务持续 `{run['timing']['elapsed_to_return_s']:.3f}` 秒，早于配置的 `{run['job']['watchdog_s']}` 秒主机看门狗，恢复标记为 `{run['job']['recovery']}`。`boot.log` 中没有 `reboot` 请求。",
            f"- {run['run_id']}：最后带主机时间戳的记录为 `[c3-gui] t={run['events']['last_gui_t']}`，发生在启动后 `{run['timing']['last_event_elapsed_s']:.3f}` 秒。此后到设备返回 fastboot 间隔 `{run['timing']['silence_before_return_s']:.3f}` 秒，期间没有新的主机时间戳记录。控制台没有 panic、data abort、assert 或看门狗到期记录。",
            f"- {run['run_id']}：`readback` 区间为 `{rb['offset']}` 至 `{rb['end']}`。本段从 `{rb['offset']}` 起连续确认 `{rb['confirmed_since_start']:,}` 字节（`{rb['confirmed_mib']:.3f}` MiB），共 {rb['checked_count']} 次 `checked`，用时 `{rb['duration_s']:.3f}` 秒，末次确认位于启动后 `{rb['last_checked_host_s']:.3f}` 秒。",
            f"- {run['run_id']}：末次 `checked` 之后设备继续输出 `{rb['last_checked_to_last_event_s']:.3f}` 秒，距返回 fastboot `{rb['last_checked_to_return_s']:.3f}` 秒。`install.log` 以主机 `recv_record` 超时和 `TimeoutError` 结束。",
        ])
    lines.extend([
        f"- queue13：开始时抽样 `{q13['install']['sampled_readback']['events'][0]['bytes']:,}` 字节，上传尾段 {q13['install']['upload_tail']['covered_bytes']:,} 字节完成后再次抽样 `{q13['install']['sampled_readback']['events'][1]['bytes']:,}` 字节，两次合计 `{q13['install']['sampled_readback']['total_bytes']:,}` 字节（`{q13['install']['sampled_readback']['total_mib']}` MiB）。随后系统以 `0xe8008019` 拒绝签名并返回 `installed=0`。",
        f"- queue13：最后事件是 `[c3-gui] watchdog deadline reached`，发生在启动后 `{q13['timing']['last_event_elapsed_s']:.3f}` 秒，设备在 `{q13['timing']['elapsed_to_return_s']:.3f}` 秒返回，恢复标记为 `{q13['job']['recovery']}`。",
        f"- queue10 install：没有 `install.log`，仅有 {q10['requests']['count']} 条 USB 请求。最后事件为 `[c3-gui] t={q10['events']['last_gui_t']}` 和看门狗到期记录，任务记录在 `{q10['timing']['elapsed_to_return_s']:.3f}` 秒返回。",
    ])

    lines.extend(["", "## 末次无线计数"])
    for run in (q11, q12, q13, q10):
        wifi = run["wifi"]
        packets = wifi["packets"]
        buffers = wifi["buffers"]
        stage6 = wifi["stage6"]
        drop = wifi["queue_full_log_count"]
        drop_text = "无"
        if drop:
            occurrence = wifi["queue_full_occurrences"][0]
            drop_text = f"{drop} 次，位于 `t={occurrence['previous_gui_t']}` 与 `t={occurrence['next_gui_t']}` 之间"
        lines.append(
            f"- {run['run_id']}：packets in `{packets['packets_in']:,}`，out `{packets['packets_out']:,}`，方向 `{wifi['direction']}`。末次统计 `tx err` 三个环均为 0，`misc 0`，`input stalls 0`，`rx no buffer 0`，BPF dropped `{wifi['bpf']['dropped']:,}`。"
        )
        lines.append(
            f"- {run['run_id']}：buffers live `{buffers['live']:,}`，peak `{buffers['peak']:,}`，dma-alloc `{buffers['dma_allocations']:,}`，failed `{buffers['failed_allocations']}`。DMA used `{stage6['dma_used']:,}`，peak `{stage6['dma_peak']:,}`，上限 `{stage6['dma_limit']:,}`，failures `{stage6['dma_failures']}`。`a frame was dropped (queue full)` 记录：{drop_text}。"
        )

    lines.extend([
        "",
        "## 源码核对",
        "- 精确编译的 `T970WifiNet.cpp` 已包含异步 BPF 复制与延迟释放，`tap_queue` 通过 `thread_call_enter(gTapCall)` 调度 `tap_drain`。",
        "- 精确编译的 `T970WifiNet.cpp` 已按每个 mbuf 的实际剩余容量复制接收帧，不存在整帧长度写入首个 mbuf 的跨边界复制路径。",
        "- `T970WifiNet.cpp` 中所有 `nw_wifi_tx_packet()` 失败都会打印 `wifi-net: a frame was dropped (queue full)`。该日志无法区分 256 项队列满、512 KiB 字节上限、链路状态变化、参数错误与内存分配失败。",
        f"- 本镜像未编译 `Ath12kWifi` 源码。另行核对 `Ath12kWifi` 工作区 `{sources['reference_revisions']['Ath12kWifi_head'][:12]}` 的 `nw_mainline.c`、`nw_netdev.c`、`nw_net.c` 与 `lx_rt.c`，工作项调度有 64 项和 2 ms 截止，缓冲池包含失败统计，没有从静态路径确认与本次时刻对应的必然死循环或锁循环。",
        f"- 另核对后续参考 `gts7xlwifi` `{sources['reference_revisions']['gts7xlwifi_head'][:12]}` 与 `Ath12kWifi` 分支 `origin/fix/wifi-wake-reconnect` `{sources['reference_revisions']['Ath12kWifi_fix_wake_branch'][:12]}`。分支差异包含共享缓冲元数据移至堆对象、扫描通道与休眠网络年龄处理，相关源码未编译进本镜像，静态核对没有找到可直接证明本次停机的修复。",
        "",
        "## 归因边界",
        f"- queue11、queue12 的无线计数均以设备发出为主，out 与 in 分别约为 {q11['wifi']['packets']['packets_out'] / q11['wifi']['packets']['packets_in']:.0f} 倍和 {q12['wifi']['packets']['packets_out'] / q12['wifi']['packets']['packets_in']:.0f} 倍。两轮回传分别持续 {q11['install']['readback']['duration_s']:.3f} 秒和 {q12['install']['readback']['duration_s']:.3f} 秒后，整个控制台停止输出，随后分别静默 {q11['timing']['silence_before_return_s']:.3f} 秒和 {q12['timing']['silence_before_return_s']:.3f} 秒并提前返回 fastboot。该时间线说明主机 `recv_record` 超时发生在设备停止之后。",
        f"- queue11、queue12 均未达到 {q11['job']['watchdog_s']} 秒主机看门狗，`boot.log` 没有主机 `reboot` 请求，末次无线计数器没有 DMA、缓冲区、输入停顿或驱动 TX 错误。证据最符合整机停顿后 APSS 硬件看门狗复位，现场没有提供 APSS 复位原因寄存器原始读数。",
        f"- queue13 与 queue10 的设备发出比例很低，均持续运行到 `[c3-gui] watchdog deadline reached`，并在该记录后 {q13['timing']['silence_before_return_s']:.3f} 秒与 {q10['timing']['silence_before_return_s']:.3f} 秒由看门狗流程归还。两轮均在看门狗流程完成后返回。",
        "- queue11 出现 1 次 `queue full` 日志，queue12 没有同类日志而同样停机，该日志不能作为根因证据。queue11 的失败点位于 `t=192` 至 `t=195`，与停机窗口一致。",
        "- 当前证据将问题定位在持续大流量 Wi-Fi 回传期间的整机停顿。无线 TX 路径内部的具体锁、循环或硬件状态没有得到现场寄存器或修改后真机复测确认，本报告不给出未经证实的确定缺陷归因。",
        "",
        "## 复核方式",
        "运行 `python3 -B scripts/wsl/performance/wifi/analyze_transfer.py`。程序只读取上述 `.local/gfx-hil` 原始记录与 `.local` 源码副本，只写入 `sprints/20261215/transfer-reliability/evidence.json` 与 `report.md`，重复运行得到相同内容。",
        "",
    ])
    return "\n".join(lines)


def main():
    runs = {run_id: analyze_run(run_id, spec) for run_id, spec in RUNS.items()}
    sources = source_audit()
    checks = verify(runs, sources)
    data = {
        "schema": 1,
        "scope": {
            "read_only_evidence": True,
            "device_access": False,
            "writes_only_to": [
                "scripts/wsl/performance/wifi/",
                "sprints/20261215/transfer-reliability/",
            ],
        },
        "verification": checks,
        "runs": runs,
        "comparison": {
            "early_reset_runs": ["queue11", "queue12"],
            "watchdog_return_controls": ["queue13", "queue10"],
            "early_reset_common": {
                "direction": "device_to_host",
                "last_silence_before_return_s": [
                    round(runs["queue11"]["timing"]["silence_before_return_s"], 3),
                    round(runs["queue12"]["timing"]["silence_before_return_s"], 3),
                ],
                "host_watchdog_not_reached": True,
                "host_reboot_requested": False,
                "panic_markers": 0,
                "driver_fault_counters_zero_at_last_sample": True,
            },
            "control_watchdog_gap_s": {
                "queue13": round(runs["queue13"]["timing"]["silence_before_return_s"], 3),
                "queue10": round(runs["queue10"]["timing"]["silence_before_return_s"], 3),
            },
            "diagnosis": {
                "device_wide_stall_during_sustained_wifi_tx": True,
                "exact_internal_root_cause_proven": False,
                "ruled_out_by_available_counters": [
                    "host_readback_timeout_as_primary_cause",
                    "configured_480s_host_watchdog",
                    "host_reboot_request",
                    "software_dma_allocation_failure",
                    "software_buffer_allocation_failure",
                    "driver_reported_input_or_tx_error_at_last_sample",
                ],
                "unresolved": [
                    "specific_tx_lock_or_loop",
                    "wireless_firmware_or_pcie_state_at_stop",
                    "apss_watchdog_reset_reason_register",
                ],
            },
            "source_review": {
                "async_bpf_tap_already_in_compiled_image": sources["compiled_findings"]["compiled_has_async_bpf_tap"],
                "chunked_rx_copy_already_in_compiled_image": sources["compiled_findings"]["compiled_has_chunked_rx_copy"],
                "queue_full_log_is_ambiguous": sources["compiled_findings"]["compiled_drop_log_conflates_tx_errors"],
                "proven_source_fix_available": False,
            },
        },
        "sources": sources,
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    evidence_path = OUTPUT / "evidence.json"
    report_path = OUTPUT / "report.md"
    evidence_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    report_path.write_text(build_report(data))
    print(json.dumps({
        "evidence": str(evidence_path.relative_to(ROOT)),
        "report": str(report_path.relative_to(ROOT)),
        "verification": checks,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
