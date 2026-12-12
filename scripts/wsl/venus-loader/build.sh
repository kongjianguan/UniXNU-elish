#!/usr/bin/env bash
set -euo pipefail

root=$1
device=$2
output=$3
jobs=$4
src=$(cd -- "$(dirname -- "$0")" && pwd -P)
mu=$root/UniXNU/out/feeds/mu_basecore-89034cbb
core=$device/build/uniXNU-core
export WORKSPACE=$output CONF_PATH=$output/Conf EDK_TOOLS_PATH=$output/BaseTools
export PACKAGES_PATH=$output:$mu PYTHON_COMMAND=python3 CLANG_BIN=/usr/lib/llvm-20/bin/
export PATH="$EDK_TOOLS_PATH/BinWrappers/PosixLike:$EDK_TOOLS_PATH/Source/C/bin:$PATH"
export SOURCE_DATE_EPOCH=1795996800 PYTHONDONTWRITEBYTECODE=1
mkdir -p "$CONF_PATH" "$output/DarwinBootPkg" "$output/UniXNUPkg"
cd "$output"
if [ ! -x BaseTools/Source/C/bin/GenFw ]; then
    cp -R "$mu/BaseTools" .
    ln -sfn "$mu/MdePkg" MdePkg
    make -C BaseTools/Source/C -j "$jobs" > basetools.log
fi
for name in target tools_def build_rule; do
    cp "BaseTools/Conf/$name.template" "Conf/$name.txt"
done
cp -R "$core/package/UniXNUPkg/." UniXNUPkg/
cp -R "$core/drivers/DarwinBoot/DarwinBootPkg/." DarwinBootPkg/
cp -R "$src/UniXNUPkg/." UniXNUPkg/
cp -R "$src/DarwinBootPkg/." DarwinBootPkg/
(
    cd DarwinBootPkg/Driver
    git apply --whitespace=nowarn "$src/hil.patch"
    git apply --whitespace=nowarn "$device/patches/firmware/elish-venus-reservation.patch"
    sha256sum -c <<'SHA'
fd205aa48338510dff951eea8ab1d0b4353b94100fc7b43a4075966cd416c4c2  DarwinBoot.c
59b8dcac7aa0dce925b7d5b41869abf1ec272b2ebf7f6fd3383364fbcfa6c0a9  ElishHilWatchdog.h
94decbe12d378c41f2861f10dec9533cb080421286bb522d52b66a091639fb8b  ElishHilEntry.S
SHA
)
build -p DarwinBootPkg/DarwinBoot.dsc -a AARCH64 -b DEBUG -t CLANGPDB -n "$jobs" -q
efi=build/DarwinBoot/DEBUG_CLANGPDB/AARCH64/DarwinBoot.efi
for marker in 'elish-hil watchdog readback failed' 'elish-hil stage=handoff' 'elish-venus-carveout'; do
    grep -aqF "$marker" "$efi"
done
cp "$efi" DarwinBoot.efi
sha256sum DarwinBoot.efi
