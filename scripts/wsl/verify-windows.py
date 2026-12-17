import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import runpy
import sys

from macho_sign import ROOT, signature


SCRIPTS = ROOT / 'scripts'
PACK = Path('/home/misaka/workspace/unixnu-elish-build/build/hil-pack')
sys.path.insert(0, str(SCRIPTS))
image_tools = runpy.run_path(str(SCRIPTS / 'elish-cache-pack.py'))
payload = runpy.run_path(str(SCRIPTS / 'wsl/pack-appsync.py'))
require = image_tools['require']


def verify(image, expected):
    image = image.absolute()
    suffix = '-debug-hil.img'
    tag = image.name.removesuffix(suffix)
    require(image.name.endswith(suffix) and image.resolve(strict=True) == image and
            image.parent in (PACK, ROOT / '.local/images' / tag), 'unexpected local image path')
    path = image.with_name(tag + '.manifest.json')
    require(path.resolve(strict=True) == path, 'unexpected manifest path')
    manifest = json.loads(path.read_bytes())
    require(manifest['tag'] == tag and Path(manifest['image']).name == image.name and
            manifest['watchdog_image_suffix'] is True and image.stat().st_size == manifest['image_bytes']
            <= payload['IMAGE_LIMIT'], 'image identity')
    raw = image.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected == manifest['image_sha256'], 'image digest')
    flags, kernel = image_tools['watchdog_image'](image, raw)
    require(flags == manifest['args'] and kernel == manifest['kernel_sha256'], 'R45 configuration')
    offset = image_tools['boot'](image, raw)['sections']['ramdisk']['offset']
    prefix = '/' + image_tools['KERNEL'] + '.'
    client = manifest['fairplay_client']
    with image_tools['PyFatBytesIOFS'](image_tools['BytesIO'](raw), offset=offset) as volume:
        addon = volume.readbytes(prefix + 'gpuaddon')
        trust = volume.readbytes(prefix + 'trustcache')
    require(hashlib.sha256(addon).hexdigest() == client['gpuaddon_sha256'] and
            hashlib.sha256(trust).hexdigest() == client['trustcache_sha256'], 'FAT payload hashes')
    service, = (item for item in payload['parse_addon'](addon) if item['name'] == 'bin/adrenoprobed')
    require(service['mode'] == 0o755 and service['sha256'] == client['sha256'], 'service identity')
    identity, grants = signature(service['body'])
    permissions = '.local/dag-bangdream/adrenoprobed-entitlements.plist'
    template = (ROOT / permissions).read_bytes()
    require(hashlib.sha256(template).hexdigest() == client['inputs'][permissions] and
            grants == plistlib.loads(template), 'service entitlements')
    require(identity['identifier'] == client['identifier'] == 'org.blu-sharky.adrenoprobed' and
            identity['cdhash'] == client['cdhash'], 'service signature')
    module = payload['expected_trust_module']([identity['cdhash']], identity['identifier'])
    require(hashlib.sha256(module).hexdigest() == client['trust_module_sha256'] and
            payload['parse_trust'](trust).count(module) == 1, 'service trust cache')
    print(tag, 'R45', image_tools['elish_watchdog'].SECONDS, kernel, 'adrenoprobed', identity['cdhash'],
          'entitlements and trustcache PASS')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('image', type=Path)
    parser.add_argument('sha256')
    args = parser.parse_args()
    verify(args.image, args.sha256)
