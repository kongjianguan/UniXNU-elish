#!/usr/bin/env bash
set -euo pipefail

if (( $# )); then
    [[ $# == 1 ]] || exit 2
    reference=$(cd "$1" && pwd -P)
    [[ $(git hash-object "$reference/fairplay.cpp") == 0b37272e81c0f3d8a760aca2cf8d1b5ee377a142 ]]
    [[ $(git hash-object "$reference/fairplay.h") == 7d9ed7a1e355e9a8d183d1d41cd397c82ec0d346 ]]
fi
cd "$(dirname -- "$0")/../../.."
mkdir -p .local
work=$(mktemp -d "$PWD/.local/fairplay-test.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
export TMPDIR=$work
flags=(-std=c++17 -O1 -fsanitize=address,undefined -fno-sanitize-recover=all)
driver=drivers/ElishFairPlay
clang++ "${flags[@]}" -Wall -Wextra -Werror "$driver"/{ElishFairPlayProtocol.cpp,tests/host.cpp} -o "$work/host"
"$work/host"
if (( $# )); then
    clang++ "${flags[@]}" -DIDROID_FAIRPLAY_HOST_TEST -I"$reference" "$reference/fairplay.cpp" \
        "$driver"/{ElishFairPlayProtocol.cpp,tests/compare.cpp} -o "$work/compare"
    "$work/compare"
fi
