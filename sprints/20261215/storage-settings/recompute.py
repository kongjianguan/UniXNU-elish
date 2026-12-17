import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
GB = 1_000_000_000
WORK = ROOT / ".local/gfx-work/storage-driver"


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            value.update(chunk)
    return value.hexdigest()


def evidence(path):
    return {"path": str(path.relative_to(ROOT)), "bytes": path.stat().st_size, "sha256": digest(path)}


def checked_request_file(folder, name):
    rows = [json.loads(line) for line in (folder / "requests.jsonl").read_text().splitlines()]
    matches = [row for row in rows if row.get("file") == name]
    if len(matches) != 1 or digest(folder / name) != matches[0]["sha256"]:
        raise ValueError(f"request evidence mismatch: {folder / name}")
    return matches[0]


def ceil_gb_bytes(value):
    units = (value + GB - 1) // GB
    return units * GB, units


def corrected_model(data, root):
    total = data["volume_size"]
    raw_available = data["volume_available"]
    available = data["NSURLVolumeAvailableCapacityForImportantUsageKey"]
    used = total - available
    root_total = root["volume_size"]
    root_available = root["volume_available"]
    root_used = root_total - root_available
    display_capacity, units = ceil_gb_bytes(total)
    gauge_available = display_capacity - used
    return {
        "volume": "/private/var",
        "total_bytes": total,
        "raw_available_bytes": raw_available,
        "available_bytes": available,
        "used_bytes": used,
        "root_total_bytes": root_total,
        "root_raw_used_bytes": root_used,
        "sum_matches_total": used + available == total,
        "display_capacity_bytes": display_capacity,
        "display_capacity_gb": units,
        "header": f"{used / GB:.2f} GB/{units} GB已使用",
        "raw_available_display": f"{available / GB:.2f} GB",
        "gauge_available_bytes": gauge_available,
        "gauge_available_display": f"{gauge_available / GB:.2f} GB",
        "ceil_excess_bytes": display_capacity - total,
    }


