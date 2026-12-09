from difflib import unified_diff
import json
import os
from pathlib import Path
import plistlib
import re
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import tomli_w


work = Path(__file__).resolve().parent
project = work.parent.parent
core = project / "UniXNU"
run26 = work.parent / "sprint-hil-26-gfx-wifi"
base = run26 / "images"
checkout = work / "preflight-root/wt-b2-persist"
images = work / "images"
evidence = work / "evidence"
signed = work / "signed"
baseline = base / "elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img"
image_debug = images / "elish-v2-b2-persist-v4-sprint-hil-45-metrics-debug-hil.img"
image_inspector = checkout / "scripts/inspect-release-image.py"
kernel = images / "kernel.macho"
payload = "EFI/UniXNU/Payloads"
config = "EFI/UniXNU/unixnu.toml"
addon_name = "kernel.macho.gpuaddon"
trust_name = "kernel.macho.trustcache"
metal_prefix = "addons/NativeAdrenoMetal.bundle/"
metal_exe = metal_prefix + "NativeAdrenoMetal"
probe_exe = "bin/adrenoprobed"
probe_label = "org.blu-sharky.adrenoprobed"
probe_job = f"daemons/{probe_label}.plist"
probe_job_key = f"/System/Library/LaunchDaemons/{probe_label}.plist"
probe_job_properties = {
    "KeepAlive": {"SuccessfulExit": False},
    "POSIXSpawnType": "Interactive",
    "EnablePressuredExit": False,
    "ThrottleInterval": 1,
}
launchd_cache = "xpc/launchd.plist"
launchd_signature = launchd_cache + ".sig"
base_image_sha = "72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f"
base_recipe_sha = "1bcf1d8387794aaba2a9e9a1696bf8a099fc0e739bd116646f7e3969ae1a7768"
base_kernel_sha = "3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09"
run40_metal_cdhash = "fbc86af0192f79fc99b39a7aea9dcba09b7da9c1"
run42_probe_cdhash = "310966096c2df8beeb4e1008efec5dbf94d1672e"
base_board = run26 / "preflight-root/wt-b2-persist/board.toml"
base_board_sha = "2d196d2051c7ba66b21ad4c8cb16edd4aa735d08aecfa3d75233a2dc082082f4"
base_cdhashes = {
    metal_exe: "430b46ea233b9d93928c048a046b25867760784c",
    probe_exe: "11009900fee2780b253d1cfb520a4199d28bc61c",
}
ESP_SECTORS = 385024
ESP_BYTES = 188 * 1024 * 1024  # 197,132,288 bytes
BOOT_A_MAX_BYTES = 192 * 1024 * 1024  # 201,326,592 bytes

checks = runpy.run_path(str(image_inspector))
pack = runpy.run_path(str(work / "pack-b2-daily-addon.py"))
previous = runpy.run_path(str(run26 / "pack-sprint.py"))
archive = runpy.run_path(str(core / "scripts/addon-add-dir.py"))
require, run, digest, sha, toml = (checks[key] for key in ("require", "run", "file_sha", "sha", "toml"))


def run_utc(*args):
    result = subprocess.run(
        args, capture_output=True, env={**os.environ, "LC_ALL": "C", "TZ": "UTC"}
    )
    require(
        result.returncode == 0,
        f"{Path(args[0]).name} exited {result.returncode}: "
        f"{(result.stderr or result.stdout).decode(errors='replace').strip()}",
    )
    return result.stdout


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, data):
    path.write_text(checks["dumps"](data) + "\n")


def baseline_identity():
    for path, expected in ((baseline, base_image_sha), (base / "release-recipe.toml", base_recipe_sha),
                           (base / "kernel.macho", base_kernel_sha), (base_board, base_board_sha)):
        require(digest(path) == expected, f"Run 26 baseline hash differs: {path.name}")
    proof = read_json(evidence / "kernel-build-receipt.json")
    require(proof["baseline_kernel_sha256"] == base_kernel_sha and proof["kernel_sha256"] == digest(kernel),
            "Kernel build receipt does not bind these two kernels")
    return proof


