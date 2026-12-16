import argparse
import json
import re
import sys
from pathlib import Path


EXPECTED_TREES = {
    "wt_head": "c581af28b1be8bb5b2e68ddf3bfb6106c57c1058",
    "wt_dirty": 0,
    "core_diff": "773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd",
    "core_staged": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
}
GIB = 1024 ** 3
LIMITS = {"mac": 68 * GIB, "wsl_build": 15 * GIB, "vhdx": 220 * GIB}
HIGH_WATER = {key: (limit * 9 + 9) // 10 for key, limit in LIMITS.items()}
LOW_WATER = {key: limit * 8 // 10 for key, limit in LIMITS.items()}


def quota_tag(key, used):
    if used > LIMITS[key]:
        return "OVER"
    return "WARN" if used >= HIGH_WATER[key] else "OK"


def tree_errors(status):
    trees = status["trees"]
    return [
        f"DRIFT {field}: expected {expected}, observed {trees.get(field)!r}"
        for field, expected in EXPECTED_TREES.items()
        if type(trees.get(field)) is not type(expected) or trees[field] != expected
    ]


def evaluate(status, *, require_clean_hil=False, allow_offline=False, recover_hil_run=""):
    ssh = status["ssh"]
    win = ssh["win"] is True
    wsl = win and ssh["wsl"] is True
    errors = tree_errors(status) if wsl else []
    unavailable = []
    for quota, online in (("mac", True), ("wsl_build", wsl), ("vhdx", win)):
        used = status["quota_bytes"].get(quota)
        if not online:
            continue
        if type(used) is not int or used <= 0:
            unavailable.append(f"quota unavailable: {quota}")
        elif used > LIMITS[quota]:
            errors.append(f"OVER {quota}: {used} > {LIMITS[quota]} bytes")

    if require_clean_hil or recover_hil_run:
        if not win:
            return 2, ["HIL status unavailable: Windows probe unreachable"]
        hil = status.get("hil")
        if not isinstance(hil, dict):
            return 2, ["HIL status unavailable"]
        staging = hil.get("staging")
        locks = {field: hil.get(field) for field in ("lock", "staging_lock", "device_lock")}
        foreign = hil.get("foreign_images")
        image_count = re.fullmatch(r"DIRTY\(([1-9][0-9]*)img\)", staging) if isinstance(staging, str) else None
        unavailable_hil = []
        if staging not in ("clean", "DIRTY(owner)") and image_count is None:
            unavailable_hil.append("HIL staging unavailable")
        unavailable_hil.extend(
            f"HIL {field} unavailable"
            for field, value in locks.items()
            if not isinstance(value, str) or value not in ("free", "BUSY", "stale")
        )
        if type(foreign) is not int or foreign < 0:
            unavailable_hil.append("HIL foreign_images unavailable")
        if unavailable_hil:
            return 2, unavailable_hil + errors + unavailable
        total_images = int(image_count[1]) if image_count else 0
        if foreign > total_images or total_images - foreign > 1:
            errors.append(f"HIL foreign_images inconsistent with staging {staging}")
        owner_run = hil.get("owner_run")
        has_owner = (
            any(hil.get(field) is not None for field in ("owner_run", "owner_attempt", "owner_phase", "owner_state"))
            or hil.get("owner_present") is not None and hil["owner_present"] is not False
        )
        if staging == "clean" and has_owner:
            errors.append("HIL clean staging contradicts run ownership")
        if staging == "clean" and any(value != "free" for value in locks.values()):
            errors.append("HIL clean staging contradicts held locks")
        if locks["lock"] == "free" and (
            locks["staging_lock"] != "free" or locks["device_lock"] != "free"
        ):
            errors.append("HIL free lock contradicts held sub-locks")
        if locks["lock"] == "BUSY" and all(value == "free" for value in (
            locks["staging_lock"], locks["device_lock"]
        )):
            errors.append("HIL busy lock contradicts free sub-locks")

        same_owner = recover_hil_run and isinstance(owner_run, str) and owner_run.lower() == recover_hil_run.lower()
        can_recover = (
            same_owner
            and hil.get("staging_lock") == "free"
            and hil.get("device_lock") in ("free", "stale")
            and foreign == 0
            and hil["lock"] == ("BUSY" if hil["device_lock"] == "stale" else "free")
        )
        if staging != "clean" and not can_recover:
            errors.append(f"HIL staging {staging}")
        if any(value != "free" for value in locks.values()) and not can_recover:
            errors.append(
                f"HIL lock={locks['lock']} staging_lock={locks['staging_lock']} "
                f"device_lock={locks['device_lock']}"
            )

    if errors:
        return 1, errors + unavailable
    if not wsl and not allow_offline:
        unavailable.append("Windows/WSL probe unreachable")
    if unavailable:
        return 2, unavailable
    return 0, ["PASS" if wsl else "PASS (offline allowed)"]


def print_result(status, *, require_clean_hil, allow_offline, recover_hil_run=""):
    code, messages = evaluate(
        status, require_clean_hil=require_clean_hil, allow_offline=allow_offline,
        recover_hil_run=recover_hil_run,
    )
    for message in messages:
        print(f"ELISH_GATE {message}", file=sys.stderr if code else sys.stdout)
    return code


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("status", type=Path)
    parser.add_argument("--require-clean-hil", action="store_true")
    parser.add_argument("--allow-offline", action="store_true")
    args = parser.parse_args()
    try:
        status = json.loads(args.status.read_text())
        return print_result(
            status, require_clean_hil=args.require_clean_hil, allow_offline=args.allow_offline
        )
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
        print(f"ELISH_GATE invalid status: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
