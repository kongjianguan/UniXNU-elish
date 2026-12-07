import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
PYTHON = sys.executable
NUM_LITERAL_RE = re.compile(r"\b(?:0x[0-9a-fA-F]+|\d+(?:\.\d+)?)\b")
REVIEW_MSG_ID_RE = re.compile(r"^msg_[a-zA-Z0-9_-]+$")
GATE_SCRIPTS = frozenset({
    "scripts/elish-pregate.py",
    "scripts/elish-preflight-stage3.py",
    "scripts/verify-release-invariants.py",
    "scripts/elish-status.sh",
    "scripts/elish-ssh.sh",
    "scripts/elish_status_gate.py",
    "scripts/elish_win_ps_guard.py",
    "scripts/elish_wsl_extract.py",
    "scripts/validate-dag.py",
    "scripts/check-docs.sh",
})


class PregateFailure(Exception):
    def __init__(self, step, code, detail):
        super().__init__(detail)
        self.step = step
        self.code = code
        self.detail = detail


def _git_env():
    env = dict(os.environ)
    if Path("/Library/Developer/CommandLineTools").is_dir():
        env.setdefault("DEVELOPER_DIR", "/Library/Developer/CommandLineTools")
    return env


def _git_head(repo_root):
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_root,
        env=_git_env(),
        capture_output=True,
        text=True,
        timeout=10,
    )
    if proc.returncode == 0:
        return proc.stdout.strip()
    return None


def _git_porcelain_paths(repo_root):
    proc = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=repo_root,
        env=_git_env(),
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise PregateFailure("git_clean_tree", 1, f"git status failed in {repo_root}: {proc.stderr.strip()}")
    paths = []
    for raw_line in proc.stdout.splitlines():
        if len(raw_line) < 4:
            continue
        path_part = raw_line[3:].strip()
        if " -> " in path_part:
            old_p, new_p = path_part.split(" -> ", 1)
            paths.extend([old_p.strip(), new_p.strip()])
        elif path_part:
            paths.append(path_part)
    return proc.stdout.strip(), paths


def _check_clean_git_tree(repo_root):
    raw, _ = _git_porcelain_paths(repo_root)
    if raw:
        raise PregateFailure(
            "git_clean_tree",
            1,
            "working tree is dirty; commit changes before tier_1/tier_2 pregate",
        )


