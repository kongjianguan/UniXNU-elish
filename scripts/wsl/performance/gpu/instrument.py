import argparse
import difflib
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LOCAL = ROOT / ".local"
PARTS = HERE / "parts"
PATCHES = HERE / "patches"

PERFORMANCE_PATCH = ROOT / "scripts/wsl/patches/elish-performance.patch"
AX_PATCH = ROOT / "tools/adrenoprobed/elish-ax.patch"
PERF_SRC = LOCAL / "gfx-work/perf-src"
SOC = LOCAL / "elish-display/b13-work/source/refs/UniXNU-sm8250-common/kits/Sm8250Platform"
DAEMON_SOURCE = LOCAL / "dag-bangdream/release/evidence/inputs/scripts/NativeElishDebug.mm"
CONTROL_HEADER = HERE / "ElishGpuControl.h"

EXPECTED = {
    PERFORMANCE_PATCH: "601e19ab68545950348d03c07b84da43fa121aacfdee65e670921ecf0f998203",
    AX_PATCH: "2a9f46e629ddb16e21d0ac1e8f6c0bc7e7dcedccecfd7d1eff51824879ae16c4",
    PERF_SRC / "package/CpuFreqProbe.cpp": "d396928de15e85327da40386dd5854ed79b476fdab91cf932deef4c509015800",
    PERF_SRC / "package/GpuProbe.cpp": "aad8050ffa47a6f491f04f8ca7728f3e737243a881173cf1e3f7197c1b8014a3",
    PERF_SRC / "drivers/Adreno650/NativeAdrenoPublish.cpp": "b1e551ed9d6317164cf7689df4828390ea47aefe5d4ade2a66b3ef85e4c544ae",
    SOC / "A650Gmu.c": "be556a4c22f680d76efbf50fc9e1ad7e8da30f5601c64091a9a2408cd3a749b6",
    SOC / "A650Gmu.h": "46058b85abe69d94500970826046897294a12de70e7d181ab0c616d858e9c8fd",
    DAEMON_SOURCE: "11e586b5765adfdf32a3a3b49f76da0ba8f165e5d04190278bb0e5a313e42a0c",
}

