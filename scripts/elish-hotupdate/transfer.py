import argparse
import base64
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import sys
import time


HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common


DEBUG_DIR = common.ROOT / "sprints/20261130/hil-run27-hotdebug-gfx"
SERIAL_DIR = common.ROOT / ".local/elish-display/mac-night-cache/deps"
sys.path[:0] = [str(DEBUG_DIR), str(SERIAL_DIR)]

import elish_dbg as edb


HOTUPDATE_ROOT = "/private/var/ngpu/hotupdate"
EXPECTED_SEQUENCE = [
    "hotupdate-begin", "upload", "hotupdate-prepare", "hotupdate-activate", "hotupdate-commit",
]
UPLOAD_ATTEMPTS = 3
RETRY_PAUSE = 0.25
POLL_TIMEOUT = 2.0
TCP_CHUNK_BYTES = 48000
USB_CHUNK_BYTES = 2700
TCP_WINDOW_CHUNKS = 12
CHUNK_TIMEOUT = 30.0


class DeviceError(RuntimeError):
    def __init__(self, command, detail):
        self.command = command
        self.detail = detail
        super().__init__(f"{command} rejected: {detail}")


class LinkError(OSError):
    pass


class TransferError(RuntimeError):
    pass


class TransferFailure(RuntimeError):
    def __init__(self, report):
        self.report = report
        super().__init__(report["error"])


def positive_seconds(value):
    try:
        number = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be a number") from error
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a positive finite number")
    return number


def expect_fields(document, expected, stage):
    if not isinstance(document, dict):
        raise TransferError(f"{stage} response is not a JSON object")
    for key, value in expected.items():
        if document.get(key) != value:
            raise TransferError(f"{stage} {key} mismatch: expected {value!r}, got {document.get(key)!r}")


def confirm_write(payload, length, offset):
    tokens = payload.decode("ascii", errors="replace").split()
    if not {f"wrote={length}", f"offset={offset}"}.issubset(tokens):
        raise DeviceError("put-chunk", f"unexpected write acknowledgement: {payload[:160]!r}")


