import argparse
from graphlib import CycleError, TopologicalSorter
import json
import math
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parent.parent
STATUSES = {"done", "offline_certified", "ready", "pending", "blocked"}
GATE_TIERS = {"tier_0", "tier_1", "tier_2"}
MODEL_TIERS = {
    "auto/deepseek-v4.1-flash", "auto/gpt-6-luna", "auto/gpt-6.2-sol", "auto/gpt-6.3-astra",
    "gemini-4-hydrogen", "gemini-4-neon",
}
ID = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*")
LOCK = re.compile(r"[a-z][a-z0-9-]*:[a-z0-9][a-z0-9_-]*")
COMPLETED = {"done", "offline_certified"}
SUITE_ID = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
TEST_MODES = {"offline", "hil_auto", "hil_human", "manual_release"}
LIVE_DIRECTORY = "sprints/{date}/live-{suite_id}-{run_id}/"


def read_unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def valid_text(value):
    return isinstance(value, str) and bool(value.strip()) and value.splitlines() == [value] and "\0" not in value


def verify_path(root, relative):
    path = Path(relative)
    target = (root / path).resolve()
    if path.is_absolute() or ".." in path.parts or not target.is_relative_to(root) or not target.is_file():
        raise ValueError(f"missing or unsafe evidence path: {relative}")


def catalog(plan, field, pattern):
    entries = plan[field]
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{field} must be a nonempty list")
    result = {}
    for entry in entries:
        key = entry["id"]
        if not pattern.fullmatch(key) or key in result or not valid_text(entry["title"]):
            raise ValueError(f"invalid or duplicate {field} entry: {key!r}")
        result[key] = entry
    return result


def check_strings(values, field, *, allow_empty=False):
    if not isinstance(values, list) or (not values and not allow_empty) or not all(map(valid_text, values)):
        raise ValueError(f"{field} requires single-line strings")
    if len(values) != len(set(values)):
        raise ValueError(f"{field} contains duplicates")


def check_metrics(name, rules):
    if not isinstance(rules, dict) or not rules:
        raise ValueError(f"{name}: missing metric_rules")
    for metric, rule in rules.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]*", metric) or rule["op"] not in {"<", "<=", "==", ">=", ">"}:
            raise ValueError(f"{name}: invalid metric rule {metric}")
        value = rule["value"]
        if type(value) not in (int, float) or not math.isfinite(value) or not valid_text(rule["unit"]):
            raise ValueError(f"{name}: invalid metric threshold or unit for {metric}")


def check_suites(plan, nodes, lanes):
    suites = catalog(plan, "test_suites", SUITE_ID)
    memberships = {}
    for key, suite in suites.items():
        members = suite["nodes"]
        check_strings(members, f"{key}.nodes")
        for name in members:
            if name not in nodes or name in memberships or nodes[name].get("suite") != key:
                raise ValueError(f"{key}: invalid or conflicting suite member {name}")
            memberships[name] = key
        if suite["lane"] not in lanes or not any(nodes[name]["lane"] == suite["lane"] for name in members):
            raise ValueError(f"{key}: invalid suite lane")
        if suite["image_profile"] != "debug-hil" or suite["report_dir_template"] != LIVE_DIRECTORY:
            raise ValueError(f"{key}: invalid image profile or report directory")
        seconds = suite["max_seconds"]
        if type(seconds) is not int or not (180 <= seconds <= 600 or seconds == 900):
            raise ValueError(f"{key}: max_seconds must be 180..600 or the R45 profile (900)")
        modes = {nodes[name]["test_mode"] for name in members}
        human = "hil_human" in modes
        if "manual_release" in modes or suite["requires_human"] is not human:
            raise ValueError(f"{key}: requires_human or test_mode conflicts with suite members")
        if not valid_text(suite["prereq_summary"]) or bool(suite["human_steps"]) != human:
            raise ValueError(f"{key}: invalid prerequisites or human_steps")
        check_strings(suite["human_steps"], f"{key}.human_steps", allow_empty=not human)
        check_strings(suite["auto_probes"], f"{key}.auto_probes")
    for name, node in nodes.items():
        if node.get("suite", "") != memberships.get(name, ""):
            raise ValueError(f"{name}: suite must reference this node in both directions")
        if name in memberships:
            check_metrics(name, node["metric_rules"])


