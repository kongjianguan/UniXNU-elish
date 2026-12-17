import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID


MONITOR = "local.elish.Performance"
GAME = "com.bilibili.star"
GAME_PROFILES = {
    "star-rail": {
        "bundles": (GAME,),
        "profile": "compare",
        "open_timeout": 45,
    },
    "genshin": {
        "bundles": ("com.miHoYo.Yuanshen", "com.miHoYo.GenshinImpact"),
        "profile": "pressure",
        "open_timeout": 90,
    },
}
REMOTE = "/private/var/db/elish-performance"
AX = ("--bundle", MONITOR, "--type", "Button", "--label")
TARGET_FPS = 120
STAGE_SECONDS = 45
SETTLE_SECONDS = 3
SLEEP_MIN_US = 10
SLEEP_MAX_US = 1000
SPIN_MIN_US = 1
SPIN_MAX_US = 100
PRESSURE_SLEEP_US = 25
PRESSURE_SPIN_US = 5


def require(condition, message):
    if not condition:
        raise ValueError(message)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def save(path, state):
    pending = path.with_name(path.name + ".new")
    pending.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")
    pending.replace(path)


def parse_json(raw):
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    value = json.loads(raw)
    require(isinstance(value, dict), "响应不是 JSON 对象")
    return value


def latest_sample(request, name):
    path = REMOTE + "/" + name
    size = int(re.search(r"\bsize=(\d+)", request("stat", path))[1])
    length = min(size, 65536)
    raw = request("cat", path, str(size - length), str(length))
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="strict")
    lines = raw.split("\n")[int(size > length):-1]
    for line in reversed(lines):
        row = json.loads(line)
        require(row["record"] != "footer", "录制已结束")
        if row["record"] == "sample":
            return row["sample"]
    raise ValueError("未取得完整样本")


def telemetry(sample):
    keys = (
        "t_us", "span_us", "bundle", "pid", "orientation", "hz", "fps", "fps_source",
        "gpu_pct", "gpu_pct_adjusted", "gpu_mhz", "gpu_us", "queue_us", "temp_c",
        "cpu_pct", "app_cpu_pct", "battery_power_mw", "power_mw", "app_sequence",
        "screen_sequence", "compositor_sequence",
    )
    row = {key: sample.get(key) for key in keys if key in sample}
    row["present_events"] = len(sample.get("present") or [])
    row["app_frame_intervals"] = len(sample.get("app_frames") or [])
    return row


def check_stage_sample(sample, game_pid, orientation, bundle=GAME):
    require(sample.get("bundle") == bundle, ("游戏不在前台", bundle, sample.get("bundle")))
    require(sample.get("pid") == game_pid, "游戏进程发生变化")
    require(sample.get("fps_source") == "app", ("游戏阶段没有使用应用完成事件", sample.get("fps_source")))
    require(sample.get("hz") == TARGET_FPS, ("刷新率不是 120 Hz", sample.get("hz")))
    require(sample.get("orientation") == orientation, "屏幕方向发生变化")


def set_request(call, perf, bandwidth, sleep_us, spin_us):
    result = parse_json(call("gpu-control-set", "gpu-control", "set", str(perf), str(bandwidth),
                             str(sleep_us), str(spin_us)))
    require(result.get("ok") is True, ("GPU 参数写入失败", result.get("status"), result))
    require(result.get("perf_index") == perf and result.get("bandwidth_index") == bandwidth
            and result.get("wait_sleep_us") == sleep_us and result.get("wait_spin_us") == spin_us,
            "GPU 参数读回不一致")
    require(result.get("gx_ready") is True, "GX 写回后未就绪")
    require(isinstance(result.get("gpu_mhz"), int) and result["gpu_mhz"] > 0, "GPU 频率读回无效")
    return result


