from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess


work = Path(__file__).resolve().parent
project = work.parent.parent
run25 = work.parent / "sprint-hil-25-als-backlight"
run26 = work.parent / "sprint-hil-26-gfx-wifi"
run27 = work.parent / "sprint-hil-27-hotdebug-gfx"
run30 = work.parent / "sprint-hil-30-widgets"
run39 = work.parent / "sprint-hil-39-safari-cache"
device = project / "wt-b2-persist"
run7b = device / "build/sprint-hil-07b"
tree = run7b / "build/elish-v2/ipados-17.7.11-21H461/elish-v2/tree"
records = tree / "build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837"
shipped_gop = tree / "build/native-legacy-display"
clang = "/opt/unixnu-linux/llvm/bin/clang-24"

inputs = work / "inputs"
sources = work / "sources"
objects = work / "objects"
build = work / "kernel-build"
archives = build / "archives"
images = work / "images"
evidence = work / "evidence"
commands = evidence / "kernel-commands"
objdump_dir = evidence / "objdump"

run26_kernel_sha = "3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09"
run27_kernel_sha = "2623d25c1fc10872e457d16c7230aa35da5580da7e4adcf30f8f7989a41c5f79"
run27_unstripped_sha = "5fa528b064b23dfe55b63a5f467bc1ad2ebb3f817a6d6fd219cf6274e3e6e4f4"
run26_adreno_sha = "c093ef1a02337c6defaa8073b113bcdf30669ce855f34fb3a1c5b1bb40ffbef9"
patched_wifi_sha = "13ecbfd4317d7bf0c7d04f1b884b41686f65b14c12361286efde2c37691b358d"
run30_power_sha = "560340f5b41d9a73a7462f335d0a98a2de04ccb2e2805a5795cb733043805812"

substitutes = run30 / "kernel-build/rebuilt-archives"
unchanged_archives = {
    "libShengPlatformPower.a": (substitutes / "libShengPlatformPower.a",
                                "0af007c5fa9d973fafdd0d3547dc89c070cab3797919ad55e72e7f8eb7dbb51c"),
    "libNovatekNT36523.a": (substitutes / "libNovatekNT36523.a",
                            "5449562a177e38c13095aec9757f0631f8c8ebea78d0fe89f24e446b6edb77aa"),
    "libElishAudio.a": (substitutes / "libElishAudio.a",
                        "4c5d2bff29b8c18f1d3493a6d3c921b11e52fb609c46c3710596061c3a6ac193"),
    "libElishBluetooth.a": (substitutes / "libElishBluetooth.a",
                            "f29fab779152523db8f769088a36f4e68a7219b21f29749db02d5d3d1b740d3e"),
}

dit = re.compile(r"\b(?:mrs|msr)\b[^\n]*\b(?:dit|s3_3_c4_c2_5)\b", re.I)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    with Path(path).open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def output(*arguments):
    return subprocess.check_output([str(item) for item in arguments], text=True)


def record(name, arguments, directory, *, allow_output=False, allow_stderr=False):
    arguments = [str(item) for item in arguments]
    write_json(commands / f"{name}.json", {"directory": str(directory), "arguments": arguments})
    result = subprocess.run(arguments, cwd=directory, capture_output=True, text=True)
    (commands / f"{name}.stdout").write_text(result.stdout)
    (commands / f"{name}.stderr").write_text(result.stderr)
    require(result.returncode == 0 and (allow_stderr or not result.stderr) and (allow_output or not result.stdout),
            f"{name} exited {result.returncode}\n{result.stderr}{result.stdout}")
    return result


def inspect_dit(path):
    require(not dit.search(output("llvm-objdump-20", "-d", path)), f"DIT instruction found in {path}")


def normalize_functions(path, prefix_filter=None):
    text = output("llvm-objdump-20", "-d", "--no-show-raw-insn", path)
    current = None
    table = {}
    for line in text.splitlines():
        match = re.match(r"^([0-9a-f]+) <(.+)>:$", line)
        if match:
            sym = match.group(2)
            current = sym if (prefix_filter is None or prefix_filter in sym) else None
            if current is not None:
                table[current] = []
        elif current is not None and line.strip() and line.strip() != "...":
            fields = line.split("\t")
            body = "\t".join(fields[1:]) if len(fields) > 1 else fields[0]
            table[current].append(re.sub(r"<[^>]*>|0x[0-9a-f]+", "@", body))
    return table


def defined_symbols(path):
    names = set()
    for line in output("llvm-nm-20", "--defined-only", path).splitlines():
        fields = line.split()
        if fields:
            names.add(fields[-1])
    return names


def apply_git_patch(name, directory, patch, extra_args=()):
    record(name, ["git", "apply", "--check", "--verbose", *extra_args, patch],
           directory, allow_output=True, allow_stderr=True)
    record(f"{name}-apply", ["git", "apply", "--verbose", *extra_args, patch],
           directory, allow_output=True, allow_stderr=True)


def archive_members(path):
    names = output("llvm-ar-20", "t", path).splitlines()
    require(len(set(names)) == len(names), f"Duplicate members in {path}")
    return {name: sha256(subprocess.check_output(["llvm-ar-20", "p", path, name])).hexdigest()
            for name in names}


def replace_archive_many(source_archive, replacements, destination):
    old = archive_members(source_archive)
    rep_names = {Path(r).name for r in replacements}
    for name in rep_names:
        require(name in old, f"{name} missing from {source_archive}")
    shutil.copyfile(source_archive, destination)
    record(f"archive-{destination.stem}", ["llvm-ar-20", "rcsD", destination, *replacements], work)
    new = archive_members(destination)
    require(list(old) == list(new) and all(old[name] == new[name] for name in old if name not in rep_names),
            f"Unrelated archive members changed in {destination.name}")
    return destination


def replace_archive(source_archive, replacement, destination):
    return replace_archive_many(source_archive, [replacement], destination)