class Session:
    def __init__(self, args):
        self.mode = "tcp" if args.tcp else "usb"
        self.tcp = args.tcp
        self.token_file = args.token_file
        self.port = args.port
        self.log_path = args.log
        self.timeout = args.timeout
        self.reconnect_timeout = args.reconnect_timeout
        self._client = None
        self._sequences = itertools.count(1)

    @property
    def chunk_bytes(self):
        return TCP_CHUNK_BYTES if self.mode == "tcp" else USB_CHUNK_BYTES

    @property
    def window_chunks(self):
        return TCP_WINDOW_CHUNKS if self.mode == "tcp" else 1

    def command_timeout(self, argv):
        if self.timeout is not None:
            return self.timeout
        command = argv[0]
        if command in ("hotupdate-prepare", "sha256"):
            return 180.0
        if command in ("hotupdate-activate","hotupdate-commit","hotupdate-rollback"):
            return 60.0
        return edb.command_timeout(argv)

    def _open(self, deadline):
        if self._client is not None:
            return self._client
        if self.mode == "tcp":
            client = edb.EncryptedTcpClient(self.tcp, self.token_file)
            try:
                client.connect(deadline)
            except OSError as error:
                raise LinkError(f"TCP connection failed: {error}") from error
            self._client = client
            return client
        import serial
        from serial.tools import list_ports
        log = Path(self.log_path)
        if sys.platform == "win32" and log.resolve().drive.casefold() != "c:":
            raise ValueError("USB log must be on C: on Windows")
        log.parent.mkdir(parents=True, exist_ok=True)
        log.touch(exist_ok=True)
        client = edb.SerialClient(serial, list_ports, log, self.port)
        client.__enter__()
        self._client = client
        return client

    def close(self):
        client = self._client
        self._client = None
        if client is None:
            return
        if self.mode == "tcp":
            client.close()
        else:
            client.__exit__(None, None, None)

    def _exchange(self, argv, deadline):
        argv = list(argv)
        client = self._open(deadline)
        sequence = next(self._sequences)
        data = bytearray()
        try:
            for status, part in client.responses(sequence, argv, deadline):
                data.extend(part)
                if status == b"ERR":
                    raise DeviceError(argv[0], bytes(data).decode("utf-8", errors="replace").strip())
                if status == b"OK":
                    return bytes(data)
            raise LinkError("missing EDB2 final response")
        except DeviceError:
            raise
        except (OSError, ValueError) as error:
            self.close()
            raise LinkError(f"{argv[0]} transport failed: {error}") from error

    def read(self, argv, *, deadline=None, attempt_timeout=None):
        argv = list(argv)
        limit = attempt_timeout if attempt_timeout is not None else self.command_timeout(argv)
        if deadline is None:
            deadline = time.monotonic() + limit
        last_error = None
        while True:
            now = time.monotonic()
            if now >= deadline:
                raise LinkError(f"{argv[0]} timed out: {last_error or 'deadline reached'}") from last_error
            try:
                return self._exchange(argv, min(deadline, now + limit))
            except LinkError as error:
                last_error = error
                self.close()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise LinkError(f"{argv[0]} timed out: {last_error}") from last_error
            time.sleep(min(RETRY_PAUSE, remaining))

    def read_json(self, argv, *, deadline=None, attempt_timeout=None):
        payload = self.read(argv, deadline=deadline, attempt_timeout=attempt_timeout)
        document = json.loads(payload)
        if not isinstance(document, dict):
            raise TransferError(f"{argv[0]} response is not a JSON object")
        return document

    def mutate(self, argv, *, deadline=None):
        argv = list(argv)
        if deadline is None:
            deadline = time.monotonic() + self.command_timeout(argv)
        return self._exchange(argv, deadline)

    def mutate_json(self, argv, *, deadline=None):
        payload = self.mutate(argv, deadline=deadline)
        document = json.loads(payload)
        if not isinstance(document, dict):
            raise TransferError(f"{argv[0]} response is not a JSON object")
        return document

    def wait_connected(self, deadline):
        last_error = None
        while True:
            now = time.monotonic()
            if now >= deadline:
                raise LinkError(f"reconnect timed out: {last_error or 'deadline reached'}") from last_error
            attempt = min(deadline, now + min(POLL_TIMEOUT, self.command_timeout(["ping"])))
            try:
                self._exchange(["ping"], attempt)
                return
            except (LinkError, DeviceError) as error:
                last_error = error
                self.close()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise LinkError(
                    f"reconnect timed out after {self.reconnect_timeout:g}s: {last_error}"
                ) from last_error
            time.sleep(min(RETRY_PAUSE, remaining))

    def put_chunks(self, remote, parts, deadline):
        if not parts:
            return
        if self.mode == "tcp":
            client = self._open(deadline)
            pending = []
            try:
                for offset, block in parts:
                    sequence = next(self._sequences)
                    arguments = [
                        "put-chunk", remote, str(offset), base64.b64encode(block).decode("ascii"),
                    ]
                    if offset == 0:
                        arguments.append("trunc")
                    pending.append((sequence, offset, len(block)))
                    client.send_record(
                        edb.request_bytes(sequence, arguments, edb.MAX_TCP_REQUEST), deadline
                    )
                for sequence, offset, length in pending:
                    received, status, payload = edb.decode_response(client.recv_record(deadline))
                    if received != sequence:
                        raise LinkError("unexpected EDB2 response sequence")
                    if status == b"ERR":
                        raise DeviceError(
                            "put-chunk", payload.decode("utf-8", errors="replace").strip()
                        )
                    if status != b"OK":
                        raise LinkError("unexpected EDB2 response status")
                    confirm_write(payload, length, offset)
            except DeviceError:
                self.close()
                raise
            except (OSError, ValueError) as error:
                self.close()
                raise LinkError(f"put-chunk transport failed: {error}") from error
            return
        for offset, block in parts:
            arguments = ["put-chunk", remote, str(offset), base64.b64encode(block).decode("ascii")]
            if offset == 0:
                arguments.append("trunc")
            payload = self._exchange(arguments, deadline)
            confirm_write(payload, len(block), offset)


