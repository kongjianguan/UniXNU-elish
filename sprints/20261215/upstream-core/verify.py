from pathlib import Path
import hashlib
import json
import os
import re
import subprocess

SPR = Path(__file__).resolve().parent
ROOT = SPR.parents[2]
CORE = ROOT / ".local/upstream/core"
REPOS = CORE / "work/repos"
UP = REPOS / "upstream"
PERF = REPOS / "perf-k47"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_apply_check(target, patch):
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(target.parent))
    result = subprocess.run(
        ["git", "apply", "--check", str(patch)],
        cwd=target,
        env=env,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def tree_for(label, files):
    first = files[0]
    if first == "NativeLegacyDisplay.cpp":
        return UP / "GopFramebuffer-main" if label == "main" else PERF / "GopFramebuffer"
    if first in ("CompletionWait.h", "NativeUfs.cpp"):
        return UP / "ShengUfs-main" if label == "main" else PERF / "ElishUfs"
    if first == "ArmCpu.cpp":
        return {"main": UP / "ArmCpu-main", "official-pin": UP / "ArmCpu-pin"}.get(label, PERF / "ArmCpu")
    if first.startswith("DarwinBootPkg/"):
        return {"main": UP / "DarwinBoot-main", "official-pin": UP / "DarwinBoot-pin"}.get(label, PERF / "DarwinBoot")
    if first == "ArmDTPlatform.cpp":
        return UP / "ArmDTPlatform-main" if label == "main" else PERF / "ArmDTPlatform"
    if first in ("DirectDisk.h", "NativeRamBlock.cpp"):
        return UP / "RamBlock-main" if label == "main" else PERF / "RamBlock"
    if first.startswith(("NativeBridge", "bridge/", "NativeTurnip", "SharedShader")):
        return REPOS / "AdrenoMetal-main" if label == "main" else PERF / "AdrenoMetal"
    return REPOS / "core-main" if label == "main" else REPOS / "core-pin"


def main():
    expected = json.loads((SPR / "verification.json").read_text())
    failures = []
    checks = 0

    def check(condition, name, detail=""):
        nonlocal checks
        checks += 1
        if not condition:
            failures.append({"check": name, "detail": detail})

    check((CORE / "verification.json").read_bytes() == (SPR / "verification.json").read_bytes(), "two verification copies agree")
    for name, wanted in expected["perf_k47"]["recorded_files_sha256"].items():
        path = ROOT / ".local/images/perf-k47" / name
        check(digest(path) == wanted, "perf-k47 metadata " + name)
    perf = expected["perf_k47"]
    kernel = ROOT / ".local/images/perf-k47/kernel.macho"
    check(digest(kernel) == perf["kernel_file_sha256"] == perf["manifest"]["kernel_sha256"], "perf-k47 kernel.macho")
    actual = perf["actual_sources"]["hashes"]
    files = {
        "GopFramebuffer/NativeLegacyDisplay.cpp": PERF / "GopFramebuffer/NativeLegacyDisplay.cpp",
        "ElishUfs/ElishUfs.cpp": PERF / "ElishUfs/ElishUfs.cpp",
        "ArmCpu/ArmCpu.cpp": PERF / "ArmCpu/ArmCpu.cpp",
        "ArmCpu/ArmCpuSleep.h": PERF / "ArmCpu/ArmCpuSleep.h",
        "DarwinBoot/DarwinBoot.c": PERF / "DarwinBoot/DarwinBootPkg/Driver/DarwinBoot.c",
        "DarwinBoot/MemoryWindow.h": PERF / "DarwinBoot/DarwinBootPkg/Driver/MemoryWindow.h",
        "ArmDTPlatform/ArmDTPlatform.cpp": PERF / "ArmDTPlatform/ArmDTPlatform.cpp",
        "RamBlock/NativeRamBlock.cpp": PERF / "RamBlock/NativeRamBlock.cpp",
        "RamBlock/DirectDisk.h": PERF / "RamBlock/DirectDisk.h",
        "AdrenoMetal/NativeBridgeMetalFrontend.mm": PERF / "AdrenoMetal/NativeBridgeMetalFrontend.mm",
        "AdrenoMetal/SharedShaderCache.h": PERF / "AdrenoMetal/SharedShaderCache.h",
    }
    for name, wanted in actual.items():
        check(digest(files[name]) == wanted, "perf-k47 actual source " + name)
    check(digest(PERF / "Adreno650/NativeAdrenoUserClient.cpp") == "7d61777d23922670faf83d83945052469dd24d7e6f37586f47f105ae4bd9b76d", "perf-k47 actual Adreno650 user client")
    check(all(perf["actual_sources"]["match_perf_k47_source_manifest"].values()), "perf-k47 manifest hashes")

    raw_by_sha = {digest(p): p for p in (CORE / "raw").glob("*.patch")}
    for name, item in expected["snapshots"]["live_github"].items():
        if isinstance(item, dict) and "sha256" in item:
            check(digest(ROOT / item["path"]) == item["sha256"], "snapshot " + name)
    check(digest(ROOT / expected["snapshots"]["watch"]["path"]) == expected["snapshots"]["watch"]["sha256"], "watch snapshot")
    latest_watch = json.loads((ROOT / expected["snapshots"]["latest_watch"]["path"]).read_text())
    check(digest(ROOT / expected["snapshots"]["latest_watch"]["path"]) == expected["snapshots"]["latest_watch"]["sha256"], "latest watch snapshot")
    live = json.loads((ROOT / expected["snapshots"]["live_github"]["path"]).read_text())
    for name, entry in latest_watch["repositories"].items():
        if not name.startswith("UniXNU/"):
            continue
        short = name.split("/", 1)[1]
        if short not in live["official"]:
            continue
        head = entry["branches"][entry["default"]]["oid"]
        ref = live["official"][short]
        check(head == ref["default_head"]["sha"] and len(entry["pulls"]) == len(ref["open_prs"]), "latest watch matches live " + name)
    check(json.loads((CORE / "compare.json").read_text()) == expected["snapshots"]["compare"], "compare snapshot matches")
    attribution = (SPR / "ATTRIBUTION.md").read_text()
    rows = {}
    for line in attribution.splitlines():
        match = re.match(r"\| `([^`]+)` \| `([0-9a-f]{40})` \| `([^`]+)` \|", line)
        if match:
            rows[match.group(1)] = (match.group(2), match.group(3))
    for label, (head, name) in rows.items():
        item = expected["patch_checks"].get(label)
        check(item is not None and head == item["head"] and digest(CORE / "raw" / name) == item["patch_sha256"], "attribution " + label)
    check(set(rows) == set(expected["patch_checks"]), "attribution completeness")

    for key, item in expected["patch_checks"].items():
        patch = raw_by_sha.get(item["patch_sha256"])
        check(patch is not None, "raw patch present " + key)
        if patch is None:
            continue
        for label, result in item["checks"].items():
            target = tree_for(label, item["files"])
            ok = git_apply_check(target, patch)
            check(ok == result["ok"], "patch check consistency " + key + " " + label, f"recorded={result['ok']} actual={ok}")

    for candidate in expected["candidate_checks"]:
        path = ROOT / candidate["file"]
        check(path.exists() and digest(path) == candidate["sha256"], "candidate hash " + candidate["source"])
        if not path.exists():
            continue
        for label, result in candidate["checks"].items():
            if candidate["source"].startswith("ArmDTPlatform"):
                target = UP / "ArmDTPlatform-main" if label == "main" else PERF / "ArmDTPlatform"
            elif candidate["source"].startswith("UniXNU#376"):
                target = REPOS / "core-main" if label == "main" else REPOS / "core-pin"
            else:
                target = REPOS / "AdrenoMetal-main" if label == "main" else PERF / "AdrenoMetal"
            ok = git_apply_check(target, path)
            check(ok == result["ok"], "candidate check consistency " + candidate["source"] + " " + label, f"recorded={result['ok']} actual={ok}")

    total_bytes = 0
    for base in (SPR, CORE):
        for path in base.rglob("*"):
            if path.is_file():
                total_bytes += path.stat().st_size
    check(total_bytes <= 20 * 1024 * 1024, "20 MiB output budget", str(total_bytes))
    report = (SPR / "REPORT.md").read_text()
    for candidate in expected["candidate_checks"]:
        line = next((row for row in report.splitlines() if Path(candidate["file"]).name in row and "来源" in row), "")
        statuses = "，".join(f"{name} {'通过' if result['ok'] else '失败'}" for name, result in candidate["checks"].items())
        check(statuses in line, "candidate status text " + candidate["source"], line)
    local_head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    report = {
        "ok": not failures,
        "checks": checks,
        "failures": failures,
        "output_bytes": total_bytes,
        "local_head_now": local_head,
        "local_head_matches_snapshot": local_head == expected["snapshots"]["local_git"]["head"],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