def require_ready(state):
    capabilities = state["capabilities"]
    required = ("published", "gx_ready", "thermal", "hfi", "wait")
    missing = [name for name in required if not capabilities.get(name)]
    require(not missing, ("GPU 控制能力未就绪", missing, state.get("status")))
    limits = state["limits"]
    require(limits["gpu_count"] >= 2 and 1 <= state["defaults"]["perf_index"] <= max(1, limits["perf_max"]),
            "GPU 档位表异常")
    require(0 <= state["defaults"]["bandwidth_index"] < limits["bandwidth_count"], "带宽表异常")
    require(state["defaults"]["wait_sleep_us"] == 100 and state["defaults"]["wait_spin_us"] == 20,
            "GPU 等待默认值不符合基线")
    require(state.get("gpu_mhz") == state["defaults"].get("gpu_mhz"), "当前频率与默认档位不一致")


def exercise(request, directory, game="star-rail", profile=None, bundle=None):
    require(game in GAME_PROFILES, ("未知游戏配置", game))
    if profile is None:
        profile = GAME_PROFILES[game]["profile"]
    require(profile in ("compare", "pressure"), ("未知验证模式", profile))
    if bundle is not None:
        require(isinstance(bundle, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{1,127}", bundle),
                "游戏应用标识无效")
        bundles = (bundle,)
    else:
        bundles = GAME_PROFILES[game]["bundles"]

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    record = directory / "gpu-exercise.json"
    actions = {}
    state = {
        "schema": "elish.gpu.exercise.v1",
        "status": "running",
        "started_utc": utc_now(),
        "game_profile": game,
        "profile": profile,
        "bundle_candidates": list(bundles),
        "target_fps": TARGET_FPS,
        "stage_seconds": STAGE_SECONDS,
        "actions": actions,
        "stages": [],
        "recording": None,
        "restore": None,
    }

    def call(name, *words):
        reply = request(*words)
        actions[name] = actions.get(name, 0) + 1
        save(record, state)
        return reply

    def query(label):
        raw = call(label, "gpu-control", "state")
        result = parse_json(raw)
        result["received"] = result.pop("ok")
        return result

    main_started = time.monotonic()
    try:
        preflight = query("gpu-control-state")
        require(preflight.get("received") is True, ("GPU 控制接口不可用", preflight))
        require(preflight.get("command") == "state", "gpu-control state 响应异常")
        state["preflight"] = preflight
        state["defaults"] = dict(preflight.get("defaults", {}))
        state["limits"] = dict(preflight.get("limits", {}))
        require(preflight.get("capabilities", {}).get("published") is True, "GPU 驱动尚未发布")
        require_ready(preflight)
        defaults = dict(preflight["defaults"])
        default_perf = defaults["perf_index"]
        default_bandwidth = defaults["bandwidth_index"]
        default_sleep = defaults["wait_sleep_us"]
        default_spin = defaults["wait_spin_us"]
        limits = preflight["limits"]
        require(1 <= limits.get("perf_max", 0) <= 7, "GPU 档位上限异常")
        require(1 <= limits.get("bandwidth_count", 0) <= 2, "带宽表长度异常")
        wait_sleep = PRESSURE_SLEEP_US
        wait_spin = PRESSURE_SPIN_US
        require(SLEEP_MIN_US <= wait_sleep <= SLEEP_MAX_US and SPIN_MIN_US <= wait_spin <= SPIN_MAX_US,
                "等待参数超出接口范围")
        if profile == "pressure":
            perf_target = limits["perf_max"]
            bandwidth_target = limits["bandwidth_count"] - 1
            require(default_perf <= perf_target, "默认 GPU 档位超过上限")
            require(default_bandwidth <= bandwidth_target, "默认带宽档位超过上限")
            state["plan"] = {
                "perf_index": perf_target,
                "bandwidth_index": bandwidth_target,
                "wait_sleep_us": wait_sleep,
                "wait_spin_us": wait_spin,
                "stage_names": ["default", "performance"],
            }
        else:
            require(default_perf > 1, "当前默认 GPU 档位无法执行降频实验")
            perf_down = min(default_perf - 1, 3)
            require(1 <= perf_down < default_perf, "降频目标档位无效")
            stages = ["default"]
            if default_bandwidth > 0:
                stages.append("bandwidth_down")
            stages.extend(("perf_down", "wait_fast"))
            state["plan"] = {
                "perf_down_index": perf_down,
                "wait_sleep_us": wait_sleep,
                "wait_spin_us": wait_spin,
                "bandwidth_experiment": default_bandwidth > 0,
                "stage_names": stages,
            }
    except Exception as error:
        state["status"] = "failed"
        state["error_type"] = type(error).__name__
        state["error"] = str(error)
        state["elapsed_seconds"] = round(time.monotonic() - main_started, 3)
        save(record, state)
        raise

    current = None
    game_pid = None
    game_orientation = None
    game_hz = None
    recording_started = False
    main_error = None
    restore_error = None
    try:
        call("ping", "ping")
        before = set(request("ls", REMOTE).splitlines())
        call("open-monitor", "open-app", MONITOR)
        deadline = time.monotonic() + 16
        while time.monotonic() < deadline:
            time.sleep(2)
        started = call("begin-recording", "ax", "press", *AX, "开始录制")
        require(started.get("dispatched") is True, "启动录制失败")
        recording_started = True
        state["recording"] = {
            "name": None,
            "monitor_pid": started.get("pid"),
            "game_pid": None,
            "remote_directory": REMOTE,
            "export_required": True,
        }
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            time.sleep(1)
            new = [name for name in request("ls", REMOTE).splitlines()
                   if name.endswith(".elishperf") and name not in before]
            if new:
                require(len(new) == 1, "新录制文件数量异常")
                current = new[0]
                break
        require(current is not None, "未发现新录制")
        require(current == str(UUID(current.split(".")[0])).upper() + ".elishperf", current)
        state["recording"]["name"] = current
        state["recording"]["remote_path"] = REMOTE + "/" + current
        save(record, state)

        call("ax-close", "ax", "close")
        opened_bundle = None
        open_errors = []
        for candidate in bundles:
            try:
                call("open-game", "open-app", candidate)
                opened_bundle = candidate
                break
            except Exception as error:
                open_errors.append({"bundle": candidate, "error": str(error)})
                state["open_errors"] = open_errors
                save(record, state)
        require(opened_bundle is not None, ("启动游戏失败", list(bundles), open_errors))
        sample = None
        deadline = time.monotonic() + GAME_PROFILES[game]["open_timeout"]
        while time.monotonic() < deadline:
            time.sleep(2)
            sample = latest_sample(request, current)
            if sample.get("bundle") == opened_bundle:
                break
        require(sample is not None and sample.get("bundle") == opened_bundle,
                ("游戏未进入前台", opened_bundle, sample.get("bundle") if sample else None))
        game_pid = sample["pid"]
        game_orientation = sample["orientation"]
        game_hz = sample["hz"]
        require(game_hz == TARGET_FPS, "刷新率不是 120 Hz")
        state["recording"]["game_pid"] = game_pid
        state["recording"]["game_bundle"] = opened_bundle
        state["game"] = {
            "bundle": opened_bundle,
            "pid": game_pid,
            "orientation": game_orientation,
            "hz": game_hz,
        }
        call("screenshot-game", "screenshot", "--scale", "4", "-o", "gpu-game.png")
        save(record, state)

        def run_stage(name, parameters):
            if profile == "pressure":
                call("screenshot-" + name + "-before", "screenshot", "--scale", "4", "-o",
                     "gpu-stage-" + name + "-before.png")
                time.sleep(1)
            before_state = query("gpu-control-state")
            require(before_state["perf_index"] == parameters["perf_index"]
                    and before_state["bandwidth_index"] == parameters["bandwidth_index"]
                    and before_state["wait_sleep_us"] == parameters["wait_sleep_us"]
                    and before_state["wait_spin_us"] == parameters["wait_spin_us"],
                    ("阶段开始参数读回不一致", name))
            call("window-start", "window-start", "gpu-" + name)
            ended = False
            try:
                start_sample = latest_sample(request, current)
                check_stage_sample(start_sample, game_pid, game_orientation, opened_bundle)
                start_us = start_sample["t_us"]
                observed = [telemetry(start_sample)]
                until = time.monotonic() + STAGE_SECONDS
                while time.monotonic() < until:
                    time.sleep(min(5.0, max(0.2, until - time.monotonic())))
                    sample = latest_sample(request, current)
                    check_stage_sample(sample, game_pid, game_orientation, opened_bundle)
                    observed.append(telemetry(sample))
                end_sample = latest_sample(request, current)
                check_stage_sample(end_sample, game_pid, game_orientation, opened_bundle)
                end_us = end_sample["t_us"]
                require(end_us - start_us >= (STAGE_SECONDS - 5) * 1_000_000, "阶段覆盖不足")
                observed.append(telemetry(end_sample))
                sampled_present = sum(item["present_events"] for item in observed)
                require(sampled_present > 0, "阶段采样未取得应用完成事件")
                call("window-end", "window-end", "gpu-" + name)
                ended = True
            finally:
                if not ended:
                    try:
                        request("window-end", "gpu-" + name)
                    except Exception:
                        pass
            if profile == "pressure":
                call("screenshot-" + name + "-after", "screenshot", "--scale", "4", "-o",
                     "gpu-stage-" + name + "-after.png")
            after_state = query("gpu-control-state")
            require(after_state["perf_index"] == parameters["perf_index"]
                    and after_state["bandwidth_index"] == parameters["bandwidth_index"]
                    and after_state["wait_sleep_us"] == parameters["wait_sleep_us"]
                    and after_state["wait_spin_us"] == parameters["wait_spin_us"],
                    ("阶段结束参数读回不一致", name))
            require(after_state.get("gpu_mhz") == before_state.get("gpu_mhz"), "阶段内 GPU 频率发生变化")
            stage = {
                "name": name,
                "parameters": parameters,
                "readback_before": before_state,
                "readback_after": after_state,
                "window": {"name": "gpu-" + name, "start_t_us": start_us, "end_t_us": end_us,
                           "seconds": round((end_us - start_us) / 1e6, 3)},
                "completion_evidence": {
                    "source": "app",
                    "pid": game_pid,
                    "sample_snapshots": len(observed),
                    "present_events_in_snapshots": sampled_present,
                    "app_frame_intervals_in_snapshots": sum(item["app_frame_intervals"] for item in observed),
                },
                "samples": observed,
            }
            state["stages"].append(stage)
            save(record, state)
            return stage

        run_stage("default", {"perf_index": default_perf, "bandwidth_index": default_bandwidth,
                              "wait_sleep_us": default_sleep, "wait_spin_us": default_spin})

        if profile == "pressure":
            perf_target = limits["perf_max"]
            bandwidth_target = limits["bandwidth_count"] - 1
            before_perf = query("gpu-control-state")
            after_perf = set_request(call, perf_target, bandwidth_target, wait_sleep, wait_spin)
            require(after_perf["generation"] > before_perf["generation"], "性能模式调整没有生效")
            deadline = time.monotonic() + SETTLE_SECONDS
            while time.monotonic() < deadline:
                time.sleep(1)
            run_stage("performance", {"perf_index": perf_target, "bandwidth_index": bandwidth_target,
                                      "wait_sleep_us": wait_sleep, "wait_spin_us": wait_spin})
        else:
            if default_bandwidth > 0:
                before_bandwidth = query("gpu-control-state")
                after_bandwidth = set_request(call, default_perf, 0, default_sleep, default_spin)
                require(after_bandwidth["generation"] > before_bandwidth["generation"], "带宽档位调整没有生效")
                deadline = time.monotonic() + SETTLE_SECONDS
                while time.monotonic() < deadline:
                    time.sleep(1)
                run_stage("bandwidth_down", {"perf_index": default_perf, "bandwidth_index": 0,
                                             "wait_sleep_us": default_sleep, "wait_spin_us": default_spin})
                before_reset = query("gpu-control-state")
                reset_bandwidth = set_request(call, default_perf, default_bandwidth,
                                              default_sleep, default_spin)
                require(reset_bandwidth["generation"] > before_reset["generation"], "带宽档位恢复没有生效")
                state["bandwidth_experiment"] = {
                    "status": "tested",
                    "bandwidth_count": preflight["limits"]["bandwidth_count"],
                    "default_bandwidth_index": default_bandwidth,
                    "experimental_bandwidth_index": 0,
                }
                deadline = time.monotonic() + SETTLE_SECONDS
                while time.monotonic() < deadline:
                    time.sleep(1)
            else:
                state["bandwidth_experiment"] = {
                    "status": "unavailable_single_table",
                    "bandwidth_count": preflight["limits"]["bandwidth_count"],
                }

            before_perf = query("gpu-control-state")
            after_perf = set_request(call, perf_down, default_bandwidth, default_sleep, default_spin)
            require(after_perf["generation"] > before_perf["generation"], "档位调整没有生效")
            deadline = time.monotonic() + SETTLE_SECONDS
            while time.monotonic() < deadline:
                time.sleep(1)
            run_stage("perf_down", {"perf_index": perf_down, "bandwidth_index": default_bandwidth,
                                    "wait_sleep_us": default_sleep, "wait_spin_us": default_spin})

            before_wait = query("gpu-control-state")
            after_wait = set_request(call, default_perf, default_bandwidth, wait_sleep, wait_spin)
            require(after_wait["generation"] > before_wait["generation"], "等待参数调整没有生效")
            deadline = time.monotonic() + SETTLE_SECONDS
            while time.monotonic() < deadline:
                time.sleep(1)
            run_stage("wait_fast", {"perf_index": default_perf, "bandwidth_index": default_bandwidth,
                                    "wait_sleep_us": wait_sleep, "wait_spin_us": wait_spin})
    except Exception as error:
        main_error = error
        state["error_type"] = type(error).__name__
        state["error"] = str(error)
    finally:
        try:
            before_restore = query("gpu-control-state")
            restored = parse_json(call("gpu-control-restore", "gpu-control", "restore"))
            restored_ok = restored.pop("ok", False)
            restored.update(ok=restored_ok)
            require(restored_ok is True, ("恢复默认参数失败", restored.get("status")))
            require(restored.get("perf_index") == default_perf
                    and restored.get("bandwidth_index") == default_bandwidth
                    and restored.get("wait_sleep_us") == default_sleep
                    and restored.get("wait_spin_us") == default_spin,
                    "恢复后读回不一致")
            require(restored.get("gpu_mhz") == restored.get("defaults", {}).get("gpu_mhz"),
                    "恢复后 GPU 频率不一致")
            require(restored.get("gx_ready") is True, "恢复后 GX 未就绪")
            state["restore"] = {"before": before_restore, "after": restored, "verified": True}
        except Exception as error:
            restore_error = error
            state["restore"] = {"verified": False, "error_type": type(error).__name__, "error": str(error)}
        if recording_started:
            try:
                call("open-monitor-stop", "open-app", MONITOR)
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    time.sleep(1)
                stopped = call("stop-recording", "ax", "press", *AX, "停止录制")
                require(stopped.get("dispatched") is True, "停止录制失败")
                state["recording"]["stopped"] = True
                save(record, state)
            except Exception as error:
                state["recording"]["stopped"] = False
                state["recording"]["stop_error"] = str(error)
                if main_error is None and restore_error is None:
                    restore_error = error
            finally:
                try:
                    request("ax", "close")
                except Exception:
                    pass
        state["elapsed_seconds"] = round(time.monotonic() - main_started, 3)
        state["ended_utc"] = utc_now()
        if main_error is not None:
            state["status"] = "failed"
        elif restore_error is not None:
            state["status"] = "restore_failed"
        else:
            state["status"] = "complete"
        save(record, state)
    if main_error is not None:
        raise main_error
    if restore_error is not None:
        raise restore_error
    return state


def exercise_genshin(request, directory, bundle=None):
    return exercise(request, directory, game="genshin", profile="pressure", bundle=bundle)
