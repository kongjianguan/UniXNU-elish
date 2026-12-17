import argparse
from datetime import datetime
import hashlib
from http.client import HTTPConnection, HTTPException
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode


SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
PYTHON = sys.executable
NUM_LITERAL_RE = re.compile(r"\b(?:0x[0-9a-fA-F]+|\d+(?:\.\d+)?)\b")
ALMA_ROOT = Path("/Applications/Alma.app/Contents/Resources/alma-server")
ALMA_ID = re.compile(r"[a-zA-Z0-9_-]{1,128}")
REVIEW_SEGMENT = re.compile(r"[a-zA-Z0-9_:-]{1,128}")
REVIEW_DISPATCH_WINDOW_MS = 5 * 60 * 1000


def _load_stage3_module():
    path = SCRIPTS_DIR / "elish-preflight-stage3.py"
    spec = importlib.util.spec_from_file_location("elish_preflight_stage3", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


STAGE3 = _load_stage3_module()
GATE_SCRIPTS = tuple(STAGE3.GATE_SCRIPTS)
GATE_SCRIPTS_SET = frozenset(GATE_SCRIPTS)
GATE_COEDIT_DOCS = tuple(STAGE3.GATE_COEDIT_DOCS)
RESTRICTED = STAGE3.RESTRICTED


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


def _git_run(repo_root, *args):
    return subprocess.run(
        ["git", "--no-replace-objects", *args],
        cwd=repo_root,
        env=_git_env(),
        capture_output=True,
        text=True,
        timeout=15,
    )


def _git_head(repo_root):
    proc = _git_run(repo_root, "rev-parse", "HEAD")
    if proc.returncode == 0:
        return proc.stdout.strip()
    return None


def _git_porcelain_paths(repo_root):
    proc = _git_run(repo_root, "status", "--porcelain=v1", "-z", "-uall")
    if proc.returncode != 0:
        raise PregateFailure("git_clean_tree", 1, f"git status failed in {repo_root}: {proc.stderr.strip()}")
    if not proc.stdout:
        return False, []
    entries = proc.stdout.split("\0")
    paths = []
    idx = 0
    while idx < len(entries):
        entry = entries[idx]
        idx += 1
        if not entry:
            continue
        if len(entry) < 4:
            raise PregateFailure("git_clean_tree", 1, f"unexpected git status entry: {entry!r}")
        status_xy = entry[:2]
        path = entry[3:]
        if path:
            paths.append(path)
        if status_xy[0] in ("R", "C") and idx < len(entries):
            orig = entries[idx]
            idx += 1
            if orig:
                paths.append(orig)
    return True, paths


def _check_clean_git_tree(repo_root):
    dirty, _ = _git_porcelain_paths(repo_root)
    if dirty:
        raise PregateFailure(
            "git_clean_tree",
            1,
            "working tree is dirty; commit changes before tier_1/tier_2 pregate",
        )


def _git_diff_names(repo_root, diff_base, head_sha):
    try:
        return STAGE3.git_diff_paths(repo_root, diff_base, head_sha)
    except ValueError as error:
        raise PregateFailure("git_diff", 1, str(error)) from error


def _resolve_authoritative_baseline(repo_root, *, step_name="tier0_baseline"):
    head_proc = _git_run(repo_root, "rev-parse", "--verify", "HEAD^{commit}")
    if head_proc.returncode != 0:
        raise PregateFailure(step_name, 1, f"cannot determine HEAD in {repo_root}: {head_proc.stderr.strip()}")
    head_sha = head_proc.stdout.strip()

    main_proc = _git_run(repo_root, "rev-parse", "--verify", "main^{commit}")
    if main_proc.returncode == 0:
        mb_proc = _git_run(repo_root, "merge-base", "main", "HEAD")
        if mb_proc.returncode != 0:
            raise PregateFailure(step_name, 1, f"git merge-base main HEAD failed: {mb_proc.stderr.strip()}")
        merge_base = mb_proc.stdout.strip()
        if merge_base != head_sha:
            return merge_base, head_sha
        parent_proc = _git_run(repo_root, "rev-parse", "--verify", "HEAD~1^{commit}")
        if parent_proc.returncode == 0:
            return parent_proc.stdout.strip(), head_sha

    root_proc = _git_run(repo_root, "rev-list", "--max-parents=0", "HEAD")
    roots = [line.strip() for line in root_proc.stdout.splitlines() if line.strip()]
    if root_proc.returncode != 0 or not roots:
        raise PregateFailure(step_name, 1, "cannot determine authoritative baseline commit")
    return roots[-1], head_sha


def _enforce_baseline_floor(repo_root, requested_diff_base, auth_base, *, step_name="tier0_gate_script_guard"):
    req_proc = _git_run(repo_root, "rev-parse", "--verify", f"{requested_diff_base}^{{commit}}")
    if req_proc.returncode != 0:
        raise PregateFailure(
            step_name,
            1,
            f"invalid --diff-base {requested_diff_base!r}: {req_proc.stderr.strip()}",
        )
    req_sha = req_proc.stdout.strip()
    anc_proc = _git_run(repo_root, "merge-base", "--is-ancestor", req_sha, auth_base)
    if anc_proc.returncode != 0:
        raise PregateFailure(
            step_name,
            1,
            f"--diff-base {requested_diff_base} ({req_sha}) narrows scan past authoritative baseline {auth_base}",
        )
    return req_sha


def _resolve_tier0_baseline(repo_root, requested_diff_base):
    auth_base, head_sha = _resolve_authoritative_baseline(repo_root, step_name="tier0_baseline")
    if requested_diff_base is not None:
        req_sha = _enforce_baseline_floor(
            repo_root, requested_diff_base, auth_base, step_name="tier0_gate_script_guard"
        )
        return req_sha, head_sha
    return auth_base, head_sha


def _check_tier0_gate_script_guard(repo_root, requested_diff_base):
    effective_base, head_sha = _resolve_tier0_baseline(repo_root, requested_diff_base)
    changed = set()
    _, porcelain_paths = _git_porcelain_paths(repo_root)
    changed.update(porcelain_paths)

    if effective_base == head_sha:
        proc = _git_run(repo_root, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD")
    else:
        proc = _git_run(repo_root, "diff", "--name-only", f"{effective_base}..HEAD")
    if proc.returncode != 0:
        raise PregateFailure(
            "tier0_gate_script_guard",
            1,
            f"git diff failed for baseline {effective_base}: {proc.stderr.strip()}",
        )
    changed.update(line.strip() for line in proc.stdout.splitlines() if line.strip())

    hits = sorted(changed & GATE_SCRIPTS_SET)
    if hits:
        raise PregateFailure(
            "tier0_gate_script_guard",
            1,
            f"gate/guard/hook script edits require tier_1+ independent Alma review (hit: {hits})",
        )
    return effective_base


def _is_gate_coedit_path(changed):
    return STAGE3.is_gate_coedit_path(changed)


def _verify_numeric_only_diff(repo_root, diff_base):
    if not diff_base:
        raise PregateFailure("numeric_only_tweak", 1, "--numeric-only-tweak requires --diff-base to verify diff")
    proc = _git_run(repo_root, "diff", "--unified=0", f"{diff_base}..HEAD")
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
    timeout = 480 if name == 'test_gates' and os.environ.get('WSL_DISTRO_NAME') else 180
    proc = subprocess.run(argv, cwd=cwd, env=_git_env(), capture_output=True, text=True, timeout=timeout)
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


def _validate_and_hash_status(status_path, max_age_sec, checks):
    raw_bytes = status_path.read_bytes()
    status_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    try:
        status_obj = json.loads(raw_bytes.decode("utf-8"), object_pairs_hook=STAGE3.unique_object)
        if not isinstance(status_obj, dict):
            raise ValueError("status JSON must be an object")
        STAGE3.check_status_time(status_obj, max_age_sec)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        checks.append({"step": "status_age", "returncode": 1, "status": "FAIL"})
        raise PregateFailure("status_age", 1, str(exc)) from exc
    checks.append({"step": "status_age", "returncode": 0, "status": "PASS"})
    return status_obj["ts"], status_sha256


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


def _verify_delta_verdict_text(verdict_path, *, expected_head=None, expected_bases=()):
    if verdict_path is None:
        raise PregateFailure("delta_verdict_input", 1, "delta verdict file is required")
    if not verdict_path.is_file():
        raise PregateFailure("delta_verdict", 1, f"missing delta verdict file: {verdict_path}")
    raw_bytes = verdict_path.read_bytes()
    text = raw_bytes.decode("utf-8")
    if verdict_path.suffix == ".json":
        payload = json.loads(text, object_pairs_hook=STAGE3.unique_object)
        if not isinstance(payload, dict) or payload.get("verdict") != "PASS" or type(payload.get("blocks")) is not int or payload.get("blocks") != 0:
            raise PregateFailure("delta_verdict", 1, "delta verdict JSON must report PASS (0 blocks)")
        if expected_head:
            if payload.get("git_head") != expected_head:
                raise PregateFailure(
                    "delta_verdict",
                    1,
                    f"delta verdict JSON must bind current git_head {expected_head}",
                )
            allowed_ranges = [
                rng for base in expected_bases if base
                for rng in (f"{base}..HEAD", f"{base}..{expected_head}")
            ]
            if allowed_ranges and payload.get("diff_range") not in allowed_ranges:
                raise PregateFailure(
                    "delta_verdict",
                    1,
                    f"delta verdict JSON must bind diff_range ({allowed_ranges[0]})",
                )
        return hashlib.sha256(raw_bytes).hexdigest()

    verdicts = re.findall(r"^VERDICT:\s*(PASS|BLOCK|FAIL)\s*\((\d+)\s*BLOCKs?\)\s*$", text, re.M)
    if verdicts != [("PASS", "0")]:
        raise PregateFailure("delta_verdict", 1, "delta verdict Markdown must end with VERDICT: PASS (0 BLOCKs)")

    if expected_head:
        if expected_head not in text:
            raise PregateFailure(
                "delta_verdict",
                1,
                f"delta verdict must bind current git_head {expected_head}",
            )
        allowed_ranges = []
        for base in expected_bases:
            if base:
                allowed_ranges.append(f"{base}..HEAD")
                allowed_ranges.append(f"{base}..{expected_head}")
        if allowed_ranges and not any(rng in text for rng in allowed_ranges):
            raise PregateFailure(
                "delta_verdict",
                1,
                f"delta verdict must bind diff_range ({allowed_ranges[0]})",
            )
    return hashlib.sha256(raw_bytes).hexdigest()


def _alma_server(env):
    listen = subprocess.run(
        ["/usr/sbin/lsof", "-nP", "-a", "-iTCP@127.0.0.1:23001", "-sTCP:LISTEN", "-Fpu"],
        env=env, capture_output=True, check=True, text=True, timeout=5,
    ).stdout.splitlines()
    owners = [field for field in listen if field.startswith(("p", "u"))]
    if len(owners) != 2 or not re.fullmatch(r"p[0-9]+", owners[0]) or owners[1] != f"u{os.getuid()}":
        raise ValueError("Alma loopback listener does not belong to the current user")
    pid = owners[0][1:]
    executable = subprocess.run(
        ["/usr/sbin/lsof", "-a", "-p", pid, "-d", "txt", "-Fn"],
        env=env, capture_output=True, check=True, text=True, timeout=5,
    ).stdout.splitlines()
    if executable[:3] != [f"p{pid}", "ftxt", f"n{ALMA_ROOT / 'go/alma-server'}"]:
        raise ValueError("Alma loopback listener is not the installed Alma server")
    return pid


def _alma_get_json(connection, path, **params):
    query = f"?{urlencode(params)}" if params else ""
    connection.request("GET", path + query)
    with connection.getresponse() as response:
        if response.status != 200 or response.headers.get_content_type() != "application/json":
            raise ValueError(f"Alma review readback returned HTTP {response.status}")
        raw = response.read(8_000_001)
        if len(raw) > 8_000_000:
            raise ValueError("Alma review readback exceeds 8 MB per response")
    return json.loads(raw, object_pairs_hook=STAGE3.unique_object)


def _alma_review_child(status, lead, review_ref, *, require_complete=True):
    matches = [child for child in status["children"] if child["ref"] == review_ref]
    if status["lead"]["ref"] != lead or len(matches) != 1 or matches[0]["origin"] != "spawn":
        raise PregateFailure("alma_review", 1, "review thread must be spawned by the selected lead")
    child = matches[0]
    kind = review_ref.split(":", 1)[0]
    agent = {"alma": "alma", "herdr": "codex"}[kind]
    states = {"done"} if kind == "alma" else {"done", "idle"}
    if child["kind"] != kind or child["agent"] != agent or (require_complete and child["state"] not in states):
        raise PregateFailure("alma_review", 1, "review thread must be a completed Alma or Codex child")
    return child


def _herdr_review_transcript(connection, review_ref, expected_session_id, *, require_empty_queue=True):
    address = review_ref.removeprefix("herdr:").split("/")
    pane = address[-1]
    path = "/api/herdr"
    if len(address) == 2:
        path += f"/computers/{address[0]}"
    path += "/chat"
    snapshot = _alma_get_json(connection, path, pane=pane)
    session_id = snapshot["session_id"]
    _check_herdr_session(session_id, expected_session_id)
    if require_empty_queue and snapshot["queued"] != []:
        raise ValueError("Codex review has queued input")
    page = snapshot["page"]
    pages = [page["items"]]
    while page["start"] > 0 and len(pages) < 64:
        before = page["start"]
        earlier = _alma_get_json(connection, path, pane=pane, before=before)
        page = earlier["page"]
        if earlier["session_id"] != session_id or page["end"] != before or not 0 <= page["start"] < before:
            raise ValueError("Codex review transcript changed during paginated readback")
        pages.append(page["items"])
    if page["start"] != 0:
        raise ValueError("unable to read the complete Codex review transcript")
    current = _alma_get_json(connection, path, pane=pane, limit=1)
    if (current["session_id"] != session_id or current["page"]["end"] != snapshot["page"]["end"]
            or (require_empty_queue and current["queued"] != [])):
        raise ValueError("Codex review transcript changed during readback")
    return session_id, [row for items in reversed(pages) for row in items]


def _check_herdr_session(session_id, expected_session_id):
    if (not session_id or (expected_session_id is not None and session_id != expected_session_id)
            or session_id == os.environ.get("CODEX_THREAD_ID")):
        raise ValueError("Codex review session does not match the dispatch receipt")


def _alma_message_text(row, thread_id, role):
    message = row["message"]
    if (row["threadId"] != thread_id or message["role"] != role
            or row["metadata"].get("versionCount", 1) != 1):
        raise ValueError("Alma review message is edited or belongs to a different thread or role")
    parts = message["parts"]
    if role == "assistant":
        last_step = max((index for index, part in enumerate(parts) if part["type"] == "step-start"), default=-1)
        parts = parts[last_step + 1:]
        if any(part["type"].startswith("tool-") for part in parts):
            raise ValueError("Alma review reply must end with a verdict after its tool calls")
    return "".join(part["text"] for part in parts if part["type"] == "text")


def _alma_review_turns(lead, thread_id, thread):
    messages = thread["messages"]
    if thread["id"] != thread_id or thread["isGenerating"] is not False or not messages:
        raise ValueError("Alma review transcript must be finished and belong to the selected thread")
    request = messages[0]
    metadata = request["metadata"]
    if (metadata.get("fromThreadId") != lead.removeprefix("alma:") or metadata.get("source") != "thread-send"
            or metadata.get("automated") is not True):
        raise ValueError("Alma review must begin with the original lead request")
    prompt = _alma_message_text(request, thread_id, "user")
    replies = []
    parent = None
    completed = False
    for row in messages:
        role = row["message"]["role"]
        if row["parentId"] != parent or role not in {"user", "assistant"}:
            raise ValueError("Alma review messages must follow one parent chain")
        parent = row["id"]
        if row["threadId"] != thread_id or row["metadata"].get("versionCount", 1) != 1:
            raise ValueError("Alma review message is edited or belongs to a different thread")
        completed = (role == "assistant" and row["metadata"].get("turnEndReason") == "stop"
                     and isinstance(row["metadata"].get("usage"), dict))
        if completed:
            replies.append((row["id"], _alma_message_text(row, thread_id, "assistant")))
    if not completed:
        raise ValueError("Alma review has no completed final reply to its latest request")
    return request["id"], prompt, replies


def _herdr_request(messages):
    request = next((row for row in messages if row["kind"] == "user"), None)
    if request is None:
        raise ValueError("Codex review has no original request")
    return request


def _review_request_sha256(path):
    return hashlib.sha256(path.read_bytes().rstrip(b"\n")).hexdigest()


def _check_review_freshness(request, dispatched_at):
    if not isinstance(dispatched_at, int) or dispatched_at <= 0:
        raise PregateFailure("alma_review", 1, "review dispatch receipt has no dispatch time")
    try:
        request_time = datetime.fromisoformat(request["time"].replace("Z", "+00:00")).timestamp() * 1000
    except (AttributeError, TypeError, ValueError) as error:
        raise PregateFailure("alma_review", 1, "Codex review request has no readable time") from error
    if abs(request_time - dispatched_at) > REVIEW_DISPATCH_WINDOW_MS:
        raise PregateFailure("alma_review", 1, "Codex review session predates or postdates the dispatch")


def _herdr_review_record(messages, request_path, expected_request_id=None):
    request = _herdr_request(messages)
    reply = None
    replies = []
    for row in messages:
        if row["kind"] == "user":
            if reply is not None:
                replies.append((reply["id"], reply["text"]))
        reply = row if row["kind"] == "assistant" else None
    if reply is None:
        raise ValueError("Codex review has no completed final reply")
    replies.append((reply["id"], reply["text"]))
    if hashlib.sha256(request["text"].encode("utf-8").rstrip(b"\n")).hexdigest() != _review_request_sha256(request_path):
        raise ValueError("Codex review request does not match the dispatched review request")
    if expected_request_id is not None and request["id"] != expected_request_id:
        raise ValueError("Codex review first request differs from the dispatch receipt")
    return request["id"], request["text"], replies


def _load_review_dispatch(path, lead, review_ref):
    if path is None or not path.is_file():
        raise PregateFailure("alma_review", 1, "Codex review requires --review-dispatch from the spawn step")
    try:
        receipt = json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=STAGE3.unique_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PregateFailure("alma_review", 1, f"invalid review dispatch receipt: {error}") from error
    required = {"lead", "thread_ref", "title", "session_id", "request_id", "request_sha256", "created_at"}
    if (not isinstance(receipt, dict) or set(receipt) != required
            or receipt["lead"] != lead or receipt["thread_ref"] != review_ref
            or not isinstance(receipt["session_id"], str) or not receipt["session_id"]
            or not isinstance(receipt["request_id"], str) or not receipt["request_id"]
            or not isinstance(receipt["title"], str) or not receipt["title"]
            or type(receipt["created_at"]) is not int or receipt["created_at"] <= 0
            or not re.fullmatch(r"[0-9a-f]{64}", str(receipt["request_sha256"]))):
        raise PregateFailure("alma_review", 1, "review dispatch receipt does not match the selected lead and review thread")
    return receipt


def _require_alma_review(args):
    lead, thread_id = args.alma_lead, args.alma_review_thread
    review_ref = thread_id if thread_id and ":" in thread_id else f"alma:{thread_id or ''}"
    kind, _, address = review_ref.partition(":")
    segments = address.split("/")
    current_alma = os.environ.get("ALMA_THREAD_ID")
    current_panes = {os.environ.get("HERDR_PANE_ID"), os.environ.get("HC_TERMINAL_ID")}
    if (not lead or not lead.startswith("alma:") or not ALMA_ID.fullmatch(lead[5:])
            or kind not in {"alma", "herdr"} or len(segments) > (2 if kind == "herdr" else 1)
            or not all((REVIEW_SEGMENT if kind == "herdr" else ALMA_ID).fullmatch(segment) for segment in segments)
            or review_ref == lead or (kind == "alma" and address == current_alma)
            or (kind == "herdr" and segments[-1] in current_panes)):
        raise PregateFailure("alma_review", 1, "pre_boot requires --alma-lead and an independent --alma-review-thread")
    if args.stage2_verdict.suffix != ".json":
        raise PregateFailure("alma_review", 1, "Alma review requires the original structured JSON verdict")
    if kind == "herdr":
        dispatch = _load_review_dispatch(args.review_dispatch, lead, review_ref)
        if args.review_request is None or not args.review_request.is_file():
            raise PregateFailure("alma_review", 1, "Codex review requires --review-request")
        if _review_request_sha256(args.review_request) != dispatch["request_sha256"]:
            raise PregateFailure("alma_review", 1, "review request file differs from the dispatch receipt")
    return review_ref


def _alma_verdict_reply(prompt, replies, expected, verdict_sha256):
    prefix = "ELISH_REVIEW_BINDING="
    first_line = prompt.split("\n", 1)[0]
    if (not first_line.startswith(prefix)
            or json.loads(first_line[len(prefix):], object_pairs_hook=STAGE3.unique_object) != expected):
        raise PregateFailure("alma_review", 1, "review request does not bind this source range and these artifacts")
    for message_id, content in reversed(replies):
        content = content.strip()
        block = re.fullmatch(r"```json[ \t]*\n(.*?\n)```[ \t]*\n?", content, re.S)
        body = block.group(1) if block else content
        raw = (body if body.endswith("\n") else body + "\n").encode("utf-8")
        try:
            verdict = json.loads(raw, object_pairs_hook=STAGE3.unique_object)
        except json.JSONDecodeError:
            continue
        if not isinstance(verdict, dict) or "verdict" not in verdict:
            continue
        if (verdict.get("verdict") != "PASS" or type(verdict.get("blocks")) is not int
                or verdict["blocks"] != 0 or any(verdict.get(key) != value for key, value in expected.items())):
            raise PregateFailure("alma_review", 1, "latest JSON verdict must report PASS with zero blocks and bind the review request")
        if hashlib.sha256(raw).hexdigest() != verdict_sha256:
            raise PregateFailure("alma_review", 1, "local verdict bytes differ from the original review reply")
        return message_id
    raise PregateFailure("alma_review", 1, "review transcript has no completed JSON verdict")


def _verify_alma_review(args, receipt, verdict_sha256):
    lead = args.alma_lead
    review_ref = _require_alma_review(args)
    kind, thread_id = review_ref.split(":", 1)
    env = {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin"}
    connection = HTTPConnection("127.0.0.1", 23001, timeout=15)
    try:
        pid = _alma_server(env)
        status = _alma_get_json(connection, "/api/lead/status", ref=lead)
        child = _alma_review_child(status, lead, review_ref)
        if kind == "alma":
            transcript = _alma_get_json(connection, f"/api/threads/{thread_id}")
            request_id, prompt, replies = _alma_review_turns(lead, thread_id, transcript)
            session_id = None
        else:
            dispatch = _load_review_dispatch(args.review_dispatch, lead, review_ref)
            if child["title"] != dispatch["title"]:
                raise ValueError("Codex review thread title differs from the dispatch receipt")
            session_id, transcript = _herdr_review_transcript(connection, review_ref, dispatch["session_id"])
            _check_review_freshness(_herdr_request(transcript), dispatch["created_at"])
            request_id, prompt, replies = _herdr_review_record(transcript, args.review_request, dispatch["request_id"])
        message_id = _alma_verdict_reply(prompt, replies, receipt["review_binding"], verdict_sha256)
        current = _alma_review_child(_alma_get_json(connection, "/api/lead/status", ref=lead), lead, review_ref)
        if current["updatedAt"] != child["updatedAt"] or pid != _alma_server(env):
            raise ValueError("Alma dispatch record or server changed during review readback")
    except (AttributeError, KeyError, OSError, TypeError, ValueError, HTTPException, subprocess.SubprocessError) as error:
        raise PregateFailure("alma_review", 1, str(error)) from error
    finally:
        connection.close()
    verified = {
        "source": kind, "lead": lead, "thread_ref": review_ref, "thread_id": thread_id,
        "request_id": request_id, "message_id": message_id, "verdict_sha256": verdict_sha256,
    }
    if session_id is not None:
        verified["session_id"] = session_id
    return verified


def _review_binding(repo_root, receipt, base, artifacts):
    head = receipt["git_head"]
    diff = subprocess.run(
        ["git", "--no-replace-objects", "diff", "--no-ext-diff", "--no-textconv", "--no-color",
         "--no-renames", "--binary", base, head],
        cwd=repo_root, env=_git_env(), capture_output=True, check=True, timeout=15,
    ).stdout
    return {
        "tier": receipt["tier"],
        "git_head": head,
        "diff_range": f"{base}..{head}",
        "diff_sha256": hashlib.sha256(diff).hexdigest(),
        "artifacts": artifacts,
    }


def _execute_tier1_gate_scripts(args, phase, checks, receipt):
    partial_image_flags = [
        flag for flag, val in (
            ("--baseline", args.baseline),
            ("--recipe", args.recipe),
            ("--stage1-report", args.stage1_report),
            ("--provenance", args.provenance),
            ("--fast-manifest", args.fast_manifest),
        )
        if val is not None
    ]
    if partial_image_flags:
        raise PregateFailure(
            "inputs",
            1,
            f"tier_1 without --candidate cannot accept partial image inputs ({', '.join(partial_image_flags)})",
        )
    if not args.diff_base:
        raise PregateFailure("inputs", 1, "tier_1 gate_scripts mode requires --diff-base")

    auth_base, head_sha = _resolve_authoritative_baseline(args.repo_root, step_name="gate_scripts_baseline")
    req_sha = _enforce_baseline_floor(
        args.repo_root, args.diff_base, auth_base, step_name="gate_scripts_scope"
    )
    receipt["authoritative_base"] = auth_base
    receipt["diff_base"] = req_sha
    receipt["diff_range"] = f"{req_sha}..HEAD"

    changed_paths = _git_diff_names(args.repo_root, req_sha, head_sha)
    if args.changed_paths is not None and set(args.changed_paths) != set(changed_paths):
        raise PregateFailure(
            "changed_paths",
            1,
            f"--changed-paths does not match git diff --name-only {req_sha}..HEAD",
        )
    bad_paths = [p for p in changed_paths if not _is_gate_coedit_path(p)]
    if bad_paths:
        raise PregateFailure(
            "gate_scripts_scope",
            1,
            f"tier_1 without --candidate only allows GATE_SCRIPTS and co-edited docs; rejected: {bad_paths}",
        )

    numeric_verified_lines = 0
    if args.numeric_only_tweak:
        numeric_verified_lines = _verify_numeric_only_diff(args.repo_root, req_sha)
        receipt["numeric_only_tweak_verified"] = True
        receipt["numeric_only_tweak_lines"] = numeric_verified_lines

    verdict_sha256 = None
    review_required = phase == "pre_boot" and not args.numeric_only_tweak
    if review_required:
        if args.stage2_verdict is None:
            raise PregateFailure(
                "delta_verdict_input",
                1,
                "tier_1 gate_scripts pre_boot requires --delta-verdict/--stage2-verdict unless verified --numeric-only-tweak",
            )
        verdict_sha256 = _verify_delta_verdict_text(
            args.stage2_verdict,
            expected_head=head_sha,
            expected_bases=(req_sha, args.diff_base),
        )
    elif phase == "pre_boot" and args.stage2_verdict is not None:
        verdict_sha256 = _verify_delta_verdict_text(
            args.stage2_verdict,
            expected_head=head_sha,
            expected_bases=(req_sha, args.diff_base),
        )
    receipt["review_binding"] = _review_binding(args.repo_root, receipt, req_sha, {})
    if review_required:
        receipt["alma_review"] = _verify_alma_review(args, receipt, verdict_sha256)

    with tempfile.TemporaryDirectory(prefix="elish-pregate-") as tmp_name:
        tmp_dir = Path(tmp_name)
        status_path = _resolve_status_json(args, tmp_dir, checks)
        status_ts, status_sha256 = _validate_and_hash_status(status_path, args.max_status_age_sec, checks)
        receipt["status_ts"] = status_ts
        receipt["status_sha256"] = status_sha256
        gate_cmd = [str(SCRIPTS_DIR / "elish-status.sh"), "--gate", "--from-json", str(status_path)]
        if args.allow_offline:
            gate_cmd.append("--allow-offline")
        _run_step(checks, "status_gate", gate_cmd, args.repo_root)

    repo_complete = _run_repo_checks(args, checks)
    receipt["changed_paths"] = changed_paths
    receipt["touch_surface"] = "gate_scripts"
    receipt["reviewer"] = "alma"
    receipt["review_mode"] = "delta_diff"
    receipt["skippable"] = bool(args.numeric_only_tweak)
    if verdict_sha256 is not None:
        receipt["verdict_sha256"] = verdict_sha256
    receipt["receipt_paths"] = {
        "status_json": str(args.status_json) if args.status_json else None,
        "stage2_verdict": str(args.stage2_verdict) if args.stage2_verdict else None,
    }

    if phase == "pre_review":
        receipt["reviewer_required"] = not bool(args.numeric_only_tweak)
        receipt["recommended_model"] = None if args.numeric_only_tweak else "auto/gpt-6.2-sol"
        receipt["next_action"] = "skip_reviewer_numeric_tweak" if args.numeric_only_tweak else "request_alma_review"
    else:
        receipt["reviewer_required"] = False
        receipt["recommended_model"] = None
        receipt["ready_for_merge"] = True
        receipt["next_action"] = "ready_for_merge"

    if not repo_complete:
        receipt["status"] = "INCOMPLETE"
        receipt["pregate_status"] = "INCOMPLETE"
        receipt["reviewer_required"] = False
        receipt["ready_for_merge"] = False
        receipt["next_action"] = "run_without_skip_repo_tests"
        return 2, receipt

    receipt["status"] = "PASS"
    receipt["pregate_status"] = "PASS"
    return 0, receipt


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
        if args.status_json is not None:
            raise PregateFailure("inputs", 1, "tier_0 does not accept --status-json")
        receipt["phase"] = "repo_only"
        resolved_base = _check_tier0_gate_script_guard(args.repo_root, args.diff_base)
        receipt["diff_base"] = resolved_base
        receipt["diff_range"] = f"{resolved_base}..HEAD"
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

    if args.tier == "tier_1" and args.candidate is None:
        return _execute_tier1_gate_scripts(args, phase, checks, receipt)

    _require_release_inputs(args)

    numeric_verified_lines = 0
    if args.numeric_only_tweak:
        numeric_verified_lines = _verify_numeric_only_diff(args.repo_root, args.diff_base)
        receipt["numeric_only_tweak_verified"] = True
        receipt["numeric_only_tweak_lines"] = numeric_verified_lines

    review_required = phase == "pre_boot" and not args.numeric_only_tweak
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
    if review_required:
        _require_alma_review(args)

    if args.tier == "tier_1" and not args.diff_base:
        raise PregateFailure("review_baseline", 1, "tier_1 image preflight requires --diff-base")
    auth_base, _ = _resolve_authoritative_baseline(args.repo_root, step_name="review_baseline")
    review_base = auth_base
    if args.diff_base is not None:
        review_base = _enforce_baseline_floor(
            args.repo_root, args.diff_base, auth_base, step_name="review_baseline"
        )
    receipt["diff_base"] = review_base
    receipt["diff_range"] = f"{review_base}..HEAD"
    if args.diff_base is not None:
        receipt["changed_paths"] = _git_diff_names(args.repo_root, review_base, head_sha)

    with tempfile.TemporaryDirectory(prefix="elish-pregate-") as tmp_name:
        tmp_dir = Path(tmp_name)
        status_path = _resolve_status_json(args, tmp_dir, checks)
        status_ts, status_sha256 = _validate_and_hash_status(status_path, args.max_status_age_sec, checks)
        receipt["status_ts"] = status_ts
        receipt["status_sha256"] = status_sha256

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
            stage3_cmd.extend(["--diff-base", review_base])
            if args.fast_manifest is not None:
                stage3_cmd.extend(["--fast-manifest", str(args.fast_manifest)])
            if args.changed_paths is not None:
                stage3_cmd.append("--changed-paths")
                stage3_cmd.extend(args.changed_paths)
            if args.touch_surface is not None:
                stage3_cmd.extend(["--touch-surface", args.touch_surface])
        if args.tier == "tier_2" and phase == "pre_review":
            stage3_cmd.append("--pre-stage2")
        if args.stage2_verdict is not None:
            stage3_cmd.extend(["--stage2-verdict", str(args.stage2_verdict)])

        _run_step(checks, "stage3", stage3_cmd, args.repo_root)
        stage3_data = json.loads(stage3_out.read_text(encoding="utf-8"))
        if args.tier == "tier_1":
            tier1_info = stage3_data["tier1_eligibility"]
            if (tier1_info["git_head"] != head_sha or tier1_info["diff_base"] != review_base
                    or tier1_info["changed_paths"] != receipt["changed_paths"]):
                raise PregateFailure("stage3", 1, "Stage 3 did not verify the same frozen Git range")

    repo_complete = _run_repo_checks(args, checks)

    receipt["artifacts"] = stage3_data.get("sha256")
    receipt["invariants_summary"] = inv_data.get("summary")
    receipt["closed_inventory_count"] = inv_data.get("closed_inventory_count")
    receipt["verified_patch_count"] = inv_data.get("verified_patch_count")
    receipt["stage3_status"] = stage3_data.get("status")
    receipt["review_binding"] = _review_binding(args.repo_root, receipt, review_base, receipt["artifacts"])
    if review_required:
        receipt["alma_review"] = _verify_alma_review(args, receipt, stage3_data["stage2_verdict_sha256"])
    receipt["receipt_paths"] = {
        "recipe": str(args.recipe),
        "stage1_report": str(args.stage1_report),
        "provenance": str(args.provenance) if args.provenance else None,
        "status_json": str(args.status_json) if args.status_json else None,
        "stage2_verdict": str(args.stage2_verdict) if args.stage2_verdict else None,
    }

    if args.tier == "tier_1":
        receipt["touch_surface"] = tier1_info.get("touch_surface")
        receipt["reviewer"] = "alma"
        receipt["review_mode"] = "delta_diff"
        receipt["skippable"] = bool(args.numeric_only_tweak)
        if phase == "pre_review":
            receipt["reviewer_required"] = not bool(args.numeric_only_tweak)
            receipt["recommended_model"] = _recommended_tier1_model(args, tier1_info)
            receipt["next_action"] = "skip_reviewer_numeric_tweak" if args.numeric_only_tweak else "request_alma_review"
        else:
            receipt["reviewer_required"] = False
            receipt["recommended_model"] = None
            receipt["stage2_verdict_sha256"] = stage3_data.get("stage2_verdict_sha256")
            if stage3_data.get("stage2_verdict_sha256"):
                receipt["verdict_sha256"] = stage3_data["stage2_verdict_sha256"]
            receipt["ready_for_hil"] = True
            receipt["next_action"] = "ready_for_hil"
    else:
        receipt["reviewer"] = "alma"
        receipt["review_mode"] = "full_stage2"
        if phase == "pre_review":
            receipt["reviewer_required"] = True
            receipt["skippable"] = False
            receipt["recommended_model"] = "auto/gpt-6.2-sol"
            receipt["next_action"] = "request_alma_review"
        else:
            receipt["reviewer_required"] = False
            receipt["skippable"] = False
            receipt["recommended_model"] = None
            receipt["stage2_verdict_sha256"] = stage3_data.get("stage2_verdict_sha256")
            if stage3_data.get("stage2_verdict_sha256"):
                receipt["verdict_sha256"] = stage3_data["stage2_verdict_sha256"]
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


def _write_review_dispatch(args):
    if (args.alma_lead is None or args.alma_review_thread is None or args.review_request is None
            or not args.alma_review_thread.startswith("herdr:")):
        raise PregateFailure(
            "alma_review", 1,
            "--write-review-dispatch requires --alma-lead, a herdr --alma-review-thread and --review-request",
        )
    if not args.review_request.is_file():
        raise PregateFailure("alma_review", 1, f"missing review request: {args.review_request}")
    connection = HTTPConnection("127.0.0.1", 23001, timeout=15)
    try:
        status = _alma_get_json(connection, "/api/lead/status", ref=args.alma_lead)
        child = _alma_review_child(status, args.alma_lead, args.alma_review_thread, require_complete=False)
        session_id, messages = _herdr_review_transcript(
            connection, args.alma_review_thread, None, require_empty_queue=False
        )
        request = _herdr_request(messages)
        request_sha256 = _review_request_sha256(args.review_request)
        if hashlib.sha256(request["text"].encode("utf-8").rstrip(b"\n")).hexdigest() != request_sha256:
            raise ValueError("Codex review first request differs from --review-request")
    except (KeyError, OSError, TypeError, ValueError, HTTPException, subprocess.SubprocessError) as error:
        raise PregateFailure("alma_review", 1, str(error)) from error
    finally:
        connection.close()
    return {
        "lead": args.alma_lead,
        "thread_ref": args.alma_review_thread,
        "title": child["title"],
        "session_id": session_id,
        "request_id": request["id"],
        "request_sha256": request_sha256,
        "created_at": int(time.time() * 1000),
    }


def main():
    parser = argparse.ArgumentParser(description="Deterministic pre-gate for independent Alma review and HIL.")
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
    parser.add_argument("--alma-lead", help="coordinating Alma lead ref (alma:<threadId>)")
    parser.add_argument("--alma-review-thread", help="review child ref (alma:<threadId>, herdr:<pane>, or herdr:<computer>/<pane>)")
    parser.add_argument("--review-request", type=Path, help="the exact review request sent to the thread")
    parser.add_argument("--review-dispatch", type=Path, help="Codex review dispatch receipt from --write-review-dispatch")
    parser.add_argument("--write-review-dispatch", action="store_true")
    parser.add_argument("--numeric-only-tweak", action="store_true")
    parser.add_argument("--max-status-age-sec", type=int, default=600)
    parser.add_argument("--allow-offline", action="store_true")
    parser.add_argument("--skip-repo-tests", action="store_true")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args()

    if args.write_review_dispatch:
        if args.out.exists() and args.review_request is not None and args.out.samefile(args.review_request):
            parser.error("--out must differ from --review-request")
        try:
            receipt = _write_review_dispatch(args)
        except PregateFailure as failure:
            print(f"REVIEW_DISPATCH_FAILED\n{failure.detail}", file=sys.stderr)
            return failure.code if failure.code in (1, 2) else 1
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"REVIEW_DISPATCH={args.out}")
        return 0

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
