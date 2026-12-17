import argparse
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import fcntl
from functools import cache
import hashlib
import json
import math
import mmap
import operator
import os
from pathlib import Path
import plistlib
import re
import runpy
import shlex
import subprocess
import sys
import tempfile

from elish_status_gate import evaluate
from wsl import elish_watchdog


SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DAG = runpy.run_path(str(SCRIPTS / "validate-dag.py"))
METRICS = runpy.run_path(str(SCRIPTS / "elish-run-metrics.py"))
SERIAL = "551038f4"
USB_ID = "18d1:d00d"
RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
COMPARISONS = {"<": operator.lt, "<=": operator.le, "==": operator.eq, ">=": operator.ge, ">": operator.gt}
ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, subprocess.SubprocessError)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_path(root, value, *, file=True):
    path = root / value
    require(path.is_relative_to(root) and ".." not in path.parts and path.resolve() == path,
            f"路径越界或含符号链接 {value}")
    if file:
        require(path.is_file() and path.stat().st_size > 0, f"缺少有效文件 {path}")
    return path


def read_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=DAG["read_unique_object"])


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@cache
def stage3():
    return runpy.run_path(str(SCRIPTS / "elish-preflight-stage3.py"))


def command(*args, cwd=ROOT, timeout=12, **env):
    return subprocess.check_output(
        args, cwd=cwd, timeout=timeout, stderr=subprocess.STDOUT,
        env={**os.environ, "DEVELOPER_DIR": "/Library/Developer/CommandLineTools",
             "PYTHONDONTWRITEBYTECODE": "1", **env},
    )


def commit(root):
    checkout, head = command("env", "DEVELOPER_DIR=/Library/Developer/CommandLineTools", "git",
                             "--no-replace-objects", "rev-parse", "--show-toplevel", "--verify", "HEAD^{commit}",
                             cwd=root).decode().splitlines()
    require(Path(checkout).resolve() == root, "建档和验收需要独立 Git 仓库的根目录")
    return head


def workspace(root):
    directory = checked_path(root, ".local/dag-live", file=False)
    directory.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=directory)


@contextmanager
def locked(root, exclusive):
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        fcntl.flock(descriptor, mode)
        yield
    finally:
        os.close(descriptor)


class Plan:
    def __init__(self, root, original=None):
        self.root = root
        self.source = checked_path(root, "NEXT_DAG_PLAN.json")
        self.original = self.source.read_bytes() if original is None else original
        self.sha256 = hashlib.sha256(self.original).hexdigest()
        self.data = json.loads(self.original, object_pairs_hook=DAG["read_unique_object"])
        self.nodes = DAG["validate"](self.data, root)
        self.suites = {suite["id"]: suite for suite in self.data["test_suites"]}
        self.done = {key for key, node in self.nodes.items() if node["status"] in DAG["COMPLETED"]}

    def ready(self):
        return [key for key, node in self.nodes.items()
                if node["status"] in {"ready", "pending"} and node["test_mode"] != "manual_release"
                and set(node["deps"]) <= self.done]

    def synchronized(self):
        markdown = checked_path(self.root, "NEXT_DAG_PLAN.md")
        expected = DAG["render"](self.data, self.nodes).encode()
        require(markdown.read_bytes() == expected,
                "计划 Markdown 已变化，请运行 validate-dag.py --write-markdown 后重新建档")
        return expected

    def parallel_nodes(self, suite):
        return {
            key: {field: self.nodes[key][field] for field in ("status", "report", "evidence")}
            for key in self.ready() if key not in suite["nodes"] and self.nodes[key].get("suite")
        }

    def describe(self, suite_id):
        require(suite_id in self.suites, f"未知测试包 {suite_id}")
        suite = self.suites[suite_id]
        keys = suite["nodes"]
        ready = self.ready()
        missing = {key: [dep for dep in self.nodes[key]["deps"] if dep not in self.done] for key in keys}
        return {
            **suite,
            "done": [key for key in keys if key in self.done],
            "ready": [key for key in keys if key in ready],
            "missing_deps": {key: deps for key, deps in missing.items() if deps},
            "blocked": {key: self.nodes[key]["blocker"] for key in keys if self.nodes[key]["status"] == "blocked"},
            "test_modes": {key: self.nodes[key]["test_mode"] for key in keys},
            "parallel_lanes": sorted({self.nodes[key]["lane"] for key in ready if key not in keys} - {suite["lane"]}),
        }