def remote_stat(session, remote):
    raw = session.read(["stat", remote]).decode("utf-8", errors="replace").strip()
    if not raw.startswith("mode=0100") or not re.search(r"\buid=0\b", raw):
        raise TransferError(f"remote file identity invalid: {remote}")
    fields = {
        name: int(value)
        for name, value in re.findall(r"\b(size|inode|mtime)=(\d+)", raw)
    }
    if not all(name in fields for name in ("size", "inode", "mtime")):
        raise TransferError(f"remote stat fields missing: {remote}")
    return fields


def remote_sha256(session, remote):
    raw = session.read(["sha256", remote]).decode("ascii", errors="replace").strip()
    if not re.fullmatch(r"[0-9a-f]{64}", raw):
        raise TransferError(f"remote digest invalid: {remote}")
    return raw


def upload_file(session, local_path, remote_path, expected_sha256):
    last_error = None
    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        try:
            digest = hashlib.sha256()
            sent = 0
            with Path(local_path).open("rb") as stream:
                while True:
                    batch = []
                    for _ in range(session.window_chunks):
                        block = stream.read(session.chunk_bytes)
                        if not block:
                            break
                        digest.update(block)
                        batch.append((sent, block))
                        sent += len(block)
                    if not batch:
                        break
                    deadline = time.monotonic() + min(CHUNK_TIMEOUT, session.command_timeout(["put-chunk"]))
                    session.put_chunks(remote_path, batch, deadline)
            actual_sha256 = digest.hexdigest()
            if sent == 0 or actual_sha256 != expected_sha256:
                raise TransferError(f"local stream digest mismatch: {Path(local_path).name}")
            before = remote_stat(session, remote_path)
            if before["size"] != sent:
                raise TransferError(
                    f"remote size mismatch for {Path(local_path).name}: {before['size']} != {sent}"
                )
            remote_digest = remote_sha256(session, remote_path)
            if remote_digest != actual_sha256:
                raise TransferError(f"remote digest mismatch: {Path(local_path).name}")
            after = remote_stat(session, remote_path)
            if after != before:
                raise TransferError(f"remote file changed during verification: {remote_path}")
            return {
                "path": remote_path, "bytes": sent, "sha256": remote_digest,
                "inode": before["inode"], "mtime": before["mtime"],
            }
        except LinkError as error:
            last_error = error
            session.close()
            if attempt == UPLOAD_ATTEMPTS:
                raise LinkError(
                    f"{Path(local_path).name} transfer failed after {attempt} attempts: {error}"
                ) from error
            session.wait_connected(time.monotonic() + session.reconnect_timeout)
    raise LinkError(str(last_error))


def read_companion_build(path):
    if path is None:
        return None
    raw = Path(path).read_bytes()
    if len(raw) > common.MAX_MANIFEST_BYTES:
        raise ValueError("companion build record too large")
    document = json.loads(raw)
    if not isinstance(document, dict):
        raise ValueError("companion build record must be a JSON object")
    return document


def validate_plan(plan, verification, component):
    expect_fields(plan, {
        "format": "elish-hotupdate-plan/1",
        "component": verification["component"],
        "target_version": verification["version"],
        "target_identity_sha256": verification["identity_sha256"],
        "artifact_root": component["artifact_root"],
        "target": component["target"],
    }, "update plan")
    if plan.get("build") != verification.get("build"):
        raise TransferError("update plan build mismatch")
    action = plan.get("action")
    if action not in ("noop", "update"):
        raise TransferError(f"unsupported update plan action: {action!r}")
    expected_sequence = [] if action == "noop" else EXPECTED_SEQUENCE
    if plan.get("sequence") != expected_sequence:
        raise TransferError("update plan sequence mismatch")


