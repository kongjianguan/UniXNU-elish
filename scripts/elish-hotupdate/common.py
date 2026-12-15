from contextlib import contextmanager
import base64
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = ROOT / "tools/adrenoprobed/hotupdate-policy.json"
DEFAULT_KEY = ROOT / ".local/elish-hotupdate/owner-key.pem"
WORK_ROOT = ROOT / ".local/hotupdate-work"
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")
SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
SAFE_HEX = re.compile(r"^[0-9a-f]+$")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def load_policy(path=POLICY_PATH):
    document = json.loads(Path(path).read_text())
    if document.get("format") != "elish-hotupdate-policy/1":
        raise ValueError("unsupported hot-update policy format")
    key = document.get("owner_key", {})
    public = base64.b64decode(key.get("public_key", ""), validate=True)
    if key.get("algorithm") != "ed25519" or len(public) != 32 or sha256_bytes(public) != key.get("key_id"):
        raise ValueError("invalid owner key policy")
    components = document.get("components", [])
    ids = [row.get("id") for row in components]
    if len(ids) != len(set(ids)) or any(not safe_name(value) for value in ids):
        raise ValueError("invalid component policy identities")
    for component in components:
        validate_component(component, components)
    return document


def component_policy(policy, identifier):
    for component in policy["components"]:
        if component["id"] == identifier:
            return component
    raise KeyError(identifier)


def safe_name(value):
    return isinstance(value, str) and bool(SAFE_NAME.fullmatch(value)) and value not in (".", "..")


def safe_relative_path(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 512 or value.startswith("/"):
        return False
    if any(ord(ch) < 0x21 or ord(ch) > 0x7e for ch in value):
        return False
    parts = value.split("/")
    return all(part and part not in (".", "..") for part in parts)


def _directory_component(component):
    return "/" in component["files"][0]["path"]


def validate_component(component, components=None):
    if not safe_name(component.get("id")) or not safe_name(component.get("artifact_root")):
        raise ValueError("invalid component name")
    files = component.get("files")
    if not isinstance(files, list) or not 1 <= len(files) <= 64:
        raise ValueError("invalid file inventory")
    paths = set()
    for row in files:
        if not isinstance(row, dict) or not safe_relative_path(row.get("path")) or row.get("path") in paths:
            raise ValueError("invalid policy file path")
        if type(row.get("mode")) is not int or row["mode"] < 0 or row["mode"] > 0o7777:
            raise ValueError("invalid policy file mode")
        paths.add(row["path"])
    objects = component.get("code_objects")
    if not isinstance(objects, list) or not objects:
        raise ValueError("invalid code object inventory")
    for row in objects:
        if not isinstance(row, dict) or row.get("path") not in paths:
            raise ValueError("code object outside inventory")
        if row.get("kind") not in ("file", "bundle") or not isinstance(row.get("identifier"), str) or not row["identifier"]:
            raise ValueError("invalid code object policy")
    if components is not None:
        identifiers = {item["id"] for item in components}
        if any(item not in identifiers for item in component.get("requires_installed", [])):
            raise ValueError("unknown required component")
    return True


def parse_version(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{1,9}(?:\.\d{1,9}){0,3}", value):
        raise ValueError("invalid version")
    return [int(part) for part in value.split(".")]


def next_version(value, step=1):
    parts = parse_version(value)
    parts.extend([0] * (4 - len(parts)))
    carry = step
    index = 3
    while carry:
        total = parts[index] + carry
        parts[index] = total % 1_000_000_000
        carry = total // 1_000_000_000
        index -= 1
        if index < 0 and carry:
            raise OverflowError("version exhausted")
    return ".".join(str(part) for part in parts)


def canonical_identity(code_objects):
    if not isinstance(code_objects, list) or not code_objects:
        raise ValueError("empty code object inventory")
    rows = []
    paths = set()
    for row in code_objects:
        if not isinstance(row, dict):
            raise ValueError("invalid code object")
        path = row.get("path")
        kind = row.get("kind")
        identifier = row.get("identifier")
        cdhash = row.get("cdhash")
        if not safe_relative_path(path) or path in paths:
            raise ValueError("duplicate code object path")
        paths.add(path)
        if kind not in ("file", "bundle") or not isinstance(identifier, str) or not 1 <= len(identifier) <= 128:
            raise ValueError("invalid code object identity")
        if any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in identifier):
            raise ValueError("invalid code object identifier")
        if not isinstance(cdhash, str) or not re.fullmatch(r"[0-9a-f]{40}", cdhash):
            raise ValueError("invalid code object CDHash")
        rows.append((path, kind, identifier, cdhash))
    rows.sort(key=lambda row: row[0])
    digest = hashlib.sha256()
    for row in rows:
        for field in row:
            digest.update(field.encode("utf-8"))
            digest.update(b"\0")
    return digest.hexdigest()


def key_public_raw(key_path):
    key_path = Path(key_path)
    if not key_path.is_file() or key_path.is_symlink():
        raise ValueError("owner private key missing")
    if stat.S_IMODE(key_path.stat().st_mode) & 0o077:
        raise ValueError("owner private key permissions must be 0600")
    output = subprocess.check_output(["openssl", "pkey", "-in", str(key_path), "-pubout", "-outform", "DER"])
    if len(output) != len(ED25519_SPKI_PREFIX) + 32 or not output.startswith(ED25519_SPKI_PREFIX):
        raise ValueError("owner key is not Ed25519")
    return output[-32:]


def verify_key_policy(key_path, policy):
    public = key_public_raw(key_path)
    expected = base64.b64decode(policy["owner_key"]["public_key"], validate=True)
    if public != expected or sha256_bytes(public) != policy["owner_key"]["key_id"]:
        raise ValueError("owner key does not match hot-update policy")
    return public


def sign_manifest(manifest_path, signature_path, key_path, policy):
    verify_key_policy(key_path, policy)
    manifest_path = Path(manifest_path)
    signature_path = Path(signature_path)
    subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", str(key_path), "-rawin",
                    "-in", str(manifest_path), "-out", str(signature_path)], check=True, capture_output=True)
    signature = signature_path.read_bytes()
    if len(signature) != 64:
        raise ValueError("unexpected Ed25519 signature length")
    verify_manifest_signature(manifest_path, signature_path, policy)


