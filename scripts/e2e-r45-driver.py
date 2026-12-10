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
import zlib


ROOT = Path(__file__).resolve().parents[1]
SPRINT = ROOT / "sprints/20261208/hil-run45-metrics"
HISTORY = SPRINT / "evidence/r45-replay"
RUN36 = ".local/elish-display/mac-night-cache/run36-safari-dcache"
PAGE_EVIDENCE = ".local/r45-watchdog-fail-closed/.local/r45-delivery"
PAGE_BLANK = "r45-diag-900-20261210t0521z/driver-evidence/portrait-before.png"
PAGE_CONTENT = "r45-final-b-900-20261209t1600z/driver-evidence/portrait-before.png"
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


def exchange(client, connection, auth_key, handler, limit=3, timeout=3):
    with connection:
        connection.settimeout(timeout)
        deadline = time.monotonic() + timeout
        hello = client.recv_exact(connection, 20, deadline)
        assert hello[:4] == client.TCP_MAGIC
        client_nonce = hello[4:]
        server_nonce = os.urandom(16)

        def key(label):
            return client.hmac_label(auth_key, label, client_nonce, server_nonce)

        connection.sendall(client.TCP_MAGIC + server_nonce + key(b"srv"))
        assert hmac.compare_digest(client.recv_exact(connection, 32, deadline), key(b"cli"))
        for sequence in range(limit):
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
            outcome = handler(json.loads(payload), connection)
            if outcome is False:
                return
            body = b"loopback" if outcome is True else outcome
            reply = b"RSP " + command_id + b" OK " + base64.b64encode(body)
            encrypted = client.aes256_ctr(key(b"s2c-enc"), sequence, reply)
            connection.sendall(struct.pack(">I", len(encrypted)) + encrypted
                               + client.record_mac(key(b"s2c-mac"), sequence, encrypted))


@contextmanager
def loopback(client, token, expected_connections, handler, limit=3, timeout=3):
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
                    exchange(client, connection, hashlib.sha256(token).digest(), handler, limit, timeout)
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


