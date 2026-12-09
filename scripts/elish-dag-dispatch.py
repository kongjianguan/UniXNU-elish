import argparse
from contextlib import closing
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
        args, cwd=directory, check=True, stdout=subprocess.PIPE, text=True, timeout=90,
    ).stdout.strip()


def git(*args, directory=ROOT):
    return execute("git", "--no-replace-objects", *args, directory=directory)


def plan(main_root):
    commit = git("rev-parse", "refs/heads/main^{commit}")
    data = json.loads(git("show", f"{commit}:NEXT_DAG_PLAN.json"),
                      object_pairs_hook=VALIDATOR["read_unique_object"])
    return commit, VALIDATOR["validate"](data, main_root)


def blockers(node, nodes, rows):
    reasons = []
    if node["status"] not in {"ready", "pending"}:
        reasons.append(node.get("blocker") or f"DAG 状态为 {node['status']}")
    for dependency in node["deps"]:
        if nodes[dependency]["status"] not in VALIDATOR["COMPLETED"]:
            reasons.append(f"等待先决任务 {dependency} 验收并更新 main")
    for row in rows:
        if row["node"] == node["id"] and row["state"] != "released":
            reasons.append(f"尝试 {row['id']} 状态为 {row['state']}")
        if row["state"] in ACTIVE:
            shared = set(node["resource_locks"]).intersection(json.loads(row["locks"]))
            if shared:
                reasons.append(f"尝试 {row['id']} 持有资源锁 {', '.join(sorted(shared))}")
    return reasons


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


def dispatch(db, args, main_root, common_dir):
    brief = args.brief.read_text().strip()
    worktree = args.worktree.resolve()
    if not brief or worktree == main_root:
        raise ValueError("派发需要任务说明与独立工作树")
    if Path(git("rev-parse", "--show-toplevel", directory=worktree)).resolve() != worktree:
        raise ValueError("执行目录必须是工作树根目录")
    if Path(git("rev-parse", "--path-format=absolute", "--git-common-dir",
                directory=worktree)).resolve() != common_dir:
        raise ValueError("执行工作树必须属于同一个仓库")
    if not lead_status(args.lead)["lead"]["active"]:
        raise ValueError("Alma lead 尚未启用")
    attempt_id = uuid4().hex
    title = f"{args.node} [{attempt_id}]"
    with db:
        db.execute("BEGIN IMMEDIATE")
        commit, nodes = plan(main_root)
        node = nodes[args.node]
        rows = attempts(db)
        reasons = blockers(node, nodes, rows)
        if any(row["worktree"] == str(worktree) and row["state"] in ACTIVE for row in rows):
            reasons.append(f"工作树 {worktree} 已被领取")
        if reasons:
            raise ValueError("；".join(reasons))
        db.execute(
            """INSERT INTO attempts (id, node, dag_commit, worktree, lead, title, locks, tier, state)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'reserved')""",
            (attempt_id, args.node, commit, str(worktree), args.lead, title,
             json.dumps(node["resource_locks"]), node["gate_tier"]),
        )
    prompt = (
        f"DAG 节点 {args.node}，计划提交 {commit}，尝试 {attempt_id}。"
        f"执行目录 {worktree}。读取该提交的 NEXT_DAG_PLAN.json 和当前 AGENTS.md。"
        "按任务说明与节点验收条件执行，保留实际回执。提交报告包含尝试编号、"
        "执行结果、证据和未满足条件。由 lead 核验后更新 DAG。\n\n"
        f"本次授权范围\n{brief}"
    )
    print(json.dumps({"reserved": attempt_id, "node": args.node}, ensure_ascii=False), flush=True)
    execute("alma", "lead", "spawn", "--lead", args.lead, "--agent", args.agent,
            "--cwd", str(worktree), title, prompt)
    child = observe(db, record(db, attempt_id), lead_status(args.lead))
    if child is None:
        raise ValueError(f"派发结果待核对，运行 reconcile {attempt_id}")
    return {**dict(record(db, attempt_id)), "alma": child}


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


def run(db, args, main_root, common_dir):
    if args.command == "status":
        return [dict(row) for row in attempts(db)]
    if args.command == "next":
        commit, nodes = plan(main_root)
        rows = attempts(db)
        waiting = {name: blockers(nodes[name], nodes, rows) for name in args.nodes}
        return {"dag_commit": commit, "ready": [name for name, reasons in waiting.items() if not reasons],
                "blocked": {name: reasons for name, reasons in waiting.items() if reasons}}
    if args.command == "dispatch":
        return dispatch(db, args, main_root, common_dir)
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


def main():
    parser = argparse.ArgumentParser(description="通过 Alma lead 派发 Elish DAG 任务并记录验收")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("next").add_argument("nodes", nargs="+")
    send = commands.add_parser("dispatch")
    send.add_argument("node")
    send.add_argument("--lead", required=True)
    send.add_argument("--agent", choices=("codex", "alma"), default="codex")
    send.add_argument("--worktree", required=True, type=Path)
    send.add_argument("--brief", required=True, type=Path)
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
        common_dir = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
        main_root = common_dir.parent
        state = main_root / ".local/dag-dispatch/attempts.sqlite3"
        state.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(state, timeout=15)) as db:
            db.row_factory = sqlite3.Row
            db.executescript(SCHEMA)
            if args.command in {"dispatch", "recover"}:
                with state.with_suffix(".lock").open("ab") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    result = run(db, args, main_root, common_dir)
            else:
                result = run(db, args, main_root, common_dir)
    except (KeyError, OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"DAG 派发失败：{error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