def check_daily_node(root, name, node, lanes):
    lane, mode = node["lane"], node["test_mode"]
    if lane not in lanes or mode not in TEST_MODES:
        raise ValueError(f"{name}: invalid lane or test_mode")
    scopes = {"可选", "SKU限制"} if lane == "OPT-LIMITS" else {"必需"}
    if node["scope"] not in scopes:
        raise ValueError(f"{name}: invalid scope for {lane}")
    if "parallel_hint" in node and not valid_text(node["parallel_hint"]):
        raise ValueError(f"{name}: parallel_hint must be single-line text")
    locks = {"build:wsl"} if mode == "offline" else {"board:551038f4", "windows:hil"}
    if set(node["resource_locks"]) != locks:
        raise ValueError(f"{name}: invalid resource locks for {mode}")
    if node["status"] == "offline_certified" and mode != "offline":
        raise ValueError(f"{name}: hardware acceptance requires device evidence")
    if (lane == "M3-RELEASE" and name != "AUDIT") != (mode == "manual_release"):
        raise ValueError(f"{name}: invalid manual release mode")
    if mode == "manual_release" and (node["gate_tier"] != "tier_2" or node["status"] not in {"blocked", "done"}):
        raise ValueError(f"{name}: expected manual tier_2 release approval")
    report = node["report"]
    if (not valid_text(report) or not report.startswith("sprints/") or "\\" in report
            or ".." in Path(report).parts or not (root / report).resolve().is_relative_to(root / "sprints")):
        raise ValueError(f"{name}: invalid report path")
    if node["status"] in COMPLETED and report not in node["evidence"]:
        raise ValueError(f"{name}: missing actual report")


def validate(plan, root):
    if type(plan["version"]) is not int or plan["version"] != 1 or not isinstance(plan["nodes"], list) or not plan["nodes"]:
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
    order = tuple(TopologicalSorter(graph).static_order())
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
        if not valid_text(plan["goal"]):
            raise ValueError("expected a single-line goal")
        check_strings(plan["rules"], "rules")
        lanes = catalog(plan, "lanes", ID)
        if set(lanes) != {node["lane"] for node in nodes.values()}:
            raise ValueError("unknown or empty lane")
        check_suites(plan, nodes, lanes)
        depth = {}
        required = {key for key, node in nodes.items() if node["scope"] == "必需"}
        parents = set()
        for key in order:
            node = nodes[key]
            check_daily_node(root, key, node, lanes)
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


def codes(items):
    return "、".join(f"`{item}`" for item in items) or "无"


def overview(plan, nodes, groups):
    done = {name for name, node in nodes.items() if node["status"] in COMPLETED}
    ready = {name for name, node in nodes.items()
             if node["status"] in {"ready", "pending"} and set(node["deps"]) <= done}
    required = {name for name, node in nodes.items() if node["scope"] == "必需"}
    lines = [
        plan["goal"], "",
        f"共 {len(nodes)} 个节点。必需项已通过 **{len(done & required)}/{len(required)}**，"
        f"另有 {len(nodes) - len(required)} 个选配或机型限制项。"
        f"当前有 {len(ready)} 项满足前置条件，现场操作见[实测与交接手册](docs/cookbook/dag-execution-handoffs.md)。", "",
        "## 并行泳道与四个执行波次", "",
        "| 工作线 | 职责 | 已完成 / 总数 | 可自动执行 | 待真人操作 |",
        "|---|---|---:|---|---|",
    ]
    for lane in plan["lanes"]:
        names = groups[lane["id"]]
        eligible = [name for name in names if name in ready]
        automatic = codes(name for name in eligible if nodes[name]["test_mode"] in {"offline", "hil_auto"})
        human = codes(name for name in eligible if nodes[name]["test_mode"] == "hil_human")
        lines.append(f"| `{lane['id']}` | {lane['title']} | {len(done.intersection(names))} / {len(names)} "
                     f"| {automatic} | {human} |")
    lines.extend([
        "",
        "| 波次 | 执行条件与工作安排 |",
        "|---|---|",
        "| Wave 1 | 从已验收的基础能力出发，独立开发显示、主数据、无线、存储、处理器、传感器和外设，同时检查构建缓存。 |",
        "| Wave 2 | 直接扫描输出通过后，按各自依赖并行验证硬解、Unity、视频编码、前后置相机与应用。 |",
        "| Wave 3 | 将通过离线检查的改动合入同一候选镜像，按实际剩余时间串行采集。连续窗口需要完整覆盖。 |",
        "| Wave 4 | 六条工作线在 `AUDIT` 汇合，由所有者主持恢复、安装、升级、七天日用与最终签收。 |", "",
        "## 大功能实测包", "",
        "运行 `python3 -B scripts/elish-live-test.py list` 查看准备条件。表中列出每个包的全部节点，"
        "是否需要真人由本次实际选择的节点决定。", "",
        "| 测试包 | 内容 | 节点 | 含真人步骤 | 单次自动采集上限 |",
        "|---|---|---|---|---:|",
    ])
    for suite in plan["test_suites"]:
        human = "是" if suite["requires_human"] else "否"
        lines.append(f"| `{suite['id']}` | {suite['title']} | {codes(suite['nodes'])} "
                     f"| {human} | {suite['max_seconds']} 秒 |")
    lines.extend(["", "## 执行与验收规则", "", *(f"- {rule}" for rule in plan["rules"]), ""])
    return lines


