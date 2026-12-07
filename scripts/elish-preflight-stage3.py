import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

from elish_status_gate import tree_errors


SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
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
RESTRICTED = re.compile(r"data|ufs|pmic|power|pcie|mmu|irq|milestone|nodog|flash", re.IGNORECASE)


def _load_invariants():
    path = SCRIPTS_DIR / "verify-release-invariants.py"
    spec = importlib.util.spec_from_file_location("verify_release_invariants", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


INVARIANTS = _load_invariants()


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
    if path.suffix == ".md":
        text = payload.decode("utf-8")
        verdicts = re.findall(r"^VERDICT:\s*(PASS|BLOCK|FAIL)\s*\((\d+)\s*BLOCKs?\)\s*$", text, re.M)
        if verdicts != [("PASS", "0")]:
            raise ValueError("Stage 2 Markdown must end with VERDICT: PASS (0 BLOCKs)")
        json_blocks = re.findall(r"```json\s*\n(.*?)\n```", text, re.S)
        if json_blocks:
            if len(json_blocks) != 1:
                raise ValueError("Stage 2 Markdown must contain at most one json verdict block")
            verdict = json.loads(json_blocks[0], object_pairs_hook=unique_object)
            if verdict.get("verdict") != "PASS" or type(verdict.get("blocks")) is not int or verdict.get("blocks") != 0:
                raise ValueError("Stage 2 json block must report PASS (0 BLOCKs)")
            if verdict.get("artifacts") != digests:
                raise ValueError("Stage 2 must bind each candidate, baseline and recipe SHA-256 to its role")
            return hashlib.sha256(payload).hexdigest()
        for role, expected_digest in digests.items():
            matches = re.findall(
                rf"(?im)^\s*(?:-\s*)?`?{role}`?(?:\s+SHA-256)?[:\s`]+({SHA256})`?\s*$",
                text,
            )
            if matches != [expected_digest]:
                raise ValueError("Stage 2 must bind each candidate, baseline and recipe SHA-256 to its role")
        return hashlib.sha256(payload).hexdigest()

    verdict = json.loads(payload, object_pairs_hook=unique_object)
    if verdict["verdict"] != "PASS" or type(verdict["blocks"]) is not int or verdict["blocks"] != 0:
        raise ValueError("Stage 2 must report structured PASS (0 BLOCKs)")
    if verdict["artifacts"] != digests:
        raise ValueError("Stage 2 must bind each candidate, baseline and recipe SHA-256 to its role")
    return hashlib.sha256(payload).hexdigest()


def _git_diff_names(repo_root, diff_base):
    env = dict(os.environ)
    if Path("/Library/Developer/CommandLineTools").is_dir():
        env.setdefault("DEVELOPER_DIR", "/Library/Developer/CommandLineTools")
    proc = subprocess.run(
        ["git", "diff", "--name-only", f"{diff_base}..HEAD"],
        cwd=repo_root,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise ValueError(f"git diff --name-only {diff_base}..HEAD failed: {proc.stderr.strip()}")
    paths = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not paths:
        raise ValueError(f"git diff --name-only {diff_base}..HEAD returned no changed paths")
    return paths


def _match_surface(changed, allowed_surfaces):
    matched = []
    for surface in allowed_surfaces:
        if any(
            changed.startswith(scope) if scope.endswith("/") else changed == scope
            for scope in FAST_SURFACES[surface]
        ):
            matched.append(surface)
    return matched


def check_tier1_eligibility(args, report, target, digests):
    if not isinstance(target, str) or not target.endswith("-debug-hil.img"):
        raise ValueError("tier_1 eligibility requires a -debug-hil.img target identity in Stage 1")

    surface = args.touch_surface
    if args.fast_manifest is not None:
        eligibility = read_json(args.fast_manifest)
        if eligibility.get("artifacts") != digests:
            raise ValueError("fast manifest must bind each candidate, baseline and recipe SHA-256 to its role")
        changed_paths = eligibility.get("changed_paths")
        surface = surface or eligibility.get("touch_surface")
    elif args.changed_paths is not None or args.diff_base is not None:
        explicit = list(args.changed_paths or [])
        diff_paths = _git_diff_names(args.repo_root, args.diff_base) if args.diff_base is not None else []
        seen = set()
        changed_paths = []
        for item in explicit + diff_paths:
            if item not in seen:
                seen.add(item)
                changed_paths.append(item)
        if surface is None and isinstance(report, dict) and isinstance(report.get("touch_surface"), str):
            surface = report.get("touch_surface")
    else:
        changed_paths = report.get("changed_paths")
        surface = surface or report.get("touch_surface")

    if not isinstance(changed_paths, list) or not changed_paths:
        raise ValueError("tier_1 eligibility requires non-empty changed_paths")
    if surface is not None and surface not in FAST_SURFACES:
        raise ValueError(f"tier_1 eligibility rejects unknown touch_surface: {surface!r}")

    candidate_surfaces = [surface] if surface is not None else list(FAST_SURFACES.keys())
    inferred_surfaces = set()
    for changed in changed_paths:
        if not isinstance(changed, str) or not changed:
            raise ValueError(f"tier_1 eligibility rejects invalid changed path: {changed!r}")
        path = PurePosixPath(changed)
        matched = _match_surface(changed, candidate_surfaces)
        if (
            not path.parts or path.is_absolute() or ".." in path.parts
            or path.as_posix() != changed or "\\" in changed or not matched or RESTRICTED.search(changed)
        ):
            raise ValueError(f"tier_1 eligibility rejects changed path: {changed}")
        inferred_surfaces.update(matched)

    resolved_surface = surface if surface is not None else sorted(inferred_surfaces)[0]
    return {
        "touch_surface": resolved_surface,
        "matched_surfaces": sorted(inferred_surfaces),
        "changed_paths": changed_paths,
    }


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


def check_target_variant_and_watchdog(candidate_path, target, stage1):
    cname = candidate_path.name
    if isinstance(target, str):
        if cname.endswith("-debug-hil.img") and not target.endswith("-debug-hil.img"):
            raise ValueError("Stage 1 target identity does not match -debug-hil.img candidate")
        if cname.endswith("-nodog.img") and not target.endswith("-nodog.img"):
            raise ValueError("Stage 1 target identity does not match -nodog.img candidate")
    watchdog_errors = INVARIANTS.check_watchdog_consistency(cname, stage1)
    if watchdog_errors:
        raise ValueError("; ".join(watchdog_errors))


def verify(args, result):
    if args.tier == "tier_1" and not args.candidate.name.endswith("-debug-hil.img"):
        raise ValueError("tier_1 requires a -debug-hil.img candidate")

    digests = {role: sha256(getattr(args, role)) for role in ROLES}
    result["sha256"] = digests

    invariants_report = INVARIANTS.verify_release_invariants(
        args.recipe,
        candidate_path=args.candidate,
        baseline_path=args.baseline,
        provenance_path=args.provenance,
        stage1_report_path=args.stage1_log if args.stage1_log.suffix == ".json" else None,
        patch_roots=args.patch_root,
        patch_dirs=args.patch_dir,
    )
    if invariants_report["blocks"]:
        details = "; ".join(f"{b['rule']}: {b['detail']}" for b in invariants_report["block_details"])
        raise ValueError(f"release invariants failed: {details}")
    result["invariants"] = {
        "summary": invariants_report["summary"],
        "closed_inventory_count": invariants_report["closed_inventory_count"],
        "component_count": invariants_report["component_count"],
    }

    expected, target, stage1 = stage1_evidence(args.stage1_log)
    for role, actual in digests.items():
        if not re.fullmatch(SHA256, str(expected[role])) or actual != expected[role]:
            raise ValueError(f"{role} SHA-256 mismatch: Stage 1 {expected[role]}, local {actual}")

    check_target_variant_and_watchdog(args.candidate, target, stage1)

    if args.tier == "tier_1":
        result["tier1_eligibility"] = check_tier1_eligibility(args, stage1, target, digests)
    if args.tier == "tier_2":
        result["phase"] = "pre_stage2" if args.pre_stage2 else "pre_boot"
        if not args.pre_stage2 and args.stage2_verdict is None:
            raise ValueError("tier_2 pre-boot requires a Stage 2 verdict")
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
    parser.add_argument("--pre-stage2", action="store_true")
    parser.add_argument("--provenance", type=Path)
    parser.add_argument("--patch-root", action="append", default=[], type=Path)
    parser.add_argument("--patch-dir", action="append", default=[], type=Path)
    parser.add_argument("--fast-manifest", type=Path)
    parser.add_argument("--changed-paths", nargs="+")
    parser.add_argument("--touch-surface", choices=tuple(FAST_SURFACES.keys()))
    parser.add_argument("--diff-base")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--max-status-age-sec", type=int, default=600)
    parser.add_argument("--tier", choices=("tier_1", "tier_2"), required=True)
    args = parser.parse_args()

    if args.max_status_age_sec <= 0:
        parser.error("--max-status-age-sec must be positive")
    if args.pre_stage2 and args.tier != "tier_2":
        parser.error("--pre-stage2 requires --tier tier_2")
    if (args.fast_manifest is not None or args.changed_paths is not None or args.diff_base is not None or args.touch_surface is not None) and args.tier != "tier_1":
        parser.error("--fast-manifest/--changed-paths/--diff-base/--touch-surface require --tier tier_1")

    inputs = [args.candidate, args.baseline, args.recipe, args.stage1_log, args.status_json]
    inputs.extend(path for path in (args.stage2_verdict, args.fast_manifest, args.provenance) if path is not None)
    if args.out.exists() and any(path.exists() and args.out.samefile(path) for path in inputs):
        parser.error("--out must differ from all input files")

    result = {"tier": args.tier, "status": "FAIL"}
    try:
        verify(args, result)
    except (OSError, UnicodeDecodeError, ValueError, TypeError, AttributeError, KeyError) as error:
        result["error"] = str(error)
    else:
        result["status"] = "PASS"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if result["status"] != "PASS":
        print(f"STAGE3_STATUS=FAIL\n{result['error']}", file=sys.stderr)
        return 1
    print("STAGE3_STATUS=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
