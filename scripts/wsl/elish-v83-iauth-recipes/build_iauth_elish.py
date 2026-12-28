#!/usr/bin/env python3
"""Cross-compile FULL tiann/iauth v0.6.0 stack (idroid-anisetted, idroid-nacd, idroid-fairplayd,
and combined AuthCompat + TweakInject interpose libelish_appleid.dylib) for UniXNU Elish
iPadOS 17.7.11 (arm64-apple-ios17.0) on WSL using clang-20 + iPhoneOS17.5.sdk.
"""
import concurrent.futures
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

REPO = Path(os.environ.get('UNIXNU_ELISH_REPO', str(Path(__file__).resolve().parents[3])))
SDK = REPO / '.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk'
IAUTH = Path(os.environ.get('IAUTH_SRC_DIR', str(REPO / '.local' / 'tiann-iauth')))
OLD_SRC = REPO / '.local/win-draw-work/appleid-src'
WORK = Path(os.environ.get('IAUTH_WORK_DIR', str(Path.home() / 'iauth-work')))
DEPS = WORK / 'deps'
BUILD = WORK / 'build'
OUT = REPO / '.local/win-draw-work/iauth-01'

for d in (DEPS, BUILD / 'lib', BUILD / 'include/apple_auth', BUILD / 'obj/mbedtls',
          BUILD / 'obj/apple_auth', BUILD / 'obj/ipa_nac', BUILD / 'obj/ipa_fairplay',
          BUILD / 'shims', BUILD / 'src', OUT):
    d.mkdir(parents=True, exist_ok=True)

SHIMS = BUILD / 'shims'
ld64_link = SHIMS / 'ld64.lld'
if ld64_link.exists() or ld64_link.is_symlink():
    ld64_link.unlink()
ld64_link.symlink_to('/usr/bin/ld64.lld-20')

ld_wrap = SHIMS / 'ld'
if ld_wrap.exists() or ld_wrap.is_symlink():
    ld_wrap.unlink()
ld_wrap.write_text('#!/bin/sh\nexec /usr/bin/ld64.lld-20 "$@"\n', encoding='utf-8')
ld_wrap.chmod(0o755)

libtool_link = SHIMS / 'libtool'
if libtool_link.exists() or libtool_link.is_symlink():
    libtool_link.unlink()
libtool_link.symlink_to('/usr/bin/llvm-libtool-darwin-20')

AR = '/usr/bin/llvm-ar-20' if Path('/usr/bin/llvm-ar-20').exists() else '/opt/unixnu-linux/CommandLineTools/usr/bin/ar'
RANLIB = '/usr/bin/llvm-ranlib-20' if Path('/usr/bin/llvm-ranlib-20').exists() else 'ranlib'
CLANG = '/usr/bin/clang-20'
CLANGXX = '/usr/bin/clang++-20'
JOBS = str(os.cpu_count() or 8)
VERSION = (IAUTH / 'DEBIAN/control').read_text(encoding='utf-8')
VER = next((l.split(':', 1)[1].strip() for l in VERSION.splitlines() if l.startswith('Version:')), '0.6.0')
print(f'BUILDING FULL tiann/iauth v{VER} for elish arm64-apple-ios17.0 (AR={AR}, JOBS={JOBS})', flush=True)


