import fcntl
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tomllib
from contextlib import contextmanager


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import elish_disk
import door_slotmask
import door_trusted
import door_fp16
import door_batch1
import door_gpu_v1
import door_cpuv2
import door_gpuv2
import door_gpuv3
import door_gpuv4
import door_cpuv3
from wsl import elish_watchdog as watchdog

LIVE = runpy.run_path(str(SCRIPTS / 'elish-live-test.py'))
PACK = runpy.run_path(str(SCRIPTS / 'elish-cache-pack.py'))
REPLAY = runpy.run_path(str(ROOT / 'sprints/20261218/upstream-sync/replay.py'))
PAIR = REPLAY['PAIR']
DONOR = PAIR['DONOR']
read, digest, check = LIVE['read_json'], LIVE['digest'], LIVE['require']
KERNEL = PACK['KERNEL']
ADDON, TRUST, CONFIG = KERNEL + '.gpuaddon', KERNEL + '.trustcache', 'EFI/UniXNU/unixnu.toml'
IMAGES = ROOT / '.local/images'
LEDGER = 'door-k73ledger'
SERVICE = 'ipa-service01'
BASE = 'p2-v11'
PINS = {
    BASE: {
        'p2-v11-debug-hil.img': 'ed1e6dca411beafe5d5252c00b1684cb8c05df3402eb5101801bb39ca89f2d42',
        'p2-v11.manifest.json': 'af832ec923108ea74d615f4467c36772d92e61646592cdacd93079cbe57a8bf5',
    },
    LEDGER: {
        'door-k73ledger-debug-hil.img': '6aa69ea87664740469a806c60bb2a008e9d6d8de154a4daedc248234c1593b7d',
        'door-k73ledger.manifest.json': '71e2e8d2bd9cdfde7d93dee6c92bd94e8c776ce1f423c88035cd8bca1ac4c66a',
        'door-k73ledger.source.sha256': '6fd8466d8e194628e615af74c10c23ae09a6edecef75348f348afa30aaf37914',
        'door-k73ledger.xnu.json': '44374d5dac3a4dd982442f47d12b7a9a5d58a3a1c85dd8e667d6c4efbe11e6cc',
        'door-k73ledger.build.log': 'd59c0f857ea6e56f2a63a7913d0a5c2aa2b42f86bde1fb7927d95b8ae441c885',
        'inputs.sha256': 'c63a4a3a2d02e9d0ae12f5c57d639c76d697898b82beef977af57aa6f6f69ce7',
        'kernel.macho': 'ff0b763720ef74a78d2a89486247c85e113d6fc7bf1efd865f6660c7f172edbe',
    },
    SERVICE: {
        'ipa-service01-debug-hil.img': '7f9fded4fc698709b1cd626257fce0e7307df1b2ec0a539ec9e838d1fc098a4f',
        'ipa-service01.manifest.json': '141fea2fbbee83af0eb5c8c26ecc6f1834884da653da83138133ed087cebbad4',
        'release-recipe.toml': 'c9f24e34ee342f5c66356bf549b7a4d371e4084edb1e3b01055f457a905d6d62',
        'build-receipt.json': 'b19739f817c00c0aa62d945f8eb78ffd451e48d12b0d8205f17aea4a81a7ae11',
        'report.json': 'd66e5981da9b2ec9c7798dcdf0d3cf1cb30f9312df2403848daade71b5603e1f',
        'invariants-receipt.json': '075bf80123e042d5b340a44a0cec3b19d19a0af7dd1098c0cbdc6c11ff549a55',
    },
}
BUILDS = {
    'nohoist': ('22b7b5388fce5c1f141d8640ee7a4aa30f234c8879c64d26b6c004865141cb5e',
                'e88630ef7a4f855614806ff022f6e4259c058fb9111c32fa9148ece878812ee2'),
    'indexfast': ('b5c284c5908133f63dec0ae1dfc739afa4247d9cf4be7b42bf04a426f6d64173',
                  'ed39047bf2646b294239b6c67e8259bda584bce1df7be703c6d89ec51f417894'),
    'slotmask': ('cedd94c768e3e8c418b60937354c00e98acdd8240076a8d260c2074a637d269c',
                 '28cf1f06f5b6b4f17ce1ccf5cbf5f945ac1d8b586a9b7b85addb2f57f12286b4'),
    'unsafeoff': ('3f76c92ec16becb959859979bbad77daea44ebaa1c6059ad2160849fc274ef6f',
                  'e02d74e32a11a9462ffa706775d47229b9e0e60b5d56fb33fa028f3c813e40fe'),
    'fp16': ('bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06',
             'f118e58320525a3ceaa8a31c7134c6f8aca151252342d220efa5d0946c8a5966'),
    'batch1': ('bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06',
               'a49f554f2dd51d220209fcf28e1780511f01af1ad6eed355578b8fcc65319c73'),
    'gpuv1': ('bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06',
              '50eeba0078c81d83376cc394de00324efacd0cde1d550dabe0c7c520a0279409'),
    'cpuv2': ('bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06',
              '1e2dbd637991ac2125f9f71f2f1497d592f180178a381d2230038e97edac6085'),
    'gpuv2': ('bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06',
              '061bc234d3c7c88c0b75f8d1703af5bfbde02cd15999e6e50dbbe31113c6f444'),
    'gpuv3': ('bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06',
              '24d14a8d7e4f5b1ffb80e68787b935464ae49ae9bcc55ee5e792f53111154f54'),
    'gpuv4': ('bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06',
              'e4dd4f27b58994a741b2f2e5eb59dec0efd322bec7fd31a2d29272e674c1fe77'),
    'cpuv3': ('bf12f92e90f61499690c32b7baf9f736bf725ea7e59f531d04a72077d3aecc06',
              '4935083700c0c404b0c0da173e79aa351aa858e2c373973dbaf90f64ccfe6dbf'),
}


