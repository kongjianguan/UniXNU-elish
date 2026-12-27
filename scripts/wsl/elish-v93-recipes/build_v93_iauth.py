#!/usr/bin/env python3
"""Build UniXNU Elish v92 iAuth full suite:
  1. libelish_appleid.dylib (v91 unified + opt-in BanGDream profiler gated on /private/var/tmp/.elish-frame-trace)
  2. idroid-anisetted (v91 monotonic Apple HTTP Date clock anchor)
  3. idroid-fairplayd (v92: adds ElishRegisterIAuthApp() MCM + LaunchServices auto-installer
     for /private/var/ngpu/apps/AppleAuthImporter.app + `register-app` CLI verb)
  4. AppleAuthImporter.app (iAuth UIKit app patched for iPadOS 17.7.11 Elish:
     - LSMinimumSystemVersion / MinimumOSVersion = 17.0, UIDeviceFamily = [1, 2], all 4 orientations
     - In-process file browser includes iCloud 云盘, 我的 iPad, iAuth 文稿, /private/var/tmp
     - Native UIDocumentPickerViewController ("从「文件」/ iCloud 云盘选择…") for seamless iCloud Drive import
     - "Open in iAuth" / Share sheet support for .fpauth files)
"""
import hashlib
from pathlib import Path
import plistlib
import shutil
import subprocess

REPO = Path('/mnt/c/Users/he/.config/alma/scratch/UniXNU-elish')
SDK = REPO / '.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk'
IAUTH = Path('/mnt/c/Users/he/.gemini/antigravity-cli/brain/64877d48-a6ac-4afa-bae0-a7f5d08b750f/scratch/tiann-iauth')
WORK = Path('/home/misaka/iauth-work')
DEPS = WORK / 'deps'
BUILD = WORK / 'build'
SHIMS = BUILD / 'shims'
OUT = REPO / '.local/win-draw-work/iauth-01'
CLANG = '/usr/bin/clang-20'
CLANGXX = '/usr/bin/clang++-20'

VERSION = (IAUTH / 'DEBIAN/control').read_text(encoding='utf-8')
VER = next((l.split(':', 1)[1].strip() for l in VERSION.splitlines() if l.startswith('Version:')), '0.6.0')


def replace_once(txt: str, old: str, new: str, label: str) -> str:
    n = txt.count(old)
    assert n == 1, f'Mismatch ({n}) for {label}'
    return txt.replace(old, new, 1)


def rewrite_elish_paths(text: str) -> str:
    text = text.replace('\r\n', '\n')
    text = text.replace('/var/jb/var/db/idroid-auth', '/private/var/hakios_sapd/idroid-auth')
    text = text.replace('/var/jb/tmp/', '/private/var/tmp/')
    text = text.replace('/var/jb/usr/libexec/', '/private/var/ngpu/bin/')
    text = text.replace('mkdir("/var/jb/var", 0755);', 'mkdir("/private/var/hakios_sapd", 0755);')
    text = text.replace('mkdir("/var/jb/var/db", 0755);', 'mkdir("/private/var/hakios_sapd/idroid-auth", 0755);')
    return text


# ---------------------------------------------------------------------------
# 1. Build idroid-anisetted + libelish_appleid.dylib (with opt-in profiler gate)
# ---------------------------------------------------------------------------
print('==> Step 1: Generating opt-in v92 build_iauth_v92_core.py from v92-prof...', flush=True)
prof_script = REPO / 'scripts/wsl/elish-v92-prof-recipes/build_iauth_v92_prof.py'
core_src = prof_script.read_text(encoding='utf-8')
core_src = replace_once(
    core_src,
    '  const char* p = getprogname();\n  if (!p || strcmp(p, "BanGDream") != 0) return;',
    '  const char* p = getprogname();\n  if (!p || strcmp(p, "BanGDream") != 0) return;\n'
    '  if (access("/private/var/tmp/.elish-frame-trace", F_OK) != 0) return;',
    'opt-in gate for BanGDream profiler',
)
core_src = core_src.replace('ELISH_APPLEID_DYLIB_V92_PROF_OK', 'ELISH_APPLEID_DYLIB_V92_OK')
core_py = BUILD / 'build_iauth_v92_core.py'
core_py.write_text(core_src, encoding='utf-8')
subprocess.run(['/usr/bin/python3.12', str(core_py)], check=True)