def ensure_git(dst: Path, url: str, sha: str, label: str):
    if (dst / '.git').exists():
        cur = subprocess.run(['git', '-C', str(dst), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        if cur == sha:
            print(f'==> {label} cached at {sha[:12]}', flush=True)
            return
    print(f'==> Fetching {label} ({sha[:12]})...', flush=True)
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)
    subprocess.run(['git', '-C', str(dst), 'init', '-q'], check=True)
    subprocess.run(['git', '-C', str(dst), 'remote', 'add', 'origin', url], check=True)
    subprocess.run(['git', '-C', str(dst), 'fetch', '-q', '--depth', '1', 'origin', sha], check=True)
    subprocess.run(['git', '-C', str(dst), 'checkout', '-q', 'FETCH_HEAD'], check=True)


def run_parallel(cmds, label):
    if not cmds:
        return
    print(f'==> {label} ({len(cmds)} files)...', flush=True)
    def one(c):
        r = subprocess.run(c, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode != 0:
            raise RuntimeError(f'FAIL {" ".join(c[:8])}:\n{r.stdout}')
    with concurrent.futures.ThreadPoolExecutor(max_workers=int(JOBS)) as ex:
        futs = [ex.submit(one, c) for c in cmds]
        for f in concurrent.futures.as_completed(futs):
            f.result()


def replace_once(path: Path, old: str, new: str, label: str):
    txt = path.read_text(encoding='utf-8')
    n = txt.count(old)
    assert n == 1, f'Mismatch ({n}) for {label} in {path}'
    path.write_text(txt.replace(old, new, 1), encoding='utf-8')


def rewrite_elish_paths(text: str) -> str:
    text = text.replace('\r\n', '\n')
    text = text.replace('/var/jb/var/db/idroid-auth', '/private/var/hakios_sapd/idroid-auth')
    text = text.replace('/var/jb/tmp/', '/private/var/tmp/')
    text = text.replace('/var/jb/usr/libexec/', '/private/var/ngpu/bin/')
    text = text.replace('mkdir("/var/jb/var", 0755);', 'mkdir("/private/var/hakios_sapd", 0755);')
    text = text.replace('mkdir("/var/jb/var/db", 0755);', 'mkdir("/private/var/hakios_sapd/idroid-auth", 0755);')
    return text


# 0. Fetch pinned third-party repos
ensure_git(DEPS / 'iOSStore', 'https://github.com/WindySha/iOSStore.git', '9883225cbacb7af257477d009eaa2ef1dda2abba', 'iOSStore')
ensure_git(DEPS / 'unicorn-2.1.1', 'https://github.com/unicorn-engine/unicorn.git', 'd568885d64c89db5b9a722f0c1bef05aa92f84ca', 'unicorn-2.1.1')

# 1. Prepare apple-auth with per-DSID patch
AA_DIR = DEPS / 'apple-auth'
if not (AA_DIR / '.git').exists():
    shutil.copytree(OLD_SRC / 'apple-auth', AA_DIR)
subprocess.run(['git', '-C', str(AA_DIR), 'checkout', '-q', '--', '.'], check=True)
patch_dsid = DEPS / 'apple-auth-per-dsid.patch'
patch_dsid.write_text((IAUTH / 'patches/apple-auth-per-dsid.patch').read_text(encoding='utf-8').replace('\r\n', '\n'), encoding='utf-8')
subprocess.run(['git', '-C', str(AA_DIR), 'apply', str(patch_dsid)], check=True)
print('APPLIED apple-auth-per-dsid.patch', flush=True)

(BUILD / 'include/apple_auth/export.h').write_text(
    '#pragma once\n#define APPLE_AUTH_EXPORT\n#define APPLE_AUTH_NO_EXPORT\n'
    '#define APPLE_AUTH_DEPRECATED\n#define APPLE_AUTH_DEPRECATED_EXPORT\n#define APPLE_AUTH_DEPRECATED_NO_EXPORT\n',
    encoding='utf-8',
)

# 2. MbedTLS 3.6.2 (arm64-apple-ios17.0)
MBED_DIR = OLD_SRC / 'mbedtls'
lib_mbed_crypto = BUILD / 'lib/libmbedcrypto.a'
lib_mbed_x509 = BUILD / 'lib/libmbedx509.a'
if not (lib_mbed_crypto.exists() and lib_mbed_x509.exists()):
    crypto_objs, x509_objs, tasks = [], [], []
    for src in sorted((MBED_DIR / 'library').glob('*.c')):
        b = src.stem
        if b.startswith(('ssl_', 'net_sockets', 'mps_')) or b == 'debug':
            continue
        obj = BUILD / f'obj/mbedtls/{b}.o'
        (x509_objs if (b.startswith('x509') or b == 'pkcs7') else crypto_objs).append(obj)
        if not obj.exists():
            tasks.append([
                CLANG, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK),
                '-O2', '-fPIC', f'-I{MBED_DIR / "include"}', f'-I{MBED_DIR / "library"}',
                '-c', str(src), '-o', str(obj),
            ])
    run_parallel(tasks, 'MbedTLS')
    subprocess.run([AR, 'rcs', str(lib_mbed_crypto), *[str(o) for o in crypto_objs]], check=True)
    subprocess.run([AR, 'rcs', str(lib_mbed_x509), *[str(o) for o in x509_objs]], check=True)
    print(f'MBEDTLS_OK crypto={lib_mbed_crypto.stat().st_size} x509={lib_mbed_x509.stat().st_size}', flush=True)

# 3. apple-auth v0.1.3 + per-DSID patch
lib_aa = BUILD / 'lib/libapple_auth.a'
if not lib_aa.exists():
    aa_srcs = [
        'src/adi/android.cpp', 'src/adi/core.cpp', 'src/adi/file_key/mutation.cpp',
        'src/adi/key_derivation.cpp', 'src/adi/mac.cpp', 'src/adi/otp.cpp',
        'src/adi/parameters.cpp', 'src/adi/provisioning.cpp',
        'src/adi/provisioning/mixer.cpp', 'src/adi/provisioning/seed.cpp',
        'src/adi/state.cpp', 'src/crypto/crypto.cpp', 'src/crypto/session_crypto.cpp',
        'src/crypto/srp.cpp', 'src/sap/certificate.cpp', 'src/sap/session.cpp',
        'src/store/core.cpp',
    ]
    aa_objs, tasks = [], []
    for rel in aa_srcs:
        obj = BUILD / f'obj/apple_auth/{rel.replace("/", "_")[:-4]}.o'
        aa_objs.append(obj)
        if not obj.exists():
            tasks.append([
                CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK),
                '-std=c++20', '-O2', '-fPIC', '-DAPPLE_AUTH_STATIC_DEFINE',
                f'-I{BUILD / "include"}', f'-I{AA_DIR / "include"}', f'-I{AA_DIR / "src"}',
                f'-I{MBED_DIR / "include"}', '-c', str(AA_DIR / rel), '-o', str(obj),
            ])
    run_parallel(tasks, 'apple-auth')
    subprocess.run([AR, 'rcs', str(lib_aa), *[str(o) for o in aa_objs]], check=True)
    print(f'APPLE_AUTH_OK {lib_aa.stat().st_size}', flush=True)

