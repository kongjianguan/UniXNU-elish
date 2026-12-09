set -euo pipefail

export DEVELOPER_DIR=/Library/Developer/CommandLineTools
work=$(cd "$(dirname "$0")" && pwd)
baseline="$work/../review-input/signed/adrenoprobed"
signed="$work/signed"
export TMPDIR="$work/tmp"
mkdir -p "$signed" "$TMPDIR"
codesign --verify --strict "$baseline"
codesign --display --entitlements :- "$baseline" > "$signed/baseline-entitlements.plist"
cp "$work/adrenoprobed.unsigned" "$signed/adrenoprobed"
codesign --force --sign - --pagesize 4096 --identifier org.blu-sharky.adrenoprobed \
    --entitlements "$signed/baseline-entitlements.plist" "$signed/adrenoprobed"
codesign --verify --strict --verbose=4 "$signed/adrenoprobed" > "$signed/adrenoprobed-verify.txt" 2>&1
codesign --display --verbose=4 "$signed/adrenoprobed" > "$signed/adrenoprobed-display.txt" 2>&1
codesign --display --entitlements :- "$signed/adrenoprobed" > "$signed/adrenoprobed-entitlements.plist"
cmp "$signed/baseline-entitlements.plist" "$signed/adrenoprobed-entitlements.plist"
rg -qx 'Page size=4096' "$signed/adrenoprobed-display.txt"
awk -F= '$1=="CDHash" {print $2}' "$signed/adrenoprobed-display.txt" > "$signed/adrenoprobed.cdhash"
rg -x '[0-9a-f]{40}' "$signed/adrenoprobed.cdhash"
shasum -a 256 "$signed/adrenoprobed"
