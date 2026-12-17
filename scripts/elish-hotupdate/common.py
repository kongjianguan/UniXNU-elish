from contextlib import contextmanager
import base64
import fcntl
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import plistlib
import posixpath
import re
import runpy
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = ROOT / "tools/adrenoprobed/hotupdate-policy.json"
DEFAULT_KEY = ROOT / ".local/elish-hotupdate/owner-key.pem"
WORK_ROOT = ROOT / ".local/elish-hotupdate/work"
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")
SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
SAFE_HEX = re.compile(r"^[0-9a-f]+$")
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
MAX_FILES = 64
PENDING_COMMIT_SECONDS = 45
LIVE_APP_PREFIX = "/private/var/containers/Bundle/Application/"
ACTIVE_JOURNAL_STATES = frozenset({"activating", "pending_commit", "self_switching", "self_pending", "rollback_failed"})
REQUIRED_COMMANDS = (
    "hotupdate-status", "hotupdate-begin", "hotupdate-prepare", "hotupdate-activate",
    "hotupdate-commit", "hotupdate-rollback", "hotupdate-clean",
)
COMPANIONS = {
    "elish-performance-app": "elish-performanced",
}


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def reload_scope_for(component):
    if component["kind"] == "application" and component["target"] == "live_application":
        return "application"
    if component["kind"] in ("service", "self"):
        return "daemon"
    return "component"


def restart_modes_for(component):
    if component["kind"] == "application" and component["target"] == "live_application":
        return ["app"]
    if component["kind"] == "service":
        return ["service"]
    if component["kind"] == "self":
        return ["self"]
    return ["none"]


def _normalize_policy(document):
    if not isinstance(document, dict) or document.get("format") != "elish-hotupdate-policy/1":
        raise ValueError("unsupported hot-update policy format")
    normalized = dict(document)
    components = []
    for row in document.get("components", []):
        if not isinstance(row, dict):
            components.append(row)
            continue
        component = dict(row)
        if component.get("kind") in ("application", "service", "dylib", "bundle", "self") and isinstance(component.get("target"), str):
            component.setdefault("restart_modes", restart_modes_for(component))
            component.setdefault("reload_scope", reload_scope_for(component))
        components.append(component)
    normalized["components"] = components
    return normalized


def load_policy(path=POLICY_PATH):
    document = _normalize_policy(json.loads(Path(path).read_text()))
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
    if component.get("kind") not in ("application", "service", "dylib", "bundle", "self"):
        raise ValueError("invalid component kind")
    identifier = component.get("identifier")
    if not isinstance(identifier, str) or not 1 <= len(identifier) <= 128 or any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in identifier):
        raise ValueError("invalid component identifier")
    target = component.get("target")
    if not isinstance(target, str) or not target or (target != "live_application" and not target.startswith("/")):
        raise ValueError("invalid component target")
    files = component.get("files")
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        raise ValueError("invalid file inventory")
    directory = _directory_component(component)
    root = component["artifact_root"]
    paths = set()
    for row in files:
        if not isinstance(row, dict) or not safe_relative_path(row.get("path")) or row.get("path") in paths:
            raise ValueError("invalid policy file path")
        if not directory and (len(files) != 1 or row["path"] != root):
            raise ValueError("single-file policy path mismatch")
        if directory and not row["path"].startswith(root + "/"):
            raise ValueError("policy path outside artifact root")
        if type(row.get("mode")) is not int or row["mode"] < 0 or row["mode"] > 0o7777:
            raise ValueError("invalid policy file mode")
        paths.add(row["path"])
    objects = component.get("code_objects")
    if not isinstance(objects, list) or not objects:
        raise ValueError("invalid code object inventory")
    object_paths = set()
    for row in objects:
        if not isinstance(row, dict):
            raise ValueError("invalid code object policy")
        kind = row.get("kind")
        path = row.get("path")
        if not safe_relative_path(path) or path in object_paths:
            raise ValueError("duplicate or invalid code object path")
        object_paths.add(path)
        if kind == "file":
            if path not in paths:
                raise ValueError("code object outside inventory")
        elif kind == "bundle":
            if path != root and not path.startswith(root + "/"):
                raise ValueError("code object outside artifact root")
        else:
            raise ValueError("invalid code object policy")
        if not isinstance(row.get("identifier"), str) or not row["identifier"]:
            raise ValueError("invalid code object policy")
    requires = component.get("requires_installed", [])
    if not isinstance(requires, list) or any(not safe_name(item) for item in requires) or len(requires) != len(set(requires)):
        raise ValueError("invalid required component inventory")
    modes = component.get("restart_modes")
    if modes is not None and (not isinstance(modes, list) or not modes or any(not isinstance(item, str) or not item for item in modes)):
        raise ValueError("invalid restart modes")
    if "reload_scope" in component and (not isinstance(component["reload_scope"], str) or not component["reload_scope"]):
        raise ValueError("invalid reload scope")
    if target == "live_application" and component.get("kind") != "application":
        raise ValueError("live application target requires application kind")
    if component.get("kind") == "application" and target != "live_application":
        raise ValueError("application components require live_application target")
    if components is not None:
        identifiers = {item["id"] for item in components}
        if any(item not in identifiers for item in requires):
            raise ValueError("unknown required component")
    return True


