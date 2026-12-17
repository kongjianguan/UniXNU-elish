import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SPRINT = Path(__file__).resolve().parent
HOT = ROOT / "scripts/elish-hotupdate"
sys.path.insert(0, str(HOT))
import common

CLIENT = HOT / "client.py"
KEY = common.DEFAULT_KEY
WORK_ROOT = ROOT / ".local/gfx-work/hot-resume"
STATUS_PATH = SPRINT / "gfx-budget03-status-projection.json"
APP_INFO_PATH = SPRINT / "gfx-budget03-app-info.json"
COMPANION_BUILD = ROOT / ".local/scene-app/build.json"
COMPANION_BINARY = ROOT / ".local/scene-app/elish-performanced"


def client(args, input_text=None, expect_ok=True):
    command = [sys.executable, "-B", str(CLIENT), *map(str, args)]
    result = subprocess.run(command, cwd=ROOT, input=input_text, capture_output=True, text=True)
    if expect_ok:
        if result.returncode != 0:
            raise AssertionError(f"client failed: {command}: {result.stderr}")
        return json.loads(result.stdout)
    if result.returncode == 0:
        raise AssertionError(f"client unexpectedly succeeded: {command}: {result.stdout}")
    lines = [line for line in result.stderr.splitlines() if line.strip()]
    return {"exit": result.returncode, "error": lines[-1] if lines else ""}


def expect_error(args, needle, input_text=None):
    failure = client(args, input_text=input_text, expect_ok=False)
    if needle not in failure["error"]:
        raise AssertionError(f"expected {needle!r}, got {failure['error']!r}")
    return failure


def require_snippets(label, text, snippets):
    rows = []
    for snippet in snippets:
        index = text.find(snippet)
        if index < 0:
            raise AssertionError(f"missing source evidence in {label}: {snippet}")
        rows.append({
            "snippet": snippet,
            "line": text.count("\n", 0, index) + 1,
        })
    return rows


