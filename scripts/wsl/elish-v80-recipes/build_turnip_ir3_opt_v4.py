#!/usr/bin/env python3
"""Build turnip-ir3opt-03/libvulkan_freedreno.dylib:
  Clean 49-patch mesa-85fda3 + turnip-a650-waves-earlypre.patch (v3):
    1. ir3.c: require >=4 waves (regs_count*2 <= reg_size_vec4/2) for double_threadsize
    2. ir3_nir.c: disallow nir_instr_type_tex inside speculated early preamble
    3. ir3_legalize.c: allow early_preamble on 1x non-MSAA FS AND VS even with IR3_DBG_NOEARLYPREAMBLE
    4. ir3_nir_opt_preamble.c: avoid hoisting nir_instr_type_tex and non-speculatable
       intrinsics on 1x non-MSAA FS AND VS so heavy shaders unlock early_preamble=1!
    5. Compile Turnip with -march=armv8.2-a+lse+rcpc+dotprod -mtune=cortex-a77 (SM8250 Kryo 585).
"""
import difflib
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys

REPO = pathlib.Path(os.environ.get('UNIXNU_ELISH_REPO', str(pathlib.Path(__file__).resolve().parents[3])))
TB = REPO / '.local/dag-bangdream/turnip-build'
BRIDGE = REPO / 'drivers/AdrenoMetal/bridge'
SDK = REPO / '.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk'
PY_TOOLS = REPO / '.local/win-draw-work/fp16-01/tools/python'

sys.path.insert(0, str(BRIDGE))
import door_profile
import turnip as turnip_mod

WORK = pathlib.Path('/tmp/elish-turnip-ir3-opt-v4')
SRC = WORK / 'mesa-source'
BUILD = WORK / 'ios-build'
GLSLANG = WORK / 'glslang/root/usr/bin'
OUT_DIR = REPO / '.local/win-draw-work/turnip-ir3opt-03'


def ensure_glslang():
    if shutil.which('glslangValidator'):
        return None
    if (GLSLANG / 'glslangValidator').is_file():
        return str(GLSLANG)
    gd = WORK / 'glslang'
    gd.mkdir(parents=True, exist_ok=True)
    subprocess.run(['apt-get', 'download', 'glslang-tools'], cwd=str(gd), check=True)
    deb = next(gd.glob('glslang-tools_*.deb'))
    subprocess.run(['dpkg-deb', '-x', str(deb), str(gd / 'root')], check=True)
    assert (GLSLANG / 'glslangValidator').is_file()
    return str(GLSLANG)


def prepare_mesa_source():
    if SRC.exists():
        shutil.rmtree(SRC)
    SRC.mkdir(parents=True)
    subprocess.run(['tar', '-xf', str(TB / 'mesa-85fda3.tar.gz'), '--strip-components=1', '-C', str(SRC)], check=True)
    base_patches, _ = turnip_mod.inputs()
    additions, _ = door_profile.configure('cpuv3')
    extra_patches, _ = door_profile.aspect_inputs(additions)
    all_patches = [*base_patches, *extra_patches]
    print(f'APPLYING {len(all_patches)} baseline Turnip patches...', flush=True)
    for p in all_patches:
        subprocess.run(['patch', '-p1', '-d', str(SRC), '-i', str(p)], check=True, stdout=subprocess.DEVNULL)
    print('BASELINE_PATCHES_OK', flush=True)


