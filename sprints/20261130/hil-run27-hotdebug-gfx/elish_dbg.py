import argparse
import base64
import ctypes
import hashlib
import hmac
import ipaddress
import itertools
import json
import os
from pathlib import Path
import queue
import shlex
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib


START = 0x1E
END = 0x1F
MAGIC = b"EDBG "
TCP_MAGIC = b"EDB2"
MAX_REQUEST = 4096
MAX_TCP_REQUEST = 65536
MAX_RESPONSE = 96 * 1024
VID = 0x1209
PID = 0x0001


# Pure-Python AES-256-CTR fallback for non-macOS hosts (zero external packages).
_SBOX = bytes([
    0x63, 0x7c, 0x77, 0x7b, 0xf2, 0x6b, 0x6f, 0xc5, 0x30, 0x01, 0x67, 0x2b, 0xfe, 0xd7, 0xab, 0x76,
    0xca, 0x82, 0xc9, 0x7d, 0xfa, 0x59, 0x47, 0xf0, 0xad, 0xd4, 0xa2, 0xaf, 0x9c, 0xa4, 0x72, 0xc0,
    0xb7, 0xfd, 0x93, 0x26, 0x36, 0x3f, 0xf7, 0xcc, 0x34, 0xa5, 0xe5, 0xf1, 0x71, 0xd8, 0x31, 0x15,
    0x04, 0xc7, 0x23, 0xc3, 0x18, 0x96, 0x05, 0x9a, 0x07, 0x12, 0x80, 0xe2, 0xeb, 0x27, 0xb2, 0x75,
    0x09, 0x83, 0x2c, 0x1a, 0x1b, 0x6e, 0x5a, 0xa0, 0x52, 0x3b, 0xd6, 0xb3, 0x29, 0xe3, 0x2f, 0x84,
    0x53, 0xd1, 0x00, 0xed, 0x20, 0xfc, 0xb1, 0x5b, 0x6a, 0xcb, 0xbe, 0x39, 0x4a, 0x4c, 0x58, 0xcf,
    0xd0, 0xef, 0xaa, 0xfb, 0x43, 0x4d, 0x33, 0x85, 0x45, 0xf9, 0x02, 0x7f, 0x50, 0x3c, 0x9f, 0xa8,
    0x51, 0xa3, 0x40, 0x8f, 0x92, 0x9d, 0x38, 0xf5, 0xbc, 0xb6, 0xda, 0x21, 0x10, 0xff, 0xf3, 0xd2,
    0xcd, 0x0c, 0x13, 0xec, 0x5f, 0x97, 0x44, 0x17, 0xc4, 0xa7, 0x7e, 0x3d, 0x64, 0x5d, 0x19, 0x73,
    0x60, 0x81, 0x4f, 0xdc, 0x22, 0x2a, 0x90, 0x88, 0x46, 0xee, 0xb8, 0x14, 0xde, 0x5e, 0x0b, 0xdb,
    0xe0, 0x32, 0x3a, 0x0a, 0x49, 0x06, 0x24, 0x5c, 0xc2, 0xd3, 0xac, 0x62, 0x91, 0x95, 0xe4, 0x79,
    0xe7, 0xc8, 0x37, 0x6d, 0x8d, 0xd5, 0x4e, 0xa9, 0x6c, 0x56, 0xf4, 0xea, 0x65, 0x7a, 0xae, 0x08,
    0xba, 0x78, 0x25, 0x2e, 0x1c, 0xa6, 0xb4, 0xc6, 0xe8, 0xdd, 0x74, 0x1f, 0x4b, 0xbd, 0x8b, 0x8a,
    0x70, 0x3e, 0xb5, 0x66, 0x48, 0x03, 0xf6, 0x0e, 0x61, 0x35, 0x57, 0xb9, 0x86, 0xc1, 0x1d, 0x9e,
    0xe1, 0xf8, 0x98, 0x11, 0x69, 0xd9, 0x8e, 0x94, 0x9b, 0x1e, 0x87, 0xe9, 0xce, 0x55, 0x28, 0xdf,
    0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16,
])
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40)


def _xtime(a):
    return ((a << 1) ^ 0x1B) & 0xFF if (a & 0x80) else (a << 1)


def _aes256_expand(key):
    w = [list(key[i:i + 4]) for i in range(0, 32, 4)]
    for i in range(8, 60):
        t = list(w[i - 1])
        if i % 8 == 0:
            t = [_SBOX[t[1]] ^ _RCON[i // 8 - 1], _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
        elif i % 8 == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i - 8][j] ^ t[j] for j in range(4)])
    return [bytes(b for word in w[r * 4:(r + 1) * 4] for b in word) for r in range(15)]


