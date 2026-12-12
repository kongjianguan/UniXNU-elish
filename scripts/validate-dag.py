import argparse
from graphlib import CycleError, TopologicalSorter
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parent.parent
STATUSES = {"done", "offline_certified", "ready", "pending", "blocked"}
GATE_TIERS = {"tier_0", "tier_1", "tier_2"}
MODEL_TIERS = {
    "auto/deepseek-v4.1-flash", "auto/gpt-6-luna", "auto/gpt-6.2-sol",
    "gemini-4-hydrogen", "gemini-4-neon",
}
ID = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*")
LOCK = re.compile(r"[a-z][a-z0-9-]*:[a-z0-9][a-z0-9_-]*")
COMPLETED = {"done", "offline_certified"}


def read_unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def valid_text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value.splitlines()) == 1


def verify_path(root, relative):
    path = Path(relative)
    target = (root / path).resolve()
    if path.is_absolute() or ".." in path.parts or not target.is_relative_to(root) or not target.is_file():
        raise ValueError(f"missing or unsafe evidence path: {relative}")


def validate(plan, root):
    if plan["version"] != 1 or not isinstance(plan["nodes"], list) or not plan["nodes"]:
        raise ValueError("expected version 1 and a nonempty nodes list")
    nodes = {}
    for node in plan["nodes"]:
        name = node["id"]
        if not isinstance(name, str) or not ID.fullmatch(name) or name in nodes:
            raise ValueError(f"invalid or duplicate node ID: {name!r}")
        nodes[name] = node
        for field, choices in (
            ("status", STATUSES), ("gate_tier", GATE_TIERS), ("model_tier", MODEL_TIERS),
        ):
            if node[field] not in choices:
                raise ValueError(f"{name}: invalid {field}: {node[field]!r}")
        for field in ("title", "done_means"):
            if not valid_text(node[field]):
                raise ValueError(f"{name}: {field} must be nonempty single-line text")
        for field in ("deps", "resource_locks", "inputs", "outputs", "evidence"):
            values = node[field]
            if not isinstance(values, list) or not all(map(valid_text, values)):
                raise ValueError(f"{name}: {field} must be a list of single-line strings")
            if len(values) != len(set(values)) or (field in ("inputs", "outputs") and not values):
                raise ValueError(f"{name}: {field} has duplicates or lacks an artifact contract")
        if any(not LOCK.fullmatch(lock) for lock in node["resource_locks"]):
            raise ValueError(f"{name}: invalid resource lock")
        for path in node["evidence"]:
            verify_path(root, path)
        if node["status"] in COMPLETED and not any(path.startswith("sprints/") for path in node["evidence"]):
            raise ValueError(f"{name}: completed node requires sprint evidence")
        if node["status"] == "blocked" and not valid_text(node.get("blocker")):
            raise ValueError(f"{name}: blocked node requires a blocker")

    graph = {name: node["deps"] for name, node in nodes.items()}
    for name, deps in graph.items():
        if missing := set(deps) - nodes.keys():
            raise ValueError(f"{name}: unknown dependencies: {', '.join(sorted(missing))}")
    tuple(TopologicalSorter(graph).static_order())
    for name, deps in graph.items():
        if nodes[name]["status"] in COMPLETED | {"ready"}:
            if incomplete := [dep for dep in deps if nodes[dep]["status"] not in COMPLETED]:
                raise ValueError(f"{name}: unfinished dependencies: {', '.join(incomplete)}")

    critical_path = plan["critical_path"]
    if not isinstance(critical_path, list) or not critical_path or len(critical_path) != len(set(critical_path)):
        raise ValueError("critical_path must be a nonempty list of distinct node IDs")
    if missing := set(critical_path) - nodes.keys():
        raise ValueError(f"unknown critical_path nodes: {', '.join(sorted(missing))}")
    for dependency, successor in zip(critical_path, critical_path[1:]):
        if dependency not in graph[successor]:
            raise ValueError(f"{successor}: critical path must directly depend on {dependency}")
    if "terminal" in plan or "DAILY" in nodes:
        terminal = plan["terminal"]
        if terminal != "DAILY" or terminal not in nodes:
            raise ValueError("expected DAILY as the daily-use terminal")
        depth = {}
        required = {key for key, node in nodes.items() if node["scope"] == "必需"}
        parents = set()
        for key in TopologicalSorter(graph).static_order():
            node = nodes[key]
            if node["scope"] not in {"必需", "可选", "SKU限制"}:
                raise ValueError(f"{key}: invalid scope")
            if node["status"] == "offline_certified" and "board:551038f4" in node["resource_locks"]:
                raise ValueError(f"{key}: hardware acceptance requires device evidence")
            if not node["resource_locks"] or not node["report"].startswith("sprints/"):
                raise ValueError(f"{key}: missing lock or report")
            if node["status"] in COMPLETED and node["report"] not in node["evidence"]:
                raise ValueError(f"{key}: missing actual report")
            if key not in required:
                continue
            if set(graph[key]) - required:
                raise ValueError(f"{key}: optional dependency in daily requirements")
            parents.update(graph[key])
            depth[key] = 1 + max((depth[d] for d in graph[key]), default=0)
        if required - parents != {terminal}:
            raise ValueError("all required nodes must lead to DAILY")
        if "REL-BANGDREAM-120" not in parents or any(terminal in ds for ds in graph.values()):
            raise ValueError("game milestone must precede the daily terminal")
        if critical_path[-1] != terminal or len(critical_path) != depth[terminal]:
            raise ValueError("expected a longest dependency chain ending at DAILY")
    return nodes


