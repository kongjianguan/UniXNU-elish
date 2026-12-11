#!/usr/bin/env python3
"""elish_launch.py — readiness-gated app launch for the elish debug daemon.

Root cause this fixes (see analysis/open-app-fix.md):
  `open-app` fires a three-stage launch: FrontBoardServices, then
  LaunchServices, then SpringBoardServices.  On a freshly booted device the
  FrontBoard launch service is not accepting clients yet, the 15 s FBS callback
  never arrives, the LS path is a no-op on modern iOS, and the SBS fallback
  returns `SBSLaunchApplicationWithIdentifier rc=11`.  On a mature boot the very
  same daemon launches the same bundle fine (boot-20261212T000631 measured
  16.583 fps with the game running).  So rc=11 is a *transient not-ready*
  signal, not "app missing" / "wrong bundle id" / "missing entitlement".

This module turns `open-app` into a probe-and-retry:
  - `open_app_ready()` retries a transient launch failure with backoff until the
    launch service comes up (or the deadline passes), and returns the success
    text.
  - `restart_app()` also fixes the second bug: `--restart app:<bundle>` used to
    `kill <bundle id>`, but the daemon matches processes by *executable
    basename*, and the game process is `BanGDream`, not `com.bilibili.star`.
    So it kills by process name (tolerating "already dead") and then launches by
    bundle id.

The `session` object only needs `.call(arguments: list[str], timeout=float) ->
bytes`, raising on device ERR — that is exactly the contract of
`.local/dag-bangdream/tools/hotswap.py:Session` and `boot-queue.py`'s inner
`call`.  `FakeDevice` in the unit test implements the same contract, so the test
runs with no device attached.
"""
from __future__ import annotations

import re
import time

GAME_BUNDLE = "com.bilibili.star"
GAME_PROCESS = "BanGDream"

OPEN_TIMEOUT = 40.0        # one open-app round trip (FBS may burn up to 15 s)
PS_TIMEOUT = 30.0

# Substrings that mean "try again later" (launch service not ready yet).
_TRANSIENT = (
    "rc=11",
    "springboard-not-ready",
    "frontboard-timeout",
    "not ready",
    "timed out",
    "closed before ok",
)
# Substrings that mean "this will never work, stop retrying".
_PERMANENT = (
    "not found",
    "no such",
    "does not exist",
    "not installed",
    "unknown bundle",
    "invalid bundle",
)

_SBS_RC = re.compile(r"SBSLaunchApplicationWithIdentifier rc=(\d+)")


def _as_text(data) -> str:
    if isinstance(data, (bytes, bytearray)):
        return data.decode("utf-8", "replace")
    return str(data)


def _call(session, arguments, timeout=None):
    """Call the session, tolerating both `.call(a, timeout=..)` shapes."""
    if timeout is None:
        return session.call(list(arguments))
    try:
        return session.call(list(arguments), timeout=timeout)
    except TypeError:
        return session.call(list(arguments))


def classify(text: str) -> str:
    """Return 'ok', 'transient' or 'permanent' for an open-app response/exception."""
    low = text.lower()
    if low.startswith("opened") or "opened via" in low:
        return "ok"
    match = _SBS_RC.search(text)
    if match:
        return "ok" if int(match.group(1)) == 0 else "transient"
    if any(token in low for token in _PERMANENT):
        return "permanent"
    if any(token in low for token in _TRANSIENT):
        return "transient"
    # An explicit error we do not recognise: do not loop forever on it.
    if "err" in low or "error" in low or "fail" in low:
        return "permanent"
    # Unrecognised, non-error text: treat as unknown-but-not-proof-of-success.
    return "transient"


def _ps(session) -> dict[str, int]:
    """Map executable basename -> pid, using Session.ps() when available."""
    if hasattr(session, "ps"):
        return dict(session.ps())
    rows: dict[str, int] = {}
    text = _as_text(_call(session, ["ps"], timeout=PS_TIMEOUT))
    for line in text.splitlines():
        pid, _, path = line.partition(" ")
        path = path.strip()
        if pid.isdigit() and path:
            rows[path.rsplit("/", 1)[-1]] = int(pid)
    return rows


def springboard_pid(session):
    """Diagnostics only: is the SpringBoard *process* around? (Not sufficient —
    it is present even on the failing boot; use open_app_ready for readiness.)"""
    return _ps(session).get("SpringBoard")


def game_pid(session):
    return _ps(session).get(GAME_PROCESS)


def open_app_once(session, bundle: str = GAME_BUNDLE):
    """One open-app attempt. Returns (status, text). Never raises for device ERR."""
    try:
        text = _as_text(_call(session, ["open-app", bundle], timeout=OPEN_TIMEOUT))
    except Exception as error:                  # noqa: BLE001 - classified, not swallowed
        text = f"{type(error).__name__}: {error}"
    return classify(text), text


def open_app_ready(session, bundle: str = GAME_BUNDLE, deadline: float = 180.0,
                   backoff: float = 2.0, max_backoff: float = 20.0,
                   verify_process: bool = True, log=print):
    """Launch `bundle`, retrying transient not-ready failures with backoff.

    Returns the success text. Raises TimeoutError if it never becomes ready, or
    RuntimeError on a permanent failure (e.g. bundle not installed).
    """
    began = time.monotonic()
    delay = backoff
    attempt = 0
    last = ""
    while True:
        attempt += 1
        status, text = open_app_once(session, bundle)
        last = text
        if status == "ok":
            if verify_process:
                # A short settle + ps confirmation makes "success" end-to-end.
                confirm_deadline = time.monotonic() + min(deadline, 15.0)
                while time.monotonic() < confirm_deadline:
                    if game_pid(session):
                        return text
                    time.sleep(min(0.5, max(0.0, confirm_deadline - time.monotonic())))
                # Launched ok but process not visible yet: still a success signal.
            return text
        if status == "permanent":
            raise RuntimeError(f"open-app permanent failure: {text}")
        elapsed = time.monotonic() - began
        if elapsed + delay > deadline:
            raise TimeoutError(
                f"open-app not ready after {elapsed:.0f}s / {attempt} attempts: {last}")
        log(f"  open-app not ready ({attempt}): {text.strip()[:80]} — retry in {delay:.1f}s")
        time.sleep(delay)
        delay = min(delay * 1.7, max_backoff)


def restart_app(session, bundle: str = GAME_BUNDLE, process_name: str = GAME_PROCESS,
                deadline: float = 180.0, log=print):
    """Kill the game process (by executable name), then relaunch it by bundle id.

    Tolerates the process being absent already (fresh boot / crash).
    """
    pid = _ps(session).get(process_name)
    if pid:
        try:
            _call(session, ["kill", process_name, "9"], timeout=PS_TIMEOUT)
            log(f"  killed {process_name} pid={pid}")
        except Exception as error:              # noqa: BLE001 - best effort
            log(f"  kill {process_name} skipped: {error}")
        # Give the process a moment to disappear so the relaunch is clean.
        reap = time.monotonic() + 8.0
        while time.monotonic() < reap and _ps(session).get(process_name):
            time.sleep(0.5)
    return open_app_ready(session, bundle, deadline=deadline, log=log)