def inspect_image(root, value, attended, archive=None):
    suffix = "-nodog.img" if attended else "-debug-hil.img"
    require(value and str(value).endswith(suffix), f"请使用 --img 指定 {suffix} 镜像")
    path = checked_path(root, value, file=archive is None)
    require(archive is None or not path.exists(), "归档复核仅适用于已经移除暂存文件的镜像")
    tag = path.name.removesuffix(suffix)
    manifest_path = checked_path(path.parent, tag + ".manifest.json")
    report_path = checked_path(path.parent, "report.json")
    manifest = read_json(manifest_path)
    checks = stage3()
    invariants = checks["INVARIANTS"]
    hashes, name, report = checks["stage1_evidence"](report_path)
    checks["check_target_variant_and_watchdog"](path, name, report)
    target = report["target"]
    raw = archive.read(invariants.MAX_IMAGE_BYTES + 1) if archive is not None else None
    size = path.stat().st_size if raw is None else len(raw)
    require(manifest["tag"] == tag and name == manifest["image"] == path.name
            and size == target["image_bytes"] == manifest["image_bytes"] <= invariants.MAX_IMAGE_BYTES
            and hashes["baseline"] == manifest["baseline_sha256"]
            and all(invariants.is_sha256(value) for value in hashes.values()),
            "镜像名称、大小或构建来源与 Stage 1 记录不一致")
    boot = target["boot_configuration"]
    flags = invariants._parse_xnu_args(boot)
    require(boot == manifest["boot_configuration"] and flags.split() == manifest["args"]
            and manifest["watchdog_image_suffix"] is (not attended), "镜像启动配置与清单不一致")
    probes = [arg for arg in flags.split() if arg.startswith("elish-gui-probe-seconds=")]
    require(len(probes) == 1 and re.fullmatch(r"elish-gui-probe-seconds=[0-9]+", probes[0]),
            "启动参数缺少唯一的看门狗时长")
    seconds = int(probes[0].split("=")[1])
    if seconds > 600 or any(arg.partition("=")[0] == elish_watchdog.PROFILE for arg in manifest["args"]):
        elish_watchdog.check_args(manifest["args"])
    if attended:
        require([arg for arg in flags.split() if arg.startswith("elish-usb-log=")] == ["elish-usb-log=0"],
                "真人长测镜像的 USB 日志配置与配方不一致")
    markers = {key for _, key, value in invariants._iter_marker_entries(target["binary_markers"]) if value is True}
    require((seconds == 0) == attended and probes[0] in markers,
            "看门狗时长与二进制标记不一致")
    with (path.open("rb") if raw is None else nullcontext()) as source, \
         (mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) if raw is None else nullcontext(raw)) as image:
        sha256 = hashlib.sha256(image).hexdigest()
        require(sha256 == hashes["candidate"] == manifest["image_sha256"], "镜像 SHA-256 与报告或清单不一致")
        require(image.find(flags.encode()) >= 0, "镜像中缺少报告所列的完整启动参数")
        marker = "[elish-boot] wdt early arm"
        if not attended:
            require(marker in markers and image.find(marker.encode()) >= 0,
                    "镜像缺少早期看门狗标记")
    if seconds == elish_watchdog.SECONDS:
        pack=runpy.run_path(str(SCRIPTS / "elish-cache-pack.py"))
        actual,kernel=pack["watchdog_image"](path,raw)
        require(actual == manifest["args"] and kernel == manifest["kernel_sha256"] == manifest["payload"][pack["KERNEL"]],
                "R45 镜像中的实际启动参数或内核与清单不一致")
    return {"path": str(path.relative_to(root)), "sha256": sha256, "watchdog_seconds": seconds,
            "artifacts": hashes, "manifest_sha256": digest(manifest_path), "report_sha256": digest(report_path)}


def fastboot_host(device):
    require(device["serial"] == SERIAL, "目标设备序列号不一致")
    hosts = [host for host in ("mac", "win") if device[f"{host}_fb"] == "fastboot"]
    require(len(hosts) == 1, f"需要单台主机识别到 fastboot 设备 {SERIAL}")
    if hosts == ["win"] and os.environ.get("WSL_DISTRO_NAME") and not os.environ.get("ELISH_WIN_HOST"):
        identity = command(SCRIPTS / "elish-ssh.sh", "win-device").decode().strip()
        require(identity == f"{SERIAL} elish {USB_ID}", "Windows 设备身份不符")
        return "win"
    if hosts == ["win"]:
        prefix = [SCRIPTS / "elish-ssh.sh", "win-ps"]
        devices = command(*prefix, "fastboot.exe devices").decode()
        control = command(*prefix, r"Get-Item -Path HKLM:\SYSTEM\CurrentControlSet\Enum\USB\VID_18D1*PID_D00D\551038f4\Control"
                          r" | Select-Object -ExpandProperty Name").decode()
        require(re.search(r"(?i)\\VID_18D1&PID_D00D\\551038f4\\Control\s*$", control),
                f"Windows 未能确认活动 USB 设备 {USB_ID}")
    else:
        devices = command("fastboot", "devices").decode()
        ports = [plistlib.loads(command("ioreg", "-a", "-p", "IOUSB", "-l", "-w", "0"))]
        ids = []
        while ports:
            port = ports.pop()
            ports.extend(port.get("IORegistryEntryChildren", []))
            if port.get("USB Serial Number") == SERIAL:
                ids.append(f"{port['idVendor']:04x}:{port['idProduct']:04x}")
        require(ids == [USB_ID], f"Mac 未能确认唯一 USB 设备 {USB_ID}")
        product = command("fastboot", "-s", SERIAL, "getvar", "product", timeout=6).decode()
        require(re.search(r"(?m)^product:\s*elish\s*$", product), "fastboot 产品型号应为 elish")
    require(sum(row.split() == [SERIAL, "fastboot"] for row in devices.splitlines()) == 1,
            f"未确认 {SERIAL} 处于 fastboot")
    return hosts[0]