# ---------------------------------------------------------------------------
# 2. Build idroid-fairplayd with ElishRegisterIAuthApp() auto-installer
# ---------------------------------------------------------------------------
print('==> Step 2: Building idroid-fairplayd with ElishRegisterIAuthApp()...', flush=True)
fp_src = rewrite_elish_paths((IAUTH / 'src/idroid_fairplayd.mm').read_text(encoding='utf-8'))

app_reg_code = r'''
// ============================================================================
// UniXNU Elish v92: Auto-install & register /private/var/ngpu/apps/AppleAuthImporter.app
// via MobileContainerManager + LaunchServices (identical to ElishPerformance.app pattern).
// ============================================================================
#include <dlfcn.h>
#include <notify.h>
#include <objc/runtime.h>
#include <sys/stdio.h>

@protocol ElishMCMAppContainer <NSObject>
+ (instancetype)containerWithIdentifier:(NSString *)identifier createIfNecessary:(BOOL)create
                                 existed:(BOOL *)existed error:(NSError **)error;
- (NSURL *)url;
- (NSString *)identifier;
@end

@protocol ElishLSAppProxy <NSObject>
+ (instancetype)applicationProxyForIdentifier:(NSString *)identifier;
- (NSString *)bundleIdentifier;
- (NSURL *)bundleURL;
@end

@protocol ElishLSWorkspace <NSObject>
+ (id)defaultWorkspace;
- (BOOL)registerApplicationDictionary:(NSDictionary *)info;
@end

namespace {

static NSString *const kIAuthBundleId = @"dev.idroid.ext.appleauth.importer";
static NSString *const kIAuthAppName = @"AppleAuthImporter.app";
static NSString *const kIAuthExecName = @"AppleAuthImporter";
static NSString *const kIAuthSourceDir = @"/private/var/ngpu/apps/AppleAuthImporter.app";

static bool elish_files_equal(NSString *a, NSString *b) {
  NSData *da = [NSData dataWithContentsOfFile:a];
  NSData *db = [NSData dataWithContentsOfFile:b];
  return da.length > 0 && db.length == da.length && [da isEqualToData:db];
}

static bool elish_copy_bundle_tree(NSString *srcDir, NSString *dstDir) {
  NSFileManager *fm = [NSFileManager defaultManager];
  if (mkdir(dstDir.fileSystemRepresentation, 0755) != 0 && errno != EEXIST) return false;
  chmod(dstDir.fileSystemRepresentation, 0755);
  chown(dstDir.fileSystemRepresentation, 0, 0);

  NSArray<NSString *> *items = [fm contentsOfDirectoryAtPath:srcDir error:nil];
  if (!items.count) return false;
  for (NSString *item in items) {
    if ([item hasPrefix:@"."] && ![item isEqualToString:@"_CodeSignature"]) continue;
    NSString *srcPath = [srcDir stringByAppendingPathComponent:item];
    NSString *dstPath = [dstDir stringByAppendingPathComponent:item];
    struct stat st{};
    if (lstat(srcPath.fileSystemRepresentation, &st) != 0) return false;
    if (S_ISDIR(st.st_mode)) {
      if (!elish_copy_bundle_tree(srcPath, dstPath)) return false;
    } else if (S_ISREG(st.st_mode)) {
      NSData *data = [NSData dataWithContentsOfFile:srcPath];
      if (!data) return false;
      if (![data writeToFile:dstPath options:NSDataWritingWithoutOverwriting error:nil]) return false;
      mode_t mode = [item isEqualToString:kIAuthExecName] ? 0755 : 0644;
      chmod(dstPath.fileSystemRepresentation, mode);
      chown(dstPath.fileSystemRepresentation, 0, 0);
    }
  }
  return true;
}

static int elish_register_iauth_app_once() {
  @autoreleasepool {
    struct stat srcSt{};
    if (lstat(kIAuthSourceDir.fileSystemRepresentation, &srcSt) != 0 || !S_ISDIR(srcSt.st_mode)) {
      return ENOENT;
    }
    static dispatch_once_t once;
    dispatch_once(&once, ^{
      dlopen("/System/Library/PrivateFrameworks/MobileContainerManager.framework/MobileContainerManager", RTLD_LAZY);
      dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices", RTLD_LAZY);
      dlopen("/System/Library/Frameworks/MobileCoreServices.framework/MobileCoreServices", RTLD_LAZY);
    });

    Class<ElishMCMAppContainer> bundleCls = NSClassFromString(@"MCMAppContainer");
    Class<ElishMCMAppContainer> dataCls = NSClassFromString(@"MCMAppDataContainer");
    Class<ElishLSWorkspace> wsCls = NSClassFromString(@"LSApplicationWorkspace");
    Class<ElishLSAppProxy> proxyCls = NSClassFromString(@"LSApplicationProxy");
    if (!bundleCls || !dataCls || !wsCls || !proxyCls) {
      return ENOSYS;
    }

    NSError *err = nil;
    BOOL existed = NO;
    id<ElishMCMAppContainer> bundleCont =
        [bundleCls containerWithIdentifier:kIAuthBundleId createIfNecessary:YES existed:&existed error:&err];
    NSString *bundleRoot = bundleCont.url.path;
    if (!bundleRoot.length) {
      logf("APPREG MCMAppContainer failed err=%ld %s", (long)err.code,
           err.localizedDescription.UTF8String ?: "");
      return err ? (int)err.code : EAGAIN;
    }
    // Normalize /var -> /private/var if needed
    char realRoot[PATH_MAX];
    if (realpath(bundleRoot.fileSystemRepresentation, realRoot)) {
      bundleRoot = [NSString stringWithUTF8String:realRoot];
    }

    NSString *destApp = [bundleRoot stringByAppendingPathComponent:kIAuthAppName];
    bool needCopy = true;
    struct stat dstSt{};
    bool dstExists = (lstat(destApp.fileSystemRepresentation, &dstSt) == 0 && S_ISDIR(dstSt.st_mode));
    if (dstExists) {
      bool sameBin = elish_files_equal([kIAuthSourceDir stringByAppendingPathComponent:kIAuthExecName],
                                       [destApp stringByAppendingPathComponent:kIAuthExecName]);
      bool samePlist = elish_files_equal([kIAuthSourceDir stringByAppendingPathComponent:@"Info.plist"],
                                         [destApp stringByAppendingPathComponent:@"Info.plist"]);
      bool sameRes = elish_files_equal([kIAuthSourceDir stringByAppendingPathComponent:@"_CodeSignature/CodeResources"],
                                       [destApp stringByAppendingPathComponent:@"_CodeSignature/CodeResources"]);
      if (sameBin && samePlist && sameRes) {
        needCopy = false;
      }
    }

    if (needCopy) {
      char tmpl[PATH_MAX];
      snprintf(tmpl, sizeof(tmpl), "%s/.iauth-stage.XXXXXX", bundleRoot.fileSystemRepresentation);
      if (!mkdtemp(tmpl)) {
        logf("APPREG mkdtemp failed errno=%d", errno);
        return errno;
      }
      NSString *stageParent = [NSString stringWithUTF8String:tmpl];
      NSString *stageApp = [stageParent stringByAppendingPathComponent:kIAuthAppName];
      bool ok = elish_copy_bundle_tree(kIAuthSourceDir, stageApp);
      int rc = ok ? 0 : EIO;
      if (!rc) {
        if (renamex_np(stageApp.fileSystemRepresentation, destApp.fileSystemRepresentation,
                       dstExists ? RENAME_SWAP : RENAME_EXCL) != 0) {
          rc = errno;
          logf("APPREG renamex_np failed errno=%d", rc);
        }
      }
      [[NSFileManager defaultManager] removeItemAtPath:stageParent error:nil];
      if (rc) return rc;
      logf("APPREG staged bundle -> %s", destApp.UTF8String);
    }

    err = nil;
    existed = NO;
    id<ElishMCMAppContainer> dataCont =
        [dataCls containerWithIdentifier:kIAuthBundleId createIfNecessary:YES existed:&existed error:&err];
    NSString *dataPath = dataCont.url.path;
    if (!dataPath.length) {
      logf("APPREG MCMAppDataContainer failed err=%ld", (long)err.code);
      return err ? (int)err.code : EAGAIN;
    }
    char realData[PATH_MAX];
    if (realpath(dataPath.fileSystemRepresentation, realData)) {
      dataPath = [NSString stringWithUTF8String:realData];
    }

    // Check if LaunchServices already points to destApp and we didn't update the bundle
    if (!needCopy) {
      id<ElishLSAppProxy> proxy = [proxyCls applicationProxyForIdentifier:kIAuthBundleId];
      NSString *regPath = proxy.bundleURL.path;
      if ([proxy.bundleIdentifier isEqualToString:kIAuthBundleId] && regPath.length) {
        char realReg[PATH_MAX];
        if (realpath(regPath.fileSystemRepresentation, realReg) &&
            strcmp(realReg, destApp.fileSystemRepresentation) == 0) {
          logf("APPREG already registered path=%s", destApp.UTF8String);
          return 0;
        }
      }
    }

    id<ElishLSWorkspace> ws = [wsCls defaultWorkspace];
    if (!ws) return EAGAIN;

    NSDictionary *grants = @{
      @"platform-application": @YES,
      @"com.apple.private.security.no-sandbox": @YES,
      @"com.apple.private.security.storage.MobileDocuments": @YES,
      @"com.apple.springboard.disablecompatibilitymode.forever": @YES,
    };
    NSDictionary *info = @{
      @"ApplicationType": @"User",
      @"CFBundleIdentifier": kIAuthBundleId,
      @"CodeInfoIdentifier": kIAuthBundleId,
      @"Entitlements": grants,
      @"IsContainerized": @YES,
      @"CompatibilityState": @0,
      @"IsDeletable": @NO,
      @"Path": destApp,
      @"Container": dataPath,
      @"BundleContainer": bundleRoot,
      @"SequenceNumber": @0,
      @"IsDemotedPlaceholder": @NO,
      @"LSInstallType": @1,
      @"_LSBundlePath": destApp,
    };

    if (![ws registerApplicationDictionary:info]) {
      logf("APPREG registerApplicationDictionary returned NO");
      return EIO;
    }

    id<ElishLSAppProxy> proxy = [proxyCls applicationProxyForIdentifier:kIAuthBundleId];
    logf("APPREG OK bundle=%s data=%s ls_url=%s",
         destApp.UTF8String, dataPath.UTF8String,
         proxy.bundleURL.path.UTF8String ?: "(nil)");
    return 0;
  }
}

static std::atomic<bool> g_appreg_done{false};

static void elish_try_register_iauth_once() {
  if (g_appreg_done.load()) return;
  int rc = elish_register_iauth_app_once();
  if (rc == 0) {
    g_appreg_done.store(true);
  }
}

static void elish_start_iauth_app_registrar() {
  // Trigger cleanly when SpringBoard finishes startup (zero early-boot containermanagerd contention)
  int token = 0;
  notify_register_dispatch("com.apple.springboard.finishedstartup", &token,
                           dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^(int) {
                             elish_try_register_iauth_once();
                           });

  // Fallback after 50s in case SpringBoard finishedstartup already fired before notify registration
  std::thread([] {
    sleep(50);
    for (int attempt = 0; attempt < 15 && !g_stop.load() && !g_appreg_done.load(); ++attempt) {
      int rc = elish_register_iauth_app_once();
      if (rc == 0) {
        g_appreg_done.store(true);
        break;
      }
      if (rc == ENOENT) {
        logf("APPREG source bundle missing: %s", kIAuthSourceDir.UTF8String);
        break;
      }
      sleep(5);
    }
  }).detach();
}


// ============================================================================
// UniXNU Elish v93: Self-raise Jetsam memory limit (2048 MB non-fatal) via
// memorystatus_control(MEMORYSTATUS_CMD_SET_MEMLIMIT_PROPERTIES) so downloading
// and decrypting 3.6GB+ App Store IPAs (e.g. Genshin Impact) never hits the
// default 6 MB Daemon.Override.Global hard Jetsam limit!
// ============================================================================
#include <sys/syscall.h>

typedef struct {
  int32_t memlimit_active;
  uint32_t memlimit_active_attr;
  int32_t memlimit_inactive;
  uint32_t memlimit_inactive_attr;
} elish_memlimit_props_t;

static void elish_raise_jetsam_limit(int32_t limit_mb) {
  typedef int (*ms_ctl_fn)(uint32_t, int32_t, uint32_t, void*, size_t);
  ms_ctl_fn fn = reinterpret_cast<ms_ctl_fn>(dlsym(RTLD_DEFAULT, "memorystatus_control"));
  auto call_ms = [&](uint32_t cmd, void* buf, size_t sz) -> int {
    if (fn) return fn(cmd, getpid(), 0, buf, sz);
    return static_cast<int>(syscall(SYS_memorystatus_control, cmd, getpid(), 0, buf, sz));
  };
  elish_memlimit_props_t before{}, after{}, req{};
  (void)call_ms(8 /*GET_MEMLIMIT_PROPERTIES*/, &before, sizeof(before));
  req.memlimit_active = limit_mb;
  req.memlimit_active_attr = 0;    // non-fatal
  req.memlimit_inactive = limit_mb;
  req.memlimit_inactive_attr = 0;  // non-fatal
  int rc = call_ms(7 /*SET_MEMLIMIT_PROPERTIES*/, &req, sizeof(req));
  int err_saved = (rc != 0) ? errno : 0;
  (void)call_ms(8 /*GET_MEMLIMIT_PROPERTIES*/, &after, sizeof(after));
  logf("MEMLIM before=(act=%d,inact=%d,attr=%u/%u) after=(act=%d,inact=%d,attr=%u/%u) rc=%d errno=%d",
       before.memlimit_active, before.memlimit_inactive,
       before.memlimit_active_attr, before.memlimit_inactive_attr,
       after.memlimit_active, after.memlimit_inactive,
       after.memlimit_active_attr, after.memlimit_inactive_attr,
       rc, err_saved);
}

static void elish_cleanup_stale_cfnetwork_tmps() {
  DIR* d = opendir("/private/var/tmp");
  if (!d) return;
  struct dirent* de = nullptr;
  while ((de = readdir(d)) != nullptr) {
    if (strncmp(de->d_name, "CFNetworkDownload_", 18) == 0) {
      std::string p = std::string("/private/var/tmp/") + de->d_name;
      if (unlink(p.c_str()) == 0) {
        logf("CLEAN  removed stale %s", p.c_str());
      }
    }
  }
  closedir(d);
}

}  // namespace
'''

