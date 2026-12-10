import argparse
import configparser
from datetime import datetime, timedelta, timezone
import errno
import importlib.util
from itertools import count
from pathlib import Path, PureWindowsPath
import re
import select
import struct
import subprocess
import sys
import time
import zlib


ROOT = Path(__file__).resolve().parents[4]
CLIENT_PATH = ROOT / "sprints/20261130/hil-run27-hotdebug-gfx/elish_dbg.py"
SERIAL = "551038f4"
WATCHDOG_SECONDS = 600
WINDOW_SECONDS = 60
PROBE_TAIL_SECONDS = 10
KEEP_AWAKE_SECONDS = 18
CONNECT_SECONDS = 150
CONNECT_ATTEMPT_SECONDS = 10
SWIPE_INTERVAL_SECONDS = 0.55
SWIPE_MS = 300
SCREENSHOT_SECONDS = 30
PNG_WRITE_SECONDS = 5
UNLOCK_SETTLE_SECONDS = 1
APP_SETTLE_SECONDS = 2
ENTRY_ATTEMPTS = 3
STATUS_BAR_KEEP_AWAKE = (800, 20)
BLANK_TOP_FRACTION = 0.10
BLANK_BOTTOM_FRACTION = 0.04
BLANK_ROW_MIN_FRACTION = 0.01
BLANK_ROW_MIN_PIXELS = 3
BLANK_DEVIATION = 28
BLANK_MIN_ACTIVE_ROWS = 8
START_RESERVE_SECONDS = 10
END_RESERVE_SECONDS = 10
SAFETY_SECONDS = 5
CONTINUOUS_WATCHDOG_SECONDS = 900
CONTINUOUS_WINDOW_SECONDS = 600
CONTINUOUS_BOOT_SECONDS = 200
CONTINUOUS_CLOSE_SECONDS = 25
CONTINUOUS_SAFETY_SECONDS = 75
CONTINUOUS_MAX_SWIPE_GAP_SECONDS = 2 * SWIPE_INTERVAL_SECONDS
MAX_RESPONSE = 4 * 1024 * 1024
READ_ONLY_COMMANDS = frozenset({
    "ping", "screenshot", "klog", "launchd-state", "oslog-query", "ls", "stat", "cat",
})
TRACED_ACTIONS = frozenset({"swipe", "tap", "window-start", "window-end"})
WATCHDOG_LOCK = r"C:\hil-runs\hil.lock"
LOCK_RECORD = re.compile(r"pid=[1-9][0-9]{0,9} image=(\S+) start=(\S+)")
FASTBOOT_RECEIPT_GRACE_SECONDS = 75
RECEIPT_FIELDS = {"serial", "image", "port", "total_bytes", "elapsed_sec", "fastboot_back"}


class DeadlineReached(Exception):
    pass


class CommandLost(OSError):
    pass


class CommandError(RuntimeError):

    def __init__(self, command, detail):
        super().__init__(detail)
        self.command = command
        self.detail = detail


def load_client():
    spec = importlib.util.spec_from_file_location("elish_dbg", CLIENT_PATH)
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    client.MAX_RESPONSE = MAX_RESPONSE
    return client