def prepare_sources():
    if sources.exists():
        shutil.rmtree(sources)
    for subdir in (
        "drivers/QcomDwc3", "drivers/UsbCdcAcm", "drivers/ElishUfs",
        "drivers/ShengHidInput", "security", "drivers/GopFramebuffer",
        "osfmk/arm/pmap", "osfmk/device", "osfmk/kern",
        "iokit/Kernel", "package", "overlay/xnu/bsd/kern",
    ):
        (sources / subdir).mkdir(parents=True, exist_ok=True)

    # Copy Run 30 PowerUx package headers & sources first so all package headers exist locally
    run30_pkg = run30 / "kernel-build/rebuilt-archives/source/package"
    for item in run30_pkg.iterdir():
        if item.is_file():
            shutil.copyfile(item, sources / "package" / item.name)

    # Pristine source staging (Run 40 baseline + Run 43 additions)
    shutil.copyfile(device / "drivers/UsbCdcAcm/QcomDwc3.h", sources / "drivers/QcomDwc3/QcomDwc3.h")
    shutil.copyfile(device / "drivers/UsbCdcAcm/QcomDwc3.cpp", sources / "drivers/QcomDwc3/QcomDwc3.cpp")
    shutil.copyfile(run26 / "kernel-build/source/drivers/ElishUfs/ElishUfs.cpp", sources / "drivers/ElishUfs/ElishUfs.cpp")
    shutil.copyfile(device / "build/sprint-hil-07b/overlay/drivers/ShengHidInput/NativeHidInput.cpp",
                    sources / "drivers/ShengHidInput/NativeHidInput.cpp")
    shutil.copyfile(tree / ".cache/xnu-work/security/mac_vfs.c", sources / "security/mac_vfs.c")
    shutil.copyfile(run26 / "kernel-build/source/overlay/xnu/bsd/kern/kern_exec.c",
                    sources / "overlay/xnu/bsd/kern/kern_exec.c")
    shutil.copyfile(run26 / "kernel-build/source/package/T970WifiNet.cpp", sources / "package/T970WifiNet.cpp")
    shutil.copyfile(tree / ".cache/xnu-work/osfmk/arm/pmap/pmap.c", sources / "osfmk/arm/pmap/pmap.c")
    shutil.copyfile(run39 / "inputs/gop/pristine/NativeLegacyDisplay.cpp",
                    sources / "drivers/GopFramebuffer/NativeLegacyDisplay.cpp")

    shutil.copyfile(device / "package/GpuProbe.cpp", sources / "package/GpuProbe.cpp")
    shutil.copyfile(tree / ".cache/xnu-work/iokit/Kernel/IOUserClient.cpp", sources / "iokit/Kernel/IOUserClient.cpp")
    shutil.copyfile(tree / ".cache/xnu-work/osfmk/device/iokit_rpc.c", sources / "osfmk/device/iokit_rpc.c")
    shutil.copyfile(tree / ".cache/xnu-work/osfmk/kern/ipc_kobject.c", sources / "osfmk/kern/ipc_kobject.c")

    # Apply Run 40 kernel patches in exact order
    apply_git_patch("patch-kernel-hotdebug-fast", sources, inputs / "kernel-hotdebug-fast.patch")
    apply_git_patch("patch-route-wb-rssi-bounds", sources, inputs / "route-wb-rssi-bounds.patch")
    apply_git_patch("patch-usb-cdc-fast-dwc3", sources, inputs / "usb-cdc-fast.patch",
                    ("--directory=drivers/QcomDwc3", "--include=drivers/QcomDwc3/QcomDwc3.*"))
    apply_git_patch("patch-usb-cdc-fast-ufs", sources, inputs / "usb-cdc-fast.patch",
                    ("--directory=drivers/ElishUfs", "--include=drivers/ElishUfs/ElishUfs.cpp"))

    shutil.copyfile(sources / "drivers/QcomDwc3/QcomDwc3.h", sources / "drivers/UsbCdcAcm/QcomDwc3.h")
    shutil.copyfile(sources / "drivers/QcomDwc3/QcomDwc3.cpp", sources / "drivers/UsbCdcAcm/QcomDwc3.cpp")

    apply_git_patch("patch-qcom-dwc3-chain-pipeline", sources, inputs / "qcom-dwc3-chain-pipeline.patch")
    apply_git_patch("patch-elish-ufs-debug-frame-continuity", sources, inputs / "elish-ufs-debug-frame-continuity.patch")
    apply_git_patch("patch-elish-debug-device-512k-ring", sources, inputs / "elish-debug-device-512k-ring.patch")
    apply_git_patch("patch-pmap-batch-wimg-flush", sources, inputs / "pmap-batch-wimg-flush.patch")
    apply_git_patch("patch-native-legacy-display-uncached-read", sources,
                    inputs / "native-legacy-display-uncached-read.patch")
    apply_git_patch("patch-native-legacy-display-blank-backlight", sources,
                    inputs / "native-legacy-display-blank-backlight.patch")

    # Apply Run 43 patches
    apply_git_patch("patch-gpu-memlimit-admission-and-gles", sources,
                    inputs / "gpu-memlimit-admission-and-gles.patch")
    apply_git_patch("patch-usb-unplug-recovery-and-no-spin", sources,
                    inputs / "usb-unplug-recovery-and-no-spin.patch")
    apply_git_patch("patch-backlight-bl-enable-and-buttons-reliability", sources,
                    inputs / "backlight-bl-enable-and-buttons-reliability.patch")
    apply_git_patch("patch-boot-frame-metrics", sources,
                    inputs / "boot-frame-metrics.patch")
    apply_git_patch("patch-smb5-icl-power-event", sources,
                    inputs / "smb5-icl-power-event.patch")


def replace_option(arguments, option, value):
    arguments[arguments.index(option) + 1] = str(value)