def main():
    c3_folder = ROOT / ".local/gfx-hil/capacity-03"
    c4_folder = ROOT / ".local/gfx-hil/capacity-04-inspect"
    c3_info_path = c3_folder / "022.txt"
    c4_info_path = c4_folder / "013.txt"
    c3_info = json.loads(c3_info_path.read_text())
    c4_info = json.loads(c4_info_path.read_text())
    c3_doc = json.loads((WORK / "capacity03.json").read_text())
    c4_doc = json.loads((WORK / "capacity04.json").read_text())
    candidate = json.loads((WORK / "StorageData.candidate.json").read_text())

    c3_root = c3_info["volumes"]["/"]
    c3_data = c3_info["volumes"]["/private/var"]
    c4_root = c4_info["volumes"]["/"]
    c4_data = c4_info["volumes"]["/private/var"]
    c3_request = checked_request_file(c3_folder, "022.txt")
    c4_request = checked_request_file(c4_folder, "013.txt")

    c3_gauge = c3_doc["gauge"]
    c3_categories = c3_root["volume_size"] - c3_gauge["cache_delete_result"]
    c3_display_capacity, c3_units = ceil_gb_bytes(c3_data["volume_size"])
    c3_mixed = {
        "root_total_minus_data_important": c3_categories,
        "recorded_categories": c3_gauge["categories"],
        "display_capacity_bytes": c3_display_capacity,
        "adjusted_available": c3_display_capacity - c3_categories,
        "recorded_adjusted_available": c3_gauge["adjusted_available"],
        "difference": c3_gauge["adjusted_available"] - c3_gauge["input_available"],
        "recorded_difference": c3_gauge["difference"],
        "implied_used": c3_display_capacity - c3_gauge["input_available"],
        "recorded_implied_used": c3_gauge["implied_used"],
        "recorded_gauge": "171.88 GB",
        "reconstructed_gauge": f"{(c3_display_capacity - c3_categories) / GB:.2f} GB",
        "recorded_header": "1.07 GB/92 GB已使用",
        "reconstructed_header": f"{(c3_display_capacity - c3_gauge['input_available']) / GB:.2f} GB/{c3_units} GB已使用",
    }
    c3_model = corrected_model(c3_data, c3_root)
    c3_model["recorded_old_gauge_available_display"] = c3_mixed["reconstructed_gauge"]
    c3_model["recorded_old_header"] = c3_mixed["recorded_header"]
    c3_model["header_changed_bytes"] = c3_model["used_bytes"] - c3_gauge["implied_used"]
    c3_model["gauge_changed_bytes"] = c3_model["gauge_available_bytes"] - c3_gauge["adjusted_available"]

    c4_events = c4_doc["events"]
    def event_args(offset):
        matches = [event for event in c4_events if event["offset"] == offset]
        if not matches:
            raise ValueError(f"missing capacity04 event {offset}")
        return [int(value) for value in matches[0]["args"]]

    raw_used, raw_capacity, raw_purgeable = event_args("0x1a050")
    adjusted_used, adjusted_purgeable = event_args("0x29ea4")
    system_data, = event_args("0x1a3dc")
    app_totals = event_args("0x19e90")
    app_counts = event_args("0x19efc")
    gauge_sample = event_args("0xa70bdcc4")
    c4_root_used = c4_root["volume_size"] - c4_root["volume_available"]
    c4_categories = c4_root["volume_size"] - c4_doc["important"]
    c4_display_capacity, c4_units = ceil_gb_bytes(c4_data["volume_size"])
    c4_mixed = {
        "root_used": c4_root_used,
        "raw_used": raw_used,
        "raw_capacity": raw_capacity,
        "raw_purgeable": raw_purgeable,
        "adjusted_used": adjusted_used,
        "adjusted_purgeable": adjusted_purgeable,
        "clamped_sum_matches_root_used": adjusted_used + adjusted_purgeable == raw_used,
        "minimum_used_unit_bytes": 2**30,
        "system_data": system_data,
        "app_totals": app_totals,
        "app_counts": app_counts,
        "root_total_minus_data_important": c4_categories,
        "adjusted_available": c4_display_capacity - c4_categories,
        "recorded_adjusted_available": c4_doc["adjusted_available"],
        "gauge_sample_args": gauge_sample,
        "gauge_sample_available": gauge_sample[1],
        "gauge_sample_difference": gauge_sample[3],
        "gauge_sample_adjusted": gauge_sample[2] - gauge_sample[0],
        "recorded_data_minus_important": c4_doc["data_minus_important"],
        "recorded_ceil_excess_bytes": c4_doc["ceil_excess_bytes"],
        "recorded_gauge": "171.89 GB",
        "reconstructed_gauge": f"{(c4_display_capacity - c4_categories) / GB:.2f} GB",
        "recorded_header": "1.07 GB/92 GB已使用",
    }
    c4_model = corrected_model(c4_data, c4_root)
    c4_model["recorded_old_gauge_available_display"] = c4_mixed["reconstructed_gauge"]
    c4_model["recorded_old_header"] = c4_mixed["recorded_header"]
    c4_model["header_changed_bytes"] = c4_model["used_bytes"] - adjusted_used
    c4_model["gauge_changed_bytes"] = c4_model["gauge_available_bytes"] - c4_doc["adjusted_available"]
    c4_model["root_used_minus_data_used"] = c4_root_used - c4_model["used_bytes"]

    checks = {
        "distinct_root_and_data_devices": c3_root["device"] == c4_root["device"] == "/dev/disk3s1"
        and c3_data["device"] == c4_data["device"] == "/dev/disk1s1",
        "block_geometry_matches": c3_data["blocks"] * c3_data["block_size"] == c3_data["volume_size"]
        and c4_data["blocks"] * c4_data["block_size"] == c4_data["volume_size"],
        "capacity03_mixed_formula_reproduced": c3_categories == c3_gauge["categories"]
        and c3_categories == -79875129355
        and c3_display_capacity - c3_categories == c3_gauge["adjusted_available"]
        and c3_gauge["adjusted_available"] - c3_gauge["input_available"] == c3_gauge["difference"]
        and c3_gauge["implied_used"] == c3_display_capacity - c3_gauge["input_available"],
        "capacity04_mixed_formula_reproduced": raw_used == c4_root_used == c4_doc["root_used_less_purgeable"] + raw_purgeable
        and raw_capacity == c4_data["volume_size"]
        and c4_categories == -79888684699
        and c4_display_capacity - c4_categories == c4_doc["adjusted_available"]
        and c4_data["volume_size"] - c4_doc["important"] == c4_doc["data_minus_important"]
        and c4_display_capacity - c4_data["volume_size"] == c4_doc["ceil_excess_bytes"],
        "capacity04_clamp_reproduced": adjusted_used == 2**30 and adjusted_used + adjusted_purgeable == raw_used
        and system_data == adjusted_used and app_totals == [0, 0, 0, 0] and app_counts == [0, 0],
        "capacity04_gauge_reproduced": gauge_sample == [c4_categories, 90926258176, c4_display_capacity, 80962426523]
        and gauge_sample[2] - gauge_sample[0] == c4_doc["adjusted_available"]
        and gauge_sample[2] - gauge_sample[0] - gauge_sample[1] == gauge_sample[3],
        "corrected_samples_balance": c3_model["sum_matches_total"] and c4_model["sum_matches_total"],
        "corrected_display_uses_data_volume": c3_model["display_capacity_bytes"] == c3_display_capacity
        and c4_model["display_capacity_bytes"] == c4_display_capacity
        and c3_model["gauge_available_bytes"] > 0 and c4_model["gauge_available_bytes"] > 0,
        "old_samples_detected_as_wrong": c3_mixed["reconstructed_gauge"] == "171.88 GB"
        and c4_mixed["reconstructed_gauge"] == "171.89 GB"
        and c3_model["header"] != c3_mixed["recorded_header"]
        and c4_model["header"] != c4_mixed["recorded_header"],
    }
    if not all(checks.values()):
        raise ValueError({key: value for key, value in checks.items() if not value})

    report = {
        "schema": "elish.storage-usage.recompute.v1",
        "source": "仅读取仓库已有真实 HIL 归档与静态证据，未连接设备",
        "gb_divisor": GB,
        "evidence": {
            "implementation_header": evidence(ROOT / "drivers/AdrenoMetal/bridge/StorageUsage.h"),
            "application_patch": evidence(ROOT / "sprints/20261215/storage-settings/NativeBridgeMetalFrontend-storage.patch"),
            "capture_script": evidence(ROOT / "sprints/20261215/storage-settings/capture.py"),
            "recompute_script": evidence(Path(__file__).resolve()),
            "capacity03_info": {**evidence(c3_info_path), "request": c3_request},
            "capacity04_info": {**evidence(c4_info_path), "request": c4_request},
            "capacity03_summary": evidence(WORK / "capacity03.json"),
            "capacity04_summary": evidence(WORK / "capacity04.json"),
            "storage_data_candidate": {
                **evidence(WORK / "StorageData.candidate.json"),
                "image_uuid": candidate["uuid"],
                "unslid_address": candidate["unslid_address"],
                "original": candidate["original"],
                "candidate": candidate["candidate"],
            },
            "storage_data_disassembly": evidence(WORK / "StorageData-full.asm"),
            "storage_settings_ui_disassembly": evidence(WORK / "StorageSettingsUI.asm"),
        },
        "samples": [
            {
                "name": "capacity03",
                "recorded_observations": c3_doc["observations"],
                "root": {"device": c3_root["device"], "total": c3_root["volume_size"], "available": c3_root["volume_available"]},
                "data": {"device": c3_data["device"], "total": c3_data["volume_size"], "available": c3_data["volume_available"]},
                "mixed_formula": c3_mixed,
                "corrected": c3_model,
            },
            {
                "name": "capacity04",
                "recorded_observations": c4_doc["observations"],
                "root": {"device": c4_root["device"], "total": c4_root["volume_size"], "available": c4_root["volume_available"]},
                "data": {"device": c4_data["device"], "total": c4_data["volume_size"], "available": c4_data["volume_available"]},
                "mixed_formula": c4_mixed,
                "corrected": c4_model,
            },
        ],
        "fix_model": {
            "volume_path": "/private/var",
            "getattrlist_volattr": "0x80000014",
            "reply_layout": {"length": "uint32@0", "total": "uint64@4", "available": "uint64@12"},
            "disk_used": "data total minus NSURLVolumeAvailableCapacityForImportantUsageKey on /private/var",
            "app_bytes": "LSApplicationRecord bundle/data containers and single-owner group containers on /private/var measured with STSizeOfPath",
            "root_system_bytes": "root / ATTR_VOL_SPACEUSED, falling back to root total minus raw available",
            "preboot_alias": "bindfs /private/preboot is excluded from the system sum",
            "system_category_fake_id": "com.apple.fakeapp.System",
            "system_data": "disk_used minus measured app bytes minus root system bytes",
            "system_data_fake_id": "com.apple.fakeapp.SystemData",
            "remote_service_used": False,
            "storage_disk_monitor_used": False,
            "storage_apps_monitor_used": False,
            "snapshot_log_subsystem": "local.elish.storage",
        },
        "checks": checks,
        "pending_device_validation": [
            "Preferences 加载 StorageSettingsUI 后 startObserving 钩子实际生效",
            "使用真实 LSApplicationRecord 列表与 STSizeOfPath 得到非零应用及系统数据分类",
            "页面标题、容量条与分类合计一致且加载指示器消失",
            "256 MiB 写入与释放后 Data 已用量、可用容量和系统数据按预期变化并恢复",
        ],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