def parse_version(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{1,9}(?:\.\d{1,9}){0,3}", value):
        raise ValueError("invalid version")
    return [int(part) for part in value.split(".")]


def compare_versions(left, right):
    a = parse_version(left)
    b = parse_version(right)
    for index in range(max(len(a), len(b))):
        x = a[index] if index < len(a) else 0
        y = b[index] if index < len(b) else 0
        if x != y:
            return -1 if x < y else 1
    return 0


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


def verify_signature_bytes(manifest_bytes, signature_bytes, policy):
    public = base64.b64decode(policy["owner_key"]["public_key"], validate=True)
    if len(public) != 32 or sha256_bytes(public) != policy["owner_key"]["key_id"]:
        raise ValueError("invalid owner key policy")
    if len(signature_bytes) != 64:
        raise ValueError("manifest signature length")
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK_ROOT, prefix="sig-") as folder:
        root = Path(folder)
        key_file = root / "public.der"
        manifest_file = root / "manifest.json"
        signature_file = root / "manifest.sig"
        key_file.write_bytes(ED25519_SPKI_PREFIX + public)
        manifest_file.write_bytes(manifest_bytes)
        signature_file.write_bytes(signature_bytes)
        result = subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(key_file), "-keyform", "DER",
             "-rawin", "-in", str(manifest_file), "-sigfile", str(signature_file)],
            capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError("manifest signature rejected")
    return True


def verify_manifest_signature(manifest_path, signature_path, policy):
    manifest_path = Path(manifest_path)
    signature_path = Path(signature_path)
    for path, maximum in ((manifest_path, MAX_MANIFEST_BYTES), (signature_path, 64)):
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or st.st_size > maximum:
            raise ValueError(f"invalid signature input: {path.name}")
    return verify_signature_bytes(manifest_path.read_bytes(), signature_path.read_bytes(), policy)


def codesign_details(path, bundle):
    path = Path(path)
    if os.environ.get('WSL_DISTRO_NAME'):
        verifier = runpy.run_path(str(ROOT / 'scripts/wsl/macho_sign.py'))
        if bundle:
            if path.name != 'NativeAdrenoMetal.bundle':
                raise ValueError('Unsupported WSL bundle')
            return verifier['verify_metal'](path.absolute())[0]
        if path.name == 'libvulkan_freedreno.dylib' and path.parent.name == 'NativeAdrenoMetal.bundle':
            return verifier['verify_metal'](path.absolute().parent)[1]
        return verifier['signature'](path.read_bytes())[0]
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


def application_bundle_info(component, bundle, version, build, require_manifest_build=True):
    bundle = Path(bundle)
    if bundle.is_symlink() or not bundle.is_dir():
        raise ValueError("application bundle missing")
    info_path = bundle / "Info.plist"
    st = info_path.lstat()
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
        raise ValueError("application Info.plist missing")
    if st.st_size > 4 * 1024 * 1024:
        raise ValueError("application Info.plist too large")
    info = plistlib.loads(info_path.read_bytes())
    if not isinstance(info, dict):
        raise ValueError("application Info.plist invalid")
    if info.get("CFBundleIdentifier") != component["identifier"]:
        raise ValueError("application bundle identifier mismatch")
    if info.get("CFBundleShortVersionString") != version:
        raise ValueError("application version must match Info.plist")
    info_build = info.get("CFBundleVersion")
    if not isinstance(info_build, str) or not info_build or len(info_build) > 128 or any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in info_build):
        raise ValueError("application CFBundleVersion missing")
    if require_manifest_build and (not isinstance(build, str) or not build):
        raise ValueError("application manifest build missing")
    if build is not None and build != info_build:
        raise ValueError("application build must match Info.plist")
    executable = info.get("CFBundleExecutable")
    if not isinstance(executable, str) or "/" in executable or not safe_relative_path(executable):
        raise ValueError("application executable invalid")
    policy_path = component["artifact_root"] + "/" + executable
    policy_row = next((row for row in component["files"] if row["path"] == policy_path), None)
    if policy_row is None or not (policy_row["mode"] & 0o111):
        raise ValueError("application executable outside signed inventory")
    return {
        "identifier": component["identifier"],
        "version": version,
        "build": info_build,
        "executable": executable,
        "executable_path": policy_path,
    }