def inputs():
    parser = argparse.ArgumentParser(description="Measure Run 45 scroll windows within the watchdog budget.")
    parser.add_argument("--continuous-600", action="store_true",
                        help="One portrait window with 600 s of scrolling under a 900 s watchdog")
    parser.add_argument("--tcp", required=True, metavar="IP:4822")
    parser.add_argument("--token-file", required=True, type=Path)
    parser.add_argument("--run-name", required=True, help="Unique Windows watchdog run under C:\\hil-runs")
    parser.add_argument("--attempt-id", required=True)
    parser.add_argument("--portrait-open", required=True, type=int, nargs=2, metavar=("X", "Y"),
                        help="Home Screen icon for the prepared scrollable screen")
    parser.add_argument("--portrait-swipe", required=True, type=int, nargs=4, metavar=("X1", "Y1", "X2", "Y2"))
    parser.add_argument("--landscape-swipe", type=int, nargs=4, metavar=("X1", "Y1", "X2", "Y2"))
    parser.add_argument("--keep-awake", type=int, nargs=2, metavar=("X", "Y"),
                        help="Inert tap in both orientations, in device coordinates")
    parser.add_argument("--verification-png", type=Path, help="Save one scale-4 capture after rotating")
    parser.add_argument("--evidence-dir", required=True, type=Path,
                        help="New directory for page checks and device exit evidence")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", args.run_name):
        parser.error("--run-name must be a single Windows directory name")
    if not re.fullmatch(r"[0-9a-f]{32}", args.attempt_id):
        parser.error("--attempt-id must be the Windows runner's 32-digit hexadecimal ID")
    if args.continuous_600:
        if args.landscape_swipe or args.verification_png:
            parser.error("--continuous-600 only accepts portrait coordinates and no verification PNG")
        if args.portrait_swipe[:2] == args.portrait_swipe[2:]:
            parser.error("--continuous-600 requires distinct swipe endpoints")
        if args.keep_awake is None:
            args.keep_awake = STATUS_BAR_KEEP_AWAKE
    elif not (args.landscape_swipe and args.keep_awake):
        parser.error("the default mode requires --landscape-swipe and --keep-awake")
    for points in (args.portrait_open, args.portrait_swipe, args.landscape_swipe, args.keep_awake):
        if points is None:
            continue
        for x, y in zip(points[::2], points[1::2]):
            if not (0 <= x < 1600 and 0 <= y < 2560):
                parser.error("Device coordinates must fit the 1600 x 2560 touch surface")
    if not sys.stdin.isatty():
        parser.error("A terminal is required to confirm the target page and its response to a swipe")
    args.evidence_dir = args.evidence_dir.resolve()
    if not args.evidence_dir.is_relative_to(ROOT / ".local"):
        parser.error("--evidence-dir must be inside the worktree's .local")
    return args


def win_ps_text(command, *, deadline=None):
    timeout = 10
    if deadline is not None:
        timeout = min(timeout, deadline - time.monotonic())
        if timeout <= 0:
            raise DeadlineReached("Windows watchdog query deadline passed")
    result = subprocess.run(
        [ROOT / "scripts/elish-ssh.sh", "win-ps", command],
        check=False, capture_output=True, text=True, errors="replace", timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError(f"win-ps failed with {result.returncode}: {result.stderr.strip()}")
    return result.stdout.strip()


def win_ps_flag(command, *, deadline=None):
    value = win_ps_text(command, deadline=deadline)
    if value not in ("True", "False"):
        raise RuntimeError(f"Test-Path returned {value!r}")
    return value == "True"


def run_meta_path(args):
    return PureWindowsPath("C:/hil-runs", args.run_name, args.attempt_id, "run-meta.txt")


def validate_run_meta(content, image, written, lock_started, minimum_elapsed):
    meta = configparser.ConfigParser(interpolation=None, delimiters=("=",), comment_prefixes=())
    meta.optionxform = str
    meta.read_string("[watchdog]\n" + content)
    fields = meta["watchdog"]
    if (meta.sections() != ["watchdog"] or meta.defaults() or fields.keys() != RECEIPT_FIELDS
            or fields["serial"] != SERIAL or fields["fastboot_back"] != "True"
            or fields["image"] != str(image)
            or not re.fullmatch(r"(?:COM[0-9]+)?", fields["port"])
            or not re.fullmatch(r"[0-9]{1,19}", fields["total_bytes"])
            or not re.fullmatch(r"[0-9]{1,10}", fields["elapsed_sec"])):
        raise RuntimeError(f"Invalid watchdog Fastboot receipt for {SERIAL} and {image}")
    elapsed = int(fields["elapsed_sec"])
    since_lock = (written - lock_started).total_seconds()
    if elapsed < minimum_elapsed or since_lock < minimum_elapsed:
        raise RuntimeError("Watchdog reported Fastboot before the expected deadline")
    if elapsed > since_lock + 0.5:
        raise RuntimeError("Watchdog elapsed time exceeds the interval from lock to receipt")
    return elapsed


def watchdog_image(args):
    return PureWindowsPath("C:/hil-staging", args.run_name, args.attempt_id, "candidate.img")


def watchdog_origin(args, watchdog_seconds=WATCHDOG_SECONDS):
    record = LOCK_RECORD.fullmatch(win_ps_text(f"Get-Content -LiteralPath '{WATCHDOG_LOCK}' -Raw"))
    if record is None:
        raise ValueError("unrecognized Windows watchdog lock record")
    image, stamp = record.groups()
    if PureWindowsPath(image) != watchdog_image(args):
        raise ValueError("watchdog lock belongs to a different run or attempt")
    started = datetime.fromisoformat(stamp)
    if started.utcoffset() is None:
        raise ValueError("watchdog timestamp must include a UTC offset")
    elapsed = (datetime.now(timezone.utc) - started).total_seconds()
    now = time.monotonic()
    if not 0 <= elapsed < watchdog_seconds:
        raise DeadlineReached("watchdog start is in the future or the run budget has expired")
    return now - elapsed, started


def claim_scroll_actions(args):
    directory = ROOT / ".local/r45-driver-attempts"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / args.attempt_id).mkdir()


