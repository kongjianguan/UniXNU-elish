set -euo pipefail

# Fast path for the per-experiment turnip/Mesa build.
#  - jobs default to all cores (override with NINJA_JOBS=6 for the old behaviour)
#  - ccache is used automatically when installed (disable with NO_CCACHE=1)
#  - meson only re-configures when the configuration actually changed
# Each of these only changes *how* the same compiler/linker invocation runs, so the
# produced dylib stays byte-identical (see .local/dag-bangdream/analysis/build-speed.md).

build_root="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(cd "$build_root/../../.." && pwd)"
sdk_dir="$repo_root/.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk"
source_dir="$build_root/mesa-source"
build_dir="$build_root/ios-build"
export TMPDIR="$build_root/tmp"
export PATH="$build_root/venv/bin:/opt/homebrew/opt/bison/bin:$PATH"

jobs="${NINJA_JOBS:-$(sysctl -n hw.ncpu)}"

clang_path=$(xcrun --sdk "$sdk_dir" --find clang)
clangxx_path=$(xcrun --sdk "$sdk_dir" --find clang++)
ar_path=$(xcrun --sdk "$sdk_dir" --find ar)
strip_path=$(xcrun --sdk "$sdk_dir" --find strip)
sdk_path=$(xcrun --sdk "$sdk_dir" --show-sdk-path)
flags="['-target', 'arm64-apple-ios17.0', '-isysroot', '$sdk_path', '-fstack-protector-strong']"

cc_path="$clang_path"
cxx_path="$clangxx_path"
if [ "${NO_CCACHE:-0}" != 1 ] && command -v ccache >/dev/null 2>&1; then
  shim_dir="$build_root/.ccache-shims"
  mkdir -p "$shim_dir"
  printf '#!/bin/sh\nexec ccache %s "$@"\n' "$clang_path" > "$shim_dir/clang"
  printf '#!/bin/sh\nexec ccache %s "$@"\n' "$clangxx_path" > "$shim_dir/clang++"
  chmod +x "$shim_dir/clang" "$shim_dir/clang++"
  export CCACHE_DIR="${CCACHE_DIR:-$build_root/.ccache}"
  export CCACHE_MAXSIZE="${CCACHE_MAXSIZE:-8G}"
  ccache --set-config=max_size="$CCACHE_MAXSIZE" >/dev/null 2>&1 || true
  cc_path="$shim_dir/clang"
  cxx_path="$shim_dir/clang++"
fi

cat > "$build_root/ios.cross" <<EOF
[binaries]
c = '$cc_path'
cpp = '$cxx_path'
objc = '$cc_path'
ar = '$ar_path'
strip = '$strip_path'
pkg-config = '/usr/bin/false'

[host_machine]
system = 'darwin'
cpu_family = 'aarch64'
cpu = 'arm64'
endian = 'little'

[properties]
needs_exe_wrapper = true

[built-in options]
c_args = $flags
cpp_args = $flags
objc_args = $flags
c_link_args = $flags
cpp_link_args = $flags
objc_link_args = $flags
EOF

source_id=$(shasum -a 256 "$build_root/source-sha256.txt" | cut -d ' ' -f 1)
setup_options=(
  --wrap-mode=nodownload --cross-file "$build_root/ios.cross"
  -Dgallium-drivers= -Dvulkan-drivers=freedreno -Dfreedreno-kmds=darwin
  -Dtu-darwin-abi-dir="$build_root/abi" -Dplatforms=macos -Dglx=disabled -Degl=disabled
  -Dgbm=disabled -Dopengl=false -Dgles1=disabled -Dgles2=disabled -Dllvm=disabled
  -Dshared-glapi=disabled -Dxmlconfig=disabled -Dshader-cache=enabled -Dtools=
  -Dbuild-tests=false -Dvideo-codecs= -Dvulkan-layers= -Dlibunwind=disabled
  -Dlmsensors=disabled -Dvalgrind=disabled -Dexpat=disabled -Dzstd=disabled
  -Dbuildtype=release -Db_ndebug=true -Dtu-builtin-source-id="$source_id"
  -Dtu-builtin-pack-header= -Dtu-build-id="${source_id:0:40}"
)

# Re-configure only when the source id, the cross file or the option list changed.
# meson installs its own regeneration rule, so edits to meson.build rebuild build.ninja
# through ninja without paying for an explicit `meson setup --reconfigure`.
fingerprint=$(printf '%s\n' "${setup_options[@]}" \
  "$(shasum -a 256 "$build_root/ios.cross" | cut -d ' ' -f 1)" | shasum -a 256 | cut -d ' ' -f 1)
stamp="$build_dir/.build-ios.fingerprint"
if [ ! -f "$build_dir/build.ninja" ] || [ "$(cat "$stamp" 2>/dev/null || true)" != "$fingerprint" ]; then
  if [ -f "$build_dir/build.ninja" ]; then
    meson setup --reconfigure "$build_dir" "$source_dir" "${setup_options[@]}"
  else
    meson setup "$build_dir" "$source_dir" "${setup_options[@]}"
  fi
  printf '%s\n' "$fingerprint" > "$stamp"
fi

ninja -C "$build_dir" -j"$jobs" src/freedreno/vulkan/libvulkan_freedreno.dylib
library="$build_dir/src/freedreno/vulkan/libvulkan_freedreno.dylib"
nm -gU "$library" | grep -E ' T (_vk_icdGetInstanceProcAddr|_tu_darwin_note)$'
dwarfdump --uuid "$library"
shasum -a 256 "$library"