def validate_live_application_info(component, info):
    if component.get("target") != "live_application":
        return None
    if not isinstance(info, dict) or info.get("identifier") != component["identifier"]:
        raise ValueError("application metadata identity mismatch")
    path = info.get("path")
    if not isinstance(path, str) or posixpath.normpath(path) != path:
        raise ValueError("invalid application container path")
    prefix = LIVE_APP_PREFIX
    suffix = "/" + component["artifact_root"]
    if not path.startswith(prefix) or not path.endswith(suffix):
        raise ValueError("application outside normal bundle container")
    middle = path[len(prefix):len(path) - len(suffix)]
    if len(middle)!=36 or str(uuid.UUID(middle))!=middle.lower():
        raise ValueError("invalid application container identifier")
    executable = info.get("executable")
    if executable!=component["artifact_root"].removesuffix(".app"):
        raise ValueError("invalid installed application executable")
    parse_version(info.get("version"))
    return {"path": path, "executable": executable, "version": info["version"]}


def artifact_source_rows(component, artifact):
    artifact = Path(artifact)
    if artifact.is_symlink():
        raise ValueError("artifact root cannot be a symlink")
    artifact = artifact.resolve()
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


_reservation = threading.local()


@contextmanager
def _disk_lock(guard):
    if getattr(_reservation, "pid", None) == os.getpid():
        yield
        return
    with guard.open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _reservation.pid = os.getpid()
        try:
            yield
        finally:
            del _reservation.pid