def require_budget(reference, seconds, reason):
    remaining = reference - time.monotonic()
    if remaining < seconds:
        raise DeadlineReached(f"{remaining:.1f} s left, {reason} needs {seconds:.1f} s")


class DebugSession:

    def __init__(self, module, tcp, token_file):
        self.module = module
        self.tcp = tcp
        self.token_file = token_file
        self.sequences = count(1)
        self.client = None
        self.reconnects = 0

    def connect(self, deadline):
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise DeadlineReached("Debug connection budget exhausted")
            try:
                client = self.module.EncryptedTcpClient(self.tcp, self.token_file)
                client.connect(min(deadline, time.monotonic() + CONNECT_ATTEMPT_SECONDS))
                self.client = client
                return
            except OSError as error:
                if not isinstance(error, TimeoutError) and error.errno not in (
                    errno.ECONNREFUSED, errno.ECONNRESET, errno.EHOSTDOWN, errno.EHOSTUNREACH, errno.ENETUNREACH,
                ):
                    raise
            time.sleep(max(0.0, min(1.0, deadline - time.monotonic())))

    def close(self):
        if self.client is not None:
            self.client.close()
            self.client = None

    def call(self, *words, deadline):
        payload = list(map(str, words))
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise DeadlineReached(f"Deadline passed before {' '.join(payload)}")
            if self.client is None:
                self.connect(deadline)
            try:
                sequence = next(self.sequences)
                if payload[0] in TRACED_ACTIONS:
                    print(f"debug-request seq={sequence} sent_utc={datetime.now(timezone.utc).isoformat()} "
                          f"command={payload[0]}", flush=True)
                body = bytearray()
                for status, data in self.client.responses(sequence, payload, deadline=deadline):
                    if status == b"ERR":
                        raise CommandError(payload[0], data.decode("utf-8", errors="replace"))
                    body.extend(data)
                    if len(body) > MAX_RESPONSE:
                        raise RuntimeError("Debug response exceeds 4 MiB")
                    if status == b"OK":
                        if payload[0] in TRACED_ACTIONS:
                            print(f"debug-response seq={sequence} ack_utc={datetime.now(timezone.utc).isoformat()}",
                                  flush=True)
                        return body
                raise OSError("Debug connection closed before the final response")
            except OSError as error:
                self.close()
                if payload[0] in READ_ONLY_COMMANDS:
                    self.reconnects += 1
                    print(f"reconnect {self.reconnects} for {' '.join(payload)}", flush=True)
                    continue
                raise CommandLost(f"{' '.join(payload)}: {error}") from error
            except ValueError as error:
                self.close()
                if payload[0] in READ_ONLY_COMMANDS:
                    raise
                raise CommandLost(f"{' '.join(payload)}: {error}") from error


def close_window(session, name, close_by, close_reserve):
    close_deadline = min(close_by, time.monotonic() + close_reserve)
    session.call("window-end", name, deadline=close_deadline)
    require_budget(close_deadline, 0, f"window-end acknowledgement in {name}")


def capture_rgb(session, deadline):
    payload = session.call("screenshot", 4, deadline=deadline)
    if len(payload) < 16 or payload[:4] != b"ESCR":
        raise RuntimeError("Screenshot payload is not ESCR")
    width, height, fmt, scale, _reserved, raw_len = struct.unpack(">HHBBHI", payload[4:16])
    if fmt != 1 or not width or not height or raw_len != width * height * 3:
        raise RuntimeError(f"Unsupported screenshot geometry: {width}x{height} fmt={fmt}")
    rgb = zlib.decompress(payload[16:])
    if len(rgb) != raw_len:
        raise RuntimeError(f"Screenshot size mismatch: {len(rgb)} != {raw_len}")
    return width, height, scale, rgb