def validate_begin(response, component_id, transaction):
    incoming = f"{HOTUPDATE_ROOT}/incoming/{transaction}"
    expect_fields(response, {
        "component": component_id,
        "transaction": transaction,
        "state": "begun",
        "incoming": incoming,
    }, "hotupdate-begin")
    return incoming


def validate_prepare(response, component, verification, plan):
    expect_fields(response, {
        "component": component["id"],
        "transaction": verification["transaction"],
        "version": plan["target_version"],
        "identity_sha256": plan["target_identity_sha256"],
        "target": component["target"],
        "state": "verified",
    }, "hotupdate-prepare")


def validate_activate(response, component, verification, plan):
    if component["kind"] == "self":
        expect_fields(response, {
            "component": component["id"],
            "transaction": verification["transaction"],
            "state": "self_switching",
            "version": plan["target_version"],
            "previous_version": plan["previous_version"],
            "reconnect_required": True,
        }, "hotupdate-activate")
        if type(response.get("watchdog_pid")) is not int or response["watchdog_pid"] <= 1:
            raise TransferError("hotupdate-activate watchdog_pid invalid")
        return "self_pending"
    expect_fields(response, {
        "component": component["id"],
        "transaction": verification["transaction"],
        "state": "pending_commit",
        "version": plan["target_version"],
        "previous_version": plan["previous_version"],
        "restart": plan["restart"],
    }, "hotupdate-activate")
    expected_target = (
        plan["application"]["path"]
        if component["target"] == "live_application"
        else component["target"]
    )
    if response.get("target") != expected_target:
        raise TransferError("hotupdate-activate target mismatch")
    backup_prefix = f"{HOTUPDATE_ROOT}/backups/{component['id']}/{verification['transaction']}/"
    backup = response.get("backup")
    if not isinstance(backup, str) or not backup.startswith(backup_prefix) or len(backup) <= len(backup_prefix):
        raise TransferError("hotupdate-activate backup path mismatch")
    return "pending_commit"


def validate_commit(response, component_id, transaction, plan):
    expect_fields(response, {
        "component": component_id,
        "transaction": transaction,
        "state": "committed",
        "version": plan["target_version"],
        "previous_version": plan["previous_version"],
    }, "hotupdate-commit")


def wait_for_pending(
    session, policy, component_id, transaction, identity, expected_journal, deadline, tolerate_absent,
):
    last_note = "no response"
    last_error = None
    while True:
        if time.monotonic() >= deadline:
            raise TransferError(
                f"pending state not confirmed within {session.reconnect_timeout:g}s: {last_note}"
            ) from last_error
        try:
            status = session.read_json(
                ["hotupdate-status"], deadline=deadline, attempt_timeout=POLL_TIMEOUT
            )
            common.validate_status(status, policy, component_id)
            state = common.component_state(status, component_id)
            journal_state = state.get("journal_state")
            if journal_state == expected_journal:
                if state.get("journal_transaction") != transaction:
                    raise TransferError(
                        f"active journal transaction mismatch: {state.get('journal_transaction')!r}"
                    )
                if state.get("identity_sha256") != identity:
                    raise TransferError("active component identity mismatch before commit")
                return status, state
            if journal_state in ("rolled_back", "rollback_failed"):
                raise TransferError(f"activation did not remain active: journal state {journal_state}")
            if journal_state in ("activating", "self_switching"):
                last_note = f"journal state {journal_state}"
            elif journal_state is None:
                if not tolerate_absent:
                    raise TransferError("fresh status has no active transaction")
                last_note = "transaction not visible yet"
            elif journal_state in ("pending_commit", "self_pending"):
                raise TransferError(f"unexpected active journal state: {journal_state}")
            else:
                raise TransferError(f"unexpected journal state: {journal_state!r}")
        except LinkError as error:
            last_error = error
            last_note = str(error)
            session.close()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TransferError(
                f"pending state not confirmed within {session.reconnect_timeout:g}s: {last_note}"
            ) from last_error
        time.sleep(min(RETRY_PAUSE, remaining))