fp_src = replace_once(
    fp_src,
    'int main(int argc, char** argv) {',
    app_reg_code + '\nint main(int argc, char** argv) {',
    'idroid_fairplayd insert ElishRegisterIAuthApp',
)
fp_src = replace_once(
    fp_src,
    '      logf("READY  listening on http://127.0.0.1:%u", g_port);',
    '      elish_raise_jetsam_limit(2048);\n      elish_cleanup_stale_cfnetwork_tmps();\n      logf("READY  listening on http://127.0.0.1:%u", g_port);\n      elish_start_iauth_app_registrar();',
    'idroid_fairplayd start registrar thread on serve',
)
fp_src = replace_once(
    fp_src,
    '    } else if (pos[0] == "erase") {',
    '    } else if (pos[0] == "register-app") {\n'
    '      int rc = elish_register_iauth_app_once();\n'
    '      printf("register-app rc=%d\\n", rc);\n'
    '      log_close();\n'
    '      return rc == 0 ? 0 : 1;\n'
    '    } else if (pos[0] == "erase") {',
    'idroid_fairplayd add register-app CLI verb',
)

fp_mm = BUILD / 'src/idroid_fairplayd_elish.mm'
fp_mm.write_text(fp_src, encoding='utf-8')
fp_out = OUT / 'idroid-fairplayd'
subprocess.run([
    CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-std=c++20', '-O2', '-fobjc-arc', '-Wall', '-Wextra', '-Wno-unused-function',
    f'-DIDROID_PKG_VERSION="{VER}"',
    '-I', str(DEPS / 'iOSStore/app/src/main/cpp'),
    '-framework', 'Foundation', '-lz', '-lpthread',
    str(fp_mm),
    str(BUILD / 'lib/libipa_fairplay_ios.a'),
    str(BUILD / 'lib/libipa_nac_ios.a'),
    '-o', str(fp_out),
], check=True)
print(f'ELISH_FAIRPLAYD_V93_OK size={fp_out.stat().st_size} sha256={hashlib.sha256(fp_out.read_bytes()).hexdigest()}', flush=True)