def page_active_rows(width, height, rgb):
    top = int(height * BLANK_TOP_FRACTION)
    bottom = int(height * BLANK_BOTTOM_FRACTION)
    stride = width * 3
    step = 6 if width >= 200 else 3
    active = 0
    for y in range(top, height - bottom):
        row = rgb[y * stride:(y + 1) * stride]
        counts = {}
        for offset in range(0, stride, step):
            pixel = row[offset:offset + 3]
            counts[pixel] = counts.get(pixel, 0) + 1
        modal = max(counts, key=counts.get)
        total = sum(counts.values())
        deviation = sum(
            amount for pixel, amount in counts.items()
            if max(abs(pixel[0] - modal[0]), abs(pixel[1] - modal[1]), abs(pixel[2] - modal[2]))
            > BLANK_DEVIATION
        )
        if deviation >= max(BLANK_ROW_MIN_PIXELS, int(total * BLANK_ROW_MIN_FRACTION)):
            active += 1
    return active


def open_target_page(session, args, directory, deadline):
    for attempt in range(1, ENTRY_ATTEMPTS + 1):
        session.call("tap", *args.portrait_open, deadline=deadline)
        time.sleep(APP_SETTLE_SECONDS)
        require_budget(deadline, 0, "target page capture")
        width, height, _scale, rgb = capture_rgb(session, deadline)
        (directory / f"entry-{attempt}.png").write_bytes(
            session.module.encode_png_rgb24(width, height, rgb))
        active = page_active_rows(width, height, rgb)
        print(f"entry-attempt={attempt} active_rows={active}", flush=True)
        if active >= BLANK_MIN_ACTIVE_ROWS:
            return
        require_budget(deadline, UNLOCK_SETTLE_SECONDS + APP_SETTLE_SECONDS, "blank entry retry")
        session.call("key", "home", deadline=deadline)
        time.sleep(UNLOCK_SETTLE_SECONDS)
    raise RuntimeError(
        f"Target entry stayed blank after {ENTRY_ATTEMPTS} attempts; the Home page rendered no launchable content")


def confirm_page_step(prompt, deadline, *, session=None, keep_awake=None,
                      keep_awake_seconds=KEEP_AWAKE_SECONDS):
    print(prompt + " Type yes and press Enter.", flush=True)
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise DeadlineReached("Target page confirmation timed out")
        if select.select([sys.stdin], [], [], min(keep_awake_seconds, remaining))[0]:
            require_budget(deadline, 0, "target page confirmation")
            if sys.stdin.readline().strip() != "yes":
                raise RuntimeError("Target page confirmation declined")
            return
        if session is not None and keep_awake is not None:
            session.call("tap", *keep_awake, deadline=deadline)
            print("keep-awake tap during confirmation", flush=True)


def confirm_scrollable_page(session, directory, orientation, endpoints, deadline, keep_awake=None):
    def screenshot(phase):
        _, _, _, png = session.module.decode_escr_to_png(session.call("screenshot", 4, deadline=deadline))
        require_budget(deadline, 0, "target page capture")
        path = directory / f"{orientation}-{phase}.png"
        path.write_bytes(png)
        return path

    before = screenshot("before")
    confirm_page_step(f"Verify the target page is visible in {before}.", deadline,
                      session=session, keep_awake=keep_awake)
    session.call("swipe", *endpoints, SWIPE_MS, deadline=deadline)
    after = screenshot("after")
    if before.read_bytes() == after.read_bytes():
        raise RuntimeError("The target page did not change after the verification swipe")
    confirm_page_step(f"Verify the target content scrolled between {before} and {after}, and has settled.",
                      deadline, session=session, keep_awake=keep_awake)
    print(f"page-confirmed orientation={orientation}", flush=True)