def fingerprints():
    baseline_identity()
    recipe = toml(base / "release-recipe.toml")
    directory = evidence / "disassembly"
    directory.mkdir(exist_ok=True)
    observed = {}
    binaries = {"run26": base / "kernel.macho", "run45": kernel}
    for label, binary in binaries.items():
        audit = checks["Audit"]()
        observed[label] = checks["check_functions"](audit, recipe, binary, baseline=True)
        require(not any(audit.results.values()) and observed[label].keys() == recipe["kernel_function"].keys(),
                f"Kernel fingerprint inventory differs: {label}")
    changes = {}
    for name, rule in recipe["kernel_function"].items():
        before, after = (observed[label][name] for label in binaries)
        require(before["present"] and before["sha256"] == rule["sha256"] and after["present"] and
                all(after["patterns"].values()), f"Fingerprint contract differs: {name}")
        if before == after:
            continue
        changes[name] = {"baseline": before["sha256"], "candidate": after["sha256"],
                         "candidate_patterns": after["patterns"]}
        rows = []
        for label, binary in binaries.items():
            text = run("llvm-objdump-20", "-d", "--no-show-raw-insn",
                       f"--disassemble-symbols={rule['symbol']}", binary).decode()
            (directory / f"{name}-{label}.asm").write_text(text)
            instructions = re.findall(r"^\s*([0-9a-f]+):\s+(\S.*)$", text, re.M)
            start = int(instructions[0][0], 16)
            stop = int(instructions[-1][0], 16) + 4

            def relative(match):
                address = int(match[0], 16)
                return f"@{address - start:+#x}" if start <= address < stop else "@external"

            rows.append([re.sub(r"0x[0-9a-f]{12,}", relative, line) + "\n" for _, line in instructions])
        (directory / f"{name}.diff").write_text("".join(unified_diff(
            *rows, fromfile=f"Run 26 {rule['symbol']}", tofile=f"Run 45 {rule['symbol']}")))
    write_json(images / "kernel-fingerprints.json", {
        "baseline_kernel_sha256": base_kernel_sha,
        "candidate_kernel_sha256": digest(kernel),
        "changed": changes,
        "observed": observed,
    })
    print(f"Compared {len(recipe['kernel_function'])} fingerprints: {len(changes)} changed")
    for name, values in changes.items():
        print(name, values["candidate"])


def update_boot_args(entry, board, recipe):
    args = entry["args"].split()
    require(len(entry["args"].encode("ascii")) == 981 and args == board["payload"]["kernel_args"],
            "Run 26 boot words differ from the audited board")
    args.remove("elish-touch-diag=0")
    args[args.index("elish-gui-probe-seconds=300")] = "elish-gui-probe-seconds=600"
    args[args.index("elish-hil-run=b2da7a0000000004")] = "elish-hil-run=b2da7a000000044a"
    require(2836 * 1024 * 1024 == 0xB1400000, "Memory floor aliases differ")
    args[args.index("memory-outside-floor=0xb1400000")] = "memory-outside-floor=2836M"
    require("elish-usb-log=1" in args, "Expected elish-usb-log=1 in baseline boot args")
    args.append("elish-debug=1")
    debug_args = " ".join(args)
    debug_count = len(debug_args.encode("ascii"))
    require(debug_count == 971 and debug_count <= recipe["safety"]["boot_args_max"],
            f"Debug boot arguments exceed contract: {debug_count}")

    board["payload"]["kernel_args"] = args
    rules = recipe["boot_args"]
    rules["variant"] = {
        "-nodog.img": {
            "elish-gui-probe-seconds": "elish-gui-probe-seconds=0",
            "elish-usb-log": "elish-usb-log=0",
            "elish-debug": "elish-debug=1",
        },
        "-debug-hil.img": {
            "elish-gui-probe-seconds": "elish-gui-probe-seconds=600",
            "elish-usb-log": "elish-usb-log=1",
            "elish-debug": "elish-debug=1",
        },
    }
    rules["consumer"]["elish-touch-diag"]["optional"] = True
    rules["consumer"]["memory-outside-floor"]["evidence"] += ". XNU bootargs.c getval accepts 2836M"
    rules["consumer"]["elish-debug"] = {
        "binary": "kernel", "also": ["adrenoprobed"],
        "optional": True,
        "pattern": "elish-debug=[01]",
        "markers": {"adrenoprobed": "elish-debug=1"},
        "evidence": "elish_debug_device.inc and NativeElishDebug.mm check elish-debug (idle LAN diagnostics enabled; USB CDC disabled on -nodog.img)",
    }
    return debug_args, debug_count