# 4. Unicorn 2.1.1 aarch64 (pure arm64 non-PAC strict W^X for iOS 17)
lib_uc = BUILD / 'lib/libunicorn_arm64.a'
if not (lib_uc.exists() and (BUILD / 'include/unicorn/unicorn.h').exists()):
    print('==> Building Unicorn 2.1.1 aarch64 (arm64 iOS W^X)...', flush=True)
    uc_work = BUILD / 'unicorn-work'
    if uc_work.exists():
        shutil.rmtree(uc_work)
    uc_src = uc_work / 'src'
    uc_bld = uc_work / 'bld'
    shutil.copytree(DEPS / 'unicorn-2.1.1', uc_src, ignore=shutil.ignore_patterns('.git'))

    replace_once(
        uc_src / 'qemu/include/qemu/osdep.h',
        '#if defined(__APPLE__) && defined(HAVE_PTHREAD_JIT_PROTECT) && (defined(__arm__) || defined(__aarch64__))\n'
        '#define USE_MAP_JIT\n'
        '#endif',
        '#if 0 /* iOS arm64 strict W^X */\n'
        '#define USE_MAP_JIT\n'
        '#endif',
        'osdep.h USE_MAP_JIT',
    )
    ta = uc_src / 'qemu/accel/tcg/translate-all.c'
    replace_once(ta, '#define DEFAULT_CODE_GEN_BUFFER_SIZE_1 (1 * GiB)',
                 '#define DEFAULT_CODE_GEN_BUFFER_SIZE_1 (32 * MiB)', 'code_gen_buf_size')
    replace_once(ta,
                 '    int prot = PROT_WRITE | PROT_READ | PROT_EXEC;\n'
                 '    int flags = MAP_PRIVATE | MAP_ANONYMOUS;',
                 '    int prot = PROT_WRITE | PROT_READ;\n'
                 '    int flags = MAP_PRIVATE | MAP_ANONYMOUS;', 'alloc prot')
    replace_once(ta,
                 '#ifdef HAVE_PTHREAD_JIT_PROTECT\n'
                 '    tb_exec_unlock(cpu->uc);\n'
                 '#endif',
                 '    tb_exec_unlock(cpu->uc);', 'tb_gen_code unlock')
    replace_once(ta,
                 '#if defined(__APPLE__) && defined(HAVE_PTHREAD_JIT_PROTECT) && defined(HAVE_SPRR) && (defined(__arm__) || defined(__aarch64__))\n'
                 'static bool tb_exec_is_locked(struct uc_struct *uc)\n'
                 '{\n'
                 '    return uc->current_executable;\n'
                 '}\n'
                 '\n'
                 'static void tb_exec_change(struct uc_struct *uc, bool executable)\n'
                 '{\n'
                 '    assert(uc->current_executable == thread_executable());\n'
                 '    if (uc->current_executable != executable) {\n'
                 '        jit_write_protect(executable);\n'
                 '        uc->current_executable = executable;\n'
                 '        assert(\n'
                 '            executable == thread_executable()\n'
                 '        );\n'
                 '    }\n'
                 '}\n'
                 '#else /* not needed on non-Darwin platforms */',
                 '#if defined(__APPLE__) && (defined(__arm__) || defined(__aarch64__))\n'
                 'static bool tb_exec_is_locked(struct uc_struct *uc)\n'
                 '{\n'
                 '    return uc->current_executable;\n'
                 '}\n'
                 '\n'
                 'static void tb_exec_change(struct uc_struct *uc, bool executable)\n'
                 '{\n'
                 '    if (!uc || !uc->tcg_ctx || !uc->tcg_ctx->initial_buffer || !uc->tcg_ctx->initial_buffer_size) {\n'
                 '        return;\n'
                 '    }\n'
                 '    if (uc->current_executable != executable) {\n'
                 '        int prot = executable ? (PROT_READ | PROT_EXEC) : (PROT_READ | PROT_WRITE);\n'
                 '        if (mprotect(uc->tcg_ctx->initial_buffer, uc->tcg_ctx->initial_buffer_size, prot) == 0) {\n'
                 '            uc->current_executable = executable;\n'
                 '        }\n'
                 '    }\n'
                 '}\n'
                 '#else /* not needed on non-Darwin platforms */',
                 'tb_exec_change')
    replace_once(
        uc_src / 'qemu/accel/tcg/cpu-exec.c',
        '    /* See if we can patch the calling TB. */\n'
        '    if (last_tb) {\n'
        '        tb_add_jump(last_tb, tb_exit, tb);\n'
        '    }',
        '    /* See if we can patch the calling TB. */\n'
        '    if (last_tb) {\n'
        '        tb_exec_unlock(cpu->uc);\n'
        '        tb_add_jump(last_tb, tb_exit, tb);\n'
        '    }',
        'cpu-exec.c tb_add_jump unlock',
    )

    wrapper = uc_work / 'ios-arm64-clang'
    wrapper.write_text(
        '#!/bin/sh\nset -e\nout=""\nskip=0\nprev=""\n'
        'for a in "$@"; do\n'
        '  if [ "$skip" = 1 ]; then skip=0; continue; fi\n'
        '  if [ "$prev" = "-framework" ]; then\n'
        '    prev=""\n'
        '    if [ "$a" = "IOKit" ]; then continue; fi\n'
        '    out="$out \'-framework\' \'$a\'"\n'
        '    continue\n'
        '  fi\n'
        '  if [ "$a" = "-framework" ]; then prev="-framework"; continue; fi\n'
        '  case "$a" in -m64|-mcx16|-dynamiclib|-Wl,-headerpad_max_install_names) continue;; -arch) skip=1; continue;; esac\n'
        '  esc=$(printf "%s" "$a" | sed "s/\'/\'\\\\\\\\\'\'/g")\n'
        '  out="$out \'$esc\'"\n'
        'done\n'
        f'eval "exec {CLANG} -target arm64-apple-ios17.0 -isysroot {SDK} -B{SHIMS} -fuse-ld=lld -Wno-unused-command-line-argument $out"\n',
        encoding='utf-8',
    )
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    gen = ['-G', 'Ninja'] if shutil.which('ninja') else []
    env_uc = os.environ.copy()
    env_uc['PATH'] = f'{SHIMS}:' + env_uc.get('PATH', '')
    subprocess.run([
        'cmake', '-S', str(uc_src), '-B', str(uc_bld), *gen,
        '-DCMAKE_BUILD_TYPE=Release',
        '-DCMAKE_SYSTEM_NAME=Darwin',
        '-DCMAKE_SYSTEM_PROCESSOR=arm64',
        f'-DCMAKE_C_COMPILER={wrapper}',
        '-DCMAKE_C_COMPILER_WORKS=1',
        f'-DCMAKE_AR={AR}',
        f'-DCMAKE_RANLIB={RANLIB}',
        '-Dlib_tool=/usr/bin/llvm-libtool-darwin-20',
        '-DBUILD_SHARED_LIBS=OFF',
        '-DUNICORN_BUILD_TESTS=OFF',
        '-DUNICORN_INSTALL=OFF',
        '-DUNICORN_ARCH=aarch64',
    ], env=env_uc, check=True)

    cfg_h = uc_bld / 'config-host.h'
    cfg_txt = cfg_h.read_text(encoding='utf-8')
    if 'HOST_AARCH64' not in cfg_txt:
        cfg_h.write_text(cfg_txt + '\n#define HOST_AARCH64 1\n', encoding='utf-8')

    subprocess.run(['cmake', '--build', str(uc_bld), '--parallel', JOBS], env=env_uc, check=True)

    archives = [
        uc_bld / 'libunicorn-static.a',
        uc_bld / 'libunicorn-common.a',
        uc_bld / 'libaarch64-softmmu.a',
    ]
    mri = f'CREATE {lib_uc}\n' + ''.join(f'ADDLIB {a}\n' for a in archives) + 'SAVE\nEND\n'
    subprocess.run([AR, '-M'], input=mri, text=True, check=True)
    inc_dst = BUILD / 'include/unicorn'
    if inc_dst.exists():
        shutil.rmtree(inc_dst)
    shutil.copytree(uc_src / 'include/unicorn', inc_dst)
    shutil.rmtree(uc_work)
    print(f'UNICORN_OK {lib_uc.stat().st_size} bytes', flush=True)