# ---------------------------------------------------------------------------
# 3. Build AppleAuthImporter.app (iAuth UIKit app for iPadOS 17.7.11 Elish)
# ---------------------------------------------------------------------------
print('==> Step 3: Building AppleAuthImporter.app (iAuth v0.6.0 for iPadOS 17.7.11)...', flush=True)
imp_src = (IAUTH / 'src/idroid_importer.m').read_text(encoding='utf-8').replace('\r\n', '\n')

# 3a. Import UniformTypeIdentifiers for UIDocumentPickerViewController
imp_src = replace_once(
    imp_src,
    '#import <UIKit/UIKit.h>',
    '#import <UIKit/UIKit.h>\n#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>',
    'importer import UTType',
)

# 3b. Add iCloud Drive + iPad naming + /private/var/tmp paths in IDroidDiscoverLocations
imp_src = replace_once(
    imp_src,
    '  NSString *localStorage = IDroidFindLocalStoragePath();\n'
    '  if (localStorage.length) {\n'
    '    addLocation(@"我的 iPhone", @"“文件” App 本地目录 / Safari 下载", localStorage, @"iphone", NO, NO);\n'
    '  }\n\n'
    '  NSString *appDocs = NSSearchPathForDirectoriesInDomains(NSDocumentDirectory, NSUserDomainMask, YES).firstObject;\n'
    '  addLocation(@"iAuth 文稿", @"“文件” App → 我的 iPhone → iAuth", appDocs, @"folder.badge.person.crop", YES, NO);\n'
    '  addLocation(@"iDroid 共享目录", @"/var/mobile/Media/iDroidShare", @"/private/var/mobile/Media/iDroidShare",\n'
    '              @"arrow.left.arrow.right.square", NO, NO);\n'
    '  addLocation(@"下载", @"/var/mobile/Downloads", @"/private/var/mobile/Downloads", @"arrow.down.circle", NO, NO);\n'
    '  addLocation(@"个人文稿", @"/var/mobile/Documents", @"/private/var/mobile/Documents", @"doc.on.doc", NO, NO);\n'
    '  addLocation(@"临时目录 (/var/jb/tmp)", @"/var/jb/tmp", @"/var/jb/tmp", @"terminal", NO, YES);\n'
    '  addLocation(@"系统临时目录 (/tmp)", @"/private/tmp", @"/private/tmp", @"folder", NO, YES);',
    '  addLocation(@"iCloud 云盘", @"“文件” App → iCloud 云盘",\n'
    '              @"/private/var/mobile/Library/Mobile Documents/com~apple~CloudDocs", @"icloud.fill", NO, NO);\n\n'
    '  NSString *localStorage = IDroidFindLocalStoragePath();\n'
    '  if (localStorage.length) {\n'
    '    addLocation(@"我的 iPad", @"“文件” App 本地目录 / Safari 下载", localStorage, @"ipad", NO, NO);\n'
    '  }\n\n'
    '  NSString *appDocs = NSSearchPathForDirectoriesInDomains(NSDocumentDirectory, NSUserDomainMask, YES).firstObject;\n'
    '  addLocation(@"iAuth 文稿", @"“文件” App → 我的 iPad → iAuth", appDocs, @"folder.badge.person.crop", YES, NO);\n'
    '  addLocation(@"下载", @"/var/mobile/Downloads", @"/private/var/mobile/Downloads", @"arrow.down.circle", NO, NO);\n'
    '  addLocation(@"个人文稿", @"/var/mobile/Documents", @"/private/var/mobile/Documents", @"doc.on.doc", NO, NO);\n'
    '  addLocation(@"临时目录 (/private/var/tmp)", @"/private/var/tmp", @"/private/var/tmp", @"terminal", NO, YES);\n'
    '  addLocation(@"系统临时目录 (/tmp)", @"/private/tmp", @"/private/tmp", @"folder", NO, YES);',
    'importer discover locations for iPad + iCloud Drive',
)

