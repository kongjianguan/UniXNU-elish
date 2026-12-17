const {strict: assert} = require('node:assert');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {join, resolve} = require('node:path');
const {applyPatch, parsePatch, createPatch, reversePatch} = require('diff');

process.chdir(resolve(__dirname, '..'));
const base = '.local/elish-display/mac-night-cache/run43-bridge-work/translator';
const patch = 'scripts/wsl/patches/elish-metal-rotated-plane.patch';
const evidence = 'sprints/20261212/rel-bangdream-120';
const files = {};
const sources = new Map();
const hash = data => createHash('sha256').update(data).digest('hex');
const changes = readFileSync(patch, 'utf8');
execFileSync('git', ['apply', '--check', `--directory=${base}`, patch]);
for (const delta of parsePatch(changes)) {
    assert.equal(delta.oldFileName.slice(2), delta.newFileName.slice(2));
    const file = delta.oldFileName.slice(2);
    assert.match(file, /^crates\/[\w-]+-runtime\/src\/(buffer_texture|owned_kernel|rotated)\.rs$/);
    const source = readFileSync(join(base, file), 'utf8');
    const candidate = applyPatch(source, delta, {fuzzFactor: 0});
    assert.equal(typeof candidate, 'string', file);
    const replayed = applyPatch(candidate, reversePatch(delta), {fuzzFactor: 0});
    assert.equal(typeof replayed, 'string', file);
    assert.equal(hash(replayed), hash(source), `Reverse replay failed for ${file}`);
    sources.set(file.split('/').at(-1), {source, candidate});
    const format = input => execFileSync('rustfmt', ['--edition', '2024', '--emit', 'stdout', '--config-path', base],
        {input, encoding: 'utf8'});
    const formatted = format(candidate);
    const before = format(source);
    const diff = createPatch(file, candidate, formatted, '', '', {context: 0});
    const prior = createPatch(file, source, before, '', '', {context: 0});
    const edits = text => parsePatch(text).flatMap(item => item.hunks.map(h => h.lines));
    assert.deepEqual(edits(diff), edits(prior), diff);
    files[file] = {original: hash(source), patched: hash(candidate)};
}
assert.equal(Object.keys(files).length, 3);

const {candidate} = sources.get('rotated.rs');
const guards = [];
function unchanged(file, start, end) {
    const pair = sources.get(file);
    const first = pair.source.indexOf(start);
    const last = pair.source.indexOf(end, first + start.length);
    assert.ok(first >= 0 && last > first, start);
    assert.ok(pair.candidate.includes(pair.source.slice(first, last)), `Changed ${file} ${start}`);
    guards.push(start.trim());
}
unchanged('rotated.rs', 'pub(super) fn uses_tiled4', '\n}');
unchanged('rotated.rs', '&& !tail', '\n}');
unchanged('rotated.rs', 'pub(super) fn source_map', '\n}');
unchanged('rotated.rs', 'if tight_bytes > range', 'let options');
unchanged('rotated.rs', 'let tiled4 = uses_tiled4', 'let into_shape');
unchanged('rotated.rs', 'let general = vk::ImageLayout::GENERAL;', 'device.cmd_bind_descriptor_sets');
unchanged('rotated.rs', 'device.cmd_dispatch(', '\n    }\n}');
unchanged('buffer_texture.rs', 'let staging = if direct', 'let frame = Frame');
unchanged('owned_kernel.rs', ') && device.shared().vk().push_descriptor().is_some()', '\n    }');
assert.ok(candidate.includes('uses_tiled4(\n        texel_bytes,\n        row_pitch,\n        &device.properties().description.limits,\n    ) && OwnedModule::RotateTexelsTiled4.pushed(device)'));
assert.ok(sources.get('buffer_texture.rs').candidate.includes('matches!(shadow_buffer, ShadowBuffer::Fixed(..))\n            || rotated::can_bind_current_plane(device, self.texel_bytes, layout.row_pitch)'));
assert.ok(sources.get('owned_kernel.rs').candidate.includes('OwnedModule::RowsCopy\n                | OwnedModule::RotateTexelsTiled4'));
assert.ok(candidate.includes('    bindable\n        && !tail'));
assert.ok(sources.get('buffer_texture.rs').candidate.includes('let direct = rotated::direct_plane_eligible(\n            bindable,\n            self.tail.is_some(),'));
assert.ok(candidate.includes('let bindings = if kernel.pushed {'));
assert.ok(candidate.includes('buffer: staging.map_or(bytes, ShadowStaging::raw),'));
assert.ok(candidate.includes('let (src, dst) = if into { (plane, tight) } else { (tight, plane) };'));
assert.ok(candidate.includes('let writes = [write(0, src), write(1, dst), write(2, params)];'));
assert.ok(candidate.includes('let index = usize::from(!into);'));
assert.ok(candidate.includes('let shape = if turn == Turn::Keep {\n            &self.keep\n        } else {\n            &step.shape\n        };'));
assert.ok(candidate.includes('RotationBindings::Sets(sets) => device.cmd_bind_descriptor_sets('));
assert.ok(candidate.includes('&[sets.sets[index]]'));
assert.ok(candidate.includes(`            let plane = (plane_raw, plane_at, staged_bytes);
            let tight = (tight_raw, tight_at, tight_bytes);
            RotationBindings::Sets(OwnedSets::write(
                device,
                &kernel,
                &[
                    [plane, tight, (shapes_raw, moves[0].at, shape_bytes)],
                    [tight, plane, (shapes_raw, moves[1].at, shape_bytes)],
                ],
            )?)`));