def probe():
    lock = ROOT / ".local/p2-work/board.lock"
    if lock.exists():
        with lock.open("rb") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise ValueError("Mac 的真机测试锁正在使用") from error
    with tempfile.TemporaryDirectory(dir=ROOT / ".local", prefix="live-status-") as cache:
        raw = command(SCRIPTS / "elish-status.sh", "--json", ELISH_HOOK_STATE_DIR=cache,
                      timeout=240 if os.environ.get("WSL_DISTRO_NAME") else 60)
    status = json.loads(raw, object_pairs_hook=DAG["read_unique_object"])
    stage3()["check_status_time"](status, 600)
    code, messages = evaluate(status, require_clean_hil=True)
    errors = messages if code else []
    if not errors:
        status["fastboot_host"] = fastboot_host(status["device"])
        status["usb_id"] = USB_ID
    return status, errors


def window_problem(suite, node, image):
    if not image or not image["watchdog_seconds"] or node["test_mode"] == "offline":
        return ""
    if suite["max_seconds"] == elish_watchdog.SECONDS and image["watchdog_seconds"] != elish_watchdog.SECONDS:
        return f"{node['id']} 需要 R45 的 900 秒镜像，当前镜像只有 {image['watchdog_seconds']} 秒"
    limit = min(suite["max_seconds"], image["watchdog_seconds"])
    minimum = max((rule["value"] for rule in node["metric_rules"].values()
                   if rule["unit"] == "s" and rule["op"] in {">=", ">", "=="}), default=0)
    if limit < 180:
        return f"{node['id']} 的看门狗窗口只有 {limit} 秒，低于实测包的 180 秒下限"
    if minimum > suite["max_seconds"]:
        return f"{node['id']} 需要连续采集 {minimum} 秒，超过测试包上限 {suite['max_seconds']} 秒"
    if minimum >= image["watchdog_seconds"]:
        return f"{node['id']} 需要连续采集 {minimum} 秒并留出启动时间，看门狗时限为 {image['watchdog_seconds']} 秒"
    return ""


def preflight(plan, suite, args):
    missing = []
    image = None
    status = None
    try:
        image = inspect_image(plan.root, args.img, args.attended_no_watchdog)
    except ERRORS as error:
        missing.append(str(error))
    try:
        status, errors = probe()
        missing.extend(errors)
    except ERRORS as error:
        missing.append(f"设备体检失败，{error}")
    candidates = [key for key in suite["ready"] if suite["test_modes"][key] in {"hil_auto", "hil_human"}]
    windows = {key: window_problem(suite, plan.nodes[key], image) for key in candidates}
    excluded = {key: message for key, message in windows.items() if message}
    ready = [key for key in candidates if key not in excluded]
    if not candidates:
        missing.append("当前没有满足依赖的真机节点")
        missing.extend(f"{key} 等待 {'、'.join(deps)}" for key, deps in suite["missing_deps"].items())
        missing.extend(f"{key} 受阻，{reason}" for key, reason in suite["blocked"].items())
        missing.extend(f"{key} 只需离线核验" for key in suite["ready"])
    elif not ready:
        missing.extend(excluded.values())
    if args.attended_no_watchdog and status and status.get("fastboot_host") == "win":
        missing.append("Windows 启动工具要求看门狗，真人长测需 Mac 直连")
    seconds = None if args.attended_no_watchdog or not image else min(suite["max_seconds"], image["watchdog_seconds"])
    next_step = "补齐缺失项并重新体检"
    if not missing:
        tier = "tier_2" if args.attended_no_watchdog else max(plan.nodes[key]["gate_tier"] for key in ready)
        if status["fastboot_host"] == "mac":
            instruction = shlex.join(["fastboot", "-s", SERIAL, "boot", image["path"]])
        else:
            instruction = shlex.join(["scripts/elish-ssh.sh", "win-hil", "--run", "RUN_ID",
                                      "--img", image["path"], "--max-seconds", str(seconds)])
        next_step = f"建档后通过 {tier} pre_review 全部机器检查并独占设备。仅在放行后由操作者执行 {instruction}"
    return {"suite_id": suite["id"], "go": not missing, "missing": missing, "ready": ready,
            "window_limits": excluded, "missing_deps": suite["missing_deps"], "prereq_summary": suite["prereq_summary"],
            "status": status, "image": image, "attended_no_watchdog": args.attended_no_watchdog,
            "max_seconds": seconds, "boot_authorized": False, "next_step": next_step}


def run_directory(root, suite, date, run_id):
    require(RUN_ID.fullmatch(run_id), "run-id 需要以字母或数字开头，且只含字母、数字、下划线或连字符")
    require(re.fullmatch(r"[0-9]{8}", date), "日期应采用 YYYYMMDD 格式")
    try:
        datetime.strptime(date, "%Y%m%d")
    except ValueError as error:
        raise ValueError(f"无效的实测日期 {date}") from error
    template = DAG["LIVE_DIRECTORY"]
    return checked_path(root, template.format(date=date, suite_id=suite["id"], run_id=run_id), file=False)


