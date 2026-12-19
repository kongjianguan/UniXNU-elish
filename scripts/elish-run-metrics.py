import argparse
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

PACE_FIELDS = (
    r"retires=(?P<retires>\d+) {intervals}on=(?P<on_time>\d+) one=(?P<one_miss>\d+) "
    r"multi=(?P<multi_miss>\d+) stall=(?P<stall>\d+) long=(?P<long_gaps>\d+) "
    r"missed=(?P<missed_refreshes>\d+) max_us=(?P<longest_us>\d+) mean_us=(?P<mean_us>\d+)"
)
BOOT = re.compile(
    r"\[c3-boot\] probe=(?P<probe>\d+)ms start=(?P<display_start>\d+)ms "
    r"open=(?P<first_client>\d+)ms swap=(?P<first_swap>\d+)ms frame=(?P<first_frame>\d+)ms "
    + PACE_FIELDS.format(intervals="") + r"(?: hz=(?P<hz>\d+))?"
)
GUI = re.compile(
    r"\[c3-gui\] t=(?P<t>\d+) clients=(?P<clients>\d+) client_status=\S+ client_pid=\d+ client_type=\d+ "
    r"scale=\d+ validation=(?P<validation>\d+) accepted=(?P<accepted>\d+) rejected=(?P<rejected>\d+) "
    r"reason=\d+ transfer=\d+ copied=(?P<copied>\d+) retired=(?P<retired>\d+)"
)
DISPLAY = re.compile(
    r"\[c3-display\] .*?\bvsync hz=(?P<hz>\d+).*? direct (?P<direct_flips>\d+) "
    r"gpu (?P<gpu_frames>\d+)/(?P<gpu_failures>\d+) cpu (?P<cpu_frames>\d+)/(?P<cpu_failures>\d+)"
)
OPEN = re.compile(r"\[c3-open\] us=(\d+) count=(\d+) pid=(\d+) name=(\S+) type=(\d+)")
METAL = re.compile(
    r"\[c3-gpu-metal\] op=(\d+)/(\d+) bad=(\d+) gr=(\d+) cal=(\d+) sel=\d+/\S+ "
    r"ext=\S+ inf=(\d+) r1=(.*?) r2=(.*)$",
    re.MULTILINE,
)
STALL = re.compile(r"\[c3-gpu-fault\] t=\d+ f=(\d+) st=\d+ .*? fsr=([0-9a-fA-F]+) far=\w+ fsyn=\w+")
FAULT = re.compile(r"\[c3-gpu-fault2\] vm=(\d+)\(.*? rs=\d+/(\d+) flt=(\d+)")
SMMU_FSR_FAULT = 0xc00001fe
WINDOW_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}"
RETIRE_PATHS = ("direct", "blank", "cpu", "gpu")
RETIRE = re.compile(
    r"\[c3-retire\] retired=(?P<retired>\d+) direct=(?P<direct>\d+) "
    r"blank=(?P<blank>\d+) cpu=(?P<cpu>\d+) gpu=(?P<gpu>\d+)"
)
GAP = re.compile(
    rf"\[c3-retire-gap\] start_us=(?P<start>\d+) end_us=(?P<end>\d+) "
    rf"from=(?P<source>direct|blank|cpu|gpu) to=(?P<target>direct|blank|cpu|gpu) "
    rf"window=(?P<window>{WINDOW_NAME}|-)"
)
GAP_TRACE_THRESHOLD_US = 50_000
LONG_GAP_THRESHOLD_US = 250_000
WINDOW_START = re.compile(
    rf"\[c3-window\] event=start name=(?P<name>{WINDOW_NAME}) us=(?P<start_us>\d+) "
    r"global_retires=(?P<global_retires>\d+)"
)
WINDOW_END = re.compile(
    rf"\[c3-window\] event=end name=(?P<name>{WINDOW_NAME}) us=(?P<end_us>\d+) start_us=(?P<start_us>\d+) "
    + PACE_FIELDS.format(intervals=r"intervals=(?P<intervals>\d+) ")
    + r" hz=(?P<hz>\d+) global_retires=(?P<global_retires>\d+) gaps_over_50ms=(?P<gaps_over_50ms>\d+)"
)
BOOT_FIELDS = ("probe", "display_start", "first_client", "first_swap", "first_frame")
INTERVAL_FIELDS = ("on_time", "one_miss", "multi_miss", "stall")
WINDOW_BUDGETS = ("missed_refreshes", "stall", "long_gaps", "longest_us", "longest_ms", "no_frames")
GLOBAL_BUDGETS = ("first_frame_ms", "gpu_faults")


