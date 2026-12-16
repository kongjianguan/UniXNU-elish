#!/usr/bin/env bash
set -euo pipefail

die() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
say() { printf '\n== %s\n' "$*"; }

TAG=${1:?usage: appsync-hil-build.sh <tag> <jobs> <input-dir>}
JOBS=${2:-12}
INPUT=${3:?usage: appsync-hil-build.sh <tag> <jobs> <input-dir>}
[[ $TAG =~ ^[A-Za-z0-9._-]{1,64}$ ]] || die "bad tag: $TAG"
ROOT=${UNIXNU_BUILD_ROOT:-/home/misaka/workspace/unixnu-elish-build}
DEV=${UNIXNU_DEVICE:-$ROOT/wifi-ajfix/wt}
OUT=$ROOT/build/hil-pack
BASE_TAG=$TAG-base
BASE_IMG=$OUT/$BASE_TAG-debug-hil.img
BASE_MANIFEST=$OUT/$BASE_TAG.manifest.json
BASE_LOG=$OUT/$BASE_TAG.build.log
FINAL_IMG=$OUT/$TAG-appsync-debug-hil.img
FINAL_MANIFEST=$OUT/$TAG.manifest.json
FINAL_LOG=$OUT/$TAG.build.log
VERIFY_JSON=$OUT/$TAG.appsync-verify.json
KERNEL=$DEV/build/elish-v2/ipados-17.7.11-21H461/elish-v2/kernel/kernel.macho
PYTHON=$ROOT/.venv312/bin/python
[ -x "$PYTHON" ] || die "missing python 3.12 environment: $PYTHON"
"$PYTHON" -B -c 'import tomllib' || die "packaging python lacks tomllib"

for path in "$BASE_IMG" "$BASE_MANIFEST" "$BASE_LOG" "$FINAL_IMG" "$FINAL_MANIFEST" "$FINAL_LOG" "$VERIFY_JSON"; do
    [ ! -e "$path" ] || die "refusing to overwrite existing output: $path"
done
for file in debug-hil-build.sh elish_watchdog.py update-appsync-stamp.py elish_disk.py elish_status_gate.py elish-appsync.patch \
            fence-tri-state.patch early-watchdog.patch pack-appsync.py runtime.tar.gz build-report.json; do
    [ -f "$INPUT/$file" ] || die "missing staged input: $INPUT/$file"
done

say "build the AppSync-capable kernel and base HIL image"
UNIXNU_FENCE_PATCH=$INPUT/fence-tri-state.patch \
UNIXNU_EARLY_WATCHDOG_PATCH=$INPUT/early-watchdog.patch \
UNIXNU_APPSYNC_PATCH=$INPUT/elish-appsync.patch \
    bash "$INPUT/debug-hil-build.sh" "$BASE_TAG" "$JOBS"
[ -s "$BASE_IMG" ] && [ -s "$BASE_MANIFEST" ] && [ -s "$BASE_LOG" ] || die "base build produced no complete artifact set"
for marker in '[appsync-runtime]' '[appsync-trust]'; do
    grep -aqF -- "$marker" "$KERNEL" || die "built kernel is missing $marker"
done

cp "$BASE_LOG" "$FINAL_LOG"
say "merge the AppSync addon, engineering trust module and boot argument"
"$PYTHON" -B "$INPUT/pack-appsync.py" \
    --base-image "$BASE_IMG" --base-manifest "$BASE_MANIFEST" \
    --runtime-tar "$INPUT/runtime.tar.gz" --runtime-report "$INPUT/build-report.json" \
    --output "$FINAL_IMG" --manifest "$FINAL_MANIFEST" --log "$FINAL_LOG" 2>&1 | tee -a "$FINAL_LOG"

say "verify the final image independently"
"$PYTHON" -B "$INPUT/pack-appsync.py" \
    --verify-image "$FINAL_IMG" --manifest "$FINAL_MANIFEST" \
    --runtime-report "$INPUT/build-report.json" > "$VERIFY_JSON"
cat "$VERIFY_JSON" >> "$FINAL_LOG"
"$PYTHON" -B - "$FINAL_IMG" "$FINAL_MANIFEST" <<'PY'
import hashlib, json, pathlib, sys
image, manifest_path = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
manifest = json.loads(manifest_path.read_text())
with image.open('rb') as stream:
    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
assert digest == manifest['image_sha256'], 'final image digest differs from manifest'
assert image.stat().st_size == manifest['image_bytes'] <= 204472320, 'final image size is invalid'
assert 'appsync=1' in manifest['args'] and 'gpu-addon=1' in manifest['args'], 'required boot args are missing'
assert manifest['appsync']['trust_cdhashes'], 'trust cache has no AppSync entries'
assert len(manifest['appsync']['trust_module_sha256']) == 64, 'trust module digest is missing'
assert manifest['appsync']['verification']['image_sha256'] == digest, 'payload readback differs from the final image'
print('  final image sha256=' + digest + ' bytes=' + str(manifest['image_bytes']))
PY

if [ "${APPSYNC_KEEP_BASE:-0}" != 1 ]; then
    rm -f -- "$BASE_IMG"
fi

say "done"
printf 'IMAGE %s\nSHA256 %s\nMANIFEST %s\nLOG %s\nVERIFY %s\n' \
    "$FINAL_IMG" "$(sha256sum < "$FINAL_IMG" | awk '{print $1}')" "$FINAL_MANIFEST" "$FINAL_LOG" "$VERIFY_JSON"