# 5. iOSStore NAC subset (38 files, arm64-apple-ios17.0)
ipa_cpp = DEPS / 'iOSStore/app/src/main/cpp'
lib_ipa_nac = BUILD / 'lib/libipa_nac_ios.a'
if not lib_ipa_nac.exists():
    ipa_srcs = [
        'core/bytes.cpp', 'core/compress.cpp', 'core/crypto.cpp', 'core/crypto_aes.cpp',
        'core/crypto_p256.cpp', 'core/crypto_rsa.cpp', 'core/der.cpp', 'core/error.cpp',
        'core/fmt.cpp', 'core/fs.cpp', 'core/http.cpp', 'core/io.cpp', 'core/json.cpp',
        'core/log.cpp', 'core/operation.cpp', 'core/strings.cpp', 'core/timeutil.cpp',
        'core/url.cpp', 'core/zip.cpp', 'emu/unicorn_engine.cpp',
        'assets/apfs.cpp', 'assets/decmpfs.cpp', 'assets/dyld_cache.cpp', 'assets/dyld_export.cpp',
        'assets/lzbitmap.cpp', 'assets/lzfse.cpp', 'assets/sap_aea.cpp', 'assets/sap_archive.cpp',
        'assets/sap_remote.cpp', 'assets/sap_system_os.cpp',
        'sap/arm64_compat.cpp', 'sap/machfixups.cpp', 'sap/machimage.cpp', 'sap/sap_images.cpp',
        'sap/sap_machine.cpp', 'sap/sap_prelinked.cpp', 'sap/sap_shims.cpp', 'sap/sap_util.cpp',
    ]
    objs, tasks = [], []
    for rel in ipa_srcs:
        obj = BUILD / f'obj/ipa_nac/{rel.replace("/", "_")[:-4]}.o'
        objs.append(obj)
        if not obj.exists():
            tasks.append([
                CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK),
                '-std=c++20', '-O2', '-fPIC', '-Wno-unused-parameter', '-Wno-missing-field-initializers',
                f'-I{ipa_cpp}', '-isystem', str(BUILD / 'include'),
                '-c', str(ipa_cpp / rel), '-o', str(obj),
            ])
    run_parallel(tasks, 'iOSStore NAC')
    subprocess.run([AR, 'rcs', str(lib_ipa_nac), *[str(o) for o in objs]], check=True)
    print(f'IPA_NAC_OK {lib_ipa_nac.stat().st_size} bytes', flush=True)