def write_report(report, path):
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if path is not None:
        path.write_text(text)
    else:
        sys.stdout.write(text)


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        output_parser = argparse.ArgumentParser(add_help=False)
        output_parser.add_argument("--json", type=Path)
        try:
            path = output_parser.parse_known_args()[0].json
        except SystemExit:
            path = None
        write_report({"schema": 2, "errors": [message], "windows": []}, path)
        self.exit(2)


def last_match(pattern, text):
    found = None
    for found in pattern.finditer(text):
        pass
    return found


def counters(match):
    return {key: int(value) if value is not None else None
            for key, value in match.groupdict().items() if key != "name"}


def parse_sample(lines, selector, marker, pattern, errors):
    result = None
    for number, line in lines:
        if line.startswith(selector):
            match = pattern.fullmatch(line)
            if match is None:
                errors.append(f"line {number}: malformed or truncated {marker} sample")
            else:
                result = counters(match)
    if result is None:
        errors.append(f"missing required {marker} sample")
    return result or {}


def parse_windows(lines, errors):
    windows = []
    used = set()
    active = None
    last_us = None
    last_retires = None
    for number, line in lines:
        if not line.startswith("[c3-window]"):
            continue
        start = WINDOW_START.fullmatch(line)
        end = WINDOW_END.fullmatch(line)
        if not (start or end):
            errors.append(f"line {number}: malformed or truncated window marker: {line}")
            continue
        marker = start or end
        name = marker["name"]
        values = counters(marker)
        timestamp = values["start_us"] if start else values["end_us"]
        global_retires = values.pop("global_retires")
        if last_us is not None and timestamp <= last_us:
            errors.append(f"window {name}: non-monotonic marker timestamp {timestamp} after {last_us}")
        if last_retires is not None and global_retires < last_retires:
            errors.append(f"window {name}: global retires decreased at marker")
        last_us, last_retires = timestamp, global_retires

        if start:
            if active is not None:
                errors.append(f"window {name}: nested start while window {active[0]} is active")
            elif name in used:
                errors.append(f"window {name}: duplicate start marker")
            else:
                active = (name, timestamp, global_retires)
                used.add(name)
            continue

        if active is None or name != active[0]:
            errors.append(f"window {name}: duplicate or unmatched end marker")
            continue
        _, start_us, start_retires = active
        active = None
        if values["start_us"] != start_us:
            errors.append(f"window {name}: end marker start_us does not match start marker")
        if timestamp <= start_us:
            errors.append(f"window {name}: end_us must be greater than start_us")
        if global_retires - start_retires != values["retires"]:
            errors.append(f"window {name}: retires disagree with the change in global retires")
        if (values["intervals"] != max(0, values["retires"] - 1)
                or values["intervals"] != sum(values[key] for key in INTERVAL_FIELDS)):
            errors.append(f"window {name}: inconsistent interval counts")
        if values["long_gaps"] > values["intervals"] or values["mean_us"] > values["longest_us"]:
            errors.append(f"window {name}: inconsistent gap counters")
        windows.append({
            **values,
            "name": name,
            "duration_ms": (timestamp - start_us) / 1000,
            "frames_in_window": values["retires"],
            "longest_ms": values["longest_us"] / 1000,
        })
    if active is not None:
        errors.append(f"window {active[0]}: missing end marker")
    if not windows:
        errors.append("window markers are required: no complete [c3-window] sample")
    return windows, last_retires


def parse_retirements(lines, errors):
    retirement = {}
    for number, line in lines:
        if not line.startswith("[c3-retire]"):
            continue
        sample = RETIRE.fullmatch(line)
        if sample is None:
            errors.append(f"line {number}: malformed [c3-retire] sample")
            continue
        current = counters(sample)
        if sum(current[path] for path in RETIRE_PATHS) != current["retired"]:
            errors.append(f"line {number}: retirement paths do not sum to retired")
        if retirement and any(current[path] < retirement[path] for path in RETIRE_PATHS):
            errors.append(f"line {number}: cumulative retirement path count decreased")
        retirement = current
    if not retirement:
        errors.append("missing required [c3-retire] sample")
    return retirement