@contextmanager
def reserve():
    temp = ROOT / '.local/win-draw-work'
    check(ROOT.is_relative_to('/mnt/c') and Path.cwd() == ROOT and sys.version_info[:2] == (3, 12)
          and os.environ.get('WSL_DISTRO_NAME') == 'Ubuntu' and not os.environ.get('ELISH_WIN_HOST')
          and temp == Path(os.environ['TMPDIR']) == temp.resolve(strict=True), 'C: local packaging only')
    with (DONOR / 'scripts/elish_disk.py').open('rb') as source, (SCRIPTS / 'elish_disk.py').open('rb') as local:
        for guard in (source, local):
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        PAIR['check_space']()
        yield


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Inventory:
    def __init__(self, stage):
        self.stage = stage
        self.inputs = {}
        self.components = {key: dict(path=key, scripts=[], patches=[]) for key in (KERNEL, CONFIG, ADDON, TRUST)}
        self.pending = {}

    def bind(self, path, components, expected=None):
        name = str(path.relative_to(ROOT))
        LIVE['checked_path'](ROOT, name)
        value = digest(path)
        check(expected is None or expected == value, name)
        check(self.inputs.setdefault(name, value) == value, 'input changed: ' + name)
        for key in components:
            entries = self.components[key]['patches' if name.endswith('.patch') else 'scripts']
            if name not in entries:
                entries.append(name)
        return path

    def source(self, name, expected, components, commit=None):
        path = LIVE['checked_path'](ROOT, name, file=False)
        if not name.startswith('.local/') and commit and (not path.is_file() or digest(path) != expected):
            raw = subprocess.check_output(['git', '--no-replace-objects', 'show', commit + ':' + name], cwd=ROOT)
            check(sha(raw) == expected, 'git input ' + name)
            path = ROOT / '.local/images/door-inputs' / commit / name
            LIVE['checked_path'](ROOT, path, file=False)
            if not path.exists() and self.stage:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('xb') as stream:
                    stream.write(raw)
            if not path.exists():
                self.pending[path] = len(raw)
                return None
        elif not path.exists() and name.startswith('.local/'):
            original = LIVE['checked_path'](DONOR, name)
            check(digest(original) == expected, name)
            if not self.stage:
                self.pending[path] = original.stat().st_size
                return original
            path.parent.mkdir(parents=True, exist_ok=True)
            with original.open('rb') as source, path.open('xb') as output:
                shutil.copyfileobj(source, output)
        return self.bind(path, components, expected)

    def verify(self):
        check(not self.pending, 'incomplete local inventory')
        for name, value in self.inputs.items():
            check(digest(LIVE['checked_path'](ROOT, name)) == value, name)


