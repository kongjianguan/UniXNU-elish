from collections import Counter
import csv
import gc
import hashlib
from io import BytesIO, StringIO
import json
import plistlib
import re
import sys
import tarfile
from zipfile import ZipFile

import UnityPy
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTCollection, TTFont, TTLibFileIsCollectionError

from evidence import APP, LEGACY, LOCAL, PACKAGE, ROOT, TARGET, command, digest, fingerprint, read, require


APP_ROOT = 'Payload/BanGDream.app/'
DATA_ROOT = APP_ROOT + 'Data/'
INVENTORY = ROOT / 'scripts/bangdream-data.py'
HISTORICAL = LEGACY / 'prior/data.json'
OLD_ARCHIVE = LOCAL / 'dag-bangdream/staging/bangdream-bundle.tar.gz'
SIGNED = '4622fe259719fdc21440f9544eef297a8fbb9b7c4206af3a6e2a8bd4c1cd4c20'
CONTAINER = re.compile(r'[^/]+\.assets|level\d+|globalgamemanagers|unity default resources|Resources/unity_builtin_extra')
WORDING = 'data/localwordingcollection/local_wording_collection'


def package(ipa, archive, version, build):
    raw = command(sys.executable, '-B', INVENTORY, ipa, archive)
    inventory = json.loads(raw)
    files = inventory['data_sha256']
    require(inventory['equal_files'] == len(files), '安装归档文件计数不符')
    with ZipFile(ipa) as z:
        info = plistlib.loads(z.read(APP_ROOT + 'Info.plist'))
        require((info['CFBundleIdentifier'], info['CFBundleShortVersionString'], info['CFBundleVersion']) ==
                (APP, version, build), '客户端标识或版本不符')
        members = [entry.filename for entry in z.infolist() if not entry.is_dir()]
        require(len(members) == len(set(members)), '安装包路径重复')
        sizes = {name: z.getinfo(DATA_ROOT + name).file_size for name in files}
        summary = dict(version=version, build=build, ipa_sha256=inventory['ipa_sha256'],
                       archive_sha256=inventory['archive_sha256'], data_files=len(files),
                       data_bytes=sum(sizes.values()), inventory_sha256=fingerprint(files))
        if version == '9.4.3':
            require(raw == HISTORICAL.read_bytes(), '旧版原始清单逐字节比对失败')
            summary['legacy_manifest_sha256'] = digest(HISTORICAL)
        else:
            meta = read(PACKAGE / 'package.json')
            require(inventory['ipa_sha256'] == TARGET == meta['source_sha256'] and
                    inventory['archive_sha256'] == meta['archive_sha256'] == SIGNED and
                    hashlib.sha256(z.read(APP_ROOT + 'Info.plist')).hexdigest() == meta['plist_sha256'] and
                    (meta['identifier'], meta['version'], meta['build']) == (APP, version, build),
                    '目标版本安装凭据不匹配')
            summary.update(seals=check_seals(z, files), install=check_archive(z, archive, meta, files))
    return summary, files


def check_seals(z, files):
    raw = z.read(APP_ROOT + '_CodeSignature/CodeResources')
    seals = plistlib.loads(raw)
    expected = {'Data/' + key for key in files}
    for field in ('files', 'files2'):
        require({k for k in seals[field] if k.startswith('Data/')} == expected, 'CodeResources 路径集合不同')
    for key in expected:
        with z.open(APP_ROOT + key) as stream:
            sha1 = hashlib.file_digest(stream, 'sha1').digest()
        require(seals['files'][key] == seals['files2'][key]['hash'] == sha1 and
                seals['files2'][key]['hash2'].hex() == files[key.removeprefix('Data/')], '封存摘要不匹配')
    return dict(code_resources_sha256=hashlib.sha256(raw).hexdigest(), sha1=len(expected), sha256=len(expected))