def application_samples(session,info,cdhash):
    samples=[]
    deadline=time.monotonic()+12
    while time.monotonic()<deadline:
        raw=session.read(["monitor-check"],deadline=deadline)
        result,body=raw.split(b"\n",1)
        if result!=b"exit=0":
            raise TransferError("collector self-check failed")
        report=json.loads(body)
        expect_fields(report,{"authority":"elish-owner-receipt/1","bundle_path":info["path"],
                              "ok":True,"capture":True,"installation":True,"progress":True},"collector")
        client=report.get("client")
        if not client:
            continue
        expect_fields(client,{"version":info["version"],"build":info["build"],"cdhash":cdhash},"sample client")
        if (client["pid"]<=1 or report["daemon_pid"]<=1 or not report["epoch"] or
                not 0<report["acknowledged"]<=report["next"] or not report["health"]["kernel"]):
            raise TransferError("invalid sample acknowledgement")
        if samples:
            first=samples[0]
            expect_fields(report,{key:first[key] for key in ("client","daemon_pid","epoch")},"collector session")
            if report["acknowledged"]>first["acknowledged"] and report["next"]>first["next"]:
                return [first,report]
        else:
            samples.append(report)
    raise TransferError("application did not acknowledge two advancing samples")


def precommit_check(
    session, status, state, policy, component, plan, verification, companion_build, companion_binary,
):
    component_id = component["id"]
    common.validate_status(status, policy, component_id)
    expected_journal = "self_pending" if component["kind"] == "self" else "pending_commit"
    if state.get("journal_state") != expected_journal:
        raise TransferError(f"pre-commit journal state mismatch: {state.get('journal_state')!r}")
    if state.get("journal_transaction") != verification["transaction"]:
        raise TransferError("pre-commit transaction mismatch")
    if not state.get("installed"):
        raise TransferError("component not installed before commit")
    if state.get("identity_sha256") != plan["target_identity_sha256"]:
        raise TransferError("pre-commit component identity mismatch")
    raw_row = status["components"][component_id]
    recorded_version = raw_row.get("state_version")
    if state.get("managed") and recorded_version != plan["previous_version"]:
        raise TransferError(
            f"pre-commit recorded version mismatch: {recorded_version!r}"
        )
    version_check = "deferred_to_commit"
    observed_version = None
    observed_build = None
    samples = None
    if component["kind"] == "application":
        if state.get("version") != plan["target_version"]:
            raise TransferError(f"pre-commit application version mismatch: {state.get('version')!r}")
        app_info = session.read_json(["ls-info", component["identifier"]])
        live = common.validate_live_application_info(component, app_info)
        if live["version"] != plan["target_version"]:
            raise TransferError(f"live application version mismatch: {live['version']!r}")
        if plan.get("build") is not None and app_info.get("build") != plan["build"]:
            raise TransferError(f"live application build mismatch: {app_info.get('build')!r}")
        planned_app = plan.get("application") or {}
        if live["path"] != planned_app.get("path") or live["executable"] != planned_app.get("executable"):
            raise TransferError("live application path changed before commit")
        version_check = "application"
        observed_version = live["version"]
        observed_build = app_info.get("build")
    common.check_dependencies(status, component, verification["dependencies"], policy)
    binding = common.check_companion_binding(
        verification, status, component_id, companion_build,
        companion_binary=companion_binary, policy=policy,
    )
    if component_id=="elish-performance-app":
        samples=application_samples(session,app_info,binding["app_cdhash"])
    return {
        "samples":samples,
        "version": observed_version,
        "build": observed_build,
        "version_check": version_check,
        "live_version": state.get("live_version"),
        "state_version": recorded_version,
    }


