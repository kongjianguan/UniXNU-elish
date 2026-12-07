import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tomllib


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_IMAGE_BYTES = 192 * 1024 * 1024  # 201326592 bytes (boot_a partition limit)
REQUIRED_VARIANTS = ("-debug-hil.img", "-nodog.img")


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_sha256(value):
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(Path(path).read_text(), object_pairs_hook=unique_object)


def _is_patch_input(input_id, entry, component_scripts=()):
    if input_id in component_scripts:
        return False
    if input_id.endswith(".patch"):
        return True
    path = entry.get("path")
    if path is None:
        return True
    if not isinstance(path, str):
        return False
    return path.endswith(".patch") or path.startswith("patches/") or "/patches/" in path


def _parse_xnu_args(boot_config):
    if not isinstance(boot_config, dict):
        return None
    default_id = "xnu"
    boot_tbl = boot_config.get("boot")
    if isinstance(boot_tbl, dict) and isinstance(boot_tbl.get("default"), str):
        default_id = boot_tbl["default"]
    entries = boot_config.get("entry")
    if not isinstance(entries, list):
        return None
    for entry in entries:
        if isinstance(entry, dict) and (entry.get("id") == default_id or entry.get("type") == "xnu"):
            args = entry.get("args")
            if isinstance(args, str):
                return args
    return None


def _iter_marker_entries(node, prefix=""):
    if not isinstance(node, dict):
        return
    for key, value in node.items():
        name = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            yield from _iter_marker_entries(value, name)
        else:
            yield name, key, value


def check_watchdog_consistency(target_name, report, *, require_metadata=False):
    """Verify boot_configuration and binary_markers match -debug-hil vs -nodog."""
    errors = []
    if not isinstance(report, dict):
        return ["Stage 1 report must be a JSON object"] if require_metadata else errors
    target_tbl = report.get("target")
    if not isinstance(target_tbl, dict):
        return ["Stage 1 report missing target object"] if require_metadata else errors

    stage1_image = target_tbl.get("image")
    effective_name = target_name if isinstance(target_name, str) and target_name else stage1_image
    is_debug_hil = isinstance(effective_name, str) and effective_name.endswith("-debug-hil.img")
    is_nodog = isinstance(effective_name, str) and effective_name.endswith("-nodog.img")

    if require_metadata or (isinstance(effective_name, str) and effective_name):
        if not is_debug_hil and not is_nodog:
            errors.append(
                f"target image {effective_name!r} must end with explicit -debug-hil.img or -nodog.img variant suffix"
            )
        if isinstance(stage1_image, str) and stage1_image:
            s1_debug = stage1_image.endswith("-debug-hil.img")
            s1_nodog = stage1_image.endswith("-nodog.img")
            if not s1_debug and not s1_nodog:
                errors.append(
                    f"Stage 1 target.image {stage1_image!r} must end with -debug-hil.img or -nodog.img"
                )
            elif (is_debug_hil and not s1_debug) or (is_nodog and not s1_nodog):
                errors.append(
                    f"candidate variant {effective_name!r} does not match Stage 1 target.image {stage1_image!r}"
                )

    boot_config = target_tbl.get("boot_configuration")
    binary_markers = target_tbl.get("binary_markers")
    args_str = _parse_xnu_args(boot_config)

    if require_metadata:
        if not isinstance(boot_config, dict) or not isinstance(args_str, str) or not args_str.strip():
            errors.append("Stage 1 JSON missing valid target.boot_configuration xnu entry args")
        if not isinstance(binary_markers, dict) or not binary_markers:
            errors.append("Stage 1 JSON missing non-empty target.binary_markers object")
        if errors:
            return errors

    if not is_debug_hil and not is_nodog:
        return errors

    if args_str is None and isinstance(target_tbl.get("boot_args"), str):
        args_str = target_tbl.get("boot_args")

    if isinstance(boot_config, dict):
        watchdog_flag = boot_config.get("watchdog")
        if is_debug_hil and watchdog_flag is False:
            errors.append("boot_configuration watchdog=false rejects -debug-hil.img candidate")
        if is_nodog and watchdog_flag is True:
            errors.append("boot_configuration watchdog=true rejects -nodog.img candidate")

    if isinstance(args_str, str):
        tokens = args_str.split()
        probe_vals = []
        for token in tokens:
            match = re.fullmatch(r"elish-gui-probe-seconds=(\d+)", token)
            if match:
                probe_vals.append(int(match.group(1)))
        if is_debug_hil:
            if not probe_vals or any(val <= 0 for val in probe_vals):
                errors.append(
                    "boot_configuration args must enable watchdog (elish-gui-probe-seconds > 0) for -debug-hil.img"
                )
        elif is_nodog:
            if any(val > 0 for val in probe_vals):
                errors.append(
                    "boot_configuration args must disable watchdog (elish-gui-probe-seconds=0) for -nodog.img"
                )

    if isinstance(binary_markers, dict):
        explicit_watchdog_keys = {"watchdog", "watchdog_enabled", "darwinboot_watchdog", "gui_probe_watchdog"}
        for full_name, key, value in _iter_marker_entries(binary_markers):
            key_lower = str(key).lower()
            if key_lower in explicit_watchdog_keys and isinstance(value, bool):
                if is_debug_hil and value is False:
                    errors.append(f"binary_markers {full_name}=false rejects -debug-hil.img candidate")
                elif is_nodog and value is True:
                    errors.append(f"binary_markers {full_name}=true rejects -nodog.img candidate")
            probe_match = re.fullmatch(r"elish-gui-probe-seconds=(\d+)", str(key))
            if probe_match and value is True:
                seconds = int(probe_match.group(1))
                if is_debug_hil and seconds <= 0:
                    errors.append(f"binary_markers {full_name}=true indicates -nodog watchdog disabled")
                elif is_nodog and seconds > 0:
                    errors.append(f"binary_markers {full_name}=true indicates active watchdog on -nodog.img")
            if str(key) == "elish-gui-probe-seconds" and value is False and is_debug_hil:
                errors.append(f"binary_markers {full_name}=false missing watchdog probe marker")
    return errors