def compile_kern_exec(destination):
    command = json.loads((run27 / "evidence/kernel-commands/kern_exec.json").read_text())
    arguments = list(command["arguments"])
    directory = command["directory"]
    source_path = sources / "overlay/xnu/bsd/kern/kern_exec.c"
    idx, = [i for i, v in enumerate(arguments) if v.endswith("/kern_exec.c")]
    arguments[idx] = str(source_path)
    replace_option(arguments, "-o", destination)
    for opt in ("-MF", "-MT"):
        if opt in arguments:
            replace_option(arguments, opt, destination.with_suffix(".d"))
    require(arguments[0] == clang and "-Werror" in arguments, "kern_exec compiler check")
    if "-DELISH_DEBUG_HIL=1" not in arguments:
        arguments.append("-DELISH_DEBUG_HIL=1")
    record("kern_exec", arguments, directory)
    inspect_dit(destination)
    return destination


def compile_dwc3(destination):
    compile_command = runpy.run_path(str(tree / "scripts/build-sheng-source-drivers.py"))["compile_command"]
    recipe = records / "iokit/DEVELOPMENT/IOPlatformExpert.cpo.json"
    entry = json.loads(recipe.read_text().strip().rstrip(","))
    arguments = compile_command(entry, sources / "drivers/UsbCdcAcm/QcomDwc3.cpp", destination, [],
                                ["-Wno-missing-designated-field-initializers"])
    stale = str(tree / "build/xnu/ios-obj/EXPORT_HDRS/libsa")
    if stale in arguments and not Path(stale).is_dir():
        idx = arguments.index(stale)
        del arguments[idx - 1:idx + 1]
    require(arguments[0] == clang and "-Werror" in arguments, "QcomDwc3 compiler check")
    record("QcomDwc3", arguments, entry["directory"])
    inspect_dit(destination)
    return destination


def compile_elish_ufs(destination, late_destination):
    command = json.loads((run27 / "evidence/kernel-commands/ElishUfs.json").read_text())
    arguments = list(command["arguments"])
    directory = command["directory"]
    source_path = sources / "drivers/ElishUfs/ElishUfs.cpp"
    idx, = [i for i, v in enumerate(arguments) if v.endswith("/ElishUfs.cpp")]
    arguments[idx] = str(source_path)
    replace_option(arguments, "-o", destination)
    for opt in ("-MF", "-MT"):
        if opt in arguments:
            replace_option(arguments, opt, destination.with_suffix(".d"))
    require(arguments[0] == clang and "-Werror" in arguments, "ElishUfs compiler check")
    if "-DELISH_DEBUG_HIL=1" not in arguments:
        arguments.append("-DELISH_DEBUG_HIL=1")
    record("ElishUfs", arguments, directory)
    inspect_dit(destination)
    record("stage-ElishUfs", [
        "llvm-objcopy-20", "--remove-section=__DATA,__mod_init_func",
        "--globalize-symbol=__GLOBAL__sub_I_ElishUfs.cpp",
        destination, late_destination
    ], work)
    return late_destination


def compile_gop_display(destination, late_destination):
    recipe = json.loads((records / "iokit/DEVELOPMENT/IOPlatformExpert.cpo.json").read_text().strip().rstrip(","))
    base_args = json.loads((shipped_gop / "compile-command.json").read_text())

    def _run_gop(src_path, obj_path, name):
        args = list(base_args)
        pos = next(i for i, v in enumerate(args) if v.endswith("/NativeLegacyDisplay.cpp"))
        args[pos] = str(src_path)
        args[args.index("-o") + 1] = str(obj_path)
        for inc in (device / "drivers/GopFramebuffer", project / "UniXNU/drivers/GopFramebuffer", src_path.parent):
            args.extend(("-I", str(inc)))
        record(name, args, recipe["directory"])
        inspect_dit(obj_path)
        late_path = obj_path.with_suffix(".late.o") if obj_path != destination else late_destination
        record(f"stage-{name}", [
            "llvm-objcopy-20", "--remove-section=__DATA,__mod_init_func",
            "--globalize-symbol=__GLOBAL__sub_I_NativeLegacyDisplay.cpp",
            obj_path, late_path
        ], work)
        return late_path

    shipped_member = work / "tmp/NativeLegacyDisplay.late.o"
    shipped_member.parent.mkdir(parents=True, exist_ok=True)
    shipped_member.write_bytes(subprocess.run(
        ["llvm-ar-20", "p", str(run27 / "kernel-build/libNativeLegacyDisplay.late.a"), "NativeLegacyDisplay.late.o"],
        capture_output=True, check=True).stdout)
    pristine_late = _run_gop(run39 / "inputs/gop/pristine/NativeLegacyDisplay.cpp",
                             objects / "NativeLegacyDisplay.pristine.o", "NativeLegacyDisplay-pristine")
    require(normalize_functions(pristine_late) == normalize_functions(shipped_member),
            "Pristine NativeLegacyDisplay.cpp does not reproduce shipped Run 27 object")

    patched_late = _run_gop(sources / "drivers/GopFramebuffer/NativeLegacyDisplay.cpp",
                            destination, "NativeLegacyDisplay")
    ref_funcs = normalize_functions(shipped_member)
    cand_funcs = normalize_functions(patched_late)
    changed = sorted(name for name in ref_funcs if name in cand_funcs and ref_funcs[name] != cand_funcs[name])
    expected_gop_prefix = {
        "__ZN19NativeLegacyDisplay10latchFiredEP8OSObjectP18IOTimerEventSource",
        "__ZN19NativeLegacyDisplay13kickSwapQueueEv",
        "__ZN19NativeLegacyDisplay13finishGpuSwapEi",
        "__ZN19NativeLegacyDisplay15setDisplaySleepEb",
        "__ZN19NativeLegacyDisplay4stopEP9IOService",
        "__ZN19NativeLegacyDisplay9gpuCompleteEi",
        "__ZN19NativeLegacyDisplay13setPowerStateEmP9IOService",
        "__ZN19NativeLegacyDisplayC2Ev",
        "__ZN19NativeLegacyDisplayC1Ev",
        "_native_legacy_direct_snapshot",
    }
    extra_keys = set(cand_funcs.keys()) - set(ref_funcs.keys())
    metrics_functions = {
        "_native_legacy_metrics_boot_mark",
        "_native_legacy_metrics_snapshot",
        "_native_legacy_metrics_window",
        "_native_legacy_refresh_hz",
    }
    require(all("NativeLegacyDisplay" in k or "blank" in k.lower() or k in metrics_functions
                for k in extra_keys),
            f"Unexpected new functions in NativeLegacyDisplay: {sorted(extra_keys)}")
    unexpected = [f for f in changed
                  if f not in expected_gop_prefix and "NativeLegacyDisplay" not in f and not re.fullmatch(r"ltmp\d+", f)]
    require(not unexpected and "__ZN19NativeLegacyDisplay13kickSwapQueueEv" in changed,
            f"NativeLegacyDisplay changed unexpected functions: {changed}")
    return patched_late