def scroll_window(session, name, endpoints, end_deadline, *, seconds=WINDOW_SECONDS,
                  close_reserve=END_RESERVE_SECONDS, max_swipe_gap=None):
    require_budget(end_deadline, START_RESERVE_SECONDS + seconds + close_reserve, f"window {name}")
    start_deadline = min(
        time.monotonic() + START_RESERVE_SECONDS, end_deadline - seconds - close_reserve,
    )
    swipes = 0
    needs_close = False
    close_by = end_deadline
    try:
        try:
            session.call("window-start", name, deadline=start_deadline)
        except CommandLost:
            needs_close = True
            raise
        needs_close = True
        started = time.monotonic()
        deadline = started + seconds
        close_by = min(end_deadline, deadline + close_reserve)
        if deadline + close_reserve > end_deadline or (max_swipe_gap is not None and started > start_deadline):
            raise DeadlineReached(f"window {name} started too late for a full {seconds} s sample")
        print(f"window-start {name}", flush=True)
        reverse = [*endpoints[2:], *endpoints[:2]]
        next_swipe = started
        last_swipe = started
        while time.monotonic() < deadline - SWIPE_MS / 1000:
            time.sleep(max(0, next_swipe - time.monotonic()))
            now = time.monotonic()
            if now >= deadline - SWIPE_MS / 1000:
                break
            points = endpoints if swipes % 2 == 0 else reverse
            swipe_deadline = deadline
            if max_swipe_gap is not None:
                require_budget(last_swipe + max_swipe_gap, 0, f"scroll cadence in {name}")
                swipe_deadline = min(deadline, now + max_swipe_gap)
            session.call("swipe", *points, SWIPE_MS, deadline=swipe_deadline)
            if max_swipe_gap is not None:
                require_budget(swipe_deadline, 0, f"swipe acknowledgement in {name}")
            swipes += 1
            last_swipe = now
            next_swipe = max(next_swipe + SWIPE_INTERVAL_SECONDS, time.monotonic())
        time.sleep(max(0, deadline - time.monotonic()))
        if max_swipe_gap is not None:
            require_budget(last_swipe + max_swipe_gap, 0, f"scroll cadence at the end of {name}")
    except BaseException as error:
        if needs_close and time.monotonic() < close_by:
            try:
                close_window(session, name, close_by, close_reserve)
            except Exception as close_error:
                error.add_note(f"window-end {name} failed: {close_error}")
        raise
    close_window(session, name, close_by, close_reserve)
    print(f"window-end {name} swipes={swipes}", flush=True)
    return time.monotonic() - started


def confirm_landscape(session, safe_point, deadline):
    print("Rotate the tablet to landscape, then press Enter when the scrollable screen is ready.", flush=True)
    while time.monotonic() < deadline:
        remaining = deadline - time.monotonic()
        if select.select([sys.stdin], [], [], max(0, min(KEEP_AWAKE_SECONDS, remaining)))[0]:
            if sys.stdin.readline():
                return
            raise RuntimeError("Terminal closed before landscape confirmation")
        if time.monotonic() < deadline:
            session.call("tap", *safe_point, deadline=deadline)
    raise DeadlineReached("Landscape confirmation exceeded the watchdog time budget")