def trust_replacements(original, scratch, updates):
    modules, trusted = pack["trust_hashes"](original)
    old_hashes = set(updates)
    require(old_hashes <= trusted and set(updates.values()).isdisjoint(trusted),
            "Old or new executable CDHashes differ from the verified trust inventory")
    changed = []
    new_modules = list(modules)
    builder = core / "scripts/trust-append-module.py"
    temporary = scratch / "trust-base.bundle"
    appended = scratch / "trust-derived.bundle"
    remaining = set(updates)
    for index, module in enumerate(modules):
        values = pack["trust_module_hashes"](module)
        matches = set(values) & old_hashes
        if not matches:
            continue
        require(matches <= remaining, "Duplicate superseded CDHash in owner modules")
        remaining -= matches
        others = modules[:index] + modules[index + 1:]
        temporary.write_bytes(previous["serialize_trust"](others))
        run(sys.executable, builder, temporary, appended, *sorted(values))
        reconstructed, _ = pack["trust_hashes"](appended)
        require(reconstructed == [*others, module], f"Run 26 module {index} is not canonical")
        replacement = (set(values) - matches) | {updates[item] for item in matches}
        run(sys.executable, builder, temporary, appended, *sorted(replacement))
        produced, _ = pack["trust_hashes"](appended)
        require(produced[:-1] == others, "Unrelated trust modules changed")
        new_modules[index] = produced[-1]
        changed.append(index)
    require(not remaining, "A superseded CDHash was not replaced")
    result = images / trust_name
    result.write_bytes(previous["serialize_trust"](new_modules))
    actual, actual_hashes = pack["trust_hashes"](result)
    require(actual == new_modules and actual_hashes == (trusted - old_hashes) | set(updates.values()),
            "Canonical trust readback differs")
    return {"modules_changed": changed, "baseline_modules": list(map(sha, modules)),
            "candidate_modules": list(map(sha, new_modules))}


def replace_addon(input_file, trust_file, scratch):
    records = archive["read"](input_file)
    original = {name: data for name, _, data in records}
    require(len(original) == len(records), "Duplicate addon entry")
    bundle = signed / "NativeAdrenoMetal.bundle"
    updates = {metal_prefix + path.relative_to(bundle).as_posix(): path.read_bytes()
               for path in bundle.rglob("*") if path.is_file()}
    require(updates.keys() == {name for name in original if name.startswith(metal_prefix)}, "Metal bundle paths changed")
    updates[probe_exe] = (signed / "adrenoprobed").read_bytes()
    require(pack["verify_metal_bundle"](original) == base_cdhashes[metal_exe], "Run 26 Metal seal differs")
    candidate_hashes = {metal_exe: pack["verify_metal_bundle"](updates, expect_frontend_publish=False),
                        probe_exe: pack["executable_cdhash"](updates[probe_exe], expected_shift=12)}
    require(candidate_hashes == {metal_exe: (signed / "metal.cdhash").read_text().strip(),
                                 probe_exe: (signed / "adrenoprobed.cdhash").read_text().strip()},
            "Packed CDHashes differ from macOS codesign")
    require(candidate_hashes[metal_exe] not in {base_cdhashes[metal_exe], run40_metal_cdhash},
            "Run 43 NativeAdrenoMetal CDHash must differ from Run 26 and Run 40")
    require(candidate_hashes[probe_exe] not in {run42_probe_cdhash, base_cdhashes[probe_exe]},
            "adrenoprobed CDHash must differ from Run 26 and Run 42")
    require(pack["executable_cdhash"](original[probe_exe], expected_shift=12) == base_cdhashes[probe_exe],
            "Run 26 adrenoprobed signature differs")
    expected_grants = {
        "com.apple.private.security.no-container": True,
        "com.apple.security.iokit-user-client-class": ["AGXDeviceUserClient"],
        **{f"com.apple.private.logging.{kind}": True for kind in ("admin", "diagnostic", "stream")},
    }
    for data in (original[probe_exe], updates[probe_exe]):
        _, slots = pack["executable_signature"](data)
        require(plistlib.loads(slots[5][8:]) == expected_grants, "adrenoprobed entitlements differ")

    launchd = plistlib.loads(original[launchd_cache])
    cached_job = launchd["LaunchDaemons"][probe_job_key]
    job = plistlib.loads(original[probe_job])
    require(cached_job == job and job["Label"] == probe_label, "Run 26 adrenoprobed jobs differ")
    for entry in (job, cached_job):
        entry.update(probe_job_properties)
    updates[probe_job] = plistlib.dumps(job, fmt=plistlib.FMT_BINARY, sort_keys=False)
    updates[launchd_cache] = plistlib.dumps(launchd, fmt=plistlib.FMT_BINARY, sort_keys=False)
    template = original[launchd_signature]
    require(pack["sign_cache"](original[launchd_cache], template) == template,
            "Run 26 launchd cache signature differs")
    updates[launchd_signature] = pack["sign_cache"](updates[launchd_cache], template)
    baseline_hashes = {
        **base_cdhashes,
        launchd_cache: pack["cdhash"](pack["signed_slots"](template)[0], original[launchd_cache]),
    }
    candidate_hashes[launchd_cache] = pack["cdhash"](
        pack["signed_slots"](updates[launchd_signature])[0], updates[launchd_cache])
    for name in (launchd_cache, launchd_signature):
        path = images / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(updates[name])

    jetsam_path = "daemons/com.apple.jetsamproperties.J120.plist"
    jetsam_plist = plistlib.loads(original[jetsam_path])
    jetsam_calibrations = [
        ("Daemon", "com.apple.SpringBoard", {"ActiveSoftMemoryLimit": 768, "InactiveSoftMemoryLimit": 512}),
        ("SystemApp", "com.apple.chrono.WidgetRenderer-Default", {"ActiveSoftMemoryLimit": 384, "InactiveSoftMemoryLimit": 256}),
        ("SystemXPCService", "com.apple.MapKit.SnapshotService", {"ActiveSoftMemoryLimit": 384, "InactiveHardMemoryLimit": 384}),
        ("XPCService", "com.apple.springboard.SBRendererService", {"ActiveSoftMemoryLimit": 512, "InactiveHardMemoryLimit": 256}),
        ("Extension", "com.apple.posterkit.provider", {"ActiveSoftMemoryLimit": 256, "InactiveHardMemoryLimit": 256}),
    ]
    jetsam_section_overrides = []
    for sec, label, patch_vals in jetsam_calibrations:
        entry = jetsam_plist["Version4"][sec]["Override"][label]
        stock = dict(entry)
        entry.update(patch_vals)
        jetsam_section_overrides.append({"section": sec, "label": label, "stock": stock, "expected": dict(entry)})
    updates[jetsam_path] = plistlib.dumps(jetsam_plist, fmt=plistlib.FMT_BINARY, sort_keys=False)
    (images / "com.apple.jetsamproperties.J120.plist").write_bytes(updates[jetsam_path])

    delta = {name: {"baseline": sha(original[name]), "candidate": sha(data)}
             for name, data in updates.items() if original[name] != data}
    expected = {
        probe_exe, probe_job, launchd_cache, launchd_signature, metal_exe,
        metal_prefix + "gpu-build.json", metal_prefix + "_CodeSignature/CodeResources", jetsam_path,
    }
    require(delta.keys() == expected, f"Unexpected addon changes: {sorted(delta)}")
    modified = [(name, mode, updates.get(name, data)) for name, mode, data in records]
    archive["write"](images / addon_name, modified)
    require(archive["read"](images / addon_name) == modified, "Addon readback differs")
    trust = trust_replacements(trust_file, scratch,
                               {baseline_hashes[name]: value for name, value in candidate_hashes.items()})
    proof = {"paths": len(records), "changed_paths": delta, "baseline_cdhashes": baseline_hashes,
             "candidate_cdhashes": candidate_hashes, "jetsam_section_overrides": jetsam_section_overrides, **trust}
    write_json(images / "addon-receipt.json", proof)
    return proof


