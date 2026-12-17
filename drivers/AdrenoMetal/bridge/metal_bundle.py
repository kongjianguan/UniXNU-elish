import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import component_cache as cache_store

root = Path(__file__).resolve().parents[3]
local = root / '.local'
display = local / 'elish-display'
cache = display / 'mac-night-cache'
sprint = display / 'sprint-20261130'
base = sprint / 'hil-run8/metal-input'
bridge = cache / 'run43-bridge-work'
original_archive = bridge / 'target/aarch64-apple-ios/release/deps/libadreno_metal_bridge-32e81fb6ba458dce.a'
header = bridge / 'drivers/AdrenoMetal/bridge/NativeMetalObjects.h'
frontend = cache / 'run34-safari-single-sync/sources/NativeBridgeMetalFrontend.mm'
plugin = sprint / 'hil-run26-gfx-wifi/work/metal/drivers/AdrenoMetal/NativeAdrenoMetalPlugin.mm'
readback_patch = root / 'scripts/wsl/patches/elish-metal-readback.patch'
cache_patch = root / 'sprints/20261130/hil-run44-os-stability-perf/patches/metal-sandbox-shader-cache.patch'
original = local / 'run45-work/signed/NativeAdrenoMetal.bundle'
sdk, = (display / 'mac-gpu-addon/sdks').glob('*.sdk')
store_patch = root / 'scripts/wsl/patches/elish-metal-surface-store.patch'
drawable_patch = root / 'scripts/wsl/patches/elish-metal-drawable-store.patch'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args):
    subprocess.run(args, check=True)