def compile_legacy_probe(destination):
    recipe = json.loads((records / "iokit/DEVELOPMENT/IOPlatformExpert.cpo.json").read_text().strip().rstrip(","))
    base_args = json.loads((shipped_gop / "compile-command.json").read_text())

    def _run_probe(src_path, obj_path, name):
        args = list(base_args)
        pos = next(i for i, v in enumerate(args) if v.endswith("/NativeLegacyDisplay.cpp"))
        args[pos] = str(src_path)
        args[args.index("-o") + 1] = str(obj_path)
        for inc in (device / "drivers/GopFramebuffer", project / "UniXNU/drivers/GopFramebuffer",
                    sources / "package", sources / "drivers/GopFramebuffer"):
            args.extend(("-I", str(inc)))
        args.extend(("-Wno-unused-but-set-global", "-Wno-missing-designated-field-initializers"))
        record(name, args, recipe["directory"])
        inspect_dit(obj_path)
        return obj_path

    shipped = work / "tmp/LegacyDisplayProbe.o"
    shipped.parent.mkdir(parents=True, exist_ok=True)
    shipped.write_bytes(subprocess.run(
        ["llvm-ar-20", "p", str(run27 / "kernel-build/libNativeLegacyDisplay.late.a"), "LegacyDisplayProbe.o"],
        capture_output=True, check=True).stdout)
    pristine = _run_probe(inputs / "pristine/LegacyDisplayProbe.cpp",
                          objects / "LegacyDisplayProbe.pristine.o", "LegacyDisplayProbe-pristine")
    require(defined_symbols(pristine) == defined_symbols(shipped),
            "Pristine LegacyDisplayProbe.cpp does not cover the shipped Run 27 symbol set")
    return _run_probe(sources / "package/LegacyDisplayProbe.cpp", destination, "LegacyDisplayProbe")


def compile_pmap(destination):
    old_prefix = str(device / "build/elish-v2") + "/"
    new_prefix = str(device / "build/sprint-hil-07b/build/elish-v2") + "/"
    recipe = json.loads((records / "osfmk/DEVELOPMENT/pmap.o.json").read_text().strip().rstrip(","))
    directory = recipe["directory"].replace(old_prefix, new_prefix)
    orig_file = recipe["file"].replace(old_prefix, new_prefix)
    source_path = sources / "osfmk/arm/pmap/pmap.c"
    arguments = []
    it = iter(recipe["arguments"])
    for arg in it:
        mapped = arg.replace(old_prefix, new_prefix)
        if mapped == orig_file:
            arguments.append(str(source_path))
        elif mapped == "-o":
            next(it)
            arguments.extend(("-o", str(destination)))
        else:
            arguments.append(mapped)
    res = record("pmap", arguments, directory, allow_stderr=True)
    require("error:" not in res.stderr.lower(), f"pmap compile error:\n{res.stderr}")
    inspect_dit(destination)

    shipped_pmap = records / "osfmk/DEVELOPMENT/pmap.o"
    require(set(output("llvm-nm-20", "-gUj", shipped_pmap).split()) ==
            set(output("llvm-nm-20", "-gUj", destination).split()), "Patched pmap.o changed global symbols")
    ref_funcs = normalize_functions(shipped_pmap)
    cand_funcs = normalize_functions(destination)
    require(ref_funcs.keys() == cand_funcs.keys(), "Patched pmap.o changed function inventory")
    pmap_changed = sorted(name for name in ref_funcs if ref_funcs[name] != cand_funcs[name])
    require("_pmap_batch_set_cache_attributes_internal" in pmap_changed,
            f"Expected _pmap_batch_set_cache_attributes_internal in pmap_changed: {pmap_changed}")
    pmap_relocs = output("llvm-objdump-20", "-dr", "--no-show-raw-insn",
                         "--disassemble-symbols=_pmap_batch_set_cache_attributes_internal", destination)
    require(("_pmap_sync_page_attributes_phys" in pmap_relocs or "_flush_dcache" in pmap_relocs)
            and "_CleanPoC_DcacheRegion_Force_nopreempt_nohid" not in pmap_relocs
            and "__disable_preemption" not in pmap_relocs,
            "Patched pmap.o Pass 3 did not switch to pmap_sync_page_attributes_phys / flush_dcache")
    return destination, pmap_changed