def session_data(plan, suite, date, run_id, img, attended, created, archive=None):
    require(type(attended) is bool and (not attended or suite["requires_human"] is True),
            "只有本次明确在场的真人测试包可以使用免看门狗模式")
    require(archive is None or img and not attended, "归档复核需要原始看门狗镜像记录")
    image = inspect_image(plan.root, img, attended, archive) if img or attended else None
    limits = {key: window_problem(suite, plan.nodes[key], image) for key in suite["ready"]}
    ready = [key for key in suite["ready"] if not limits[key]]
    if image:
        require(suite["ready"], f"{suite['id']} 目前没有满足前置条件的节点")
        require(ready, "、".join(limits.values()))
    return {"suite_id": suite["id"], "date": date, "run_id": run_id, "created_at": created,
            "commit": commit(plan.root), "plan_sha256": plan.sha256, "image": image,
            "canonical_sha256": hashlib.sha256(encode(plan.data)).hexdigest(), "parallel_nodes": plan.parallel_nodes(suite),
            "attended_no_watchdog": attended, "nodes": suite["nodes"], "ready": ready,
            "human_steps": suite["human_steps"], "auto_probes": suite["auto_probes"]}


def report_template(plan, suite, session, sha256):
    image = session["image"]
    lines = [f"# {suite['title']}实测报告", "", f"- 会话 `{session['run_id']}`，日期 `{session['date']}`。",
             f"- 提交 `{session['commit']}`。", f"- 会话 SHA-256 `{sha256}`。"]
    if image:
        lines.extend([f"- 镜像 `{image['path']}`。", f"- 镜像 SHA-256 `{image['sha256']}`。"])
        if session["attended_no_watchdog"]:
            lines.append("- 本次由用户在场主持免看门狗长测，结束后人工恢复并复核 fastboot。")
        else:
            seconds = min(suite["max_seconds"], image["watchdog_seconds"])
            lines.append(f"- 单次窗口至多 {seconds} 秒，记录看门狗自动返回 fastboot 的结果。")
    lines.extend(["", "## 验收条件", ""])
    for key in session["nodes"]:
        lines.append(f"- `{key}` {plan.nodes[key]['done_means']}")
    for title, field in (("真人操作", "human_steps"), ("自动采集", "auto_probes")):
        if session[field]:
            lines.extend(["", "## " + title, "", *(f"- [ ] {step}" for step in session[field])])
    lines.extend(["", "## 实测结果", "", ""])
    return "\n".join(lines)


def scaffold(plan, suite, args):
    run = run_directory(plan.root, suite, args.date, args.run_id)
    require(not run.exists(), f"会话目录已存在 {run}")
    plan.synchronized()
    session = session_data(plan, suite, args.date, args.run_id, args.img, args.attended_no_watchdog,
                           datetime.now(timezone.utc).isoformat())
    session_bytes = encode(session)
    sha256 = hashlib.sha256(session_bytes).hexdigest()
    results = {
        "session_sha256": sha256, "human_observation": "", "recovery": "",
        "nodes": {key: {"verdict": "", "observation": "", "evidence": {},
                        "metrics": dict.fromkeys(plan.nodes[key]["metric_rules"])}
                  for key in session["nodes"] if key not in suite["done"]},
    }
    run.parent.mkdir(parents=True, exist_ok=True)
    with workspace(plan.root) as temp:
        draft = Path(temp)
        (draft / "session.json").write_bytes(session_bytes)
        (draft / "REPORT.md").write_text(report_template(plan, suite, session, sha256))
        (draft / "results.json").write_bytes(encode(results))
        require(not run.exists() and plan.source.read_bytes() == plan.original
                and commit(plan.root) == session["commit"], "建档期间目录、提交或计划发生变化")
        draft.rename(run)
    relative = run.relative_to(plan.root)
    return {"suite_id": suite["id"], "run_dir": str(relative), "session": str(relative / "session.json"),
            "report": str(relative / "REPORT.md"), "results": str(relative / "results.json")}


def check_parallel_completion(plan, node, before, head, hashes):
    key = node["id"]
    require(node["status"] == "done" and before["status"] in {"pending", "ready"},
            f"其他节点 {key} 的状态变化超出允许范围")
    report = checked_path(plan.root, node["report"])
    run = report.parent
    for path in (run / "session.json", report, run / "results.json"):
        hashes[path] = digest(checked_path(run, path))
    peer = read_json(run / "session.json")
    results = read_json(run / "results.json")
    row = results["nodes"][key]
    suite = plan.suites[node["suite"]]
    require(peer["commit"] == head and peer["suite_id"] == suite["id"] and key in peer["ready"]
            and run_directory(plan.root, suite, peer["date"], peer["run_id"]) == run
            and report.name == "REPORT.md" and results["session_sha256"] == hashes[run / "session.json"]
            and row["verdict"] == "PASS", f"其他节点 {key} 的完成记录与本次提交不匹配")
    body = report.read_text()
    require(results["session_sha256"] in body and key in body and "PASS" in body, f"缺少 {key} 的完成报告")
    check_observation(row["observation"], body, key)
    files = raw_evidence(run, row, body, peer, hashes)
    check_measurements(node, row, files)
    if node["test_mode"] != "offline":
        check_hardware(node, files, peer, results)
    names = [run / "session.json", report, run / "results.json", *files]
    allowed = [*before["evidence"], *(str(path.relative_to(plan.root)) for path in names)]
    require(node["evidence"] == list(dict.fromkeys(allowed)), f"其他节点 {key} 的证据发生额外变化")