def build(output, *, drawable_store=False, surface_store=False, extra_patches=(), vulkan=None, rust=None,
          remote_receipt=None):
    started = time.perf_counter_ns()
    timings = {}

    def mark(name, begin):
        timings[name] = round((time.perf_counter_ns() - begin) / 1_000_000, 3)

    input_check = time.perf_counter_ns()
    archive = original_archive if rust is None else rust[0]
    if remote_receipt is not None:
        receipt = json.loads(remote_receipt.read_bytes())
        if not rust or receipt['key'] != rust[1] or receipt['sha256'] != digest(archive):
            raise ValueError('Invalid cross-compiled archive')
    patch = drawable_patch if drawable_store else readback_patch
    out = output.resolve() / 'readback'
    out.mkdir(parents=True, exist_ok=True)
    os.environ['TMPDIR'] = str(out)
    for path, sha in [(frontend, 'a444fe76c57a1cbbdb97d94cf4494226a71a23e34157829563e36b505c0eb8b4'),
                      (plugin, '79481253f8be73a0cd6f1441fd2fee5027de1fe0eae72d0bb3866000cc622624'),
                      (cache_patch, '5168c0918839fcfc788eb2046fca56437887a4e8c188b6cae3836c3f39d2c7f9'),
                      (original_archive, 'ee8d4e3a73ff5cb231b182debeb80540a618b111f4aeb0cd5fd095703f861b91'),
                      (header, '93e6c6ff329edb2084cd1943955fdfbe9a3045d9b7b30933db5d7e448e927e83'),
                      (original / 'gpu-build.json', '0919b8d8b6dd4a27852ab29f03a239923cbbee99fb1da54e763ad1f3859a0baa')]:
        if digest(path) != sha:
            raise ValueError(path)
    run('codesign', '--verify', '--strict', original)
    mark('validate_inputs', input_check)
    toolchain_start = time.perf_counter_ns()
    toolchain, compiler = cache_store.toolchain_identity()
    environment = cache_store.relevant_environment()
    frameworks = ('Foundation', 'Metal', 'IOSurface', 'CoreGraphics')
    mark('toolchain', toolchain_start)
    with tempfile.TemporaryDirectory(dir=out) as folder:
        stage_start = time.perf_counter_ns()
        work = Path(folder)
        bundle = work / original.name
        bundle.mkdir()
        shutil.copyfile(original / 'Info.plist', bundle / 'Info.plist')
        driver = original / 'libvulkan_freedreno.dylib' if vulkan is None else vulkan[0]
        shutil.copyfile(driver, bundle / driver.name)
        for source, change in [(plugin, cache_patch), (frontend, patch)]:
            shutil.copyfile(source, work / source.name)
            run('patch', '-f', '-p1', '-F0', '-d', work, '-i', change)
        if rust is not None:
            (work / 'bridge').mkdir()
            shutil.copyfile(header, work / 'bridge' / header.name)
            # 引号包含优先查找当前头文件的目录，所有间接引用必须使用同一份缓存配置。
            for source in (base / 'drivers/AdrenoMetal').glob('*.h'):
                shutil.copyfile(source, work / source.name)
            extra_patches = (Path(__file__).with_name('metal-adreno-upstream.patch'), *extra_patches)
        if surface_store:
            run('patch', '-f', '-p1', '-F0', '-d', work, '-i', store_patch)
        for extra in extra_patches:
            run('patch', '-f', '-p1', '-F0', '-d', work, '-i', extra)
        pm4 = base / 'kits/AdrenoPM4'
        includes = [header.parents[1], base / 'drivers/AdrenoMetal', base / 'drivers/Adreno740', pm4, base / 'include']
        inputs = [Path(__file__).resolve(), Path(cache_store.__file__).resolve(), frontend, plugin, cache_patch,
                  patch, remote_receipt or archive, header, pm4 / 'AdrenoPM4.c']
        if surface_store:
            inputs.append(store_patch)
        inputs.extend(extra_patches)
        if any(p.name == 'metal-app-frames.patch' for p in extra_patches):
            includes.extend([root / 'scripts/wsl/performance', Path(__file__).resolve().parent])
        if rust is not None:
            inputs.extend(rust[2])
        memory=[]
        if any(p.name=='translator-encode-heap.patch' for p in inputs):
            import memory_source
            unit,options=memory_source.prepare(work)
            inputs.extend([Path(memory_source.__file__).resolve(),memory_source.cache])
            memory.append(('mimalloc.o','clang',options,unit))
        inputs.extend((original / 'Info.plist', original / 'gpu-build.json', driver))
        for directory in includes[1:]:
            inputs.extend(sorted(directory.glob('*.h')))
        hashes = {str(p.relative_to(root)): digest(p) for p in inputs}
        sources = {str(p.relative_to(work)): digest(p) for p in sorted(work.rglob('*')) if p.suffix in ('.mm', '.h')}
        metadata = json.loads((original / 'gpu-build.json').read_text())
        if rust is not None:
            metadata.update(runtime=rust[1][:32], component=rust[1][:40], bridge_component=rust[1][:40],
                            rust_bridge_sha256=digest(archive))
        if vulkan is not None:
            info = vulkan[1]
            if digest(bundle / driver.name) != info['binary']['sha256']:
                raise ValueError(driver)
            hashes.update(info['inputs'])
            metadata['turnip_uuid'] = info['binary']['uuid']
            metadata['cache_build'] = metadata['runtime'] + '-' + metadata['turnip_uuid']
        metadata['metal_source_sha256'] = hashlib.sha256(json.dumps([sources, hashes], sort_keys=True).encode()).hexdigest()
        metadata['metal_patch_sha256'] = digest(store_patch if surface_store else patch)
        metadata_bytes = (json.dumps(metadata, indent=2) + '\n').encode()
        (bundle / 'gpu-build.json').write_bytes(metadata_bytes)
        mark('stage_sources', stage_start)
        flags = ['-target', 'arm64-apple-ios17.0', '-isysroot', sdk, '-O2', '-Wall', '-Wextra', '-Werror',
                 '-fstack-protector-strong']
        executable = bundle / 'NativeAdrenoMetal'
        obj_flags = [*flags, f'-ffile-prefix-map={work}=AdrenoMetal', '-std=c++17', '-fobjc-arc',
                     '-fno-objc-msgsend-selector-stubs', '-Wno-deprecated-declarations',
                     '-DMTLMathModeSafe=0', '-DMTLMathModeRelaxed=1', '-DMTLMathModeFast=2',
                     '-DMTLMathFloatingPointFunctionsFast=0', '-DMTLMathFloatingPointFunctionsPrecise=1',
                     f'-DNATIVE_METAL_BUILD_ID="{metadata["metal_source_sha256"]}"',
                     *['-I' + str(p) for p in includes]]
        dependency_start = time.perf_counter_ns()
        object_specs = []
        memory=[(name,cc,flags+options,unit) for name,cc,options,unit in memory]
        for name, compiler_name, compiler_flags, source in [
            ('AdrenoPM4.o', 'clang', flags, pm4 / 'AdrenoPM4.c'),
            *memory,
            (plugin.stem + '.o', 'clang++', obj_flags, work / plugin.name),
            (frontend.stem + '.o', 'clang++', obj_flags, work / frontend.name),
        ]:
            dependencies, preprocessed_sha256 = cache_store.scan_dependencies(
                toolchain['tools'][compiler_name]['invoked']['path'], compiler_flags,
                source, work, name)
            codegen_flags = [str(flag) for flag in compiler_flags
                             if not str(flag).startswith(('-D', '-I'))]
            compile_args = cache_store.normalize_arguments(
                [compiler_name, *codegen_flags], work)
            manifest = dict(format=cache_store.FORMAT, owner=cache_store.OWNER, artifact=name,
                            source=cache_store.normalize_argument(source, work), source_sha256=digest(source),
                            preprocessed_sha256=preprocessed_sha256,
                            compile_args=compile_args, toolchain=toolchain, env=environment,
                            dependencies=dependencies)
            object_specs.append((name, compiler_name, compiler_flags, source, manifest))
        mark('dependency_scan', dependency_start)
        objects = []
        object_records = []
        for name, compiler_name, compiler_flags, source, manifest in object_specs:
            obj_path = work / name
            lookup_start = time.perf_counter_ns()
            cached = cache_store.get_object(manifest, obj_path)
            if cached is None:
                compile_start = time.perf_counter_ns()
                run(compiler_name, *compiler_flags, '-c', source, '-o', obj_path)
                mark('compile_' + name, compile_start)
                cache_store.verify_dependencies(manifest, work)
                cached = cache_store.put_object(manifest, obj_path)
                status = 'compiled'
            else:
                status = 'hit'
                cache_store.verify_dependencies(manifest, work)
            mark('object_' + name, lookup_start)
            record = dict(name=name, key=cache_store.manifest_key(manifest), sha256=cached['sha256'])
            objects.append(dict(status=status, **record))
            object_records.append(record)
        pm4_obj = work / 'AdrenoPM4.o'
        plugin_obj = work / (plugin.stem + '.o')
        frontend_obj = work / (frontend.stem + '.o')
        link_args = ['clang++', '-target', 'arm64-apple-ios17.0', '-isysroot', sdk, '-bundle',
                     '-o', str(executable), str(plugin_obj), str(frontend_obj), str(pm4_obj), str(archive),
                     *[str(work/name) for name,_,_,_ in memory],
                     *[arg for framework in frameworks for arg in ('-framework', framework)], '-Wl,-dead_strip']
        link_inputs_start = time.perf_counter_ns()
        link_inputs = cache_store.link_dependencies(toolchain, sdk, frameworks)
        mark('link_dependencies', link_inputs_start)
        bundle_files = sorted(['Info.plist', 'NativeAdrenoMetal', '_CodeSignature/CodeResources',
                               'gpu-build.json', driver.name])
        bundle_manifest = dict(
            format=cache_store.FORMAT, owner=cache_store.OWNER, kind='metal-bundle',
            toolchain=toolchain, env=environment, objects=object_records,
            link_command=cache_store.normalize_arguments(link_args, work), link_inputs=link_inputs,
            bundle_files=bundle_files,
            bundle_inputs={
                'Info.plist': digest(original / 'Info.plist'),
                'gpu-build.json': hashlib.sha256(metadata_bytes).hexdigest(),
                driver.name: digest(driver),
            },
            capture=not drawable_store,
        )
        bundle_key = cache_store.manifest_key(bundle_manifest)
        bundle_out = out / original.name
        lookup_start = time.perf_counter_ns()
        frozen = cache_store.get_bundle(bundle_manifest, bundle_out) if remote_receipt is None else None
        mark('bundle_lookup', lookup_start)
        if frozen is None:
            link_start = time.perf_counter_ns()
            run(*link_args)
            mark('link', link_start)
            strip_start = time.perf_counter_ns()
            run('strip', '-x', executable)
            mark('strip', strip_start)
            if rust is not None and (b'tu_darwin_turn_plane_region' not in executable.read_bytes() or
                                     metadata['runtime'].encode() not in executable.read_bytes()):
                raise ValueError('Missing hardware rotation or Rust runtime identity')
            sign_start = time.perf_counter_ns()
            run('codesign', '--force', '-s', '-', '--identifier', 'org.blu-sharky.NativeAdrenoMetal',
                '--pagesize', '4096', bundle)
            run('codesign', '--verify', '--strict', bundle)
            mark('sign', sign_start)
            data = executable.read_bytes()
            if b'BanGDream' not in data or b'NativeAdrenoMetal CB dump' not in data:
                raise ValueError('Missing Metal markers')
            if (b'rgb_nonzero' in data) == drawable_store:
                raise ValueError('Unexpected capture mode')
            if not executable.stat().st_mode & 0o111:
                raise ValueError('Metal executable lacks execute permission')
            freeze_start = time.perf_counter_ns()
            if remote_receipt is None:
                frozen = cache_store.put_bundle(bundle_manifest, bundle, bundle_out)
                status = 'miss'
            else:
                frozen = dict(files={name: dict(sha256=digest(bundle / name)) for name in bundle_files})
                bundle.rename(bundle_out)
                status = 'cross'
            mark('cache_freeze', freeze_start)
        else:
            status = 'hit'
        verify_start = time.perf_counter_ns()
        if (bundle_out / 'gpu-build.json').read_bytes() != metadata_bytes:
            raise ValueError('Cached Metal metadata mismatch')
        if (bundle_out / 'Info.plist').read_bytes() != (original / 'Info.plist').read_bytes():
            raise ValueError('Cached Metal Info.plist mismatch')
        run('codesign', '--verify', '--strict', bundle_out)
        data = (bundle_out / 'NativeAdrenoMetal').read_bytes()
        if rust is not None and (b'tu_darwin_turn_plane_region' not in data or
                                 metadata['runtime'].encode() not in data):
            raise ValueError('Missing hardware rotation or Rust runtime identity')
        if b'BanGDream' not in data or b'NativeAdrenoMetal CB dump' not in data:
            raise ValueError('Missing Metal markers')
        if (b'rgb_nonzero' in data) == drawable_store:
            raise ValueError('Unexpected capture mode')
        if not (bundle_out / 'NativeAdrenoMetal').stat().st_mode & 0o111:
            raise ValueError('Cached Metal executable lacks execute permission')
        files = {name: digest(bundle_out / name) for name in bundle_files}
        expected = {name: record['sha256'] for name, record in frozen['files'].items()}
        if files != expected:
            raise ValueError('Metal cache output mismatch')
        mark('verify', verify_start)
        total_ms = round((time.perf_counter_ns() - started) / 1_000_000, 3)
        timings['total'] = total_ms
        cache_status = dict(status=status, key=bundle_key, objects=objects)
        if remote_receipt is None:
            cache_store.record_timing(status, bundle_key, timings, objects,
                                      'bundle-hit' if status == 'hit' else 'bundle-miss')
        receipt = dict(inputs=hashes, sources=sources, files=files, capture=not drawable_store,
                       compiler=compiler, component_cache=cache_status, timings_ms=timings)
        (out / 'build.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
        return receipt