def load_png_rgb(path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    pos = 8
    idat = bytearray()
    width = height = depth = color = None
    while pos < len(data):
        length, = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, depth, color = struct.unpack(">IIBB", body[:10])
        elif kind == b"IDAT":
            idat.extend(body)
        elif kind == b"IEND":
            break
    assert depth == 8 and color in (2, 6), (depth, color)
    channels = 3 if color == 2 else 4
    stride = width * channels
    raw = zlib.decompress(bytes(idat))
    rgb = bytearray()
    previous = bytearray(stride)
    offset = 0
    for _ in range(height):
        filter_type = raw[offset]
        line = bytearray(raw[offset + 1:offset + 1 + stride])
        offset += 1 + stride
        for index in range(stride):
            left = line[index - channels] if index >= channels else 0
            up = previous[index]
            upper_left = previous[index - channels] if index >= channels else 0
            if filter_type == 1:
                line[index] = (line[index] + left) & 0xFF
            elif filter_type == 2:
                line[index] = (line[index] + up) & 0xFF
            elif filter_type == 3:
                line[index] = (line[index] + (left + up) // 2) & 0xFF
            elif filter_type == 4:
                estimate = left + up - upper_left
                pa, pb, pc = abs(estimate - left), abs(estimate - up), abs(estimate - upper_left)
                nearest = left if pa <= pb and pa <= pc else (up if pb <= pc else upper_left)
                line[index] = (line[index] + nearest) & 0xFF
        for index in range(0, stride, channels):
            rgb.extend(line[index:index + 3])
        previous = line
    return width, height, bytes(rgb)


def escr_payload(width, height, rgb):
    return b"ESCR" + struct.pack(">HHBBHI", width, height, 1, 4, 0, len(rgb)) + zlib.compress(rgb)


def check_page_entry(driver, client, token, token_path, scratch, evidence_root):
    blank = escr_payload(*load_png_rgb(evidence_root / PAGE_BLANK))
    content = escr_payload(*load_png_rgb(evidence_root / PAGE_CONTENT))
    requests = []

    def handle(words, connection):
        requests.append(words[0])
        if words[0] == "screenshot":
            return blank if requests.count("screenshot") <= 2 else content
        return True

    session = driver.DebugSession(client, "127.0.0.1:4822", token_path)
    with loopback(client, token, 1, handle, limit=16, timeout=10):
        session.connect(time.monotonic() + 2)
        driver.open_target_page(session, SimpleNamespace(portrait_open=(1252, 968)), scratch,
                                time.monotonic() + 30)
        session.close()
    assert requests == ["tap", "screenshot", "key", "tap", "screenshot", "key",
                        "tap", "screenshot"], requests
    pages = [scratch / f"entry-{attempt}.png" for attempt in (1, 2, 3)]
    assert all(page.is_file() for page in pages), pages
    assert pages[0].read_bytes() == pages[1].read_bytes()
    assert pages[2].read_bytes() != pages[0].read_bytes()
    return {"requests": requests, "entry_png_bytes": [page.stat().st_size for page in pages]}


def check_confirmation_keep_awake(driver, client, token, token_path):
    taps = []

    def handle(words, connection):
        taps.append(words[0])
        return True

    session = driver.DebugSession(client, "127.0.0.1:4822", token_path)
    read_fd, write_fd = os.pipe()
    saved = driver.sys.stdin
    driver.sys.stdin = os.fdopen(read_fd, "r")
    try:
        with loopback(client, token, 1, handle, limit=16, timeout=10):
            session.connect(time.monotonic() + 2)

            def answer():
                time.sleep(0.8)
                os.write(write_fd, b"yes\n")

            thread = Thread(target=answer, daemon=True)
            thread.start()
            started = time.monotonic()
            driver.confirm_page_step("Verify the target page.", started + 3, session=session,
                                     keep_awake=(800, 20), keep_awake_seconds=0.15)
            waited = time.monotonic() - started
            thread.join(timeout=2)
            session.close()
    finally:
        driver.sys.stdin.close()
        driver.sys.stdin = saved
        os.close(write_fd)
    assert len(taps) >= 3, taps
    assert all(name == "tap" for name in taps), taps
    return {"keep_awake_taps": len(taps), "waited_seconds": round(waited, 3)}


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
    parser.add_argument("--page-evidence-root", type=Path)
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
    page_evidence = args.page_evidence_root or Path(project) / PAGE_EVIDENCE
    for name in (PAGE_BLANK, PAGE_CONTENT):
        if not (page_evidence / name).is_file():
            parser.error(f"{page_evidence / name} is missing; pass --page-evidence-root")
    client = driver.load_client()
    token = os.urandom(32).hex().encode()
    with TemporaryDirectory(prefix="r45-driver-e2e-", dir=ROOT / ".local") as temporary:
        scratch = Path(temporary)
        token_path = scratch / "loopback-token"
        token_path.write_bytes(token)
        transport = check_deadlines(driver, client, token, token_path)
        actions = check_lost_actions(driver, client, token, token_path)
        claim = check_attempt_claim(scratch)
        entry = check_page_entry(driver, client, token, token_path, scratch, page_evidence)
        keep_awake = check_confirmation_keep_awake(driver, client, token, token_path)
    v6 = check_archived_receipt(driver, HISTORY, "win-hil.log", 600)
    delayed = check_archived_receipt(driver, run36, "hil.stdout", 600)
    assert delayed["elapsed_sec"] > delayed["budget_sec"]
    replay = subprocess.run([sys.executable, "-B", ROOT / "scripts/replay-r45-driver.py"],
                            cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert replay.returncode == 1, replay.stderr
    assert not json.loads(replay.stdout)["v6"]["continuous_600_seconds"]
    print(json.dumps({"tcp_elapsed_seconds": transport, "tcp_actions_observed": actions,
                      "claim_exit_codes": claim, "page_entry": entry, "confirmation": keep_awake,
                      "r45_v6": v6, "delayed_run36": delayed,
                      "historical_600s_acceptance_exit": replay.returncode}, sort_keys=True))


if __name__ == "__main__":
    main()
