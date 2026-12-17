import json
from pathlib import Path
import time


BUNDLE = "com.apple.Preferences"
ALLOCATED_BYTES = 268435456


def exercise(request, directory):
    directory = Path(directory)
    started = time.monotonic()
    milestones = {}
    summary = {"schema": "elish.storage-settings.capture.v1", "status": "running", "stages": {}, "events": []}

    def save():
        (directory / "storage.json").write_text(json.dumps(milestones, ensure_ascii=False, indent=2) + "\n")
        (directory / "storage-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")

    def remember(name):
        row = json.loads((directory / "requests.jsonl").read_text().splitlines()[-1])
        milestones[name] = row["file"]
        save()
        return row

    def step(name, *argv, network=False):
        reply = request(*argv, network=network)
        remember(name)
        return reply

    def event(kind, **fields):
        item = {"event": kind, "elapsed_s": round(time.monotonic() - started, 3)}
        item.update(fields)
        summary["events"].append(item)
        save()

    def find_buttons(label):
        reply = request("ax", "find", "--bundle", BUNDLE, "--type", "Button", "--label", label,
                        "--visible", "true", "-o", "storage-controls.json", network=True)
        if not isinstance(reply, dict) or reply.get("bundle") != BUNDLE:
            raise RuntimeError("设置控件查询失败")
        return reply.get("nodes", [])

    def press(label, identifier):
        reply = request("ax", "press", "--bundle", BUNDLE, "--type", "Button", "--label", label,
                        "--visible", "true", "--identifier", identifier, network=True)
        if not isinstance(reply, dict) or not reply.get("dispatched"):
            raise RuntimeError("按钮未响应: " + label)
        time.sleep(1.0)

    def foreground():
        request("open-app", BUNDLE)
        deadline = time.monotonic() + 22
        while time.monotonic() < deadline:
            try:
                info = request("ax", "find", "--bundle", BUNDLE, "--visible", "true",
                               "-o", "storage-foreground.json", network=True)
            except RuntimeError as error:
                if not any(token in str(error) for token in (
                    "AX bundle mismatch", "AX foreground changed", "AX primaryApp unavailable", "AX stale reference"
                )):
                    raise
            else:
                if isinstance(info, dict) and info.get("bundle") == BUNDLE and info.get("count", 0) > 0:
                    return
            time.sleep(0.5)
        raise TimeoutError("设置未进入前台")

    def general_root():
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            buttons = find_buttons("通用")
            if buttons:
                back = [row for row in buttons
                        if row.get("frame", [0, 0])[0] >= 300 and row.get("frame", [0, 0])[1] < 100]
                chosen = back[0] if back else buttons[0]
                press("通用", chosen["identifier"])
            if find_buttons("关于本机"):
                return
            time.sleep(0.5)
        raise RuntimeError("通用列表未显示关于本机")

    def open_storage():
        general_root()
        rows = find_buttons("iPad储存空间")
        if not rows:
            raise RuntimeError("未找到iPad储存空间入口")
        press("iPad储存空间", rows[0]["identifier"])

    def parse_tree(tree):
        nodes = tree.get("nodes", []) if isinstance(tree, dict) else []
        used = next((n.get("label") for n in nodes
                     if n.get("type") == "StaticText" and "已使用" in str(n.get("label"))), None)
        gauge = next((n.get("value") for n in nodes if n.get("label") == "可用容量" and n.get("value")), None)
        system_data = any(
            any(token in str(n.get("label")) for token in ("系统数据", "System Data")) for n in nodes
        )
        header = any(n.get("label") == "iPad储存空间" for n in nodes)
        return {
            "pid": tree.get("pid") if isinstance(tree, dict) else None,
            "count": len(nodes),
            "header": header,
            "used_text": used,
            "gauge": gauge,
            "system_data_visible": system_data,
        }

    def tree_request():
        reply = request("ax", "tree", "--bundle", BUNDLE, "-o", "storage-tree.json", network=True)
        if not isinstance(reply, dict) or reply.get("bundle") != BUNDLE:
            raise RuntimeError("AX树读取失败")
        return reply

    def record_stage(stage, parsed, volume, screenshot, settled, mode):
        volumes = volume.get("volumes", {}) if isinstance(volume, dict) else {}
        data = volumes.get("/private/var", {})
        root = volumes.get("/", {})
        summary["stages"][stage] = {
            "mode": mode,
            "settled": settled,
            "pid": parsed["pid"],
            "node_count": parsed["count"],
            "header": parsed["header"],
            "used_text": parsed["used_text"],
            "gauge": parsed["gauge"],
            "system_data_visible": parsed["system_data_visible"],
            "screenshot": screenshot.name if isinstance(screenshot, Path) else str(screenshot),
            "data_total": data.get("volume_size"),
            "data_available": data.get("volume_available"),
            "data_important_available": data.get("NSURLVolumeAvailableCapacityForImportantUsageKey"),
            "root_total": root.get("volume_size"),
            "root_available": root.get("volume_available"),
        }
        save()

    def wait_storage(stage, timeout=14):
        deadline = time.monotonic() + timeout
        tree = None
        parsed = None
        settled = False
        while time.monotonic() < deadline:
            tree = tree_request()
            parsed = parse_tree(tree)
            if parsed["header"] and parsed["used_text"] and parsed["gauge"] and parsed["system_data_visible"]:
                settled = True
                break
            time.sleep(1.0)
        if not settled:
            remember(stage + "-last-tree")
        time.sleep(0.8)
        tree = tree_request()
        remember(stage + "-tree")
        parsed = parse_tree(tree)
        volume_text = step(stage + "-volume", "storage-info")
        volume = json.loads(volume_text) if isinstance(volume_text, str) else {}
        screenshot = step(stage + "-shot", "screenshot", "--scale", "2", "-o", stage + ".png")
        record_stage(stage, parsed, volume, screenshot, settled, "reentered")
        event("captured", stage=stage, settled=settled, used_text=parsed["used_text"], gauge=parsed["gauge"])
        return parsed

    def live_snapshot(stage):
        tree = tree_request()
        remember(stage + "-tree")
        parsed = parse_tree(tree)
        volume_text = step(stage + "-volume", "storage-info")
        volume = json.loads(volume_text) if isinstance(volume_text, str) else {}
        screenshot = step(stage + "-shot", "screenshot", "--scale", "2", "-o", stage + ".png")
        record_stage(stage, parsed, volume, screenshot, parsed["system_data_visible"], "live")
        event("captured-live", stage=stage, used_text=parsed["used_text"], gauge=parsed["gauge"])
        return parsed

    window_started = False
    request("window-start", "storage")
    window_started = True
    try:
        foreground()
        open_storage()
        wait_storage("baseline")
        allocate_attempted = False
        released = False
        try:
            allocate_attempted = True
            response = step("allocated", "storage-check", "allocate")
            allocated = 0
            if isinstance(response, str):
                for field in response.split():
                    if field.startswith("allocated="):
                        allocated = int(field.split("=", 1)[1])
            if (not isinstance(response, str) or f"bytes={ALLOCATED_BYTES}" not in response
                    or allocated < ALLOCATED_BYTES):
                raise RuntimeError("storage-check 分配结果异常: " + str(response))
            event("allocated", response=response.strip())
            time.sleep(5.5)
            live_snapshot("written-live")
            open_storage()
            wait_storage("written")
        finally:
            if allocate_attempted and not released:
                try:
                    response = request("storage-check", "release")
                    remember("released")
                    released = True
                    if not isinstance(response, str) or "released" not in response:
                        raise RuntimeError("storage-check 释放结果异常: " + str(response))
                    event("released", response=response.strip())
                except Exception as error:
                    event("release-error", error=str(error))
                    raise
        time.sleep(5.5)
        live_snapshot("restored-live")
        open_storage()
        wait_storage("restored")
        summary["status"] = "complete"
        save()
    except Exception as error:
        summary["status"] = "failed"
        summary["error"] = f"{type(error).__name__}: {error}"
        save()
        raise
    finally:
        try:
            if window_started:
                step("window-end", "window-end", "storage")
        finally:
            request("ax", "close")
