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
GATE_SCRIPTS = (
    "scripts/elish-pregate.py",
    "scripts/elish-preflight-stage3.py",
    "scripts/verify-release-invariants.py",
    "scripts/elish-status.sh",
    "scripts/elish_status_gate.py",
    "scripts/elish-ssh.sh",
    "scripts/elish_win_ps_guard.py",
    "scripts/elish_wsl_extract.py",
    "scripts/elish_win_hil.ps1",
    "scripts/wsl/host.sh",
    "scripts/wsl/windows_hil.py",
    "scripts/wsl/macho_sign.py",
    "scripts/wsl/project-doc-library-zh.patch",
    "scripts/wsl/prepare-host.sh",
    "scripts/validate-dag.py",
    "scripts/check-docs.sh",
    "scripts/test-gates.py",
    ".agents/hooks.json",
    ".codex/hooks.json",
)
GATE_COEDIT_DOCS = (
    "AGENTS.md",
    "README.md",
    ".agents/skills/**/*.md",
    "NEXT_DAG_PLAN.json",
    "NEXT_DAG_PLAN.md",
    "docs/",
    "specs/",
    ".agents/notes/",
    "notes/",
)
FAST_SURFACES["gate_scripts"] = GATE_SCRIPTS + GATE_COEDIT_DOCS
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


def _git_env():
    env = dict(os.environ)
    if Path("/Library/Developer/CommandLineTools").is_dir():
        env.setdefault("DEVELOPER_DIR", "/Library/Developer/CommandLineTools")
    return env