def check_archive(z, path, meta, files):
    expected = {entry.filename.removeprefix('Payload/') for entry in z.infolist()
                if not entry.is_dir() and entry.filename.startswith(APP_ROOT)}
    seen = {}
    seals = {}
    total = 0
    with tarfile.open(path, 'r|gz') as stream:
        for member in stream:
            name = member.name
            require(member.isfile() and name in expected and name not in seen, '安装归档目录项异常')
            total += member.size
            with stream.extractfile(member) as raw:
                if name.endswith('/_CodeSignature/CodeResources'):
                    doc = raw.read()
                    seals[name.removesuffix('_CodeSignature/CodeResources')] = plistlib.loads(doc)['files2']
                    seen[name] = hashlib.sha256(doc).hexdigest()
                    continue
                seen[name] = hashlib.file_digest(raw, 'sha256').hexdigest()
            if name in meta['code']:
                wanted = meta['code'][name]['sha256']
            else:
                with z.open('Payload/' + name) as raw:
                    wanted = hashlib.file_digest(raw, 'sha256').hexdigest()
            require(seen[name] == wanted, '安装归档内容与安装输入不一致')
    require(seen.keys() == expected and len(seen) == meta['files'] and total == meta['bytes'] and
            meta['code'].keys() <= seen.keys(), '安装归档计数或路径集合不同')
    require(len(seals) == 2 and {k.removeprefix('Data/'): v['hash2'].hex()
            for k, v in seals['BanGDream.app/'].items() if k.startswith('Data/')} == files,
            '签名归档资源清单与原始资源不一致')
    for prefix, entries in seals.items():
        for name, values in entries.items():
            if 'hash2' in values:
                require(seen[prefix + name] == values['hash2'].hex(), '归档封存摘要不符')
    return dict(members=len(seen), bytes=total, signed_binaries=len(meta['code']),
                seal_files=len(seals), data_sealed=len(files), unchanged_payload=len(seen) - len(meta['code']) - len(seals),
                package_sha256=digest(PACKAGE / 'package.json'))


def check_font(font, points):
    mapping = font.getBestCmap()
    glyphs = font.getGlyphSet()
    mapped = {cp for cp, name in mapping.items() if font.getGlyphID(name) != 0}
    verified = set()
    for cp in sorted(mapped & points):
        pen = BoundsPen(glyphs)
        glyphs[mapping[cp]].draw(pen)
        if pen.bounds:
            left, bottom, right, top = pen.bounds
            if left < right and bottom < top:
                verified.add(cp)
    return mapped, verified


def font_coverage(blobs, wording):
    groups = {
        'local_cjk': {ord(c) for text in wording.values() for c in text if 0x4e00 <= ord(c) < 0xa000},
        'hiragana': set(range(0x3041, 0x3097)), 'katakana': set(range(0x30a1, 0x30fb)),
        'latin': set(range(65, 91)) | set(range(97, 123)), 'digits': set(range(48, 58)),
    }
    points = set.union(*groups.values())
    union, contours = set(), set()
    faces = 0
    for raw in blobs.values():
        try:
            file = TTFont(BytesIO(raw), lazy=True)
        except TTLibFileIsCollectionError:
            file = TTCollection(BytesIO(raw), lazy=True)
        with file:
            fonts = file.fonts if isinstance(file, TTCollection) else [file]
            for font in fonts:
                mapped, drawn = check_font(font, points)
                union.update(mapped)
                contours.update(drawn)
                faces += 1
    by_group = {k: dict(points=len(g), mapped=len(g & union), outlines=len(g & contours)) for k, g in groups.items()}
    return dict(distinct_fonts=len(blobs), faces=faces, font_set_sha256=fingerprint(sorted(blobs)),
                points_sha256=fingerprint(sorted(points)), groups=by_group, points=len(points),
                nonempty_outlines=len(contours), mapped_cjk=len(union.intersection(range(0x4e00, 0xa000))))


def external(name):
    return 'unity default resources' if name == 'Library/unity default resources' else name