def pin_input(recipe, path):
    target = checkout / "inputs/run27" / path.name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, target)
    identity = "run27-" + path.name
    recipe["input"][identity] = {"path": target.relative_to(checkout).as_posix(), "sha256": digest(target)}
    return identity


def bind_recipe(recipe, board, link, addon):
    observed = read_json(images / "kernel-fingerprints.json")
    reviewed = read_json(work / "inputs/reviewed-fingerprints.json")
    require(observed["candidate_kernel_sha256"] == reviewed["candidate_kernel_sha256"] == digest(kernel) and
            observed["baseline_kernel_sha256"] == reviewed["baseline_kernel_sha256"] == base_kernel_sha and
            observed["changed"].keys() == reviewed["changes"].keys(), "Fingerprint review covers another binary")
    for name, change in observed["changed"].items():
        review = reviewed["changes"][name]
        require(review["sha256"] == change["candidate"] and review["reason"], f"Unreviewed fingerprint: {name}")
        recipe["kernel_function"][name]["sha256"] = change["candidate"]

    group = recipe["component"]
    common = [pin_input(recipe, path) for path in (
        work / "pack-run44.py", work / "pack-b2-daily-addon.py", work / "run44-wsl.sh",
        image_inspector,
    )]
    safari_patches = (
        "safari-submission.patch", "safari-webkit-completion.patch", "safari-surface-flush-fix.patch",
        "safari-tile-sync.patch", "safari-bridge-wait-submitted.patch", "safari-host-page-shadow.patch",
        "safari-bridge-host-policy.patch", "safari-render-server-checked.patch", "safari-single-sync.patch",
    )
    metal_patches = (*safari_patches, "metal-rotated-framebuffer-row-pitch.patch", "metal-rotated-tiled-fastpath.patch", "metal-sandbox-shader-cache.patch")
    daemon_patches = (
        "adrenoprobed-hotdebug.patch",
        "native-elish-debug-binmode-persist.patch",
        "native-elish-debug-force-migration.patch",
        "native-elish-debug-clear-migration.patch", "adrenoprobed-metrics-window.patch",
    )
    patch_names = {
        "kernel": (
            "kernel-hotdebug-fast.patch", "route-wb-rssi-bounds.patch", "usb-cdc-fast.patch",
            "qcom-dwc3-chain-pipeline.patch", "elish-ufs-debug-frame-continuity.patch",
            "elish-debug-device-512k-ring.patch", "pmap-batch-wimg-flush.patch",
            "native-legacy-display-uncached-read.patch", "native-legacy-display-blank-backlight.patch",
            "gpu-memlimit-admission-and-gles.patch",
            "usb-unplug-recovery-and-no-spin.patch",
            "backlight-bl-enable-and-buttons-reliability.patch",
            "boot-frame-metrics.patch", "smb5-icl-power-event.patch",
        ),
        "NativeAdrenoMetal": metal_patches,
        "adrenoprobed": daemon_patches,
        f"Payloads/{addon_name}": (*metal_patches, *daemon_patches),
        f"Payloads/{trust_name}": (),
        "com.apple.jetsamproperties.J120.plist": (),
        launchd_cache: (),
        launchd_signature: (),
    }
    script_names = {
        "kernel": ("build-run44-kernel.py", "prepare-run44.sh", "review-run45-fingerprints.py"),
        "NativeAdrenoMetal": ("build-run44-graphics.sh", "graphics-metadata.py", "sign-run44.sh"),
        "adrenoprobed": ("build-run45-daemon.sh", "sign-daemon.sh"),
        f"Payloads/{addon_name}": (),
        f"Payloads/{trust_name}": (),
        "com.apple.jetsamproperties.J120.plist": (),
        launchd_cache: (),
        launchd_signature: (),
    }
    component_paths = {
        "kernel": kernel,
        "NativeAdrenoMetal": signed / "NativeAdrenoMetal.bundle/NativeAdrenoMetal",
        "adrenoprobed": signed / "adrenoprobed",
        f"Payloads/{addon_name}": images / addon_name,
        f"Payloads/{trust_name}": images / trust_name,
        "com.apple.jetsamproperties.J120.plist": images / "com.apple.jetsamproperties.J120.plist",
        launchd_cache: images / launchd_cache,
        launchd_signature: images / launchd_signature,
    }
    group["kernel"]["source_pins"].update(
        run45_build_receipt_sha256=digest(evidence / "kernel-build-receipt.json"),
        run45_reviewed_fingerprints_sha256=digest(work / "inputs/reviewed-fingerprints.json"),
        run26_kernel_sha256=link["baseline_kernel_sha256"],
        run45_kernel_macho_sha256=digest(kernel),
        **{f"run45_{name.replace('.', '_')}_sha256": value for name, value in link["sources"].items()},
    )
    kreq = group["kernel"]["required_strings"]
    kreq[kreq.index("display blank=%d saved=%u verified=%d attempts=%u")] = "display blank=%d saved=%u en=0x%02x verified=%d attempts=%u"
    kreq.extend(("[usb-restore]", "elish_dbg", "NativeSandboxGrantMinMemMB", "AppleMetalGLRenderer",
                 "[c3-boot] probe=", "[c3-window] event=start", "[c3-window] event=end",
                 "[c3-battery] smb5-icl power-event", "system-capability"))
    group["kernel"]["debug_variant"] = "-debug-hil.img"
    kreq.extend(("[c3-retire] retired=", "[c3-retire-gap] start_us="))
    recipe["overlay"]["launchd_programs"][probe_label]["properties"] = probe_job_properties
    recipe["overlay"]["jetsam_section_overrides"] = addon["jetsam_section_overrides"]
    group["com.apple.jetsamproperties.J120.plist"]["source_pins"]["run44_jetsam_plist_sha256"] = digest(images / "com.apple.jetsamproperties.J120.plist")
    group["NativeAdrenoMetal"]["source_pins"].update(
        run26_combined_metal_source_id=group["NativeAdrenoMetal"]["source_pins"]["combined_metal_source_id"],
        run26_rust_bridge_sha256=group["NativeAdrenoMetal"]["source_pins"]["rust_bridge_sha256"],
        combined_metal_source_id=(evidence / "metal-source-id.txt").read_text().strip(),
        rust_bridge_sha256=digest(work / "metal-input/bridge/libadreno_metal_bridge.a"),
        run40_cdhash=run40_metal_cdhash,
        run43_cdhash=addon["candidate_cdhashes"][metal_exe],
        run43_metal_patch_sha256=digest(work / "inputs/metal-rotated-framebuffer-row-pitch.patch"),
        run44_tiled_patch_sha256=digest(work / "inputs/metal-rotated-tiled-fastpath.patch"),
        run44_cache_patch_sha256=digest(work / "inputs/metal-sandbox-shader-cache.patch"),
        run43_native_adreno_metal_sha256=digest(signed / "NativeAdrenoMetal.bundle/NativeAdrenoMetal"),
        run43_gpu_build_json_sha256=digest(signed / "NativeAdrenoMetal.bundle/gpu-build.json"),
    )
    metal_rules = group["NativeAdrenoMetal"]
    for marker in ("tu_darwin_note", "BoPublish", "surfaceImport", "BoPublish rejected"):
        metal_rules["required_strings"].remove(marker)
    metal_rules["required_strings"].extend(("useResources:count:usage:stages:", "commitAndWaitUntilSubmitted"))
    metal_rules["forbidden_strings"].extend(("BoPublish", "/private/var/ngpu/debug/surface-flush"))
    group["adrenoprobed"]["debug_variant"] = "-debug-hil.img"
    group["adrenoprobed"]["required_strings"] = [
        "/dev/elish_dbg", "elish-debug=1", "EDBB", "oslog-query", "oslog-stream", "pluginkit",
        "LoggingSupport", "/private/var/tmp/elish-debug.lock", "CFPropertyListCreateWithData",
        "screenshot", "screenshot-crop", "tap", "swipe", "force-migration", "clear-migration",
        "window-start", "window-end", "--gpu-log-worker", "launchd-state",
    ]
    group["adrenoprobed"]["source_pins"].update(
        run26_cdhash=base_cdhashes[probe_exe],
        run40_cdhash="f60d7fc24f5fab553142bee2bee4960b0b98ea06",
        run41_cdhash="f6dfdb9626fbc0d1e6e9441c73e1e8d93df2db59",
        run42_cdhash=run42_probe_cdhash,
        run45_cdhash=addon["candidate_cdhashes"][probe_exe],
        run45_native_elish_debug_mm_sha256=digest(work / "daemon-source/NativeElishDebug.mm"),
        run45_native_adreno_probe_daemon_cpp_sha256=digest(work / "daemon-source/NativeAdrenoProbeDaemon.cpp"),
        run45_adrenoprobed_unsigned_sha256=digest(work / "adrenoprobed.unsigned"),
    )
    recipe["payload"]["esp_bytes"] = ESP_BYTES
    recipe["payload"]["esp_sectors"] = ESP_SECTORS
    recipe["payload"]["esp_note"] = (
        "Fresh deterministic 188 MiB (197132288 B, 385024 sectors) FAT32 ELISHESP container "
        "so packed boot image fits <= 192 MiB (201326592 B) boot_a partition"
    )
    for component, names in patch_names.items():
        spec = group[component]
        spec["patches"].extend(pin_input(recipe, work / "inputs" / name) for name in names)
        spec["scripts"].extend([*common, *(pin_input(recipe, work / name) for name in script_names[component])])
        spec["source_pins"].update(run26_image_sha256=base_image_sha, run26_recipe_sha256=base_recipe_sha)
    closed_inventory = sorted({
        patch_id for spec in group.values() for patch_id in spec.get("patches", [])
    })
    for patch_id in closed_inventory:
        recipe["input"][patch_id].setdefault("path", f"patches/xnu/upstream/{patch_id}.patch")
    recipe.setdefault("patches", {})["closed_inventory"] = closed_inventory
    recipe_path = checkout / "release-recipe.toml"
    recipe_path.write_text(tomli_w.dumps(recipe))
    shutil.copyfile(recipe_path, images / recipe_path.name)
    board_path = checkout / "board.toml"
    board_path.write_text(tomli_w.dumps(board))
    shutil.copyfile(board_path, images / board_path.name)
    (evidence / "release-recipe.diff").write_text("".join(unified_diff(
        (base / recipe_path.name).read_text().splitlines(keepends=True), recipe_path.read_text().splitlines(keepends=True),
        fromfile="Run 26 release-recipe.toml", tofile="Run 45 release-recipe.toml")))

    base_receipt = read_json(base / "build-receipt.json")
    require(base_receipt["image_sha256"] == base_image_sha and base_receipt["recipe_sha256"] == base_recipe_sha,
            "Run 26 release receipt differs")
    for name, path in component_paths.items():
        spec = group[name]
        base_receipt["components"][name] = {
            "artifact_sha256": digest(path), "source_pins": spec["source_pins"],
            **{kind: [{"id": item, "sha256": recipe["input"][item]["sha256"]} for item in spec[kind]]
               for kind in ("patches", "scripts")},
        }
    base_receipt.update(image_sha256=digest(image_debug), recipe_sha256=digest(recipe_path))
    write_json(images / "build-receipt-debug-hil.json", base_receipt)


