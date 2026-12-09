set -euo pipefail

project=/home/misaka/workspace/unixnu-elish-build
work="$project/build/sprint-hil-45-metrics"
baseline="$project/build/sprint-hil-26-gfx-wifi"
device="$project/wt-b2-persist"
core="$project/UniXNU"
checkout="$work/preflight-root/wt-b2-persist"
image_inspector="$checkout/scripts/inspect-release-image.py"
export GIT_OPTIONAL_LOCKS=0 GIT_NO_LAZY_FETCH=1 PYTHONDONTWRITEBYTECODE=1 LC_ALL=C TZ=UTC
export TMPDIR="$work/tmp"
export PATH="$device/build/offline/preflight/tools/usr/bin:/usr/lib/llvm-18/bin:$PATH"
export PYTHONPATH="$device/build/wifi-diagnostics/preflight-inputs/tomli_w-1.2.0-py3-none-any.whl:$baseline/android-tools"
cd "$work"

if [[ ${1:-} != namespace ]]; then
    phase=$1
    shift
    bash "$work/prepare-run44.sh" | tee "$work/evidence/protected-$phase-before.txt"
    status=0
    unshare -Urnm --propagation private bash "$work/run44-wsl.sh" namespace "$phase" "$@" || status=$?
    bash "$work/prepare-run44.sh" | tee "$work/evidence/protected-$phase-after.txt"
    cmp <(head -n 4 "$work/evidence/protected-$phase-before.txt") \
        <(head -n 4 "$work/evidence/protected-$phase-after.txt")
    exit "$status"
fi
shift
phase=$1
shift
for path in "$project" "$device" "$core" "$baseline" /opt/unixnu-linux; do
    mount --bind "$path" "$path"
    mount -o remount,bind,ro "$path"
done
mount --bind "$work" "$work"
mount -o remount,bind,rw "$work"
for path in "$device" "$core" "$baseline"; do
    findmnt -n -o TARGET,VFS-OPTIONS -T "$path"
    test "$(findmnt -n -o VFS-OPTIONS -T "$path" | cut -d, -f1)" = ro
done > "$work/evidence/mounts-$phase.txt"

prepare_preflight() {
    mkdir -p "$work/preflight-root/UniXNU"
    cp "$baseline/preflight-root/wt-b2-persist/scripts/pack-b2-daily-addon.py" "$checkout/scripts/"
    patch --batch --forward --fuzz=0 --output "$image_inspector" \
        "$work/verify-release-invariants.py" "$work/verify-release-invariants-launchd.patch"
    mount --bind "$core" "$work/preflight-root/UniXNU"
    mount -o remount,bind,ro "$work/preflight-root/UniXNU"
}

case "$phase" in
    kernel) python3.12 -B -u build-run44-kernel.py "$@" ;;
    daemon) bash build-run45-daemon.sh ;;
    fingerprint-review) python3.12 -B -u review-run45-fingerprints.py ;;
    graphics) bash build-run44-graphics.sh "$@" ;;
    fingerprints|pack)
        prepare_preflight
        python3.12 -B -u pack-run44.py "$phase"
        ;;
    stage1)
        test "$#" -eq 1
        invariants_script=$(realpath -e -- "$1")
        prepare_preflight
        mount --bind "$work/images" "$work/images"
        mount -o remount,bind,ro "$work/images"
        img="$work/images/elish-v2-b2-persist-v4-sprint-hil-45-metrics-debug-hil.img"
        base_img="$baseline/images/elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img"
        rcpt="$work/images/build-receipt-debug-hil.json"
        out="$work/preflight-debug-hil"
        mkdir -p "$out"
        python3.12 -B -u "$image_inspector" \
            "$img" --baseline "$base_img" --provenance "$rcpt" \
            --dyld-cache-dir "$baseline/donor" --output "$out" | tee "$work/evidence/stage1-debug-hil.log"
        python3.12 -B -u pack-run44.py verify
        python3.12 -B -u "$invariants_script" \
            --candidate "$img" --baseline "$base_img" --recipe "$work/images/release-recipe.toml" \
            --provenance "$rcpt" --stage1-report "$out/report.json" \
            --patch-root "$out/patch-root" --output "$out"
        ;;
    *) exit 2 ;;
esac
