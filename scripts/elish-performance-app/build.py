import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tarfile

src = Path(__file__).resolve().parent
root = src.parents[1]
sys.path.insert(0,str(root/'scripts/elish-hotupdate'))
import common

out = root / '.local/scene-app'
guard = root / 'scripts/elish_disk.py'
parser = argparse.ArgumentParser()
parser.add_argument('sdk', nargs='?', type=Path)
parser.add_argument('--verify-host', action='store_true')
parser.add_argument('--verify-service', action='store_true')
parser.add_argument('--output',type=Path)
parser.add_argument('--version',default='1.0')
parser.add_argument('--build',default='1')
parser.add_argument('--app-only',action='store_true')
parser.add_argument('--require-bootstrap', action='store_true')
args = parser.parse_args()
common.parse_version(args.version)
common.parse_version(args.build)
if args.app_only and (not args.output or args.require_bootstrap or args.verify_service or args.verify_host):
    parser.error('单独构建应用需要独立输出目录，不能同时构建服务')
if args.output:
    out = args.output.resolve()
    if not out.is_relative_to(root / '.local') or out.exists():
        parser.error('需要指定 .local 下的新构建目录')
lock = guard.open()
fcntl.flock(lock, fcntl.LOCK_EX)
bootstrap = src / 'Bootstrap.mm'
if args.require_bootstrap and not bootstrap.is_file():
    sys.exit('缺少 Bootstrap.mm')
extra = [bootstrap] if bootstrap.is_file() else []
bootstrap_sha = hashlib.sha256(bootstrap.read_bytes()).hexdigest() if extra else None
peak = 6 if args.app_only else 70
reservation = subprocess.check_output([sys.executable, '-B', guard, '--dry-run', '--peak-mib', str(peak)])
quota = json.loads(reservation)
if quota['blocked_by'] or not quota['quotas']['mac']['allowed']:
    sys.exit('磁盘预检未通过')
print(quota['quotas']['mac'], flush=True)
work = out / 'work'
work.mkdir(exist_ok=True, parents=True)
os.environ.update(TMPDIR=str(work), TMP=str(work), TEMP=str(work), COPYFILE_DISABLE='1')
(out / 'disk.json').write_bytes(reservation)
sdk = args.sdk
if not sdk:
    sdk, = (root / '.local/elish-display/mac-gpu-addon/sdks').glob('*.sdk')
name = 'ElishPerformance'
app = out / (name + '.app')
app.mkdir(exist_ok=True)
uti = 'local.elish.performance.recording'
info = dict(
    CFBundleName=name, CFBundleIdentifier='local.elish.Performance', CFBundleDisplayName='帧率监测',
    CFBundleExecutable=name, CFBundleShortVersionString=args.version, CFBundleVersion=args.build,
    CFBundlePackageType='APPL', CFBundleSupportedPlatforms=['iPhoneOS'], CFBundleDevelopmentRegion='zh_CN',
    MinimumOSVersion='17.0', UIDeviceFamily=[2], LSRequiresIPhoneOS=True, UILaunchScreen={},
    DTPlatformName='iphoneos', DTSDKName=plistlib.loads((sdk / 'SDKSettings.plist').read_bytes())['CanonicalName'],
    UIFileSharingEnabled=True, LSSupportsOpeningDocumentsInPlace=True,
    UISupportsDocumentBrowser=False, UIUserInterfaceStyle='Dark',
    UTExportedTypeDeclarations=[dict(UTTypeIdentifier=uti, UTTypeDescription='帧率监测记录',
                                     UTTypeConformsTo=['public.data', 'public.content'],
                                     UTTypeTagSpecification={'public.filename-extension': ['elishperf']})],
    CFBundleDocumentTypes=[dict(CFBundleTypeName='帧率监测记录', CFBundleTypeRole='Viewer',
                                LSHandlerRank='Owner', LSItemContentTypes=[uti])],
    UISupportedInterfaceOrientations=['UIInterfaceOrientation' + s for s in
                                      ['Portrait', 'PortraitUpsideDown', 'LandscapeRight', 'LandscapeLeft']],
    UIApplicationSceneManifest=dict(UIApplicationSupportsMultipleScenes=False, UISceneConfigurations={
        'UIWindowSceneSessionRoleApplication': [dict(UISceneConfigurationName='Performance',
                                                     UISceneDelegateClassName='EPScene')]}))