def verify_and_build_wifi(destination_archive):
    compile_record = json.loads((run26 / "evidence/kernel-commands/T970WifiNet.json").read_text())
    arguments = list(compile_record["arguments"])
    wifi_src = sources / "package/T970WifiNet.cpp"
    wifi_obj = objects / "T970WifiNet.o"
    wifi_late = objects / "T970WifiNet.late.o"
    arguments[arguments.index(str(run26 / "kernel-build/source/package/T970WifiNet.cpp"))] = str(wifi_src)
    arguments[arguments.index(str(run26 / "kernel-build/objects/T970WifiNet.o"))] = str(wifi_obj)
    if "-MF" in arguments:
        arguments[arguments.index("-MF") + 1] = str(wifi_obj.with_suffix(".d"))
    record("T970WifiNet", arguments, compile_record["directory"])
    stage_record = json.loads((run26 / "evidence/kernel-commands/stage-T970WifiNet.json").read_text())
    staged = list(stage_record["arguments"])
    staged[staged.index(str(run26 / "kernel-build/objects/T970WifiNet.o"))] = str(wifi_obj)
    staged[staged.index(str(run26 / "kernel-build/objects/T970WifiNet.late.o"))] = str(wifi_late)
    record("stage-T970WifiNet", staged, stage_record["directory"])
    inspect_dit(wifi_late)

    replace_archive(run26 / "kernel-build/libT970Wifi.a", wifi_late, destination_archive)
    shipped_wifi = work / "tmp/T970WifiNet.run29.late.o"
    shipped_wifi.write_bytes(subprocess.run(
        ["llvm-ar-20", "p", str(run30 / "kernel-build/rebuilt-archives/libT970Wifi.a"), "T970WifiNet.late.o"],
        capture_output=True, check=True).stdout)
    require(normalize_functions(wifi_late) == normalize_functions(shipped_wifi),
            "Rebuilt T970WifiNet.late.o differs from Run 29 verified object")
    require(digest(run30 / "kernel-build/rebuilt-archives/libT970Wifi.a") == patched_wifi_sha,
            "Run 29 Wi-Fi archive hash changed")


def compile_xnu_unit(name, recipe_rel, source_path, pristine_source, shipped_obj, destination):
    old_prefix = str(device / "build/elish-v2") + "/"
    new_prefix = str(device / "build/sprint-hil-07b/build/elish-v2") + "/"
    recipe = json.loads((records / recipe_rel).read_text().strip().rstrip(","))
    directory = recipe["directory"].replace(old_prefix, new_prefix)
    orig_file = recipe["file"].replace(old_prefix, new_prefix)

    def _build_args(src, out_obj):
        args = []
        it = iter(recipe["arguments"])
        for arg in it:
            mapped = arg.replace(old_prefix, new_prefix)
            if mapped == orig_file:
                args.append(str(src))
            elif mapped == "-o":
                next(it)
                args.extend(("-o", str(out_obj)))
            else:
                args.append(mapped)
        stale = str(tree / "build/xnu/ios-obj/EXPORT_HDRS/libsa")
        if stale in args and not Path(stale).is_dir():
            idx = args.index(stale)
            del args[idx - 1:idx + 1]
        # Ensure original subdir headers (e.g., IOServicePrivate.h) resolve
        args.extend(("-I", str(Path(orig_file).parent)))
        require(args[0] == clang, f"{name} compiler check")
        return args

    # Pristine verification
    pristine_obj = objects / f"{destination.stem}.pristine{destination.suffix}"
    pristine_res = record(f"{name}-pristine", _build_args(pristine_source, pristine_obj), directory, allow_stderr=True)
    require("error:" not in pristine_res.stderr.lower(), f"{name} pristine compile error: {pristine_res.stderr}")
    require(normalize_functions(pristine_obj) == normalize_functions(shipped_obj),
            f"Pristine {name} does not reproduce shipped {shipped_obj.name}")

    # Patched build
    res = record(name, _build_args(source_path, destination), directory, allow_stderr=True)
    require("error:" not in res.stderr.lower(), f"{name} compile error: {res.stderr}")
    p_warns = [l for l in pristine_res.stderr.splitlines() if "warning:" in l]
    n_warns = [l for l in res.stderr.splitlines() if "warning:" in l]
    print(f"[{name}] pristine warnings={len(p_warns)} patched warnings={len(n_warns)}")
    require(len(n_warns) <= len(p_warns), f"{name} introduced new warnings ({len(p_warns)} -> {len(n_warns)}): {res.stderr}")
    inspect_dit(destination)
    return destination


def compile_gpu_probe(destination):
    old_prefix = str(device / "build/elish-v2") + "/"
    new_prefix = str(device / "build/sprint-hil-07b/build/elish-v2") + "/"
    recipe = json.loads((records / "iokit/DEVELOPMENT/IOPlatformExpert.cpo.json").read_text().strip().rstrip(","))
    directory = recipe["directory"].replace(old_prefix, new_prefix)
    orig_file = recipe["file"].replace(old_prefix, new_prefix)
    core = (tree / "kits/XnuPrelink").resolve().parents[1]
    platform = project / "refs/UniXNU-sm8250-common/kits/Sm8250Platform"
    kit = core / "kits"
    driver = device / "drivers/Adreno650"

    def _build_args(src, out_obj, pkg_inc):
        arguments = iter(recipe["arguments"])
        command = []
        for argument in arguments:
            mapped = argument.replace(old_prefix, new_prefix)
            if mapped == orig_file:
                command.append(str(src))
            elif mapped == "-o":
                next(arguments)
                command.extend(("-o", str(out_obj)))
            elif mapped in ("-MF", "-MJ"):
                next(arguments)
            elif mapped == "-Xclang":
                option = next(arguments).replace(old_prefix, new_prefix)
                if not option.startswith("-W"):
                    command.extend((mapped, option))
            elif not mapped.startswith("-W") and mapped not in ("-MD", "-MP"):
                command.append(mapped)
        includes = (platform, kit / "AdrenoFirmware", kit / "AdrenoPM4", kit / "ArmSmmu4K",
                    tree / ".cache/xnu-work/osfmk", driver, pkg_inc, core / "drivers/AdrenoMetal")
        for inc_dir in includes:
            command.extend(("-I", str(inc_dir)))
        command.extend(("-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                        "-Wno-incompatible-sysroot", "-Wno-c99-designator",
                        "-Wno-missing-field-initializers", "-Wno-reorder-init-list",
                        "-Wno-deprecated-enum-enum-conversion", "-Wno-unnecessary-virtual-specifier",
                        "-DPIPA_GPU_ACCELERATOR=1"))
        require(command[0] == clang and "-Werror" in command, "GpuProbe compiler check")
        return command

    shipped_gpu = work / "tmp/GpuProbe.shipped.o"
    shipped_gpu.parent.mkdir(parents=True, exist_ok=True)
    shipped_gpu.write_bytes(subprocess.run(
        ["llvm-ar-20", "p", str(run26 / "kernel-build/libAdreno740.a"), "GpuProbe.o"],
        capture_output=True, check=True).stdout)

    pristine_obj = objects / "GpuProbe.pristine.o"
    record("GpuProbe-pristine", _build_args(device / "package/GpuProbe.cpp", pristine_obj, device / "package"), directory)
    require(normalize_functions(pristine_obj) == normalize_functions(shipped_gpu),
            "Pristine GpuProbe.cpp does not reproduce shipped Run 26 GpuProbe.o")

    record("GpuProbe", _build_args(sources / "package/GpuProbe.cpp", destination, sources / "package"), directory)
    inspect_dit(destination)
    return destination


