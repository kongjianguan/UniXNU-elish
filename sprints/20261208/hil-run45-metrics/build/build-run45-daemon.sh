set -euo pipefail

work=$PWD
project=$(dirname "$(dirname "$work")")
run26="$project/build/sprint-hil-26-gfx-wifi"
run42="$project/build/sprint-hil-42-clear-migration"
source="$work/daemon-source"
out="$work/graphics/run45-daemon"
metal="$run26/metal/drivers/AdrenoMetal"
sdk="$project/wt-b2-persist/build/sprint-hil-07b/iPhoneOS17.5.sdk"
clang=/opt/unixnu-linux/llvm/bin/clang-24
auth="$run42/inputs/debug-auth.sha256.bin"
mkdir -p "$source" "$out" evidence/graphics-commands
test "$(stat -c %s "$auth")" = 32
test "$(stat -c %a "$auth")" = 600
cp "$run42/sources/"{NativeAdrenoProbeDaemon.cpp,NativeElishDebug.mm} "$source/"

record() {
    local name=$1
    shift
    printf '%q ' "$@" > "evidence/graphics-commands/$name.command"
    printf '\n' >> "evidence/graphics-commands/$name.command"
    "$@" > "evidence/graphics-commands/$name.stdout" 2> "evidence/graphics-commands/$name.stderr" || {
        cat "evidence/graphics-commands/$name.stderr" >&2
        return 1
    }
    test ! -s "evidence/graphics-commands/$name.stderr"
}

record window-daemon-patch-check git -C "$source" apply --check "$work/inputs/adrenoprobed-metrics-window.patch"
record window-daemon-patch-apply git -C "$source" apply "$work/inputs/adrenoprobed-metrics-window.patch"
flags=(--driver-mode=g++ -std=c++17 -target arm64-apple-ios17.0 -isysroot "$sdk"
    -O2 -g -Wall -Wextra -Werror -Wno-deprecated-declarations -fstack-protector-strong)
includes=(-I "$work/metal-input/include" -I "$metal" -I "$run26/metal/drivers/Adreno740"
    -I "$run26/metal-input/kits/AdrenoPM4" -I "$run26/metal-input/include")

record window-NativeAdrenoProbeDaemon "$clang" "${flags[@]}" "${includes[@]}" -DELISH_DEBUG_HIL=1 \
    -c "$source/NativeAdrenoProbeDaemon.cpp" -o "$out/NativeAdrenoProbeDaemon.o"
record window-NativeOsLogExport "$clang" "${flags[@]}" -fobjc-arc \
    -c "$metal/NativeOsLogExport.mm" -o "$out/NativeOsLogExport.o"
record window-NativeElishDebug "$clang" "${flags[@]}" -fobjc-arc \
    -c "$source/NativeElishDebug.mm" -o "$out/NativeElishDebug.o"
record window-link-daemon /usr/bin/ld64.lld-20 -execute -arch arm64 -platform_version ios 17.0 17.5 \
    -syslibroot "$sdk" -fatal_warnings -undefined error -dead_strip -L"$sdk/usr/lib" \
    -F"$sdk/System/Library/Frameworks" -sectcreate __TEXT __elish_auth "$auth" \
    "$out/"{NativeAdrenoProbeDaemon,NativeOsLogExport,NativeElishDebug}.o "$run26/metal/AdrenoPM4.o" \
    -framework Foundation -framework CoreFoundation -framework IOKit -lc++ -lobjc -lSystem -lz \
    -o "$work/adrenoprobed.unsigned"
record window-strip-daemon llvm-strip-20 -x "$work/adrenoprobed.unsigned"
llvm-objdump-20 -d "$work/adrenoprobed.unsigned" > "$TMPDIR/run45-adrenoprobed.asm"
if rg -ni '\b(mrs|msr)\b.*\b(dit|s3_3_c4_c2_5)\b' "$TMPDIR/run45-adrenoprobed.asm"; then exit 1; fi
llvm-nm-20 -um "$work/adrenoprobed.unsigned" > evidence/run45-adrenoprobed-imports.txt
sha256sum "$source/NativeElishDebug.mm" "$work/adrenoprobed.unsigned" | tee evidence/run45-adrenoprobed-sha256.txt