clang = ['/Library/Developer/CommandLineTools/usr/bin/clang', '-fobjc-arc', '-fblocks', '-O2',
         '-Wall', '-Wextra', '-Werror', '-Wno-deprecated-declarations', '-framework', 'Foundation']
if args.verify_host:
    host = work / 'capture'
    subprocess.run([*clang, '-isysroot', '/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk',
                    src / 'host.m', src / 'EPRecorder.m', '-o', host], check=True)
    capture = Path(subprocess.check_output([host, work], text=True).strip())
    print('macOS', capture, flush=True)
    subprocess.run([sys.executable, '-B', src / 'verify.py', capture], check=True)
icons = ['Icon-76', 'Icon-83.5']
info['CFBundleIcons~ipad'] = {'CFBundlePrimaryIcon': {'CFBundleIconFiles': icons}}
os.environ['MAGICK_TEMPORARY_PATH'] = str(work)
subprocess.run(['sips', '-s', 'format', 'png', src / 'Icon.svg', '--out', work / 'Icon.png'], check=True)
for icon, width in zip(icons, [152, 167], strict=True):
    subprocess.run(['magick', work / 'Icon.png', '-resize', str(width), '-strip',
                    'PNG24:' + str(app / (icon + '@2x~ipad.png'))], check=True)
    image = app / (icon + '@2x~ipad.png')
    actual = subprocess.check_output(['magick', 'identify', '-format', '%w %h %k', image], text=True)
    w, h, colors = map(int, actual.split())
    if (w, h) != (width, width) or colors < 16:
        sys.exit(f'图标尺寸或颜色异常 {actual}')
frameworks = ['UIKit', 'QuartzCore', 'CoreGraphics', 'Metal', 'UniformTypeIdentifiers', 'AVFAudio']
subprocess.run([*clang, '-target', 'arm64-apple-ios17.0', '-isysroot', sdk.resolve(),
                *[arg for fw in frameworks for arg in ['-framework', fw]],
                *sorted(src.glob('EP*.m')), src / 'EPTextureResidency.mm', src / 'main.m', '-lc++', '-larchive', '-o', app / name], check=True)
(app / 'Info.plist').write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))
def sign(path, identifier, grants):
    plist = out / (identifier + '.entitlements.plist')
    plist.write_bytes(plistlib.dumps(grants))
    subprocess.run(['codesign', '--force', '--sign', '-', '--identifier', identifier, '--pagesize', '4096',
                    '--timestamp=none', '--entitlements', plist, '--generate-entitlement-der', path], check=True)
    subprocess.run(['codesign', '--verify', '--strict', '--verbose=2', path], check=True)
    actual = plistlib.loads(subprocess.check_output(['codesign', '-d', '--entitlements', '-', '--xml', path]))
    if actual != grants or any(type(actual[key]) is not type(grant) for key, grant in grants.items()):
        sys.exit('签名权限读回不一致')
    details = subprocess.check_output(['codesign', '-dvvvv', path], stderr=subprocess.STDOUT, text=True)
    cdhash, = (line.removeprefix('CDHash=') for line in details.splitlines() if line.startswith('CDHash='))
    if len(bytes.fromhex(cdhash)) != 20 or 'Page size=4096' not in details.splitlines():
        sys.exit('签名页或 CDHash 异常')
    return cdhash


service = 'local.elish.performanced'
if f'#define EP_SERVICE "{service}"' not in (src / 'EPTransport.h').read_text().splitlines():
    sys.exit('XPC 服务名称不一致')