def compile_power_ux(unit, destination):
    inp = run26 / "preflight-root/wt-b2-persist/inputs"
    rec = json.loads((inp / f"run10/compile-{unit}.json").read_text())
    prefix = "/tmp/periph-rc-rebase.88W8Y9gf"

    def _reloc(v, src_root):
        paths = {
            f"{prefix}/source-verify": src_root,
            f"{prefix}/build/uniXNU-core": project / "UniXNU",
            f"{prefix}/build/tree": tree,
            f"{prefix}/build/QcomGeniSpi": tree / "drivers/QcomGeniSpi",
            f"{prefix}/build/iPhoneOS17.5.sdk": run7b / "iPhoneOS17.5.sdk",
            f"{prefix}/build/hal-headers": run7b / "hal-headers",
            f"{prefix}/build/rcodesign": run7b / "tools/rcodesign",
            f"{prefix}/out-verify": work,
            prefix: work,
        }
        for k, n in paths.items():
            v = v.replace(k, str(n))
        return v

    def _build_args(src_root, out_obj):
        args = [_reloc(a, src_root) for a in rec["arguments"]]
        replace_option(args, "-o", out_obj)
        if "-MF" in args:
            replace_option(args, "-MF", out_obj.with_suffix(".d"))
        require(args[0] == clang and "-Werror" in args, f"{unit} compiler check")
        return args

    # Pristine verification vs Run 30 archive member
    shipped = work / f"tmp/{unit}.run30.o"
    shipped.parent.mkdir(parents=True, exist_ok=True)
    shipped.write_bytes(subprocess.run(
        ["llvm-ar-20", "p", str(substitutes / "libElishPowerUx.a"), f"{unit}.o"],
        capture_output=True, check=True).stdout)
    run30_src = run30 / "kernel-build/rebuilt-archives/source"
    pristine_obj = objects / f"{unit}.pristine.o"
    record(f"{unit}-pristine", _build_args(run30_src, pristine_obj), Path(_reloc(rec["directory"], run30_src)))
    require(normalize_functions(pristine_obj) == normalize_functions(shipped),
            f"Pristine {unit} does not reproduce Run 30 object")

    record(unit, _build_args(sources, destination), Path(_reloc(rec["directory"], sources)))
    inspect_dit(destination)
    return destination