def pack_variant(label, target_image, adt_file, scratch_data_file, config_path, arguments, fields, firmware, inventory, scratch, recipe):
    fat = scratch / f"fat-{label}.img"
    run_utc("mformat", "-C", "-F", "-T", str(ESP_SECTORS), "-v", "ELISHESP", "-N", "53484e47", "-i", str(fat), "::")
    require(fat.stat().st_size == ESP_BYTES, f"FAT32 container size differs ({label}): {fat.stat().st_size}")
    run_utc("mmd", "-i", str(fat), "::/EFI", "::/EFI/UniXNU", "::/EFI/UniXNU/Payloads")

    all_files = {
        config: config_path,
        f"{payload}/kernel.macho": kernel,
        f"{payload}/kernel.macho.adt": adt_file,
        f"{payload}/{addon_name}": images / addon_name,
        f"{payload}/{trust_name}": images / trust_name,
        f"{payload}/scratch-data.img": scratch_data_file,
    }
    for name, path in all_files.items():
        run_utc("mcopy", "-i", str(fat), str(path), f"::/{name}")
    run("fsck.fat", "-n", fat)
    require(run("fatlabel", fat).decode().strip() == "ELISHESP", "FAT label mismatch")

    changes = {
        f"{payload}/kernel.macho": kernel,
        f"{payload}/{addon_name}": images / addon_name,
        f"{payload}/{trust_name}": images / trust_name,
        config: config_path,
    }
    mkbootimg = project / "wt-b2-persist/build/offline/preflight/tools/usr/bin/mkbootimg"
    pins = recipe["component"][f"Payloads/{addon_name}"]["source_pins"]
    gki = run26 / "android-tools/gki/generate_gki_certificate.py"
    require(digest(mkbootimg) == pins["android_mkbootimg_sha256"] and
            digest(gki) == pins["android_gki_helper_sha256"], "Android repacker inputs differ")
    arg_list = arguments[:-1].decode().split("\0")
    ramdisk_idx = arg_list.index("--ramdisk") + 1
    arg_list[ramdisk_idx] = str(fat)
    run(sys.executable, mkbootimg, *arg_list, "-o", target_image)
    img_size = target_image.stat().st_size
    require(img_size <= BOOT_A_MAX_BYTES, f"{target_image.name} exceeds 192 MiB boot_a: {img_size}")
    out_dir = scratch / f"readback-{label}"
    read_fields, packed_fat, packed_firmware, issues = checks["unpack"](target_image, out_dir, recipe["safety"])
    expected_fields = {**fields, "ramdisk size": str(ESP_BYTES)}
    require(not issues and read_fields == expected_fields and digest(packed_fat) == digest(fat) and
            digest(packed_firmware) == digest(firmware), f"Android repack readback differs ({label}): {issues}")
    run("fsck.fat", "-n", packed_fat)
    require(run("fatlabel", packed_fat).decode().strip() == "ELISHESP", "Packed FAT label mismatch")
    after = previous["inventory"](packed_fat, out_dir / "files")
    delta = {name: digest(path) for name, path in changes.items()}
    expected = inventory | delta
    unexpected = sorted(name for name in after.keys() | expected.keys() if after.get(name) != expected.get(name))
    require(not unexpected and all(value != inventory[name] for name, value in delta.items()),
            f"Four-file FAT readback mismatch ({label}): {unexpected}")
    return after, delta, digest(packed_fat), digest(packed_firmware), img_size