def _git_diff_names(repo_root, diff_base):
    proc = subprocess.run(
        ["git", "diff", "--name-only", f"{diff_base}..HEAD"],
        cwd=repo_root,
        env=_git_env(),
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise PregateFailure("git_diff", 1, f"git diff --name-only {diff_base}..HEAD failed: {proc.stderr.strip()}")
    paths = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not paths:
        raise PregateFailure("git_diff", 1, f"git diff --name-only {diff_base}..HEAD returned no changed paths")
    return paths


def _check_tier0_gate_script_guard(repo_root, diff_base):
    changed = set()
    _, porcelain_paths = _git_porcelain_paths(repo_root)
    changed.update(porcelain_paths)

    effective_base = diff_base
    if effective_base is None:
        has_parent = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD~1"],
            cwd=repo_root,
            env=_git_env(),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if has_parent.returncode == 0:
            effective_base = "HEAD~1"
    if effective_base is not None:
        proc = subprocess.run(
            ["git", "diff", "--name-only", f"{effective_base}..HEAD"],
            cwd=repo_root,
            env=_git_env(),
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0:
            raise PregateFailure(
                "tier0_gate_script_guard",
                1,
                f"git diff --name-only {effective_base}..HEAD failed: {proc.stderr.strip()}",
            )
        changed.update(line.strip() for line in proc.stdout.splitlines() if line.strip())

    hits = sorted(changed & GATE_SCRIPTS)
    if hits:
        raise PregateFailure(
            "tier0_gate_script_guard",
            1,
            f"gate/guard script edits require tier_1+ review by bot:elish-reviewer (hit: {hits})",
        )


def _verify_numeric_only_diff(repo_root, diff_base):
    if not diff_base:
        raise PregateFailure("numeric_only_tweak", 1, "--numeric-only-tweak requires --diff-base to verify diff")
    proc = subprocess.run(
        ["git", "diff", "--unified=0", f"{diff_base}..HEAD"],
        cwd=repo_root,
        env=_git_env(),
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise PregateFailure("numeric_only_tweak", 1, f"git diff --unified=0 failed: {proc.stderr.strip()}")
    diff_text = proc.stdout
    if not diff_text.strip():
        raise PregateFailure("numeric_only_tweak", 1, "diff is empty; cannot certify --numeric-only-tweak")

    minus_lines = []
    plus_lines = []
    saw_hunk = False
    compared_pairs = 0

    def flush_hunk():
        nonlocal compared_pairs
        if not minus_lines and not plus_lines:
            return
        if len(minus_lines) != len(plus_lines):
            raise PregateFailure(
                "numeric_only_tweak",
                1,
                f"line count changed ({len(minus_lines)} removed vs {len(plus_lines)} added); not a numeric-only tweak",
            )
        for old_line, new_line in zip(minus_lines, plus_lines):
            old_nums = NUM_LITERAL_RE.findall(old_line)
            new_nums = NUM_LITERAL_RE.findall(new_line)
            old_norm = NUM_LITERAL_RE.sub("<NUM>", old_line)
            new_norm = NUM_LITERAL_RE.sub("<NUM>", new_line)
            if old_norm != new_norm or old_nums == new_nums:
                raise PregateFailure(
                    "numeric_only_tweak",
                    1,
                    f"non-numeric code edit rejected under --numeric-only-tweak: {old_line!r} -> {new_line!r}",
                )
            compared_pairs += 1
        minus_lines.clear()
        plus_lines.clear()

    for line in diff_text.splitlines():
        if line.startswith(("Binary files ", "new file mode ", "deleted file mode ", "rename from ", "rename to ")):
            raise PregateFailure("numeric_only_tweak", 1, f"structural/binary diff rejected: {line}")
        if line.startswith(("diff --git ", "index ", "--- ", "+++ ")):
            flush_hunk()
            continue
        if line.startswith("@@ "):
            flush_hunk()
            saw_hunk = True
            continue
        if line.startswith("-"):
            minus_lines.append(line[1:])
        elif line.startswith("+"):
            plus_lines.append(line[1:])

    flush_hunk()
    if not saw_hunk or compared_pairs == 0:
        raise PregateFailure("numeric_only_tweak", 1, "no numeric code edits found in diff")
    return compared_pairs


def _run_step(checks, name, argv, cwd):
    proc = subprocess.run(argv, cwd=cwd, env=_git_env(), capture_output=True, text=True, timeout=180)
    output = (proc.stdout + proc.stderr).strip()
    checks.append({
        "step": name,
        "returncode": proc.returncode,
        "status": "PASS" if proc.returncode == 0 else "FAIL",
    })
    if proc.returncode != 0:
        detail = output or f"{name} failed with exit code {proc.returncode}"
        raise PregateFailure(name, proc.returncode, detail)
    return output


def _resolve_status_json(args, tmp_dir, checks):
    if args.status_json is not None:
        if not args.status_json.is_file():
            raise PregateFailure("status_json", 2, f"missing status json: {args.status_json}")
        return args.status_json
    status_path = tmp_dir / "status.json"
    raw = _run_step(checks, "status_probe", [str(SCRIPTS_DIR / "elish-status.sh"), "--json"], args.repo_root)
    status_path.write_text(raw + "\n", encoding="utf-8")
    return status_path


def _run_repo_checks(args, checks):
    scripts_root = args.repo_root / "scripts"
    check_docs = scripts_root / "check-docs.sh" if (scripts_root / "check-docs.sh").is_file() else SCRIPTS_DIR / "check-docs.sh"
    validate_dag = scripts_root / "validate-dag.py" if (scripts_root / "validate-dag.py").is_file() else SCRIPTS_DIR / "validate-dag.py"
    test_gates = scripts_root / "test-gates.py" if (scripts_root / "test-gates.py").is_file() else SCRIPTS_DIR / "test-gates.py"

    _run_step(checks, "check_docs", [str(check_docs)], args.repo_root)
    _run_step(
        checks,
        "validate_dag",
        [PYTHON, str(validate_dag), "--root", str(args.repo_root)],
        args.repo_root,
    )
    if args.skip_repo_tests:
        checks.append({"step": "test_gates", "returncode": 0, "status": "SKIPPED"})
        return False
    _run_step(checks, "test_gates", [PYTHON, str(test_gates)], args.repo_root)
    return True


def _require_release_inputs(args):
    missing = [
        flag for flag, val in (
            ("--candidate", args.candidate),
            ("--baseline", args.baseline),
            ("--recipe", args.recipe),
            ("--stage1-report", args.stage1_report),
        )
        if val is None
    ]
    if args.tier == "tier_2" and args.provenance is None:
        missing.append("--provenance")
    if missing:
        raise PregateFailure("inputs", 1, f"{args.tier} requires: {', '.join(missing)}")
    if args.stage1_report.suffix != ".json":
        raise PregateFailure(
            "stage1_report_format",
            1,
            f"Stage 1 report must be a .json file with watchdog metadata (got {args.stage1_report.name})",
        )
    if not args.patch_dir and not args.patch_root:
        raise PregateFailure(
            "patch_sources",
            1,
            f"{args.tier} requires --patch-dir or --patch-root for complete closed-inventory patch verification",
        )


def _recommended_tier1_model(args, tier1_info):
    if args.numeric_only_tweak:
        return None
    matched = set(tier1_info.get("matched_surfaces") or [])
    if matched == {"debug_tooling"}:
        return "auto/gpt-6-luna"
    return "auto/gpt-6.2-sol"


def _extract_verdict_message_id(verdict_path):
    if verdict_path is None or not verdict_path.is_file():
        return None
    text = verdict_path.read_text(encoding="utf-8")
    if verdict_path.suffix == ".json":
        payload = json.loads(text)
        return payload.get("review_message_id") or payload.get("message_id")
    for block in re.findall(r"```json\s*\n(.*?)\n```", text, re.S):
        try:
            payload = json.loads(block)
        except json.JSONDecodeError:
            continue
        msg_id = payload.get("review_message_id") or payload.get("message_id")
        if isinstance(msg_id, str):
            return msg_id
    match = re.search(r"(?im)^\s*(?:-\s*)?`?(?:review_message_id|message_id)`?[:\s`]+(msg_[a-zA-Z0-9_-]+)`?\s*$", text)
    return match.group(1) if match else None


def _verify_review_message_id(args, *, required):
    cli_id = args.review_message_id
    if cli_id is not None and not REVIEW_MSG_ID_RE.fullmatch(cli_id.strip()):
        raise PregateFailure(
            "review_message_id",
            1,
            f"--review-message-id must match msg_[a-zA-Z0-9_-]+ (got {cli_id!r})",
        )
    verdict_id = _extract_verdict_message_id(args.stage2_verdict)
    if verdict_id is not None and not REVIEW_MSG_ID_RE.fullmatch(str(verdict_id)):
        raise PregateFailure(
            "review_message_id",
            1,
            f"verdict review_message_id must match msg_[a-zA-Z0-9_-]+ (got {verdict_id!r})",
        )
    if cli_id is not None and verdict_id is not None and cli_id != verdict_id:
        raise PregateFailure(
            "review_message_id",
            1,
            f"verdict review_message_id {verdict_id!r} != --review-message-id {cli_id!r}",
        )
    resolved = cli_id or verdict_id
    if required and not resolved:
        raise PregateFailure(
            "review_message_id",
            1,
            "pre_boot requires --review-message-id msg_... (or review_message_id in verdict receipt)",
        )
    return resolved


def execute(args):
    checks = []
    head_sha = _git_head(args.repo_root)
    receipt = {
        "schema_version": 1,
        "tier": args.tier,
        "phase": "repo_only",
        "status": "FAIL",
        "pregate_status": "FAIL",
        "git_head": head_sha,
        "diff_base": args.diff_base,
        "diff_range": f"{args.diff_base}..HEAD" if args.diff_base else None,
        "reviewer_required": False,
        "reviewer": None,
        "review_mode": None,
        "recommended_model": None,
        "skippable": False,
        "numeric_only_tweak_verified": False,
        "next_action": "return_to_coding_worker",
        "checks": checks,
    }

    if args.max_status_age_sec <= 0 or args.max_status_age_sec > 600:
        raise PregateFailure(
            "max_status_age_sec",
            1,
            f"--max-status-age-sec must be between 1 and 600 (got {args.max_status_age_sec})",
        )

    if args.tier == "tier_0":
        receipt["phase"] = "repo_only"
        _check_tier0_gate_script_guard(args.repo_root, args.diff_base)
        repo_complete = _run_repo_checks(args, checks)
        if not repo_complete:
            receipt["status"] = "INCOMPLETE"
            receipt["pregate_status"] = "INCOMPLETE"
            receipt["next_action"] = "run_without_skip_repo_tests"
            return 2, receipt
        receipt["status"] = "PASS"
        receipt["pregate_status"] = "PASS"
        receipt["next_action"] = "none"
        return 0, receipt

    if args.tier == "tier_1":
        phase = args.phase or "pre_review"
    else:
        phase = "pre_review" if (args.pre_stage2 or args.phase == "pre_review") else "pre_boot"
    receipt["phase"] = phase

    _check_clean_git_tree(args.repo_root)
    _require_release_inputs(args)

    numeric_verified_lines = 0
    if args.numeric_only_tweak:
        numeric_verified_lines = _verify_numeric_only_diff(args.repo_root, args.diff_base)
        receipt["numeric_only_tweak_verified"] = True
        receipt["numeric_only_tweak_lines"] = numeric_verified_lines

    require_msg_id = phase == "pre_boot" and not (args.tier == "tier_1" and args.numeric_only_tweak)
    if phase == "pre_boot":
        if args.tier == "tier_2" and args.stage2_verdict is None:
            raise PregateFailure(
                "stage2_verdict_input",
                1,
                "tier_2 pre_boot requires --stage2-verdict (use --phase pre_review or --pre-stage2 before Stage 2)",
            )
        if args.tier == "tier_1" and not args.numeric_only_tweak and args.stage2_verdict is None:
            raise PregateFailure(
                "delta_verdict_input",
                1,
                "tier_1 pre_boot requires --delta-verdict/--stage2-verdict unless verified --numeric-only-tweak",
            )
    review_message_id = _verify_review_message_id(args, required=require_msg_id)

    if args.diff_base is not None:
        receipt["changed_paths"] = _git_diff_names(args.repo_root, args.diff_base)
    elif args.changed_paths is not None:
        receipt["changed_paths"] = list(args.changed_paths)

    with tempfile.TemporaryDirectory(prefix="elish-pregate-") as tmp_name:
        tmp_dir = Path(tmp_name)
        status_path = _resolve_status_json(args, tmp_dir, checks)

        gate_cmd = [str(SCRIPTS_DIR / "elish-status.sh"), "--gate", "--from-json", str(status_path)]
        if args.tier == "tier_2":
            gate_cmd.append("--require-clean-hil")
        if args.allow_offline:
            gate_cmd.append("--allow-offline")
        _run_step(checks, "status_gate", gate_cmd, args.repo_root)

        invariants_out = tmp_dir / "invariants-receipt.json"
        inv_cmd = [
            PYTHON, str(SCRIPTS_DIR / "verify-release-invariants.py"),
            "--recipe", str(args.recipe),
            "--candidate", str(args.candidate),
            "--baseline", str(args.baseline),
            "--stage1-report", str(args.stage1_report),
            "--out", str(invariants_out),
        ]
        if args.provenance is not None:
            inv_cmd.extend(["--provenance", str(args.provenance)])
        for pdir in args.patch_dir:
            inv_cmd.extend(["--patch-dir", str(pdir)])
        for proot in args.patch_root:
            inv_cmd.extend(["--patch-root", str(proot)])
        _run_step(checks, "verify_invariants", inv_cmd, args.repo_root)
        inv_data = json.loads(invariants_out.read_text(encoding="utf-8"))

        stage3_out = tmp_dir / "stage3.json"
        stage3_cmd = [
            PYTHON, str(SCRIPTS_DIR / "elish-preflight-stage3.py"),
            "--tier", args.tier,
            "--candidate", str(args.candidate),
            "--baseline", str(args.baseline),
            "--recipe", str(args.recipe),
            "--stage1-report", str(args.stage1_report),
            "--status-json", str(status_path),
            "--max-status-age-sec", str(args.max_status_age_sec),
            "--repo-root", str(args.repo_root),
            "--out", str(stage3_out),
        ]
        if args.provenance is not None:
            stage3_cmd.extend(["--provenance", str(args.provenance)])
        for pdir in args.patch_dir:
            stage3_cmd.extend(["--patch-dir", str(pdir)])
        for proot in args.patch_root:
            stage3_cmd.extend(["--patch-root", str(proot)])
        if args.tier == "tier_1":
            if args.fast_manifest is not None:
                stage3_cmd.extend(["--fast-manifest", str(args.fast_manifest)])
            if args.changed_paths is not None:
                stage3_cmd.append("--changed-paths")
                stage3_cmd.extend(args.changed_paths)
            if args.diff_base is not None:
                stage3_cmd.extend(["--diff-base", args.diff_base])
            if args.touch_surface is not None:
                stage3_cmd.extend(["--touch-surface", args.touch_surface])
        if args.tier == "tier_2" and phase == "pre_review":
            stage3_cmd.append("--pre-stage2")
        if args.stage2_verdict is not None:
            stage3_cmd.extend(["--stage2-verdict", str(args.stage2_verdict)])

        _run_step(checks, "stage3", stage3_cmd, args.repo_root)
        stage3_data = json.loads(stage3_out.read_text(encoding="utf-8"))

    repo_complete = _run_repo_checks(args, checks)

    receipt["artifacts"] = stage3_data.get("sha256")
    receipt["invariants_summary"] = inv_data.get("summary")
    receipt["closed_inventory_count"] = inv_data.get("closed_inventory_count")
    receipt["verified_patch_count"] = inv_data.get("verified_patch_count")
    receipt["stage3_status"] = stage3_data.get("status")
    receipt["review_message_id"] = review_message_id
    receipt["receipt_paths"] = {
        "recipe": str(args.recipe),
        "stage1_report": str(args.stage1_report),
        "provenance": str(args.provenance) if args.provenance else None,
        "status_json": str(args.status_json) if args.status_json else None,
        "stage2_verdict": str(args.stage2_verdict) if args.stage2_verdict else None,
    }

    if args.tier == "tier_1":
        tier1_info = stage3_data.get("tier1_eligibility", {})
        receipt["changed_paths"] = tier1_info.get("changed_paths", receipt.get("changed_paths"))
        receipt["touch_surface"] = tier1_info.get("touch_surface")
        receipt["reviewer"] = "bot:elish-reviewer"
        receipt["review_mode"] = "delta_diff"
        receipt["skippable"] = bool(args.numeric_only_tweak)
        if phase == "pre_review":
            receipt["reviewer_required"] = not bool(args.numeric_only_tweak)
            receipt["recommended_model"] = _recommended_tier1_model(args, tier1_info)
            receipt["next_action"] = "skip_reviewer_numeric_tweak" if args.numeric_only_tweak else "wake_elish_reviewer"
        else:
            receipt["reviewer_required"] = False
            receipt["recommended_model"] = None
            receipt["stage2_verdict_sha256"] = stage3_data.get("stage2_verdict_sha256")
            receipt["ready_for_hil"] = True
            receipt["next_action"] = "ready_for_hil"
    else:
        receipt["reviewer"] = "bot:elish-reviewer"
        receipt["review_mode"] = "full_stage2"
        if phase == "pre_review":
            receipt["reviewer_required"] = True
            receipt["skippable"] = False
            receipt["recommended_model"] = "auto/gpt-6.2-sol"
            receipt["next_action"] = "wake_elish_reviewer"
        else:
            receipt["reviewer_required"] = False
            receipt["skippable"] = False
            receipt["recommended_model"] = None
            receipt["stage2_verdict_sha256"] = stage3_data.get("stage2_verdict_sha256")
            receipt["ready_for_hil"] = True
            receipt["next_action"] = "ready_for_hil_or_flash_gate"

    if not repo_complete:
        receipt["status"] = "INCOMPLETE"
        receipt["pregate_status"] = "INCOMPLETE"
        receipt["reviewer_required"] = False
        receipt["ready_for_hil"] = False
        receipt["next_action"] = "run_without_skip_repo_tests"
        return 2, receipt

    receipt["status"] = "PASS"
    receipt["pregate_status"] = "PASS"
    return 0, receipt


def main():
    parser = argparse.ArgumentParser(description="Deterministic pre-gate before waking bot:elish-reviewer or HIL.")
    parser.add_argument("--tier", choices=("tier_0", "tier_1", "tier_2"), required=True)
    parser.add_argument("--phase", choices=("pre_review", "pre_boot"))
    parser.add_argument("--pre-stage2", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--status-json", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--recipe", type=Path)
    parser.add_argument("--stage1-report", "--stage1-log", dest="stage1_report", type=Path)
    parser.add_argument("--provenance", type=Path)
    parser.add_argument("--patch-root", action="append", default=[], type=Path)
    parser.add_argument("--patch-dir", action="append", default=[], type=Path)
    parser.add_argument("--fast-manifest", type=Path)
    parser.add_argument("--changed-paths", nargs="+")
    parser.add_argument("--touch-surface")
    parser.add_argument("--diff-base")
    parser.add_argument("--stage2-verdict", "--delta-verdict", dest="stage2_verdict", type=Path)
    parser.add_argument("--review-message-id")
    parser.add_argument("--numeric-only-tweak", action="store_true")
    parser.add_argument("--max-status-age-sec", type=int, default=600)
    parser.add_argument("--allow-offline", action="store_true")
    parser.add_argument("--skip-repo-tests", action="store_true")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args()

    if args.pre_stage2 and args.tier != "tier_2":
        parser.error("--pre-stage2 requires --tier tier_2")
    if args.numeric_only_tweak and args.tier != "tier_1":
        parser.error("--numeric-only-tweak requires --tier tier_1")

    inputs = [
        p for p in (
            args.status_json, args.candidate, args.baseline, args.recipe,
            args.stage1_report, args.provenance, args.fast_manifest, args.stage2_verdict,
        )
        if p is not None
    ]
    if args.out.exists() and any(p.exists() and args.out.samefile(p) for p in inputs):
        parser.error("--out must differ from all input files")

    try:
        code, receipt = execute(args)
    except PregateFailure as failure:
        code = failure.code if failure.code in (1, 2) else 1
        receipt = {
            "schema_version": 1,
            "tier": args.tier,
            "phase": args.phase or ("repo_only" if args.tier == "tier_0" else "pre_review"),
            "status": "FAIL",
            "pregate_status": "FAIL",
            "failed_step": failure.step,
            "error": failure.detail,
            "reviewer_required": False,
            "next_action": "return_to_coding_worker",
        }
    except (OSError, ValueError, TypeError, subprocess.SubprocessError) as error:
        code = 1
        receipt = {
            "schema_version": 1,
            "tier": args.tier,
            "status": "FAIL",
            "pregate_status": "FAIL",
            "failed_step": "pregate_internal",
            "error": str(error),
            "reviewer_required": False,
            "next_action": "return_to_coding_worker",
        }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if receipt["pregate_status"] == "INCOMPLETE":
        print(
            f"PREGATE_STATUS=INCOMPLETE tier={receipt['tier']} phase={receipt['phase']} "
            "reason=skip_repo_tests"
        )
        return 2
    if code != 0:
        print(f"PREGATE_STATUS=FAIL\n{receipt.get('failed_step')}: {receipt.get('error')}", file=sys.stderr)
        return code
    print(
        f"PREGATE_STATUS=PASS tier={receipt['tier']} phase={receipt['phase']} "
        f"reviewer_required={str(receipt['reviewer_required']).lower()} "
        f"model={receipt['recommended_model'] or 'none'}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
