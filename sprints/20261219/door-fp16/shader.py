import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / '.local/win-draw-work'
STAGE = WORK / 'fp16-01'
CRATES = WORK / 'sm01/src/translator/crates'
FIXTURE = CRATES / 'metal2vulkan/src/tests/engine_declared_varyings.rs'
PROFILE = CRATES / 'metal2vulkan-validation/profiles/gate-lavapipe.json'
PROBE = STAGE / 'build/src/freedreno/ir3/ir3_disasm.exe'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def profile(changes):
    fields = dict(driverID='VK_DRIVER_ID_MESA_TURNIP', vendorID=0x5143, deviceID=0x06050002,
                  shaderFloat16=True, shaderDenormFlushToZeroFloat16=True, shaderDenormPreserveFloat16=False,
                  shaderRoundingModeRTEFloat16=True, shaderSignedZeroInfNanPreserveFloat16=True,
                  denormBehaviorIndependence='VK_SHADER_FLOAT_CONTROLS_INDEPENDENCE_ALL',
                  roundingModeIndependence='VK_SHADER_FLOAT_CONTROLS_INDEPENDENCE_ALL') | changes
    seen = set()

    def overlay(row):
        for name in fields.keys() & row.keys():
            row[name] = fields[name]
            seen.add(name)
        return row

    document = json.loads(PROFILE.read_bytes(), object_hook=overlay)
    require(fields.keys() == seen, fields.keys() - seen)
    document.pop('provenance', None)
    return document


def fragment(width, iterations, fma):
    text = FIXTURE.read_text(encoding='utf8')
    parts = dict(re.findall(r'const (HEADER|TRAILER|SHADERS): &str = r#"(.*?)"#;', text, re.S))
    prefix, suffix = parts['SHADERS'].split('  %x = extractelement', 1)
    metadata = suffix[suffix.index('!air.vertex'):]
    body = ['  %x = extractelement <4 x float> %pos, i32 0', '  %y = extractelement <4 x float> %pos, i32 1',
            '  %u = fmul float %x, 0x3F30000000000000', '  %v = fmul float %y, 0x3F30000000000000',
            '  %a = fptrunc float %u to half', '  %b = fptrunc float %v to half']
    values = []
    for lane in range(width):
        body.append(f'  %start{lane} = fadd half %a, 0xH{0x3400 + lane * 13:04X}')
        values.append(f'%start{lane}')
    for step in range(iterations):
        updated = []
        for lane, value in enumerate(values):
            key = f'{step}_{lane}'
            neighbor = values[(lane + 1) % width]
            body.append(f'  %diff{key} = fsub half {neighbor}, {value}')
            if fma:
                body.append(f'  %out{key} = call half @air.fma.f16(half %diff{key}, half %b, half {value})')
            else:
                body.append(f'  %prod{key} = fmul half %diff{key}, %b')
                body.append(f'  %out{key} = fadd half %prod{key}, {value}')
            updated.append(f'%out{key}')
        values = updated
    result = 'zeroinitializer'
    for lane in range(4):
        total = values[lane]
        for index in range(lane + 4, width, 4):
            body.append(f'  %acc{index} = fadd half {total}, {values[index]}')
            total = f'%acc{index}'
        body.append(f'  %color{lane} = fpext half {total} to float')
        body.append(f'  %vec{lane} = insertelement <4 x float> {result}, float %color{lane}, i32 {lane}')
        result = f'%vec{lane}'
    body.extend(['  ret <4 x float> %vec3', '}', 'declare half @air.fma.f16(half, half, half)', ''])
    return parts['HEADER'] + prefix + '\n'.join(body) + metadata + parts['TRAILER']


def translate(folder, source, name, mode, enabled, changes):
    model = folder / (name + '.json')
    model.write_text(json.dumps(profile(changes)))
    program = STAGE / ('target-' + mode) / 'debug/door-translate.exe'
    env = os.environ | dict(M2V_ALLOW_A650_HALF_FTZ=str(int(enabled)), METAL2VULKAN_REPRO_DIR=str(folder / 'repros'))
    command = [program, source, folder / (name + '.spv'), '--profile', model, '--function', 'vert',
               '--fragment', 'frag', '--color-format', '0:RGBA8Unorm']
    subprocess.run(command, env=env, check=True, stdout=subprocess.PIPE)
    path = folder / (name + '.frag.spv')
    subprocess.run(['spirv-val.exe', '--target-env', 'vulkan1.2', path], check=True)
    disassembly = subprocess.check_output(['spirv-dis.exe', path], text=True)
    (folder / (name + '.spvasm')).write_text(disassembly)
    active = enabled and not changes
    require(('DenormFlushToZero 16' in disassembly) == active and 'DenormPreserve 16' not in disassembly, name)
    if active:
        require(all(mode + ' 16' in disassembly for mode in ['RoundingModeRTE', 'SignedZeroInfNanPreserve']), name)
        require('OpFSub %half' in disassembly and ('Fma ' in disassembly or 'OpFMul %half' in disassembly), name)
    stats = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), converts=disassembly.count('OpFConvert'),
                 relaxed=disassembly.count('RelaxedPrecision'), half_alu=len(re.findall(r'OpF(?:Add|Sub|Mul) %half|OpExtInst %half %\w+ Fma', disassembly)))
    print(folder.name, name, stats, flush=True)
    return stats


def compare(backend):
    folder = STAGE / ('trial-' + str(len(list(STAGE.glob('trial-*')))))
    folder.mkdir()
    results = {}
    for case, width, iterations, fma in [('mul', 12, 8, False), ('fma', 12, 8, True), ('wide', 48, 5, True)]:
        directory = folder / case
        directory.mkdir()
        source = directory / 'test.ll'
        source.write_text(fragment(width, iterations, fma))
        baseline = translate(directory, source, 'offset', 'offset', False, {})
        disabled = translate(directory, source, 'disabled', 'fp16', False, {})
        require(baseline == disabled, 'disabled code drift')
        candidate = translate(directory, source, 'fp16', 'fp16', True, {})
        if case == 'fma':
            for key, value in dict(vendorID=0, deviceID=0x07030001, driverID='VK_DRIVER_ID_MESA_LLVMPIPE',
                                   shaderFloat16=False, shaderRoundingModeRTEFloat16=False,
                                   shaderSignedZeroInfNanPreserveFloat16=False, shaderDenormFlushToZeroFloat16=False,
                                   denormBehaviorIndependence='VK_SHADER_FLOAT_CONTROLS_INDEPENDENCE_NONE',
                                   roundingModeIndependence='VK_SHADER_FLOAT_CONTROLS_INDEPENDENCE_NONE').items():
                translate(directory, source, key, 'fp16', True, {key: value})
        results[case] = dict(offset=baseline, fp16=candidate)
        if backend:
            for mode, row in results[case].items():
                code = subprocess.check_output([PROBE, directory / (mode + '.frag.spv')], text=True,
                                               env=os.environ | dict(IR3_SHADER_DEBUG='noearlypreamble'))
                (directory / (mode + '.ir3')).write_text(code)
                row.update(json.loads(code.splitlines()[0]))
                print(case, mode, row, flush=True)
    (folder / 'results.json').write_text(json.dumps(results, sort_keys=True, indent=2))
    print(folder, flush=True)