def wait_for_fastboot(args, session, watchdog_at, lock_started, *, minimum_elapsed=0):
    deadline = watchdog_at + FASTBOOT_RECEIPT_GRACE_SECONDS
    watchdog_seconds = minimum_elapsed or WATCHDOG_SECONDS
    latest_write = lock_started + timedelta(seconds=watchdog_seconds + FASTBOOT_RECEIPT_GRACE_SECONDS)
    path = run_meta_path(args)
    next_activity = time.monotonic()
    while time.monotonic() < deadline:
        now = time.monotonic()
        if not minimum_elapsed and next_activity <= now < watchdog_at:
            try:
                session.call("tap", *args.keep_awake, deadline=watchdog_at)
            except DeadlineReached as error:
                print(f"keep-awake tap skipped: {error}", flush=True)
            next_activity = now + KEEP_AWAKE_SECONDS
        if (win_ps_flag(f"Test-Path -LiteralPath '{path}'", deadline=deadline)
                and not win_ps_flag(f"Test-Path -LiteralPath '{WATCHDOG_LOCK}'", deadline=deadline)):
            if minimum_elapsed and time.monotonic() < watchdog_at:
                raise RuntimeError("Watchdog reported Fastboot before the expected deadline")
            content = win_ps_text(f"Get-Content -LiteralPath '{path}' -Raw", deadline=deadline)
            ticks = win_ps_text(
                f"Get-Item -LiteralPath '{path}' | Select-Object -ExpandProperty LastWriteTimeUtc"
                " | Select-Object -ExpandProperty Ticks", deadline=deadline,
            )
            if not re.fullmatch(r"[0-9]{1,19}", ticks):
                raise RuntimeError("Invalid watchdog receipt modification time")
            written = datetime(1, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=int(ticks) // 10)
            if written > latest_write:
                raise RuntimeError("Watchdog receipt modification time exceeds the deadline")
            elapsed = validate_run_meta(content, watchdog_image(args), written, lock_started, minimum_elapsed)
            require_budget(deadline, 0, "watchdog Fastboot receipt")
            print(f"fastboot_back=True serial={SERIAL} elapsed_sec={elapsed} source=windows-runner", flush=True)
            return
        delay = 3
        if not minimum_elapsed and now < watchdog_at:
            delay = min(delay, max(0, next_activity - time.monotonic()))
        time.sleep(max(0, min(delay, deadline - time.monotonic())))
    raise TimeoutError(f"No watchdog Fastboot receipt for {args.run_name}")


def collect_exit_evidence(directory, session, deadline, lock_started):
    directory = directory / "exit-evidence"
    directory.mkdir()
    deadline = min(deadline, time.monotonic() + 22)
    manifest = directory / "collection.log"

    def collect(name, *command, limit=4):
        try:
            output = session.call(*command, deadline=min(deadline, time.monotonic() + limit))
        except (DeadlineReached, OSError, ValueError, RuntimeError) as error:
            with manifest.open("a") as stream:
                print(f"{name} unavailable: {error}", file=stream)
            return None
        (directory / name).write_bytes(output)
        with manifest.open("a") as stream:
            print(f"{name} captured bytes={len(output)}", file=stream)
        return output

    collect("launchd-state.txt", "launchd-state")
    collect("ping.txt", "ping", limit=2)
    collect("klog.txt", "klog", 65536, limit=2)
    collect("unified-log.txt", "oslog-query", 600, "adrenoprobed")
    for owner in ("mobile", "root"):
        source = f"/private/var/{owner}/Library/Logs/CrashReporter"
        listing = collect(f"{owner}-crash-directory.txt", "ls", source, limit=1)
        if listing is None:
            continue
        names = sorted(listing.decode("utf-8", errors="replace").splitlines(), reverse=True)
        for name in names:
            if time.monotonic() >= deadline:
                return
            if not re.fullmatch(r"(?:adrenoprobed|JetsamEvent)[A-Za-z0-9_.-]*\.ips", name):
                continue
            path = f"{source}/{name}"
            stat = collect(f"{owner}-{name}.stat", "stat", path, limit=1)
            if stat is None:
                continue
            size = re.search(rb"\bsize=(\d+)\b", stat)
            mtime = re.search(rb"\bmtime=(\d+)\b", stat)
            if (size is None or mtime is None or not 0 < int(size[1]) <= MAX_RESPONSE
                    or int(mtime[1]) < int(lock_started.timestamp())):
                continue
            with (directory / f"{owner}-{name}.part").open("wb") as report:
                for offset in range(0, int(size[1]), 65536):
                    chunk = collect(f"{owner}-{name}.{offset}.chunk", "cat", path, offset, 65536, limit=1)
                    if chunk is None or len(chunk) != min(65536, int(size[1]) - offset):
                        break
                    report.write(chunk)
            partial = directory / f"{owner}-{name}.part"
            if partial.stat().st_size == int(size[1]):
                partial.rename(directory / f"{owner}-{name}")


def continuous_scroll(args, session, started, watchdog_at):
    tail_by = watchdog_at - CONTINUOUS_SAFETY_SECONDS
    close_reserve = CONTINUOUS_CLOSE_SECONDS - PROBE_TAIL_SECONDS
    close_by = tail_by - PROBE_TAIL_SECONDS
    ready_by = min(started + CONTINUOUS_BOOT_SECONDS, close_by - CONTINUOUS_WINDOW_SECONDS - close_reserve)
    ready_by -= START_RESERVE_SECONDS
    connect_by = ready_by - UNLOCK_SETTLE_SECONDS - APP_SETTLE_SECONDS
    session.connect(connect_by)
    ping = session.call("ping", deadline=connect_by)
    print(f"ping {ping.decode('utf-8', errors='replace')}", flush=True)
    require_budget(connect_by, 0, "portrait setup")
    claim_scroll_actions(args)
    session.call("swipe", 800, 2460, 800, 1040, 400, deadline=connect_by)
    time.sleep(UNLOCK_SETTLE_SECONDS)
    open_target_page(session, args, args.evidence_dir, ready_by)
    confirm_scrollable_page(session, args.evidence_dir, "portrait", args.portrait_swipe, ready_by,
                            keep_awake=args.keep_awake)
    require_budget(ready_by, 0, "start marker reserve")
    elapsed = scroll_window(
        session, "portrait-scroll-600", args.portrait_swipe, close_by,
        seconds=CONTINUOUS_WINDOW_SECONDS, close_reserve=close_reserve,
        max_swipe_gap=CONTINUOUS_MAX_SWIPE_GAP_SECONDS,
    )
    require_budget(tail_by, PROBE_TAIL_SECONDS, "quiescent tail")
    time.sleep(PROBE_TAIL_SECONDS)
    require_budget(tail_by, 0, "watchdog safety margin")
    print(f"continuous_scroll_seconds={CONTINUOUS_WINDOW_SECONDS} "
          f"start_ack_to_end_ack_seconds={elapsed:.3f} quiescent_seconds={PROBE_TAIL_SECONDS}", flush=True)


def main():
    args = inputs()
    watchdog_seconds = CONTINUOUS_WATCHDOG_SECONDS if args.continuous_600 else WATCHDOG_SECONDS
    started, lock_started = watchdog_origin(args, watchdog_seconds)
    watchdog_at = started + watchdog_seconds
    if win_ps_flag(f"Test-Path -LiteralPath '{run_meta_path(args)}'"):
        raise RuntimeError(f"Watchdog receipt already exists for {args.run_name}")
    debug = load_client()
    args.evidence_dir.mkdir(parents=True)
    session = DebugSession(debug, args.tcp, args.token_file)
    try:
        if args.continuous_600:
            try:
                continuous_scroll(args, session, started, watchdog_at)
            finally:
                try:
                    collect_exit_evidence(args.evidence_dir, session,
                                          watchdog_at - CONTINUOUS_SAFETY_SECONDS, lock_started)
                except OSError as error:
                    print(f"exit evidence write failed: {error}", file=sys.stderr)
                session.close()
            wait_for_fastboot(args, session, watchdog_at, lock_started, minimum_elapsed=CONTINUOUS_WATCHDOG_SECONDS)
            return
        session.connect(started + CONNECT_SECONDS)
        ping = session.call("ping", deadline=watchdog_at - PROBE_TAIL_SECONDS - SAFETY_SECONDS)
        print(f"ping {ping.decode('utf-8', errors='replace')}", flush=True)
        window_end = watchdog_at - PROBE_TAIL_SECONDS - SAFETY_SECONDS
        start_by = window_end - START_RESERVE_SECONDS - WINDOW_SECONDS - END_RESERVE_SECONDS
        screenshot_deadline = start_by - (PNG_WRITE_SECONDS if args.verification_png else 0.0)
        landscape_ready_by = screenshot_deadline - (SCREENSHOT_SECONDS if args.verification_png else 0.0)

        claim_scroll_actions(args)
        session.call("swipe", 800, 2460, 800, 1040, 400, deadline=landscape_ready_by)
        time.sleep(1)
        portrait_confirm_by = (
            landscape_ready_by - START_RESERVE_SECONDS - WINDOW_SECONDS - END_RESERVE_SECONDS
        )
        open_target_page(session, args, args.evidence_dir, portrait_confirm_by)
        confirm_scrollable_page(session, args.evidence_dir, "portrait", args.portrait_swipe,
                                portrait_confirm_by, keep_awake=args.keep_awake)
        scroll_window(session, "portrait-scroll", args.portrait_swipe, landscape_ready_by)
        confirm_landscape(session, args.keep_awake, landscape_ready_by)
        confirm_scrollable_page(session, args.evidence_dir, "landscape", args.landscape_swipe, landscape_ready_by,
                                keep_awake=args.keep_awake)
        if args.verification_png:
            require_budget(screenshot_deadline, SCREENSHOT_SECONDS, "verification screenshot")
            _, _, _, png = debug.decode_escr_to_png(
                session.call("screenshot", 4, deadline=screenshot_deadline))
            require_budget(start_by, PNG_WRITE_SECONDS, "verification screenshot write")
            args.verification_png.parent.mkdir(parents=True, exist_ok=True)
            args.verification_png.write_bytes(png)
        scroll_window(session, "landscape-scroll", args.landscape_swipe, window_end)
        time.sleep(max(0.0, min(PROBE_TAIL_SECONDS, watchdog_at - SAFETY_SECONDS - time.monotonic())))
        print(f"quiescent_seconds={PROBE_TAIL_SECONDS}", flush=True)
        wait_for_fastboot(args, session, watchdog_at, lock_started)
    finally:
        session.close()


if __name__ == "__main__":
    main()