# 6. iOSStore FairPlay offline-decrypt subset (fairplay/*.cpp + core/plist.cpp)
plist_cpp = ipa_cpp / 'core/plist.cpp'
plist_txt = plist_cpp.read_text(encoding='utf-8')
old_fc = '    auto result = std::from_chars(s.data(), s.data() + s.size(), value, std::chars_format::general);'
if old_fc in plist_txt:
    new_fc = (
        '    std::string tmp_s(s.data(), s.size());\n'
        '    char* endp = nullptr;\n'
        '    errno = 0;\n'
        '    value = std::strtod(tmp_s.c_str(), &endp);\n'
        '    struct { const char* ptr; std::errc ec; } result{\n'
        '        s.data() + (endp ? (endp - tmp_s.c_str()) : 0),\n'
        '        (errno == ERANGE) ? std::errc::result_out_of_range : (endp == tmp_s.c_str() ? std::errc::invalid_argument : std::errc{})\n'
        '    };'
    )
    plist_txt = '#include <cerrno>\n#include <cstdlib>\n' + plist_txt.replace(old_fc, new_fc, 1)
    plist_cpp.write_text(plist_txt, encoding='utf-8')
    print('PATCHED core/plist.cpp float strtod for iOS 17.5 SDK', flush=True)

lib_ipa_fp = BUILD / 'lib/libipa_fairplay_ios.a'
if not lib_ipa_fp.exists():
    fp_srcs = sorted(str(p.relative_to(ipa_cpp)) for p in (ipa_cpp / 'fairplay').rglob('*.cpp'))
    fp_srcs.append('core/plist.cpp')
    objs, tasks = [], []
    for rel in fp_srcs:
        obj = BUILD / f'obj/ipa_fairplay/{rel.replace("/", "_")[:-4]}.o'
        objs.append(obj)
        if not obj.exists():
            tasks.append([
                CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK),
                '-std=c++20', '-O2', '-fPIC', '-Wno-unused-parameter', '-Wno-missing-field-initializers',
                f'-I{ipa_cpp}', '-isystem', str(BUILD / 'include'),
                '-c', str(ipa_cpp / rel), '-o', str(obj),
            ])
    run_parallel(tasks, 'iOSStore FairPlay')
    subprocess.run([AR, 'rcs', str(lib_ipa_fp), *[str(o) for o in objs]], check=True)
    print(f'IPA_FAIRPLAY_OK {lib_ipa_fp.stat().st_size} bytes', flush=True)