def render_node(node):
    lines = [
        f"### {node['id']} · {node['title']}", "",
        f"- 状态 `{node['status']}`，依赖 {codes(node['deps'])}。",
        f"- 检查级别 `{node['gate_tier']}`，模型 `{node['model_tier']}`，资源锁 {codes(node['resource_locks'])}。",
    ]
    if "test_mode" in node:
        suite = f"，测试包 `{node['suite']}`" if node.get("suite") else ""
        lines.append(f"- {node['scope']}项目，执行方式 `{node['test_mode']}`{suite}。报告路径为 `{node['report']}`。")
    if node.get("parallel_hint"):
        lines.append(f"- {node['parallel_hint']}。")
    lines.extend([
        f"- 输入为{'、'.join(node['inputs'])}。",
        f"- 输出为{'、'.join(node['outputs'])}。",
        f"- 完成条件为{node['done_means']}。",
    ])
    if node["status"] == "blocked":
        lines.append(f"- 当前限制为{node['blocker']}。")
    if node["evidence"]:
        lines.extend(["", "<details>", f"<summary>查看 {len(node['evidence'])} 份证据与参考文件</summary>", ""])
        lines.extend(f"- [{path}]({path})" for path in node["evidence"])
        lines.extend(["", "</details>"])
    return [line.replace("；", "。") for line in lines] + [""]


def render(plan, nodes):
    lines = [
        "# UniXNU Elish 工程计划", "",
        "编辑 [NEXT_DAG_PLAN.json](NEXT_DAG_PLAN.json) 后运行 "
        "`python3 -B scripts/validate-dag.py --write-markdown` 更新本页。", "",
    ]
    groups = {}
    if "terminal" in plan:
        groups = {lane["id"]: [] for lane in plan["lanes"]}
        for name, node in nodes.items():
            groups[node["lane"]].append(name)
        lines.extend(overview(plan, nodes, groups))
    chain = plan["critical_path"]
    lines.extend([
        "## 关键路径", "",
        f"以下最长依赖链包含 {len(chain)} 个节点和 {len(chain) - 1} 条依赖边。", "",
        " → ".join(f"`{name}`" for name in chain), "",
        "设备操作遵循[工作区规则](AGENTS.md)，检查级别由 `scripts/elish-pregate.py` 核验。"
        "`offline_certified` 表示离线交付已通过。`ready` 表示依赖已满足。`blocked` 表示有已知阻断。", "",
    ])
    if groups:
        for lane in plan["lanes"]:
            lines.extend([f"## {lane['id']} · {lane['title']}", ""])
            for name in groups[lane["id"]]:
                lines.extend(render_node(nodes[name]))
    else:
        lines.extend(["## 节点", ""])
        for node in nodes.values():
            lines.extend(render_node(node))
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
    except (OSError, ValueError, TypeError, AttributeError, KeyError, CycleError, OverflowError) as error:
        print(f"DAG FAIL: {error}", file=sys.stderr)
        return 1
    print(f"DAG PASS ({len(nodes)} nodes, Markdown synchronized)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