def main():
    for d in (objects, build, archives, images, commands, objdump_dir):
        d.mkdir(parents=True, exist_ok=True)

    require(digest(run26 / "images/kernel.macho") == run26_kernel_sha, "Run 26 baseline kernel differs")
    require(digest(run27 / "images/kernel.macho") == run27_kernel_sha, "Run 27 kernel differs")
    require(digest(run27 / "kernel-build/kernel.run27.unstripped") == run27_unstripped_sha, "Run 27 raw kernel differs")
    require(digest(run26 / "kernel-build/libAdreno740.a") == run26_adreno_sha, "Run 26 Adreno archive differs")
    require(digest(substitutes / "libElishPowerUx.a") == run30_power_sha, "Run 30 PowerUx archive differs")

    for name, (src_path, expected_sha) in unchanged_archives.items():
        require(digest(src_path) == expected_sha, f"Unchanged archive mismatch: {name}")
        shutil.copyfile(src_path, archives / name)

    # 1. Stage pristine sources and apply Run 40 + Run 43 kernel patches
    prepare_sources()

    # 2. Freshly compile every patched kernel object & rebuild driver archives
    exec_obj = compile_kern_exec(objects / "kern_exec.o")
    dwc3_obj = compile_dwc3(objects / "QcomDwc3.o")
    ufs_late = compile_elish_ufs(objects / "ElishUfs.o", objects / "ElishUfs.late.o")
    gop_late = compile_gop_display(objects / "NativeLegacyDisplay.o", objects / "NativeLegacyDisplay.late.o")
    probe_obj = compile_legacy_probe(objects / "LegacyDisplayProbe.o")
    pmap_obj, pmap_changed = compile_pmap(objects / "pmap.o")

    gpu_obj = compile_gpu_probe(objects / "GpuProbe.o")
    iouc_obj = compile_xnu_unit(
        "IOUserClient",
        "iokit/DEVELOPMENT/IOUserClient.cpo.json",
        sources / "iokit/Kernel/IOUserClient.cpp",
        tree / ".cache/xnu-work/iokit/Kernel/IOUserClient.cpp",
        records / "iokit/DEVELOPMENT/IOUserClient.cpo",
        objects / "IOUserClient.cpo",
    )
    rpc_obj = compile_xnu_unit(
        "iokit_rpc",
        "osfmk/DEVELOPMENT/iokit_rpc.o.json",
        sources / "osfmk/device/iokit_rpc.c",
        tree / ".cache/xnu-work/osfmk/device/iokit_rpc.c",
        records / "osfmk/DEVELOPMENT/iokit_rpc.o",
        objects / "iokit_rpc.o",
    )
    kobj_obj = compile_xnu_unit(
        "ipc_kobject",
        "osfmk/DEVELOPMENT/ipc_kobject.o.json",
        sources / "osfmk/kern/ipc_kobject.c",
        tree / ".cache/xnu-work/osfmk/kern/ipc_kobject.c",
        records / "osfmk/DEVELOPMENT/ipc_kobject.o",
        objects / "ipc_kobject.o",
    )
    btn_obj = compile_power_ux("ButtonProbe", objects / "ButtonProbe.o")
    i2c_obj = compile_power_ux("ElishPowerI2c", objects / "ElishPowerI2c.o")
    bl_obj = compile_power_ux("ElishBacklight", objects / "ElishBacklight.o")
    battery_obj = compile_power_ux("ElishBattery", objects / "ElishBattery.o")

    usb_archive = replace_archive(run27 / "kernel-build/libUsbCdcAcm.a", dwc3_obj, build / "libUsbCdcAcm.a")
    ufs_archive = replace_archive(run27 / "kernel-build/libShengUfs.a", ufs_late, build / "libShengUfs.a")
    gop_archive = replace_archive_many(run27 / "kernel-build/libNativeLegacyDisplay.late.a",
                                       [gop_late, probe_obj], build / "libNativeLegacyDisplay.late.a")
    adreno_archive = replace_archive(run26 / "kernel-build/libAdreno740.a", gpu_obj, build / "libAdreno740.a")
    power_archive = replace_archive_many(substitutes / "libElishPowerUx.a",
                                         [btn_obj, i2c_obj, bl_obj, battery_obj], build / "libElishPowerUx.a")
    wifi_archive = build / "libT970Wifi.a"
    verify_and_build_wifi(wifi_archive)

    # 3. Link & prelink candidate kernel.macho
    swaps = {
        str(records / "osfmk/DEVELOPMENT/pmap.o"): str(pmap_obj),
        str(run27 / "kernel-build/objects/kern_exec.o"): str(exec_obj),
        str(records / "iokit/DEVELOPMENT/IOUserClient.cpo"): str(iouc_obj),
        str(records / "osfmk/DEVELOPMENT/iokit_rpc.o"): str(rpc_obj),
        str(records / "osfmk/DEVELOPMENT/ipc_kobject.o"): str(kobj_obj),
    }
    filelist_lines = (run27 / "kernel-build/link.filelist").read_text().splitlines()
    for old_obj in swaps:
        require(filelist_lines.count(old_obj) == 1, f"Expected 1 {old_obj} in run27 link.filelist")

    new_lines = [swaps.get(line, line) for line in filelist_lines]
    missing = [line for line in new_lines if not Path(line).is_file()]
    require(not missing, f"Missing link.filelist inputs: {missing[:5]}")
    cand_filelist = build / "link.filelist"
    cand_filelist.write_text("\n".join(new_lines) + "\n")

    raw = build / "kernel.run43.unstripped"
    kernel = images / "kernel.macho"
    for path in (raw, kernel):
        path.unlink(missing_ok=True)

    link_record = json.loads((run27 / "evidence/kernel-commands/candidate-link.json").read_text())
    arguments = list(link_record["arguments"])
    arguments[arguments.index("-filelist") + 1] = str(cand_filelist)
    mapping = {
        str(run27 / "kernel-build/kernel.run27.unstripped"): str(raw),
        str(run25 / "kernel-build/libShengPlatformPower.a"): str(archives / "libShengPlatformPower.a"),
        str(run25 / "kernel-build/libNovatekNT36523.a"): str(archives / "libNovatekNT36523.a"),
        str(run25 / "kernel-build/libElishPowerUx.a"): str(power_archive),
        str(run25 / "kernel-build/libElishAudio.a"): str(archives / "libElishAudio.a"),
        str(run25 / "kernel-build/bluetooth/libElishBluetooth.a"): str(archives / "libElishBluetooth.a"),
        str(run26 / "kernel-build/libAdreno740.a"): str(adreno_archive),
        str(run26 / "kernel-build/libT970Wifi.a"): str(wifi_archive),
        str(run27 / "kernel-build/libNativeLegacyDisplay.late.a"): str(gop_archive),
        str(run27 / "kernel-build/libShengUfs.a"): str(ufs_archive),
        str(run27 / "kernel-build/libUsbCdcAcm.a"): str(usb_archive),
    }
    for original, replacement in mapping.items():
        require(arguments.count(original) == 1, f"link input {original} appears {arguments.count(original)} times")
        arguments[arguments.index(original)] = replacement

    record("candidate-link", arguments, link_record["directory"])
    headers_raw = output("llvm-objdump-20", "--macho", "--private-headers", raw)
    require("ARM64" in headers_raw, "Raw kernel is not ARM64")

    prelink_record = json.loads((run27 / "evidence/kernel-commands/candidate-prelink.json").read_text())
    prelinked = list(prelink_record["arguments"])
    prelinked[prelinked.index("--kernel") + 1] = str(raw)
    prelinked[prelinked.index("--output") + 1] = str(kernel)
    record("candidate-prelink", prelinked, prelink_record["directory"], allow_output=True)

    # 4. Post-link kernel checks & objdump evidence
    headers = output("llvm-objdump-20", "--macho", "--private-headers", kernel)
    require("ARM64" in headers and " EXECUTE " in headers and "NOUNDEFS" in headers, "Kernel Mach-O policy failed")
    undef = output("llvm-nm-20", "-u", kernel).strip()
    (objdump_dir / "kernel_undefined_symbols.txt").write_text(undef + ("\n" if undef else ""))
    require(not undef, "Unresolved kernel imports found")
    inspect_dit(kernel)

    pmap_disasm = output("llvm-objdump-20", "-d", "--no-show-raw-insn",
                         "--disassemble-symbols=_pmap_batch_set_cache_attributes_internal", kernel)
    (evidence / "pmap-batch-kernel.asm").write_text(pmap_disasm)
    (objdump_dir / "pmap_batch_set_cache_attributes_internal.asm").write_text(pmap_disasm)
    require("_flush_dcache" in pmap_disasm, "_flush_dcache call missing in _pmap_batch_set_cache_attributes_internal")
    require(re.search(r"mov\s+w2,\s+#0x1\b", pmap_disasm), "w2 = 1 missing in _pmap_batch_set_cache_attributes_internal")

    run26_mem = normalize_functions(run26 / "images/kernel.macho", "NativeAdrenoMemory")
    cand_mem = normalize_functions(kernel, "NativeAdrenoMemory")
    require(run26_mem.keys() == cand_mem.keys() and len(cand_mem) > 0,
            f"NativeAdrenoMemory function keys differ: {set(run26_mem) ^ set(cand_mem)}")
    mem_diffs = sorted(sym for sym in run26_mem if run26_mem[sym] != cand_mem[sym])
    require(not mem_diffs, f"NativeAdrenoMemory functions differ from Run 26: {mem_diffs}")

    nm_all = output("llvm-nm-20", kernel)
    required_syms = (
        "usb_cdc_tx_inflight",
        "_native_adreno_connect_granted",
        "_native_kobj_map_grant",
        "_elish_usb_cdc_configured",
        "_native_legacy_metrics_boot_mark",
        "_native_legacy_metrics_snapshot",
        "_native_legacy_metrics_window",
        "_native_legacy_boot_ms",
        "_native_legacy_pace",
    )
    for sym in required_syms:
        require(sym in nm_all, f"Required symbol {sym} missing from kernel.macho")
    key_lines = [line for line in nm_all.splitlines()
                 if any(tok in line for tok in (
                     "NativeAdrenoMemory16publishForDevice",
                     "elish_debug_device",
                     "pmap_batch_set_cache_attributes_internal",
                     "usb_cdc_tx_inflight",
                     "native_adreno_connect_granted",
                     "native_kobj_map_grant",
                     "elish_usb_cdc_configured",
                 ))]
    (objdump_dir / "kernel_key_symbols.txt").write_text("\n".join(key_lines) + "\n")

    kbytes = kernel.read_bytes()
    require(b"[usb-restore]" in kbytes and b"elish_dbg" in kbytes and b"KTZ8866 write BL_EN" in kbytes,
            "Required USB/debug/backlight strings missing from kernel.macho")

    (evidence / "kernel.macho.headers.txt").write_text(headers)
    compiled_sources = {
        "kern_exec.c": digest(sources / "overlay/xnu/bsd/kern/kern_exec.c"),
        "elish_debug_device.inc": digest(sources / "overlay/xnu/bsd/kern/elish_debug_device.inc"),
        "QcomDwc3.h": digest(sources / "drivers/UsbCdcAcm/QcomDwc3.h"),
        "QcomDwc3.cpp": digest(sources / "drivers/UsbCdcAcm/QcomDwc3.cpp"),
        "ElishUfs.cpp": digest(sources / "drivers/ElishUfs/ElishUfs.cpp"),
        "NativeLegacyDisplay.cpp": digest(sources / "drivers/GopFramebuffer/NativeLegacyDisplay.cpp"),
        "LegacyFramePacing.h": digest(sources / "drivers/GopFramebuffer/LegacyFramePacing.h"),
        "LegacyDisplayProbe.cpp": digest(sources / "package/LegacyDisplayProbe.cpp"),
        "pmap.c": digest(sources / "osfmk/arm/pmap/pmap.c"),
        "T970WifiNet.cpp": digest(sources / "package/T970WifiNet.cpp"),
        "GpuProbe.cpp": digest(sources / "package/GpuProbe.cpp"),
        "IOUserClient.cpp": digest(sources / "iokit/Kernel/IOUserClient.cpp"),
        "iokit_rpc.c": digest(sources / "osfmk/device/iokit_rpc.c"),
        "ipc_kobject.c": digest(sources / "osfmk/kern/ipc_kobject.c"),
        "ButtonProbe.cpp": digest(sources / "package/ButtonProbe.cpp"),
        "ElishPowerI2c.cpp": digest(sources / "package/ElishPowerI2c.cpp"),
        "ElishBacklight.cpp": digest(sources / "package/ElishBacklight.cpp"),
        "ElishBattery.cpp": digest(sources / "package/ElishBattery.cpp"),
        "kern_exec.o": digest(exec_obj),
        "QcomDwc3.o": digest(dwc3_obj),
        "ElishUfs.late.o": digest(ufs_late),
        "NativeLegacyDisplay.late.o": digest(gop_late),
        "LegacyDisplayProbe.o": digest(probe_obj),
        "pmap.o": digest(pmap_obj),
        "T970WifiNet.late.o": digest(objects / "T970WifiNet.late.o"),
        "GpuProbe.o": digest(gpu_obj),
        "IOUserClient.cpo": digest(iouc_obj),
        "iokit_rpc.o": digest(rpc_obj),
        "ipc_kobject.o": digest(kobj_obj),
        "ButtonProbe.o": digest(btn_obj),
        "ElishPowerI2c.o": digest(i2c_obj),
        "ElishBacklight.o": digest(bl_obj),
        "ElishBattery.o": digest(battery_obj),
        "libUsbCdcAcm.a": digest(usb_archive),
        "libShengUfs.a": digest(ufs_archive),
        "libNativeLegacyDisplay.late.a": digest(gop_archive),
        "libT970Wifi.a": digest(wifi_archive),
        "libAdreno740.a": digest(adreno_archive),
        "libElishPowerUx.a": digest(power_archive),
        **{name: digest(archives / name) for name in unchanged_archives},
    }
    receipt = {
        "baseline_kernel_sha256": run26_kernel_sha,
        "run27_kernel_sha256": run27_kernel_sha,
        "kernel_sha256": digest(kernel),
        "unstripped_sha256": digest(raw),
        "sources": compiled_sources,
        "pmap_functions_changed": pmap_changed,
        "native_adreno_memory_functions_verified": len(cand_mem),
        "pmap_flush_dcache_verified": True,
        "usb_cdc_tx_inflight_present": True,
        "new_symbols_verified": list(required_syms),
    }
    write_json(evidence / "kernel-build-receipt.json", receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
