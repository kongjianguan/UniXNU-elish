set -euo pipefail

work=/home/misaka/workspace/unixnu-elish-build/build/sprint-hil-45-metrics
cd "$work"
out="$work/revision/reviewer"
mkdir -p "$out"/{evidence,preflight-debug-hil}
proof="$out/evidence"
baseline="$work/../sprint-hil-26-gfx-wifi/images/elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img"
image="images/elish-v2-b2-persist-v4-sprint-hil-45-metrics-debug-hil.img"
receipt="images/build-receipt-debug-hil.json"
report=preflight-debug-hil

{
    bash prepare-run44.sh
    baseline_sha=$(sha256sum "$baseline" | cut -d' ' -f1)
    recipe_sha=$(sha256sum images/release-recipe.toml | cut -d' ' -f1)
    printf 'baseline_sha256=%s\nrecipe_sha256=%s\n' "$baseline_sha" "$recipe_sha"
    image_sha=$(sha256sum "$image" | cut -d' ' -f1)
    jq -e --arg image "$image_sha" --arg baseline "$baseline_sha" --arg recipe "$recipe_sha" '
      .verdict == "PASS" and .blocks == 0 and .baseline.image_sha256 == $baseline
      and .target.image_sha256 == $image and .recipe_sha256 == $recipe
    ' "$report/report.json" >/dev/null
    jq -e --arg image "$image_sha" --arg recipe "$recipe_sha" '
      .image_sha256 == $image and .recipe_sha256 == $recipe
    ' "$receipt" >/dev/null
    jq -e --slurpfile report "$report/report.json" \
        --arg image "$image_sha" --arg baseline "$baseline_sha" --arg recipe "$recipe_sha" '
      .verdict == "PASS" and .blocks == 0 and .candidate_sha256 == $image
      and .baseline_sha256 == $baseline and .recipe_sha256 == $recipe
      and .closed_inventory_count == ($report[0].patches.closed_inventory | length)
      and .verified_patch_count == .closed_inventory_count and .partial_patches_allowed == false
    ' "$report/invariants-receipt.json" >/dev/null
    rg -qx '\*\*PASS \(0 blocks\)\*\*' "$report/report.md"
    printf 'debug-hil_sha256=%s\nstage1=PASS (0 blocks)\ninvariants=PASS (0 blocks)\n' "$image_sha"
} > "$proof/artifact-verification.txt"

{
    echo 'llvm-nm-20 --defined-only --numeric-sort --print-size images/kernel.macho'
    llvm-nm-20 --defined-only --numeric-sort --print-size images/kernel.macho | \
        rg ' (_native_legacy_boot_ms|_native_legacy_pace|_native_legacy_formats|_proc_selfpid|_proc_selfname|.*smb5IclPowerInterest.*)$'
    symbols=$(llvm-nm-20 --defined-only --numeric-sort images/kernel.macho)
    symbol_address() {
        local matches
        matches=$(awk -v symbol="$1" '$NF == symbol { print $1 }' <<<"$symbols")
        test "$(wc -l <<<"$matches")" -eq 1 && [[ "$matches" =~ ^[[:xdigit:]]+$ ]]
        printf '%s\n' "$matches"
    }
    boot=$(symbol_address _native_legacy_boot_ms)
    pace=$(symbol_address _native_legacy_pace)
    formats=$(symbol_address _native_legacy_formats)
    test "$((16#$pace - 16#$boot))" -eq 32
    test "$((16#$formats - 16#$pace))" -eq 80
    printf 'definition_count=1 native_legacy_boot_ms_address_span=32\n'
    printf 'definition_count=1 native_legacy_pace_address_span=80\n'
    llvm-nm-20 --defined-only images/kernel.macho | rg ' [sS] .*smb5IclPowerInterest'
    llvm-nm-20 --undefined-only objects/ElishBattery.o | rg '(^| )_proc_self(pid|name)$'
    actual=$(llvm-ar-20 p kernel-build/libElishPowerUx.a ElishBattery.o | sha256sum | cut -d' ' -f1)
    expected=$(sha256sum objects/ElishBattery.o | cut -d' ' -f1)
    test "$actual" = "$expected"
    printf 'libElishPowerUx.a(ElishBattery.o) sha256=%s\n' "$actual"
} > "$proof/kernel-symbols.txt"