DEVICE_FILES = (
    "package/CpuFreqProbe.cpp",
    "package/GpuProbe.cpp",
    "drivers/Adreno650/NativeAdrenoPublish.cpp",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_one(text, old, new):
    if text.count(old) != 1:
        raise ValueError("source anchor changed: " + old[:80])
    return text.replace(old, new)


def run_patch(folder, data):
    result = subprocess.run(
        ["/usr/bin/patch", "-p1", "--batch", "--fuzz=0", "--forward"],
        cwd=folder,
        input=data.encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    output = result.stdout + result.stderr
    if result.returncode or b"fuzz" in output.lower() or b"offset" in output.lower():
        raise ValueError("patch failed: " + output.decode(errors="replace")[-800:])


def patch_sections(text):
    sections = {}
    for part in text.split("diff --git ")[1:]:
        match = re.search(r"^\+\+\+ b/(.+)$", part, re.M)
        if match:
            sections[match.group(1)] = "diff --git " + part
    return sections


def file_diff(name, before, after):
    if before == after or not after.endswith("\n"):
        raise ValueError("invalid change: " + name)
    return "diff --git a/%s b/%s\n" % (name, name) + "".join(
        difflib.unified_diff(before.splitlines(True), after.splitlines(True), "a/" + name, "b/" + name)
    )


def new_file_diff(name, data):
    if not data.endswith("\n") or data.startswith("\n"):
        raise ValueError("invalid new file: " + name)
    return (
        f"diff --git a/{name} b/{name}\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        f"+++ b/{name}\n"
        f"@@ -0,0 +1,{len(data.splitlines())} @@\n"
        + "".join("+" + line for line in data.splitlines(True))
    )


def build_cpu(text):
    text = replace_one(text, "bool gThermalReady;", "uint32_t gThermalReady;")
    text = replace_one(
        text,
        "        gTsensDeciC[b] = hottest;",
        "        __atomic_store_n(&gTsensDeciC[b], hottest, __ATOMIC_RELAXED);",
    )
    text = replace_one(
        text,
        "    const bool valid = gTsensDeciC[0] != kInvalidTemp && gTsensDeciC[1] != kInvalidTemp;\n"
        "    const int hottest = gTsensDeciC[0] > gTsensDeciC[1] ? gTsensDeciC[0] : gTsensDeciC[1];",
        "    const int first = __atomic_load_n(&gTsensDeciC[0], __ATOMIC_RELAXED);\n"
        "    const int second = __atomic_load_n(&gTsensDeciC[1], __ATOMIC_RELAXED);\n"
        "    const bool valid = first != kInvalidTemp && second != kInvalidTemp;\n"
        "    const int hottest = first > second ? first : second;",
    )
    text = replace_one(
        text,
        "    gThermalReady = valid;",
        "    __atomic_store_n(&gThermalReady, valid ? 1u : 0u, __ATOMIC_RELEASE);",
    )
    anchor = 'extern "C" void elish_cpufreq_start(void) {'
    text = replace_one(
        text,
        anchor,
        'extern "C" int elish_performance_thermal(int32_t *temp0, int32_t *temp1) {\n'
        "    if (!temp0 || !temp1 || !__atomic_load_n(&gThermalReady, __ATOMIC_ACQUIRE)) return 0;\n"
        "    const int32_t first = __atomic_load_n(&gTsensDeciC[0], __ATOMIC_RELAXED);\n"
        "    const int32_t second = __atomic_load_n(&gTsensDeciC[1], __ATOMIC_RELAXED);\n"
        "    if (first == kInvalidTemp || second == kInvalidTemp) return 0;\n"
        "    *temp0 = first;\n"
        "    *temp1 = second;\n"
        "    return 1;\n"
        "}\n\n" + anchor,
    )
    return text


def build_gpu(text):
    text = replace_one(
        text,
        '#include "ElishPerformance.h"\n',
        '#include "ElishPerformance.h"\n#include "ElishGpuControl.h"\n',
    )
    text = replace_one(
        text,
        "uint32_t native_elish_gpu_perf_level;\n}\n#include \"NativeAdrenoGmuContext.h\"",
        "uint32_t native_elish_gpu_perf_level;\n"
        "int elish_performance_thermal(int32_t *, int32_t *) __attribute__((weak_import));\n"
        "}\n#include \"NativeAdrenoGmuContext.h\"",
    )
    text = replace_one(
        text,
        "namespace {\nunsigned gMode;",
        "namespace {\n"
        "constexpr uint32_t kGpuWaitSleepDefaultUs = 100, kGpuWaitSpinDefaultUs = 20;\n"
        "IOLock *gGpuControlLock;\n"
        "uint32_t gGpuCurrentPerf, gGpuDefaultPerf, gGpuCurrentBandwidth, gGpuDefaultBandwidth;\n"
        "uint32_t gGpuWaitSleepUs = kGpuWaitSleepDefaultUs, gGpuWaitSpinUs = kGpuWaitSpinDefaultUs;\n"
        "uint64_t gGpuControlGeneration;\n"
        "unsigned gMode;",
    )
    text = replace_one(
        text,
        "        assert_wait_timeout(event_t(&gIrqCount), THREAD_UNINT, 100, NSEC_PER_USEC);",
        "        const uint32_t sleepUs = __atomic_load_n(&gGpuWaitSleepUs, __ATOMIC_RELAXED);\n"
        "        assert_wait_timeout(event_t(&gIrqCount), THREAD_UNINT, sleepUs, NSEC_PER_USEC);",
    )
    text = replace_one(
        text,
        "        IODelay(20);",
        "        const uint32_t spinUs = __atomic_load_n(&gGpuWaitSpinUs, __ATOMIC_RELAXED);\n"
        "        IODelay(spinUs);",
    )
    text = replace_one(
        text,
        "        native_gpu_step = 101;\n        native_elish_gpu_perf_level = perf;",
        "        native_gpu_step = 101;\n"
        "        native_elish_gpu_perf_level = perf;\n"
        "        gGpuControlLock = IOLockAlloc();\n"
        "        gGpuCurrentPerf = gGpuDefaultPerf = perf;\n"
        "        gGpuCurrentBandwidth = gGpuDefaultBandwidth = gStartup.bandwidth_count ? gStartup.bandwidth_count - 1 : 0;\n"
        "        gGpuWaitSleepUs = kGpuWaitSleepDefaultUs;\n"
        "        gGpuWaitSpinUs = kGpuWaitSpinDefaultUs;\n"
        "        __atomic_store_n(&gGpuControlGeneration, 0ull, __ATOMIC_RELAXED);",
    )
    controller = (PARTS / "gpu-controller.inc").read_text()
    text = replace_one(text, "void gpuThread(void *, wait_result_t) {", controller + "void gpuThread(void *, wait_result_t) {")
    wrapper = (PARTS / "gpu-control-wrapper.inc").read_text()
    text = replace_one(
        text,
        "}  // namespace\n\nextern \"C\" void native_gpu_probe(void) {",
        "}  // namespace\n\n" + wrapper + '\nextern "C" void native_gpu_probe(void) {',
    )
    return text


def build_publish(text):
    text = replace_one(
        text,
        '#include "ElishPerformance.h"\n',
        '#include "ElishPerformance.h"\n#include "ElishGpuControl.h"\n',
    )
    text = replace_one(
        text,
        '#include "PerformanceDriver.inc"\n',
        '#include "PerformanceDriver.inc"\n'
        'extern "C" void elish_performance_gpu_control(const ElishGpuControlRequest *, ElishGpuControlResponse *);\n'
        "static IOReturn elishGpuControlCall(IOExternalMethodArguments *args) {\n"
        "    if (!args || !args->structureInput || !args->structureOutput ||\n"
        "        args->structureInputSize != sizeof(ElishGpuControlRequest) ||\n"
        "        args->structureOutputSize != sizeof(ElishGpuControlResponse) ||\n"
        "        args->structureInputDescriptor || args->structureOutputDescriptor ||\n"
        "        args->scalarInputCount || args->scalarOutputCount)\n"
        "        return kIOReturnBadArgument;\n"
        "    if (IOUserClient::clientHasPrivilege(current_task(), kIOClientPrivilegeAdministrator) != kIOReturnSuccess)\n"
        "        return kIOReturnNotPrivileged;\n"
        "    ElishGpuControlResponse response{};\n"
        "    elish_performance_gpu_control(static_cast<const ElishGpuControlRequest *>(args->structureInput), &response);\n"
        "    memcpy(args->structureOutput, &response, sizeof(response));\n"
        "    return kIOReturnSuccess;\n"
        "}\n",
    )
    text = replace_one(
        text,
        "    if (selector == ElishPerformanceMethod) return elishReadPerformance(arguments);\n",
        "    if (selector == ElishPerformanceMethod) return elishReadPerformance(arguments);\n"
        "    if (selector == ElishGpuControlMethod) return elishGpuControlCall(arguments);\n",
    )
    return text


def build_gmu_c(text):
    function = (PARTS / "A650GmuSetFrequency.inc").read_text()
    return replace_one(text, "A650GmuStatus A650GmuPowerGx(", function + "A650GmuStatus A650GmuPowerGx(")


def build_gmu_h(text):
    declaration = (PARTS / "A650GmuSetFrequency.h").read_text()
    return replace_one(
        text,
        "/* The HFI tables for pipa:",
        declaration + "/* The HFI tables for pipa:",
    )


def build_daemon(text):
    text = replace_one(
        text,
        '#include "ElishAX.inc"\n',
        '#include "ElishAX.inc"\n' + (PARTS / "daemon-gpu-control.inc").read_text(),
    )
    return replace_one(
        text,
        '    if (command == "ax") return ax::executeRequest(args, connection);\n',
        '    if (command == "ax") return ax::executeRequest(args, connection);\n'
        '    if (command == "gpu-control") return gpu_control::execute(args);\n',
    )


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for path, expected in EXPECTED.items():
        if digest(path) != expected:
            raise ValueError(f"input changed: {path}")

    sections = patch_sections(PERFORMANCE_PATCH.read_text())
    with tempfile.TemporaryDirectory(dir=HERE, prefix=".stage-") as name:
        stage = Path(name)
        for relative in DEVICE_FILES:
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(PERF_SRC / relative, target)
        for relative in DEVICE_FILES:
            run_patch(stage, sections[relative])

        originals = {relative: (stage / relative).read_text() for relative in DEVICE_FILES}
        finals = dict(originals)
        finals["package/CpuFreqProbe.cpp"] = build_cpu(originals["package/CpuFreqProbe.cpp"])
        finals["package/GpuProbe.cpp"] = build_gpu(originals["package/GpuProbe.cpp"])
        finals["drivers/Adreno650/NativeAdrenoPublish.cpp"] = build_publish(originals["drivers/Adreno650/NativeAdrenoPublish.cpp"])
        header = CONTROL_HEADER.read_text()
        device_patch = (
            new_file_diff("package/ElishGpuControl.h", header)
            + new_file_diff("drivers/Adreno650/ElishGpuControl.h", header)
            + "".join(file_diff(relative, originals[relative], finals[relative]) for relative in DEVICE_FILES)
        )

        gmu_originals = {name: (SOC / name).read_text() for name in ("A650Gmu.c", "A650Gmu.h")}
        gmu_finals = {
            "A650Gmu.c": build_gmu_c(gmu_originals["A650Gmu.c"]),
            "A650Gmu.h": build_gmu_h(gmu_originals["A650Gmu.h"]),
        }
        gmu_patch = "".join(
            file_diff("kits/Sm8250Platform/" + name, gmu_originals[name], gmu_finals[name])
            for name in ("A650Gmu.c", "A650Gmu.h")
        )

        daemon_stage = stage / "daemon"
        daemon_stage.mkdir()
        shutil.copy2(DAEMON_SOURCE, daemon_stage / "NativeElishDebug.mm")
        run_patch(daemon_stage, AX_PATCH.read_text())
        daemon_original = (daemon_stage / "NativeElishDebug.mm").read_text()
        daemon_final = build_daemon(daemon_original)
        daemon_patch = file_diff("NativeElishDebug.mm", daemon_original, daemon_final)

        produced = {
            "gpu-runtime.patch": device_patch,
            "A650Gmu-runtime.patch": gmu_patch,
            "adrenoprobed-gpu-control.patch": daemon_patch,
        }
        verify = stage / "verify"
        verify.mkdir()
        for relative in DEVICE_FILES:
            target = verify / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(originals[relative])
        run_patch(verify, device_patch)
        for relative in DEVICE_FILES:
            if (verify / relative).read_text() != finals[relative]:
                raise ValueError("device patch verification failed: " + relative)
        for relative in ("package/ElishGpuControl.h", "drivers/Adreno650/ElishGpuControl.h"):
            if (verify / relative).read_text() != header:
                raise ValueError("header patch verification failed: " + relative)
        gmu_verify = stage / "gmu"
        (gmu_verify / "kits/Sm8250Platform").mkdir(parents=True)
        for name, text in gmu_originals.items():
            (gmu_verify / "kits/Sm8250Platform" / name).write_text(text)
        run_patch(gmu_verify, gmu_patch)
        for name, text in gmu_finals.items():
            if (gmu_verify / "kits/Sm8250Platform" / name).read_text() != text:
                raise ValueError("GMU patch verification failed: " + name)
        daemon_verify = stage / "daemon-verify"
        daemon_verify.mkdir()
        (daemon_verify / "NativeElishDebug.mm").write_text(daemon_original)
        run_patch(daemon_verify, daemon_patch)
        if (daemon_verify / "NativeElishDebug.mm").read_text() != daemon_final:
            raise ValueError("daemon patch verification failed")

        PATCHES.mkdir(exist_ok=True)
        for name, text in produced.items():
            path = PATCHES / name
            if args.write:
                path.write_text(text)
            if not path.exists() or path.read_text() != text:
                raise ValueError("patch differs: " + name)
            print(name, hashlib.sha256(text.encode()).hexdigest())


if __name__ == "__main__":
    main()
