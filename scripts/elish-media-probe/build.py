import os
import plistlib
import subprocess
import sys
import tarfile
from pathlib import Path

src = Path(__file__).resolve().parent
root = src.parents[1]
out = root / '.local/elish-media-probe'
sdk = Path(sys.argv[1]).resolve()
name = 'ElishMediaProbe'
app = out / (name + '.app')
app.mkdir(parents=True, exist_ok=True)
work = out / 'work'
work.mkdir(exist_ok=True)
os.environ['TMPDIR'] = str(work)

info = {
    'CFBundleName': name,
    'CFBundleIdentifier': 'local.elish.MediaProbe',
    'CFBundleDisplayName': 'Elish Media',
    'CFBundleExecutable': name,
    'CFBundleShortVersionString': '1.0',
    'CFBundleVersion': '1',
    'CFBundlePackageType': 'APPL',
    'CFBundleSupportedPlatforms': ['iPhoneOS'],
    'MinimumOSVersion': '17.0',
    'UIDeviceFamily': [2],
    'LSRequiresIPhoneOS': True,
    'UILaunchScreen': {},
    'CADisableMinimumFrameDurationOnPhone': True,
    'UISupportedInterfaceOrientations': ['UIInterfaceOrientationPortrait', 'UIInterfaceOrientationLandscapeLeft',
                                         'UIInterfaceOrientationLandscapeRight', 'UIInterfaceOrientationPortraitUpsideDown'],
    'UIApplicationSceneManifest': {
        'UIApplicationSupportsMultipleScenes': False,
        'UISceneConfigurations': {'UIWindowSceneSessionRoleApplication': [
            {'UISceneConfigurationName': 'Probe', 'UISceneDelegateClassName': 'ProbeScene'}]},
    },
}
(app / 'Info.plist').write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))
for codec, encoder, tag in [('avc', 'libx264', 'avc1'), ('hevc', 'libx265', 'hvc1')]:
    for width, height in [(1920, 1080), (3840, 2160)]:
        dest = app / f'{codec}-{height}.mp4'
        if dest.exists() and dest.stat().st_mtime > Path(__file__).stat().st_mtime:
            continue
        video = f'color=c=0x10283b:size={width}x{height}:rate=24:duration=1.5'
        test = f'testsrc2=size=320x180:rate=24:duration=1.5'
        filters = '[0:v]drawgrid=w=120:h=120:t=3:c=0x275874[grid];[grid][1:v]overlay=x=(W-w)*t/1.5:y=(H-h)/2'
        extra = ['-x265-params', 'log-level=error:pools=3'] if codec == 'hevc' else []
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', video, '-f', 'lavfi', '-i', test,
                        '-filter_complex', filters, '-an', '-vcodec', encoder, '-pix_fmt', 'yuv420p', '-threads', '4',
                        '-preset', 'veryfast', '-crf', '26', '-bf', '0', '-g', '24', '-tag:v', tag, *extra,
                        '-movflags', 'faststart', work / dest.name], check=True)
        (work / dest.name).replace(dest)

frameworks = ['Foundation', 'UIKit', 'QuartzCore', 'AVFoundation', 'CoreMedia', 'CoreVideo', 'VideoToolbox', 'CoreGraphics']
subprocess.run(['/Library/Developer/CommandLineTools/usr/bin/clang', '-target', 'arm64-apple-ios17.0',
                '-isysroot', sdk, '-fobjc-arc', '-O2', '-Wall', '-Wextra', '-Werror', '-Wno-deprecated-declarations',
                *[arg for fw in frameworks for arg in ['-framework', fw]], src / 'main.m', '-o', app / name], check=True)
subprocess.run(['codesign', '--force', '--sign', '-', '--pagesize', '4096', '--timestamp=none', app], check=True)
subprocess.run(['codesign', '--verify', '--strict', app], check=True)
archive = out / 'ElishMediaProbe.tar.gz'
with tarfile.open(archive, 'w:gz', format=tarfile.USTAR_FORMAT) as bundle:
    bundle.add(app, arcname=app.name)
print(archive, archive.stat().st_size)