def pack_image():
    link = baseline_identity()
    recipe = toml(base / "release-recipe.toml")
    board = toml(base_board)
    with TemporaryDirectory(dir=work / "tmp", prefix="pack-") as directory:
        scratch = Path(directory)
        old = scratch / "run26"
        files = old / "files"
        fields, fat_orig, firmware, issues = checks["unpack"](baseline, old, recipe["safety"])
        require(not issues and digest(firmware) == recipe["safety"]["darwinboot_transport_sha256"],
                f"Run 26 transport differs: {issues}")
        inventory = previous["inventory"](fat_orig, files)
        require(inventory[f"{payload}/kernel.macho"] == base_kernel_sha, "Packed Run 26 kernel differs")
        adt_file = files / payload / "kernel.macho.adt"
        scratch_data_file = files / payload / "scratch-data.img"

        boot_debug = toml(files / config)
        entry_debug, = [item for item in boot_debug["entry"] if item["type"] == "xnu"]
        debug_args, debug_count = update_boot_args(entry_debug, board, recipe)
        entry_debug["args"] = debug_args
        cfg_debug = images / "unixnu-debug-hil.toml"
        cfg_debug.write_text(tomli_w.dumps(boot_debug))

        addon = replace_addon(files / payload / addon_name, files / payload / trust_name, scratch)
        arguments = run("unpack_bootimg", "--boot_img", baseline, "--out", old, "--format=mkbootimg", "-0")
        require(arguments.endswith(b"\0"), "Malformed Android image arguments")

        after_debug, delta_debug, esp_debug, fw_debug, size_debug = pack_variant(
            "debug-hil", image_debug, adt_file, scratch_data_file, cfg_debug,
            arguments, fields, firmware, inventory, scratch, recipe)
        write_json(images / "fat-inventory.json", {
            "run26": inventory, "run45_debug_hil": after_debug,
            "changed": sorted(delta_debug),
            "esp_bytes": ESP_BYTES, "esp_sectors": ESP_SECTORS,
            "debug_hil_image_bytes": size_debug,
        })
        proof = {
            "baseline_sha256": base_image_sha,
            "esp_bytes": ESP_BYTES,
            "esp_sectors": ESP_SECTORS,
            "debug_hil": {
                "image_sha256": digest(image_debug), "image_bytes": size_debug, "fat_delta": delta_debug,
                "boot_args": debug_args, "boot_args_bytes": debug_count,
                "esp_sha256": esp_debug, "darwinboot_sha256": fw_debug,
            },
            "cdhashes": addon["candidate_cdhashes"],
        }
    bind_recipe(recipe, board, link, addon)
    proof.update(
        recipe_sha256=digest(images / "release-recipe.toml"),
        receipt_debug_hil_sha256=digest(images / "build-receipt-debug-hil.json"),
    )
    write_json(images / "pack-receipt.json", proof)
    print(f"Packed {image_debug.name} {proof['debug_hil']['image_sha256']} ({size_debug} B, {debug_count} arg B)")


