import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
HIL = ROOT / "scripts/elish-hil"
if str(HIL) not in sys.path:
    sys.path.insert(0, str(HIL))

import performance


SCHEMA = "elish.gpu.analysis.v1"
SUBMIT_PHASES = (
    ("buffer_validation", "NativeAdrenoSubmit::submit phase 0 to 1"),
    ("sweep_and_refs", "NativeAdrenoSubmit::submit phase 1 to 2"),
    ("wc_reassert_audit", "NativeAdrenoSubmit::submit phase 2 to 3"),
    ("publish_mapped", "NativeAdrenoSubmit::submit phase 3 to 4"),
    ("ring_select_and_ib_copy", "NativeAdrenoSubmit::submit phase 4 to 5"),
    ("context_vm_and_ring_write", "NativeAdrenoSubmit::submit phase 5 to 6"),
)


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def counter_dict(values):
    return dict(sorted((str(key), count) for key, count in Counter(values).items()))


def frame_report(scan, name):
    stream = scan["streams"].get(name)
    if not stream:
        return None
    intervals = stream["intervals"]
    rated = stream["rated"]
    slow = stream["slow"]
    missed = stream["missed"]
    classifiable = stream["perfdog_classifiable"]
    return {
        "fps": stream["fps"],
        "intervals": len(intervals),
        "scope": "application_completions" if name == "app" else name + "_global",
        "attributed_to_target_pid": name == "app",
        "interval_us": performance.stats_block(intervals, "us"),
        "rated_intervals": rated,
        "slow_frames": slow,
        "slow_pct": performance.percent(slow, len(intervals)),
        "missed_refreshes": missed,
        "missed_refresh_pct": performance.percent(missed, len(intervals) + missed),
        "recovery_intervals": stream["recoveries"],
        "max_consecutive_slow_intervals": stream["max_slow_run"],
        "consecutive_slow_sequences_ge2": stream["slow_sequences_ge2"],
        "perfdog": {
            "classifiable_intervals": classifiable,
            "unclassified_intervals": stream["perfdog_unclassified"],
            "jank": stream["perfdog_jank"],
            "jank_pct": performance.percent(stream["perfdog_jank"], classifiable),
            "big_jank": stream["perfdog_big_jank"],
            "big_jank_pct": performance.percent(stream["perfdog_big_jank"], classifiable),
        },
    }


def resolve_process(samples):
    if not samples:
        raise ValueError("选中窗口没有样本")
    pids = Counter(sample.get("pid") for sample in samples)
    if len(pids) != 1:
        values = sorted(str(pid) for pid in pids)
        raise ValueError("选中样本包含多个进程 PID: " + ", ".join(values) + "，请使用 --pid 指定目标进程")
    pid = next(iter(pids))
    if not isinstance(pid, int) or pid <= 0:
        raise ValueError("选中样本缺少有效进程 PID")
    return pid


def completion_report(samples, first, end, source, target_pid, interval_endpoints):
    common = {
        "completion_source": "app",
        "pid": target_pid,
        "flags": {},
        "gpu_us": None,
        "queue_us": None,
        "draws": None,
    }
    if source not in ("primary", "app"):
        return {
            **common,
            "status": "unavailable_for_source",
            "reason": source + " 流不包含应用完成事件",
            "count": 0,
            "unique_completion_timestamps": 0,
            "raw_records": 0,
            "outside_window_excluded": 0,
            "cross_process_excluded": 0,
            "duplicate_records_excluded": 0,
            "processes": {},
            "interval_endpoints": 0,
            "interval_endpoints_missing_from_completions": 0,
            "completions_without_interval_endpoint": 0,
        }
    records = {}
    raw_records = outside_window = cross_process = duplicates = 0
    for sample in samples:
        sample_pid = sample.get("pid")
        for item in sample.get("present", []):
            raw_records += 1
            if sample_pid != target_pid:
                cross_process += 1
                continue
            stamp = item.get("t_us")
            if stamp is None or stamp < first or (end is not None and stamp >= end):
                outside_window += 1
                continue
            payload = tuple(item.get(key) for key in ("flags", "gpu_us", "queue_us", "draws"))
            key = (sample_pid, stamp)
            previous = records.get(key)
            if previous is not None:
                if previous != payload:
                    raise ValueError("同一进程的完成事件时间戳重复且内容冲突: " + str(stamp))
                duplicates += 1
                continue
            records[key] = payload
    ordered = sorted(records.items(), key=lambda item: item[0][1])
    values = {"gpu_us": [], "queue_us": [], "draws": []}
    flags = []
    for (_, _), payload in ordered:
        flags.append(payload[0])
        for index, key in enumerate(("gpu_us", "queue_us", "draws"), 1):
            if payload[index] is not None:
                values[key].append(payload[index])
    timestamps = {stamp for (_, stamp) in records}
    endpoints = set(interval_endpoints or [])
    return {
        **common,
        "status": "measured" if records else "no_application_completions",
        "count": len(records),
        "unique_completion_timestamps": len(timestamps),
        "raw_records": raw_records,
        "outside_window_excluded": outside_window,
        "cross_process_excluded": cross_process,
        "duplicate_records_excluded": duplicates,
        "processes": {str(target_pid): len(records)},
        "interval_endpoints": len(endpoints),
        "interval_endpoints_missing_from_completions": len(endpoints - timestamps),
        "completions_without_interval_endpoint": len(timestamps - endpoints),
        "flags": dict(sorted(Counter(str(value) for value in flags).items())),
        "gpu_us": performance.stats_block(values["gpu_us"], "us"),
        "queue_us": performance.stats_block(values["queue_us"], "us"),
        "draws": performance.stats_block(values["draws"], "draws"),
    }