def assets(ipa, files):
    types = Counter()
    streams = Counter()
    objects, fonts, words = {}, {}, {}
    text_names = Counter()
    index, textures = [], []
    external_count = 0
    text_ref = None
    with ZipFile(ipa) as z:
        sizes = {name: z.getinfo(DATA_ROOT + name).file_size for name in files}
        for name in sorted(files):
            if not CONTAINER.fullmatch(name):
                continue
            env = UnityPy.load(z.read(DATA_ROOT + name))
            data, = env.files.values()
            paths = [name] + [external(ref.path) for ref in data.externals]
            require(set(paths) <= files.keys(), 'Unity 外部容器缺失')
            external_count += len(data.externals)
            objects[name] = {item.path_id: item.type.name for item in env.objects}
            for item in env.objects:
                kind = item.type.name
                types[kind] += 1
                if kind == 'ResourceManager':
                    for key, pointer in item.parse_as_object().m_Container:
                        require(0 <= pointer.m_FileID < len(paths), '资源索引引用越界')
                        index.append((key, paths[pointer.m_FileID], pointer.m_PathID))
                elif kind == 'Font':
                    font = item.parse_as_object()
                    raw = bytes(font.m_FontData)
                    if raw:
                        fonts[hashlib.sha256(raw).hexdigest()] = raw
                    if font.m_Texture.m_PathID:
                        textures.append((paths[font.m_Texture.m_FileID], font.m_Texture.m_PathID))
                elif kind == 'TextAsset':
                    asset = item.parse_as_object()
                    for token in ('master', 'catalog', 'manifest', 'wording'):
                        text_names[token] += int(token in asset.m_Name.lower())
                    if asset.m_Name == 'local_wording_collection':
                        require(text_ref is None, '本地文案资源重复')
                        text_ref = (name, item.path_id)
                        records = csv.reader(StringIO(asset.m_Script, newline=''), strict=True)
                        for key, value in records:
                            require(key and key not in words, '本地文案标识缺失或重复')
                            words[key] = value
                elif kind in ('Texture2D', 'Mesh'):
                    stream = item.parse_as_object().m_StreamData
                    if stream and stream.path:
                        require(stream.size > 0 and stream.offset >= 0 and
                                stream.offset + stream.size <= sizes[stream.path], '外部数据范围越界')
                        streams[kind] += 1
            del data, env
            gc.collect()
    require(words and [(name, pid) for key, name, pid in index if key == WORDING] == [text_ref],
            '本地文案索引和对象不一致')
    empty = sorted(key for key, _, pid in index if not pid)
    missing = sorted(key for key, name, pid in index if pid and pid not in objects[name])
    require(textures and all(objects[name][pid] == 'Texture2D' for name, pid in textures), '字体纹理引用异常')
    master_types = Counter(objects[name][pid] for key, name, pid in index if 'master' in key.lower())
    details = dict(containers=len(objects), external_links=external_count, index_entries=len(index),
                   unique_paths=len({key for key, _, _ in index}), resolved=len(index) - len(empty) - len(missing),
                   null_refs=len(empty), null_paths_sha256=fingerprint(empty), unresolved_nonzero=len(missing),
                   null_prefabs=sum(k.startswith('prefabs/') for k in empty),
                   null_shaders=sum(k.startswith(('shader/', 'shaders/')) for k in empty),
                   master_index_types=master_types, text_name_matches=text_names,
                   objects={k: types[k] for k in ('Font', 'TextAsset', 'Texture2D', 'AssetBundleManifest')},
                   external_ranges=streams, font_texture_links=len(textures), wording_entries=len(words),
                   wording_empty=sum(not value.strip() for value in words.values()),
                   wording_sha256=fingerprint(words), fonts=font_coverage(fonts, words))
    return details, words, set(empty)


def audit(legacy, target):
    old, before = package(legacy, OLD_ARCHIVE, '9.4.3', '22')
    new, after = package(target, PACKAGE / 'bundle.tar.gz', '10.1.3', '32')
    old['unity'], previous, old_nulls = assets(legacy, before)
    new['unity'], current, new_nulls = assets(target, after)
    common = before.keys() & after.keys()
    diff = {'unchanged': [k for k in common if before[k] == after[k]],
            'changed': [k for k in common if before[k] != after[k]],
            'added': after.keys() - before.keys(), 'removed': before.keys() - after.keys()}
    delta = {k: dict(count=len(names), paths_sha256=fingerprint(sorted(names))) for k, names in diff.items()}
    for group in ('unchanged', 'changed', 'removed'):
        delta[group]['legacy_positions'] = [i for i, key in enumerate(sorted(before), 1) if key in diff[group]]
    delta['added_audio_files'] = sum(k.startswith('Raw/') and k.endswith('.acb') for k in diff['added'])
    delta['shared_null_refs'] = len(old_nulls & new_nulls)
    delta['font_files_identical'] = old['unity']['fonts']['font_set_sha256'] == new['unity']['fonts']['font_set_sha256']
    words = dict(added=len(current.keys() - previous.keys()), removed=len(previous.keys() - current.keys()),
                 changed=sum(current[k] != previous[k] for k in previous.keys() & current.keys()),
                 shared_empty=sum(not previous[k].strip() and not current[k].strip()
                                  for k in previous.keys() & current.keys()))
    return dict(inventory_tool_sha256=digest(INVENTORY), legacy=old, target=new, delta=delta, wording_delta=words)
