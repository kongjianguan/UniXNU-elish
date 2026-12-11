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

def get_active_threads():
    out, rc = run(["alma", "threads", "--all", "--project", PROJECT_ID, "--json"])
    if rc != 0:
        return []
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return []

def get_ready_nodes(plan):
    completed = {n["id"] for n in plan["nodes"] if n["status"] in {"done", "offline_certified"}}
    ready = []
    for n in plan["nodes"]:
        if n["status"] in {"ready", "pending"} and all(d in completed for d in n["deps"]):
            ready.append(n)
    return ready

def main():
    cleanup_dead_panes()
    plan = json.loads(PLAN_FILE.read_text(encoding="utf-8"))
    threads = get_active_threads()
    active_titles = [t.get("title", "") for t in threads if not t.get("archived")]

    ready_nodes = get_ready_nodes(plan)
    if not ready_nodes:
        print("[AUTONOMOUS] All DAG nodes completed or waiting on external approval.")
        return

    # 资源锁互斥：检查当前已有活跃 [AUTO] 线程占用的锁
    occupied_locks = set()
    running_node_ids = set()
    for node in plan["nodes"]:
        marker = f"[AUTO] {node['id']}:"
        if any(marker in title for title in active_titles):
            running_node_ids.add(node["id"])
            occupied_locks.update(node.get("resource_locks", []))

    for node in ready_nodes:
        if node["id"] in running_node_ids:
            print(f"[SKIP] {node['id']} already has an active thread.")
            continue
        locks = set(node.get("resource_locks", []))
        if locks & occupied_locks:
            print(f"[LOCKED] {node['id']} waiting on locks {sorted(locks & occupied_locks)}")
            continue

        occupied_locks |= locks
        prompt = (
            f"【无人值守自动推进任务】节点：{node['id']} - {node['title']}\n"
            f"工作目录：{ROOT}\n"
            f"输入材料：{'；'.join(node['inputs'])}\n"
            f"期望产物：{'；'.join(node['outputs'])}\n"
            f"不可缩水的机器验收标准：{node['done_means']}\n\n"
            f"执行铁律：\n"
            f"1. 禁止问'要不要继续'或'下一轮再做'，遇到编译、链接、路径或环境问题直接动手解决到底。\n"
            f"2. 严禁执行 fastboot flash 写入设备分区，只能对 551038f4 执行临时 fastboot boot（带看门狗）。\n"
            f"3. 同一测试连续两次读数完全一致时，立即停止盲刷镜像，转向源码或反汇编定位根因。\n"
            f"4. 验收达标后，必须将代码改动提交并合并回 main 分支，将真实原始日志/截图归档至 sprints/，并把 NEXT_DAG_PLAN.json 中 {node['id']} 的 status 更新为 \"done\" 且 evidence 指向真实报告路径，最后运行 python3 scripts/validate-dag.py --write-markdown 校验通过。"
        )
        print(f"[DISPATCH] Spawning {node['id']} on {MODEL}")
        out, rc = run([
            "alma", "thread", "spawn",
            "--project", PROJECT_ID,
            "--model", MODEL,
            f"[AUTO] {node['id']}: {node['title']}",
            prompt
        ])
        print(f"[DISPATCH_RESULT] rc={rc} out={out}")

if __name__ == "__main__":
    main()
