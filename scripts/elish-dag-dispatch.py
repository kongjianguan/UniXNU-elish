import argparse
from contextlib import closing, contextmanager
import fcntl
import hashlib
import json
from pathlib import Path
import runpy
import sqlite3
import subprocess
from uuid import uuid4


ROOT = Path(__file__).resolve().parent.parent
VALIDATOR = runpy.run_path(str(ROOT / "scripts/validate-dag.py"))
ACTIVE = {"reserved", "dispatched"}
AUTO_MODES = {"offline", "hil_auto"}
PROJECT_ID = "mxgzloobvue5actbdeu"
SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (
    id TEXT PRIMARY KEY,
    node TEXT NOT NULL,
    dag_commit TEXT NOT NULL,
    worktree TEXT NOT NULL,
    lead TEXT NOT NULL,
    title TEXT NOT NULL UNIQUE,
    locks TEXT NOT NULL,
    tier TEXT NOT NULL,
    state TEXT NOT NULL,
    claimed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    thread TEXT UNIQUE,
    result TEXT,
    decided_at TEXT,
    retry_reason TEXT
);
"""


def execute(*args, directory=ROOT):
    return subprocess.run(
        args, cwd=directory, check=True, capture_output=True, text=True, timeout=90,
    ).stdout.strip()


def git(*args, directory=ROOT):
    return execute("env", "DEVELOPER_DIR=/Library/Developer/CommandLineTools",
                   "git", "--no-replace-objects", *args, directory=directory)


def repository():
    common_dir = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
    return common_dir, common_dir.parent / ".local/dag-dispatch/attempts.sqlite3"


@contextmanager
def dispatch_lock(state):
    state.parent.mkdir(parents=True, exist_ok=True)
    with state.with_suffix(".lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def read_attempts(state):
    if not state.exists():
        return []
    with closing(sqlite3.connect(f"{state.as_uri()}?mode=ro", uri=True, timeout=15)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in attempts(db)]


def working_plan(root):
    data = json.loads((root / "NEXT_DAG_PLAN.json").read_text(),
                      object_pairs_hook=VALIDATOR["read_unique_object"])
    return VALIDATOR["validate"](data, root)


def plan(main_root):
    commit = git("rev-parse", "refs/heads/main^{commit}")
    data = json.loads(git("show", f"{commit}:NEXT_DAG_PLAN.json"),
                      object_pairs_hook=VALIDATOR["read_unique_object"])
    if "lanes" not in data:
        raise ValueError(f"main 的计划 {commit[:12]} 缺少 lanes，可用 next --working-tree 预览当前工作树")
    return commit, VALIDATOR["validate"](data, main_root)


def active_auto_threads(nodes):
    threads = json.loads(execute("alma", "threads", "--all", "--project", PROJECT_ID, "--json"))
    if not isinstance(threads, list):
        raise ValueError("无法核实 Alma 在途线程")
    active = []
    for thread in threads:
        title = thread.get("title") or ""
        if thread["archived"] or "[AUTO]" not in title:
            continue
        name = title.split("[AUTO]", 1)[1].split(":", 1)[0].strip()
        if name not in nodes:
            raise ValueError(f"请先核对计划外的在途线程 {thread['id']}（{name}）")
        if nodes[name]["status"] in VALIDATOR["COMPLETED"]:
            continue
        active.append({
            "id": thread["id"], "node": name, "state": "dispatched",
            "locks": json.dumps(nodes[name]["resource_locks"]), "updatedAt": thread["updatedAt"],
        })
    return active


def manual_entry(node):
    if node.get("test_mode") == "manual_release":
        return "由所有者主持发布验收，使用 python3 -B scripts/elish-live-test.py list 核对前置实测"
    if node.get("test_mode") == "hil_human":
        suite = node.get("suite")
        command = f"preflight {suite}" if suite else "list"
        return f"真人在场后运行 python3 -B scripts/elish-live-test.py {command}"


def shared_resource(node, lane, locks):
    shared = set(node["resource_locks"]).intersection(locks)
    if shared:
        return f"资源锁 {', '.join(sorted(shared))}"
    if lane and node["lane"] == lane:
        return f"泳道 {lane}"


def blockers(node, nodes, rows):
    reasons = []
    if node.get("test_mode") not in AUTO_MODES:
        reasons.append(manual_entry(node) or "缺少可自动派发的 test_mode")
    if node["status"] not in {"ready", "pending"}:
        reasons.append(node.get("blocker") or f"DAG 状态为 {node['status']}")
    for dependency in node["deps"]:
        if nodes[dependency]["status"] not in VALIDATOR["COMPLETED"]:
            reasons.append(f"等待先决任务 {dependency} 验收并更新 main")
    for row in rows:
        if row["node"] == node["id"] and row["state"] != "released":
            reasons.append(f"尝试 {row['id']} 状态为 {row['state']}")
        elif row["state"] in ACTIVE:
            lane = nodes.get(row["node"], {}).get("lane")
            if conflict := shared_resource(node, lane, json.loads(row["locks"])):
                reasons.append(f"在途任务 {row['node']}（{row['id']}）占用{conflict}")
    return reasons


def schedule(nodes, rows, names=None):
    candidates = list(dict.fromkeys(names)) if names else [
        name for name, node in nodes.items() if node["status"] not in VALIDATOR["COMPLETED"]
    ]
    selected = []
    waiting = {}
    manual = {}
    for name in candidates:
        node = nodes[name]
        if entry := manual_entry(node):
            manual[name] = entry
        if reasons := blockers(node, nodes, rows):
            waiting[name] = reasons
            continue
        for other in selected:
            if conflict := shared_resource(node, other["lane"], other["resource_locks"]):
                waiting[name] = [f"与本批次的 {other['id']} 共用{conflict}"]
                break
        else:
            fields = ("id", "lane", "test_mode", "model_tier", "resource_locks")
            selected.append({key: node[key] for key in fields})
    return {"ready": [item["id"] for item in selected], "batch": selected,
            "blocked": waiting, "manual": manual}


def task_limits(node):
    mode = node["test_mode"]
    if mode == "offline":
        boundary = "仅执行离线任务，禁止启动、操作或刷写设备。"
    elif mode == "hil_auto":
        boundary = (
            "真机验证须通过对应门禁并取得设备锁。仅允许临时启动带看门狗的 -debug-hil.img，"
            "每次窗口遵守镜像和测试包时限，最长 600 秒。核实 551038f4 自动返回 fastboot"
            "（18d1:d00d）。禁止持久刷写。连续两次读数完全一致时停止重复启动，检查代码和反汇编。"
        )
    else:
        raise ValueError(f"禁止自动派发 {mode}")
    return f"泳道 {node['lane']}，模式 {mode}，门禁 {node['gate_tier']}。{boundary}"


def attempts(db):
    return db.execute("SELECT * FROM attempts ORDER BY claimed_at, id").fetchall()


def record(db, attempt_id):
    row = db.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
    if row is None:
        raise ValueError(f"未知尝试 {attempt_id}")
    return row


def lead_status(lead):
    status = json.loads(execute("alma", "lead", "status", "--lead", lead, "--json"))
    if status["lead"]["ref"] != lead:
        raise ValueError("Alma lead 标识不匹配")
    return status


def observe(db, row, status):
    matches = [child for child in status["children"] if child["title"] == row["title"]]
    if len(matches) > 1:
        raise ValueError("同一尝试对应多个 Alma 线程，保留资源锁等待核对")
    if not matches:
        return None
    child = matches[0]
    if row["thread"] and row["thread"] != child["ref"]:
        raise ValueError("Alma 线程标识已变化")
    if row["state"] == "reserved":
        with db:
            db.execute(
                "UPDATE attempts SET state = 'dispatched', thread = ? WHERE id = ? AND state = 'reserved'",
                (child["ref"], row["id"]),
            )
    return {key: child[key] for key in ("ref", "n", "state")}


def dispatch_one(db, args, commit, nodes, name, worktree, brief):
    node = nodes[name]
    attempt_id = uuid4().hex
    title = f"{name} [{attempt_id}]"
    with db:
        db.execute("BEGIN IMMEDIATE")
        if git("rev-parse", "refs/heads/main^{commit}") != commit:
            raise ValueError("main 已更新，请重新核对剩余节点")
        rows = attempts(db)
        reasons = blockers(node, nodes, rows)
        if any(row["worktree"] == str(worktree) and row["state"] in ACTIVE for row in rows):
            reasons.append(f"工作树 {worktree} 已被领取")
        if reasons:
            raise ValueError("。".join(reasons))
        db.execute(
            """INSERT INTO attempts (id, node, dag_commit, worktree, lead, title, locks, tier, state)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'reserved')""",
            (attempt_id, name, commit, str(worktree), args.lead, title,
             json.dumps(node["resource_locks"]), node["gate_tier"]),
        )
    prompt = (
        f"DAG 节点 {name}，计划提交 {commit}，尝试 {attempt_id}。{task_limits(node)}"
        f"执行目录 {worktree}。读取该提交的 NEXT_DAG_PLAN.json 和当前 AGENTS.md。"
        "按任务说明与节点验收条件执行，保留实际回执。提交报告包含尝试编号、"
        "执行结果、证据和未满足条件。由 lead 核验后更新 DAG。\n\n"
        f"本次授权范围\n{brief}"
    )
    print(json.dumps({"reserved": attempt_id, "node": name, "lane": node["lane"],
                      "model_tier": node["model_tier"]}, ensure_ascii=False), flush=True)
    execute("alma", "lead", "spawn", "--lead", args.lead, "--agent", args.agent,
            "--model", node["model_tier"], "--cwd", str(worktree), title, prompt)
    child = observe(db, record(db, attempt_id), lead_status(args.lead))
    if child is None:
        raise ValueError(f"派发结果待核对，运行 reconcile {attempt_id}")
    return {**dict(record(db, attempt_id)), "alma": child}


def dispatch(db, args, common_dir):
    if len(set(args.nodes)) != len(args.nodes):
        raise ValueError("同一批次不能重复领取节点")
    if not len(args.nodes) == len(args.worktree) == len(args.brief):
        raise ValueError("按节点顺序分别提供一个 --worktree 和一个 --brief")
    commit, nodes = plan(common_dir.parent)
    rows = attempts(db)
    batch = schedule(nodes, [*rows, *active_auto_threads(nodes)], args.nodes)
    if batch["blocked"]:
        raise ValueError(json.dumps(batch["blocked"], ensure_ascii=False))
    worktrees = {row["worktree"] for row in rows if row["state"] in ACTIVE}
    jobs = []
    for name, path, task in zip(args.nodes, args.worktree, args.brief):
        worktree = path.resolve()
        brief = task.read_text().strip()
        if not brief or worktree == common_dir.parent:
            raise ValueError("派发需要任务说明与独立工作树")
        if str(worktree) in worktrees:
            raise ValueError(f"工作树 {worktree} 已被领取")
        if Path(git("rev-parse", "--show-toplevel", directory=worktree)).resolve() != worktree:
            raise ValueError("执行目录必须是工作树根目录")
        if Path(git("rev-parse", "--path-format=absolute", "--git-common-dir",
                    directory=worktree)).resolve() != common_dir:
            raise ValueError("执行工作树必须属于同一个仓库")
        worktrees.add(str(worktree))
        jobs.append((name, worktree, brief))

    if not lead_status(args.lead)["lead"]["active"]:
        raise ValueError("Alma lead 尚未启用")
    results = [dispatch_one(db, args, commit, nodes, *job) for job in jobs]
    return results[0] if len(results) == 1 else results


def evidence(args, row):
    receipt = args.gate.read_bytes()
    data = json.loads(receipt)
    commit = git("rev-parse", f"{data['git_head']}^{{commit}}", directory=row["worktree"])
    if not (data["git_head"] == commit and data["tier"] == row["tier"]
            and data["phase"] == ("repo_only" if row["tier"] == "tier_0" else "pre_boot")
            and data["pregate_status"] == "PASS"):
        raise ValueError("门禁回执必须通过并绑定本次验收的源码提交和检查级别")
    git("merge-base", "--is-ancestor", row["dag_commit"], commit, directory=row["worktree"])
    report = args.report.read_bytes()
    if row["id"].encode() not in report or commit.encode() not in report:
        raise ValueError("验收报告须注明本次尝试编号和被验收提交")
    return json.dumps({
        "commit": commit,
        "gate": str(args.gate.resolve()),
        "gate_sha256": hashlib.sha256(receipt).hexdigest(),
        "report": str(args.report.resolve()),
        "report_sha256": hashlib.sha256(report).hexdigest(),
    }, ensure_ascii=False)


def conclude(db, args, row, child):
    if row["state"] not in ACTIVE:
        raise ValueError(f"尝试已处于 {row['state']}")
    if args.command == "recover" and (
        (child is None and not row["thread"]) or (child is not None and child["state"] == "missing")
    ):
        result = args.reason
    elif child is not None and child["state"] == "done" and args.command == "accept":
        result = evidence(args, row)
    elif child is not None and child["state"] in {"done", "idle", "error", "failed"} and args.command == "block":
        result = args.reason
    else:
        raise ValueError(f"Alma 当前状态无法执行 {args.command}，资源锁仍保留")
    state = "accepted" if args.command == "accept" else "blocked"
    with db:
        db.execute("BEGIN IMMEDIATE")
        current = record(db, row["id"])
        if current["state"] not in ACTIVE or (child is None and current["thread"]):
            raise ValueError("尝试已被另一个控制进程更新")
        db.execute(
            """UPDATE attempts SET state = ?, result = ?,
               decided_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?""",
            (state, result, row["id"]),
        )
    return dict(record(db, row["id"]))


def run(db, args, common_dir):
    if args.command == "dispatch":
        return dispatch(db, args, common_dir)
    row = record(db, args.attempt)
    if args.command == "retry":
        with db:
            changed = db.execute(
                """UPDATE attempts SET state = 'released', retry_reason = ?
                   WHERE id = ? AND state = 'blocked'""", (args.reason, row["id"]),
            )
            if changed.rowcount != 1:
                raise ValueError("仅可解除已记录阻断的尝试")
        return dict(record(db, row["id"]))
    status = lead_status(row["lead"])
    child = observe(db, row, status)
    row = record(db, row["id"])
    if args.command == "reconcile":
        return {**dict(row), "alma": child}
    return conclude(db, args, row, child)


def command_result(args):
    common_dir, state = repository()
    if args.command == "status":
        return read_attempts(state)
    if args.command == "next":
        if args.working_tree:
            commit, nodes = None, working_plan(ROOT)
        else:
            commit, nodes = plan(common_dir.parent)
        rows = read_attempts(state)
        if not args.offline:
            rows.extend(active_auto_threads(nodes))
        return {"dag_commit": commit, "alma_checked": not args.offline, **schedule(nodes, rows, args.nodes)}
    state.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(state, timeout=15)) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        if args.command in {"dispatch", "recover"}:
            with dispatch_lock(state):
                return run(db, args, common_dir)
        return run(db, args, common_dir)


def main():
    parser = argparse.ArgumentParser(description="通过 Alma lead 派发 Elish DAG 任务并记录验收")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    preview = commands.add_parser("next", help="只读检查可并发节点、资源锁和人工入口")
    preview.add_argument("nodes", nargs="*")
    preview.add_argument("--working-tree", action="store_true", help="预览当前工作树中的计划")
    preview.add_argument("--offline", action="store_true", help="只读取本地计划与派发记录")
    send = commands.add_parser("dispatch")
    send.add_argument("nodes", nargs="+")
    send.add_argument("--lead", required=True)
    send.add_argument("--agent", choices=("codex", "alma"), default="codex")
    send.add_argument("--worktree", required=True, type=Path, action="append", help="按节点顺序逐项指定工作树")
    send.add_argument("--brief", required=True, type=Path, action="append", help="按节点顺序逐项指定任务说明")
    commands.add_parser("reconcile").add_argument("attempt")
    accept = commands.add_parser("accept")
    accept.add_argument("attempt")
    accept.add_argument("--gate", required=True, type=Path)
    accept.add_argument("--report", required=True, type=Path)
    for name in ("block", "recover", "retry"):
        command = commands.add_parser(name)
        command.add_argument("attempt")
        command.add_argument("--reason", required=True)
    args = parser.parse_args()
    if hasattr(args, "reason") and not args.reason.strip():
        parser.error("须填写核对结果、所缺输入或解除依据")
    try:
        result = command_result(args)
    except (KeyError, OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"DAG 派发失败：{error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