def wait_for_committed(session, policy, component_id, transaction, plan, deadline):
    last_note = "no response"
    last_error = None
    while True:
        if time.monotonic() >= deadline:
            raise TransferError(
                f"committed state not confirmed within {session.reconnect_timeout:g}s: {last_note}"
            ) from last_error
        try:
            status = session.read_json(
                ["hotupdate-status"], deadline=deadline, attempt_timeout=POLL_TIMEOUT
            )
            common.validate_status(status, policy, component_id)
            state = common.component_state(status, component_id)
            if (
                state.get("installed")
                and state.get("managed")
                and state.get("state_match")
                and state.get("identity_sha256") == plan["target_identity_sha256"]
                and state.get("version") == plan["target_version"]
                and state.get("journal_state") == "committed"
                and state.get("journal_transaction") == transaction
            ):
                return status, state
            if state.get("journal_state") in ("rolled_back", "rollback_failed"):
                raise TransferError(f"commit not retained: journal state {state.get('journal_state')}")
            last_note = (
                f"journal_state={state.get('journal_state')} version={state.get('version')}"
            )
        except LinkError as error:
            last_error = error
            last_note = str(error)
            session.close()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TransferError(
                f"committed state not confirmed within {session.reconnect_timeout:g}s: {last_note}"
            ) from last_error
        time.sleep(min(RETRY_PAUSE, remaining))


def cleanup_failed_transaction(session, transaction, deadline):
    try:
        session.wait_connected(deadline)
        response = session.mutate_json(["hotupdate-clean", transaction], deadline=deadline)
        if response.get("transaction") != transaction or response.get("state") != "cleaned":
            return {"state": "invalid_response", "response": response}
        return {"state": "cleaned"}
    except (OSError, ValueError, RuntimeError) as error:
        return {"state": "unavailable", "error": str(error)}


def failure_details(session, policy, component_id, transaction, begun, commit_attempted):
    details = {}
    deadline = time.monotonic() + session.reconnect_timeout
    if begun and not commit_attempted:
        details["cleanup"] = cleanup_failed_transaction(session, transaction, deadline)
    if begun:
        try:
            status = session.read_json(
                ["hotupdate-status"], deadline=deadline, attempt_timeout=POLL_TIMEOUT
            )
            common.validate_status(status, policy, component_id)
            details["recovery"] = common.plan_recovery(
                status, component_id, policy=policy, expected_transaction=transaction
            )
        except (OSError, ValueError, RuntimeError) as error:
            details["recovery"] = {"state": "unavailable", "error": str(error)}
    return details


def status_command(args):
    policy = common.load_policy(args.policy)
    session = Session(args)
    try:
        status = session.read_json(["hotupdate-status"])
        common.validate_status(status, policy)
        for component in policy["components"]:
            common.component_state(status, component["id"])
        return status
    finally:
        session.close()