def collect(inventory):
    folders = {}
    for tag, records in PINS.items():
        for filename, value in records.items():
            keys = {LEDGER: (KERNEL, CONFIG), SERVICE: (ADDON, TRUST), BASE: inventory.components}[tag]
            file = inventory.source(f'.local/images/{tag}/{filename}', value, keys)
            if filename.endswith('.manifest.json'):
                folders[tag] = file.parent
    folder = folders[SERVICE]
    doc = read(folder / (SERVICE + '.manifest.json'))
    recipe = tomllib.loads((folder / 'release-recipe.toml').read_text())
    check(len(doc['inputs']) == 200 and recipe['input'] == {key: dict(path=key, sha256=value)
          for key, value in doc['inputs'].items()}, 'service inventory')
    previous = read(folder / 'invariants-receipt.json')
    check(not previous['blocks'] and previous['verified_patch_count'] == previous['closed_inventory_count'] == 95
          and previous['candidate_sha256'] == doc['image_sha256'] and previous['recipe_sha256'] == PINS[SERVICE]['release-recipe.toml'],
          'service provenance')
    for name, value in doc['inputs'].items():
        inventory.source(name, value, (ADDON, TRUST), doc['commit'])
    kernel = folders[LEDGER]
    proof = read(kernel / (LEDGER + '.xnu.json'))
    check(proof['kernel_sha256'] == PINS[LEDGER]['kernel.macho'] and proof['image_sha256'] == PINS[LEDGER][LEDGER + '-debug-hil.img']
          and proof['common_order_matches'] and len(proof['patches']) == 81, 'kernel provenance')
    sources = (kernel / (LEDGER + '.source.sha256')).read_text().splitlines()
    check(len(sources) == 337 and watchdog.SOURCE_SHA + '  drivers/ElishUfs/ElishUfs.cpp' in sources, 'R45 source')
    sums = (kernel / 'inputs.sha256').read_text().splitlines()
    check(len(sums) == 30 and watchdog.PATCH_SHA + '  ' + Path(watchdog.PATCH).name in sums, 'R45 patch')
    patches = recipe['component'][KERNEL]['patches']
    by_name = {Path(name).name: name for name in patches if not name.startswith('.local/')}
    by_name.update({Path(watchdog.PATCH).name: watchdog.PATCH, 'elish-gpu-application.patch': 'scripts/wsl/patches/elish-gpu-application.patch'})
    for line in sums:
        value, short = line.split('  ')
        name = by_name.get(short, ('scripts/' if short in ('elish_disk.py', 'elish_status_gate.py') else 'scripts/wsl/') + short)
        inventory.source(name, value, (KERNEL, CONFIG), '4d737c0b0ecf9af61513289153eac9f9b245ffa3')
    for name in patches:
        if name not in by_name.values():
            inventory.source(name, doc['inputs'][name], (KERNEL,))
    if not inventory.pending:
        kernel_patches = inventory.components[KERNEL]['patches']
        check(len(kernel_patches) == 96 and {row['sha256'] for row in proof['patches']} <=
              {inventory.inputs[name] for name in kernel_patches}, 'ordered XNU coverage')
    return folders, recipe


def graphics(inventory, mode, experiment):
    check(experiment in BUILDS and mode in ('offset', experiment), 'unpaired graphics mode')
    index = int(mode == experiment)
    labels = (door_slotmask.LABELS if experiment == 'slotmask'
              else door_trusted.LABELS if experiment == 'unsafeoff'
              else door_fp16.LABELS if experiment == 'fp16'
              else door_batch1.LABELS if experiment == 'batch1' else REPLAY['PAIRS'][experiment])
    folder = REPLAY['WORK'] / labels[index]
    keys = (ADDON, TRUST)
    record = read(inventory.bind(folder / 'build.json', keys, BUILDS[experiment][index]))
    check(record['mode'] == mode, 'graphics mode')
    for name, value in record['inputs'].items():
        inventory.bind(ROOT / name, keys, value)
    bundle = folder / 'NativeAdrenoMetal.bundle'
    for name, value in record['files'].items():
        inventory.bind(bundle / name, keys, value)
    policy = read(inventory.bind(ROOT / 'tools/adrenoprobed/hotupdate-policy.json', keys))
    package = folder / 'offline-package'
    for name in ('manifest.json', 'manifest.sig', 'payload.tar.gz', 'receipt.json'):
        inventory.bind(package / name, keys)
    REPLAY['package'](package, record, policy)
    check(PAIR['verify_metal'](bundle) == (record['main'], record['driver']), 'graphics signatures')
    order, _, driver = REPLAY['PROFILE']['configuration']('offset')
    if mode == 'slotmask':
        order['translator'].append(ROOT / door_slotmask.PATCH)
    elif mode == 'unsafeoff':
        order['translator'].append(ROOT / door_trusted.PATCH)
    elif mode == 'fp16':
        order['translator'].extend(ROOT / patch for patch in door_fp16.PATCHES)
    elif mode == 'batch1':
        order['metal'].append(ROOT / door_batch1.METAL_PATCH)
        order['translator'].append(ROOT / door_batch1.RUST_PATCH)
    elif mode == experiment:
        order['metal'].append(ROOT / PAIR['EXPERIMENTS'][mode])
    rust, = [name for name in record['inputs'] if name.endswith('/sources.json')]
    REPLAY['PROFILE']['verify_order'](order, record, read(ROOT / rust))
    check(driver.items() <= record['inputs'].items(), 'Turnip inputs')
    ordered = [str(path.relative_to(ROOT)) for group in order.values() for path in group]
    for key in keys:
        entries = inventory.components[key]['patches']
        entries[:] = [name for name in entries if name not in ordered] + ordered
    return record, bundle
