import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from elish_status_gate import tree_errors


SHA256 = "[0-9a-f]{64}"
ROLES = {"candidate": "Target", "baseline": "Baseline", "recipe": "Recipe"}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stage1_hashes(path):
    text = path.read_text()
    if path.suffix == ".json":
        report = json.loads(text)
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
        }
    verdicts = re.findall(r"^(?:\*\*)?(PASS|BLOCK|FAIL) \((\d+) blocks?\)", text, re.M)
    if verdicts != [("PASS", "0")]:
        raise ValueError("Stage 1 must report PASS (0 blocks)")
    expected = {}
    for role, label in ROLES.items():
        matches = re.findall(rf"^- {label}(?: `[^`\n]+`)? SHA-256 `({SHA256})`\s*$", text, re.M)
        if len(matches) != 1:
            raise ValueError(f"Stage 1 must record exactly one {role} SHA-256")
        expected[role] = matches[0]
    return expected


def check_stage2(path, digests):
    text = path.read_text()
    verdicts = re.findall(r"^(?:\*\*)?(?:VERDICT:\s*)?(PASS|BLOCK|FAIL) \((\d+) BLOCKs?\)(?:\*\*)?[ \t]*$", text, re.M)
    if verdicts != [("PASS", "0")]:
        raise ValueError("Stage 2 must report PASS (0 BLOCKs)")
    audited = set(re.findall(rf"\b{SHA256}\b", text))
    if "sha256-manifest.txt" in text:
        manifest = path.parent / "evidence" / "sha256-manifest.txt"
        audited.update(re.findall(rf"^({SHA256})[ \t]+.+$", manifest.read_text(), re.M))
    if not set(digests.values()) <= audited:
        raise ValueError("Stage 2 evidence must bind the candidate, baseline and recipe SHA-256")


def verify(args, result):
    if args.tier == "fast" and not args.candidate.name.endswith("-debug-hil.img"):
        raise ValueError("fast tier requires a -debug-hil.img candidate")
    digests = {role: sha256(getattr(args, role)) for role in ROLES}
    result["sha256"] = digests
    expected = stage1_hashes(args.stage1_log)
    for role, actual in digests.items():
        if actual != expected[role]:
            raise ValueError(f"{role} SHA-256 mismatch: Stage 1 {expected[role]}, local {actual}")
    if args.tier == "strict" and args.stage2_verdict is None:
        raise ValueError("strict tier requires a Stage 2 verdict")
    if args.stage2_verdict is not None:
        check_stage2(args.stage2_verdict, digests)
    status = json.loads(args.status_json.read_text())
    if status["ssh"]["win"] is not True or status["ssh"]["wsl"] is not True:
        raise ValueError("Windows/WSL status must be online")
    errors = tree_errors(status)
    if errors:
        raise ValueError("\n".join(errors))
    result["protected_trees"] = status["trees"]


def main():
    parser = argparse.ArgumentParser()
    for name in ("candidate", "baseline", "recipe", "stage1-log", "status-json", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--stage2-verdict", type=Path)
    parser.add_argument("--tier", choices=("fast", "strict"), required=True)
    args = parser.parse_args()
    inputs = [args.candidate, args.baseline, args.recipe, args.stage1_log, args.status_json]
    if args.stage2_verdict is not None:
        inputs.append(args.stage2_verdict)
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