def apply_command(args):
    policy = common.load_policy(args.policy)
    package = Path(args.package)
    report = {"format": "elish-hotupdate-transfer/1", "result": "FAILED"}
    session = None
    verification = None
    component = None
    begun = False
    commit_attempted = False
    steps = []
    stage = "verify"
    try:
        verification = common.verify_package(package, policy)
        component = common.component_policy(policy, verification["component"])
        if component["id"] != verification["component"]:
            raise ValueError("verified component policy mismatch")
        report.update({
            "component": component["id"],
            "transaction": verification["transaction"],
        })
        companion_build = read_companion_build(args.companion_build)
        session = Session(args)
        report["transport"] = session.mode

        stage = "status"
        status = session.read_json(["hotupdate-status"])
        common.validate_status(status, policy, component["id"])
        app_info = None
        if component["kind"] == "application":
            stage = "application"
            app_info = session.read_json(["ls-info", component["identifier"]])

        stage = "plan"
        plan = common.plan_verified_update(
            verification, status, app_info=app_info, mode=args.mode, policy=policy,
            companion_build=companion_build, companion_binary=args.companion_binary,
        )
        validate_plan(plan, verification, component)
        steps.append({
            "step": "plan",
            "action": plan["action"],
            "previous_version": plan["previous_version"],
            "target_version": plan["target_version"],
            "restart": plan["restart"],
        })
        if plan["action"] == "noop":
            report.update({
                "result": "already-installed",
                "version": plan["target_version"],
                "previous_version": plan["previous_version"],
                "identity_sha256": plan["target_identity_sha256"],
                "restart": plan["restart"],
                "steps": steps,
                "status": status,
            })
            return report

        stage = "begin"
        begin = session.mutate_json([
            "hotupdate-begin", component["id"], verification["transaction"],
        ])
        incoming = validate_begin(begin, component["id"], verification["transaction"])
        begun = True
        steps.append({"step": "begin", "state": begin["state"], "incoming": incoming})

        stage = "upload"
        uploads = (
            ("manifest.json", verification["manifest_sha256"]),
            ("manifest.sig", verification["signature_sha256"]),
            ("payload.tar.gz", verification["archive_sha256"]),
        )
        for name, expected_sha256 in uploads:
            uploaded = upload_file(
                session, package / name, f"{incoming}/{name}", expected_sha256,
            )
            steps.append({
                "step": "upload",
                "file": name,
                "bytes": uploaded["bytes"],
                "sha256": uploaded["sha256"],
                "inode": uploaded["inode"],
            })

        stage = "prepare"
        prepare = session.mutate_json([
            "hotupdate-prepare", component["id"], verification["transaction"],
        ])
        validate_prepare(prepare, component, verification, plan)
        steps.append({
            "step": "prepare",
            "state": prepare["state"],
            "version": prepare["version"],
            "identity_sha256": prepare["identity_sha256"],
            "target": prepare["target"],
        })

        stage = "activate"
        activation_argv = ["hotupdate-activate", component["id"], verification["transaction"]]
        if args.mode is not None and component["kind"] != "self":
            activation_argv.append(plan["restart"])
        activation_response = None
        activation_lost = False
        try:
            activation_response = session.mutate_json(activation_argv)
        except LinkError:
            activation_lost = True
        expected_journal = "self_pending" if component["kind"] == "self" else "pending_commit"
        if activation_response is not None:
            expected_journal = validate_activate(activation_response, component, verification, plan)
            steps.append({
                "step": "activate",
                "state": activation_response["state"],
                "version": activation_response["version"],
                "previous_version": activation_response["previous_version"],
            })
            if component["kind"] == "self":
                session.close()

        status_deadline = time.monotonic() + session.reconnect_timeout
        fresh_status, fresh_state = wait_for_pending(
            session, policy, component["id"], verification["transaction"],
            plan["target_identity_sha256"], expected_journal, status_deadline, activation_lost,
        )
        if activation_response is None:
            steps.append({
                "step": "activate",
                "state": fresh_state["journal_state"],
                "identity_sha256": fresh_state["identity_sha256"],
                "recovered": True,
            })

        stage = "precommit"
        checked = precommit_check(
            session, fresh_status, fresh_state, policy, component, plan, verification,
            companion_build, args.companion_binary,
        )
        steps.append({
            "step": "precommit",
            "journal_state": fresh_state["journal_state"],
            "journal_transaction": fresh_state["journal_transaction"],
            "identity_sha256": fresh_state["identity_sha256"],
            "observed_version": checked["version"],
            "target_version": plan["target_version"],
            "state_version": checked["state_version"],
            "version_check": checked["version_check"],
            "samples": checked["samples"],
            "dependencies": "PASS",
            "companion_binding": "PASS" if plan.get("companion_binding") else "not-required",
        })

        stage = "commit"
        commit_attempted = True
        commit_response = None
        try:
            commit_response = session.mutate_json([
                "hotupdate-commit", component["id"], verification["transaction"],
            ])
        except LinkError:
            commit_response = None
        if commit_response is not None:
            validate_commit(commit_response, component["id"], verification["transaction"], plan)
            steps.append({
                "step": "commit",
                "state": commit_response["state"],
                "version": commit_response["version"],
                "previous_version": commit_response["previous_version"],
            })
        final_deadline = time.monotonic() + session.reconnect_timeout
        final_status, final_state = wait_for_committed(
            session, policy, component["id"], verification["transaction"], plan, final_deadline,
        )
        if commit_response is None:
            steps.append({
                "step": "commit",
                "state": "committed",
                "version": final_state["version"],
                "previous_version": plan["previous_version"],
                "recovered": True,
            })
        steps.append({
            "step": "verify",
            "installed": final_state["installed"],
            "managed": final_state["managed"],
            "state_match": final_state["state_match"],
            "journal_state": final_state["journal_state"],
            "journal_transaction": final_state["journal_transaction"],
            "version": final_state["version"],
            "identity_sha256": final_state["identity_sha256"],
        })
        report.update({
            "result": "applied",
            "version": plan["target_version"],
            "previous_version": plan["previous_version"],
            "identity_sha256": plan["target_identity_sha256"],
            "restart": plan["restart"],
            "steps": steps,
            "status": final_status,
        })
        return report
    except (OSError, ValueError, RuntimeError) as error:
        report.update({
            "result": "FAILED",
            "stage": stage,
            "error": str(error),
            "steps": steps,
        })
        if session is not None and begun and verification is not None and component is not None:
            report.update(failure_details(
                session, policy, component["id"], verification["transaction"], begun, commit_attempted,
            ))
        raise TransferFailure(report) from error
    finally:
        if session is not None:
            session.close()


