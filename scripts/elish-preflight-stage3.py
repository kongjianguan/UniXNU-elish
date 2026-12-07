import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
import sys
from pathlib import Path, PurePosixPath

from elish_status_gate import tree_errors


SHA256 = "[0-9a-f]{64}"
ROLES = {"candidate": "Target", "baseline": "Baseline", "recipe": "Recipe"}
FAST_SURFACES = {
    "userspace_metal": ("drivers/AdrenoMetal/bridge/", "drivers/AdrenoMetal/translator/", "metal2vulkan/"),
    "userspace_gpu": ("drivers/AdrenoMetal/bridge/", "drivers/AdrenoMetal/translator/", "gpu/userspace/"),
    "debug_tooling": ("scripts/elish-run-metrics.py", "tools/elish-debug/", "tools/adrenoprobed/", "debug/"),
    "read_only_kernel": (
        "kernel/diagnostics/", "drivers/NativeLegacyDisplay/LegacyDisplayProbe.cpp",
        "package/LegacyDisplayProbe.cpp",
    ),
}
RESTRICTED = re.compile(r"data|ufs|pmic|power|pcie|milestone|nodog|flash", re.IGNORECASE)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(), object_pairs_hook=unique_object)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stage1_evidence(path):
    text = path.read_text()
    if path.suffix == ".json":
        report = json.loads(text, object_pairs_hook=unique_object)
        if (
            report["summary"] != "PASS (0 blocks)"
            or report["verdict"] != "PASS"
            or type(report["blocks"]) is not int
            or report["blocks"] != 0
        ):
            raise ValueError("Stage 1 must report PASS (0 blocks)")
        return {
            "candidate": report["target"]["image_sha256"],
            "baseline": report["baseline"]["image_sha256"],
            "recipe": report["recipe_sha256"],
        }, report["target"].get("image"), report
    verdicts = re.findall(r"^(?:\*\*)?(PASS|BLOCK|FAIL) \((\d+) blocks?\)", text, re.M)
    if verdicts != [("PASS", "0")]:
        raise ValueError("Stage 1 must report PASS (0 blocks)")
    expected = {}
    for role, label in ROLES.items():
        matches = re.findall(rf"^- {label}(?: `[^`\n]+`)? SHA-256 `({SHA256})`\s*$", text, re.M)
        if len(matches) != 1:
            raise ValueError(f"Stage 1 must record exactly one {role} SHA-256")
        expected[role] = matches[0]
    target = re.search(r"^- Target `([^`\n]+)` SHA-256 ", text, re.M)
    return expected, target[1] if target else None, {}


def check_stage2(path, digests):
    payload = path.read_bytes()
    verdict = json.loads(payload, object_pairs_hook=unique_object)
    if verdict["verdict"] != "PASS" or type(verdict["blocks"]) is not int or verdict["blocks"] != 0:
        raise ValueError("Stage 2 must report structured PASS (0 BLOCKs)")
    if verdict["artifacts"] != digests:
        raise ValueError("Stage 2 must bind each candidate, baseline and recipe SHA-256 to its role")
    return hashlib.sha256(payload).hexdigest()


def check_fast(args, report, target, digests):
    if not isinstance(target, str) or not target.endswith("-debug-hil.img"):
        raise ValueError("fast eligibility requires a debug target identity in Stage 1")
    if args.fast_manifest is not None:
        eligibility = read_json(args.fast_manifest)
        if eligibility.get("artifacts") != digests:
            raise ValueError("fast manifest must bind each candidate, baseline and recipe SHA-256 to its role")
    else:
        eligibility = report
    changed_paths = eligibility.get("changed_paths")
    surface = eligibility.get("touch_surface")
    if not isinstance(changed_paths, list) or not changed_paths or surface not in FAST_SURFACES:
        raise ValueError("fast eligibility requires changed_paths and an allowed touch_surface")
    for changed in changed_paths:
        path = PurePosixPath(changed)
        matches_scope = any(
            changed.startswith(scope) if scope.endswith("/") else changed == scope
            for scope in FAST_SURFACES[surface]
        )
        if (
            not path.parts or path.is_absolute() or ".." in path.parts
            or path.as_posix() != changed or "\\" in changed or not matches_scope or RESTRICTED.search(changed)
        ):
            raise ValueError(f"fast eligibility rejects changed path: {changed}")
    return {"touch_surface": surface, "changed_paths": changed_paths}


def check_status_time(status, max_age):
    timestamp = status.get("ts")
    if not isinstance(timestamp, str):
        raise ValueError("status ts is missing or invalid")
    sampled_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if sampled_at.utcoffset() != timezone.utc.utcoffset(None):
        raise ValueError("status ts must specify UTC")
    age = (datetime.now(timezone.utc) - sampled_at).total_seconds()
    if age < 0 or age > max_age:
        raise ValueError(f"status ts is stale or in the future (age {age:.0f}s, limit {max_age}s)")


def verify(args, result):
    if args.tier == "fast" and not args.candidate.name.endswith("-debug-hil.img"):
        raise ValueError("fast tier requires a -debug-hil.img candidate")
    digests = {role: sha256(getattr(args, role)) for role in ROLES}
    result["sha256"] = digests
    expected, target, stage1 = stage1_evidence(args.stage1_log)
    for role, actual in digests.items():
        if not re.fullmatch(SHA256, str(expected[role])) or actual != expected[role]:
            raise ValueError(f"{role} SHA-256 mismatch: Stage 1 {expected[role]}, local {actual}")
    if args.tier == "fast":
        result["fast_eligibility"] = check_fast(args, stage1, target, digests)
    if args.tier == "strict" and args.stage2_verdict is None:
        raise ValueError("strict tier requires a Stage 2 verdict")
    if args.stage2_verdict is not None:
        result["stage2_verdict_sha256"] = check_stage2(args.stage2_verdict, digests)
    status = read_json(args.status_json)
    check_status_time(status, args.max_status_age_sec)
    if status["ssh"]["win"] is not True or status["ssh"]["wsl"] is not True:
        raise ValueError("Windows/WSL status must be online")
    errors = tree_errors(status)
    if errors:
        raise ValueError("\n".join(errors))
    result["protected_trees"] = status["trees"]
    result["status_ts"] = status["ts"]


def main():
    parser = argparse.ArgumentParser()
    for name in ("candidate", "baseline", "recipe", "status-json", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--stage1-report", "--stage1-log", dest="stage1_log", type=Path, required=True)
    parser.add_argument("--stage2-verdict", type=Path)
    parser.add_argument("--fast-manifest", type=Path)
    parser.add_argument("--max-status-age-sec", type=int, default=600)
    parser.add_argument("--tier", choices=("fast", "strict"), required=True)
    args = parser.parse_args()
    if args.max_status_age_sec <= 0:
        parser.error("--max-status-age-sec must be positive")
    if args.fast_manifest is not None and args.tier != "fast":
        parser.error("--fast-manifest requires --tier fast")
    inputs = [args.candidate, args.baseline, args.recipe, args.stage1_log, args.status_json]
    inputs.extend(path for path in (args.stage2_verdict, args.fast_manifest) if path is not None)
    if args.out.exists() and any(path.exists() and args.out.samefile(path) for path in inputs):
        parser.error("--out must differ from all input files")

    result = {"tier": args.tier, "status": "FAIL"}
    try:
        verify(args, result)
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
        result["error"] = str(error)
    else:
        result["status"] = "PASS"
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if result["status"] != "PASS":
        print(f"STAGE3_STATUS=FAIL\n{result['error']}", file=sys.stderr)
        return 1
    print("STAGE3_STATUS=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
