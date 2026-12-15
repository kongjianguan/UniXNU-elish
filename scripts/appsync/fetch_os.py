import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
BUILD = '21H461'
IPADOS = '17.7.11'
DEVICE = 'iPad7,1'
IPSW_URL = ('https://updates.cdn-apple.com/2025SpringFCS/fullrestores/122-77166/'
            'DCA6CFE8-90E9-4B92-880D-3DE171798E40/iPad_Pro_HFR_17.7.11_21H461_Restore.ipsw')
DMG = '044-76040-038.dmg'
DMG_SHA256 = '3f99b859c9728379110b66657c7b15285bcb1925ad8b5726542e2cdcf8b1028d'
OS_VERSION_SHA256 = '154896a8472c28ad361274eea6cbf8c979f6a9de246843db83b8720e4b94bf4f'
TREE_SHA256 = '5cbd7d3f3f629848c3800853f1d983b474eabd840544e2a2746b6f782bf2941c'
PATTERN = ('^(/usr/libexec/installd|/System/Library/CoreServices/SystemVersion\\.plist|'
           '/System/Library/CoreServices/SpringBoard\\.app/.*|'
           '/System/Library/PrivateFrameworks/MobileInstallation\\.framework/XPCServices/'
           'com\\.apple\\.MobileInstallationHelperService\\.xpc/.*)$')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def tree_digest(root):
    digest = hashlib.sha256()
    files = sorted(path for path in Path(root).rglob('*') if path.is_file())
    for path in files:
        mode = path.stat().st_mode & 0o777
        relative = path.relative_to(root).as_posix()
        digest.update(f'{relative}\0{mode:o}\0{sha(path)}\n'.encode())
    return len(files), digest.hexdigest()


def verify(root):
    root = Path(root)
    version = plistlib.loads((root / 'System/Library/CoreServices/SystemVersion.plist').read_bytes())
    if (version.get('ProductBuildVersion'), version.get('ProductVersion')) != (BUILD, IPADOS):
        raise ValueError('OS fragment is not iPadOS 17.7.11 21H461')
    if sha(root / 'System/Library/CoreServices/SystemVersion.plist') != OS_VERSION_SHA256:
        raise ValueError('SystemVersion.plist digest mismatch')
    count, digest = tree_digest(root)
    if (count, digest) != (44, TREE_SHA256):
        raise ValueError(f'OS fragment differs: {count} files, {digest}')
    return {'files': count, 'tree_sha256': digest, 'system_version_sha256': OS_VERSION_SHA256,
            'ipsw_url': IPSW_URL, 'dmg': DMG, 'expected_dmg_sha256': DMG_SHA256, 'device': DEVICE}


def fetch(ipsw, output):
    output = Path(output).resolve()
    if output.exists():
        return verify(output)
    help_text = subprocess.run([str(ipsw), 'extract', '--help'], capture_output=True, text=True)
    if help_text.returncode or '--ranged' not in help_text.stdout + help_text.stderr:
        raise RuntimeError('ipsw 3.1.762 or newer with --ranged is required')
    version = subprocess.run([str(ipsw), 'version'], capture_output=True, text=True, check=True).stdout.strip()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='fetch-', dir=output.parent) as temporary:
        result = subprocess.run([
            str(ipsw), 'extract', '--remote', '--files', '--ranged', '--ranged-dmg', 'fs',
            '--device', DEVICE, '--pattern', PATTERN, '--output', temporary, IPSW_URL,
        ], capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stdout[-4000:] + result.stderr[-4000:])
        candidate = Path(temporary) / f'{BUILD}__{DEVICE}'
        report = verify(candidate)
        candidate.rename(output)
    report['ipsw_version'] = version
    (output.parent / (output.name + '.source.json')).write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--ipsw', default='ipsw')
    parser.add_argument('--output', type=Path, default=REPO / f'.local/appsync-os/{BUILD}__{DEVICE}')
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    report = verify(args.output) if args.verify_only else fetch(args.ipsw, args.output)
    print(json.dumps(report, indent=2, sort_keys=True))