def _record(checks, rule, passed, detail):
    checks.append({
        "rule": rule,
        "verdict": "PASS" if passed else "BLOCK",
        "detail": detail,
    })


def _resolve_patch_candidates(recipe_inputs, component_scripts=()):
    by_id = {}
    by_basename = {}
    for input_id, entry in recipe_inputs.items():
        if not isinstance(entry, dict) or not _is_patch_input(input_id, entry, component_scripts):
            continue
        by_id[input_id] = entry
        path = entry.get("path")
        if isinstance(path, str) and path:
            by_basename.setdefault(Path(path).name, []).append(input_id)
    return by_id, by_basename


def verify_recipe_data(recipe, *, recipe_sha256=None, patch_roots=(), patch_dirs=(), patch_files=(),
                       allow_partial_patches=False):
    checks = []

    _record(
        checks,
        "recipe.schema_version",
        recipe.get("schema_version") == 1,
        f"schema_version={recipe.get('schema_version')!r}",
    )

    safety = recipe.get("safety")
    safety_ok = isinstance(safety, dict) and isinstance(safety.get("boot_args_max"), int) and safety["boot_args_max"] > 0
    _record(checks, "recipe.safety", safety_ok, "safety.boot_args_max positive integer")
    if isinstance(safety, dict):
        for key in ("core_diff_sha256", "darwinboot_transport_sha256"):
            if key in safety:
                _record(checks, f"recipe.safety.{key}", is_sha256(safety.get(key)), str(safety.get(key)))
        android = safety.get("android")
        _record(checks, "recipe.safety.android", isinstance(android, dict) and bool(android), "safety.android present")
    else:
        _record(checks, "recipe.safety.android", False, "missing [safety] table")

    payload = recipe.get("payload")
    payload_ok = (
        isinstance(payload, dict)
        and isinstance(payload.get("files"), list)
        and bool(payload["files"])
        and all(isinstance(item, str) and item for item in payload["files"])
    )
    if isinstance(payload, dict) and "esp_bytes" in payload:
        esp_bytes = payload["esp_bytes"]
        payload_ok = payload_ok and isinstance(esp_bytes, int) and 0 < esp_bytes <= MAX_IMAGE_BYTES
    _record(checks, "recipe.payload", payload_ok, "payload.files non-empty and esp_bytes within 192 MiB")

    boot_args = recipe.get("boot_args")
    variants = boot_args.get("variant") if isinstance(boot_args, dict) else None
    variants_ok = isinstance(variants, dict) and all(isinstance(variants.get(v), dict) for v in REQUIRED_VARIANTS)
    _record(checks, "recipe.boot_args.variants", variants_ok, f"required variants {list(REQUIRED_VARIANTS)}")
    if isinstance(variants, dict) and isinstance(variants.get("-nodog.img"), dict):
        nodog_args = variants["-nodog.img"]
        nodog_ok = (
            nodog_args.get("elish-gui-probe-seconds") == "elish-gui-probe-seconds=0"
            and nodog_args.get("elish-usb-log") == "elish-usb-log=0"
        )
        _record(checks, "recipe.boot_args.nodog_invariants", nodog_ok, dict(nodog_args))

    components = recipe.get("component")
    inputs = recipe.get("input")
    if not isinstance(components, dict) or not components:
        _record(checks, "recipe.components", False, "missing or empty [component] table")
        components = {}
    else:
        _record(checks, "recipe.components", True, f"{len(components)} components")

    if not isinstance(inputs, dict) or not inputs:
        _record(checks, "recipe.inputs", False, "missing or empty [input] table")
        inputs = {}
    else:
        bad_input_shas = [
            key for key, val in inputs.items()
            if not isinstance(val, dict) or not is_sha256(val.get("sha256"))
        ]
        _record(
            checks,
            "recipe.inputs.sha256",
            not bad_input_shas,
            "all input entries have valid 64-hex sha256" if not bad_input_shas else f"invalid sha256: {bad_input_shas}",
        )

    component_patches = set()
    component_scripts = set()
    missing_refs = []
    duplicate_refs = []
    for cname, comp in components.items():
        if not isinstance(comp, dict):
            missing_refs.append(f"{cname}: invalid component table")
            continue
        for field in ("patches", "scripts"):
            items = comp.get(field, [])
            if not isinstance(items, list) or not all(isinstance(x, str) and x for x in items):
                missing_refs.append(f"{cname}.{field}: invalid list")
                continue
            seen = set()
            for item_id in items:
                if item_id in seen:
                    duplicate_refs.append(f"{cname}.{field}:{item_id}")
                seen.add(item_id)
                if item_id not in inputs:
                    missing_refs.append(f"{cname}.{field}:{item_id}")
                if field == "patches":
                    component_patches.add(item_id)
                else:
                    component_scripts.add(item_id)

    _record(
        checks,
        "patches.component_refs",
        not missing_refs and not duplicate_refs,
        "all component patch/script refs defined and unique"
        if not missing_refs and not duplicate_refs
        else f"missing={missing_refs}, duplicates={duplicate_refs}",
    )

    patch_inputs = {
        k for k, v in inputs.items()
        if isinstance(v, dict) and _is_patch_input(k, v, component_scripts)
    }
    unreferenced_patches = sorted(patch_inputs - component_patches)
    missing_patch_inputs = sorted(component_patches - patch_inputs)

    explicit_patches = recipe.get("patches")
    explicit_mismatch = None
    if isinstance(explicit_patches, dict) and "closed_inventory" in explicit_patches:
        inv = explicit_patches["closed_inventory"]
        if not isinstance(inv, list) or not all(isinstance(x, str) for x in inv):
            explicit_mismatch = "patches.closed_inventory must be a list of strings"
        elif len(inv) != len(set(inv)):
            explicit_mismatch = "patches.closed_inventory contains duplicate entries"
        elif set(inv) != component_patches:
            explicit_mismatch = (
                f"differs from component patches: missing={sorted(component_patches - set(inv))}, "
                f"extra={sorted(set(inv) - component_patches)}"
            )

    closed_ok = not unreferenced_patches and not missing_patch_inputs and explicit_mismatch is None and not missing_refs
    _record(
        checks,
        "patches.closed_inventory",
        closed_ok,
        f"{len(component_patches)} patches in closed inventory"
        if closed_ok
        else f"unreferenced={unreferenced_patches}, missing={missing_patch_inputs}, explicit={explicit_mismatch}",
    )

    by_id, by_basename = _resolve_patch_candidates(inputs, component_scripts)
    verified_patches = {}

    def verify_one_patch(patch_id, file_path, label):
        if patch_id not in inputs:
            _record(checks, f"patch.file.{label}", False, f"unlisted patch {patch_id}")
            return
        expected_sha = inputs[patch_id].get("sha256")
        actual_sha = sha256_file(file_path)
        ok = is_sha256(expected_sha) and actual_sha == expected_sha
        _record(
            checks,
            f"patch.sha256.{patch_id}",
            ok,
            f"{file_path}: {actual_sha}" if ok else f"{file_path}: expected {expected_sha}, got {actual_sha}",
        )
        if ok:
            verified_patches[patch_id] = actual_sha

    has_patch_sources = bool(patch_roots or patch_dirs or patch_files)
    if not allow_partial_patches and not has_patch_sources:
        _record(
            checks,
            "patches.sources_supplied",
            False,
            "must supply --patch-root or --patch-dir for complete patch verification",
        )

    for root in patch_roots:
        root_path = Path(root)
        if not root_path.is_dir():
            _record(checks, f"patch_root.{root}", False, "patch root directory does not exist")
            continue
        for patch_id, entry in sorted(by_id.items()):
            rel = entry.get("path")
            candidate_file = None
            if isinstance(rel, str) and rel and (root_path / rel).is_file():
                candidate_file = root_path / rel
            elif (root_path / "patches" / f"{patch_id}.patch").is_file():
                candidate_file = root_path / "patches" / f"{patch_id}.patch"
            elif (root_path / "patches" / patch_id).is_file():
                candidate_file = root_path / "patches" / patch_id
            if candidate_file is not None:
                verify_one_patch(patch_id, candidate_file, patch_id)
            elif not allow_partial_patches:
                expected_rel = rel if isinstance(rel, str) and rel else f"patches/{patch_id}"
                _record(checks, f"patch.missing.{patch_id}", False, f"missing patch file {root_path / expected_rel}")

    for patch_dir in patch_dirs:
        dir_path = Path(patch_dir)
        if not dir_path.is_dir():
            _record(checks, f"patch_dir.{patch_dir}", False, "patch directory does not exist")
            continue
        found_files = sorted(p for p in dir_path.iterdir() if p.is_file() and p.suffix == ".patch")
        if not found_files:
            _record(checks, f"patch_dir.{dir_path.name}", False, "no .patch files found in --patch-dir")
            continue
        for patch_file in found_files:
            if patch_file.name in by_id:
                verify_one_patch(patch_file.name, patch_file, patch_file.name)
            elif patch_file.stem in by_id:
                verify_one_patch(patch_file.stem, patch_file, patch_file.name)
            else:
                matches = by_basename.get(patch_file.name, [])
                if len(matches) == 1:
                    verify_one_patch(matches[0], patch_file, patch_file.name)
                elif len(matches) > 1:
                    _record(
                        checks,
                        f"patch.ambiguous.{patch_file.name}",
                        False,
                        f"ambiguous patch basename matches {matches}",
                    )
                else:
                    _record(
                        checks,
                        f"patches.closed_inventory.unlisted.{patch_file.name}",
                        False,
                        f"patch file {patch_file.name} is not in recipe closed inventory",
                    )

    for spec in patch_files:
        if "=" in spec:
            patch_id, file_str = spec.split("=", 1)
            patch_path = Path(file_str)
            if not patch_path.is_file():
                _record(checks, f"patch.file.{patch_id}", False, f"missing patch file {patch_path}")
            else:
                verify_one_patch(patch_id, patch_path, patch_id)
        else:
            patch_path = Path(spec)
            if not patch_path.is_file():
                _record(checks, f"patch.file.{patch_path.name}", False, f"missing patch file {patch_path}")
            elif patch_path.name in by_id:
                verify_one_patch(patch_path.name, patch_path, patch_path.name)
            elif patch_path.stem in by_id:
                verify_one_patch(patch_path.stem, patch_path, patch_path.name)
            else:
                matches = by_basename.get(patch_path.name, [])
                if len(matches) == 1:
                    verify_one_patch(matches[0], patch_path, patch_path.name)
                else:
                    _record(
                        checks,
                        f"patches.closed_inventory.unlisted.{patch_path.name}",
                        False,
                        f"patch file {patch_path.name} is missing or ambiguous in recipe",
                    )

    if not allow_partial_patches and has_patch_sources:
        unverified = sorted(component_patches - set(verified_patches))
        complete_ok = len(verified_patches) == len(component_patches) and not unverified
        sample = unverified[:8]
        suffix = f" (+{len(unverified) - 8} more)" if len(unverified) > 8 else ""
        _record(
            checks,
            "patches.complete_verification",
            complete_ok,
            f"verified {len(verified_patches)}/{len(component_patches)} closed-inventory patches"
            if complete_ok
            else f"verified {len(verified_patches)}/{len(component_patches)}; unverified: {sample}{suffix}",
        )

    return {
        "recipe_sha256": recipe_sha256,
        "component_count": len(components),
        "input_count": len(inputs),
        "closed_inventory_patches": sorted(component_patches),
        "verified_patch_sha256": verified_patches,
        "checks": checks,
    }