def apply_ir3opt_v3():
    edits = {}

    def patch_file(rel: str, old: str, new: str):
        p = SRC / rel
        orig = p.read_text()
        assert orig.count(old) == 1, f'Anchor mismatch ({orig.count(old)}) in {rel}'
        cur = orig.replace(old, new, 1)
        p.write_text(cur)
        edits[rel] = (orig, cur)

    # 1. ir3.c
    patch_file(
        'src/freedreno/ir3/ir3.c',
        """      if (!v->ir || uses_significant_16bit_alu(v)) {
         /* Check that doubling the threadsize wouldn't exceed the regfile size */
         return regs_count * 2 <= compiler->reg_size_vec4;
      } else {""",
        """      if (!v->ir || uses_significant_16bit_alu(v)) {
         /* Require at least 4 waves (2*wave_granularity) when doubling threadsize
          * on A650 (reg_size_vec4=64): dropping to 2 waves on 17..32-reg shaders
          * halves latency hiding and slows FP32 ALU by 2x (e.g. Genshin P12).
          */
         return regs_count * 2 <= compiler->reg_size_vec4 / 2;
      } else {""",
    )

    # 2. ir3_nir.c
    patch_file(
        'src/freedreno/ir3/ir3_nir.c',
        """   nir_foreach_block (block, entrypoint) {
      nir_foreach_instr (instr, block) {
         if (instr->type != nir_instr_type_intrinsic)
            continue;""",
        """   nir_foreach_block (block, entrypoint) {
      nir_foreach_instr (instr, block) {
         if (in_preamble && instr->type == nir_instr_type_tex)
            return false;

         if (instr->type != nir_instr_type_intrinsic)
            continue;""",
    )

    # 3. ir3_legalize.c (1x non-MSAA FS + VS early_preamble)
    patch_file(
        'src/freedreno/ir3/ir3_legalize.c',
        """   so->early_preamble = can_speculate_preamble && has_preamble && !gpr_in_preamble &&
      !pred_in_preamble && !relative_in_preamble &&
      ir->compiler->info->props.has_early_preamble &&
      !(ir3_shader_debug & IR3_DBG_NOEARLYPREAMBLE);""",
        """   bool allow_early_preamble = !(ir3_shader_debug & IR3_DBG_NOEARLYPREAMBLE) ||
      (((so->type == MESA_SHADER_FRAGMENT && !so->key.msaa && !so->key.has_per_samp &&
         !so->sample_shading) ||
        so->type == MESA_SHADER_VERTEX) &&
       !(ir3_shader_debug & IR3_DBG_NOPREAMBLE));
   so->early_preamble = can_speculate_preamble && has_preamble && !gpr_in_preamble &&
      !pred_in_preamble && !relative_in_preamble &&
      ir->compiler->info->props.has_early_preamble &&
      allow_early_preamble;""",
    )

    # 4. ir3_nir_opt_preamble.c: avoid hoisting tex or non-speculatable intrinsics on 1x non-MSAA FS & VS
    patch_file(
        'src/freedreno/ir3/ir3_nir_opt_preamble.c',
        """static bool
avoid_instr(const nir_instr *instr, const void *data)
{
   if (instr->type != nir_instr_type_intrinsic)
      return false;

   nir_intrinsic_instr *intrin = nir_instr_as_intrinsic(instr);
   
   return intrin->intrinsic == nir_intrinsic_bindless_resource_ir3;
}""",
        """static bool
avoid_instr(const nir_instr *instr, const void *data)
{
   const struct ir3_shader_variant *v = data;
   bool want_early = v && v->compiler->info->props.has_early_preamble &&
      ((v->type == MESA_SHADER_FRAGMENT && !v->key.msaa && !v->key.has_per_samp && !v->sample_shading) ||
       v->type == MESA_SHADER_VERTEX);

   if (want_early && instr->type == nir_instr_type_tex)
      return true;

   if (instr->type != nir_instr_type_intrinsic)
      return false;

   nir_intrinsic_instr *intrin = nir_instr_as_intrinsic(instr);
   if (want_early &&
       intrin->intrinsic != nir_intrinsic_copy_push_const_to_uniform_ir3 &&
       intrin->intrinsic != nir_intrinsic_elect_any_ir3 &&
       nir_intrinsic_has_access(intrin) &&
       !(nir_intrinsic_access(intrin) & ACCESS_CAN_SPECULATE))
      return true;

   return intrin->intrinsic == nir_intrinsic_bindless_resource_ir3;
}""",
    )

    chunks = []
    for rel, (orig, cur) in edits.items():
        chunks.append(''.join(difflib.unified_diff(
            orig.splitlines(keepends=True),
            cur.splitlines(keepends=True),
            fromfile='a/' + rel,
            tofile='b/' + rel,
        )))
    patch_out = BRIDGE / 'turnip-a650-waves-earlypre.patch'
    patch_out.write_text(''.join(chunks))
    print(f'WROTE_PATCH={patch_out} ({patch_out.stat().st_size} bytes)', flush=True)


