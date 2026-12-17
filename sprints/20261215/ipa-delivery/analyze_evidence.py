import ast
import hashlib
import json
import plistlib
import re
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
Q13 = ROOT / ".local/gfx-hil/queue13-system-install"
INSPECTION = ROOT / ".local/gfx-work/yuanshen/inspection.json"
ORIGINAL = Path.home() / "Downloads/yuanshen_7.2.0.ipa"
SAMPLE_BLOCK = 65536
ACK_CHUNK = 48000


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def digest_file(path):
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(8 * 1024**2):
            hasher.update(chunk)
    return hasher.hexdigest()


def digest_range(handle, start, end):
    handle.seek(start)
    hasher = hashlib.sha256()
    remaining = end - start
    while remaining:
        chunk = handle.read(min(8 * 1024**2, remaining))
        if not chunk:
            raise ValueError(f"short read at {start}..{end}")
        hasher.update(chunk)
        remaining -= len(chunk)
    return hasher.hexdigest()


def fingerprint(path, display, with_lines=False):
    raw = path.read_bytes()
    entry = {"path": display, "bytes": len(raw), "sha256": digest_bytes(raw)}
    if with_lines:
        entry["lines"] = len(raw.splitlines())
    return entry, raw


def parse_install(text):
    events = []
    for line in text.splitlines():
        if not line.startswith("{"):
            break
        events.append(json.loads(line))
    counts = {}
    for event in events:
        counts[event["event"]] = counts.get(event["event"], 0) + 1
    ready, = [event for event in events if event["event"] == "ready"]
    transfer, = [event for event in events if event["event"] == "transfer"]
    installing, = [event for event in events if event["event"] == "installing"]
    sampled = [event for event in events if event["event"] == "sampled"]
    acknowledged = [event for event in events if event["event"] == "acknowledged"]
    hex64 = re.compile(r"^[0-9a-f]{64}$")
    segments = []
    expected_start = transfer["offset"]
    first_inode = acknowledged[0]["stat"]["inode"]
    previous_time = transfer["time"]
    contiguous = True
    chunks_match = True
    stat_match = True
    inode_constant = True
    times_increasing = True
    covered = 0
    for index, event in enumerate(acknowledged, 1):
        length = event["end"] - event["start"]
        expected_chunks = (length + ACK_CHUNK - 1) // ACK_CHUNK
        contiguous = contiguous and event["start"] == expected_start
        chunks_match = chunks_match and event["chunks"] == expected_chunks
        stat_match = stat_match and event["stat"]["size"] == event["end"]
        inode_constant = inode_constant and event["stat"]["inode"] == first_inode
        times_increasing = times_increasing and event["time"] >= previous_time
        previous_time = event["time"]
        covered += length
        segments.append({
            "index": index,
            "start": event["start"],
            "end": event["end"],
            "length": length,
            "chunks": event["chunks"],
            "expected_chunks": expected_chunks,
            "sha256": event["sha256"],
            "local_sha256": None,
            "local_match": None,
        })
        expected_start = event["end"]
    samples = []
    for event in sampled:
        samples.append({
            "size": event["size"],
            "blocks": event["blocks"],
            "bytes": event["bytes"],
            "block_size": SAMPLE_BLOCK,
            "block_arithmetic_matches": event["blocks"] > 0 and event["bytes"] == event["blocks"] * SAMPLE_BLOCK,
        })
    full_sha = transfer["sha256"]
    failure_domain_matches = len(re.findall(r"Error Domain=MIInstallerErrorDomain Code=13\b", text))
    failure_hex_matches = len(re.findall(r"\b0xe8008019\b", text, re.IGNORECASE))
    installed_zero = bool(re.search(r"\binstalled=0\b", text))
    lib_error = re.search(r"LibMISErrorNumber=(-?\d+)", text)
    legacy_error = re.search(r"LegacyErrorString=([A-Za-z]+)", text)
    function_name = re.search(r"FunctionName=(\+\[[^\]]+\])", text)
    system_message = re.search(r"0xe8008019 \(([^)]+)\)", text)
    return {
        "event_counts": counts,
        "ready_event": {"count": len([ready])},
        "transfer": {
            "offset": transfer["offset"],
            "size": transfer["size"],
            "full_sha256": full_sha,
            "sha256_format_ok": bool(hex64.fullmatch(full_sha)),
        },
        "acknowledged": {
            "count": len(acknowledged),
            "first_start": acknowledged[0]["start"],
            "last_end": acknowledged[-1]["end"],
            "covered_bytes": covered,
            "tail_bytes_from_transfer_offset": transfer["size"] - transfer["offset"],
            "contiguous_from_transfer_offset": contiguous and acknowledged[0]["start"] == transfer["offset"],
            "ends_at_transfer_size": acknowledged[-1]["end"] == transfer["size"],
            "covered_matches_tail": covered == transfer["size"] - transfer["offset"],
            "chunks_match_intervals": chunks_match,
            "stat_size_matches_segment_end": stat_match,
            "stat_inode_constant": inode_constant,
            "event_times_increasing": times_increasing,
            "sha256_formats_ok": all(hex64.fullmatch(segment["sha256"]) for segment in segments),
            "segments": segments,
        },
        "sampling": {
            "events": samples,
            "final_sampled_bytes": samples[-1]["bytes"],
            "final_sampled_ratio": round(samples[-1]["bytes"] / transfer["size"], 9),
            "full_package_hash_claimed": False,
        },
        "installation": {
            "size": installing["size"],
            "system_rejection": {
                "observed": failure_domain_matches > 0 and failure_hex_matches > 0 and installed_zero,
                "domain": "MIInstallerErrorDomain" if failure_domain_matches else None,
                "code": 13 if failure_domain_matches else None,
                "status_hex": "0xe8008019" if failure_hex_matches else None,
                "message": system_message.group(1) if system_message else None,
                "lib_mis_error_number": int(lib_error.group(1)) if lib_error else None,
                "legacy_error": legacy_error.group(1) if legacy_error else None,
                "function_name": function_name.group(1) if function_name else None,
                "installed_zero": installed_zero,
                "domain_matches": failure_domain_matches,
                "status_hex_matches": failure_hex_matches,
            },
        },
    }