def initial_plan(plan, suite, session, hashes):
    if plan.sha256 == session["plan_sha256"]:
        return plan
    original = json.loads(plan.original, object_pairs_hook=DAG["read_unique_object"])
    changed = []
    for node in original["nodes"]:
        key = node["id"]
        before = session["parallel_nodes"].get(key)
        if before is None:
            continue
        require(key not in suite["nodes"] and set(before) == {"status", "report", "evidence"},
                f"会话记录包含非法的并行节点 {key}")
        if any(node[field] != value for field, value in before.items()):
            changed.append(key)
            node.update(before)
    restored = encode(original)
    require(changed and hashlib.sha256(restored).hexdigest() == session["canonical_sha256"],
            "计划发生变化，当前测试包、依赖或其他节点的验收约定需要重新核对")
    baseline = Plan(plan.root, restored)
    for key in changed:
        check_parallel_completion(plan, plan.nodes[key], session["parallel_nodes"][key], session["commit"], hashes)
    return baseline


def load_session(plan, suite, run, archive=None):
    paths = [checked_path(run, name) for name in ("session.json", "REPORT.md", "results.json")]
    hashes = {path: digest(path) for path in paths}
    session_path, report_path, results_path = paths
    session = read_json(session_path)
    require(run_directory(plan.root, suite, session["date"], session["run_id"]) == run, "会话目录不匹配")
    created = datetime.fromisoformat(session["created_at"])
    require(created <= datetime.now(timezone.utc), "会话时间超前")
    img = session["image"]["path"] if session["image"] is not None else None
    require(commit(plan.root) == session["commit"], "建档后的 Git 提交已变化")
    baseline = initial_plan(plan, suite, session, hashes)
    expected = session_data(baseline, baseline.describe(suite["id"]), session["date"], session["run_id"], img,
                            session["attended_no_watchdog"], session["created_at"], archive)
    expected["plan_sha256"] = session["plan_sha256"]
    require(encode(expected) == session_path.read_bytes(), "会话、镜像、计划或 Git 提交已经变化")
    results = read_json(results_path)
    sha256 = hashes[session_path]
    require(results["session_sha256"] == sha256, "结果与会话指纹不匹配")
    require(set(results["nodes"]) <= set(session["nodes"]), "检测到跨包结果")
    template = report_template(plan, suite, session, sha256)
    report = report_path.read_text()
    require(report.replace("- [x] ", "- [ ] ").startswith(template), "报告头或会话信息不匹配")
    body = report[len(template):].strip()
    require(body, "报告缺少实测结果")
    return session, results, body, hashes, paths


def selected_nodes(plan, session, results, requested, apply):
    require(not apply or requested, "写回时必须明确指定 --pass-nodes")
    rows = results["nodes"]
    keys = ([name.strip() for name in requested.split(",")] if requested is not None
            else [name for name, row in rows.items() if row["verdict"]])
    require(keys and len(set(keys)) == len(keys), "需要提供不重复的实测节点")
    for key in keys:
        require(key in session["nodes"] and key in rows, f"{key} 缺少本测试包的实测记录")
        node = plan.nodes[key]
        require(key in session["ready"], f"{key} 建档时尚未就绪或采集窗口不足")
        require(node["status"] in {"ready", "pending"} and node["test_mode"] in {"offline", "hil_auto", "hil_human"},
                f"{key} 当前状态或执行方式禁止验收")
        verdict = rows[key]["verdict"]
        require(verdict == "PASS" or (requested is None and verdict == "FAIL"), f"{key} 缺少可核验的结论")
        if verdict == "PASS":
            missing = [dep for dep in node["deps"] if dep not in plan.done]
            require(not missing, f"{key} 尚缺前置验收 {', '.join(missing)}")
    return keys


def check_observation(text, report, name):
    require(isinstance(text, str) and text.strip() == text and len(text) >= 4
            and text.upper() not in {"PASS", "FAIL"} and text in report, f"报告缺少 {name} 的具体观察")


def raw_evidence(run, row, report, session, hashes):
    paths = []
    created = datetime.fromisoformat(session["created_at"]).timestamp()
    for name, expected in row["evidence"].items():
        require(not Path(name).is_absolute() and str(Path(name)) == name and "\\" not in name
                and DAG["valid_text"](name), f"原始证据路径无效 {name}")
        path = checked_path(run, name)
        require(name not in {"REPORT.md", "session.json", "results.json"} and name in report,
                f"报告缺少原始证据路径或引用了会话文件 {name}")
        stat = path.stat()
        require(stat.st_nlink == 1 and (stat.st_mtime >= created or path.name == "pregate.json"),
                f"证据来源或时间无效 {name}")
        if path not in hashes:
            hashes[path] = digest(path)
        require(expected == hashes[path], f"证据 SHA-256 不一致 {name}")
        paths.append(path)
    require(any(path.suffix == ".log" for path in paths), "缺少原始日志 .log")
    return paths


def check_rule(name, value, rule):
    require(type(value) in (int, float) and math.isfinite(value), f"{name} 缺少有限数值")
    unit = rule["unit"]
    require(unit == "dB" or value >= 0, f"{name} 不能为负数")
    if unit in {"count", "B", "px", "levels"}:
        require(type(value) is int, f"{name} 需要整数")
    if unit in {"%", "pp", "SSIM"}:
        require(value <= (1 if unit == "SSIM" else 100), f"{name} 超出取值范围")
    if unit in {"FPS", "us"}:
        require(value > 0, f"{name} 必须大于零")
    require(COMPARISONS[rule["op"]](value, rule["value"]),
            f"{name} 实测 {value}，验收要求 {rule['op']} {rule['value']} {rule['unit']}")