# 7. Patch & compile idroid-anisetted (:6969)
an_src = rewrite_elish_paths((IAUTH / 'src/idroid_anisetted.mm').read_text(encoding='utf-8'))
an_mm = BUILD / 'src/idroid_anisetted.mm'
an_mm.write_text(an_src, encoding='utf-8')
an_bin = OUT / 'idroid-anisetted'
print('==> LD idroid-anisetted...', flush=True)
subprocess.run([
    CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-std=c++20', '-O2', '-fobjc-arc', '-DAPPLE_AUTH_STATIC_DEFINE',
    f'-DIDROID_PKG_VERSION="{VER}"',
    f'-I{BUILD / "include"}', f'-I{AA_DIR / "include"}',
    '-framework', 'Foundation',
    str(an_mm), str(lib_aa), str(lib_mbed_x509), str(lib_mbed_crypto),
    '-o', str(an_bin),
], check=True)
print(f'IDROID_ANISETTED_OK size={an_bin.stat().st_size} sha256={hashlib.sha256(an_bin.read_bytes()).hexdigest()}', flush=True)

# 8. Patch & compile idroid-nacd (:19836)
nac_src = rewrite_elish_paths((IAUTH / 'src/idroid_nacd.mm').read_text(encoding='utf-8'))
nac_src = nac_src.replace(
    'int main(int argc, char** argv) {',
    'extern "C" int memorystatus_control(uint32_t command, int32_t pid, uint32_t flags, void* buffer, size_t buffersize);\n\nint main(int argc, char** argv) {',
    1,
)
nac_src = nac_src.replace(
    '    log_open();\n    logf("START  idroid-nacd v%s pid=%d state=%s port=%u (Unicorn ARM64)",',
    '    log_open();\n'
    '    {\n'
    '      int mrc = memorystatus_control(6 /* MEMORYSTATUS_CMD_SET_JETSAM_TASK_LIMIT */, getpid(), 512, nullptr, 0);\n'
    '      logf("JETSAM raised task limit to 512MiB rc=%d errno=%d", mrc, errno);\n'
    '    }\n'
    '    logf("START  idroid-nacd v%s pid=%d state=%s port=%u (Unicorn ARM64)",',
    1,
)
nac_src = nac_src.replace(
    'sleep(6);\n            if (!g_stop.load() && g_daemon) {\n              (void)g_daemon->ensure_image_cached();\n            }',
    'static const unsigned kDelays[] = { 18, 15, 25 };\n'
    '            for (unsigned d : kDelays) {\n'
    '              sleep(d);\n'
    '              if (g_stop.load() || !g_daemon) break;\n'
    '              if (g_daemon->ensure_image_cached()) {\n'
    '                Bytes psig;\n'
    '                std::string perr;\n'
    '                static const uint8_t kProbe[] = "prewarm";\n'
    '                bool pok = g_daemon->sign(kProbe, 7, psig, &perr);\n'
    '                logf("PREWARM_SIGN ok=%d sig_bytes=%zu err=%s", pok ? 1 : 0, psig.size(), perr.c_str());\n'
    '                if (pok) break;\n'
    '              }\n'
    '            }',
    1,
)
nac_mm = BUILD / 'src/idroid_nacd.mm'
nac_mm.write_text(nac_src, encoding='utf-8')
nac_bin = OUT / 'idroid-nacd'
print('==> LD idroid-nacd...', flush=True)
subprocess.run([
    CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-std=c++20', '-O2', '-fobjc-arc',
    f'-DIDROID_PKG_VERSION="{VER}"',
    f'-I{ipa_cpp}', '-isystem', str(BUILD / 'include'),
    '-framework', 'Foundation', '-lz', '-lpthread',
    str(nac_mm), str(lib_ipa_nac), str(lib_uc),
    '-o', str(nac_bin),
], check=True)
print(f'IDROID_NACD_OK size={nac_bin.stat().st_size} sha256={hashlib.sha256(nac_bin.read_bytes()).hexdigest()}', flush=True)