def submit_report(samples):
    previous = None
    totals = [0] * 6
    submissions = 0
    intervals = 0
    phase_intervals = [[] for _ in range(6)]
    interval_totals = []
    for sample in samples:
        count = sample.get("submit_count")
        phases = sample.get("submit_phases_ns")
        valid = (isinstance(count, int) and isinstance(phases, list) and len(phases) == 6
                 and all(isinstance(value, int) and value >= 0 for value in phases))
        if (valid and previous is not None
                and not performance.ep_analyze.timing_gap(previous, sample)):
            pcount = previous.get("submit_count")
            pphases = previous.get("submit_phases_ns")
            if (isinstance(pcount, int) and isinstance(pphases, list) and len(pphases) == 6
                    and count > pcount and all(phases[i] >= pphases[i] for i in range(6))):
                delta_count = count - pcount
                deltas = [phases[i] - pphases[i] for i in range(6)]
                for index in range(6):
                    totals[index] += deltas[index]
                    phase_intervals[index].append(deltas[index] / delta_count / 1000.0)
                interval_totals.append(sum(deltas) / delta_count / 1000.0)
                submissions += delta_count
                intervals += 1
        previous = sample
    phases = []
    for index, (name, definition) in enumerate(SUBMIT_PHASES):
        phases.append({
            "name": name,
            "definition": definition,
            "total_ns": totals[index],
            "mean_us": performance.compact_number(totals[index] / submissions / 1000.0) if submissions else None,
            "interval_mean_us": performance.stats_block(phase_intervals[index], "us"),
        })
    slowest = max(phases, key=lambda item: item["total_ns"])["name"] if submissions else None
    return {
        "covered_intervals": intervals,
        "submissions": submissions,
        "total_mean_us": performance.compact_number(sum(totals) / submissions / 1000.0) if submissions else None,
        "interval_total_mean_us": performance.stats_block(interval_totals, "us"),
        "slowest_phase": slowest,
        "phases": phases,
    }


def core_report(samples):
    series = {}
    for sample in samples:
        for core in sample.get("cores", []):
            core_id = core.get("id")
            if core_id is None:
                continue
            row = series.setdefault(str(core_id), {"pct": [], "mhz": []})
            for key in ("pct", "mhz"):
                if core.get(key) is not None:
                    row[key].append(core[key])
    ordered = sorted(series, key=lambda value: (not value.isdigit(), int(value) if value.isdigit() else value))
    return {
        core_id: {
            "pct": performance.stats_block(series[core_id]["pct"], "%") if series[core_id]["pct"] else None,
            "mhz": performance.stats_block(series[core_id]["mhz"], "MHz") if series[core_id]["mhz"] else None,
        }
        for core_id in ordered
    }