def check_measurements(node, row, paths):
    require(set(row["metrics"]) == set(node["metric_rules"]), f"{node['id']} 的实测指标与计划不匹配")
    logs = {row["evidence"][name] for name in row["evidence"] if name.endswith(".log")}
    measurements = []
    for path in paths:
        if path.suffix != ".json" or path.name == "pregate.json":
            continue
        data = read_json(path)
        if not isinstance(data, dict) or "metrics" not in data:
            continue
        linked = data.get("log_sha256")
        linked = [linked] if isinstance(linked, str) else linked
        require(isinstance(linked, list) and linked and set(linked) <= logs,
                f"{path.name} 的 log_sha256 未关联本次原始日志")
        require(isinstance(data["metrics"], dict), f"{path.name} 的原始测量数据格式无效")
        measurements.append(data)
    for name, rule in node["metric_rules"].items():
        value = row["metrics"].get(name)
        check_rule(name, value, rule)
        sources = [data for data in measurements if isinstance(data, dict) and name in data.get("metrics", {})]
        require(sources, f"{node['id']} 缺少 {name} 的原始测量 JSON")
        for data in sources:
            raw = data["metrics"][name]
            require(type(raw) in (int, float) and raw == value, f"{name} 与原始测量结果不一致")
            if node["suite"] == "bangdream-120" and name.endswith(("_fps", "_mean_us", "_p99_us")):
                scene = "login" if name.startswith("login_") else "gameplay"
                require(data.get("source") == "foreground_app" and data.get("bundle_id") == "com.bilibili.star"
                        and data.get("scene") == scene, f"需要邦多利 {scene} 前台应用的独立有效帧记录")


def check_gate(node, session, gate):
    tier = "tier_2" if session["attended_no_watchdog"] else node["gate_tier"]
    if gate["phase"] == "pre_boot":
        require(gate.get("ready_for_hil") is True, "pre_boot 未放行本次真机测试")
    else:
        require(gate["phase"] == "pre_review" and "ready_for_hil" not in gate,
                "临时验证需要完整的机器检查回执")
        if session["attended_no_watchdog"]:
            require(session["image"]["watchdog_seconds"] == 0 and session["image"]["path"].endswith("-nodog.img")
                    and gate["review_mode"] == "full_stage2" and gate["receipt_paths"]["provenance"],
                    "当次真人临时启动需要免看门狗镜像、完整构建来源及 tier_2 机器检查")
    required = {"status_age", "status_gate", "verify_invariants", "stage3", "check_docs", "validate_dag", "test_gates"}
    require(required <= {item["step"] for item in gate["checks"]}
            and all(item["status"] == "PASS" and type(item["returncode"]) is int
                    and item["returncode"] == 0 for item in gate["checks"]),
            "机器门禁缺项或检查失败")
    require(gate["tier"] in {"tier_1", "tier_2"} and gate["tier"] >= tier
            and gate["status"] == gate["pregate_status"] == "PASS"
            and gate["stage3_status"] == "PASS" and gate["invariants_summary"] == "PASS (0 blocks)"
            and type(gate["closed_inventory_count"]) is int and type(gate["verified_patch_count"]) is int
            and gate["closed_inventory_count"] == gate["verified_patch_count"] > 0
            and gate["git_head"] == session["commit"] and gate["artifacts"] == session["image"]["artifacts"],
            f"缺少匹配本次提交、镜像与 {tier} 级别的启动门禁凭据")
    sampled = datetime.fromisoformat(gate["status_ts"])
    age = (datetime.fromisoformat(session["created_at"]) - sampled).total_seconds()
    require(sampled.utcoffset() == timezone.utc.utcoffset(None) and age <= 600
            and sampled <= datetime.now(timezone.utc), "启动门禁的状态时间不属于本次会话")


def check_telemetry(node, path, session):
    text = path.read_text(errors="replace")
    report = METRICS["measure"](path, text)
    violations = METRICS["check_budgets"](report, ["gpu_faults=0"])
    require(not report["errors"] and not violations, f"{path.name} 指标异常 {report['errors'][:3] + violations}")
    seconds = session["image"]["watchdog_seconds"]
    if seconds:
        elish_watchdog.check_serial(text,seconds)
        require(report["swaps"]["t"] >= seconds - 3, "串口没有覆盖看门狗截止前的最后一个采样周期")
    else:
        watchdog = re.findall(r"(?m)^\[c3-gui\] watchdog start duration=(\d+)$", text)
        require(not any(int(value) for value in watchdog), "真人免看门狗会话出现活动看门狗")
    if node["id"] == "P2-DISPLAY-120HZ":
        samples = [w for w in report["windows"] if w["hz"] == 120 and w["intervals"] > 0]
        require(samples, "缺少完整的 120 Hz 帧间隔窗口")
        for window in samples:
            intervals = window["intervals"]
            missed = window["missed_refreshes"]
            values = {"mean_us": window["mean_us"], "on_time_pct": 100 * window["on_time"] / intervals,
                      "missed_pct": 100 * missed / (intervals + missed)}
            for name, value in values.items():
                check_rule(name, value, node["metric_rules"][name])
    if node["id"] == "P2-ZEROCOPY-SCANOUT":
        require(report["swaps"]["copied"] == 0 and report["scanout"]["direct_flips"] > 0,
                "直接扫描输出或复制计数未通过")


