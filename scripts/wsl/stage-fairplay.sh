#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
module=${1:?input directory}/ElishFairPlay
mkdir "$module"
cp "$root"/drivers/ElishFairPlay/{ElishFairPlay.cpp,ElishFairPlayProtocol.cpp,ElishFairPlayProtocol.h} \
    "$root/scripts/wsl/patches/elish-fairplay.patch" "$module/"
(cd "$module" && shasum -a 256 -- *.cpp *.h *.patch >inputs.sha256)
client=$1/FairPlayClient
mkdir "$client"
cp "$root"/scripts/wsl/{fairplay-client.py,pack-appsync.py} "$client/"
TMPDIR="$client" python3 -B "$root/scripts/wsl/fairplay-client.py" stage "$client"
(cd "$client" && shasum -a 256 -- *.py adrenoprobed build.json >inputs.sha256)