def verify_manifest_signature(manifest_path, signature_path, policy):
    public = base64.b64decode(policy["owner_key"]["public_key"], validate=True)
    if Path(signature_path).stat().st_size != 64:
        raise ValueError("manifest signature length")
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK_ROOT, prefix="sig-") as folder:
        key_file = Path(folder) / "public.der"
        key_file.write_bytes(ED25519_SPKI_PREFIX + public)
        result = subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(key_file), "-keyform", "DER",
             "-rawin", "-in", str(manifest_path), "-sigfile", str(signature_path)],
            capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError("manifest signature rejected")
    return True


def codesign_details(path, bundle):
    path = Path(path)
    command = ["codesign", "--verify", "--strict"]
    if bundle:
        command.append("--deep")
    command.extend(["--verbose=2", str(path)])
    checked = subprocess.run(command, capture_output=True, text=True)
    if checked.returncode != 0:
        raise ValueError(f"codesign verification failed for {path}: {(checked.stderr or checked.stdout).strip()}")
    signed = subprocess.run(["codesign", "-dvvv", str(path)], capture_output=True, text=True)
    if signed.returncode != 0:
        raise ValueError(f"codesign metadata failed for {path}")
    details = signed.stderr + signed.stdout
    identifier = re.search(r"^Identifier=(.+)$", details, re.MULTILINE)
    cdhash = re.search(r"^CDHash=([0-9a-f]{40})$", details, re.MULTILINE)
    if not identifier or not cdhash:
        raise ValueError(f"missing signing identity for {path}")
    return {"identifier": identifier.group(1).strip(), "cdhash": cdhash.group(1)}