# 9. Patch & compile idroid-fairplayd (:6968)
fp_src = rewrite_elish_paths((IAUTH / 'src/idroid_fairplayd.mm').read_text(encoding='utf-8'))
fp_mm = BUILD / 'src/idroid_fairplayd.mm'
fp_mm.write_text(fp_src, encoding='utf-8')
fp_bin = OUT / 'idroid-fairplayd'
print('==> LD idroid-fairplayd...', flush=True)
subprocess.run([
    CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-std=c++20', '-O2', '-fobjc-arc',
    f'-DIDROID_PKG_VERSION="{VER}"',
    f'-I{ipa_cpp}', '-isystem', str(BUILD / 'include'),
    '-framework', 'Foundation', '-lz', '-lpthread',
    str(fp_mm), str(lib_ipa_fp), str(lib_ipa_nac),
    '-o', str(fp_bin),
], check=True)
print(f'IDROID_FAIRPLAYD_OK size={fp_bin.stat().st_size} sha256={hashlib.sha256(fp_bin.read_bytes()).hexdigest()}', flush=True)

# 10. Build combined libelish_appleid.dylib (auth_compat.mm + tweak_inject interpose + CAMetalLayer guard)
ac_src = rewrite_elish_paths((IAUTH / 'src/auth_compat.mm').read_text(encoding='utf-8'))
caml_guard = r'''
// UniXNU Elish Adreno 650 CAMetalLayer pixel-format guard (Weather/AppStore safety)
namespace {
void (*g_orig_caml_set_pf)(id, SEL, NSUInteger) = nullptr;
void elish_hook_caml_set_pf(id self, SEL _cmd, NSUInteger fmt) {
  if (!g_orig_caml_set_pf) return;
  @try {
    g_orig_caml_set_pf(self, _cmd, fmt);
  } @catch (NSException*) {
    if (fmt != 80u) {
      @try { g_orig_caml_set_pf(self, _cmd, 80u); } @catch (NSException*) {}
    }
  }
}
__attribute__((constructor))
void elish_install_caml_guard() {
  const char* p = getprogname();
  if (!p) return;
  if (strcmp(p, "Weather") != 0 && strcmp(p, "WeatherWidget") != 0 &&
      strcmp(p, "WeatherPoster") != 0 && strcmp(p, "AppStore") != 0) return;
  Class cls = objc_getClass("CAMetalLayer");
  if (!cls) return;
  Method m = class_getInstanceMethod(cls, sel_registerName("setPixelFormat:"));
  if (!m) return;
  g_orig_caml_set_pf = reinterpret_cast<void (*)(id, SEL, NSUInteger)>(
      method_setImplementation(m, reinterpret_cast<IMP>(elish_hook_caml_set_pf)));
}
}
'''
ac_mm = BUILD / 'src/auth_compat_elish.mm'
ac_mm.write_text(ac_src + '\n' + caml_guard, encoding='utf-8')