# 3c. Update UI copy strings ("我的 iPhone" -> "我的 iPad", "/var/jb/tmp" -> "/private/var/tmp", "iDroid" -> "UniXNU Elish")
imp_src = imp_src.replace('“文件 → 我的 iPhone”或“我的 iPhone → iAuth”', '“文件 → iCloud 云盘 / 我的 iPad”或“我的 iPad → iAuth”')
imp_src = imp_src.replace('/var/jb/tmp/authorization.fpauth', '/private/var/tmp/authorization.fpauth')
imp_src = imp_src.replace('请确认已安装并重启 iDroid。', '请确认 idroid-fairplayd 服务正在运行。')
imp_src = imp_src.replace('若刚安装本包，请先重启 iDroid。', '可点击“刷新状态”重试，或重启平板。')

# 3d. Add native UIDocumentPickerViewController ("从「文件」/ iCloud 云盘选择…") in IDroidFileBrowserViewController
imp_src = replace_once(
    imp_src,
    '@interface IDroidFileBrowserViewController : UITableViewController',
    '@interface IDroidFileBrowserViewController : UITableViewController <UIDocumentPickerDelegate>',
    'browser add UIDocumentPickerDelegate conformance',
)
imp_src = replace_once(
    imp_src,
    '  if (section == 0) return self.candidates.count > 0 ? (NSInteger)self.candidates.count : 1;\n'
    '  if (section == 1) return (NSInteger)self.locations.count;\n'
    '  return 1;',
    '  if (section == 0) return self.candidates.count > 0 ? (NSInteger)self.candidates.count : 1;\n'
    '  if (section == 1) return (NSInteger)self.locations.count;\n'
    '  return 2;',
    'browser section 2 has 2 rows (system picker + manual path)',
)
imp_src = replace_once(
    imp_src,
    '  cell.textLabel.text = @"手动输入文件路径…";\n'
    '  cell.detailTextLabel.text = @"例如 /private/var/tmp/authorization.fpauth";\n'
    '  cell.detailTextLabel.textColor = [UIColor secondaryLabelColor];\n'
    '  cell.imageView.image = [UIImage systemImageNamed:@"pencil.and.ellipsis.rectangle"];\n'
    '  cell.imageView.tintColor = [UIColor systemBlueColor];\n'
    '  cell.accessoryType = UITableViewCellAccessoryNone;\n'
    '  return cell;',
    '  if (indexPath.row == 0) {\n'
    '    cell.textLabel.text = @"从“文件”/ iCloud 云盘选择…";\n'
    '    cell.detailTextLabel.text = @"调用系统文件选择器浏览 iCloud 云盘或本地目录";\n'
    '    cell.detailTextLabel.textColor = [UIColor secondaryLabelColor];\n'
    '    cell.imageView.image = [UIImage systemImageNamed:@"icloud.and.arrow.down"];\n'
    '    cell.imageView.tintColor = [UIColor systemBlueColor];\n'
    '    cell.accessoryType = UITableViewCellAccessoryDisclosureIndicator;\n'
    '    return cell;\n'
    '  }\n'
    '  cell.textLabel.text = @"手动输入文件路径…";\n'
    '  cell.detailTextLabel.text = @"例如 /private/var/tmp/authorization.fpauth";\n'
    '  cell.detailTextLabel.textColor = [UIColor secondaryLabelColor];\n'
    '  cell.imageView.image = [UIImage systemImageNamed:@"pencil.and.ellipsis.rectangle"];\n'
    '  cell.imageView.tintColor = [UIColor systemBlueColor];\n'
    '  cell.accessoryType = UITableViewCellAccessoryNone;\n'
    '  return cell;',
    'browser render system picker row',
)
imp_src = replace_once(
    imp_src,
    '  [self promptManualPath];\n}',
    '  if (indexPath.row == 0) {\n'
    '    [self presentSystemDocumentPicker];\n'
    '    return;\n'
    '  }\n'
    '  [self promptManualPath];\n'
    '}\n\n'
    '- (void)presentSystemDocumentPicker {\n'
    '  UIDocumentPickerViewController *picker =\n'
    '      [[UIDocumentPickerViewController alloc] initForOpeningContentTypes:@[UTTypeItem] asCopy:YES];\n'
    '  picker.delegate = self;\n'
    '  picker.allowsMultipleSelection = NO;\n'
    '  [self presentViewController:picker animated:YES completion:nil];\n'
    '}\n\n'
    '- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {\n'
    '  (void)controller;\n'
    '  NSURL *url = urls.firstObject;\n'
    '  if (!url) return;\n'
    '  IDroidFilePickHandler handler = self.pickHandler;\n'
    '  UIViewController *presenter = self.navigationController ?: self;\n'
    '  [presenter dismissViewControllerAnimated:YES completion:^{\n'
    '    if (handler) handler(url);\n'
    '  }];\n'
    '}',
    'browser wire UIDocumentPickerViewController',
)