def _git_commit(repo_root, revision):
    proc = subprocess.run(
        ["git", "--no-replace-objects", "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}"],
        cwd=repo_root,
        env=_git_env(),
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise ValueError(f"git rev-parse {revision} failed in {repo_root}: {proc.stderr.strip()}")
    return proc.stdout.strip()


def check_clean_git_tree(repo_root):
    proc = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=repo_root,
        env=_git_env(),
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise ValueError(f"git status --porcelain failed in {repo_root}: {proc.stderr.strip()}")
    if proc.stdout.strip():
        raise ValueError("working tree is dirty; commit changes before tier_1/tier_2 verification")


def stage1_evidence(path):
    if path.suffix != ".json":
        raise ValueError(f"Stage 1 report must be a .json file with watchdog metadata (got {path.name})")
    report = json.loads(path.read_text(), object_pairs_hook=unique_object)
    if (
        report.get("summary") != "PASS (0 blocks)"
        or report.get("verdict") != "PASS"
        or type(report.get("blocks")) is not int
        or report.get("blocks") != 0
    ):
        raise ValueError("Stage 1 must report PASS (0 blocks)")
    target = report.get("target")
    baseline = report.get("baseline")
    if not isinstance(target, dict) or not isinstance(baseline, dict):
        raise ValueError("Stage 1 JSON must contain target and baseline objects")
    return {
        "candidate": target.get("image_sha256"),
        "baseline": baseline.get("image_sha256"),
        "recipe": report.get("recipe_sha256"),
    }, target.get("image"), report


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


def git_diff_paths(repo_root, base, head):
    proc = subprocess.run(
        ["git", "--no-replace-objects", "diff", "--name-only", "--no-renames",
         "--ignore-submodules=none", "-z", base, head, "--"],
        cwd=repo_root,
        env=_git_env(),
        capture_output=True,
        timeout=15,
    )
    diff_range = f"{base}..{head}"
    if proc.returncode != 0:
        raise ValueError(f"git diff --name-only {diff_range} failed: {os.fsdecode(proc.stderr).strip()}")
    if not proc.stdout:
        raise ValueError(f"git diff --name-only {diff_range} returned no changed paths")
    return proc.stdout.decode("utf-8").removesuffix("\0").split("\0")


def _matches_scope(changed, scope):
    if scope.endswith("/**/*.md"):
        prefix = scope[: -len("**/*.md")]
        return changed.startswith(prefix) and changed.endswith(".md")
    if scope.endswith("/"):
        return changed.startswith(scope)
    return changed == scope


def is_gate_coedit_path(changed):
    if not isinstance(changed, str) or not changed:
        return False
    path = PurePosixPath(changed)
    if not path.parts or path.is_absolute() or ".." in path.parts or path.as_posix() != changed or "\\" in changed:
        return False
    if RESTRICTED.search(changed):
        return False
    return any(_matches_scope(changed, scope) for scope in FAST_SURFACES["gate_scripts"])


def _match_surface(changed, allowed_surfaces):
    matched = []
    for surface in allowed_surfaces:
        if any(_matches_scope(changed, scope) for scope in FAST_SURFACES[surface]):
            matched.append(surface)
    return matched


def check_tier1_eligibility(args, report, target, digests):
    if not isinstance(target, str) or not target.endswith("-debug-hil.img"):
        raise ValueError("tier_1 eligibility requires a -debug-hil.img target identity in Stage 1")

    if not args.diff_base:
        raise ValueError("tier_1 requires --diff-base to verify changed_paths")

    head_sha = _git_commit(args.repo_root, "HEAD")
    base_sha = _git_commit(args.repo_root, args.diff_base)
    changed_paths = git_diff_paths(args.repo_root, base_sha, head_sha)
    git_paths = set(changed_paths)
    if args.changed_paths is not None and set(args.changed_paths) != git_paths:
        raise ValueError(f"--changed-paths does not match git diff for {base_sha}..{head_sha}")

    surface = args.touch_surface
    if args.fast_manifest is not None:
        eligibility = read_json(args.fast_manifest)
        if eligibility.get("artifacts") != digests:
            raise ValueError("fast manifest must bind each candidate, baseline and recipe SHA-256 to its role")
        manifest_head = eligibility.get("git_head") or eligibility.get("commit_sha")
        if not isinstance(manifest_head, str) or manifest_head != head_sha:
            raise ValueError(f"fast manifest must bind current git_head {head_sha} (got {manifest_head!r})")
        manifest_paths = eligibility.get("changed_paths")
        if not isinstance(manifest_paths, list) or not all(isinstance(path, str) for path in manifest_paths):
            raise ValueError("fast manifest changed_paths must be a list of paths")
        manifest_path_set = set(manifest_paths)
        if manifest_path_set != git_paths:
            missing = sorted(git_paths - manifest_path_set)
            extra = sorted(manifest_path_set - git_paths)
            raise ValueError(
                f"fast manifest changed_paths does not match git diff for {base_sha}..{head_sha}: "
                f"missing={missing}, extra={extra}"
            )
        surface = surface or eligibility.get("touch_surface")
    elif surface is None and isinstance(report, dict) and isinstance(report.get("touch_surface"), str):
        surface = report["touch_surface"]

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
        "git_head": head_sha,
        "diff_base": base_sha,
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
    if not cname.endswith("-debug-hil.img") and not cname.endswith("-nodog.img"):
        raise ValueError(f"candidate {cname!r} must end with -debug-hil.img or -nodog.img")
    if not isinstance(target, str) or (not target.endswith("-debug-hil.img") and not target.endswith("-nodog.img")):
        raise ValueError(f"Stage 1 target.image {target!r} must end with -debug-hil.img or -nodog.img")
    if cname.endswith("-debug-hil.img") and not target.endswith("-debug-hil.img"):
        raise ValueError("Stage 1 target identity does not match -debug-hil.img candidate")
    if cname.endswith("-nodog.img") and not target.endswith("-nodog.img"):
        raise ValueError("Stage 1 target identity does not match -nodog.img candidate")
    watchdog_errors = INVARIANTS.check_watchdog_consistency(cname, stage1, require_metadata=True)
    if watchdog_errors:
        raise ValueError("; ".join(watchdog_errors))


def verify(args, result):
    if args.max_status_age_sec <= 0 or args.max_status_age_sec > 600:
        raise ValueError("--max-status-age-sec must be between 1 and 600")
    if args.tier == "tier_1" and not args.candidate.name.endswith("-debug-hil.img"):
        raise ValueError("tier_1 requires a -debug-hil.img candidate")
    if args.tier == "tier_2" and args.provenance is None:
        raise ValueError("tier_2 requires --provenance build/pack receipt")

    check_clean_git_tree(args.repo_root)

    digests = {role: sha256(getattr(args, role)) for role in ROLES}
    result["sha256"] = digests

    expected, target, stage1 = stage1_evidence(args.stage1_log)
    for role, actual in digests.items():
        if not re.fullmatch(SHA256, str(expected[role])) or actual != expected[role]:
            raise ValueError(f"{role} SHA-256 mismatch: Stage 1 {expected[role]}, local {actual}")

    check_target_variant_and_watchdog(args.candidate, target, stage1)

    invariants_report = INVARIANTS.verify_release_invariants(
        args.recipe,
        candidate_path=args.candidate,
        baseline_path=args.baseline,
        provenance_path=args.provenance,
        stage1_report_path=args.stage1_log,
        patch_roots=args.patch_root,
        patch_dirs=args.patch_dir,
        allow_partial_patches=False,
    )
    if invariants_report["blocks"]:
        details = "; ".join(f"{b['rule']}: {b['detail']}" for b in invariants_report["block_details"])
        raise ValueError(f"release invariants failed: {details}")
    result["invariants"] = {
        "summary": invariants_report["summary"],
        "closed_inventory_count": invariants_report["closed_inventory_count"],
        "verified_patch_count": invariants_report["verified_patch_count"],
        "component_count": invariants_report["component_count"],
    }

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