def artifact_source_rows(component, artifact):
    artifact = Path(artifact).resolve()
    if artifact.is_symlink():
        raise ValueError("artifact root cannot be a symlink")
    directory = _directory_component(component)
    if directory != artifact.is_dir() or (not directory and not artifact.is_file()):
        raise ValueError("artifact type mismatch")
    root = component["artifact_root"]
    if artifact.name != root:
        raise ValueError(f"artifact must be named {root}")
    expected = {row["path"]: row for row in component["files"]}
    mapped = {}
    for policy_path, row in expected.items():
        if directory:
            prefix = root + "/"
            if not policy_path.startswith(prefix):
                raise ValueError("policy path outside artifact root")
            source = artifact / policy_path[len(prefix):]
        else:
            if policy_path != root:
                raise ValueError("single-file artifact path mismatch")
            source = artifact
        st = source.lstat()
        if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
            raise ValueError(f"artifact file missing or not regular: {policy_path}")
        if st.st_nlink != 1:
            raise ValueError(f"artifact file must have one link: {policy_path}")
        mapped[policy_path] = source
    if directory:
        actual = set()
        for base, folders, files in os.walk(artifact, followlinks=False):
            for name in folders + files:
                item = Path(base) / name
                if item.is_symlink():
                    raise ValueError(f"symlink inside artifact: {item.relative_to(artifact)}")
            for name in files:
                item = Path(base) / name
                st = item.lstat()
                if not stat.S_ISREG(st.st_mode):
                    raise ValueError(f"special file inside artifact: {item.relative_to(artifact)}")
                actual.add(f"{root}/{item.relative_to(artifact).as_posix()}")
        if actual != set(mapped):
            extra = sorted(actual - set(mapped))
            missing = sorted(set(mapped) - actual)
            raise ValueError(f"artifact inventory mismatch: extra={extra} missing={missing}")
    return mapped