imp_m = BUILD / 'src/idroid_importer_elish.m'
imp_m.write_text(imp_src, encoding='utf-8')

app_out = OUT / 'AppleAuthImporter.app'
if app_out.exists():
    shutil.rmtree(app_out)
app_out.mkdir(parents=True)

# Copy icons and PkgInfo from tiann-iauth bundle template
tpl_app = IAUTH / 'pkg/var/jb/Applications/AppleAuthImporter.app'
for item in sorted(tpl_app.iterdir()):
    if item.name == 'Info.plist':
        continue
    if item.is_file():
        shutil.copy2(item, app_out / item.name)

# Compile AppleAuthImporter executable for arm64 iPadOS 17.0
bin_out = app_out / 'AppleAuthImporter'
subprocess.run([
    CLANG, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-fobjc-arc', '-O2', '-Wall', '-Wextra',
    '-framework', 'UIKit', '-framework', 'Foundation', '-framework', 'UniformTypeIdentifiers',
    str(imp_m),
    '-o', str(bin_out),
], check=True)
bin_out.chmod(0o755)

# Patch Info.plist for iPadOS 17.7.11 (21H461)
info = plistlib.loads((tpl_app / 'Info.plist').read_bytes())
all_orientations = [
    'UIInterfaceOrientationPortrait',
    'UIInterfaceOrientationPortraitUpsideDown',
    'UIInterfaceOrientationLandscapeLeft',
    'UIInterfaceOrientationLandscapeRight',
]
info['CFBundleShortVersionString'] = VER
info['CFBundleVersion'] = VER
info['LSMinimumSystemVersion'] = '17.0'
info['MinimumOSVersion'] = '17.0'
info['UIDeviceFamily'] = [1, 2]
info['CFBundleSupportedPlatforms'] = ['iPhoneOS']
info['DTPlatformName'] = 'iphoneos'
info['DTSDKName'] = 'iphoneos17.5'
info['UISupportedInterfaceOrientations'] = all_orientations
info['UISupportedInterfaceOrientations~ipad'] = all_orientations
info['CFBundleIcons~ipad'] = info['CFBundleIcons']
(app_out / 'Info.plist').write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))

print(f'ELISH_IAUTH_APP_V92_OK bin_size={bin_out.stat().st_size} files={len(list(app_out.iterdir()))} sha256={hashlib.sha256(bin_out.read_bytes()).hexdigest()}', flush=True)