rg -n '^extern "C" \{volatile uint64_t native_legacy_boot_ms|^static uint64_t nowUs|startDisplay\(|native_legacy_metrics_(window|snapshot)|legacyNoteRetired|retireSwap\(|finishTransfer\(|kickSwapQueue\(|IOLock(Lock|Unlock|Alloc)|completeCurrentSwap\(' \
    sources/drivers/GopFramebuffer/NativeLegacyDisplay.cpp > "$proof/source-lines.txt"
rg -n 'probeNowUs|native_legacy_metrics_boot_mark' sources/package/LegacyDisplayProbe.cpp >> "$proof/source-lines.txt"
rg -n 'started = mach_absolute_time|absolutetime_to_nanoseconds\(started,|native_legacy_metrics_snapshot|\[c3-boot' \
    sources/drivers/ElishUfs/ElishUfs.cpp >> "$proof/source-lines.txt"
rg -n 'smb5IclPowerInterest|proc_self(name|pid)|restoreSmb5Icl\(kind' sources/package/ElishBattery.cpp >> "$proof/source-lines.txt"
rg -n 'proc_self(name|pid)' \
    ../../wt-b2-persist/build/sprint-hil-07b/build/elish-v2/ipados-17.7.11-21H461/elish-v2/tree/.cache/xnu-work/bsd/sys/proc.h \
    >> "$proof/source-lines.txt"
rg -n 'elish_debug_device_root|native_legacy_metrics_window|ELISH_DEBUG_METRICS_WINDOW' \
    sources/overlay/xnu/bsd/kern/elish_debug_device.inc >> "$proof/source-lines.txt"
rg -n 'window-start|window-end|debugIoctl\(kMetricsWindow' daemon-source/NativeElishDebug.mm >> "$proof/source-lines.txt"

{
    cat evidence/artifact-sha256.txt
    sha256sum inputs/{boot-frame-metrics,smb5-icl-power-event,adrenoprobed-metrics-window}.patch
    sha256sum sources/drivers/GopFramebuffer/{NativeLegacyDisplay.cpp,LegacyFramePacing.h}
    sha256sum sources/{package/LegacyDisplayProbe.cpp,drivers/ElishUfs/ElishUfs.cpp,package/ElishBattery.cpp}
    sha256sum sources/overlay/xnu/bsd/kern/elish_debug_device.inc daemon-source/NativeElishDebug.mm
} > "$proof/sha256-manifest.txt"

cp "$report"/{report,invariants-receipt}.{json,md} "$out/$report/"
cp evidence/stage1-debug-hil.log "$proof/"
cp evidence/{run45-fingerprint-review.log,run45-adrenoprobed-sha256.txt,kernel-build-receipt.json} "$proof/"
cp evidence/protected-{kernel,daemon,fingerprints,fingerprint-review,pack,stage1}-{before,after}.txt "$proof/"
cp evidence/disassembly/*-against-archived.diff "$proof/"
cp evidence/kernel-commands/{patch-boot-frame-metrics,patch-smb5-icl-power-event}.{json,stderr} "$proof/"
cp evidence/kernel-commands/{ElishBattery-pristine,ElishBattery,archive-libElishPowerUx}.json "$proof/"
cp inputs/reviewed-fingerprints.json "$proof/"
cp images/{release-recipe.toml,build-receipt-debug-hil.json,pack-receipt.json,addon-receipt.json,kernel-fingerprints.json} "$proof/"
bash prepare-run44.sh > "$proof/protected-final.txt"
cat "$proof/artifact-verification.txt"
tail -n 1 "$proof/protected-final.txt"
