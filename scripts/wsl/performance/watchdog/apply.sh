#!/usr/bin/env bash
set -euo pipefail

root=${1:?usage: apply.sh <device-source-root>}
script_dir=$(cd -- "$(dirname -- "$0")" && pwd -P)
target=$root/drivers/ElishUfs/ElishUfs.cpp

if [[ ! -f $target || -L $target ]]; then
    printf 'missing regular file %s\n' "$target" >&2
    exit 1
fi

if grep -Fq watchdogKernelEvidenceLine "$target"; then
    printf 'already applied %s\n' "$target"
    exit 0
fi

patch -p1 -d "$root" --batch --forward --fuzz=0 < "$script_dir/elish-watchdog-klog.patch"

count=$(grep -Fc watchdogKernelEvidenceLine "$target")
if [[ $count -ne 5 ]]; then
    printf 'unexpected watchdogKernelEvidenceLine count %s in %s\n' "$count" "$target" >&2
    exit 1
fi
printf 'applied %s\n' "$target"
