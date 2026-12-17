import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SPRINT = Path(__file__).resolve().parent
GB = 1_000_000_000
WORK = ROOT / ".local/gfx-work/storage-driver"
C3 = ROOT / ".local/gfx-hil/capacity-03"
C4 = ROOT / ".local/gfx-hil/capacity-04-inspect"


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            value.update(chunk)
    return value.hexdigest()


def evidence(path):
    return {
        "path": str(path.relative_to(ROOT)),
        "bytes": path.stat().st_size,
        "sha256": digest(path),
    }


def ceil_gb(value):
    units = (value + GB - 1) // GB
    return units * GB, units


def event_messages(folder):
    rows = []
    for line in (folder / "storage-events.jsonl").read_text().splitlines():
        rows.append(json.loads(line).get("eventMessage", ""))
    return rows


def last_int(pattern, messages):
    matches = [int(re.search(pattern, message).group(1)) for message in messages if re.search(pattern, message)]
    if not matches:
        raise ValueError(f"missing event pattern: {pattern}")
    return matches[-1]


def main():
    info = json.loads((C4 / "013.txt").read_text())
    root = info["volumes"]["/"]
    data = info["volumes"]["/private/var"]
    preboot = info["volumes"]["/private/preboot"]
    messages = event_messages(C4)
    c3_messages = event_messages(C3)

    root_raw_used = root["volume_size"] - root["volume_available"]
    preboot_raw_used = preboot["volume_size"] - preboot["volume_available"]
    naive_native_system_sum = last_int(r"Volume / used size (\d+)", messages) + preboot_raw_used
    data_raw_used = data["volume_size"] - data["volume_available"]
    important = data["NSURLVolumeAvailableCapacityForImportantUsageKey"]
    opportunistic = data["NSURLVolumeAvailableCapacityForOpportunisticUsageKey"]
    used_important = data["volume_size"] - important
    reclaimable_estimate = important - data["volume_available"]

    trace_disk_used = last_int(r"App Sizer diskUsed:(\d+)", messages)
    trace_purgeable = last_int(r"totalPurgeableDataSize:(\d+)", messages)
    trace_adjusted_used = last_int(r"Adjusting diskUsed to (\d+)", messages)
    trace_adjusted_purgeable = last_int(r"totalPurgeableDataSize to (\d+)", messages)
    system_bytes = last_int(r"Volume / used size (\d+)", messages)
    app_totals = [int(value) for value in re.search(
        r"totalAppSize = (\d+), totalVisibleAppSize = (\d+), totalHiddenAppSize = (\d+), unreportedSize = (\d+)",
        "\n".join(messages),
    ).groups()]
    app_counts = [int(value) for value in re.search(
        r"totalVisibleAppCount = (\d+), unreportedIncidents = (\d+)",
        "\n".join(messages),
    ).groups()]

    display_capacity, display_gb = ceil_gb(data["volume_size"])
    gauge_ceil_excess = display_capacity - data["volume_size"]

    current_header = {
        "volume": "/private/var",
        "available_source": "ATTR_VOL_SPACEAVAIL",
        "available_bytes": data["volume_available"],
        "used_bytes": data_raw_used,
        "system_bytes": 0,
        "app_bytes": 0,
        "system_data_bytes": data_raw_used,
        "category_total_bytes": data_raw_used,
        "header": f"{data_raw_used / GB:.2f} GB/{display_gb} GB已使用",
        "gauge_available_bytes": display_capacity - data_raw_used,
        "gauge_available_display": f"{(display_capacity - data_raw_used) / GB:.2f} GB",
    }

    patch_model = {
        "volume": "/private/var",
        "available_source": "NSURLVolumeAvailableCapacityForImportantUsageKey",
        "available_bytes": important,
        "used_bytes": used_important,
        "system_bytes": system_bytes,
        "app_bytes": app_totals[0],
        "system_data_bytes": used_important - app_totals[0] - system_bytes,
        "category_total_bytes": used_important,
        "header": f"{used_important / GB:.2f} GB/{display_gb} GB已使用",
        "gauge_available_bytes": display_capacity - used_important,
        "gauge_available_display": f"{(display_capacity - used_important) / GB:.2f} GB",
    }

    clone_messages = [m for m in messages + c3_messages if "CloneTreeWalker:" in m]
    clone_pairs = [
        tuple(int(value) for value in re.search(r"purgeableClonesSize = (\d+) totalClonesSize = (\d+)", m).groups())
        for m in clone_messages
    ]
    group_errors = [
        (re.search(r"Group (\S+) cache size: (\d+)", m).group(1),
         int(re.search(r"Group (\S+) cache size: (\d+)", m).group(2)))
        for m in messages
        if "cache size:" in m and "greater than existing data size" in m
    ]

    data_asm = (WORK / "StorageData-full.asm").read_text()
    ui_asm = (WORK / "StorageSettingsUI.asm").read_text()
    anchors = {
        "st_size_vector_docs_and_data": "-[STSizeVector docsAndData]:" in data_asm,
        "st_size_vector_user_total": "-[STSizeVector userTotal]:" in data_asm,
        "st_size_vector_purgeable_ctor": "+[STSizeVector fixed:dynamic:purgeable:]:" in data_asm,
        "shared_containers_for": "+[STStorageDataManager sharedContainersFor:]:" in data_asm,
        "group_container_urls": "$groupContainerURLs" in data_asm,
        "single_owner_association": "Associating container %@ to %@" in data_asm,
        "multi_owner_pseudo_app": "Creating fake app for group container %@, %ld owners" in data_asm,
        "clone_fix": "+[STStorageDataManager fixClonesInPhotosAndMessages:]:" in data_asm,
        "ui_system_id": "com.apple.fakeapp.System" in ui_asm,
        "ui_system_data_id": "com.apple.fakeapp.SystemData" in ui_asm,
    }
    patch_path = SPRINT / "StorageUsage-residual.patch"
    header_path = ROOT / "drivers/AdrenoMetal/bridge/StorageUsage.h"
    header_text = header_path.read_text()
    header_markers = {
        "important_usage_available": "NSURLVolumeAvailableCapacityForImportantUsageKey" in header_text,
        "raw_volume_getattrlist": "ATTR_VOL_SIZE | ATTR_VOL_SPACEAVAIL" in header_text,
        "root_space_used": "ATTR_VOL_SPACEUSED" in header_text,
        "native_data_manager": "STStorageDataManager" in header_text,
        "native_size_of_path": "STSizeOfPath" in header_text,
        "group_containers": "groupContainerURLs" in header_text,
        "system_category": '"com.apple.fakeapp.System"' in header_text,
        "system_data_category": '"com.apple.fakeapp.SystemData"' in header_text,
        "snapshot_log": "storage usage snapshot total=" in header_text,
        "configure_entry": "static void configure()" in header_text,
    }

    checks = {
        "root_and_data_are_distinct_volumes": root["device"] == "/dev/disk3s1" and data["device"] == "/dev/disk1s1",
        "preboot_is_bindfs_alias": preboot["filesystem"] == "bindfs"
        and preboot["device"] == "/private/var/ngpu/preboot"
        and preboot["volume_size"] == data["volume_size"],
        "naive_native_system_sum_exceeds_data_used": naive_native_system_sum > used_important,
        "root_important_exceeds_root_total": root["NSURLVolumeAvailableCapacityForImportantUsageKey"] > root["volume_size"],
        "trace_disk_used_matches_root_raw_used": trace_disk_used == root_raw_used,
        "trace_clamp_preserves_sum": trace_adjusted_used + trace_adjusted_purgeable == trace_disk_used,
        "purgeable_is_data_volume_estimate": 0 < trace_purgeable < reclaimable_estimate,
        "important_differs_from_raw_available": important - data["volume_available"] == reclaimable_estimate
        and reclaimable_estimate > 2_000_000_000,
        "important_differs_from_cache_delete": important - data["volume_available"] != trace_purgeable,
        "system_used_less_than_root_raw_used": 0 < system_bytes < root_raw_used,
        "current_header_mixes_raw_used_and_zero_system": current_header["used_bytes"] == data_raw_used
        and current_header["system_bytes"] == 0,
        "patch_categories_balance": patch_model["category_total_bytes"] == patch_model["used_bytes"]
        and patch_model["system_bytes"] + patch_model["app_bytes"] + patch_model["system_data_bytes"]
        == patch_model["used_bytes"],
        "patch_header_changes": patch_model["used_bytes"] == used_important
        and patch_model["used_bytes"] < current_header["used_bytes"],
        "patch_gauge_changes": patch_model["gauge_available_bytes"] > current_header["gauge_available_bytes"],
        "display_rounding_headroom_positive": gauge_ceil_excess == display_capacity - data["volume_size"]
        and gauge_ceil_excess > 0,
        "sample_clone_totals_zero": len(clone_pairs) > 0 and all(pair == (0, 0) for pair in clone_pairs),
        "group_cache_errors_present": len(group_errors) >= 5,
        "app_counts_are_zero_in_trace": app_counts == [0, 0] and app_totals == [0, 0, 0, 0],
        "native_anchors_present": all(anchors.values()),
        "header_contains_residual_fixes": all(header_markers.values()),
    }
    if not all(checks.values()):
        raise ValueError({key: value for key, value in checks.items() if not value})

    report = {
        "schema": "elish.storage-usage.residual.v1",
        "source": "仅读取仓库已有真实 HIL 归档、反汇编和本地补丁文件，未连接设备",
        "gb_divisor": GB,
        "evidence": {
            "capacity04_info": evidence(C4 / "013.txt"),
            "capacity04_events": evidence(C4 / "storage-events.jsonl"),
            "capacity03_events": evidence(C3 / "storage-events.jsonl"),
            "storage_data_disassembly": evidence(WORK / "StorageData-full.asm"),
            "storage_settings_ui_disassembly": evidence(WORK / "StorageSettingsUI.asm"),
            "current_header": evidence(ROOT / "drivers/AdrenoMetal/bridge/StorageUsage.h"),
            "residual_patch": evidence(patch_path),
        },
        "volumes": {
            "root": {
                "device": root["device"],
                "filesystem": root["filesystem"],
                "total_bytes": root["volume_size"],
                "raw_available_bytes": root["volume_available"],
                "raw_used_bytes": root_raw_used,
                "important_usage_bytes": root["NSURLVolumeAvailableCapacityForImportantUsageKey"],
            },
            "data": {
                "device": data["device"],
                "filesystem": data["filesystem"],
                "total_bytes": data["volume_size"],
                "raw_available_bytes": data["volume_available"],
                "important_usage_bytes": important,
                "opportunistic_usage_bytes": opportunistic,
                "raw_used_bytes": data_raw_used,
                "used_important_bytes": used_important,
                "display_capacity_bytes": display_capacity,
                "display_capacity_gb": display_gb,
                "gauge_ceil_excess_bytes": gauge_ceil_excess,
            },
            "preboot": {
                "device": preboot["device"],
                "filesystem": preboot["filesystem"],
                "total_bytes": preboot["volume_size"],
                "raw_available_bytes": preboot["volume_available"],
                "raw_used_bytes": preboot_raw_used,
                "important_usage_bytes": preboot["NSURLVolumeAvailableCapacityForImportantUsageKey"],
                "same_total_as_data": preboot["volume_size"] == data["volume_size"],
            },
            "naive_system_sum_double_counts_bytes": preboot["volume_size"],
            "naive_native_system_sum_if_bindfs_counted_bytes": naive_native_system_sum,
        },
        "trace": {
            "disk_used_bytes": trace_disk_used,
            "root_raw_used_bytes": root_raw_used,
            "purgeable_bytes": trace_purgeable,
            "adjusted_disk_used_bytes": trace_adjusted_used,
            "adjusted_purgeable_bytes": trace_adjusted_purgeable,
            "clamped_system_data_bytes": trace_adjusted_used,
            "system_used_bytes": system_bytes,
            "system_space_used_delta_bytes": root_raw_used - system_bytes,
            "app_totals": app_totals,
            "app_counts": app_counts,
            "reclaimable_estimate_bytes": reclaimable_estimate,
            "purgeable_vs_important_delta_bytes": reclaimable_estimate - trace_purgeable,
            "clone_samples": [
                {"purgeable_clones_bytes": pair[0], "total_clones_bytes": pair[1]}
                for pair in clone_pairs
            ],
            "group_cache_errors": [
                {"group": group, "reported_cache_bytes": size}
                for group, size in group_errors
            ],
            "group_cache_error_total_bytes": sum(size for _, size in group_errors),
        },
        "models": {
            "current_header": current_header,
            "residual_patch": patch_model,
            "system_only_patch": {
                "used_bytes": data_raw_used,
                "system_bytes": system_bytes,
                "system_data_bytes": data_raw_used - system_bytes,
                "gauge_available_display": f"{(display_capacity - data_raw_used) / GB:.2f} GB",
            },
            "important_without_system": {
                "used_bytes": used_important,
                "system_bytes": 0,
                "system_data_bytes": used_important,
                "gauge_available_display": f"{(display_capacity - used_important) / GB:.2f} GB",
            },
        },
        "native_anchors": anchors,
        "header_markers": header_markers,
        "checks": checks,
        "unresolved_device_validation": [
            "目标头文件已并入残余修复并通过本地 arm64 ObjC++ 对象编译，尚未合入完整镜像或真机运行",
            "Preferences 内真实 LSApplicationRecord 的应用数量与非零应用分类尚未采集",
            "多应用共同使用的 App Group 当前保留在 SystemData，未创建共享数据伪应用，避免重复计入且保持真实应用键集合",
            "共享组容器归属依赖 groupContainerURLs，尚未在可写 Data 卷上验证 realpath、占路径和包扩展分组",
            "PluginKit 容器、外部媒体数据和 Photos/Messages 克隆修正未纳入补丁，仍留在 SystemData 或未验证",
            "本批归档 totalClonesSize 与 purgeableClonesSize 均为零，不能验证真实克隆对的跨路径去重",
            "StorageUI.Volume.defaultUserVolumePlaceholder 仍直接读取根卷，页面首次加载占位阶段可能短暂显示旧口径",
            "systemDataDetails 未生成，System Data 子项明细仍为空",
            "页面标题、容量条、System 行及 256 MiB 写入释放后的刷新尚未在真机验证",
        ],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