def render(plan, nodes):
    lines = [
        "# UniXNU Elish 工程计划", "",
        "计划数据维护在 [NEXT_DAG_PLAN.json](NEXT_DAG_PLAN.json)。编辑后运行 "
        "`python3 scripts/validate-dag.py --write-markdown` 更新本页。", "",
        *([plan["goal"], "", *(f"- {rule}" for rule in plan["rules"]), ""] if "terminal" in plan else []),
        "## 关键路径", "",
        " → ".join(f"`{name}`" for name in plan["critical_path"]), "",
        "调度时等待先决节点达到所列验收交付，并按资源锁互斥运行。设备启动和刷写授权遵循 "
        "[工作区规则](AGENTS.md)。发布前按 `tier_0`/`tier_1`/`tier_2` 运行 `scripts/elish-pregate.py`；"
        "`offline_certified` 表示该节点的离线交付已通过。"
        "`ready` 表示依赖已满足。`blocked` 表示有已知阻断。", "",
        "## 节点", "",
    ]
    for name, node in nodes.items():
        deps = "、".join(f"`{dep}`" for dep in node["deps"]) or "无"
        locks = "、".join(f"`{lock}`" for lock in node["resource_locks"]) or "无"
        lines.extend([
            f"### {name} · {node['title']}", "",
            f"- 状态 `{node['status']}`，依赖 {deps}。",
            f"- 检查级别 `{node['gate_tier']}`，模型 `{node['model_tier']}`，资源锁 {locks}。",
            f"- 输入为{'、'.join(node['inputs'])}。",
            f"- 输出为{'、'.join(node['outputs'])}。",
            f"- 完成条件为{node['done_means']}。",
        ])
        if "terminal" in plan:
            lines.append(f"- 范围：{node['scope']}。验收报告：`{node['report']}`。")
        if node["status"] == "blocked":
            lines.append(f"- 阻断原因为{node['blocker']}。")
        if node["evidence"]:
            links = " · ".join(f"[{Path(path).parent.name}/{Path(path).name}]({path})" for path in node["evidence"])
            lines.append(f"- 文件与证据见 {links}。")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--write-markdown", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    markdown = root / "NEXT_DAG_PLAN.md"
    try:
        plan = json.loads((root / "NEXT_DAG_PLAN.json").read_text(), object_pairs_hook=read_unique_object)
        nodes = validate(plan, root)
        expected = render(plan, nodes)
        if args.write_markdown:
            markdown.write_text(expected)
        if markdown.read_text() != expected:
            raise ValueError("NEXT_DAG_PLAN.md is out of sync; run --write-markdown")
    except (OSError, ValueError, TypeError, AttributeError, KeyError, CycleError) as error:
        print(f"DAG FAIL: {error}", file=sys.stderr)
        return 1
    print(f"DAG PASS ({len(nodes)} nodes, Markdown synchronized)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
