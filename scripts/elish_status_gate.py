import argparse
import json
import sys
from pathlib import Path


EXPECTED_TREES = {
    "wt_head": "c581af28b1be8bb5b2e68ddf3bfb6106c57c1058",
    "wt_dirty": 0,
    "core_diff": "773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd",
    "core_staged": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
}
GIB = 1024 ** 3
LIMITS = {"mac": 30 * GIB, "wsl_build": 15 * GIB, "vhdx": 220 * GIB}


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
        valid_staging = (
            isinstance(staging, str)
            and (staging in ("clean", "DIRTY(owner)") or
                 (staging.startswith("DIRTY(") and staging.endswith("img)") and
                  staging[6:-4].isdecimal() and int(staging[6:-4]) > 0))
        )
        unavailable_hil = []
        if not valid_staging:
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
        if (staging in ("clean", "DIRTY(owner)") and foreign != 0):
            errors.append(f"HIL foreign_images inconsistent with staging {staging}")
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

        owner_run = hil.get("owner_run")
        same_owner = recover_hil_run and isinstance(owner_run, str) and owner_run.lower() == recover_hil_run.lower()
        can_recover = (
            same_owner
            and hil.get("staging_lock") == "free"
            and hil.get("device_lock") in ("free", "stale")
            and foreign == 0
            and hil["lock"] == ("BUSY" if hil["device_lock"] == "stale" else "free")
        )
        if (staging != "clean" or owner_run) and not can_recover:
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
