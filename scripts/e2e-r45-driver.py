import argparse
import base64
import configparser
from contextlib import contextmanager
from datetime import datetime
import hashlib
import hmac
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path, PureWindowsPath
import re
import socket
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SPRINT = ROOT / "sprints/20261208/hil-run45-metrics"
HISTORY = SPRINT / "evidence/r45-replay"
RUN36 = ".local/elish-display/mac-night-cache/run36-safari-dcache"
POINTS = [500, 800, 500, 300]
NAME = "portrait-scroll-600"


def load_driver():
    spec = spec_from_file_location("run45_driver", SPRINT / "build/run45_hil_driver.py")
    driver = module_from_spec(spec)
    spec.loader.exec_module(driver)
    return driver


@contextmanager
def raises(expected):
    try:
        yield
    except expected:
        return
    raise AssertionError(f"expected {expected}")


def exchange(client, connection, auth_key, handler):
    with connection:
        connection.settimeout(3)
        deadline = time.monotonic() + 3
        hello = client.recv_exact(connection, 20, deadline)
        assert hello[:4] == client.TCP_MAGIC
        client_nonce = hello[4:]
        server_nonce = os.urandom(16)

        def key(label):
            return client.hmac_label(auth_key, label, client_nonce, server_nonce)

        connection.sendall(client.TCP_MAGIC + server_nonce + key(b"srv"))
        assert hmac.compare_digest(client.recv_exact(connection, 32, deadline), key(b"cli"))
        for sequence in range(3):
            header = connection.recv(1)
            if not header:
                return
            length, = struct.unpack(">I", header + client.recv_exact(connection, 3, deadline))
            ciphertext = client.recv_exact(connection, length, deadline)
            tag = client.recv_exact(connection, 32, deadline)
            assert hmac.compare_digest(tag, client.record_mac(key(b"c2s-mac"), sequence, ciphertext))
            request = client.aes256_ctr(key(b"c2s-enc"), sequence, ciphertext)
            prefix, command_id, payload = request.split(b" ", 2)
            assert prefix == b"REQ"
            if not handler(json.loads(payload), connection):
                return
            reply = b"RSP " + command_id + b" OK " + base64.b64encode(b"loopback")
            encrypted = client.aes256_ctr(key(b"s2c-enc"), sequence, reply)
            connection.sendall(struct.pack(">I", len(encrypted)) + encrypted
                               + client.record_mac(key(b"s2c-mac"), sequence, encrypted))


@contextmanager
def loopback(client, token, expected_connections, handler):
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", 4822))
        listener.listen()
        listener.settimeout(3)
        errors = []

        def serve():
            try:
                for _ in range(expected_connections):
                    connection, _ = listener.accept()
                    exchange(client, connection, hashlib.sha256(token).digest(), handler)
            except Exception as error:
                errors.append(error)

        thread = Thread(target=serve, daemon=True)
        thread.start()
        try:
            yield
        finally:
            thread.join(timeout=4)
            assert not thread.is_alive()
            if errors:
                raise errors[0]


def check_deadlines(driver, client, token, token_path):
    elapsed = {}
    with socket.socket() as refused:
        refused.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        refused.bind(("127.0.0.1", 4822))
        session = driver.DebugSession(client, "127.0.0.1:4822", token_path)
        started = time.monotonic()
        with raises(driver.DeadlineReached):
            session.connect(started + 0.25)
        elapsed["connection_refused"] = time.monotonic() - started
        assert session.client is None

    for fault, connections in (("read_timeout", 1), ("read_disconnect", 2)):
        requests = []

        def handle(words, connection):
            requests.append(words)
            if fault == "read_timeout" or len(requests) == 2:
                assert connection.recv(1) == b""
            return False

        session = driver.DebugSession(client, "127.0.0.1:4822", token_path)
        with loopback(client, token, connections, handle):
            session.connect(time.monotonic() + 2)
            started = time.monotonic()
            with raises(driver.DeadlineReached):
                session.call("ping", deadline=started + 0.25)
            elapsed[fault] = time.monotonic() - started
            session.close()
        assert requests == [["ping"]] * connections, requests
    assert all(0.23 <= duration < 0.55 for duration in elapsed.values()), elapsed
    return {name: round(seconds, 3) for name, seconds in elapsed.items()}


def check_lost_actions(driver, client, token, token_path):
    results = {}
    for lost, close_acknowledged in (("window-start", True), ("swipe", False), ("window-end", False)):
        requests = []

        def handle(words, connection):
            requests.append(words)
            return words[0] != lost and (words[0] != "window-end" or close_acknowledged)

        session = driver.DebugSession(client, "127.0.0.1:4822", token_path)
        with loopback(client, token, 1 if lost == "window-end" else 2, handle):
            try:
                driver.scroll_window(session, NAME, POINTS, time.monotonic() + 12,
                                     seconds=0.55, close_reserve=1, max_swipe_gap=0.6)
            except driver.CommandLost as error:
                assert str(error).startswith(f"{lost} "), error
                if lost == "swipe":
                    assert any(f"window-end {NAME} failed" in note for note in error.__notes__)
            else:
                raise AssertionError(f"{lost} without acknowledgement passed")
            finally:
                session.close()
        expected = [["window-start", NAME], ["window-end", NAME]]
        if lost != "window-start":
            expected.insert(1, ["swipe", "500", "800", "500", "300", "300"])
        assert requests == expected, requests
        results[lost] = requests
    return results