def check_hardware(node, paths, session, results):
    require(session["image"] is not None, "真机验收需要建档时指定实际镜像")
    expected = "manual" if session["attended_no_watchdog"] else "watchdog"
    require(results["recovery"] == expected, f"会话结束方式需要记录为 {expected}")
    gates = [path for path in paths if path.name == "pregate.json"]
    logs = [path for path in paths if path.name in {"telemetry.log", "console.log"}]
    screenshots = [path for path in paths if path.suffix.lower() == ".png"]
    require(gates and logs and screenshots, "真机验收缺少 pregate.json、串口日志或 PNG 截图")
    if session["attended_no_watchdog"]:
        require(len(gates) == len(logs) == 1, "一次真人免看门狗授权只适用于同一次临时启动")
    row = results["nodes"][node["id"]]
    if node["id"] == "BOOT-STABILITY" and row["verdict"] == "PASS":
        count = row["metrics"]["consecutive_boots"]
        require(len({digest(path) for path in logs}) == count == row["metrics"]["automatic_returns"],
                "连续启动次数、独立串口日志数和自动恢复次数不匹配")
    for path in gates:
        check_gate(node, session, read_json(path))
    for path in screenshots:
        info = command("magick", "identify", "-format", "%m %w %h", "png:" + str(path)).decode()
        require(re.fullmatch(r"PNG [1-9]\d* [1-9]\d*", info), f"截图解码失败 {path.name}")
    if row["verdict"] == "PASS":
        for path in logs:
            check_telemetry(node, path, session)


def publish(plan, previous_markdown, session, hashes):
    root = plan.root
    markdown = checked_path(root, "NEXT_DAG_PLAN.md")
    with workspace(root) as temp:
        stage = Path(temp)
        for name in {name for node in plan.nodes.values() for name in node["evidence"]}:
            source = checked_path(root, name)
            target = checked_path(stage, name, file=False)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.link(source, target)
        proposed = stage / plan.source.name
        proposed.write_bytes(encode(plan.data))
        command(sys.executable, "-B", SCRIPTS / "validate-dag.py", "--root", stage, "--write-markdown", cwd=root)
        rendered = stage / markdown.name
        require(rendered.read_text() == DAG["render"](plan.data, plan.nodes), "计划生成结果与校验器不一致")
        require(all(digest(checked_path(root, path)) == expected for path, expected in hashes.items()),
                "验收期间原始证据或报告发生变化")
        if session["image"]:
            current = inspect_image(root, session["image"]["path"], session["attended_no_watchdog"])
            require(current == session["image"], "验收期间镜像发生变化")
        require(commit(root) == session["commit"] and checked_path(root, plan.source).read_bytes() == plan.original
                and checked_path(root, markdown).read_bytes() == previous_markdown, "验收期间计划、提交或 Markdown 发生变化")
        try:
            proposed.replace(plan.source)
            rendered.replace(markdown)
        except BaseException:
            if not proposed.exists() and rendered.exists():
                proposed.write_bytes(plan.original)
                proposed.replace(plan.source)
            raise


def finalize(plan, suite, args):
    previous_markdown = plan.synchronized()
    run = checked_path(plan.root, args.run_dir, file=False)
    parts = run.relative_to(plan.root).parts
    require(run.is_dir() and len(parts) == 3 and parts[0] == "sprints"
            and parts[2].startswith(f"live-{suite['id']}-"), "需要本测试包的会话目录")
    require(not (args.apply and args.image_stdin), "从归档复核仅可用于只读验收")
    session, results, report, hashes, common = load_session(plan, suite, run, sys.stdin.buffer if args.image_stdin else None)
    keys = selected_nodes(plan, session, results, args.pass_nodes, args.apply)
    evidence = {}
    hardware = False
    attended_logs = set()
    for key in keys:
        node = plan.nodes[key]
        row = results["nodes"][key]
        require(key in report and row["verdict"] in report, f"报告缺少 {key} 的验收结论")
        check_observation(row["observation"], report, key)
        paths = raw_evidence(run, row, report, session, hashes)
        if row["verdict"] == "PASS":
            check_measurements(node, row, paths)
        if node["test_mode"] != "offline":
            hardware = True
            check_hardware(node, paths, session, results)
            if session["attended_no_watchdog"]:
                attended_logs.update(hashes[path] for path in paths if path.name in {"telemetry.log", "console.log"})
                require(len(attended_logs) == 1, "本次免看门狗授权不能合并多次启动记录")
        if node["test_mode"] == "hil_human" or session["attended_no_watchdog"]:
            check_observation(results["human_observation"], report, "真人操作")
        evidence[key] = [str(path.relative_to(plan.root)) for path in [*common, *paths]]
    recovery = None
    if hardware:
        status, errors = probe()
        require(not errors, "结束时设备状态异常 " + "、".join(errors))
        require(not session["attended_no_watchdog"] or status["fastboot_host"] == "mac",
                "真人免看门狗会话需在 Mac 直连复核")
        recovery = {name: status[name] for name in ("ts", "device", "fastboot_host", "usb_id")}
    passed = [key for key in keys if results["nodes"][key]["verdict"] == "PASS"]
    before = set(plan.ready())
    for key in passed:
        node = plan.nodes[key]
        node["report"] = str((run / "REPORT.md").relative_to(plan.root))
        node["evidence"] = list(dict.fromkeys([*node["evidence"], *evidence[key]]))
        node["status"] = "done"
        plan.done.add(key)
    DAG["validate"](plan.data, plan.root)
    if args.apply:
        publish(plan, previous_markdown, session, hashes)
    return {"suite_id": suite["id"], "run_dir": str(run.relative_to(plan.root)), "pass_nodes": passed,
            "applied": args.apply, "evidence": evidence, "recovery": recovery,
            "unlocked": [key for key in plan.ready() if key not in before]}


