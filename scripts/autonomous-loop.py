#!/usr/bin/env python3
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN_FILE = ROOT / "NEXT_DAG_PLAN.json"
MODEL = "auto/deepseek-v4.1-flash"
PROJECT_ID = "mxgzloobvue5actbdeu"
WORKSPACE_ID = "hc:sp01e34371f65aff64d91702c3858b4af6"

def run(cmd):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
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

def get_ready_nodes(plan):
    completed = {n["id"] for n in plan["nodes"] if n["status"] in {"done", "offline_certified"}}
    return [
        n for n in plan["nodes"]
        if n["status"] in {"ready", "pending"} and all(d in completed for d in n["deps"])
    ]

def active_auto_threads():
    out, rc = run(["alma", "threads", "--all", "--project", PROJECT_ID, "--json"])
    if rc != 0:
        return {}
    try:
        threads = json.loads(out)
        active = {}
        for t in threads:
            if not t.get("archived") and "[AUTO]" in t.get("title", ""):
                part = t["title"].split("[AUTO]", 1)[1].strip()
                nid = part.split(":", 1)[0].strip()
                active[nid] = t
        return active
    except Exception:
        return {}

def main():
    cleanup_dead_panes()
    plan = json.loads(PLAN_FILE.read_text(encoding="utf-8"))
    nodes_by_id = {n["id"]: n for n in plan["nodes"]}
    active_threads = active_auto_threads()

    # 检查已派发但未完成节点的线程是否中途偷懒停下，若是则自动推继续
    for nid, t in active_threads.items():
        node = nodes_by_id.get(nid)
        if not node or node["status"] in {"done", "offline_certified"}:
            continue
        if not t.get("isGenerating", False):
            tid = t["id"]
            print(f"[NUDGE] Nudging idle thread {tid} for {nid}")
            nudge_msg = (
                f"【巡检自动推进】检测到当前线程已空闲，但节点 {nid} 在 NEXT_DAG_PLAN.json 中尚未标记为 done。\n"
                f"请严格核对验收标准：{node['done_means']}\n"
                "禁止用'下一轮再做'收尾或跳过真机指标采样；请立即补齐剩余验证、将代码合入 main、写入 sprints/ 报告并更新 NEXT_DAG_PLAN.json（执行 python3 scripts/validate-dag.py --write-markdown），全部完成后再结束。"
            )
            run(["alma", "thread", "send", tid, "--model", MODEL, nudge_msg])

    ready_nodes = get_ready_nodes(plan)
    if not ready_nodes:
        print("[AUTONOMOUS] No unblocked ready nodes left.")
        return

    active_locks = set()
    for nid in active_threads:
        if nid in nodes_by_id and nodes_by_id[nid]["status"] not in {"done", "offline_certified"}:
            active_locks.update(nodes_by_id[nid].get("resource_locks", []))

    for node in ready_nodes:
        if node["id"] in active_threads:
            continue
        locks = set(node.get("resource_locks", []))
        if locks & active_locks:
            print(f"[LOCKED] {node['id']} waiting for locks {locks & active_locks}")
            continue
        active_locks |= locks
        prompt = (
            f"【无人值守自动推进任务】节点：{node['id']} - {node['title']}\n"
            f"工作目录：{ROOT}\n"
            f"严格验收标准（不许缩水）：{node['done_means']}\n"
            f"执行铁律：\n"
            f"1. 禁止问'要不要继续'或'下一轮再做'，遇到编译/链接/路径问题自主解决并推进到底。\n"
            f"2. 禁止修改除临时 fastboot boot 外的设备分区（严禁 fastboot flash）。\n"
            f"3. 同一测试连续两次读数完全一致时，立即停止盲刷镜像，转向代码/反汇编根因定位。\n"
            f"4. 完成后必须将代码提交并合并回 main，将真实原始日志路径写入 sprints/ 报告，并更新 NEXT_DAG_PLAN.json 中 {node['id']} 的 status 为 done（随后运行 python3 scripts/validate-dag.py --write-markdown），最后归档本线程。"
        )
        print(f"[DISPATCH] Spawning {node['id']} on {MODEL}")
        out, rc = run([
            "alma", "thread", "spawn",
            "--project", PROJECT_ID,
            "--model", MODEL,
            f"[AUTO] {node['id']}: {node['title']}",
            prompt
        ])
        print(f"[SPAWN_OUT] rc={rc} {out}")

if __name__ == "__main__":
    main()