const magick = args => execFileSync('magick', [...args, '-depth', '8', 'rgba:-'], {maxBuffer: 32 * 1024 * 1024});
function stagedRows(input, width, height, clockwise, offset, padding) {
    const row = height * 4;
    const pitch = row + padding;
    const frame = new Uint32Array(input.buffer, input.byteOffset, width * height);
    const storage = Buffer.alloc(offset + pitch * width + 16, 0xa5);
    const tile = new Uint32Array(16 * 17);
    const staged = new Uint32Array(width * height);
    for (let top = 0; top < width; top += 16) {
        for (let left = 0; left < height; left += 16) {
            const rows = Math.min(width - top, 16);
            const cols = Math.min(height - left, 16);
            for (let y = 0; y < cols; y++) {
                for (let x = 0; x < rows; x++) {
                    const sx = clockwise ? top + x : width - 1 - top - x;
                    const sy = clockwise ? height - 1 - left - y : left + y;
                    tile[y * 17 + x] = frame[sy * width + sx];
                }
            }
            for (let y = 0; y < rows; y++) {
                for (let x = 0; x < cols; x++) staged[(top + y) * height + left + x] = tile[x * 17 + y];
            }
        }
    }
    const packed = Buffer.from(staged.buffer);
    const output = Buffer.alloc(packed.length);
    for (let y = 0; y < width; y++) {
        const at = offset + pitch * y;
        packed.copy(storage, at, y * row, (y + 1) * row);
        storage.copy(output, y * row, at, at + row);
        assert.ok(storage.subarray(at + row, at + pitch).every(b => b === 0xa5));
    }
    assert.ok(storage.subarray(0, offset).every(b => b === 0xa5));
    assert.ok(storage.subarray(offset + pitch * width).every(b => b === 0xa5));
    return output;
}

const samples = [];
for (const run of ['bd23-direct', 'bd24-repeat']) {
    for (const scene of ['title', 'maintenance']) {
        const prefix = join(evidence, run, scene);
        const original = magick([prefix + '.png']);
        const landscape = magick([prefix + '-land.png']);
        assert.deepEqual(hash(magick([prefix + '.png', '-rotate', '270'])), hash(landscape));
        assert.equal(landscape.length, 640 * 400 * 4);
        for (const [width, height] of [[640, 400], [2560, 1600], [639, 399]]) {
            const size = `${width}x${height}+0+0`;
            const source = [prefix + '-land.png'];
            if (width > 640) source.push('-sample', '2560x1600!');
            source.push('-crop', size, '+repage');
            const input = magick(source);
            const expected = magick([...source, '-rotate', '90']);
            assert.equal(input.length, width * height * 4);
            if (width === 640) assert.equal(hash(expected), hash(original));
            const frame = new Uint32Array(input.buffer, input.byteOffset, width * height);
            const plane = new Uint32Array(width * height);
            for (let y = 0; y < height; ++y) {
                for (let x = 0; x < width; ++x) plane[x * height + height - 1 - y] = frame[y * width + x];
            }
            assert.equal(hash(plane), hash(expected));
            const padded = stagedRows(input, width, height, true, 16, 16);
            assert.equal(hash(padded), hash(expected));
            const ccw = stagedRows(input, width, height, false, 0, 0);
            const reverse = magick([...source, '-rotate', '270']);
            assert.equal(hash(ccw), hash(reverse));
            assert.equal(hash(stagedRows(padded, height, width, false, 16, 16)), hash(input));
            samples.push({run, scene, width, height, rgba_sha256: hash(plane), plane_bytes: plane.byteLength,
                padded_sha256: hash(padded), counterclockwise_sha256: hash(ccw)});
        }
        assert.equal(hash(magick([prefix + '-land.png', '-rotate', '90'])), hash(original));
    }
}
assert.equal(samples.length, 12);
console.log(JSON.stringify({patch_sha256: hash(changes), files, unchanged_source_sections: guards,
    pixel_reference: 'ImageMagick', staged_round_trips: samples.length, samples}, null, 2));