def execute(args):
    root = args.root.resolve(strict=True)
    with locked(root, args.action == "scaffold" or getattr(args, "apply", False)):
        plan = Plan(root)
        if args.action == "list":
            return {"suites": [plan.describe(name) for name in plan.suites]}
        suite = plan.describe(args.suite)
        if getattr(args, "attended_no_watchdog", False):
            require(suite["requires_human"], "无人值守测试包必须使用看门狗")
        actions = {"preflight": preflight, "scaffold": scaffold, "finalize": finalize}
        return actions[args.action](plan, suite, args)


def show(action, result):
    if action == "list":
        for suite in result["suites"]:
            print(f"{suite['id']}  {suite['title']}  {suite['lane']}")
            print("  已完成", "、".join(suite["done"]) or "无")
            ready = [f"{name} ({suite['test_modes'][name]})" for name in suite["ready"]]
            print("  当前可测", "、".join(ready) or "无")
            for key, missing in suite["missing_deps"].items():
                print(f"  {key} 等待 {'、'.join(missing)}")
            for key, reason in suite["blocked"].items():
                print(f"  {key} 受阻，{reason}")
            print("  可并行准备", "、".join(suite["parallel_lanes"]) or "无")
    elif action == "preflight":
        print(result["suite_id"], f"go={str(result['go']).lower()}", result["prereq_summary"])
        print("可测真机节点", "、".join(result["ready"]) or "无")
        if result["status"]:
            state = result["status"]
            print("设备", state["device"]["serial"], state.get("fastboot_host", "待核验"), state.get("usb_id", ""))
            ssh = state["ssh"]
            print("Windows", "在线" if ssh["win"] else "离线", "WSL", "在线" if ssh["wsl"] else "离线",
                  "HIL", state["hil"]["lock"])
            print("配额用量", "、".join(f"{key} {value} GiB" for key, value in state["quota_gib"].items()))
        if result["image"]:
            print("镜像 SHA-256", result["image"]["sha256"])
            if result["attended_no_watchdog"]:
                print("本次由用户在场主持长测，结束后人工恢复 fastboot。")
            else:
                print("单次窗口上限", result["max_seconds"], "秒")
        for item in result["missing"]:
            print("待处理", item)
        if result["ready"]:
            for item in result["window_limits"].values():
                print("时长不足", item)
        print(result["next_step"])
    elif action == "scaffold":
        print("已建档", result["session"], result["report"], result["results"])
    else:
        print("已写回" if result["applied"] else "仅核验", "、".join(result["pass_nodes"]) or "无通过节点")
        print("新增可测节点", "、".join(result["unlocked"]) or "无")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main():
    parser = Parser(description="查看实测包、核验设备状态、记录会话和更新验收结果。", allow_abbrev=False)
    parser.add_argument("--root", type=Path, default=ROOT, help="计划和实测文件所属的仓库")
    parser.add_argument("--json", action="store_true", help="使用 JSON 输出")
    commands = parser.add_subparsers(dest="action", required=True)
    for name, description in (("list", "查看各测试包"), ("preflight", "只读体检"),
                              ("scaffold", "创建实测记录"), ("finalize", "核验或写回实测结果")):
        sub = commands.add_parser(name, help=description, allow_abbrev=False)
        sub.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="使用 JSON 输出")
        if name != "list":
            sub.add_argument("suite", help="测试包 ID")
        if name in {"scaffold", "preflight"}:
            sub.add_argument("--img", type=Path, help="同目录需有 Stage 1 报告和构建清单")
            sub.add_argument("--attended-no-watchdog", action="store_true",
                             help="仅在本人明确在场、全程配合并负责人工恢复时指定本次免看门狗长测")
        if name == "scaffold":
            sub.add_argument("--run-id", required=True)
            sub.add_argument("--date", default=datetime.now().strftime("%Y%m%d"))
        if name == "finalize":
            sub.add_argument("--run-dir", type=Path, required=True)
            sub.add_argument("--image-stdin", action="store_true", help="从标准输入读取完整归档镜像进行只读复核")
            sub.add_argument("--pass-nodes", help="用逗号分隔的节点 ID")
            sub.add_argument("--apply", action="store_true", help="将通过的节点写入计划并生成 Markdown")
    try:
        args = parser.parse_args()
        result = execute(args)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        else:
            show(args.action, result)
    except ERRORS as error:
        message = str(error)
        if isinstance(error, subprocess.CalledProcessError) and error.output:
            message += " " + error.output.decode(errors="replace").strip()[:500]
        if "--json" in sys.argv:
            print(json.dumps({"error": message}, ensure_ascii=False))
        else:
            print(f"实测检查失败，{message}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