def _aes256_block(rkeys, block):
    s = [block[i] ^ rkeys[0][i] for i in range(16)]
    for r in range(1, 15):
        s = [_SBOX[b] for b in s]
        s = [
            s[0], s[5], s[10], s[15],
            s[4], s[9], s[14], s[3],
            s[8], s[13], s[2], s[7],
            s[12], s[1], s[6], s[11],
        ]
        if r < 14:
            for c in range(0, 16, 4):
                a0, a1, a2, a3 = s[c], s[c + 1], s[c + 2], s[c + 3]
                t = a0 ^ a1 ^ a2 ^ a3
                s[c] = a0 ^ t ^ _xtime(a0 ^ a1)
                s[c + 1] = a1 ^ t ^ _xtime(a1 ^ a2)
                s[c + 2] = a2 ^ t ^ _xtime(a2 ^ a3)
                s[c + 3] = a3 ^ t ^ _xtime(a3 ^ a0)
        rk = rkeys[r]
        s = [s[i] ^ rk[i] for i in range(16)]
    return bytes(s)


def _aes256_ctr_python(key, iv, data):
    rkeys = _aes256_expand(key)
    counter = int.from_bytes(iv, "big")
    out = bytearray(len(data))
    for off in range(0, len(data), 16):
        stream = _aes256_block(rkeys, counter.to_bytes(16, "big"))
        counter = (counter + 1) & ((1 << 128) - 1)
        chunk = data[off:off + 16]
        for i, b in enumerate(chunk):
            out[off + i] = b ^ stream[i]
    return bytes(out)


_CC_LIB = None


def _load_commoncrypto():
    global _CC_LIB
    if _CC_LIB is not None:
        return _CC_LIB
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    ref_t = ctypes.c_void_p
    lib.CCCryptorCreateWithMode.argtypes = [
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
        ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_uint32,
        ctypes.POINTER(ref_t),
    ]
    lib.CCCryptorCreateWithMode.restype = ctypes.c_int32
    lib.CCCryptorUpdate.argtypes = [
        ref_t, ctypes.c_void_p, ctypes.c_size_t,
        ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t),
    ]
    lib.CCCryptorUpdate.restype = ctypes.c_int32
    lib.CCCryptorRelease.argtypes = [ref_t]
    lib.CCCryptorRelease.restype = ctypes.c_int32
    _CC_LIB = lib
    return lib


def _aes256_ctr_darwin(key, iv, data):
    lib = _load_commoncrypto()
    ref = ctypes.c_void_p()
    # kCCEncrypt=0, kCCModeCTR=4, kCCAlgorithmAES=0, ccNoPadding=0, kCCModeOptionCTR_BE=2
    rc = lib.CCCryptorCreateWithMode(0, 4, 0, 0, iv, key, 32, None, 0, 0, 2, ctypes.byref(ref))
    if rc != 0:
        raise OSError(f"CCCryptorCreateWithMode failed: {rc}")
    try:
        out = ctypes.create_string_buffer(len(data))
        moved = ctypes.c_size_t(0)
        rc = lib.CCCryptorUpdate(ref, data, len(data), out, len(data), ctypes.byref(moved))
        if rc != 0 or moved.value != len(data):
            raise OSError(f"CCCryptorUpdate failed: {rc}")
        return out.raw
    finally:
        lib.CCCryptorRelease(ref)


def aes256_ctr(key, seq, data):
    if len(key) != 32:
        raise ValueError("AES-256 key must be 32 bytes")
    iv = struct.pack(">QII", seq, 0, 0)
    if sys.platform == "darwin":
        return _aes256_ctr_darwin(key, iv, data)
    return _aes256_ctr_python(key, iv, data)


def hmac_label(auth_key, label, client_nonce, server_nonce):
    return hmac.new(auth_key, label + client_nonce + server_nonce, hashlib.sha256).digest()


def record_mac(mac_key, seq, ciphertext):
    header = struct.pack(">QI", seq, len(ciphertext))
    return hmac.new(mac_key, header + ciphertext, hashlib.sha256).digest()


def deadline_timeout(deadline, limit):
    if deadline is None:
        return limit
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Debug deadline reached")
    return min(limit, remaining)


def recv_exact(sock, length, deadline=None, limit=40.0):
    buf = bytearray()
    while len(buf) < length:
        if deadline is not None:
            sock.settimeout(deadline_timeout(deadline, limit))
        chunk = sock.recv(length - len(buf))
        if not chunk:
            raise OSError("TCP connection closed prematurely")
        buf.extend(chunk)
    return bytes(buf)