def verify_release_invariants(
    recipe_path,
    *,
    candidate_path=None,
    baseline_path=None,
    provenance_path=None,
    stage1_report_path=None,
    patch_roots=(),
    patch_dirs=(),
    patch_files=(),
    allow_partial_patches=False,
):
    recipe_file = Path(recipe_path)
    if not recipe_file.is_file():
        raise ValueError(f"missing recipe file: {recipe_file}")
    recipe_sha256 = sha256_file(recipe_file)
    try:
        recipe = tomllib.loads(recipe_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ValueError(f"invalid release-recipe TOML ({recipe_file}): {error}") from error

    summary = verify_recipe_data(
        recipe,
        recipe_sha256=recipe_sha256,
        patch_roots=patch_roots,
        patch_dirs=patch_dirs,
        patch_files=patch_files,
        allow_partial_patches=allow_partial_patches,
    )
    checks = summary["checks"]

    candidate_sha256 = None
    if candidate_path is not None:
        cpath = Path(candidate_path)
        if not cpath.is_file():
            _record(checks, "candidate.exists", False, f"missing candidate image: {cpath}")
        else:
            size = cpath.stat().st_size
            size_ok = 0 < size <= MAX_IMAGE_BYTES
            _record(checks, "candidate.size", size_ok, f"{size} bytes (max {MAX_IMAGE_BYTES})")
            candidate_sha256 = sha256_file(cpath)
            _record(checks, "candidate.sha256", True, candidate_sha256)

    baseline_sha256 = None
    if baseline_path is not None:
        bpath = Path(baseline_path)
        if not bpath.is_file():
            _record(checks, "baseline.exists", False, f"missing baseline image: {bpath}")
        else:
            size = bpath.stat().st_size
            _record(checks, "baseline.size", size > 0, f"{size} bytes")
            baseline_sha256 = sha256_file(bpath)
            _record(checks, "baseline.sha256", True, baseline_sha256)

    if provenance_path is not None:
        ppath = Path(provenance_path)
        prov = read_json(ppath)
        _record(
            checks,
            "provenance.recipe_sha256",
            prov.get("recipe_sha256") == recipe_sha256,
            f"provenance={prov.get('recipe_sha256')}, recipe={recipe_sha256}",
        )
        if candidate_sha256 is not None:
            _record(
                checks,
                "provenance.image_sha256",
                prov.get("image_sha256") == candidate_sha256,
                f"provenance={prov.get('image_sha256')}, candidate={candidate_sha256}",
            )
        prov_comps = prov.get("components")
        comps = recipe.get("component", {})
        inputs = recipe.get("input", {})
        if not isinstance(prov_comps, dict):
            _record(checks, "provenance.components", False, "provenance.components missing or invalid")
        else:
            comp_errors = []
            for cname, comp in comps.items():
                pcomp = prov_comps.get(cname)
                if not isinstance(pcomp, dict):
                    comp_errors.append(f"missing component {cname}")
                    continue
                for field in ("patches", "scripts"):
                    expected_ids = comp.get(field, [])
                    actual_entries = pcomp.get(field, [])
                    if not isinstance(actual_entries, list):
                        comp_errors.append(f"{cname}.{field} not a list")
                        continue
                    actual_ids = [item.get("id") if isinstance(item, dict) else item for item in actual_entries]
                    if actual_ids != expected_ids:
                        comp_errors.append(f"{cname}.{field} ids mismatch")
                        continue
                    for item in actual_entries:
                        if isinstance(item, dict) and item.get("id") in inputs:
                            if item.get("sha256") != inputs[item["id"]].get("sha256"):
                                comp_errors.append(f"{cname}.{field}.{item['id']} sha256 mismatch")
            _record(
                checks,
                "provenance.components",
                not comp_errors,
                "all provenance components match recipe" if not comp_errors else "; ".join(comp_errors),
            )

    if stage1_report_path is not None:
        spath = Path(stage1_report_path)
        if spath.suffix != ".json":
            _record(checks, "stage1.format", False, f"Stage 1 report must be a .json file: {spath.name}")
        else:
            report = read_json(spath)
            stage1_ok = (
                report.get("summary") == "PASS (0 blocks)"
                and report.get("verdict") == "PASS"
                and type(report.get("blocks")) is int
                and report.get("blocks") == 0
            )
            _record(checks, "stage1.verdict", stage1_ok, f"verdict={report.get('verdict')}, blocks={report.get('blocks')}")
            _record(
                checks,
                "stage1.recipe_sha256",
                report.get("recipe_sha256") == recipe_sha256,
                f"stage1={report.get('recipe_sha256')}, recipe={recipe_sha256}",
            )
            target_tbl = report.get("target") if isinstance(report.get("target"), dict) else {}
            baseline_tbl = report.get("baseline") if isinstance(report.get("baseline"), dict) else {}
            if candidate_sha256 is not None:
                _record(
                    checks,
                    "stage1.target_sha256",
                    target_tbl.get("image_sha256") == candidate_sha256,
                    f"stage1={target_tbl.get('image_sha256')}, candidate={candidate_sha256}",
                )
            if baseline_sha256 is not None:
                _record(
                    checks,
                    "stage1.baseline_sha256",
                    baseline_tbl.get("image_sha256") == baseline_sha256,
                    f"stage1={baseline_tbl.get('image_sha256')}, baseline={baseline_sha256}",
                )
            target_name = Path(candidate_path).name if candidate_path is not None else target_tbl.get("image", "")
            watchdog_errors = check_watchdog_consistency(target_name, report, require_metadata=True)
            _record(
                checks,
                "stage1.watchdog_consistency",
                not watchdog_errors,
                "watchdog markers match target variant" if not watchdog_errors else "; ".join(watchdog_errors),
            )

    blocks = [item for item in checks if item["verdict"] != "PASS"]
    verdict = "BLOCK" if blocks else "PASS"
    return {
        "verdict": verdict,
        "blocks": len(blocks),
        "summary": f"{verdict} ({len(blocks)} blocks)",
        "recipe_sha256": recipe_sha256,
        "candidate_sha256": candidate_sha256,
        "baseline_sha256": baseline_sha256,
        "component_count": summary["component_count"],
        "input_count": summary["input_count"],
        "closed_inventory_count": len(summary["closed_inventory_patches"]),
        "verified_patch_count": len(summary["verified_patch_sha256"]),
        "partial_patches_allowed": bool(allow_partial_patches),
        "verified_patch_sha256": summary["verified_patch_sha256"],
        "checks": checks,
        "block_details": blocks,
    }


def render_markdown(report):
    lines = [
        "# Elish release preflight invariants",
        "",
        f"**{report['summary']}**",
        "",
        f"- Recipe SHA-256 `{report['recipe_sha256']}`",
        f"- Components `{report['component_count']}`, Inputs `{report['input_count']}`, "
        f"Inventory patches `{report['closed_inventory_count']}`, "
        f"Verified patches `{report['verified_patch_count']}`",
    ]
    if report.get("candidate_sha256"):
        lines.append(f"- Target SHA-256 `{report['candidate_sha256']}`")
    if report.get("baseline_sha256"):
        lines.append(f"- Baseline SHA-256 `{report['baseline_sha256']}`")
    lines.extend(["", "## Checks", ""])
    for item in report["checks"]:
        lines.append(f"- **{item['verdict']}** `{item['rule']}` {item['detail']}")
    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Verify deterministic Elish release-recipe and artifact invariants.")
    parser.add_argument("candidate_pos", nargs="?", type=Path, help="Optional candidate image path")
    parser.add_argument("--candidate", type=Path, help="Candidate image path")
    parser.add_argument("--baseline", type=Path, help="Baseline image path")
    parser.add_argument("--recipe", type=Path, required=True, help="Path to release-recipe.toml")
    parser.add_argument("--provenance", type=Path, help="Optional build-receipt.json path")
    parser.add_argument("--stage1-report", type=Path, help="Optional Stage 1 report.json path")
    parser.add_argument("--patch-root", action="append", default=[], type=Path, help="Root tree for recipe input paths")
    parser.add_argument("--patch-dir", action="append", default=[], type=Path, help="Directory of patch files to verify")
    parser.add_argument("--patch-file", action="append", default=[], help="Explicit patch file or id=path entry")
    parser.add_argument(
        "--allow-partial-patches",
        action="store_true",
        help="Non-gating diagnostic flag allowing partial patch subset verification",
    )
    parser.add_argument("--dyld-cache-dir", type=Path, help="Optional donor dyld cache path (accepted for CLI parity)")
    parser.add_argument("--output", type=Path, help="Directory to write invariants-receipt.json and invariants-receipt.md")
    parser.add_argument("--out", "--json", dest="out_json", type=Path, help="Optional single JSON output file")
    args = parser.parse_args()

    if args.candidate_pos is not None and args.candidate is not None:
        parser.error("specify candidate either positionally or via --candidate, not both")
    candidate = args.candidate if args.candidate is not None else args.candidate_pos

    try:
        report = verify_release_invariants(
            args.recipe,
            candidate_path=candidate,
            baseline_path=args.baseline,
            provenance_path=args.provenance,
            stage1_report_path=args.stage1_report,
            patch_roots=args.patch_root,
            patch_dirs=args.patch_dir,
            patch_files=args.patch_file,
            allow_partial_patches=args.allow_partial_patches,
        )
    except (OSError, ValueError, TypeError, KeyError) as error:
        report = {
            "verdict": "BLOCK",
            "blocks": 1,
            "summary": "BLOCK (1 blocks)",
            "closed_inventory_count": 0,
            "verified_patch_count": 0,
            "error": str(error),
            "checks": [{"rule": "invariants.input", "verdict": "BLOCK", "detail": str(error)}],
            "block_details": [{"rule": "invariants.input", "verdict": "BLOCK", "detail": str(error)}],
        }

    if args.output is not None:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "invariants-receipt.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        if "recipe_sha256" in report:
            (args.output / "invariants-receipt.md").write_text(render_markdown(report))
    if args.out_json is not None:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")

    if report["blocks"]:
        print(f"INVARIANTS_STATUS=FAIL\n{report['summary']}", file=sys.stderr)
        for item in report["block_details"]:
            print(f"- {item['rule']}: {item['detail']}", file=sys.stderr)
        return 1

    print(
        f"INVARIANTS_STATUS=PASS\n{report['summary']} "
        f"(components={report['component_count']}, inventory_patches={report['closed_inventory_count']}, "
        f"verified_patches={report['verified_patch_count']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