def verify():
    baseline_identity()
    packed = read_json(images / "pack-receipt.json")
    addon = read_json(images / "addon-receipt.json")
    recipe_path = images / "release-recipe.toml"
    report_dir = work / "preflight-debug-hil"
    receipt_path = images / "build-receipt-debug-hil.json"
    recipe = toml(recipe_path)
    receipt = read_json(receipt_path)
    verdict = read_json(report_dir / "report.json")
    before, after = verdict["baseline"], verdict["target"]
    debug = packed["debug_hil"]
    require(0 < image_debug.stat().st_size <= BOOT_A_MAX_BYTES, f"{image_debug.name} must fit 192 MiB boot_a")
    require(verdict["verdict"] == "PASS" and verdict["blocks"] == 0 and verdict["summary"] == "PASS (0 blocks)" and
            "**PASS (0 blocks)**" in (report_dir / "report.md").read_text() and
            before["image_sha256"] == base_image_sha and
            after["image_sha256"] == digest(image_debug) == receipt["image_sha256"] == debug["image_sha256"] and
            verdict["recipe_sha256"] == digest(recipe_path) == receipt["recipe_sha256"] == packed["recipe_sha256"] and
            digest(receipt_path) == packed["receipt_debug_hil_sha256"],
            "Stage 1 verdict, recipe or receipt mismatch for debug-hil")
    closed_inventory = recipe["patches"]["closed_inventory"]
    require(verdict["patches"]["closed_inventory"] == closed_inventory,
            "Stage 1 patch inventory differs from the recipe")
    delta = {name.removeprefix("EFI/UniXNU/"): value for name, value in debug["fat_delta"].items()}
    delta["kernel"] = digest(kernel)
    delta.update({name: value["candidate"] for name, value in addon["changed_paths"].items()})
    require(after["artifacts"] == before["artifacts"] | delta, "Unexpected Stage 1 artifact delta")
    require(after["cdhashes"] == before["cdhashes"] | addon["candidate_cdhashes"], "Unexpected Stage 1 signature delta")
    expected_launchd = before["launchd"]
    expected_launchd["LaunchDaemons"][probe_job_key].update(probe_job_properties)
    require(after["launchd"] == expected_launchd, "Unexpected Run 26 launchd job change")
    require(after["boot_configuration"] == toml(images / "unixnu-debug-hil.toml") and
            after["binary_markers"]["adrenoprobed"]["elish-debug=1"] is True and
            after["boot_args"] == debug["boot_args"] and "staged-apps=1" not in after["boot_args"].split(),
            "Stage 1 debug-hil boot configuration or binary markers differ")

    for patch_id in closed_inventory:
        relative = recipe["input"][patch_id]["path"]
        target = report_dir / "patch-root" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(checkout / relative, target)

    proof_paths = [
        image_debug, baseline, kernel,
        *(images / name for name in (
            addon_name, trust_name, "release-recipe.toml", "board.toml",
            "unixnu-debug-hil.toml", "build-receipt-debug-hil.json", "pack-receipt.json",
        )),
        signed / "NativeAdrenoMetal.bundle/NativeAdrenoMetal", signed / "adrenoprobed",
    ]
    (evidence / "artifact-sha256.txt").write_text("".join(f"{digest(path)}  {path}\n" for path in proof_paths))
    print((evidence / "artifact-sha256.txt").read_text(), end="")


{"fingerprints": fingerprints, "pack": pack_image, "verify": verify}[sys.argv[1]]()