def attach_retirement_gaps(lines, windows, errors):
    gaps = []
    by_name = {window["name"]: window for window in windows}
    for window in windows:
        window["retirement_gaps"] = []
    for number, line in lines:
        if not line.startswith("[c3-retire-gap]"):
            continue
        sample = GAP.fullmatch(line)
        if sample is None:
            errors.append(f"line {number}: malformed [c3-retire-gap] sample")
            continue
        start_us, end_us = int(sample["start"]), int(sample["end"])
        duration = end_us - start_us
        if duration <= GAP_TRACE_THRESHOLD_US or (gaps and start_us < gaps[-1]["end_us"]):
            errors.append(f"line {number}: invalid or overlapping retirement gap")
            continue
        gap = {"start_us": start_us, "end_us": end_us, "duration_us": duration,
               "from": sample["source"], "to": sample["target"], "line": number}
        name = sample["window"]
        if name == "-":
            gaps.append(gap)
            continue
        window = by_name.get(name)
        if window is None or not window["start_us"] <= start_us < end_us <= window["end_us"]:
            errors.append(f"line {number}: retirement gap falls outside window {name}")
            continue
        gaps.append({**gap, "window": name})
        window["retirement_gaps"].append({**gap, "offset_us": start_us - window["start_us"]})
    for window in windows:
        durations = [gap["duration_us"] for gap in window["retirement_gaps"]]
        if (len(durations) != window["gaps_over_50ms"]
                or max(durations, default=0) != (window["longest_us"]
                                                if window["longest_us"] > GAP_TRACE_THRESHOLD_US else 0)
                or sum(duration >= LONG_GAP_THRESHOLD_US for duration in durations) != window["long_gaps"]):
            errors.append(f"window {window['name']}: retirement gap trace disagrees with window counters")
    return gaps


def measure(log, text):
    errors = []
    lines = list(enumerate(text.splitlines(), 1))
    previous_boot = None
    for number, line in lines:
        if line.startswith(("[c3-boot-truncated]", "[c3-window-truncated]")):
            errors.append(f"line {number}: {line}")
        if sample := BOOT.fullmatch(line):
            probe, retires = int(sample["probe"]), int(sample["retires"])
            if previous_boot and (probe != previous_boot[0] or retires < previous_boot[1]):
                errors.append(f"line {number}: boot changed or cumulative retires decreased")
            previous_boot = (probe, retires)
    boot = parse_sample(lines, "[c3-boot]", "[c3-boot]", BOOT, errors)
    swaps = parse_sample(lines, "[c3-gui] t=", "[c3-gui]", GUI, errors)
    scanout = parse_sample(lines, ("[c3-display] prepare ", "[c3-display] vsync "), "[c3-display]", DISPLAY, errors)
    retirement = parse_retirements(lines, errors)
    windows, last_window_retires = parse_windows(lines, errors)
    gaps = attach_retirement_gaps(lines, windows, errors)
    boot_ms = {key: boot.pop(key, None) for key in BOOT_FIELDS}
    if boot:
        boot["intervals"] = sum(boot[key] for key in INTERVAL_FIELDS)
        retires = boot["retires"]
        if swaps and (retires != swaps["retired"] or
                      not 0 <= swaps["accepted"] - swaps["retired"] <= 1):
            errors.append("[c3-boot] retires disagree with [c3-gui] retired or accepted")
        if retirement and retirement["retired"] != retires:
            errors.append("[c3-retire] retired disagrees with [c3-boot] retires")
        if scanout and boot["hz"] is not None and scanout["hz"] != boot["hz"]:
            errors.append("[c3-display] vsync hz disagrees with [c3-boot] hz")
        if sum(window["retires"] for window in windows) > retires:
            errors.append("sum of window retires exceeds [c3-boot] global retires")
        if last_window_retires is not None and last_window_retires > retires:
            errors.append("last [c3-window] global_retires exceeds the final [c3-boot] retires")
    hz = scanout.get("hz")
    for window in windows:
        if hz is not None and window["hz"] != hz:
            errors.append(f"window {window['name']}: hz disagrees with [c3-display] vsync hz")

    stalls = []
    faults = []
    for number, line in lines:
        for marker, pattern, rows in (("[c3-gpu-fault]", STALL, stalls), ("[c3-gpu-fault2]", FAULT, faults)):
            if line.startswith(marker):
                sample = pattern.fullmatch(line)
                if not sample:
                    errors.append(f"line {number}: invalid {marker} sample")
                else:
                    rows.append(sample.groups())
    if not stalls or not faults:
        errors.append("missing required GPU stall or fault samples")
    fsr = [int(value, 16) for _, value in stalls]
    gpu = {
        "stall_fence_max": max((int(f) for f, _ in stalls), default=None),
        "fsr_values": sorted(set(fsr)),
        "smmu_fault_samples": sum(bool(value & SMMU_FSR_FAULT) for value in fsr) if fsr else None,
        "vm_failures": max((int(vm) for vm, _, _ in faults), default=None),
        "restarts": max((int(rs) for _, rs, _ in faults), default=None),
        "faults": max((int(count) for _, _, count in faults), default=None),
    }

    frame = boot_ms["first_frame"]
    derived = {
        field: frame - boot_ms[base] if frame and boot_ms[base] else None
        for field, base in (("display_start_to_first_frame", "display_start"),
                            ("probe_to_first_frame", "probe"),
                            ("first_client_to_first_frame", "first_client"),
                            ("first_swap_to_first_frame", "first_swap"))
    }
    clients = {}
    for opened in OPEN.finditer(text):
        us, count, pid, name, kind = opened.groups()
        clients.setdefault(pid, {"pid": int(pid), "name": name, "type": int(kind),
                                 "open_us": int(us), "open_count": int(count)})
    metal = last_match(METAL, text)
    metal_fields = ("opens", "closes", "bad", "grants", "calls", "inflight", "report1", "report2")
    metal_values = metal.groups() if metal else (None,) * len(metal_fields)
    return {
        "schema": 2, "log": str(log), "errors": errors, "windows": windows, "boot_ms": boot_ms,
        "derived_ms": derived, "pacing": boot, "swaps": swaps, "scanout": scanout, "gpu": gpu,
        "retirement_paths": retirement, "retirement_gaps": gaps,
        "metal": {key: (int(value) if index < 6 else value.strip()) if value is not None else None
                  for index, (key, value) in enumerate(zip(metal_fields, metal_values))},
        "clients": list(clients.values()),
    }