def write_cross_file():
    shims = WORK / 'shims'
    shims.mkdir(parents=True, exist_ok=True)
    lld_dir = shims / 'ldbin'
    lld_dir.mkdir(parents=True, exist_ok=True)
    for nm in ('ld64.lld', 'ld'):
        lnk = lld_dir / nm
        if not lnk.exists():
            lnk.symlink_to('/usr/bin/ld64.lld-20')

    for name, real in [('clang', '/usr/bin/clang-20'), ('clang++', '/usr/bin/clang++-20')]:
        s = shims / name
        s.write_text(f'#!/bin/sh\nexport PATH="{lld_dir}:$PATH"\nexec {real} "$@"\n')
        s.chmod(0o755)

    flags = [
        '-target', 'arm64-apple-ios17.0',
        '-isysroot', str(SDK),
        '-march=armv8.2-a+lse+rcpc+dotprod',
        '-mtune=cortex-a77',
        '-fstack-protector-strong',
        '-Wno-unused-command-line-argument',
    ]
    link_flags = [
        '-target', 'arm64-apple-ios17.0',
        '-isysroot', str(SDK),
        '-fuse-ld=lld',
        f'-B{lld_dir}',
        '-fstack-protector-strong',
        '-Wno-unused-command-line-argument',
    ]
    cross = WORK / 'ios.cross'
    cross.write_text(f"""[binaries]
c = '{shims / "clang"}'
cpp = '{shims / "clang++"}'
objc = '{shims / "clang"}'
ar = '/usr/bin/llvm-ar-20'
strip = '/usr/bin/llvm-strip-20'
pkg-config = '/usr/bin/false'

[host_machine]
system = 'darwin'
cpu_family = 'aarch64'
cpu = 'arm64'
endian = 'little'

[properties]
needs_exe_wrapper = true

[built-in options]
c_args = {flags!r}
cpp_args = {flags!r}
objc_args = {flags!r}
c_link_args = {link_flags!r}
cpp_link_args = {link_flags!r}
objc_link_args = {link_flags!r}
""")
    return cross


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    glslang_bin = ensure_glslang()
    prepare_mesa_source()
    apply_ir3opt_v3()
    cross = write_cross_file()
    source_id = hashlib.sha256(b'elish-turnip-ir3opt-v3-waves4-fsvs-earlypre-a82lse').hexdigest()
    env = os.environ.copy()
    if glslang_bin:
        env['PATH'] = f'{glslang_bin}:{env.get("PATH", "")}'
    env['PYTHONPATH'] = str(PY_TOOLS) + (':' + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    meson_cmd = [sys.executable, '-m', 'mesonbuild.mesonmain']

    setup_opts = [
        '--wrap-mode=nodownload',
        '--cross-file', str(cross),
        '-Dgallium-drivers=',
        '-Dvulkan-drivers=freedreno',
        '-Dfreedreno-kmds=darwin',
        f'-Dtu-darwin-abi-dir={TB / "abi"}',
        '-Dplatforms=macos',
        '-Dglx=disabled', '-Degl=disabled', '-Dgbm=disabled',
        '-Dopengl=false', '-Dgles1=disabled', '-Dgles2=disabled',
        '-Dllvm=disabled', '-Dshared-glapi=disabled', '-Dxmlconfig=disabled',
        '-Dshader-cache=enabled', '-Dtools=', '-Dbuild-tests=false',
        '-Dvideo-codecs=', '-Dvulkan-layers=', '-Dlibunwind=disabled',
        '-Dlmsensors=disabled', '-Dvalgrind=disabled', '-Dexpat=disabled',
        '-Dzstd=disabled', '-Dbuildtype=release', '-Db_ndebug=true',
        f'-Dtu-builtin-source-id={source_id}',
        '-Dtu-builtin-pack-header=',
        f'-Dtu-build-id={source_id[:40]}',
    ]

    subprocess.run(meson_cmd + ['setup', str(BUILD), str(SRC)] + setup_opts, env=env, check=True)
    jobs = str(os.cpu_count() or 8)
    subprocess.run(['ninja', '-C', str(BUILD), f'-j{jobs}', 'src/freedreno/vulkan/libvulkan_freedreno.dylib'], env=env, check=True)

    lib = BUILD / 'src/freedreno/vulkan/libvulkan_freedreno.dylib'
    nm_out = subprocess.check_output(['/usr/bin/llvm-nm-20', '-gU', str(lib)], text=True)
    for sym in ['_vk_icdGetInstanceProcAddr', '_tu_darwin_note', '_tu_darwin_copy_aspect', '_tu_darwin_push_stats']:
        if f' T {sym}\n' not in nm_out:
            raise RuntimeError(f'Missing symbol {sym}')
    uuid_out = subprocess.check_output(['/usr/bin/llvm-dwarfdump-20', '--uuid', str(lib)], text=True).strip()
    sha = hashlib.sha256(lib.read_bytes()).hexdigest()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(lib, OUT_DIR / 'libvulkan_freedreno.dylib')
    print(f'TURNIP_IR3OPT_V3_OK size={lib.stat().st_size} sha256={sha}', flush=True)
    print(f'TURNIP_UUID {uuid_out}', flush=True)
    shutil.rmtree(WORK, ignore_errors=True)
    print('CLEANED_WORK_OK', flush=True)


if __name__ == '__main__':
    main()