app_hash = sign(app, info['CFBundleIdentifier'], {
    'platform-application': True,
    'com.apple.security.exception.mach-lookup.global-name': [service],
    'com.apple.security.ts.opengl-or-metal': True,
    'com.apple.springboard.disablecompatibilitymode.forever': True,
})
if args.app_only:
    print(app,app_hash,common.sha256_file(app/name))
    sys.exit(0)
policy = common.load_policy()
authorization = out/'ElishPerformance.receipt'
authorization.write_bytes(common.factory_receipt(app,work,policy))
label = service
daemon = out / 'elish-performanced'
program = '/private/var/ngpu/bin/elish-performanced'
if f'#define EP_DAEMON "{program}"' not in (src / 'Monitor.h').read_text().splitlines():
    sys.exit('自检程序路径与 launchd 路径不一致')
abi = src.parent / 'wsl/performance/ElishPerformance.h'
abi_hash = hashlib.sha256(abi.read_bytes()).hexdigest()
flags = [*clang, '-target', 'arm64-apple-ios17.0', '-isysroot', sdk.resolve(), '-fstack-protector-strong']
recorder = work / 'EPRecorder.o'
subprocess.run([*flags, '-Wno-unused-command-line-argument', '-c', src / 'EPRecorder.m', '-o', recorder], check=True)
key = common.verify_key_policy(common.DEFAULT_KEY,policy)
signed_grants = subprocess.check_output(['codesign', '-d', '--entitlements', '-', '--xml', app])
grant_bytes = plistlib.dumps(plistlib.loads(signed_grants), fmt=plistlib.FMT_BINARY)
subprocess.run([*flags, '-std=c++17', '-DEP_OWNER_KEY=' + ','.join(map(str,key)),
                '-DEP_SIGNED_GRANTS=' + ','.join(map(str, grant_bytes)),
                '-DEP_BOOTSTRAP=' + str(len(extra)), *extra, src / 'AppContainer.mm', src / 'Collector.mm', src / 'Sessions.mm',
                src / 'Foreground.mm', src / 'Overlay.mm', '-framework', 'QuartzCore',
                '-framework', 'CoreGraphics', '-framework', 'CoreText', '-framework', 'Security',
                src / 'Daemon.mm', recorder, '-framework', 'CoreFoundation', '-framework', 'IOKit',
                '-lc++', '-Wl,-dead_strip', '-o', daemon], check=True)
daemon_hash = sign(daemon, label, {
    'platform-application': True,
    'com.apple.private.security.no-container': True,
    'com.apple.private.security.storage.AppBundles': True,
    'com.apple.security.iokit-user-client-class': ['AGXDeviceUserClient'],
    'com.apple.springboard.frontmostapplication': True,
    'com.apple.frontboardservices.display-layout-monitor': True,
    'com.apple.runningboard.process-state': True,
    'com.apple.QuartzCore.displayable-context': True,
    'com.apple.private.coreservices.can-register-install-results': True,
    'com.apple.private.coreservices.canmaplsdatabase': True,
    'com.apple.private.MobileContainerManager.allowed': True,
    'com.apple.private.MobileContainerManager.otherIdLookup': True,
})
job = out / (label + '.plist')
startup = 'com.apple.springboard.finishedstartup'
events = {'com.apple.notifyd.matching': {startup: {'Notification': startup}}}
job.write_bytes(plistlib.dumps(dict(Label=label, ProgramArguments=[program], UserName='root',
                                    EnablePressuredExit=False, POSIXSpawnType='Interactive', ThrottleInterval=5,
                                    LaunchEvents=events, MachServices={service: True},
                                    StandardErrorPath='/private/var/run/elish-performance.stderr')))
subprocess.run(['plutil', '-lint', job], check=True)
if (hashlib.sha256(bootstrap.read_bytes()).hexdigest() if bootstrap.is_file() else None) != bootstrap_sha:
    sys.exit('注册模块在构建期间已改变')