def memory_report(samples):
    used = []
    for sample in samples:
        physical = sample.get("physical_bytes")
        free = sample.get("free_bytes")
        if isinstance(physical, int) and isinstance(free, int) and physical > 0 and 0 <= free <= physical:
            used.append(100 * (physical - free) / physical)
    pressure = Counter(sample.get("memory_pressure") for sample in samples if sample.get("memory_pressure"))
    counter_fields = ("compressions", "decompressions", "pageins", "pageouts", "swapins", "swapouts")
    fields = {
        "free_bytes": [sample.get("free_bytes") for sample in samples if sample.get("free_bytes") is not None],
        "compressor_bytes": [
            sample.get("compressor_bytes") for sample in samples if sample.get("compressor_bytes") is not None
        ],
    }
    return {
        "used_pct": performance.stats_block(used, "%") if used else None,
        "pressure_counts": dict(sorted(pressure.items())),
        "free_bytes": performance.stats_block(fields["free_bytes"], "bytes") if fields["free_bytes"] else None,
        "compressor_bytes": (
            performance.stats_block(fields["compressor_bytes"], "bytes")
            if fields["compressor_bytes"] else None
        ),
        "counter_deltas": performance.counter_delta_report(samples, counter_fields),
    }


def analyze_window(recording, *, bundle, pid, source, target_fps, start, end):
    scan = performance.scan_recording(
        recording,
        bundle=bundle,
        pid=pid,
        source=source,
        target_fps=target_fps,
        start=start,
        end=end,
    )
    first, selected_end = performance.selection_bounds(scan)
    samples = [
        sample for sample in scan["samples"]
        if sample["t_us"] >= first and (selected_end is None or sample["t_us"] < selected_end)
    ]
    target_pid = resolve_process(samples)
    window_us = (selected_end - first) if selected_end is not None else 0
    sample_span_us = (samples[-1]["t_us"] - samples[0]["t_us"]) if len(samples) >= 2 else 0
    values = lambda key: [sample.get(key) for sample in samples if sample.get(key) is not None]
    interval_endpoints = scan["selected_completions"]["app"] if source in ("primary", "app") else []
    present = completion_report(samples, first, selected_end, source, target_pid, interval_endpoints)
    frames = {name: frame_report(scan, name) for name in ("app", "screen", "compositor")}
    frames = {name: value for name, value in frames.items() if value is not None}
    primary_source = "app" if frames.get("app", {}).get("rated_intervals") else (
        "screen" if frames.get("screen", {}).get("rated_intervals") else None)
    fps_sources = Counter(sample.get("fps_source") or "unknown" for sample in samples)
    app_frames = frames.get("app")
    screen_frames = frames.get("screen")
    foreground_app = {
        "bundle": samples[0].get("bundle"),
        "pid": target_pid,
        "sample_count": len(samples),
        "fps_source_samples": dict(sorted(fps_sources.items())),
        "application_completion_events": present["count"] if present["status"] != "unavailable_for_source" else None,
        "application_completion_status": present["status"],
        "application_completion_available": present["status"] == "measured",
        "application_frame_intervals": app_frames["intervals"] if app_frames else 0,
        "screen_frame_intervals": screen_frames["intervals"] if screen_frames else 0,
        "screen_stream_attributed_to_target_pid": False,
        "compositor_stream_attributed_to_target_pid": False,
    }
    gpu_pct = values("gpu_pct")
    utilization = performance.stats_block(gpu_pct, "%")
    frequency = values("gpu_mhz")
    cpu_total = performance.stats_block(values("cpu_pct"), "%")
    cpu_app = performance.stats_block(values("app_cpu_pct"), "%")
    cores = core_report(samples)
    memory = memory_report(samples)
    maximum_frequency = max(frequency) if frequency else None
    evidence = {
        "gpu_busy_p50_pct": utilization.get("p50") if utilization else None,
        "gpu_busy_p95_pct": utilization.get("p95") if utilization else None,
        "gpu_busy_samples_ge_90_pct": performance.percent(
            sum(value >= 90 for value in gpu_pct), len(gpu_pct)
        ),
        "gpu_frequency_min_mhz": performance.compact_number(min(frequency)) if frequency else None,
        "gpu_frequency_max_mhz": performance.compact_number(maximum_frequency) if frequency else None,
        "gpu_frequency_at_max_pct": performance.percent(
            sum(value == maximum_frequency for value in frequency), len(frequency)
        ),
        "cpu_utilization_p95_pct": cpu_total.get("p95") if cpu_total else None,
        "app_cpu_utilization_p95_pct": cpu_app.get("p95") if cpu_app else None,
        "memory_used_p95_pct": memory["used_pct"].get("p95") if memory["used_pct"] else None,
        "memory_pressure_counts": memory["pressure_counts"],
        "direct_memory_bandwidth_measured": False,
    }
    return {
        "schema": SCHEMA,
        "generated_utc": utc_now(),
        "analysis_rules": {
            "timebase": "CLOCK_UPTIME_RAW 微秒；窗口左端包含，右端不包含",
            "percentiles": "与 scripts/elish-hil/performance.py 的 inclusive 分位算法一致",
            "frames": "慢帧为帧间隔严格超过目标周期 1.5 倍；错过刷新为四舍五入周期数减 1",
            "perfdog": "连续三个前序间隔均值的 2 倍且大于 83.333 毫秒为 Jank，大于 125 毫秒为 BigJank",
            "submit_phases": "仅统计连续且序号相邻的采样区间内累计计数增量；每阶段均值为计数加权",
            "attribution": "完成事件按目标 bundle 与唯一 PID 归属；app 为前台应用 Metal 命令缓冲完成流，screen 与 compositor 为整机流，不计入应用完成事件与 GPU 渲染耗时",
            "system_evidence": "GPU 利用率为全机 GPU 忙碌比例，CPU 为全机与应用进程占用，内存为容量、压力与换页计数；当前采集不含 DDR 带宽计数器",
        },
        "recording": {
            "path": str(recording),
            "filename": recording.name,
            "file_sha256": scan["file_sha256"],
            "integrity_sha256": scan["integrity"]["sha256"],
            "duration_us": scan["integrity"]["duration_us"],
            "samples": scan["integrity"]["samples"],
            "checkpoints": scan["integrity"]["checkpoints"],
            "breaks": scan["integrity"]["breaks"],
            "lost_total": scan["integrity"]["lost_total"],
            "origin_us": scan["origin"],
        },
        "selection": {
            "bundle": bundle,
            "pid": target_pid,
            "pid_requested": pid,
            "source": source,
            "target_fps": target_fps,
            "start_s": performance.compact_number(start),
            "end_s": performance.compact_number(end) if end is not None else None,
            "first_us": first,
            "end_us": selected_end,
        },
        "coverage": {
            "samples": len(samples),
            "window_us": window_us,
            "sample_span_us": sample_span_us,
            "time_coverage_pct": performance.percent(sample_span_us, window_us),
            "official_selected_samples": scan["official"]["selected_samples"],
            "segments": scan["official"]["segments"],
            "bundles": counter_dict(sample.get("bundle") or "unknown" for sample in samples),
            "hz": counter_dict(sample.get("hz") for sample in samples if sample.get("hz") is not None),
            "orientation": counter_dict(sample.get("orientation") for sample in samples
                                        if sample.get("orientation") is not None),
            "gpu_valid_samples": len(values("gpu_pct")),
            "gpu_missing_samples": len(samples) - len(values("gpu_pct")),
            "gpu_pct_adjusted_samples": scan["official"]["gpu_pct_adjusted"],
            "frequency_samples": len(frequency),
            "fps_sources": dict(sorted(fps_sources.items())),
            "present_records": present["raw_records"],
            "present_unique_timestamps": present["unique_completion_timestamps"],
            "present_completions": present["count"],
            "present_cross_process_excluded": present["cross_process_excluded"],
            "present_duplicate_records_excluded": present["duplicate_records_excluded"],
        },
        "primary_frame_source": primary_source,
        "foreground_app": foreground_app,
        "frames": frames,
        "gpu": {
            "utilization_pct": utilization,
            "frequency_mhz": performance.stats_block(frequency, "MHz"),
            "frequency_histogram_mhz": counter_dict(frequency),
            "present": present,
        },
        "submit": submit_report(samples),
        "cpu": {
            "total_pct": cpu_total,
            "app_pct": cpu_app,
            "cores": cores,
        },
        "memory": memory,
        "evidence": evidence,
        "thermal": {
            "hottest_c": performance.stats_block(values("temp_c"), "C"),
            "valid_samples": len(values("temp_c")),
        },
        "collector": {
            "cpu_pct": performance.stats_block(values("collector_cpu_pct"), "%"),
            "poll_us": performance.stats_block(values("collector_us"), "us"),
            "peak_bytes": performance.stats_block(values("collector_peak_bytes"), "bytes"),
        },
    }


