import argparse
import json
import re
import sys
from pathlib import Path

BOOT = re.compile(
    r"\[c3-boot\] probe=(\d+)ms start=(\d+)ms open=(\d+)ms swap=(\d+)ms frame=(\d+)ms "
    r"retires=(\d+) on=(\d+) one=(\d+) multi=(\d+) stall=(\d+) long=(\d+) missed=(\d+) "
    r"max_us=(\d+) mean_us=(\d+)"
)
GUI = re.compile(
    r"\[c3-gui\] t=(\d+) clients=(\d+) client_status=(\S+) client_pid=(\d+) client_type=(\d+) "
    r"scale=(\d+) validation=(\d+) accepted=(\d+) rejected=(\d+) reason=(\d+) transfer=(\d+) "
    r"copied=(\d+) retired=(\d+)"
)
DISPLAY = re.compile(
    r"\[c3-display\].*?direct (\d+) gpu (\d+)/(\d+) cpu (\d+)/(\d+)"
)
OPEN = re.compile(
    r"\[c3-open\] us=(\d+) count=(\d+) pid=(\d+) name=(\S+) type=(\d+)"
)
METAL = re.compile(
    r"\[c3-gpu-metal\] op=(\d+)/(\d+) bad=(\d+) gr=(\d+) cal=(\d+) sel=\d+/\S+ "
    r"ext=\S+ inf=(\d+) r1=(.*?) r2=(.*)$",
    re.MULTILINE,
)


def last_match(pattern, text):
    found = None
    for found in pattern.finditer(text):
        pass
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("logs", nargs="+")
    parser.add_argument("--json", type=Path)
    parser.add_argument("--budget", action="append", default=[],
                        help="name=value, one of first_frame_ms, missed_refreshes, stall, gpu_faults")
    arguments = parser.parse_args()

    boot = None
    gui = None
    display = None
    metal = None
    clients = []
    seen_pids = set()
    faults = 0
    fault2 = 0
    for name in arguments.logs:
        text = Path(name).read_text(errors="replace")
        boot = last_match(BOOT, text) or boot
        gui = last_match(GUI, text) or gui
        display = last_match(DISPLAY, text) or display
        metal = last_match(METAL, text) or metal
        for value in re.findall(r"\[c3-gpu-fault\][^\n]*?\bf=(\d+)", text):
            faults = max(faults, int(value))
        for value in re.findall(r"\[c3-gpu-fault2\][^\n]*?\bflt=(\d+)", text):
            fault2 = max(fault2, int(value))
        for entry in OPEN.finditer(text):
            pid = int(entry.group(3))
            if pid in seen_pids:
                continue
            seen_pids.add(pid)
            clients.append({
                "pid": pid,
                "name": entry.group(4),
                "type": int(entry.group(5)),
                "open_us": int(entry.group(1)),
                "open_count": int(entry.group(2)),
            })

    boot_ms = {"probe": None, "display_start": None, "first_client": None,
               "first_swap": None, "first_frame": None}
    pacing = {"retires": None, "intervals": None, "on_time": None, "one_miss": None,
              "multi_miss": None, "stall": None, "long_gaps": None, "missed_refreshes": None,
              "longest_us": None, "mean_us": None}
    if boot:
        values = [int(value) for value in boot.groups()]
        boot_ms = {"probe": values[0], "display_start": values[1], "first_client": values[2],
                   "first_swap": values[3], "first_frame": values[4]}
        pacing = {"retires": values[5], "on_time": values[6], "one_miss": values[7],
                  "multi_miss": values[8], "stall": values[9], "long_gaps": values[10],
                  "missed_refreshes": values[11], "longest_us": values[12], "mean_us": values[13]}
        pacing["intervals"] = (pacing["on_time"] + pacing["one_miss"] +
                               pacing["multi_miss"] + pacing["stall"])

    derived = {"display_start_to_first_frame": None,
               "probe_to_first_frame": None,
               "first_client_to_first_frame": None,
               "first_swap_to_first_frame": None}
    if boot_ms["first_frame"]:
        for key, base in (("display_start_to_first_frame", "display_start"),
                          ("probe_to_first_frame", "probe"),
                          ("first_client_to_first_frame", "first_client"),
                          ("first_swap_to_first_frame", "first_swap")):
            if boot_ms[base]:
                derived[key] = boot_ms["first_frame"] - boot_ms[base]

    swaps = {"t": None, "clients": None, "validation": None, "accepted": None,
             "rejected": None, "copied": None, "retired": None}
    if gui:
        swaps = {"t": int(gui.group(1)), "clients": int(gui.group(2)),
                 "validation": int(gui.group(7)), "accepted": int(gui.group(8)),
                 "rejected": int(gui.group(9)), "copied": int(gui.group(12)),
                 "retired": int(gui.group(13))}

    scanout = {"direct_flips": None, "gpu_frames": None, "gpu_failures": None,
               "cpu_frames": None, "cpu_failures": None}
    if display:
        scanout = {"direct_flips": int(display.group(1)),
                   "gpu_frames": int(display.group(2)),
                   "gpu_failures": int(display.group(3)),
                   "cpu_frames": int(display.group(4)),
                   "cpu_failures": int(display.group(5))}

    report = {
        "schema": 1,
        "logs": [str(name) for name in arguments.logs],
        "boot_ms": boot_ms,
        "derived_ms": derived,
        "pacing": pacing,
        "swaps": swaps,
        "scanout": scanout,
        "gpu": {"faults": faults, "fault2": fault2},
        "metal": {"opens": None, "closes": None, "bad": None, "grants": None,
                  "calls": None, "inflight": None, "report1": None, "report2": None},
        "clients": clients,
    }
    if metal:
        report["metal"] = {"opens": int(metal.group(1)), "closes": int(metal.group(2)),
                           "bad": int(metal.group(3)), "grants": int(metal.group(4)),
                           "calls": int(metal.group(5)), "inflight": int(metal.group(6)),
                           "report1": metal.group(7).strip(), "report2": metal.group(8).strip()}

    budgets = {"first_frame_ms": derived["display_start_to_first_frame"],
               "missed_refreshes": pacing["missed_refreshes"],
               "stall": pacing["stall"],
               "gpu_faults": faults}
    violations = []
    for item in arguments.budget:
        if "=" not in item:
            parser.error(f"budget needs name=value: {item}")
        key, raw = item.split("=", 1)
        if key not in budgets:
            parser.error(f"unknown budget: {key}")
        if budgets[key] is None:
            violations.append(f"{key}: no measurement")
            continue
        if budgets[key] > int(raw):
            violations.append(f"{key}: {budgets[key]} > {raw}")

    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if arguments.json:
        arguments.json.write_text(text)
    else:
        sys.stdout.write(text)
    for violation in violations:
        print(violation, file=sys.stderr)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