ti_lines = (IAUTH / 'src/tweak_inject.mm').read_text(encoding='utf-8').replace('\r\n', '\n').splitlines()
cut = next(i for i, l in enumerate(ti_lines) if '// --- Rootless TweakInject plugin loader ---' in l)
ti_mm = BUILD / 'src/tweak_interpose_elish.mm'
ti_mm.write_text('\n'.join(ti_lines[:cut]) + '\n', encoding='utf-8')

dylib_out = OUT / 'libelish_appleid.dylib'
print('==> LD libelish_appleid.dylib (AuthCompat + TweakInject interpose + CAMetalLayer)...', flush=True)
subprocess.run([
    CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-dynamiclib', '-std=c++20', '-O2', '-fobjc-arc',
    f'-DIDROID_PKG_VERSION="{VER}"',
    '-install_name', '/System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib',
    '-framework', 'Foundation', '-framework', 'Security', '-framework', 'CoreFoundation',
    str(ac_mm), str(ti_mm),
    '-o', str(dylib_out),
], check=True)
print(f'ELISH_APPLEID_DYLIB_OK size={dylib_out.stat().st_size} sha256={hashlib.sha256(dylib_out.read_bytes()).hexdigest()}', flush=True)

# 11. Build idroid-auth-selftest (checks :6969, :19836, :6968, and AKAnisetteProvisioningController)
st_src = rewrite_elish_paths((IAUTH / 'src/selftest.m').read_text(encoding='utf-8'))
st_src = st_src.replace(
    'sync_get(fp, @"http://127.0.0.1:6968/v1/fairplay/status");',
    'sync_get(fp, @"http://127.0.0.1:19836/health");\n    sync_get(fp, @"http://127.0.0.1:6968/v1/fairplay/status");',
    1,
)
st_m = BUILD / 'src/selftest_elish.m'
st_m.write_text(st_src, encoding='utf-8')
st_bin = OUT / 'idroid-auth-selftest'
print('==> LD idroid-auth-selftest...', flush=True)
subprocess.run([
    CLANG, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-fobjc-arc', '-O2', '-framework', 'Foundation',
    str(st_m), '-o', str(st_bin),
], check=True)
print(f'IDROID_SELFTEST_OK size={st_bin.stat().st_size} sha256={hashlib.sha256(st_bin.read_bytes()).hexdigest()}', flush=True)