def repository():
    return next(
        (path for path in Path(__file__).resolve().parents
         if (path / ".local/elish-display").is_dir()),
        None,
    )


def request_bytes(sequence, arguments, limit=MAX_REQUEST):
    arguments = json.dumps(arguments, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    body = b"REQ " + str(sequence).encode() + b" " + arguments
    if len(body) + len(MAGIC) > limit:
        raise ValueError(f"Command exceeds {limit} bytes")
    return body


def decode_response(body):
    prefix, sequence, status, encoded = body.rstrip(b"\n").split(b" ", 3)
    if prefix != b"RSP" or status not in (b"DATA", b"OK", b"ERR"):
        raise ValueError("Invalid debug response")
    return int(sequence), status, base64.b64decode(encoded, validate=True)


def encode_png_rgb24(width, height, rgb_bytes):
    expected = width * height * 3
    if len(rgb_bytes) != expected:
        raise ValueError(f"Unexpected RGB24 size: got {len(rgb_bytes)}, expected {expected}")

    def chunk(kind, data):
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    stride = width * 3
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        raw_rows.extend(rgb_bytes[y * stride:(y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def decode_escr_to_png(payload):
    if len(payload) < 16 or payload[:4] != b"ESCR":
        raise ValueError("Invalid screenshot payload header")
    width, height, fmt, scale, _reserved, raw_len = struct.unpack(">HHBBHI", payload[4:16])
    if fmt != 1 or not width or not height or raw_len != width * height * 3:
        raise ValueError(f"Unsupported screenshot geometry: {width}x{height} fmt={fmt}")
    rgb = zlib.decompress(payload[16:])
    if len(rgb) != raw_len:
        raise ValueError(f"Decompressed screenshot size mismatch: {len(rgb)} != {raw_len}")
    return width, height, scale, encode_png_rgb24(width, height, rgb)


def command_timeout(arguments):
    if not arguments:
        return 40.0
    if arguments[0] == 'ls-install':
        return 360.0
    if arguments[0] == 'sha256':
        return 180.0
    if arguments[0] == "oslog-query":
        return 30.0
    if arguments[0] == "oslog-stream" and len(arguments) >= 2:
        try:
            seconds = int(arguments[1])
            if seconds > 0:
                return float(seconds + 15)
        except ValueError:
            pass
    return 40.0


def ax_command(arguments):
    parser = argparse.ArgumentParser(prog="ax", allow_abbrev=False,
        description="Query the foreground accessibility tree. All selectors require exact matches.",
        epilog="Use ax close after the last action. Input replaces the current text.")
    parser.add_argument("operation", choices=("status", "tree", "find", "press", "input", "scroll", "close"))
    parser.add_argument("argument", nargs="?", help="input text or scroll direction (up, down, left, right)")
    for name in ("bundle", "ref", "identifier", "label", "value", "type"):
        parser.add_argument("--" + name)
    for name in ("selected", "enabled", "editing", "visible"):
        parser.add_argument("--" + name, choices=("true", "false"))
    parser.add_argument("-o", "--output", type=Path, help="save the JSON response")
    options = vars(parser.parse_intermixed_args(arguments))
    operation = options.pop("operation")
    argument = options.pop("argument")
    output = options.pop("output")
    selector = {key: value for key, value in options.items() if value is not None}
    for key in ("selected", "enabled", "editing", "visible"):
        if key in selector:
            selector[key] = selector[key] == "true"
    if operation in ("status", "close") and selector:
        raise ValueError("ax status and close take no selectors")
    if operation == "tree" and selector.keys() - {"bundle"}:
        raise ValueError("Use ax find to filter controls")
    if operation in ("find", "press", "scroll", "input") and not selector.keys() - {"bundle"}:
        raise ValueError("Provide an AX selector such as --identifier, --label or --ref")
    if (operation in ("scroll", "input")) != (argument is not None):
        raise ValueError("ax scroll requires a direction, ax input requires text")
    if operation == "scroll" and argument not in ("up", "down", "left", "right"):
        raise ValueError("Expected up, down, left or right")
    wire = ["ax", operation]
    if selector:
        wire.append(json.dumps(selector, ensure_ascii=False, separators=(",", ":")))
    if argument is not None:
        wire.append(argument)
    return wire, output


def ax_response(responses, operation):
    raw = bytearray()
    for status, data in responses:
        if status == b"ERR":
            yield status, data
            return
        raw.extend(data)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("AX response exceeds 2 MiB")
        if status == b"OK":
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError("Invalid AX response")
            if operation in ("tree", "find"):
                nodes = result.get("nodes")
                if not isinstance(nodes, list) or result.get("count") != len(nodes):
                    raise ValueError("Incomplete AX nodes")
                for index, node in enumerate(nodes):
                    if not isinstance(node, dict) or not node.get("ref"):
                        raise ValueError("Invalid AX node")
                    if operation == "tree" and (node.get("index") != index or
                            not isinstance(node.get("parent"), int) or
                            not (-1 if index == 0 else 0) <= node["parent"] < index):
                        raise ValueError("Invalid AX hierarchy")
            yield status, bytes(raw)
            return
    raise OSError("Incomplete AX response")


def rewrite_cli_command(arguments):
    if not arguments:
        return arguments, None
    cmd = arguments[0]
    if cmd == "ax":
        return ax_command(arguments[1:])
    if cmd == "key":
        if len(arguments) not in (2, 3) or arguments[1] not in ("home", "power", "volup", "voldown"):
            raise ValueError("key requires <home|power|volup|voldown> [hold_ms]")
        return arguments, None
    if cmd == "cat":
        for index, option in enumerate(arguments[2:], start=2):
            if option in ("-o", "--output"):
                if index > 4 or index != len(arguments) - 2:
                    raise ValueError("cat requires <path> [offset [limit]] [-o <file>]")
                return arguments[:index], Path(arguments[index + 1])
        return arguments, None
    if cmd not in ("screenshot", "screenshot-crop"):
        return arguments, None
    output_path = None
    scale = None
    crop = None
    positional = []
    i = 1
    while i < len(arguments):
        tok = arguments[i]
        if tok in ("-o", "--output"):
            if i + 1 >= len(arguments):
                raise ValueError(f"{tok} requires an output PNG path")
            output_path = Path(arguments[i + 1])
            i += 2
        elif tok == "--scale":
            if i + 1 >= len(arguments):
                raise ValueError("--scale requires 2 or 4")
            scale = arguments[i + 1]
            i += 2
        elif tok == "--crop":
            if i + 1 >= len(arguments):
                raise ValueError("--crop requires x,y,w,h")
            crop = arguments[i + 1]
            i += 2
        else:
            positional.append(tok)
            i += 1
    if output_path is None:
        raise ValueError(f"{cmd} requires -o <output.png>")
    if cmd == "screenshot-crop":
        if len(positional) != 4 or scale is not None or crop is not None:
            raise ValueError("screenshot-crop requires <x> <y> <w> <h> -o <file.png>")
        return ["screenshot-crop", *positional], output_path
    if crop is not None:
        if scale is not None or positional:
            raise ValueError("--crop cannot be combined with --scale or positional args")
        parts = crop.split(",")
        if len(parts) != 4:
            raise ValueError("--crop requires x,y,w,h")
        return ["screenshot-crop", *parts], output_path
    if len(positional) > 1 or (scale is not None and positional):
        raise ValueError("screenshot accepts at most one scale (2 or 4)")
    chosen = scale or (positional[0] if positional else None)
    return (["screenshot", chosen] if chosen is not None else ["screenshot"]), output_path


def display(responses, output_path=None, *, raw_file=False):
    if output_path is not None:
        raw = bytearray()
        for status, data in responses:
            if status == b"ERR":
                sys.stderr.buffer.write(data)
                if not data.endswith(b"\n"):
                    sys.stderr.buffer.write(b"\n")
                sys.stderr.buffer.flush()
                return 1
            raw.extend(data)
            if status == b"OK":
                if raw_file:
                    payload = raw
                    summary = f"{len(raw)} bytes"
                else:
                    width, height, scale, payload = decode_escr_to_png(bytes(raw))
                    summary = f"{width}x{height}, scale={scale}, {len(payload)} bytes"
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(payload)
                print(f"Saved {output_path} ({summary})")
                return 0
        raise OSError("Debug connection closed before the final response")

    ends_with_newline = True
    for status, data in responses:
        stream = sys.stderr.buffer if status == b"ERR" else sys.stdout.buffer
        stream.write(data)
        stream.flush()
        if data:
            ends_with_newline = data.endswith(b"\n")
        if status == b"ERR":
            if not ends_with_newline:
                print(file=sys.stderr)
            return 1
        if status == b"OK":
            if sys.stdout.isatty() and not ends_with_newline:
                print()
            return 0
    raise OSError("Debug connection closed before the final response")


class EncryptedTcpClient:
    def __init__(self, target, token_path):
        address, separator, port = target.rpartition(":")
        if not separator or port != "4822":
            raise ValueError("--tcp requires <tablet-ip>:4822")
        self.address = str(ipaddress.IPv4Address(address))
        self.port = int(port)
        token = token_path.read_bytes().rstrip(b"\r\n")
        if not 32 <= len(token) <= 128 or any(byte < 33 or byte >= 127 for byte in token):
            raise ValueError("Invalid debug token file")
        self.auth_key = hashlib.sha256(token).digest()
        self.sock = None
        self.transport = None
        self.c2s_enc = self.c2s_mac = self.s2c_enc = self.s2c_mac = b""
        self.tx_seq = 0
        self.rx_seq = 0

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            finally:
                self.sock = None
        if self.transport is not None:
            if self.transport.poll() is None:
                self.transport.terminate()
            self.transport.wait(timeout=2)
            self.transport = None

    def connect(self, deadline=None):
        if deadline is None:
            deadline = time.monotonic() + 40.0
        timeout = deadline_timeout(deadline, 40.0)
        if sys.platform == 'darwin' and not ipaddress.ip_address(self.address).is_loopback:
            sock, peer = socket.socketpair()
            try:
                with peer:
                    self.transport = subprocess.Popen(['/usr/bin/nc', '-n', '-G', '5', self.address, str(self.port)],
                                                      stdin=peer, stdout=peer)
                self.handshake(sock, deadline)
            except BaseException:
                sock.close()
                self.close()
                raise
        else:
            sock = socket.create_connection((self.address, self.port), timeout=min(5.0, timeout))
            self.handshake(sock, deadline)

    def handshake(self, sock, deadline):
        try:
            timeout = deadline_timeout(deadline, 40.0)
            sock.settimeout(timeout)
            client_nonce = os.urandom(16)
            sock.sendall(TCP_MAGIC + client_nonce)
            server_hello = recv_exact(sock, 52, deadline, timeout)
            if server_hello[:4] != TCP_MAGIC:
                raise OSError("Invalid TCP debug server handshake magic")
            server_nonce = server_hello[4:20]
            server_mac = server_hello[20:52]
            expected_srv = hmac_label(self.auth_key, b"srv", client_nonce, server_nonce)
            if not hmac.compare_digest(server_mac, expected_srv):
                raise OSError("Tablet mutual authentication failed")
            client_mac = hmac_label(self.auth_key, b"cli", client_nonce, server_nonce)
            sock.settimeout(deadline_timeout(deadline, timeout))
            sock.sendall(client_mac)
            self.c2s_enc = hmac_label(self.auth_key, b"c2s-enc", client_nonce, server_nonce)
            self.c2s_mac = hmac_label(self.auth_key, b"c2s-mac", client_nonce, server_nonce)
            self.s2c_enc = hmac_label(self.auth_key, b"s2c-enc", client_nonce, server_nonce)
            self.s2c_mac = hmac_label(self.auth_key, b"s2c-mac", client_nonce, server_nonce)
            self.tx_seq = 0
            self.rx_seq = 0
            self.sock = sock
        except Exception:
            sock.close()
            raise

    def send_record(self, plaintext, deadline=None, limit=40.0):
        if not 1 <= len(plaintext) <= MAX_TCP_REQUEST:
            raise ValueError("TCP plaintext out of bounds")
        ciphertext = aes256_ctr(self.c2s_enc, self.tx_seq, plaintext)
        tag = record_mac(self.c2s_mac, self.tx_seq, ciphertext)
        self.tx_seq += 1
        if deadline is not None:
            self.sock.settimeout(deadline_timeout(deadline, limit))
        self.sock.sendall(struct.pack(">I", len(ciphertext)) + ciphertext + tag)

    def recv_record(self, deadline=None, limit=40.0):
        length, = struct.unpack(">I", recv_exact(self.sock, 4, deadline, limit))
        if not 1 <= length <= MAX_RESPONSE:
            raise OSError("Invalid encrypted TCP record length")
        ciphertext = recv_exact(self.sock, length, deadline, limit)
        tag = recv_exact(self.sock, 32, deadline, limit)
        expected = record_mac(self.s2c_mac, self.rx_seq, ciphertext)
        if not hmac.compare_digest(tag, expected):
            raise OSError("TCP response MAC verification failed")
        plaintext = aes256_ctr(self.s2c_enc, self.rx_seq, ciphertext)
        self.rx_seq += 1
        return plaintext

    def responses(self, sequence, arguments, deadline=None):
        if deadline is None:
            deadline = time.monotonic() + command_timeout(arguments)
        limit = deadline_timeout(deadline, float('inf'))
        if self.sock is None:
            self.connect(deadline)
        try:
            self.sock.settimeout(deadline_timeout(deadline, limit))
            self.send_record(request_bytes(sequence, arguments), deadline, limit)
            while True:
                line = self.recv_record(deadline, limit)
                received, status, data = decode_response(line)
                if received != sequence:
                    raise OSError("Unexpected TCP response sequence")
                deadline_timeout(deadline, limit)
                yield status, data
                if status != b"DATA":
                    return
        except OSError:
            self.close()
            raise


class SerialFrames:
    def __init__(self, console):
        self.console = console
        self.frame = None

    def feed(self, data):
        plain = bytearray()
        responses = []
        for byte in data:
            if byte == START:
                self.frame = bytearray()
            elif byte == END:
                if self.frame and self.frame.startswith(MAGIC):
                    try:
                        responses.append(decode_response(self.frame[len(MAGIC):]))
                    except ValueError:
                        pass
                self.frame = None
            elif self.frame is None:
                plain.append(byte)
            elif len(self.frame) < MAX_RESPONSE:
                self.frame.append(byte)
        self.console.write(plain)
        return responses


class SerialClient:
    def __init__(self, serial, list_ports, log, port):
        self.serial = serial
        self.list_ports = list_ports
        self.log = log
        self.port = port
        self.first_open = None
        self.ready = threading.Event()
        self.stop = threading.Event()
        self.commands = queue.Queue(maxsize=1)
        self.thread = threading.Thread(target=self.connect, name="elish-cdc")

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exception):
        self.stop.set()
        self.thread.join()

    @staticmethod
    def send(port, sequence, arguments):
        frame = bytes([START]) + MAGIC + request_bytes(sequence, arguments) + bytes([END])
        if port.write(frame) != len(frame):
            raise OSError("Incomplete CDC write")

    def connected(self, port, console):
        frames = SerialFrames(console)
        pending = None
        next_ping = 0.0
        waiting_since = None
        expires = 0.0
        reason = "CDC disconnected. A command already sent may have taken effect."
        try:
            while not self.stop.is_set():
                now = time.monotonic()
                if pending is None and self.ready.is_set():
                    try:
                        pending = self.commands.get_nowait()
                    except queue.Empty:
                        pass
                    if pending is not None:
                        sequence, arguments, replies, timeout, deadline = pending
                        now = time.monotonic()
                        if deadline is not None and now >= deadline:
                            replies.put(TimeoutError('CDC deadline reached before sending'))
                            pending = None
                            continue
                        expires = deadline if deadline is not None else now + timeout
                        self.send(port, sequence, arguments)
                if pending is None and now >= next_ping:
                    self.send(port, 0, ["ping"])
                    next_ping = now + 0.5
                    if waiting_since is None:
                        waiting_since = now
                if pending is None and waiting_since is not None and now - waiting_since >= 1.5:
                    break
                if pending is not None and now >= expires:
                    reason = "CDC response timed out. The command may have taken effect."
                    break
                data = port.read(max(1, min(port.in_waiting, 4096)))
                for sequence, status, payload in frames.feed(data):
                    if sequence == 0 and status == b"OK" and payload.startswith(b"pong "):
                        waiting_since = None
                        self.ready.set()
                    if pending is not None and sequence == pending[0]:
                        pending[2].put((status, payload))
                        if status != b"DATA":
                            pending = None
                            waiting_since = None
                        elif pending[4] is None:
                            expires = time.monotonic() + pending[3]
        finally:
            self.ready.clear()
            if pending is not None:
                pending[2].put(OSError(reason))
            try:
                waiting = self.commands.get_nowait()
            except queue.Empty:
                pass
            else:
                waiting[2].put(OSError("CDC disconnected before sending the command"))

    def open_port(self, device, console):
        port_type = self.serial.Serial
        if sys.platform == "darwin" and self.first_open is None and console.tell() == 0:
            class BootSerial(port_type):
                def _reset_input_buffer(port):
                    if port.is_open:
                        return super()._reset_input_buffer()
                    # CDC 枚举后即发送启动日志，pySerial 的首次 TCIFLUSH 会丢弃这一段。
                    self.first_open = {"device": device, "host_ns": time.monotonic_ns(),
                                       "pending_bytes": port.in_waiting}
            port_type = BootSerial
        return port_type(device, 115200, timeout=0.05, write_timeout=0.25)

    def connect(self):
        with self.log.open("ab", buffering=0) as console:
            while not self.stop.is_set():
                devices = [
                    port.device for port in self.list_ports.comports()
                    if (port.vid, port.pid) == (VID, PID)
                ]
                if self.port in devices:
                    devices = [self.port]
                if len(devices) == 1:
                    try:
                        with self.open_port(devices[0], console) as port:
                            self.connected(port, console)
                    except OSError:
                        pass
                self.stop.wait(0.2)

    def responses(self, sequence, arguments, deadline=None):
        request_bytes(sequence, arguments)
        if not self.ready.wait(deadline_timeout(deadline, 10)):
            raise OSError("No VID_1209&PID_0001 CDC device answered ping")
        timeout = command_timeout(arguments)
        responses = queue.Queue()
        try:
            self.commands.put((sequence, arguments, responses, timeout, deadline), timeout=deadline_timeout(deadline, 1))
        except queue.Full as error:
            raise TimeoutError('CDC command queue is busy') from error
        while True:
            try:
                remaining = timeout + 1.0 if deadline is None else deadline_timeout(deadline, float('inf'))
                reply = responses.get(timeout=remaining)
            except queue.Empty as error:
                raise TimeoutError("CDC command timed out. The command may have taken effect.") from error
            if isinstance(reply, OSError):
                raise reply
            deadline_timeout(deadline, timeout)
            yield reply
            if reply[0] != b"DATA":
                return


def run_commands(request, send):
    sequences = itertools.count(1)

    def run(wire_args, output_path):
        responses = send(next(sequences), wire_args)
        if wire_args[0] == "ax":
            responses = ax_response(responses, wire_args[1])
        return display(responses, output_path, raw_file=wire_args[0] in ("cat", "ax"))

    if request:
        return run(*request)
    while True:
        try:
            command = shlex.split(input("elish> "))
        except EOFError:
            return 0
        except ValueError as error:
            print(error, file=sys.stderr)
            continue
        if command in (["exit"], ["quit"]):
            return 0
        if command:
            try:
                run(*rewrite_cli_command(command))
            except SystemExit:
                continue
            except (OSError, ValueError) as error:
                print(error, file=sys.stderr)


def self_test():
    # 1. NIST SP 800-38A F.5.5 AES-256-CTR vector (CommonCrypto + pure-Python parity)
    key = bytes.fromhex("603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4")
    iv = bytes.fromhex("f0f1f2f3f4f5f6f7f8f9fafbfcfdfeff")
    pt = bytes.fromhex("6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e51")
    exp = bytes.fromhex("601ec313775789a5b7a7f504bbf3d228f443e3ca4d62b59aca84e990cacaf5c5")
    assert _aes256_ctr_python(key, iv, pt) == exp
    if sys.platform == "darwin":
        assert _aes256_ctr_darwin(key, iv, pt) == exp
    for seq in (0, 1, 42):
        sample = os.urandom(97)
        ct = aes256_ctr(key, seq, sample)
        assert ct == _aes256_ctr_python(key, struct.pack(">QII", seq, 0, 0), sample)
        assert aes256_ctr(key, seq, ct) == sample

    # 2. Loopback mutual-auth + Encrypt-then-MAC + tamper rejection
    import tempfile
    test_token = b"test-only-ephemeral-token-0123456789abcdef"
    auth_key = hashlib.sha256(test_token).digest()

    def mock_server(listener, bad_srv_mac=False, tamper_rsp=False):
        conn, _ = listener.accept()
        with conn:
            conn.settimeout(5)
            hello = recv_exact(conn, 20)
            assert hello[:4] == TCP_MAGIC
            c_nonce = hello[4:20]
            s_nonce = os.urandom(16)
            s_mac = bytearray(hmac_label(auth_key, b"srv", c_nonce, s_nonce))
            if bad_srv_mac:
                s_mac[0] ^= 0xFF
            conn.sendall(TCP_MAGIC + s_nonce + bytes(s_mac))
            if bad_srv_mac:
                return
            c_mac = recv_exact(conn, 32)
            assert hmac.compare_digest(c_mac, hmac_label(auth_key, b"cli", c_nonce, s_nonce))
            c2s_enc = hmac_label(auth_key, b"c2s-enc", c_nonce, s_nonce)
            c2s_mac = hmac_label(auth_key, b"c2s-mac", c_nonce, s_nonce)
            s2c_enc = hmac_label(auth_key, b"s2c-enc", c_nonce, s_nonce)
            s2c_mac = hmac_label(auth_key, b"s2c-mac", c_nonce, s_nonce)
            length, = struct.unpack(">I", recv_exact(conn, 4))
            ct = recv_exact(conn, length)
            tag = recv_exact(conn, 32)
            assert hmac.compare_digest(tag, record_mac(c2s_mac, 0, ct))
            req = aes256_ctr(c2s_enc, 0, ct)
            assert req == b'REQ 1 ["ping"]'
            rsp = b"RSP 1 OK " + base64.b64encode(b"pong ok")
            rsp_ct = bytearray(aes256_ctr(s2c_enc, 0, rsp))
            rsp_tag = record_mac(s2c_mac, 0, bytes(rsp_ct))
            if tamper_rsp:
                rsp_ct[0] ^= 0x01
            conn.sendall(struct.pack(">I", len(rsp_ct)) + bytes(rsp_ct) + rsp_tag)

    with tempfile.TemporaryDirectory() as tmp:
        tok_path = Path(tmp) / "tok.txt"
        tok_path.write_bytes(test_token + b"\n")
        for mode in ("ok", "bad_srv_mac", "tamper_rsp"):
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            port = srv.getsockname()[1]
            t = threading.Thread(
                target=mock_server,
                args=(srv, mode == "bad_srv_mac", mode == "tamper_rsp"),
                daemon=True,
            )
            t.start()
            client = EncryptedTcpClient("127.0.0.1:4822", tok_path)
            client.port = port
            try:
                with client:
                    replies = list(client.responses(1, ["ping"]))
                assert mode == "ok" and replies == [(b"OK", b"pong ok")]
            except OSError:
                assert mode != "ok"
            finally:
                t.join(timeout=3)
                srv.close()

    # 3. SerialFrames + ESCR -> PNG + CLI rewrite
    import io
    console = io.BytesIO()
    sf = SerialFrames(console)
    frame = bytes([START]) + MAGIC + b"RSP 7 OK " + base64.b64encode(b"hello") + bytes([END])
    got = sf.feed(b"log1\n" + frame + b"log2\n")
    assert console.getvalue() == b"log1\nlog2\n" and got == [(7, b"OK", b"hello")]

    rgb = bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255])
    escr = b"ESCR" + struct.pack(">HHBBHI", 2, 2, 1, 4, 0, len(rgb)) + zlib.compress(rgb)
    w, h, sc, png = decode_escr_to_png(escr)
    assert (w, h, sc) == (2, 2, 4) and png[:8] == b"\x89PNG\r\n\x1a\n" and b"IHDR" in png and b"IEND" in png
    assert rewrite_cli_command(["screenshot", "--scale", "2", "-o", "a.png"]) == (["screenshot", "2"], Path("a.png"))
    assert rewrite_cli_command(["screenshot", "--crop", "10,20,100,200", "-o", "b.png"]) == (
        ["screenshot-crop", "10", "20", "100", "200"], Path("b.png")
    )
    assert rewrite_cli_command(["key", "home"]) == (["key", "home"], None)
    assert command_timeout(["oslog-query", "60"]) == 30.0
    assert command_timeout(["oslog-stream", "30"]) == 45.0
    print("PASS elish_dbg.py self-test (NIST AES-256-CTR, mutual auth, EtM tamper rejection, SerialFrames, PNG)")
    return 0


def main():
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    parser = argparse.ArgumentParser(
        description="Run 27 Elish diagnostics",
        epilog="cat <path> [offset [limit]] [-o <file>] | ax --help",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--usb", action="store_true", help="Discover CDC on this Mac or Windows host")
    mode.add_argument("--tcp", metavar="IP:4822", help="Connect to the tablet over Wi-Fi")
    parser.add_argument("--port", help="Prefer this local CDC device when several match")
    parser.add_argument("--log", type=Path, help="Append the USB console to this file")
    parser.add_argument("--token-file", type=Path, help="Path to the local TCP token file")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    root = repository()
    try:
        request = rewrite_cli_command(args.command) if args.command else None
        if args.tcp:
            token = args.token_file or (root / ".local/elish-display/debug-token.txt" if root else None)
            if token is None:
                parser.error("TCP requires --token-file outside the repository")
            with EncryptedTcpClient(args.tcp, token) as client:
                return run_commands(request, client.responses)

        import serial
        from serial.tools import list_ports

        log = args.log
        if log is None:
            log = (root / ".local/elish-display/sprint-20261130/hil-run27-hotdebug-gfx/COM12.log"
                   if root and sys.platform != "win32" else Path.home() / ".elish-debug/COM12.log")
        if sys.platform == "win32" and log.resolve().drive.casefold() != "c:":
            parser.error("The CDC log must be on C: on Windows")
        log.parent.mkdir(parents=True, exist_ok=True)
        log.touch()
        with SerialClient(serial, list_ports, log, args.port) as client:
            return run_commands(request, client.responses)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