def check_attempt_claim(scratch):
    command = [sys.executable, "-B", __file__, "--claim-attempt", str(scratch)]
    first = subprocess.run(command, check=True, capture_output=True, text=True)
    second = subprocess.run(command, check=False, capture_output=True, text=True)
    assert first.stdout.strip() == "claimed"
    assert second.returncode != 0 and "FileExistsError" in second.stderr
    return [first.returncode, second.returncode]


def check_archived_receipt(driver, directory, log_name, budget):
    content = (directory / "run-meta.txt").read_text()
    host = (directory / log_name).read_text(errors="replace")
    image = PureWindowsPath(re.search(r"(?m)^image=(.+)$", content)[1])
    lock = datetime.fromisoformat(re.search(r"(?m)^\[(.+?)\] \[hil-lock\] acquired", host)[1])
    boot = datetime.fromisoformat(re.search(r"(?m)^\[(.+?)\] Temporary fastboot boot:", host)[1])
    returned = datetime.fromisoformat(re.search(r"(?m)^\[(.+?)\] Confirmed 551038f4 back in fastboot", host)[1])
    assert lock < boot < returned
    elapsed = driver.validate_run_meta(content, image, returned, lock, budget)
    assert abs((returned - boot).total_seconds() - elapsed) < 1
    for invalid in ("", content.replace("fastboot_back=True", "fastboot_back=False"),
                    content.replace("image=", "image=X"), content + "elapsed_sec=600\n",
                    re.sub(r"(?m)^elapsed_sec=.*", "elapsed_sec=bad", content)):
        with raises((RuntimeError, configparser.Error)):
            driver.validate_run_meta(invalid, image, returned, lock, budget)
    with raises(RuntimeError):
        driver.validate_run_meta(content, image, lock, lock, budget)
    with raises(RuntimeError):
        driver.validate_run_meta(content, image, returned, lock, elapsed + 1)
    with raises(RuntimeError):
        future = re.sub(r"(?m)^elapsed_sec=.*", f"elapsed_sec={elapsed + 60}", content)
        driver.validate_run_meta(future, image, returned, lock, budget)
    return {"lock": lock.isoformat(), "boot": boot.isoformat(), "returned": returned.isoformat(),
            "elapsed_sec": elapsed, "budget_sec": budget}


def main():
    parser = argparse.ArgumentParser(description="Verify R45 recovery with real TCP and archived runner records")
    parser.add_argument("--claim-attempt", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--run36", type=Path)
    args = parser.parse_args()
    driver = load_driver()
    if args.claim_attempt is not None:
        driver.ROOT = args.claim_attempt
        driver.claim_scroll_actions(SimpleNamespace(attempt_id="5982f80d81e440839219465bdf7d8603"))
        print("claimed")
        return
    project = next(line.removeprefix("worktree ") for line in subprocess.check_output(
        ["git", "worktree", "list", "--porcelain"], cwd=ROOT, text=True,
    ).splitlines() if line.startswith("worktree "))
    run36 = args.run36 or Path(project) / RUN36
    client = driver.load_client()
    token = os.urandom(32).hex().encode()
    with TemporaryDirectory(prefix="r45-driver-e2e-", dir=ROOT / ".local") as temporary:
        scratch = Path(temporary)
        token_path = scratch / "loopback-token"
        token_path.write_bytes(token)
        transport = check_deadlines(driver, client, token, token_path)
        actions = check_lost_actions(driver, client, token, token_path)
        claim = check_attempt_claim(scratch)
    v6 = check_archived_receipt(driver, HISTORY, "win-hil.log", 600)
    delayed = check_archived_receipt(driver, run36, "hil.stdout", 600)
    assert delayed["elapsed_sec"] > delayed["budget_sec"]
    replay = subprocess.run([sys.executable, "-B", ROOT / "scripts/replay-r45-driver.py"],
                            cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert replay.returncode == 1, replay.stderr
    assert not json.loads(replay.stdout)["v6"]["continuous_600_seconds"]
    print(json.dumps({"tcp_elapsed_seconds": transport, "tcp_actions_observed": actions,
                      "claim_exit_codes": claim, "r45_v6": v6, "delayed_run36": delayed,
                      "historical_600s_acceptance_exit": replay.returncode}, sort_keys=True))


if __name__ == "__main__":
    main()
