import argparse
import json
from pathlib import Path
import sys

import common


MAX_INPUT = 4 * 1024 * 1024


def read_json(path):
    if path == "-":
        raw = sys.stdin.buffer.read(MAX_INPUT + 1)
    else:
        raw = Path(path).read_bytes()
    if len(raw) > MAX_INPUT:
        raise ValueError("input JSON too large")
    return json.loads(raw)


def emit(document, output=None):
    text = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if output:
        Path(output).write_text(text)
    sys.stdout.write(text)


def command_policy_check(args):
    policy = common.load_policy(args.policy)
    rows = []
    for component in policy["components"]:
        rows.append({
            "id": component["id"],
            "kind": component["kind"],
            "target": component["target"],
            "identifier": component["identifier"],
            "restart_modes": component["restart_modes"],
            "reload_scope": component.get("reload_scope"),
            "requires_installed": component.get("requires_installed", []),
            "files": len(component["files"]),
            "code_objects": len(component["code_objects"]),
        })
    emit({
        "format": "elish-hotupdate-policy-check/1",
        "owner_key_id": policy["owner_key"]["key_id"],
        "components": rows,
        "result": "PASS",
    }, args.output)


def command_pack(args):
    dependencies = []
    for value in args.dependency:
        row = json.loads(value)
        if not isinstance(row, dict):
            raise ValueError("dependency must be a JSON object")
        dependencies.append(row)
    receipt = common.pack_package(
        args.component,
        args.artifact,
        args.version,
        args.output_package,
        key_path=args.key,
        transaction=args.transaction,
        build=args.build,
        dependencies=dependencies or None,
        policy=common.load_policy(args.policy),
    )
    emit(receipt, args.output)


def command_verify(args):
    policy = common.load_policy(args.policy)
    emit(common.verify_package(args.package, policy), args.output)


def command_app_check(args):
    policy = common.load_policy(args.policy)
    component = common.component_policy(policy, args.component)
    if component["kind"] != "application":
        raise ValueError("component is not an application")
    bundle = Path(args.bundle)
    if bundle.is_symlink() or not bundle.is_dir() or bundle.name != component["artifact_root"]:
        raise ValueError("application bundle path mismatch")
    app_info = common.application_bundle_info(component, bundle, args.version, args.build, require_manifest_build=args.build is not None)
    rows = []
    for policy_object in component["code_objects"]:
        path = bundle if policy_object["kind"] == "bundle" else bundle / policy_object["path"][len(component["artifact_root"]) + 1:]
        details = common.codesign_details(path, policy_object["kind"] == "bundle")
        if details["identifier"] != policy_object["identifier"]:
            raise ValueError(f"code identifier mismatch: {policy_object['path']}")
        rows.append({
            "path": policy_object["path"],
            "kind": policy_object["kind"],
            "identifier": details["identifier"],
            "cdhash": details["cdhash"],
        })
    emit({
        "format": "elish-hotupdate-app-check/1",
        "component": component["id"],
        "application": app_info,
        "code_objects": rows,
        "identity_sha256": common.canonical_identity(rows),
        "checks": {"codesign": "PASS", "version": "PASS", "path": "PASS"},
    }, args.output)


def command_plan(args):
    policy = common.load_policy(args.policy)
    status = read_json(args.status)
    app_info = read_json(args.app_info) if args.app_info else None
    companion_build = read_json(args.companion_build) if args.companion_build else None
    plan = common.plan_update(
        args.package, status, app_info=app_info, mode=args.mode, policy=policy,
        companion_build=companion_build, companion_binary=args.companion_binary)
    emit(plan, args.output)


def command_recovery(args):
    policy = common.load_policy(args.policy)
    status = read_json(args.status)
    plan = common.plan_recovery(status, args.component, policy=policy, expected_transaction=args.expected_transaction)
    emit(plan, args.output)


def parser():
    root = argparse.ArgumentParser(prog="elish-hotupdate-client")
    parser = root.add_subparsers(dest="command", required=True)
    check = parser.add_parser("policy-check")
    check.add_argument("--policy", default=str(common.POLICY_PATH))
    check.add_argument("--output")
    check.set_defaults(handler=command_policy_check)
    pack = parser.add_parser("pack")
    pack.add_argument("--component", required=True)
    pack.add_argument("--artifact", required=True)
    pack.add_argument("--version", required=True)
    pack.add_argument("--output-package", required=True)
    pack.add_argument("--key", default=str(common.DEFAULT_KEY))
    pack.add_argument("--transaction")
    pack.add_argument("--build")
    pack.add_argument("--dependency", action="append", default=[])
    pack.add_argument("--policy", default=str(common.POLICY_PATH))
    pack.add_argument("--output")
    pack.set_defaults(handler=command_pack)
    verify = parser.add_parser("verify")
    verify.add_argument("package")
    verify.add_argument("--policy", default=str(common.POLICY_PATH))
    verify.add_argument("--output")
    verify.set_defaults(handler=command_verify)
    app_check = parser.add_parser("app-check")
    app_check.add_argument("--component", required=True)
    app_check.add_argument("--bundle", required=True)
    app_check.add_argument("--version", required=True)
    app_check.add_argument("--build")
    app_check.add_argument("--policy", default=str(common.POLICY_PATH))
    app_check.add_argument("--output")
    app_check.set_defaults(handler=command_app_check)
    plan = parser.add_parser("plan")
    plan.add_argument("package")
    plan.add_argument("--status", required=True)
    plan.add_argument("--app-info")
    plan.add_argument("--mode")
    plan.add_argument("--companion-build")
    plan.add_argument("--companion-binary")
    plan.add_argument("--policy", default=str(common.POLICY_PATH))
    plan.add_argument("--output")
    plan.set_defaults(handler=command_plan)
    recovery = parser.add_parser("recovery")
    recovery.add_argument("--status", required=True)
    recovery.add_argument("--component", required=True)
    recovery.add_argument("--expected-transaction")
    recovery.add_argument("--policy", default=str(common.POLICY_PATH))
    recovery.add_argument("--output")
    recovery.set_defaults(handler=command_recovery)
    return root


if __name__ == "__main__":
    arguments = parser().parse_args()
    arguments.handler(arguments)