@contextmanager
def disk_reservation(peak_mib):
    guard = ROOT / "scripts/elish_disk.py"
    with _disk_lock(guard):
        result = subprocess.run([sys.executable, "-B", str(guard), "--dry-run", "--peak-mib", str(peak_mib)],
                                capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        mac = data.get("quotas", {}).get("mac")
        if data.get("blocked_by") or not mac or not mac.get("allowed"):
            raise RuntimeError("disk reservation rejected")
        yield data


def transaction_name():
    return time.strftime("hu-%Y%m%d-%H%M%S-", time.gmtime()) + secrets.token_hex(4)


def validate_dependencies(dependencies, policy=None, component_name=None):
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
        if policy is not None:
            if not any(component["id"] == name for component in policy["components"]):
                raise ValueError(f"unknown dependency component: {name}")
            if name == component_name:
                raise ValueError("component cannot depend on itself")
        result.append(item)
    return result


def factory_receipt(app,work,policy):
    component = component_policy(policy,"elish-performance-app")
    sources = artifact_source_rows(component,app)
    info = plistlib.loads(sources[app.name+"/Info.plist"].read_bytes())
    version,build = info["CFBundleShortVersionString"],info["CFBundleVersion"]
    parse_version(version)
    application_bundle_info(component,app,version,build)
    details = codesign_details(app,True)
    if details["identifier"]!=component["identifier"]:
        raise ValueError("factory application identifier mismatch")
    factory = dict(format="elish-factory/1",component=component["id"],artifact_root=app.name,
                   version=version,build=build,key_id=policy["owner_key"]["key_id"],
                   code_objects=[dict(component["code_objects"][0],cdhash=details["cdhash"])],
                   files=[dict(row,bytes=sources[row["path"]].stat().st_size,
                               sha256=sha256_file(sources[row["path"]])) for row in component["files"]])
    manifest,signature = work/"factory.json",work/"factory.sig"
    manifest.write_text(json.dumps(factory,sort_keys=True))
    sign_manifest(manifest,signature,DEFAULT_KEY,policy)
    return plistlib.dumps(dict(manifest=manifest.read_bytes(),signature=signature.read_bytes()),fmt=plistlib.FMT_BINARY)


def write_archive(payload_root, file_rows, archive_path, *, in_memory=False):
    with (io.BytesIO() if in_memory else Path(archive_path).open("xb")) as raw:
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
        if in_memory:
            if raw.tell()>sum(row["bytes"] for row in file_rows)+1048576:
                raise ValueError("archive exceeds reservation")
            shutil.rmtree(payload_root)
            with archive_path.open("xb") as target:
                target.write(raw.getbuffer())


def pack_package(component_name, artifact, version, output, key_path=DEFAULT_KEY,
                 transaction=None, build=None, dependencies=None, policy=None):
    policy = policy or load_policy()
    component = component_policy(policy, component_name)
    validate_component(component, policy["components"])
    verify_key_policy(key_path, policy)
    parse_version(version)
    dependencies = validate_dependencies(dependencies, policy, component_name)
    transaction = transaction or transaction_name()
    if not safe_name(transaction):
        raise ValueError("invalid transaction name")
    output = Path(output).resolve()
    if output.exists():
        raise ValueError("package output already exists")
    if component["kind"] == "application":
        raw_info = plistlib.loads((Path(artifact) / "Info.plist").read_bytes())
        if build is None:
            build = raw_info.get("CFBundleVersion")
        application_bundle_info(component, Path(artifact), version, build, require_manifest_build=True)
    elif build is not None and (not isinstance(build, str) or not build or len(build) > 128):
        raise ValueError("invalid manifest build")
    mapped = artifact_source_rows(component, artifact)
    total_bytes = sum(source.stat().st_size for source in mapped.values())
    if total_bytes > MAX_ARCHIVE_BYTES:
        raise ValueError("payload exceeds archive limit")
    monitor=component_name=="elish-performance-app"
    if monitor and any(path.stat().st_size>4*1048576 for path in mapped.values()):
        raise ValueError("application file exceeds collector limit")
    peak_mib = (total_bytes+1048575)//1048576+2 if monitor else (total_bytes*2+1048575)//1048576+8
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
                details = codesign_details(path, object_policy["kind"] == "bundle")
                if details["identifier"] != object_policy["identifier"]:
                    raise ValueError(f"code identifier mismatch for {object_policy['path']}")
                code_rows.append({
                    "path": object_policy["path"],
                    "kind": object_policy["kind"],
                    "identifier": object_policy["identifier"],
                    "cdhash": details["cdhash"],
                })
            identity = canonical_identity(code_rows)
            archive_path = output / "payload.tar.gz"
            write_archive(payload_root,file_rows,archive_path,in_memory=monitor)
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
            if build is not None:
                manifest["build"] = build
            manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
            if len(manifest_bytes)>(32768 if component_name=="elish-performance-app" else MAX_MANIFEST_BYTES):
                raise ValueError("package manifest exceeds limit")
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
                "target": component["target"],
            }
            if build is not None:
                receipt["build"] = build
            (output / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
            return receipt
        finally:
            if payload_root.exists():
                shutil.rmtree(payload_root)


def _extract_and_verify_archive(archive_path, destination, expected_files):
    seen = set()
    total = 0
    with tarfile.open(archive_path, mode="r:gz") as archive:
        for member in archive:
            if not member.isreg() or not safe_relative_path(member.name) or member.name in seen:
                raise ValueError("archive contains an invalid or duplicate member")
            row = expected_files.get(member.name)
            if row is None:
                raise ValueError(f"archive member outside inventory: {member.name}")
            if member.mode & 0o7777 != row["mode"] or member.size != row["bytes"]:
                raise ValueError(f"archive member metadata mismatch: {member.name}")
            if row["bytes"] > MAX_ARCHIVE_BYTES - total:
                raise ValueError("archive payload exceeds limit")
            total += row["bytes"]
            target = destination / member.name
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError(f"archive member missing data: {member.name}")
            digest = hashlib.sha256()
            written = 0
            with target.open("xb") as output:
                for block in iter(lambda: stream.read(65536), b""):
                    written += len(block)
                    if written > row["bytes"]:
                        raise ValueError(f"archive member exceeds declared size: {member.name}")
                    digest.update(block)
                    output.write(block)
            if written != row["bytes"] or digest.hexdigest() != row["sha256"]:
                raise ValueError(f"archive member digest mismatch: {member.name}")
            target.chmod(row["mode"])
            seen.add(member.name)
    if seen != set(expected_files):
        raise ValueError("archive file inventory incomplete")


def _verify_receipt(package_dir, expected):
    path = package_dir / "receipt.json"
    if not os.path.lexists(path):
        return "absent"
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or st.st_size > MAX_MANIFEST_BYTES:
        raise ValueError("invalid package receipt file")
    receipt = json.loads(path.read_bytes())
    if not isinstance(receipt, dict) or receipt.get("format") != "elish-hotupdate-package/1":
        raise ValueError("invalid package receipt format")
    for key in (
        "component", "transaction", "version", "identity_sha256", "manifest_sha256",
        "signature_sha256", "archive_sha256", "archive_bytes", "files",
    ):
        if receipt.get(key) != expected[key]:
            raise ValueError(f"package receipt mismatch: {key}")
    if receipt.get("code_objects") != expected["code_objects"] or receipt.get("dependencies", []) != expected["dependencies"]:
        raise ValueError("package receipt metadata mismatch")
    if expected["build"] is not None and receipt.get("build") not in (None, expected["build"]):
        raise ValueError("package receipt build mismatch")
    return "PASS"


def verify_package(package_dir, policy=None):
    policy = policy or load_policy()
    package_dir = Path(package_dir)
    if package_dir.is_symlink() or not package_dir.is_dir():
        raise ValueError("invalid package directory")
    package_dir = package_dir.resolve()
    manifest_path = package_dir / "manifest.json"
    signature_path = package_dir / "manifest.sig"
    archive_path = package_dir / "payload.tar.gz"
    for path in (manifest_path, signature_path, archive_path):
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
            raise ValueError(f"invalid package file: {path.name}")
    if manifest_path.stat().st_size > MAX_MANIFEST_BYTES or signature_path.stat().st_size != 64:
        raise ValueError("package metadata exceeds limit")
    if archive_path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("archive exceeds limit")
    manifest_bytes = manifest_path.read_bytes()
    signature_bytes = signature_path.read_bytes()
    verify_signature_bytes(manifest_bytes, signature_bytes, policy)
    manifest = json.loads(manifest_bytes)
    if not isinstance(manifest, dict) or manifest.get("format") != "elish-hotupdate/1" or manifest.get("key_id") != policy["owner_key"]["key_id"]:
        raise ValueError("manifest format or owner mismatch")
    component_name = manifest.get("component")
    if not any(row["id"] == component_name for row in policy["components"]):
        raise ValueError("unknown component")
    component = component_policy(policy, component_name)
    if component_name=="elish-performance-app" and len(manifest_bytes)>32768:
        raise ValueError("application manifest exceeds limit")
    if manifest.get("artifact_root") != component["artifact_root"]:
        raise ValueError("artifact root mismatch")
    if not safe_name(manifest.get("transaction")):
        raise ValueError("invalid transaction")
    version = manifest.get("version")
    parse_version(version)
    build = manifest.get("build")
    if "build" in manifest and (not isinstance(build, str) or not build or len(build) > 128 or any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in build)):
        raise ValueError("invalid manifest build")
    policy_files = {row["path"]: row for row in component["files"]}
    manifest_files = manifest.get("files")
    if not isinstance(manifest_files, list) or len(manifest_files) != len(policy_files) or len(manifest_files) > MAX_FILES:
        raise ValueError("manifest file inventory mismatch")
    expected_files = {}
    total_bytes = 0
    for row in manifest_files:
        if not isinstance(row, dict) or row.get("path") not in policy_files or row["path"] in expected_files:
            raise ValueError("manifest path mismatch")
        policy_row = policy_files[row["path"]]
        if type(row.get("mode")) is not int or row["mode"] != policy_row["mode"] or type(row.get("bytes")) is not int or row["bytes"] < 0:
            raise ValueError("manifest file metadata mismatch")
        if not isinstance(row.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
            raise ValueError("manifest file digest invalid")
        if component_name=="elish-performance-app" and row["bytes"]>4*1048576:
            raise ValueError("application file exceeds collector limit")
        if row["bytes"] > MAX_ARCHIVE_BYTES - total_bytes:
            raise ValueError("manifest payload exceeds limit")
        total_bytes += row["bytes"]
        expected_files[row["path"]] = row
    if len(expected_files) != len(policy_files):
        raise ValueError("manifest file inventory incomplete")
    code_objects = manifest.get("code_objects")
    if not isinstance(code_objects, list) or len(code_objects) != len(component["code_objects"]):
        raise ValueError("manifest code object inventory mismatch")
    bound_objects = {}
    for row in code_objects:
        if not isinstance(row, dict):
            raise ValueError("manifest code object invalid")
        key = (row.get("path"), row.get("kind"), row.get("identifier"))
        if key in bound_objects:
            raise ValueError("manifest code object duplicate")
        bound_objects[key] = row
    for expected in component["code_objects"]:
        key = (expected["path"], expected["kind"], expected["identifier"])
        if key not in bound_objects:
            raise ValueError("manifest code object binding mismatch")
    identity = manifest.get("identity_sha256")
    if not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{64}", identity) or canonical_identity(code_objects) != identity:
        raise ValueError("manifest identity mismatch")
    if "dependencies" in manifest and manifest["dependencies"] is None:
        raise ValueError("manifest dependencies invalid")
    dependencies = validate_dependencies(manifest.get("dependencies", []), policy, component_name)
    archive = manifest.get("archive", {})
    if (not isinstance(archive, dict) or archive.get("file") != "payload.tar.gz" or
            type(archive.get("bytes")) is not int or archive["bytes"] != archive_path.stat().st_size):
        raise ValueError("archive metadata mismatch")
    if not isinstance(archive.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", archive["sha256"]) or archive["sha256"] != sha256_file(archive_path):
        raise ValueError("archive digest mismatch")
    overhead = 2 if component_name=="elish-performance-app" else 8
    peak_mib = (total_bytes+1048575)//1048576+overhead
    app_info = None
    with disk_reservation(peak_mib):
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=WORK_ROOT, prefix="verify-") as folder:
            root = Path(folder)
            _extract_and_verify_archive(archive_path, root, expected_files)
            for row in code_objects:
                info = codesign_details(root / row["path"], row["kind"] == "bundle")
                if info["identifier"] != row["identifier"] or info["cdhash"] != row["cdhash"]:
                    raise ValueError(f"code signature mismatch for {row['path']}")
            if component["kind"] == "application":
                app_info = application_bundle_info(
                    component, root / component["artifact_root"], version, build, require_manifest_build=True)
    receipt_status = _verify_receipt(package_dir, {
        "component": component_name,
        "transaction": manifest["transaction"],
        "version": version,
        "identity_sha256": identity,
        "manifest_sha256": sha256_bytes(manifest_bytes),
        "signature_sha256": sha256_bytes(signature_bytes),
        "archive_sha256": archive["sha256"],
        "archive_bytes": archive["bytes"],
        "files": len(manifest_files),
        "build": build,
        "code_objects": code_objects,
        "dependencies": dependencies,
    })
    return {
        "format": "elish-hotupdate-verification/1",
        "component": component_name,
        "kind": component["kind"],
        "transaction": manifest["transaction"],
        "version": version,
        "build": build,
        "artifact_root": component["artifact_root"],
        "target": component["target"],
        "identity_sha256": identity,
        "manifest_sha256": sha256_bytes(manifest_bytes),
        "signature_sha256": sha256_bytes(signature_bytes),
        "archive_sha256": archive["sha256"],
        "archive_bytes": archive["bytes"],
        "files": len(manifest_files),
        "file_hashes": {row["path"]: row["sha256"] for row in manifest_files},
        "code_objects": code_objects,
        "dependencies": dependencies,
        "requires_installed": list(component.get("requires_installed", [])),
        "application": app_info,
        "receipt": receipt_status,
        "checks": {
            "policy": "PASS", "signature": "PASS", "manifest": "PASS", "paths": "PASS",
            "hashes": "PASS", "codesign": "PASS", "version": "PASS",
            "dependencies": "PASS", "application": "PASS" if component["kind"] == "application" else "not-app",
        },
    }


def validate_status(status, policy, component_id=None):
    if not isinstance(status, dict) or status.get("format") != "elish-hotupdate-status/1":
        raise ValueError("invalid hot-update status format")
    if status.get("owner_key_id") != policy["owner_key"]["key_id"]:
        raise ValueError("status owner key mismatch")
    commands = status.get("commands")
    if not isinstance(commands, list) or any(not isinstance(item, str) for item in commands):
        raise ValueError("invalid command inventory")
    missing = [item for item in REQUIRED_COMMANDS if item not in commands]
    if missing:
        raise ValueError(f"daemon missing commands: {','.join(missing)}")
    amfi = status.get("existing_amfi_allow_any_signature")
    if amfi not in ("absent", "disabled", "enabled", "unknown"):
        raise ValueError("invalid existing AMFI flag status")
    components = status.get("components")
    if not isinstance(components, dict):
        raise ValueError("invalid component status")
    if component_id is not None and not isinstance(components.get(component_id), dict):
        raise ValueError(f"component status unavailable: {component_id}")
    return True


def component_state(status, component_id):
    components = status.get("components", {})
    row = components.get(component_id)
    if not isinstance(row, dict) or row.get("id") != component_id:
        raise ValueError(f"component status missing: {component_id}")
    for key in ("installed", "managed", "state_match"):
        if type(row.get(key)) is not bool:
            raise ValueError(f"component status field invalid: {component_id}.{key}")
    journal_state = row.get("journal_state")
    if journal_state is not None and not isinstance(journal_state, str):
        raise ValueError("component journal state invalid")
    if not row["installed"]:
        return {
            "id": component_id, "installed": False, "managed": row["managed"],
            "state_match": row["state_match"], "version": row.get("live_version"),
            "live_version": row.get("live_version"), "identity_sha256": row.get("identity_sha256", ""),
            "journal_state": journal_state, "journal_transaction": row.get("journal_transaction"),
            "last_good_version": row.get("last_good_version"),
            "last_good_identity_sha256": row.get("last_good_identity_sha256"),
            "error": row.get("error"),
        }
    live_version = row.get("live_version")
    parse_version(live_version)
    identity = row.get("identity_sha256")
    if not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{64}", identity):
        raise ValueError("component identity invalid")
    recorded_version = row.get("version")
    effective_version = recorded_version if row["managed"] and row["state_match"] else live_version
    parse_version(effective_version)
    if row["managed"]:
        parse_version(recorded_version)
    return {
        "id": component_id, "installed": True, "managed": row["managed"],
        "state_match": row["state_match"], "version": effective_version,
        "live_version": live_version, "state_version": recorded_version,
        "identity_sha256": identity, "journal_state": journal_state,
        "journal_transaction": row.get("journal_transaction"),
        "last_good_version": row.get("last_good_version"),
        "last_good_identity_sha256": row.get("last_good_identity_sha256"),
    }


def check_dependencies(status, component, dependencies, policy):
    checked = []
    names = [(name, "requires_installed", None) for name in component.get("requires_installed", [])]
    names.extend((item["component"], "manifest", item) for item in dependencies)
    for name, source, constraint in names:
        component_policy(policy, name)
        state = component_state(status, name)
        if not state["installed"]:
            raise ValueError(f"required component {name}: {state.get('error') or 'identity unavailable'}")
        if state["managed"] and not state["state_match"]:
            raise ValueError(f"required component state mismatch: {name}")
        if state["journal_state"] in ACTIVE_JOURNAL_STATES:
            raise ValueError(f"required component transaction active: {name}")
        effective_version = state["version"] if state["managed"] and state["state_match"] else state["live_version"]
        row = {
            "component": name, "source": source, "installed": True,
            "version": effective_version, "identity_sha256": state["identity_sha256"],
        }
        if constraint is not None:
            if "sha256" in constraint and state["identity_sha256"] != constraint["sha256"]:
                raise ValueError(f"dependency digest mismatch: {name}")
            if "version" in constraint and compare_versions(effective_version, constraint["version"]) < 0:
                raise ValueError(f"dependency version too low: {name}")
            row["constraint"] = constraint
        checked.append(row)
    return checked


def check_companion_binding(verification, status, component_name, companion_build, companion_binary=None, policy=None):
    policy = policy or load_policy()
    companion_name = COMPANIONS.get(component_name)
    if companion_name is None:
        return None
    if not isinstance(companion_build, dict) or not isinstance(companion_build.get("sha256"), dict):
        raise ValueError("companion build record required")
    if (companion_build.get("application_authority")!="elish-owner-receipt/1" or
            companion_build.get("owner_key_id")!=policy["owner_key"]["key_id"]):
        raise ValueError("companion does not support this owner key")
    component = component_policy(policy, component_name)
    companion = component_policy(policy, companion_name)
    app_info = verification.get("application")
    if not isinstance(app_info, dict):
        raise ValueError("application verification missing")
    bundle_rows = [
        row for row in verification["code_objects"]
        if row["kind"] == "bundle" and row["path"] == component["artifact_root"]
    ]
    if len(bundle_rows) != 1:
        raise ValueError("application bundle code object missing")
    executable_path = app_info["executable_path"]
    app_sha = verification["file_hashes"][executable_path]
    companion_state = component_state(status, companion_name)
    if not companion_state["installed"]:
        raise ValueError("companion service unavailable")
    if companion_state["managed"] and not companion_state["state_match"]:
        raise ValueError("companion service state mismatch")
    service_sha = companion_build["sha256"].get(companion["artifact_root"])
    if not isinstance(service_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", service_sha):
        raise ValueError("companion build service digest missing")
    live = status["components"][companion_name]
    if (live.get("application_authority")!=companion_build["application_authority"] or
            live.get("binary_sha256")!=service_sha):
        raise ValueError("live companion authority or binary mismatch")
    if companion_binary is None:
        raise ValueError("companion binary required")
    binary = Path(companion_binary)
    if binary.is_symlink() or not binary.is_file():
        raise ValueError("companion binary invalid")
    if sha256_file(binary) != service_sha:
        raise ValueError("companion binary does not match build record")
    rows = []
    for policy_object in companion["code_objects"]:
        if policy_object["kind"] != "file" or len(companion["code_objects"]) != 1:
            raise ValueError("unsupported companion code object layout")
        details = codesign_details(binary, False)
        if details["identifier"] != policy_object["identifier"] or details["cdhash"]!=companion_build.get("daemon_cdhash"):
            raise ValueError("companion binary identifier or CDHash mismatch")
        rows.append({
            "path": policy_object["path"], "kind": policy_object["kind"],
            "identifier": details["identifier"], "cdhash": details["cdhash"],
        })
    if canonical_identity(rows) != companion_state["identity_sha256"]:
        raise ValueError("companion binary identity does not match status")
    return {
        "component": companion_name,
        "app_cdhash": bundle_rows[0]["cdhash"],
        "app_executable_sha256": app_sha,
        "build_service_sha256": service_sha,
        "service_identity_sha256": companion_state["identity_sha256"],
        "service_binary_verified": True,
        "application_authority": companion_build["application_authority"],
        "result": "PASS",
    }


def plan_update(package_dir, status, app_info=None, mode=None, policy=None, companion_build=None, companion_binary=None):
    policy = policy or load_policy()
    verification = verify_package(package_dir, policy)
    return plan_verified_update(verification, status, policy, app_info, mode, companion_build, companion_binary)


def plan_verified_update(verification, status, policy, app_info, mode, companion_build, companion_binary):
    component_name = verification["component"]
    component = component_policy(policy, component_name)
    validate_status(status, policy, component_name)
    state = component_state(status, component_name)
    if not state["installed"]:
        raise ValueError(f"{component_name}: {state.get('error') or 'installed identity unavailable'}")
    if state["managed"] and not state["state_match"]:
        raise ValueError("installed component state mismatch")
    if state["journal_state"] in ACTIVE_JOURNAL_STATES:
        raise ValueError(f"component transaction active: {state['journal_state']}")
    if component["target"] == "live_application":
        if app_info is None:
            raise ValueError("application metadata required for path verification")
        live_info = validate_live_application_info(component, app_info)
        if live_info["version"] != state["live_version"]:
            raise ValueError("application metadata version mismatch")
    else:
        live_info = None
    dependencies_checked = check_dependencies(status, component, verification["dependencies"], policy)
    companion_binding = check_companion_binding(
        verification, status, component_name, companion_build, companion_binary=companion_binary, policy=policy)
    restart_mode = mode or component["restart_modes"][0]
    if restart_mode not in component["restart_modes"]:
        raise ValueError("restart mode not allowed")
    previous_version = state["version"] if state["managed"] and state["state_match"] else state["live_version"]
    order = compare_versions(verification["version"], previous_version)
    if order < 0:
        raise ValueError("downgrade requires hotupdate-rollback")
    if order == 0 and verification["identity_sha256"] != state["identity_sha256"]:
        raise ValueError("same version with different content")
    action = "noop" if order == 0 else "update"
    return {
        "format": "elish-hotupdate-plan/1",
        "component": component_name,
        "kind": component["kind"],
        "action": action,
        "state": "already-installed" if action == "noop" else "ready",
        "previous_version": previous_version,
        "previous_identity_sha256": state["identity_sha256"],
        "target_version": verification["version"],
        "target_identity_sha256": verification["identity_sha256"],
        "build": verification.get("build"),
        "artifact_root": component["artifact_root"],
        "target": component["target"],
        "restart": restart_mode,
        "reload_scope": component.get("reload_scope"),
        "application": live_info,
        "companion_binding": companion_binding,
        "dependencies_checked": dependencies_checked,
        "sequence": [] if action == "noop" else [
            "hotupdate-begin", "upload", "hotupdate-prepare", "hotupdate-activate", "hotupdate-commit",
        ],
        "commit_window_seconds": PENDING_COMMIT_SECONDS if action == "update" else 0,
        "trust": {
            "owner_signature": "ed25519-policy-key",
            "code_signature": "strict-with-pinned-cdhash",
            "existing_amfi_allow_any_signature": status["existing_amfi_allow_any_signature"],
            "boot_arguments_modified": False,
        },
        "checks": {
            "signature": "PASS", "hashes": "PASS", "version": "PASS",
            "path": "PASS", "dependencies": "PASS", "codesign": "PASS",
        },
    }


def plan_recovery(status, component_name, policy=None, expected_transaction=None):
    policy = policy or load_policy()
    component_policy(policy, component_name)
    validate_status(status, policy, component_name)
    state = component_state(status, component_name)
    journal_state = state.get("journal_state")
    transaction = state.get("journal_transaction")
    if expected_transaction is not None and journal_state in ACTIVE_JOURNAL_STATES and transaction != expected_transaction:
        raise ValueError("active journal transaction mismatch")
    if journal_state == "rollback_failed":
        return {
            "format": "elish-hotupdate-recovery/1", "component": component_name,
            "state": "manual_intervention_required", "journal_state": journal_state,
            "journal_transaction": transaction, "actions": [],
            "reason": "rollback failed; do not overwrite live component automatically",
        }
    if journal_state in ACTIVE_JOURNAL_STATES:
        if journal_state in ("pending_commit", "self_pending") and state["managed"] and state["state_match"] and transaction:
            return {
                "format": "elish-hotupdate-recovery/1", "component": component_name,
                "state": "complete_commit", "journal_state": journal_state,
                "journal_transaction": transaction,
                "actions": [{"argv": ["hotupdate-commit", component_name, transaction]}],
                "reason": "state already matches pending live component; finish commit",
            }
        observe = {"self_switching": 40, "self_pending": 22}.get(journal_state, PENDING_COMMIT_SECONDS)
        return {
            "format": "elish-hotupdate-recovery/1", "component": component_name,
            "state": "wait_automatic_rollback", "journal_state": journal_state,
            "journal_transaction": transaction, "actions": [],
            "observe_seconds": observe,
            "reason": "pending transaction is restored by the daemon timeout, watchdog, or startup recovery",
        }
    if not state["installed"]:
        return {
            "format": "elish-hotupdate-recovery/1", "component": component_name,
            "state": "identity_unavailable", "journal_state": journal_state, "actions": [],
            "reason": state.get("error") or "installed identity unavailable",
        }
    if state["managed"] and not state["state_match"]:
        return {
            "format": "elish-hotupdate-recovery/1", "component": component_name,
            "state": "state_mismatch", "journal_state": journal_state, "actions": [],
            "reason": "live component identity differs from recorded state",
        }
    last_good_recorded = bool(state["managed"] and state["state_match"] and state["last_good_version"] and state["last_good_identity_sha256"])
    return {
        "format": "elish-hotupdate-recovery/1", "component": component_name,
        "state": "healthy", "journal_state": journal_state, "journal_transaction": transaction,
        "last_good_recorded": last_good_recorded,
        "actions": [{"argv": ["hotupdate-rollback", component_name]}]
                   if last_good_recorded and component_name != "adrenoprobed" else [],
        "last_good_version": state["last_good_version"],
        "last_good_identity_sha256": state["last_good_identity_sha256"],
    }