def check_budgets(report, budgets):
    violations = []
    gpu_faults = [report["gpu"][key] for key in ("faults", "smmu_fault_samples", "restarts", "vm_failures")]
    global_values = {"first_frame_ms": report["derived_ms"]["display_start_to_first_frame"],
                     "gpu_faults": None if None in gpu_faults else max(gpu_faults)}
    for budget in budgets:
        key, equals, raw = budget.partition("=")
        if not equals or key not in (*GLOBAL_BUDGETS, *WINDOW_BUDGETS) or not re.fullmatch(r"\d+", raw):
            report["errors"].append(f"invalid budget {budget!r}: expected a supported name and non-negative integer")
            continue
        limit = int(raw)
        if key in GLOBAL_BUDGETS:
            value = global_values[key]
            if value is None or value < 0:
                report["errors"].append(f"{key}: no valid measurement")
            elif value > limit:
                violations.append(f"{key}: {value} > {limit}")
            continue
        for window in report["windows"]:
            value = int(window["frames_in_window"] <= 1) if key == "no_frames" else window[key]
            if value > limit:
                violations.append(f"window {window['name']}: {key}: {value} > {limit}")
    return violations


def milliseconds(value):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,3})?", value):
        raise argparse.ArgumentTypeError("expected milliseconds with up to three decimal places")
    return int(Decimal(value) * 1000)


def select_window(report, start, end):
    if start is None and end is None:
        return
    if start is None or end is None or start >= end:
        report["errors"].append("--start-ms and --end-ms must be given together in increasing order")
        return
    report["windows"] = [window for window in report["windows"]
                         if (window["start_us"], window["end_us"]) == (start, end)]
    if not report["windows"]:
        report["errors"].append("requested boundaries do not match a complete [c3-window] sample")


def main():
    parser = ArgumentParser()
    parser.add_argument("log", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--start-ms", type=milliseconds)
    parser.add_argument("--end-ms", type=milliseconds)
    parser.add_argument("--budget", action="append", default=[],
                        help=f"name=value, one of {', '.join((*GLOBAL_BUDGETS, *WINDOW_BUDGETS))}")
    arguments = parser.parse_args()
    try:
        text = sys.stdin.read() if arguments.log == Path("-") else arguments.log.read_text(errors="replace")
    except OSError as error:
        write_report({"schema": 2, "log": str(arguments.log), "errors": [str(error)], "windows": []}, arguments.json)
        return 2
    report = measure(arguments.log, text)
    select_window(report, arguments.start_ms, arguments.end_ms)
    violations = check_budgets(report, arguments.budget)
    report["budget_violations"] = violations
    write_report(report, arguments.json)
    for message in (*report["errors"], *violations):
        print(message, file=sys.stderr)
    return 2 if report["errors"] else int(bool(violations))


if __name__ == "__main__":
    sys.exit(main())
