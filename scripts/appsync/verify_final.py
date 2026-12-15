import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--runtime-report', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    report = json.loads(args.runtime_report.read_text())
    app = manifest.get('appsync', {})
    size = args.image.stat().st_size
    image_sha = sha(args.image)
    if size > 204472320 or size != manifest['image_bytes'] or image_sha != manifest['image_sha256']:
        raise SystemExit('pulled image differs from the manifest')
    if manifest.get('tag') != args.image.name.removesuffix('-appsync-debug-hil.img'):
        raise SystemExit('image name differs from manifest tag')
    if report.get('schema') != 'unixnu-appsync-runtime-v1' or report.get('build') != '21H461':
        raise SystemExit('runtime report is not the 21H461 AppSync build')
    if sha(args.runtime_report) != app.get('runtime_report_sha256'):
        raise SystemExit('runtime report differs from the manifest')
    tokens = manifest.get('args', [])
    if 'appsync=1' not in tokens or 'gpu-addon=1' not in tokens:
        raise SystemExit('required boot arguments are missing')
    cdhashes = app.get('trust_cdhashes', [])
    signed = sorted({entry['cdhash'] for entry in report.get('signed_files', {}).values()})
    if cdhashes != signed or cdhashes != report.get('trust_cdhashes', []):
        raise SystemExit('trust CDHash list differs from signed files')
    addon_entries = app.get('appsync_addon_entries', {})
    payload_files = report.get('payload_files', {})
    if set(addon_entries) != set(payload_files) or any(
            addon_entries[name] != {'mode': value['mode'], 'sha256': value['sha256'], 'bytes': value['bytes']}
            for name, value in payload_files.items()):
        raise SystemExit('AppSync addon entries differ from runtime files')
    if not app.get('trust_original_module_sha256') or len(app.get('trust_module_sha256', '')) != 64:
        raise SystemExit('trust module description is incomplete')
    readback = app.get('verification', {})
    if readback.get('image_sha256') != image_sha or readback.get('trust_entries_added') != len(cdhashes):
        raise SystemExit('WSL payload readback does not match the pulled image')
    checks = {
        'image_sha256_matches_manifest': True,
        'image_size_within_195mib': True,
        'runtime_report_matches_manifest': True,
        'boot_args_appsync_and_gpu': True,
        'trust_cdhashes_match_signed_files': True,
        'appsync_addon_matches_runtime_report': True,
        'wsl_payload_readback_recorded': True,
    }
    result = {
        'image': str(args.image.resolve()),
        'image_sha256': image_sha,
        'image_bytes': size,
        'runtime_report_sha256': app['runtime_report_sha256'],
        'runtime_files': len(payload_files),
        'trust_entries_added': len(cdhashes),
        'trust_module_appended': bool(app.get('trust_module_appended')),
        'wsl_readback': readback,
        'checks': checks,
    }
    if args.output:
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps(result, indent=2, sort_keys=True))
