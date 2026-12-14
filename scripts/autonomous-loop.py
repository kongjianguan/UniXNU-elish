#!/usr/bin/env python3
import argparse
import json
import runpy
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DISPATCH = runpy.run_path(str(ROOT / "scripts/elish-dag-dispatch.py"))
IDLE_MINUTES = 12
NUDGE_COOLDOWN_MIN = 45
NUDGE_STATE = ROOT / ".alma" / "auto-nudges.json"
WORKSPACE_ID = "hc:sp01e34371f65aff64d91702c3858b4af6"


def run(cmd):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=90)
    return p.stdout.strip(), p.returncode


def cleanup_dead_panes():
    out, rc = run(["alma", "herdr", "chats", WORKSPACE_ID])
    if rc != 0:
        return
    for line in out.splitlines():
        if any(err in line for err in ["zsh: parse error", "command not found", "No saved session found"]):
            pane_id = line.split()[0]
            if pane_id.startswith("hc:"):
                print(f"[CLEANUP] Closing dead pane {pane_id}")
                run(["alma", "herdr", "close", "--pane", pane_id])


def minutes_since(iso):
    if not iso:
        return None
    try:
        ts = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if ts.tzinfo is not None:
        return (datetime.now(timezone.utc) - ts).total_seconds() / 60.0


def load_nudge_state():
    if not NUDGE_STATE.exists():
        return {}
    return json.loads(NUDGE_STATE.read_text(encoding="utf-8"))


def save_nudge_state(state):
    NUDGE_STATE.parent.mkdir(parents=True, exist_ok=True)
    pending = NUDGE_STATE.with_suffix(".new")
    pending.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    pending.replace(NUDGE_STATE)


def pending_nudges(nodes, rows, threads, nudge_state):
    nudges = []
    for thread in threads:
        name = thread["node"]
        node = nodes[name]
        others = [row for row in rows if row is not thread]
        if DISPATCH["blockers"](node, nodes, others):
            continue
        idle_min = minutes_since(thread["updatedAt"])
        if idle_min is None or idle_min < IDLE_MINUTES:
            continue
        elapsed = minutes_since(nudge_state.get(name))
        if elapsed is not None and elapsed < NUDGE_COOLDOWN_MIN:
            continue
        nudges.append({"node": name, "thread": thread["id"], "model_tier": node["model_tier"]})
    return nudges


def prompt(node):
    current = DISPATCH["working_plan"](ROOT)
    if current.get(node["id"]) != node or DISPATCH["blockers"](node, current, []):
        raise ValueError(f"{node['id']} 的计划或依赖已变更，请重新核对派发条件")
    return (
        f"请继续执行 {node['id']} · {node['title']}。{DISPATCH['task_limits'](node)}\n"
        f"仓库为 {ROOT}。按 AGENTS.md 在独立工作树中处理本节点。"
        f"严格按 NEXT_DAG_PLAN.json 验收，完成条件为{node['done_means']}\n"
        "自主排查构建和路径问题。把原始证据路径写入 sprints/ 报告，逐项达标后"
        "更新本节点状态，运行 python3 -B scripts/validate-dag.py --write-markdown，"
        "将通过检查的改动合入 main 后归档线程。"
    )


def inspect_queue(state, *, offline=False):
    nodes = DISPATCH["working_plan"](ROOT)
    threads = [] if offline else DISPATCH["active_auto_threads"](nodes)
    rows = [*DISPATCH["read_attempts"](state), *threads]
    queue = DISPATCH["schedule"](nodes, rows)
    queue["alma_checked"] = not offline
    nudge_state = load_nudge_state()
    queue["nudges"] = pending_nudges(nodes, rows, threads, nudge_state)
    return nodes, queue, nudge_state


def advance_queue(state):
    nodes, queue, nudge_state = inspect_queue(state)
    for name, entry in queue["manual"].items():
        print(f"[MANUAL] {name} {entry}")
    if not queue["ready"] and not queue["nudges"]:
        print("[AUTONOMOUS] 当前没有可派发或催办的节点")
        return
    cleanup_dead_panes()
    execute = DISPATCH["execute"]
    for item in queue["nudges"]:
        name = item["node"]
        execute("alma", "thread", "send", item["thread"], "--model", item["model_tier"], prompt(nodes[name]))
        nudge_state[name] = datetime.now(timezone.utc).isoformat()
        save_nudge_state(nudge_state)
        print(f"[NUDGE] {name} {item['thread']}")
    for name in queue["ready"]:
        node = nodes[name]
        thread = execute("alma", "thread", "spawn", "--project", DISPATCH["PROJECT_ID"],
                         "--model", node["model_tier"], f"[AUTO] {name}: {node['title']}", prompt(node))
        print(f"[DISPATCH] {name} {node['lane']} {node['model_tier']} {thread}")


def main():
    parser = argparse.ArgumentParser(description="巡检 Elish DAG 在途任务和可并发节点")
    parser.add_argument("--dry-run", action="store_true", help="只读预览本次派发和催办，输出 JSON")
    parser.add_argument("--offline", action="store_true", help="配合 --dry-run 只读取本地计划与派发记录")
    args = parser.parse_args()
    if args.offline and not args.dry_run:
        parser.error("--offline 仅可配合 --dry-run 用于只读预览")
    try:
        _, state = DISPATCH["repository"]()
        if args.dry_run:
            _, queue, _ = inspect_queue(state, offline=args.offline)
            print(json.dumps(queue, ensure_ascii=False, indent=2))
        else:
            with DISPATCH["dispatch_lock"](state):
                advance_queue(state)
    except (KeyError, OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"DAG 巡检失败，{error}\n")


if __name__ == "__main__":
    main()