def metric(report, *path):
    value = report
    for key in path:
        if not isinstance(value, dict) or key not in value:
            return None
        value = value[key]
    return value


def comparison(baseline, candidate):
    paths = {
        "fps": ("frames", "app", "fps"),
        "gpu_utilization_mean_pct": ("gpu", "utilization_pct", "mean"),
        "gpu_utilization_p50_pct": ("gpu", "utilization_pct", "p50"),
        "gpu_utilization_p95_pct": ("gpu", "utilization_pct", "p95"),
        "gpu_busy_ge_90_pct": ("evidence", "gpu_busy_samples_ge_90_pct"),
        "gpu_frequency_mean_mhz": ("gpu", "frequency_mhz", "mean"),
        "gpu_at_max_frequency_pct": ("evidence", "gpu_frequency_at_max_pct"),
        "gpu_render_mean_us": ("gpu", "present", "gpu_us", "mean"),
        "gpu_render_p95_us": ("gpu", "present", "gpu_us", "p95"),
        "gpu_queue_mean_us": ("gpu", "present", "queue_us", "mean"),
        "gpu_queue_p95_us": ("gpu", "present", "queue_us", "p95"),
        "slow_frames": ("frames", "app", "slow_frames"),
        "missed_refreshes": ("frames", "app", "missed_refreshes"),
        "submit_mean_us": ("submit", "total_mean_us"),
        "cpu_mean_pct": ("cpu", "total_pct", "mean"),
        "app_cpu_mean_pct": ("cpu", "app_pct", "mean"),
        "memory_used_mean_pct": ("memory", "used_pct", "mean"),
        "hottest_mean_c": ("thermal", "hottest_c", "mean"),
    }
    delta = {}
    for name, path in paths.items():
        before = metric(baseline, *path)
        after = metric(candidate, *path)
        if before is not None and after is not None:
            delta[name] = {
                "baseline": before,
                "candidate": after,
                "delta": performance.compact_number(after - before),
            }
    return delta