def parser():
    root = argparse.ArgumentParser(
        prog="elish-hotupdate-transfer",
        description="Signed first-party Elish hot-update client over EDB2.",
        allow_abbrev=False,
    )
    mode = root.add_mutually_exclusive_group(required=True)
    mode.add_argument("--usb", action="store_true", help="Use the EDB2 USB CDC transport.")
    mode.add_argument("--tcp", metavar="IP:4822", help="Use the authenticated EDB2 TCP transport.")
    root.add_argument("--port", help="Select a specific USB CDC device.")
    root.add_argument(
        "--log", type=Path, default=common.ROOT / ".local/elish-display/transfer-usb.log",
        help="USB console log path (default: %(default)s).",
    )
    root.add_argument(
        "--token-file", "--token", dest="token_file", type=Path,
        default=common.ROOT / ".local/elish-display/debug-token.txt",
        help="TCP debug token file (default: %(default)s).",
    )
    root.add_argument(
        "--policy", type=Path, default=common.POLICY_PATH,
        help="Hot-update policy (default: %(default)s).",
    )
    root.add_argument(
        "--timeout", type=positive_seconds, default=None,
        help="Override the per-command EDB2 timeout in seconds.",
    )
    root.add_argument(
        "--reconnect-timeout", type=positive_seconds, default=15.0,
        help="Bounded reconnect wait after a userland service restart (default: %(default)s).",
    )
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="Fetch and validate real EDB2 hotupdate-status.")
    apply = commands.add_parser(
        "apply", help="Verify a signed package and apply it in one real EDB2 transaction.",
    )
    apply.add_argument(
        "package", type=Path,
        help="Package directory containing manifest.json, manifest.sig and payload.tar.gz.",
    )
    apply.add_argument("--mode", help="Restart mode from the component policy.")
    apply.add_argument(
        "--companion-build", type=Path,
        help="Build record of the installed collector service.",
    )
    apply.add_argument(
        "--companion-binary", type=Path,
        help="Signed binary of the installed collector service.",
    )
    return root


def emit(document, stream=sys.stdout):
    stream.write(json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = status_command(args) if args.command == "status" else apply_command(args)
    except TransferFailure as failure:
        emit(failure.report, sys.stderr)
        return 1
    except KeyboardInterrupt:
        emit({
            "format": "elish-hotupdate-transfer-failure/1",
            "result": "FAILED",
            "stage": args.command,
            "error": "interrupted",
        }, sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, ImportError) as error:
        emit({
            "format": "elish-hotupdate-transfer-failure/1",
            "result": "FAILED",
            "stage": args.command,
            "error": str(error),
        }, sys.stderr)
        return 1
    emit(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