def parse_inspection(raw):
    data = json.loads(raw)
    bundle = data["bundle"]
    selected_bundle = {
        key: bundle[key]
        for key in (
            "CFBundleIdentifier",
            "CFBundleName",
            "CFBundleShortVersionString",
            "CFBundleVersion",
            "MinimumOSVersion",
            "UIDeviceFamily",
            "UIRequiredDeviceCapabilities",
            "UISupportedInterfaceOrientations",
        )
    }
    code_entries = [
        {
            "path": path,
            "size": details["size"],
            "arch": details["arch"],
            "cryptid": details["cryptid"],
            "cdhash": details["cdhash"],
        }
        for path, details in sorted(data["code"].items())
    ]
    return {
        "bytes": data["bytes"],
        "unzipped": data["unzipped"],
        "files": data["files"],
        "root": data["root"],
        "encrypted_zip": data["encrypted_zip"],
        "signed": data["signed"],
        "provision": data["provision"],
        "first_corrupt_entry": data["first_corrupt_entry"],
        "sha256": data["sha256"],
        "bundle": selected_bundle,
        "code_entries": code_entries,
    }


def parse_png(path):
    metadata = subprocess.run(
        ["magick", "identify", "-format", "%m|%w|%h|%z|%[colorspace]|%[type]\n", str(path)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    format_name, width, height, bit_depth, colorspace, image_type = metadata.split("|", 5)
    subprocess.run(
        ["magick", "-regard-warnings", str(path), "null:"],
        check=True,
        capture_output=True,
        text=True,
    )
    return {
        "format": format_name,
        "width": int(width),
        "height": int(height),
        "bit_depth": int(bit_depth),
        "colorspace": colorspace,
        "image_type": image_type,
        "decoded_ok": True,
    }


def parse_boot(text):
    lines = text.splitlines()
    fastboot_lines = [line for line in lines if re.match(r"^\d{2}:\d{2}:\d{2} fastboot \S+ product: elish$", line)]
    commands = []
    for line in lines:
        match = re.match(r"^\d{2}:\d{2}:\d{2} (\d{3}) usb (\[.*\]) (\d+) OK$", line)
        if match:
            argv = ast.literal_eval(match.group(2))
            commands.append({
                "sequence": int(match.group(1)),
                "command": argv[0],
                "target": argv[1] if len(argv) > 1 else None,
                "response_bytes": int(match.group(3)),
            })
    command_counts = {}
    for command in commands:
        command_counts[command["command"]] = command_counts.get(command["command"], 0) + 1
    temporary_boot = re.search(
        r"Sending 'boot\.img' \((\d+) KB\)\s+OKAY.*?Booting\s+OKAY(?:\s+\[[^\]]+\])?\s+Finished\. Total time: ([0-9.]+)s",
        text,
        re.DOTALL,
    )
    returned_usb = re.findall(r"Finished\. Total time: ([0-9.]+)s \['([^']+)'\]", text)
    boot_ok = re.search(r"returned boot_ok_ns ([0-9.]+)", text)
    return {
        "fastboot_session_count": len(fastboot_lines),
        "temporary_boot": {
            "image_kb": int(temporary_boot.group(1)) if temporary_boot else None,
            "finished_seconds": float(temporary_boot.group(2)) if temporary_boot else None,
        },
        "usb_ready": any(line.endswith("USB ready") for line in lines),
        "usb_command_count": len(commands),
        "usb_commands_sequential": [item["sequence"] for item in commands] == list(range(1, len(commands) + 1)),
        "usb_command_counts": command_counts,
        "install_window_start": any(item["command"] == "window-start" and item["target"] == "install" for item in commands),
        "install_window_end": any(item["command"] == "window-end" and item["target"] == "install" for item in commands),
        "returned_boot": {
            "finished_seconds": float(returned_usb[-1][0]) if returned_usb else None,
            "usb_ids": [item[1] for item in returned_usb][-1:],
            "boot_ok_ns": float(boot_ok.group(1)) if boot_ok else None,
            "restored_to_fastboot": bool(fastboot_lines) and returned_usb and returned_usb[-1][1] == "18d1:d00d",
        },
    }


def parse_console(text):
    lines = text.splitlines()
    windows = []
    boot_line = None
    for line_number, line in enumerate(lines, 1):
        match = re.search(r"\[c3-window\] event=(start|end) name=install(?:\s+(.*))?$", line)
        if match:
            fields = {}
            for key, value in re.findall(r"([A-Za-z_]+)=(\d+)", match.group(2) or ""):
                fields[key] = int(value)
            windows.append({"line": line_number, "event": match.group(1), "fields": fields})
        if line.startswith("[c3-boot] "):
            boot_line = {key: int(value) for key, value in re.findall(r"([A-Za-z_]+)=(\d+)", line)}
    start_window, = [item for item in windows if item["event"] == "start"]
    end_window, = [item for item in windows if item["event"] == "end"]
    return {
        "install_start": start_window,
        "install_end": end_window,
        "boot": {
            key: boot_line[key]
            for key in ("probe", "start", "open", "swap", "frame", "retires", "on", "one", "multi", "stall", "long", "missed", "max_us", "mean_us", "hz")
            if key in boot_line
        },
        "watchdog_deadline_reached": any(line == "[c3-gui] watchdog deadline reached" for line in lines),
    }


def parse_metrics(raw):
    data = json.loads(raw)
    install, = [window for window in data["windows"] if window["name"] == "install"]
    selected = {}
    for key in (
        "name",
        "start_us",
        "end_us",
        "duration_ms",
        "frames_in_window",
        "retires",
        "intervals",
        "on_time",
        "one_miss",
        "multi_miss",
        "stall",
        "long_gaps",
        "missed_refreshes",
        "longest_ms",
        "mean_us",
        "hz",
        "gaps_over_50ms",
    ):
        if key in install:
            selected[key] = install[key]
    return {
        "schema": data["schema"],
        "errors_count": len(data["errors"]),
        "boot_ms": data["boot_ms"],
        "clients_count": len(data["clients"]),
        "install_window": selected,
        "retirement_paths": data["retirement_paths"],
        "gpu": data["gpu"],
        "metal_bad": data["metal"]["bad"],
        "scanout": data["scanout"],
    }


def inspect_original(segments, transfer, inspection):
    stat = ORIGINAL.stat()
    result = {
        "path": "~/Downloads/yuanshen_7.2.0.ipa",
        "bytes": stat.st_size,
        "mtime_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(timespec="seconds"),
        "readable": False,
        "permission_error": None,
        "size_matches_receipts": stat.st_size == transfer["size"] == inspection["bytes"],
        "full_sha256": None,
        "full_sha256_matches_transfer": None,
        "full_sha256_matches_inspection": None,
        "segment_matches": None,
        "zip": {
            "integrity_checked": False,
            "crc_clean": None,
            "entries_total": None,
            "file_entries": None,
            "directory_entries": None,
            "uncompressed_bytes": None,
            "encrypted_entries": None,
            "app_roots": None,
            "bundle_name": None,
            "bundle_version": None,
            "bundle_build": None,
            "matches_inspection": None,
        },
    }
    try:
        with ORIGINAL.open("rb") as handle:
            hasher = hashlib.sha256()
            while chunk := handle.read(8 * 1024**2):
                hasher.update(chunk)
            full_sha = hasher.hexdigest()
            matched = 0
            for segment in segments:
                local_sha = digest_range(handle, segment["start"], segment["end"])
                segment["local_sha256"] = local_sha
                segment["local_match"] = local_sha == segment["sha256"]
                matched += int(segment["local_match"])
    except PermissionError as error:
        result["permission_error"] = {
            "type": type(error).__name__,
            "errno": error.errno,
            "message": error.strerror,
        }
        return result
    result["readable"] = True
    result["full_sha256"] = full_sha
    result["full_sha256_matches_transfer"] = full_sha == transfer["full_sha256"]
    result["full_sha256_matches_inspection"] = full_sha == inspection["sha256"]
    result["segment_matches"] = {"matched": matched, "total": len(segments)}
    with zipfile.ZipFile(ORIGINAL) as archive:
        infos = archive.infolist()
        bad_entry = archive.testzip()
        file_entries = [info for info in infos if not info.is_dir()]
        names = archive.namelist()
        if len(names) != len(set(names)) or any(
            '..' in PurePosixPath(name).parts or name.startswith('/') or '\\' in name for name in names
        ):
            raise ValueError('IPA 路径异常或重复')
        app_roots = sorted({match[1] for name in names
                            if (match := re.match(r'(Payload/[^/]+\.app/)', name))})
        plist_path, = [name for name in names if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", name)]
        bundle = plistlib.loads(archive.read(plist_path))
        uncompressed_bytes = sum(info.file_size for info in infos)
        encrypted_entries = sum(bool(info.flag_bits & 1) for info in infos)
        count_matches = len(infos) == inspection["files"]
        root_matches = app_roots == [inspection["root"]] and plist_path == inspection["root"] + 'Info.plist'
        bundle_matches = (
            bundle["CFBundleIdentifier"] == inspection["bundle"]["CFBundleIdentifier"]
            and bundle["CFBundleName"] == inspection["bundle"]["CFBundleName"]
            and bundle["CFBundleShortVersionString"] == inspection["bundle"]["CFBundleShortVersionString"]
            and bundle["CFBundleVersion"] == inspection["bundle"]["CFBundleVersion"]
        )
        result["zip"] = {
            "integrity_checked": True,
            "crc_clean": bad_entry is None,
            "entries_total": len(infos),
            "file_entries": len(file_entries),
            "directory_entries": len(infos) - len(file_entries),
            "uncompressed_bytes": uncompressed_bytes,
            "encrypted_entries": encrypted_entries,
            "app_roots": app_roots,
            "bundle_name": bundle["CFBundleName"],
            "bundle_version": bundle["CFBundleShortVersionString"],
            "bundle_build": bundle["CFBundleVersion"],
            "matches_inspection": (
                count_matches
                and uncompressed_bytes == inspection["unzipped"]
                and encrypted_entries == inspection["encrypted_zip"]
                and root_matches
                and bundle_matches
                and bad_entry is None
            ),
        }
    return result


def build_report(evidence):
    checks = evidence["checks"]
    receipts = evidence["delivery_receipts"]
    original = evidence["local_archive"]
    install = evidence["delivery_receipts"]["installation"]
    device = evidence["real_device_restore"]
    screenshot = device["screenshot"]
    fingerprints = evidence["source_fingerprints"]
    ack = receipts["acknowledged"]
    samples = receipts["sampling"]["events"]
    error = install["system_rejection"]
    if original["permission_error"]:
        original_line = (
            f"- 本地原始 IPA `{original['path']}`：{original['bytes']:,} 字节，读取状态为阻断"
            f"（{original['permission_error']['type']}，errno={original['permission_error']['errno']}，"
            f"{original['permission_error']['message']}）。"
        )
        segment_line = f"- 逐段内容散列：本地重新计算 {checks['segment_hashes_verified']} 段，其余 {ack['count']} 段受原始 IPA 权限阻断。"
        zip_line = (
            f"- 整包 ZIP：`inspection.json` 记录 files={original['inspection']['files']}、"
            f"unzipped={original['inspection']['unzipped']:,}、root=`{original['inspection']['root']}`、"
            f"encrypted_zip={original['inspection']['encrypted_zip']}、signed={str(original['inspection']['signed']).lower()}、"
            f"provision={str(original['inspection']['provision']).lower()}、first_corrupt_entry="
            f"{'null' if original['inspection']['first_corrupt_entry'] is None else original['inspection']['first_corrupt_entry']}。"
            "原始 IPA 不可读，ZIP 逐项 CRC 与解压大小复核未完成。"
        )
    else:
        original_line = (
            f"- 本地原始 IPA `{original['path']}`：{original['bytes']:,} 字节，"
            f"整包 SHA-256 为 `{original['full_sha256']}`。"
        )
        segment_line = f"- 逐段内容散列：{checks['segment_hashes_verified']}/{ack['count']} 段与本地区间一致。"
        zip_line = (
            f"- 整包 ZIP：CRC 校验通过={str(original['zip']['crc_clean']).lower()}，"
            f"文件数={original['zip']['file_entries']}，解压字节={original['zip']['uncompressed_bytes']:,}，"
            f"与 `inspection.json` 一致={str(original['zip']['matches_inspection']).lower()}。"
        )
    report = f"""# 原神 IPA 投递证据核查

核查状态：`{evidence['status']}`。程序与产物位于 `sprints/20261215/ipa-delivery/`，运行过程只读取指定现场文件、`inspection.json` 与原始 IPA，只写入 `evidence.json` 与 `report.md`。未访问设备，未修改原始数据，未执行 Git 写入操作。

## 文件指纹

- `install.log`：{fingerprints['install.log']['bytes']:,} 字节，{fingerprints['install.log']['lines']} 行，SHA-256 `{fingerprints['install.log']['sha256']}`。
- `boot.log`：{fingerprints['boot.log']['bytes']:,} 字节，{fingerprints['boot.log']['lines']} 行，SHA-256 `{fingerprints['boot.log']['sha256']}`。
- `console.log`：{fingerprints['console.log']['bytes']:,} 字节，{fingerprints['console.log']['lines']} 行，SHA-256 `{fingerprints['console.log']['sha256']}`。
- `metrics.json`：{fingerprints['metrics.json']['bytes']:,} 字节，SHA-256 `{fingerprints['metrics.json']['sha256']}`。
- `store-15.png`：{fingerprints['store-15.png']['bytes']:,} 字节，SHA-256 `{fingerprints['store-15.png']['sha256']}`。
- `inspection.json`：{fingerprints['inspection.json']['bytes']:,} 字节，SHA-256 `{fingerprints['inspection.json']['sha256']}`。
{original_line}

## 回执与区间

- `transfer` 从偏移 {receipts['transfer']['offset']:,} 继续，目标总长 {receipts['transfer']['size']:,}，声明的整包 SHA-256 为 `{receipts['transfer']['full_sha256']}`。
- `acknowledged` 共 {ack['count']} 段，首段起点 {ack['first_start']:,}，末段终点 {ack['last_end']:,}，连续覆盖 {ack['covered_bytes']:,} 字节。区间连续性={str(ack['contiguous_from_transfer_offset']).lower()}，块数校验={str(ack['chunks_match_intervals']).lower()}，`stat.size` 校验={str(ack['stat_size_matches_segment_end']).lower()}，inode 恒定={str(ack['stat_inode_constant']).lower()}。
- `inspection.json` 记录 bytes={original['inspection']['bytes']:,}，整包 SHA-256 为 `{original['inspection']['sha256']}`，与 `transfer` 一致={str(checks['transfer_sha_matches_inspection']).lower()}。
{segment_line}
{zip_line}
- `sampled` 两次记录分别为 {samples[0]['blocks']} 块/{samples[0]['bytes']:,} 字节与 {samples[1]['blocks']} 块/{samples[1]['bytes']:,} 字节，每块 {samples[0]['block_size']:,} 字节。最终 189 块只占整包的 {receipts['sampling']['final_sampled_ratio'] * 100:.6f}%，日志未记录抽样偏移或块级散列，不能替代整包 SHA-256。

## 系统拒绝

- `install.log` 记录安装调用返回 `installed=0`，系统错误为 `{error['domain']} Code={error['code']}`，状态 `{error['status_hex']}`（{error['message']}）。
- 同步提取字段：`LibMISErrorNumber={error['lib_mis_error_number']}`，`LegacyErrorString={error['legacy_error']}`，`FunctionName={error['function_name']}`。
- 本地静态检查记录 `signed={str(original['inspection']['signed']).lower()}`、`provision={str(original['inspection']['provision']).lower()}`、`encrypted_zip={original['inspection']['encrypted_zip']}`；系统实际校验给出上述签名错误。报告保留两项记录，不推断签名失败的具体内部原因。未尝试绕过系统签名校验。

## 真机恢复

- `boot.log`：记录 {device['boot']['fastboot_session_count']} 次 fastboot 会话，临时 `boot.img` 为 {device['boot']['temporary_boot']['image_kb']:,} KB，启动命令完成；USB 就绪={str(device['boot']['usb_ready']).lower()}，{device['boot']['usb_command_count']} 条命令顺序完整，`install` 窗口开始={str(device['boot']['install_window_start']).lower()}，结束={str(device['boot']['install_window_end']).lower()}。
- 设备结束验证后回到 fastboot，返回 USB 标识 `{device['boot']['returned_boot']['usb_ids'][0]}`，`boot_ok_ns={device['boot']['returned_boot']['boot_ok_ns']}`，恢复标志={str(device['boot']['returned_boot']['restored_to_fastboot']).lower()}。
- `metrics.json`：schema={device['metrics']['schema']}，errors={device['metrics']['errors_count']}，首帧={device['metrics']['boot_ms']['first_frame']:,} ms；`install` 窗口 {device['metrics']['install_window']['start_us']:,} 至 {device['metrics']['install_window']['end_us']:,} us，持续 {device['metrics']['install_window']['duration_ms']:,} ms，retires={device['metrics']['install_window']['retires']}，GPU faults={device['metrics']['gpu']['faults']}，Metal bad={device['metrics']['metal_bad']}。
- `console.log`：`install` 窗口起止标记与 `metrics.json` 一致={str(checks['console_matches_metrics']).lower()}，结束帧率为 {device['console']['install_end']['fields']['hz']} Hz，watchdog 到期标记={str(device['console']['watchdog_deadline_reached']).lower()}。

## 截图核查

- `store-15.png`：{screenshot['width']}x{screenshot['height']}，ImageMagick 解码校验={str(screenshot['decoded_ok']).lower()}。
- 人工目视内容：App Store“游戏”页面显示“无法连接”“请检查网络连接”和“重试”按钮，未出现原神安装成功界面。该截图只记录 App Store 无法连接状态，不能证明原神已安装。

## 判定边界

- queue11/12 属于 WiFi 大量回传提前中断，本次仅核查 queue13 的实际投递、系统返回与设备恢复记录，不把 queue11/12 用于推断本次根因，也不对签名拒绝内部原因作无证据推断。
- 原始 IPA 当前被系统权限阻断，整包 SHA-256、47 段内容散列与 ZIP 逐项 CRC 尚未取得本地复算证据。允许读取该文件后重新运行 `python3 -B sprints/20261215/ipa-delivery/analyze_evidence.py` 即可完成同一套核验。
"""
    return report


def main():
    fingerprints = {}
    raw_inputs = {}
    for name, with_lines in (
        ("install.log", True),
        ("boot.log", True),
        ("console.log", True),
        ("metrics.json", False),
        ("store-15.png", False),
    ):
        entry, raw = fingerprint(Q13 / name, f".local/gfx-hil/queue13-system-install/{name}", with_lines)
        fingerprints[name] = entry
        raw_inputs[name] = raw
    entry, raw = fingerprint(INSPECTION, ".local/gfx-work/yuanshen/inspection.json", True)
    fingerprints["inspection.json"] = entry
    raw_inputs["inspection.json"] = raw

    install = parse_install(raw_inputs["install.log"].decode("utf-8"))
    inspection = parse_inspection(raw_inputs["inspection.json"])
    png = parse_png(Q13 / "store-15.png")
    boot = parse_boot(raw_inputs["boot.log"].decode("utf-8"))
    console = parse_console(raw_inputs["console.log"].decode("utf-8"))
    metrics = parse_metrics(raw_inputs["metrics.json"])
    original = inspect_original(
        install["acknowledged"]["segments"],
        install["transfer"],
        inspection,
    )
    original["inspection"] = {
        key: inspection[key]
        for key in (
            "bytes",
            "unzipped",
            "files",
            "root",
            "encrypted_zip",
            "signed",
            "provision",
            "first_corrupt_entry",
            "sha256",
            "bundle",
            "code_entries",
        )
    }
    segment_verified = sum(1 for segment in install["acknowledged"]["segments"] if segment["local_match"] is True)
    console_matches_metrics = (
        console["install_start"]["fields"]["us"] == metrics["install_window"]["start_us"]
        and console["install_end"]["fields"]["us"] == metrics["install_window"]["end_us"]
        and console["install_end"]["fields"]["retires"] == metrics["install_window"]["retires"]
        and console["boot"]["probe"] == metrics["boot_ms"]["probe"]
        and console["boot"]["frame"] == metrics["boot_ms"]["first_frame"]
    )
    checks = {
        "receipts_contiguous": install["acknowledged"]["contiguous_from_transfer_offset"],
        "receipt_chunks_match_intervals": install["acknowledged"]["chunks_match_intervals"],
        "receipt_stat_sizes_match": install["acknowledged"]["stat_size_matches_segment_end"],
        "receipt_inode_constant": install["acknowledged"]["stat_inode_constant"],
        "sampling_block_arithmetic_matches": all(sample["block_arithmetic_matches"] for sample in install["sampling"]["events"]),
        "sampling_not_full_hash": install["sampling"]["full_package_hash_claimed"] is False,
        "transfer_sha_matches_inspection": install["transfer"]["full_sha256"] == inspection["sha256"],
        "original_size_matches_receipts": original["size_matches_receipts"],
        "original_ipa_readable": original["readable"],
        "original_full_sha_verified": bool(
            original["readable"]
            and original["full_sha256_matches_transfer"]
            and original["full_sha256_matches_inspection"]
        ),
        "segment_hashes_verified": segment_verified,
        "zip_crc_verified": bool(original["zip"]["crc_clean"]),
        "zip_matches_inspection": bool(original["zip"]["matches_inspection"]),
        "system_signature_rejection_observed": install["installation"]["system_rejection"]["observed"],
        "device_restored_to_fastboot": boot["returned_boot"]["restored_to_fastboot"],
        "console_matches_metrics": console_matches_metrics,
        "screenshot_supports_install_success": False,
    }
    if not original["readable"]:
        status = "blocked_original_ipa_permission"
    elif all((
        checks["receipts_contiguous"],
        checks["receipt_chunks_match_intervals"],
        checks["receipt_stat_sizes_match"],
        checks["receipt_inode_constant"],
        checks["sampling_block_arithmetic_matches"],
        checks["transfer_sha_matches_inspection"],
        checks["original_size_matches_receipts"],
        checks["original_full_sha_verified"],
        segment_verified == install["acknowledged"]["count"],
        checks["zip_crc_verified"],
        checks["zip_matches_inspection"],
        checks["system_signature_rejection_observed"],
        checks["device_restored_to_fastboot"],
        checks["console_matches_metrics"],
    )):
        status = "verified"
    else:
        status = "verification_failed"
    evidence = {
        "schema": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": status,
        "scope": {
            "read_only": True,
            "device_access": False,
            "git_writes": False,
            "writes_only_to": "sprints/20261215/ipa-delivery/",
        },
        "source_fingerprints": fingerprints,
        "delivery_receipts": {
            "transfer": install["transfer"],
            "acknowledged": install["acknowledged"],
            "sampling": install["sampling"],
            "installation": install["installation"],
        },
        "local_archive": original,
        "real_device_restore": {
            "boot": boot,
            "metrics": metrics,
            "console": console,
            "screenshot": {
                **png,
                "manual_visual_review": {
                    "performed": True,
                    "observed_page": "App Store 游戏页",
                    "observed_text": ["无法连接", "请检查网络连接", "重试"],
                    "supports_install_success": False,
                },
            },
        },
        "checks": checks,
        "scope_limits": [
            "189 个 65,536 字节采样块只覆盖 12,386,304 字节，日志未记录抽样偏移或块级散列，不能替代整包 SHA-256。",
            "acknowledged 记录覆盖断点偏移至文件末尾，前 1,575,552,000 字节只有本日志中的抽样记录。",
            "queue11/12 属于 WiFi 大量回传提前中断，本次仅核查 queue13，不以此推断本次根因。",
            "store-15.png 显示 App Store 无法连接页面，不能证明原神安装成功。",
            "不推断签名拒绝的具体内部原因，未尝试绕过系统安全校验。",
        ],
    }
    evidence_path = OUT / "evidence.json"
    report_path = OUT / "report.md"
    evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(build_report(evidence), encoding="utf-8")
    print(json.dumps({
        "status": status,
        "original_ipa_readable": original["readable"],
        "segment_hashes_verified": segment_verified,
        "evidence": str(evidence_path.relative_to(ROOT)),
        "report": str(report_path.relative_to(ROOT)),
    }, ensure_ascii=False))
    if not original["readable"]:
        raise SystemExit(2)
    if status != "verified":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
