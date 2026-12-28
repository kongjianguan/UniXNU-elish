#!/usr/bin/env python3
"""UniXNU Elish 公开可复现构建入口。

脱离维护者私有主机、用户名与硬编码盘符，面向任何克隆本仓库的用户：
  - doctor          检查本机工具链与可选配置文件中的输入项
  - verify-patches  校验 scripts/elish-build-lock.json 登记的全部补丁与驱动 SHA-256
  - init-config     生成可直接编辑的 elish-build.toml 配置文件
  - prepare-source  从固定基线 commit (c581af28...) 准备已打好最新补丁的源码树
  - build           调用 unixnu + prepare-kernel-offline.py 构建内核并打包 -debug-hil.img
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import tomllib
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCK_FILE = REPO_ROOT / "scripts" / "elish-build-lock.json"
EXAMPLE_CONFIG = REPO_ROOT / "elish-build.toml.example"
MAX_IMAGE_BYTES = 195 * 1024 * 1024  # 195 MiB


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_lock() -> dict[str, Any]:
    with LOCK_FILE.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def run_cmd(cmd: list[str], cwd: pathlib.Path | None = None, input_bytes: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, input=input_bytes, check=True)


def check_tool(name: str) -> str | None:
    return shutil.which(name)


def cmd_doctor(args: argparse.Namespace) -> int:
    lock = load_lock()
    missing_common: list[str] = []
    missing_build: list[str] = []

    print(f"目标设备: {lock['target']['model']} ({lock['target']['device']} / {lock['target']['soc']})")
    print(f"目标系统: {lock['target']['os']} ({lock['target']['build']})")
    print(f"Python:   {sys.version.split()[0]}")
    print()

    for group, missing in (("common", missing_common), ("build", missing_build)):
        print(f"[工具检查 · {group}]")
        for tool in lock["required_tools"][group]:
            found = check_tool(tool)
            status = f"OK   {found}" if found else "MISS (未找到)"
            print(f"  {tool:<12} {status}")
            if not found:
                missing.append(tool)
        print()

    print("[工具检查 · optional]")
    for tool in lock["required_tools"]["optional"]:
        found = check_tool(tool)
        status = f"OK   {found}" if found else "SKIP (可选)"
        print(f"  {tool:<12} {status}")
    print()

    if args.config:
        cfg_path = pathlib.Path(args.config).expanduser().resolve()
        if not cfg_path.is_file():
            print(f"FAIL: 配置文件不存在: {cfg_path}", file=sys.stderr)
            return 2
        cfg = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
        paths = cfg.get("paths", {})
        mods = cfg.get("modules", {})
        tools = cfg.get("tools", {})
        print(f"[配置输入检查 · {cfg_path}]")
        checks = {
            "device_tree": paths.get("device_tree", ""),
            "base_boot_img": paths.get("base_boot_img", ""),
            "kernelcache": paths.get("kernelcache", ""),
            "data_ramdisk": paths.get("data_ramdisk", ""),
            "usb_cdc_acm": mods.get("usb_cdc_acm", ""),
            "qcom_dwc3_archive": mods.get("qcom_dwc3_archive", ""),
            "unpack_bootimg": tools.get("unpack_bootimg", ""),
            "mkbootimg": tools.get("mkbootimg", ""),
        }
        bad = 0
        for key, raw in checks.items():
            if not raw or "/path/to/" in raw:
                print(f"  {key:<20} MISS (未填写或仍为示例路径)")
                bad += 1
            elif not pathlib.Path(raw).expanduser().exists():
                print(f"  {key:<20} MISS ({raw})")
                bad += 1
            else:
                print(f"  {key:<20} OK   ({raw})")
        if bad:
            print(f"\n提示: 配置文件中有 {bad} 项输入未就绪。")
            return 1
        print()

    if missing_common or missing_build:
        print("提示: Ubuntu/Debian/WSL 可安装构建依赖：")
        print("  sudo apt update && sudo apt install -y git python3 patch clang lld llvm mtools dosfstools")
        if missing_common:
            return 1
        if args.strict:
            return 1
    print("DOCTOR OK")
    return 0


def iter_lock_files(lock: dict[str, Any]) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for entry in lock["kernel_patch_series"]:
        items.append((entry["path"], entry["sha256"]))
    for entry in lock["installed_sources"]:
        items.append((entry["src"], entry["sha256"]))
    fp = lock["fairplay_driver"]
    items.append((fp["xnu_patch"]["path"], fp["xnu_patch"]["sha256"]))
    items.append((fp["client_patch"]["path"], fp["client_patch"]["sha256"]))
    for src in fp["sources"]:
        items.append((src["path"], src["sha256"]))
    for entry in lock.get("metal_experimental_patches", []):
        items.append((entry["path"], entry["sha256"]))
    latest = lock.get("latest_release_recipes", {})
    for entry in latest.get("patches", []):
        items.append((entry["path"], entry["sha256"]))
    for entry in latest.get("scripts", []):
        items.append((entry["path"], entry["sha256"]))
    return items


def cmd_verify_patches(_args: argparse.Namespace) -> int:
    lock = load_lock()
    entries = iter_lock_files(lock)
    failed = 0
    for rel_path, expected in entries:
        full_path = REPO_ROOT / rel_path
        if not full_path.is_file():
            print(f"FAIL: 缺少文件 {rel_path}", file=sys.stderr)
            failed += 1
            continue
        actual = sha256_file(full_path)
        if actual != expected:
            print(f"FAIL: SHA-256 不匹配 {rel_path}\n  expected={expected}\n  actual  ={actual}", file=sys.stderr)
            failed += 1
    if failed:
        print(f"\nPATCH VERIFY FAIL ({failed}/{len(entries)} 项失败)", file=sys.stderr)
        return 1
    print(f"PATCH VERIFY OK ({len(entries)} files verified against {LOCK_FILE.name})")
    return 0


def cmd_init_config(args: argparse.Namespace) -> int:
    out_path = pathlib.Path(args.out).expanduser()
    if out_path.exists() and not args.force:
        print(f"FAIL: 目标文件已存在（使用 --force 覆盖）: {out_path}", file=sys.stderr)
        return 2
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(EXAMPLE_CONFIG, out_path)
    print(f"WROTE {out_path}")
    return 0


def cmd_prepare_source(args: argparse.Namespace) -> int:
    lock = load_lock()
    rc = cmd_verify_patches(args)
    if rc != 0:
        return rc

    base_dir = pathlib.Path(args.base).expanduser().resolve()
    out_dir = pathlib.Path(args.out).expanduser().resolve()
    expected_commit = lock["upstream"]["elish_board_base"]["commit"]

    if not base_dir.is_dir():
        print(f"FAIL: 基线仓库目录不存在: {base_dir}", file=sys.stderr)
        return 2
    if out_dir.exists():
        print(f"FAIL: 输出目录已存在，为避免覆盖已停止: {out_dir}", file=sys.stderr)
        return 2

    head = subprocess.check_output(["git", "-C", str(base_dir), "rev-parse", "HEAD"], text=True).strip()
    if head != expected_commit:
        print(f"FAIL: 基线 commit 不匹配: 期望 {expected_commit}，实际 {head}", file=sys.stderr)
        return 2

    dirty = subprocess.check_output(["git", "-C", str(base_dir), "status", "--porcelain"], text=True).strip()
    if dirty and not args.allow_dirty:
        print(f"FAIL: 基线仓库存在未提交改动（如确认无误可加 --allow-dirty）:\n{dirty}", file=sys.stderr)
        return 2

    tracked = lock["upstream"]["elish_board_base"]["tracked_paths"]
    extra = lock["upstream"]["elish_board_base"]["extra_paths"]
    out_dir.mkdir(parents=True, exist_ok=False)

    print(f"== 导出基线 {expected_commit[:12]} 到 {out_dir}")
    archive = subprocess.check_output(["git", "-C", str(base_dir), "archive", "--format=tar", "HEAD", "--", *tracked])
    run_cmd(["tar", "-xf", "-"], cwd=out_dir, input_bytes=archive)
    for rel in extra:
        src = base_dir / rel
        if not src.exists():
            print(f"FAIL: 基线缺少额外文件: {src}", file=sys.stderr)
            return 2
        dst = out_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    series_file = out_dir / "patches" / "xnu" / "series"
    for entry in lock["kernel_patch_series"]:
        patch_path = REPO_ROOT / entry["path"]
        mode = entry["mode"]
        print(f"== [{mode}] {entry['path']}")
        if mode == "git_apply":
            cmd = ["git", "apply"]
            ws = entry.get("whitespace")
            if ws:
                cmd.append(f"--whitespace={ws}")
            cmd.append(str(patch_path))
            run_cmd(cmd, cwd=out_dir)
        elif mode == "patch_skip_lines":
            skip = int(entry.get("skip_lines", 0))
            lines = patch_path.read_bytes().splitlines(keepends=True)
            run_cmd(["patch", "-s", "-p1", "--batch", "--fuzz=0", "--forward"], cwd=out_dir, input_bytes=b"".join(lines[skip:]))
        elif mode == "patch_p1":
            run_cmd(["patch", "-p1", "--batch", "--forward"], cwd=out_dir, input_bytes=patch_path.read_bytes())
        elif mode == "verify_applied":
            run_cmd(["git", "apply", "--reverse", "--check", str(patch_path)], cwd=out_dir)
        elif mode == "xnu_series":
            dest = out_dir / entry["dest"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(patch_path, dest)
            patch_name = dest.name
            existing = series_file.read_text(encoding="utf-8").splitlines() if series_file.exists() else []
            if patch_name not in existing:
                with series_file.open("a", encoding="utf-8") as handle:
                    handle.write(f"{patch_name}\n")
        else:
            print(f"FAIL: 未知补丁模式 {mode}", file=sys.stderr)
            return 2

    print("== 安装性能调优头文件与实现片段")
    for item in lock["installed_sources"]:
        src = REPO_ROOT / item["src"]
        for rel_dest in item["dests"]:
            dst = out_dir / rel_dest
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    print("== 准备 ElishFairPlay 本地驱动模块")
    fp_dir = out_dir / "drivers" / "ElishFairPlay"
    fp_dir.mkdir(parents=True, exist_ok=True)
    fp = lock["fairplay_driver"]
    shutil.copy2(REPO_ROOT / fp["xnu_patch"]["path"], fp_dir / pathlib.Path(fp["xnu_patch"]["path"]).name)
    for src_item in fp["sources"]:
        shutil.copy2(REPO_ROOT / src_item["path"], fp_dir / pathlib.Path(src_item["path"]).name)

    manifest = {
        "base_commit": expected_commit,
        "patch_count": len(lock["kernel_patch_series"]),
        "fairplay_driver": str(fp_dir),
        "lock_file": LOCK_FILE.name,
    }
    manifest_path = out_dir / "elish-source-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"SOURCE READY {out_dir}")
    print(f"MANIFEST     {manifest_path}")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    cfg_path = pathlib.Path(args.config).expanduser().resolve()
    if not cfg_path.is_file():
        print(f"FAIL: 配置文件不存在: {cfg_path}（可先运行 init-config）", file=sys.stderr)
        return 2
    cfg = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    paths = cfg.get("paths", {})
    mods = cfg.get("modules", {})
    tools = cfg.get("tools", {})
    bcfg = cfg.get("build", {})

    device_tree = pathlib.Path(paths["device_tree"]).expanduser().resolve()
    out_dir = pathlib.Path(paths.get("out_dir", "./.local/build-out")).expanduser().resolve()
    unixnu_core = pathlib.Path(paths["unixnu_core"]).expanduser().resolve() if paths.get("unixnu_core") else device_tree / "build" / "uniXNU-core" / "unixnu"
    base_img = pathlib.Path(paths["base_boot_img"]).expanduser().resolve()
    kernelcache = pathlib.Path(paths["kernelcache"]).expanduser().resolve()
    data_ramdisk = pathlib.Path(paths["data_ramdisk"]).expanduser().resolve()

    gop = pathlib.Path(mods["gop_framebuffer"]).expanduser().resolve() if mods.get("gop_framebuffer") else device_tree / "build" / "gop" / "b14" / "GopFramebuffer"
    usb = pathlib.Path(mods["usb_cdc_acm"]).expanduser().resolve()
    ufs = pathlib.Path(mods["elish_ufs"]).expanduser().resolve() if mods.get("elish_ufs") else device_tree / "drivers" / "ElishUfs"
    fairplay = device_tree / "drivers" / "ElishFairPlay"
    dwc3 = pathlib.Path(mods["qcom_dwc3_archive"]).expanduser().resolve()

    unpack = pathlib.Path(tools["unpack_bootimg"]).expanduser().resolve()
    mkboot = pathlib.Path(tools["mkbootimg"]).expanduser().resolve()

    jobs = int(args.jobs if args.jobs is not None else bcfg.get("jobs", os.cpu_count() or 8))
    tag = args.tag
    encode_prime = bool(args.encode_prime or bcfg.get("encode_prime", False))
    extra_args = str(bcfg.get("extra_args", "")).strip()
    if encode_prime:
        extra_args = f"{extra_args} elish-encode-prime=1".strip()

    required = {
        "device_tree": device_tree,
        "unixnu_core": unixnu_core,
        "base_boot_img": base_img,
        "kernelcache": kernelcache,
        "data_ramdisk": data_ramdisk,
        "gop_framebuffer": gop,
        "usb_cdc_acm": usb,
        "elish_ufs": ufs,
        "elish_fairplay": fairplay,
        "qcom_dwc3_archive": dwc3,
        "unpack_bootimg": unpack,
        "mkbootimg": mkboot,
    }
    missing = [f"{k}={v}" for k, v in required.items() if not v.exists()]
    if missing:
        print("FAIL: 缺少构建输入：", file=sys.stderr)
        for item in missing:
            print(f"  - {item}", file=sys.stderr)
        return 2

    img_out = out_dir / f"{tag}-debug-hil.img"
    manifest_out = out_dir / f"{tag}.manifest.json"
    kernel_macho = device_tree / "build" / "elish-v2" / "ipados-17.7.11-21H461" / "elish-v2" / "kernel" / "kernel.macho"

    print(f"构建标签:   {tag}")
    print(f"源码树:     {device_tree}")
    print(f"并发任务数: {jobs}")
    print(f"启动参数:   {extra_args or '(默认)'}")
    print(f"输出镜像:   {img_out}")

    if args.dry_run:
        print("DRY-RUN OK（所有输入路径已核验，未执行实际编译）")
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    if img_out.exists():
        print(f"FAIL: 输出镜像已存在: {img_out}", file=sys.stderr)
        return 2

    env = os.environ.copy()
    env["UNIXNU_DEVICE"] = str(device_tree)
    env["UNIXNU_OUT"] = str(device_tree / "build")
    env["XNU_NATIVE_LEGACY_DISPLAY"] = "1"
    env["XNU_EXTRA_LD_ARCHIVES"] = f"-Wl,-force_load,{dwc3}"

    local_modules = [
        "--local-module", f"driver:GopFramebuffer={gop}",
        "--local-module", f"driver:UsbCdcAcm={usb}",
        "--local-module", f"driver:ElishUfs={ufs}",
        "--local-module", f"driver:ElishFairPlay={fairplay}",
    ]

    print("\n== 1/3 配置 defconfig")
    subprocess.run([str(unixnu_core), "defconfig", *local_modules, "elish-v2_defconfig"], cwd=str(device_tree), env=env, check=True)

    print("\n== 2/3 构建内核")
    subprocess.run(
        [
            sys.executable,
            str(device_tree / "build" / "prepare-kernel-offline.py"),
            "build",
            "kernel",
            *local_modules,
            "--kernelcache", str(kernelcache),
            "--data-ramdisk", str(data_ramdisk),
            "-j", str(jobs),
        ],
        cwd=str(device_tree),
        env=env,
        check=True,
    )

    if not kernel_macho.is_file():
        print(f"FAIL: 未生成内核产物: {kernel_macho}", file=sys.stderr)
        return 1

    print("\n== 3/3 打包看门狗启动镜像")
    with tempfile.TemporaryDirectory(prefix=f"elish-pack-{tag}-") as tmp:
        work = pathlib.Path(tmp)
        decode = subprocess.check_output(
            [sys.executable, str(unpack), "--boot_img", str(base_img), "--out", str(work / "base"), "--format=mkbootimg"],
            text=True,
        ).strip()
        payload = work / "payload.fat"
        shutil.copy2(work / "base" / "ramdisk", payload)
        run_cmd(["mcopy", "-i", str(payload), "-o", str(kernel_macho), "::/EFI/UniXNU/Payloads/kernel.macho"])

        watchdog = REPO_ROOT / "scripts" / "wsl" / "elish_watchdog.py"
        if watchdog.is_file():
            toml_tmp = work / "unixnu.toml"
            run_cmd(["mcopy", "-i", str(payload), "::/EFI/UniXNU/unixnu.toml", str(toml_tmp)])
            subprocess.run([sys.executable, "-B", str(watchdog), str(kernel_macho), str(toml_tmp), extra_args], check=True)
            run_cmd(["mcopy", "-i", str(payload), "-o", str(toml_tmp), "::/EFI/UniXNU/unixnu.toml"])

        run_cmd(["fsck.fat", "-n", str(payload)])
        import shlex
        argv = shlex.split(decode)
        for idx, token in enumerate(argv):
            if token == "--ramdisk" and idx + 1 < len(argv):
                argv[idx + 1] = str(payload)
                break
        subprocess.run([sys.executable, str(mkboot), *argv, "-o", str(img_out)], check=True)

    size = img_out.stat().st_size
    if size > MAX_IMAGE_BYTES:
        print(f"FAIL: 镜像体积超过 195 MiB 上限 ({size} bytes)", file=sys.stderr)
        return 1

    manifest = {
        "tag": tag,
        "image": str(img_out),
        "image_sha256": sha256_file(img_out),
        "image_bytes": size,
        "kernel_sha256": sha256_file(kernel_macho),
        "kernel_bytes": kernel_macho.stat().st_size,
        "base_boot_img_sha256": sha256_file(base_img),
        "extra_args": extra_args,
        "jobs": jobs,
    }
    manifest_out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nIMAGE    {img_out}")
    print(f"SHA256   {manifest['image_sha256']}")
    print(f"MANIFEST {manifest_out}")
    print("提示: 请使用 `fastboot boot` 临时引导测试，未经确认勿执行 `fastboot flash`。")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="UniXNU Elish 公开可复现构建工具")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="检查构建工具链与可选配置文件")
    p_doc.add_argument("--config", help="elish-build.toml 路径")
    p_doc.add_argument("--strict", action="store_true", help="缺少编译工具时返回非零")
    p_doc.set_defaults(func=cmd_doctor)

    p_ver = sub.add_parser("verify-patches", help="校验锁定清单中的全部补丁与驱动 SHA-256")
    p_ver.set_defaults(func=cmd_verify_patches)

    p_init = sub.add_parser("init-config", help="生成 elish-build.toml 配置模板")
    p_init.add_argument("--out", default="elish-build.toml", help="输出配置文件路径")
    p_init.add_argument("--force", action="store_true", help="允许覆盖已有文件")
    p_init.set_defaults(func=cmd_init_config)

    p_prep = sub.add_parser("prepare-source", help="从固定基线 commit 导出并应用最新补丁集")
    p_prep.add_argument("--base", required=True, help="基线仓库路径（commit 须为 c581af28...）")
    p_prep.add_argument("--out", required=True, help="输出已打补丁的源码树路径")
    p_prep.add_argument("--allow-dirty", action="store_true", help="允许基线仓库存在未提交改动")
    p_prep.set_defaults(func=cmd_prepare_source)

    p_build = sub.add_parser("build", help="构建内核并打包看门狗启动镜像")
    p_build.add_argument("--config", required=True, help="elish-build.toml 路径")
    p_build.add_argument("--tag", default="elish-latest", help="输出镜像标签")
    p_build.add_argument("--jobs", type=int, help="并行编译任务数")
    p_build.add_argument("--encode-prime", action="store_true", help="启用三簇编码线程软绑定启动参数")
    p_build.add_argument("--dry-run", action="store_true", help="仅检查输入路径，不实际编译")
    p_build.set_defaults(func=cmd_build)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