def rewrite_manifest(package, mutate, sync_receipt=False):
    manifest_path = package / "manifest.json"
    signature_path = package / "manifest.sig"
    receipt_path = package / "receipt.json"
    original_manifest = manifest_path.read_bytes()
    original_signature = signature_path.read_bytes()
    original_receipt = receipt_path.read_bytes() if receipt_path.exists() else None
    document = json.loads(original_manifest)
    mutate(document)
    manifest_bytes = (json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    manifest_path.write_bytes(manifest_bytes)
    common.sign_manifest(manifest_path, signature_path, KEY, policy)
    if sync_receipt and original_receipt is not None:
        receipt = json.loads(original_receipt)
        receipt["manifest_sha256"] = common.sha256_bytes(manifest_bytes)
        receipt["signature_sha256"] = common.sha256_file(signature_path)
        receipt["dependencies"] = document.get("dependencies", [])
        receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    return original_manifest, original_signature, original_receipt


def restore_manifest(package, original):
    manifest_path = package / "manifest.json"
    signature_path = package / "manifest.sig"
    receipt_path = package / "receipt.json"
    original_manifest, original_signature, original_receipt = original
    manifest_path.write_bytes(original_manifest)
    signature_path.write_bytes(original_signature)
    if original_receipt is None:
        if receipt_path.exists():
            receipt_path.unlink()
    else:
        receipt_path.write_bytes(original_receipt)


def plan_args(package, status_path=STATUS_PATH, app_info_path=APP_INFO_PATH, companion_build=True, companion_binary=True):
    args = [
        "plan", package, "--status", status_path, "--app-info", app_info_path,
        "--policy", common.POLICY_PATH,
    ]
    if companion_build:
        args.extend(["--companion-build", companion_build if isinstance(companion_build, str) else COMPANION_BUILD])
    if companion_binary:
        args.extend(["--companion-binary", companion_binary if isinstance(companion_binary, str) else COMPANION_BINARY])
    return args


policy = common.load_policy()
gfx_manifest_path = ROOT / ".local/images/gfx-budget03/gfx-budget03.manifest.json"
gfx_report_path = ROOT / ".local/images/gfx-budget03/report.json"
gfx_service_build_path = ROOT / ".local/images/gfx-budget03/service/build.json"
gfx_daemon_path = ROOT / ".local/images/gfx-budget03/service/adrenoprobed"
gfx_manifest = json.loads(gfx_manifest_path.read_text())
gfx_service_build = json.loads(gfx_service_build_path.read_text())
app_build = json.loads(COMPANION_BUILD.read_text())
status_document = json.loads(STATUS_PATH.read_text())
app_info_document = json.loads(APP_INFO_PATH.read_text())

image_checks = {
    "manifest_sha256": common.sha256_file(gfx_manifest_path),
    "report_sha256": common.sha256_file(gfx_report_path),
    "service_binary_sha256": common.sha256_file(gfx_daemon_path),
    "app_binary_sha256": common.sha256_file(ROOT / ".local/scene-app/ElishPerformance.app/ElishPerformance"),
    "app_cdhash": common.codesign_details(ROOT / ".local/scene-app/ElishPerformance.app", True)["cdhash"],
    "service_sha256": common.sha256_file(COMPANION_BINARY),
    "service_cdhash": common.codesign_details(COMPANION_BINARY, False)["cdhash"],
    "amfi_allow_any_signature": "amfi_allow_any_signature=1" in gfx_manifest["args"],
    "app_in_payload": "apps/ElishPerformance.app/ElishPerformance" in gfx_manifest["monitor"]["added"],
    "hotupdate_in_daemon": b"hotupdate-status hotupdate-begin hotupdate-prepare hotupdate-activate hotupdate-commit hotupdate-rollback hotupdate-clean" in gfx_daemon_path.read_bytes(),
    "amfi_field_in_daemon": b"existing_amfi_allow_any_signature" in gfx_daemon_path.read_bytes(),
}
assert image_checks["manifest_sha256"] == "cf1819a33256e7e04da56dad0ea443251fcd26943522c9d67934155d04bcba04"
assert image_checks["report_sha256"] == "e611ff14a1fdf37efe0850c0096ee62376099ed3ac0edd5401caca6f37485114"
assert image_checks["service_binary_sha256"] == gfx_manifest["inputs"][".local/images/gfx-budget03/service/adrenoprobed"]
assert image_checks["service_binary_sha256"] == gfx_service_build["sha256"]
assert gfx_service_build["inputs"]["tools/adrenoprobed/ElishHotUpdate.inc"] == common.sha256_file(ROOT / "tools/adrenoprobed/ElishHotUpdate.inc")
assert gfx_service_build["inputs"]["tools/adrenoprobed/hotupdate-policy.json"] == common.sha256_file(ROOT / "tools/adrenoprobed/hotupdate-policy.json")
assert image_checks["app_binary_sha256"] == gfx_manifest["monitor"]["sha256"]["ElishPerformance.app/ElishPerformance"]
assert image_checks["app_binary_sha256"] == app_build["sha256"]["ElishPerformance.app/ElishPerformance"]
assert image_checks["app_cdhash"] == gfx_manifest["monitor"]["app_cdhash"]
assert image_checks["app_cdhash"] == app_build["app_cdhash"]
assert image_checks["service_sha256"] == gfx_manifest["monitor"]["sha256"]["elish-performanced"]
assert image_checks["service_sha256"] == app_build["sha256"]["elish-performanced"]
assert image_checks["service_cdhash"] == app_build["daemon_cdhash"]
assert image_checks["amfi_allow_any_signature"]
assert image_checks["app_in_payload"]
assert image_checks["hotupdate_in_daemon"]
assert image_checks["amfi_field_in_daemon"]

preflight_manifest = json.loads((ROOT / ".local/images/gfx-budget03/queue16-reports/preflight.json").read_text())
assert preflight_manifest["image"]["manifest_sha256"] == image_checks["manifest_sha256"]
queue_evidence = {}
for queue in ("queue15-textures", "queue16-reports", "queue17-textures"):
    request_path = ROOT / ".local/gfx-hil" / queue / "requests.jsonl"
    text = request_path.read_text()
    count = sum(1 for line in text.splitlines() if line.strip())
    hotupdate_count = text.count('"hotupdate-')
    assert hotupdate_count == 0
    queue_evidence[queue] = {"requests": count, "hotupdate_commands": hotupdate_count}

hotupdate_text = (ROOT / "tools/adrenoprobed/ElishHotUpdate.inc").read_text()
daemon_text = (ROOT / "scripts/elish-performance-app/Daemon.mm").read_text()
bootstrap_text = (ROOT / "scripts/elish-performance-app/Bootstrap.mm").read_text()
build_text = (ROOT / "scripts/elish-performance-app/build.py").read_text()
source_review = {
    "hotupdate": require_snippets("ElishHotUpdate.inc", hotupdate_text, [
        "constexpr uint64_t kPendingCommitSeconds = 45;",
        "Result checkDependencies(NSString *component, NSDictionary *manifest, NSDictionary *state)",
        'rollbackPendingRecord(component, journal, @"activation health failed", true, false)',
        'rollbackPendingRecord(component, journal, @"commit timeout", true, true)',
        "void expirePending(NSString *component, NSString *transaction)",
        "Result rollback(NSString *component)",
        "void recover()",
        'if (![state isEqual:@"activating"] && ![state isEqual:@"pending_commit"]) continue;',
        'updated[@"state"] = @"rollback_failed";',
        'const std::string prefix = "/private/var/containers/Bundle/Application/";',
        'const std::string suffix = "/ElishPerformance.app";',
    ]),
    "service_runtime": require_snippets("Daemon.mm", daemon_text, [
        'static constexpr char bundled[] = "/private/var/ngpu/apps/ElishPerformance.app/ElishPerformance";',
        "static constexpr uint8_t expected[] = {EP_IMAGE_HASH};",
        "const unsigned char expected[] = {EP_APP_HASH};",
        "int a = openBinary(installed.fileSystemRepresentation), b = openBinary(bundled);",
        "return images(pid,application) ? 0 : 9;",
    ]),
    "service_bootstrap": require_snippets("Bootstrap.mm", bootstrap_text, [
        'static NSString *const source = @"/private/var/ngpu/apps/ElishPerformance.app";',
        "if (memcmp(pinned,digest,sizeof(digest))) return EAUTH;",
        "if (same) return 0;",
        "renamex_np(path,destination.fileSystemRepresentation,exists ? RENAME_SWAP : RENAME_EXCL)",
    ]),
    "service_build": require_snippets("build.py", build_text, [
        "pin = ','.join(str(b) for b in bytes.fromhex(app_hash))",
        "image_pin = ','.join(str(b) for b in hashlib.sha256((app / name).read_bytes()).digest())",
        "'-DEP_APP_HASH=' + pin",
        "'-DEP_IMAGE_HASH=' + image_pin",
    ]),
}

def recovery_document(overrides):
    document = json.loads(json.dumps(status_document))
    document["components"]["elish-performance-app"].update(overrides)
    return document


def recovery_plan(document, expected_transaction=None):
    args = ["recovery", "--status", "-", "--component", "elish-performance-app"]
    if expected_transaction:
        args.extend(["--expected-transaction", expected_transaction])
    return client(args, input_text=json.dumps(document))


recovery_matrix = {
    "actual_unmanaged_healthy": recovery_plan(status_document),
    "pending_commit_matching": recovery_plan(recovery_document({
        "managed": True, "state_match": True, "version": "1.0", "journal_state": "pending_commit",
        "journal_transaction": "hu-recovery-probe",
    })),
    "pending_commit_mismatch": recovery_plan(recovery_document({
        "managed": True, "state_match": False, "journal_state": "pending_commit",
        "journal_transaction": "hu-recovery-probe",
    })),
    "activating": recovery_plan(recovery_document({
        "managed": True, "state_match": False, "journal_state": "activating",
        "journal_transaction": "hu-recovery-probe",
    })),
    "rollback_failed": recovery_plan(recovery_document({
        "managed": True, "state_match": False, "journal_state": "rollback_failed",
        "journal_transaction": "hu-recovery-probe",
    })),
    "healthy_with_last_good": recovery_plan(recovery_document({
        "managed": True, "state_match": True, "version": "1.0",
        "last_good_version": "0.9", "last_good_identity_sha256": "1" * 64,
    })),
}
assert recovery_matrix["actual_unmanaged_healthy"]["state"] == "healthy"
assert recovery_matrix["actual_unmanaged_healthy"]["actions"] == []
assert recovery_matrix["pending_commit_matching"]["state"] == "complete_commit"
assert recovery_matrix["pending_commit_matching"]["actions"][0]["argv"] == [
    "hotupdate-commit", "elish-performance-app", "hu-recovery-probe"]
assert recovery_matrix["pending_commit_mismatch"]["state"] == "wait_automatic_rollback"
assert recovery_matrix["pending_commit_mismatch"]["observe_seconds"] == 45
assert recovery_matrix["activating"]["state"] == "wait_automatic_rollback"
assert recovery_matrix["activating"]["observe_seconds"] == 0
assert recovery_matrix["rollback_failed"]["state"] == "manual_intervention_required"
assert recovery_matrix["rollback_failed"]["actions"] == []
assert recovery_matrix["healthy_with_last_good"]["actions"][0]["argv"] == [
    "hotupdate-rollback", "elish-performance-app"]
transaction_mismatch = expect_error(
    ["recovery", "--status", "-", "--component", "elish-performance-app",
     "--expected-transaction", "hu-wrong"],
    "active journal transaction mismatch",
    input_text=json.dumps(recovery_document({
        "managed": True, "state_match": False, "journal_state": "pending_commit",
        "journal_transaction": "hu-recovery-probe",
    })))

WORK_ROOT.mkdir(parents=True, exist_ok=True)
run_root = Path(tempfile.mkdtemp(prefix="verify-", dir=WORK_ROOT))
report = {}
try:
    package = run_root / "pkg-performance"
    receipt = client([
        "pack", "--component", "elish-performance-app",
        "--artifact", ROOT / ".local/scene-app/ElishPerformance.app",
        "--version", "1.0", "--build", "1",
        "--transaction", "hu-gfx-budget03-probe",
        "--output-package", package,
        "--output", SPRINT / "package-receipt.json",
    ])
    verified = client(["verify", package, "--output", SPRINT / "package-verification.json"])
    assert all(verified["checks"][name] == "PASS" for name in verified["checks"])
    assert verified["identity_sha256"] == "e302e6bda0ec77367102c9dba8f3922b132a3169513582687fb9dc0a2ac535bd"
    assert verified["code_objects"][0]["cdhash"] == "d85ec710a1b53c7ba777bd77ef6dd21a392d8679"
    assert verified["file_hashes"]["ElishPerformance.app/ElishPerformance"] == "c4ca57ca5b9e60a871a72ab30d11ab381961154cabb686bc8b1cd73f4f9969db"
    assert verified["receipt"] == "PASS"
    current_plan = client(plan_args(package) + ["--output", SPRINT / "plan-current-package.json"])
    assert current_plan["action"] == "noop"
    assert current_plan["state"] == "already-installed"
    assert current_plan["companion_binding"]["result"] == "PASS"
    assert current_plan["companion_binding"]["service_binary_verified"] is True
    assert current_plan["dependencies_checked"][0]["component"] == "elish-performanced"
    assert current_plan["trust"]["existing_amfi_allow_any_signature"] == "enabled"
    assert current_plan["trust"]["boot_arguments_modified"] is False

    raw_signature = (package / "manifest.sig").read_bytes()
    (package / "manifest.sig").write_bytes(raw_signature[:-1] + bytes([raw_signature[-1] ^ 1]))
    signature_rejection = expect_error(["verify", package], "manifest signature rejected")
    (package / "manifest.sig").write_bytes(raw_signature)

    saved = rewrite_manifest(package, lambda doc: doc["archive"].__setitem__("sha256", "0" * 64))
    archive_rejection = expect_error(["verify", package], "archive digest mismatch")
    restore_manifest(package, saved)

    def corrupt_file_hash(doc):
        row = next(item for item in doc["files"] if item["path"].endswith("/ElishPerformance"))
        row["sha256"] = "0" * 64

    saved = rewrite_manifest(package, corrupt_file_hash)
    file_hash_rejection = expect_error(["verify", package], "archive member digest mismatch")
    restore_manifest(package, saved)

    saved = rewrite_manifest(package, lambda doc: doc.__setitem__("version", "1.1"))
    version_rejection = expect_error(["verify", package], "application version must match Info.plist")
    restore_manifest(package, saved)

    missing_companion_build = expect_error(plan_args(package, companion_build=False), "companion build record required")

    bad_path = json.loads(json.dumps(app_info_document))
    bad_path["path"] = "/private/var/mobile/Containers/Data/Application/AB72BC81-7821-41F1-95F4-7042A7343044/ElishPerformance.app"
    path_rejection = expect_error(
        plan_args(package, app_info_path="-"), "application outside normal bundle container",
        input_text=json.dumps(bad_path))

    traversal_path = json.loads(json.dumps(app_info_document))
    traversal_path["path"] = "/private/var/containers/Bundle/Application/AB72BC81-7821-41F1-95F4-7042A7343044/../ElishPerformance.app"
    traversal_rejection = expect_error(
        plan_args(package, app_info_path="-"), "invalid application container path",
        input_text=json.dumps(traversal_path))

    missing_dependency_status = json.loads(json.dumps(status_document))
    missing_dependency_status["components"]["elish-performanced"]["installed"] = False
    dependency_presence_rejection = expect_error(
        plan_args(package, status_path="-"), "required component unavailable: elish-performanced",
        input_text=json.dumps(missing_dependency_status))

    saved = rewrite_manifest(package, lambda doc: doc.__setitem__(
        "dependencies", [{"component": "elish-performanced", "sha256": "0" * 64}]), sync_receipt=True)
    dependency_digest_rejection = expect_error(
        plan_args(package), "dependency digest mismatch: elish-performanced")
    restore_manifest(package, saved)

    saved = rewrite_manifest(package, lambda doc: doc.__setitem__(
        "dependencies", [{"component": "elish-performanced", "version": "9.0"}]), sync_receipt=True)
    dependency_version_rejection = expect_error(
        plan_args(package), "dependency version too low: elish-performanced")
    restore_manifest(package, saved)

    restored = client(["verify", package])
    assert all(restored["checks"][name] == "PASS" for name in restored["checks"])

    report.update({
        "package_receipt": receipt,
        "package_verification": verified,
        "current_package_plan": current_plan,
        "negative": {
            "manifest_signature": signature_rejection,
            "archive_sha256": archive_rejection,
            "file_sha256": file_hash_rejection,
            "manifest_version": version_rejection,
            "missing_companion_build": missing_companion_build,
            "bad_application_path": path_rejection,
            "path_traversal": traversal_rejection,
            "missing_required_dependency": dependency_presence_rejection,
            "dependency_sha256": dependency_digest_rejection,
            "dependency_minimum_version": dependency_version_rejection,
        },
    })

    shutil.rmtree(package)
    other_package = run_root / "pkg-other-build"
    other_receipt = client([
        "pack", "--component", "elish-performance-app",
        "--artifact", ROOT / ".local/scene-textures-03/ElishPerformance.app",
        "--version", "1.0", "--build", "1",
        "--transaction", "hu-gfx-budget03-pin-probe",
        "--output-package", other_package,
        "--output", SPRINT / "package-receipt-other-build.json",
    ])
    other_verified = client(["verify", other_package])
    assert other_verified["identity_sha256"] == other_receipt["identity_sha256"]
    assert all(other_verified["checks"][name] == "PASS" for name in other_verified["checks"])
    pin_rejection = expect_error(plan_args(other_package), "companion service pins a different application CDHash")
    other_companion_build = ROOT / ".local/scene-textures-03/build.json"
    other_companion_binary = ROOT / ".local/scene-textures-03/elish-performanced"
    service_identity_rejection = expect_error(
        plan_args(other_package, companion_build=str(other_companion_build), companion_binary=str(other_companion_binary)),
        "companion binary identity does not match status")
    shutil.rmtree(other_package)
    report.update({
        "other_build_package": other_receipt,
        "other_build_verification": other_verified,
        "negative_other_build": {
            "companion_app_pin_mismatch": pin_rejection,
            "companion_service_identity_mismatch": service_identity_rejection,
        },
    })
finally:
    shutil.rmtree(run_root)

conclusion = {
    "generic_live_application_protocol_in_gfx_budget03": True,
    "standalone_performance_app_hotupdate_feasible": False,
    "support_verdict": "BLOCKED_BY_COMPANION_HASH_PINS",
    "live_device_update_executed": False,
    "reason": "gfx-budget03 includes the generic hotupdate daemon and an elish-performance-app policy, but elish-performanced pins the app CDHash and binary SHA-256 at build time, checks both installed and bundled source binaries for XPC authorization, and its startup bootstrap replays the bundled source app. Replacing only the installed app bundle can launch a process that cannot authenticate to the collector and can be replaced again on service restart. The client requires companion build/binary evidence and rejects a package with a different app pin.",
    "failure_recovery": {
        "activation_health_failure": "restore backup and restart old app",
        "commit_timeout_seconds": 45,
        "pending_commit_recovery": "hotupdate-commit if state matches; otherwise timeout watchdog or daemon startup recovery restores backup",
        "manual_rollback": "hotupdate-rollback swaps verified last_good after confirming both identities, restarts the app, and swaps back if restart fails",
        "rollback_failed": "manual intervention; client reports manual_intervention_required and does not overwrite",
        "health_check_gap": "daemon health check only confirms the new app PID remains alive; it does not verify XPC authorization against elish-performanced",
    },
}

verification = {
    "format": "elish-hotupdate-verification-evidence/1",
    "result": "PASS",
    "conclusion": conclusion,
    "gfx_budget03_evidence": {
        "image_manifest": ".local/images/gfx-budget03/gfx-budget03.manifest.json",
        "image_checks": image_checks,
        "queues": queue_evidence,
        "service_build_inputs": gfx_service_build["inputs"],
    },
    "source_review": source_review,
    "recovery_state_matrix": {
        "plans": recovery_matrix,
        "expected_transaction_mismatch": transaction_mismatch,
    },
    "client_checks": report,
}
(SPRINT / "verification.json").write_text(json.dumps(verification, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
print(json.dumps({
    "result": "PASS",
    "support_verdict": conclusion["support_verdict"],
    "negative_checks": len(report["negative"]) + len(report["negative_other_build"]),
    "evidence": str(SPRINT / "verification.json"),
}, indent=2))