def recording_origin(recording):
    with recording.open("r", encoding="utf-8") as stream:
        header = json.loads(stream.readline())
    return header["session"]["started_us"]


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--bundle", default="com.bilibili.star")
    parser.add_argument("--pid", type=int)
    parser.add_argument("--source", choices=("primary", "app", "screen", "compositor"), default="primary")
    parser.add_argument("--target-fps", type=int, default=120)
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--end", type=float)
    parser.add_argument("--exercise-json", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    options = parser.parse_args()
    recording = options.recording.resolve()
    if not recording.is_file():
        raise SystemExit("录制文件不存在: " + str(recording))

    if options.exercise_json is None:
        report = analyze_window(
            recording,
            bundle=options.bundle,
            pid=options.pid,
            source=options.source,
            target_fps=options.target_fps,
            start=options.start,
            end=options.end,
        )
    else:
        exercise = json.loads(options.exercise_json.read_text())
        recorded = exercise.get("recording") or {}
        if recorded.get("name") and recorded["name"] != recording.name:
            raise SystemExit("exercise 记录的录制名称与输入不一致")
        origin = recording_origin(recording)
        duration_us = performance.verify_recording(recording)["duration_us"]
        stages = []
        for stage in exercise.get("stages", []):
            window = stage["window"]
            start_us = int(window["start_t_us"])
            end_us = int(window["end_t_us"])
            if not (origin <= start_us < end_us <= origin + duration_us):
                raise SystemExit("阶段窗口超出录制范围: " + stage["name"])
            start_s = (start_us - origin) / 1e6
            end_s = (end_us - origin + 1) / 1e6
            report = analyze_window(
                recording,
                bundle=exercise.get("game", {}).get("bundle", options.bundle),
                pid=exercise.get("game", {}).get("pid", options.pid),
                source=options.source,
                target_fps=options.target_fps,
                start=start_s,
                end=end_s,
            )
            stages.append({
                "name": stage["name"],
                "parameters": stage.get("parameters"),
                "readback_before": stage.get("readback_before"),
                "readback_after": stage.get("readback_after"),
                "window": window,
                "report": report,
            })
        if not stages:
            raise SystemExit("exercise 没有阶段窗口")
        base = next((stage for stage in stages if stage["name"] == "default"), stages[0])
        for stage in stages:
            stage["delta_from_default"] = comparison(base["report"], stage["report"])
        report = {
            "schema": "elish.gpu.exercise-analysis.v1",
            "generated_utc": utc_now(),
            "recording": stages[0]["report"]["recording"],
            "exercise": {
                "status": exercise.get("status"),
                "game_profile": exercise.get("game_profile"),
                "profile": exercise.get("profile"),
                "bundle_candidates": exercise.get("bundle_candidates"),
                "game": exercise.get("game"),
                "stage_seconds": exercise.get("stage_seconds"),
                "restore": exercise.get("restore"),
            },
            "stages": stages,
        }
    performance.write_json(report, options.output)


if __name__ == "__main__":
    main()