if hashlib.sha256(abi.read_bytes()).hexdigest() != abi_hash:
    sys.exit('内核接口在构建期间已改变')
archive = out / (name + '.tar')
files = {name, 'Info.plist', '_CodeSignature/CodeResources'}
files.update(icon + '@2x~ipad.png' for icon in icons)
if {str(p.relative_to(app)) for p in app.rglob('*') if p.is_file()} != files:
    sys.exit('应用资源清单不一致')
with tarfile.open(archive, 'w', format=tarfile.USTAR_FORMAT) as bundle:
    def owned(entry):
        entry.uid = entry.gid = 0
        entry.mtime = 0
        entry.uname, entry.gname = 'root', 'wheel'
        entry.mode = 0o755 if entry.isdir() or entry.name == app.name + '/' + name else 0o644
        return entry
    bundle.add(app, arcname=app.name, filter=owned)
with tarfile.open(archive) as bundle:
    for item in files:
        member = bundle.getmember(app.name + '/' + item)
        if not member.isfile() or bundle.extractfile(member).read() != (app / item).read_bytes():
            sys.exit('归档读回不一致')
        if item == name and not member.mode & 0o111:
            sys.exit('缺少执行权限')
system = out / 'ElishPerformanceService.tar'
with tarfile.open(system, 'w', format=tarfile.USTAR_FORMAT) as bundle:
    for file, path, mode in [(daemon, program[1:], 0o755), (job, 'System/Library/LaunchDaemons/' + job.name, 0o644)]:
        entry = bundle.gettarinfo(str(file), arcname=path)
        entry.uid = entry.gid = 0
        entry.mtime = 0
        entry.uname, entry.gname, entry.mode = 'root', 'wheel', mode
        with file.open('rb') as stream:
            bundle.addfile(entry, stream)
with tarfile.open(system) as bundle:
    packed = plistlib.loads(bundle.extractfile('System/Library/LaunchDaemons/' + job.name).read())
    if (packed['ProgramArguments'] != [program] or packed['LaunchEvents'] != events or packed.get('RunAtLoad')
            or packed.get('KeepAlive') or packed['MachServices'] != {service: True}
            or packed['POSIXSpawnType'] != 'Interactive' or packed['UserName'] != 'root' or packed['EnablePressuredExit'] is not False
            or 'ProcessType' in packed or bundle.getmember(program[1:]).mode != 0o755):
        sys.exit('服务归档启动配置不一致')
    for member in bundle.getmembers():
        if bundle.extractfile(member).read() != (out / Path(member.name).name).read_bytes():
            sys.exit('服务归档读回不一致')
receipt = dict(bootstrap_sha256=bootstrap_sha, abi_sha256=abi_hash, app_cdhash=app_hash, daemon_cdhash=daemon_hash,
               application_authority='elish-owner-receipt/1',owner_key_id=policy['owner_key']['key_id'],sha256={})
for path in (app / name, archive, daemon, job, system, authorization):
    receipt['sha256'][str(path.relative_to(out))] = hashlib.sha256(path.read_bytes()).hexdigest()
    print(path, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
(out / 'build.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(subprocess.check_output(['du', '-sk', out], text=True))

if args.verify_service:
    host = work / 'capture-service'
    mac = [*clang, '-isysroot', '/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk']
    obj = work / 'HostRecorder.o'
    subprocess.run([*mac, '-Wno-unused-command-line-argument', '-c', src / 'EPRecorder.m', '-o', obj], check=True)
    subprocess.run([*mac, '-std=c++17', src / 'ServiceCapture.mm', src / 'Collector.mm', src / 'Sessions.mm', obj,
                    '-lc++', '-framework', 'CoreFoundation', '-framework', 'IOKit', '-o', host], check=True)
    print('Mac 本机服务录制，63 秒内不发送客户端请求', flush=True)
    path = Path(subprocess.check_output([host, work], text=True).strip())
    print('macOS service', path, flush=True)
    subprocess.run([sys.executable, '-B', src / 'verify.py', path], check=True)