@contextmanager
def disk_reservation(peak_mib):
    guard = ROOT / "scripts/elish_disk.py"
    with guard.open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run([sys.executable, "-B", str(guard), "--dry-run", "--peak-mib", str(peak_mib)],
                                capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        mac = data.get("quotas", {}).get("mac")
        if data.get("blocked_by") or not mac or not mac.get("allowed"):
            raise RuntimeError("disk reservation rejected")
        yield data


def transaction_name():
    return time.strftime("hu-%Y%m%d-%H%M%S-", time.gmtime()) + secrets.token_hex(4)


def validate_dependencies(dependencies):
    if dependencies is None:
        return []
    if not isinstance(dependencies, list):
        raise ValueError("dependencies must be a list")
    seen = set()
    result = []
    for row in dependencies:
        if not isinstance(row, dict):
            raise ValueError("invalid dependency row")
        name = row.get("component")
        if not safe_name(name) or name in seen:
            raise ValueError("invalid or duplicate dependency component")
        seen.add(name)
        item = {"component": name}
        if "version" in row:
            parse_version(row["version"])
            item["version"] = row["version"]
        if "sha256" in row:
            if not isinstance(row["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
                raise ValueError("invalid dependency digest")
            item["sha256"] = row["sha256"]
        if len(item) == 1:
            raise ValueError("empty dependency constraint")
        result.append(item)
    return result


def write_archive(payload_root, file_rows, archive_path):
    with Path(archive_path).open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as archive:
                for row in file_rows:
                    source = Path(payload_root) / row["path"]
                    info = tarfile.TarInfo(row["path"])
                    info.size = row["bytes"]
                    info.mode = row["mode"]
                    info.mtime = 0
                    info.uid = 0
                    info.gid = 0
                    info.uname = "root"
                    info.gname = "wheel"
                    info.type = tarfile.REGTYPE
                    with source.open("rb") as stream:
                        archive.addfile(info, stream)


def pack_package(component_name, artifact, version, output, key_path=DEFAULT_KEY,
                 transaction=None, build=None, dependencies=None, policy=None):
    policy = policy or load_policy()
    component = component_policy(policy, component_name)
    validate_component(component, policy["components"])
    verify_key_policy(key_path, policy)
    parse_version(version)
    dependencies = validate_dependencies(dependencies)
    if any(row["component"] == component_name for row in dependencies):
        raise ValueError("component cannot depend on itself")
    for row in dependencies:
        component_policy(policy, row["component"])
    transaction = transaction or transaction_name()
    if not safe_name(transaction):
        raise ValueError("invalid transaction name")
    output = Path(output).resolve()
    if output.exists():
        raise ValueError("package output already exists")
    if component["kind"] == "application":
        info = plistlib.loads((Path(artifact) / "Info.plist").read_bytes())
        if info.get("CFBundleIdentifier") != component["identifier"]:
            raise ValueError("application bundle identifier mismatch")
        if info.get("CFBundleShortVersionString") != version:
            raise ValueError("application version must match Info.plist")
        if build is None:
            build = info.get("CFBundleVersion")
        if build != info.get("CFBundleVersion"):
            raise ValueError("application build must match Info.plist")
    mapped = artifact_source_rows(component, artifact)
    total_bytes = sum(source.stat().st_size for source in mapped.values())
    peak_mib = max(64, (total_bytes * 2 + 1024 * 1024 - 1) // (1024 * 1024) + 48)
    with disk_reservation(peak_mib):
        output.mkdir(parents=True, mode=0o755)
        payload_root = output / ".payload"
        payload_root.mkdir(mode=0o755)
        try:
            file_rows = []
            for policy_row in component["files"]:
                policy_path = policy_row["path"]
                destination = payload_root / policy_path
                destination.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                shutil.copyfile(mapped[policy_path], destination)
                destination.chmod(policy_row["mode"])
                file_rows.append({
                    "path": policy_path,
                    "bytes": destination.stat().st_size,
                    "sha256": sha256_file(destination),
                    "mode": policy_row["mode"],
                })
            code_rows = []
            for object_policy in component["code_objects"]:
                path = payload_root / object_policy["path"]
                info = codesign_details(path, object_policy["kind"] == "bundle")
                if info["identifier"] != object_policy["identifier"]:
                    raise ValueError(f"code identifier mismatch for {object_policy['path']}")
                code_rows.append({
                    "path": object_policy["path"],
                    "kind": object_policy["kind"],
                    "identifier": object_policy["identifier"],
                    "cdhash": info["cdhash"],
                })
            identity = canonical_identity(code_rows)
            archive_path = output / "payload.tar.gz"
            write_archive(payload_root, file_rows, archive_path)
            archive_bytes = archive_path.stat().st_size
            archive_sha = sha256_file(archive_path)
            manifest = {
                "format": "elish-hotupdate/1",
                "component": component_name,
                "transaction": transaction,
                "key_id": policy["owner_key"]["key_id"],
                "version": version,
                "artifact_root": component["artifact_root"],
                "identity_sha256": identity,
                "files": file_rows,
                "code_objects": code_rows,
                "dependencies": dependencies,
                "archive": {
                    "file": "payload.tar.gz",
                    "bytes": archive_bytes,
                    "sha256": archive_sha,
                },
            }
            if build:
                manifest["build"] = build
            manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
            manifest_path = output / "manifest.json"
            signature_path = output / "manifest.sig"
            manifest_path.write_bytes(manifest_bytes)
            sign_manifest(manifest_path, signature_path, key_path, policy)
            receipt = {
                "format": "elish-hotupdate-package/1",
                "component": component_name,
                "transaction": transaction,
                "version": version,
                "identity_sha256": identity,
                "manifest_sha256": sha256_bytes(manifest_bytes),
                "signature_sha256": sha256_file(signature_path),
                "archive_sha256": archive_sha,
                "archive_bytes": archive_bytes,
                "files": len(file_rows),
                "code_objects": code_rows,
                "dependencies": dependencies,
            }
            (output / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
            return receipt
        finally:
            shutil.rmtree(payload_root, ignore_errors=True)


def _read_archive_members(archive_path, expected):
    seen = set()
    actual = {}
    with tarfile.open(archive_path, mode="r:gz") as archive:
        for member in archive:
            if not member.isreg() or not safe_relative_path(member.name) or member.name in seen:
                raise ValueError("archive contains an invalid or duplicate member")
            row = expected.get(member.name)
            if row is None or member.mode & 0o7777 != row["mode"] or member.size != row["bytes"]:
                raise ValueError(f"archive member metadata mismatch: {member.name}")
            seen.add(member.name)
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError("archive member missing data")
            digest = hashlib.sha256()
            total = 0
            for block in iter(lambda: stream.read(65536), b""):
                digest.update(block)
                total += len(block)
            if total != row["bytes"] or digest.hexdigest() != row["sha256"]:
                raise ValueError(f"archive member digest mismatch: {member.name}")
            actual[member.name] = digest.hexdigest()
    if seen != set(expected):
        raise ValueError("archive file inventory incomplete")
    return actual


def verify_package(package_dir, policy=None):
    policy = policy or load_policy()
    package_dir = Path(package_dir).resolve()
    manifest_path = package_dir / "manifest.json"
    signature_path = package_dir / "manifest.sig"
    archive_path = package_dir / "payload.tar.gz"
    for path in (manifest_path, signature_path, archive_path):
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
            raise ValueError(f"invalid package file: {path.name}")
    verify_manifest_signature(manifest_path, signature_path, policy)
    manifest_bytes = manifest_path.read_bytes()
    if len(manifest_bytes) > 1024 * 1024:
        raise ValueError("manifest too large")
    manifest = json.loads(manifest_bytes)
    if manifest.get("format") != "elish-hotupdate/1" or manifest.get("key_id") != policy["owner_key"]["key_id"]:
        raise ValueError("manifest format or owner mismatch")
    component_name = manifest.get("component")
    component = component_policy(policy, component_name)
    if manifest.get("artifact_root") != component["artifact_root"]:
        raise ValueError("artifact root mismatch")
    if not safe_name(manifest.get("transaction")):
        raise ValueError("invalid transaction")
    parse_version(manifest.get("version"))
    policy_files = {row["path"]: row for row in component["files"]}
    manifest_files = manifest.get("files")
    if not isinstance(manifest_files, list) or len(manifest_files) != len(policy_files):
        raise ValueError("manifest file inventory mismatch")
    expected_files = {}
    for row in manifest_files:
        if not isinstance(row, dict) or row.get("path") not in policy_files or row["path"] in expected_files:
            raise ValueError("manifest path mismatch")
        policy_row = policy_files[row["path"]]
        if row.get("mode") != policy_row["mode"] or type(row.get("bytes")) is not int or row["bytes"] < 0:
            raise ValueError("manifest file metadata mismatch")
        if not isinstance(row.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
            raise ValueError("manifest file digest invalid")
        expected_files[row["path"]] = row
    code_objects = manifest.get("code_objects")
    if canonical_identity(code_objects) != manifest.get("identity_sha256"):
        raise ValueError("manifest identity mismatch")
    if len(code_objects) != len(component["code_objects"]):
        raise ValueError("manifest code object inventory mismatch")
    for row, expected in zip(code_objects, component["code_objects"]):
        if row.get("path") != expected["path"] or row.get("kind") != expected["kind"] or row.get("identifier") != expected["identifier"]:
            raise ValueError("manifest code object binding mismatch")
    validate_dependencies(manifest.get("dependencies", []))
    if any(row["component"] == component_name for row in manifest.get("dependencies", [])):
        raise ValueError("component cannot depend on itself")
    archive = manifest.get("archive", {})
    if archive.get("file") != "payload.tar.gz" or archive.get("bytes") != archive_path.stat().st_size:
        raise ValueError("archive metadata mismatch")
    if archive.get("sha256") != sha256_file(archive_path):
        raise ValueError("archive digest mismatch")
    _read_archive_members(archive_path, expected_files)
    total_bytes = sum(row["bytes"] for row in manifest_files)
    peak_mib = max(64, (total_bytes * 2 + 1024 * 1024 - 1) // (1024 * 1024) + 48)
    with disk_reservation(peak_mib):
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=WORK_ROOT, prefix="verify-") as folder:
            root = Path(folder)
            with tarfile.open(archive_path, mode="r:gz") as tar:
                for member in tar:
                    destination = root / member.name
                    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                    source = tar.extractfile(member)
                    if source is None:
                        raise ValueError("archive member unreadable")
                    with destination.open("wb") as output:
                        shutil.copyfileobj(source, output)
                    destination.chmod(expected_files[member.name]["mode"])
            for row in code_objects:
                info = codesign_details(root / row["path"], row["kind"] == "bundle")
                if info["identifier"] != row["identifier"] or info["cdhash"] != row["cdhash"]:
                    raise ValueError(f"code signature mismatch for {row['path']}")
            if component["kind"] == "application":
                info = plistlib.loads((root / "ElishPerformance.app/Info.plist").read_bytes())
                if (info.get("CFBundleIdentifier") != component["identifier"] or
                        info.get("CFBundleShortVersionString") != manifest["version"] or
                        (manifest.get("build") and info.get("CFBundleVersion") != manifest["build"])):
                    raise ValueError("application metadata mismatch")
    return {
        "format": "elish-hotupdate-verification/1",
        "component": component_name,
        "transaction": manifest["transaction"],
        "version": manifest["version"],
        "identity_sha256": manifest["identity_sha256"],
        "manifest_sha256": sha256_bytes(manifest_bytes),
        "signature_sha256": sha256_file(signature_path),
        "archive_sha256": archive["sha256"],
        "archive_bytes": archive["bytes"],
        "files": len(manifest_files),
        "code_objects": code_objects,
        "dependencies": manifest.get("dependencies", []),
        "signature": "PASS",
        "archive": "PASS",
        "codesign": "PASS",
    }
