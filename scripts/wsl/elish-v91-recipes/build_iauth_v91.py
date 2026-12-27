#!/usr/bin/env python3
"""Build v90 unified idroid-anisetted + libelish_appleid.dylib combining:
1. ALL v89 fixes:
   - idroid-anisetted monotonic CLOCK_MONOTONIC Apple HTTP Date anchor (immune to timed jumps)
     + 90s boot probe + on-demand pre-OTP sync.
   - Coalesced nat_erase / nat_sync reprovisioning (mutex + condvar + 120s cooldown + 12s grace).
   - AIASSession additionalHeaders & cpd Client-Time / TimeZone / Locale alignment.
2. ALL v87 iPadOS 17.7.11 (21H461) App Store + iCloud fixes (accidentally dropped in v89!):
   - Block fmflocatord + fmfd FindMy renewal storms in accountsd.
   - Re-enable BRAccountNotificationPlugin on UniXNU Elish native APFS (iCloud Drive / bird).
   - Add bird, cloudphotod, assetsd, photolibraryd, mstreamd, remindd, dataaccessd, com.apple.sbd,
     ProtectedCloudKeySyncing to kAuthProcs[] and g_wants_icloud_align.
   - Hook NSURLSession + C2Session for *.icloud.com(.cn) Mac identity header alignment & tracing.
   - Hook iPadOS 17 AMSURLSession 4-arg (dataTaskWithRequest:signpostID:activity:completionHandler:),
     2-arg (dataTaskWithRequest:completionHandler:), and 1-arg (dataTaskWithRequest:) so:
       * POST auth.itunes.apple.com/auth/v1/native -> /auth/v1/native/fast + MacAppStore (dt:1)
       * POST *-buy.itunes.apple.com/WebObjects/MZBuy.woa/wa/buyProduct -> MacAppStore (dt:1)
       * Configurator auth bootstrap & buyProduct fallback fire properly for iOS-only apps.
   - Hook iPadOS 17 AppInstallDownloadTask -main for offline FairPlay IPA decrypt via idroid-fairplayd.
   - Adreno 650 CAMetalLayer pixel-format guard.
3. NEW v90 fix:
   - Add "Preferences" to kStoreProcs[] and host_wants_store_trace so Settings -> Media & Purchases
     -> View Account gets AMSURLSession /auth/v1/native->fast, AMSDevice.deviceGUID, AMSMescal SAP-200,
     dt:1, and FairPlay guards (AMSAnisette remains skipped in Preferences via !g_is_preferences).
"""
import hashlib
from pathlib import Path
import subprocess

REPO = Path('/mnt/c/Users/he/.config/alma/scratch/UniXNU-elish')
SDK = REPO / '.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk'
IAUTH = Path('/mnt/c/Users/he/.gemini/antigravity-cli/brain/64877d48-a6ac-4afa-bae0-a7f5d08b750f/scratch/tiann-iauth')
WORK = Path('/home/misaka/iauth-work')
DEPS = WORK / 'deps'
BUILD = WORK / 'build'
SHIMS = BUILD / 'shims'
OUT = REPO / '.local/win-draw-work/iauth-01'
CLANGXX = '/usr/bin/clang++-20'
AA_DIR = DEPS / 'apple-auth'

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
# 1. Keep v89 monotonic-clock idroid-anisetted (rebuild cleanly to ensure sync)
# ---------------------------------------------------------------------------
an_src = rewrite_elish_paths((IAUTH / 'src/idroid_anisetted.mm').read_text(encoding='utf-8'))

clock_helpers = r'''
#include <CoreFoundation/CoreFoundation.h>

// --- v89l/v90: Monotonic Apple HTTP Date clock anchor (immune to timed settimeofday jumps!) ---
static std::mutex g_clock_mu;
static int64_t g_apple_anchor_utc = 0;
static int64_t g_apple_anchor_mono = 0;
static std::atomic<int64_t> g_apple_probe_last_mono{0};

static int64_t monotonic_sec() {
  struct timespec ts{};
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return static_cast<int64_t>(ts.tv_sec);
}

static time_t effective_apple_now() {
  time_t local_now = time(nullptr);
  int64_t anchor_utc = 0;
  int64_t anchor_mono = 0;
  {
    std::lock_guard<std::mutex> lk(g_clock_mu);
    anchor_utc = g_apple_anchor_utc;
    anchor_mono = g_apple_anchor_mono;
  }
  if (anchor_utc <= 0) return local_now;
  int64_t anchored = anchor_utc + (monotonic_sec() - anchor_mono);
  int64_t diff = anchored - static_cast<int64_t>(local_now);
  if (diff >= -60 && diff <= 60) return local_now;
  return static_cast<time_t>(anchored);
}

static void note_apple_http_date_header(NSHTTPURLResponse* hr) {
  if (!hr) return;
  NSString* ageStr = [hr valueForHTTPHeaderField:@"Age"];
  if ([ageStr isKindOfClass:[NSString class]] && ageStr.integerValue > 5) return;
  NSString* dateStr = [hr valueForHTTPHeaderField:@"Date"];
  if (![dateStr isKindOfClass:[NSString class]] || dateStr.length < 20) return;
  struct tm tm_utc{};
  const char* cstr = dateStr.UTF8String;
  if (!cstr) return;
  if (!strptime(cstr, "%a, %d %b %Y %H:%M:%S GMT", &tm_utc)) return;
  time_t server_utc = timegm(&tm_utc);
  if (server_utc < 1700000000) return;
  time_t local_now = time(nullptr);
  int64_t diff = static_cast<int64_t>(server_utc) - static_cast<int64_t>(local_now);
  if (diff < -600) return;
  int64_t mono_now = monotonic_sec();
  bool log_it = false;
  {
    std::lock_guard<std::mutex> lk(g_clock_mu);
    if (g_apple_anchor_utc > 0) {
      int64_t cur_est = g_apple_anchor_utc + (mono_now - g_apple_anchor_mono);
      if (static_cast<int64_t>(server_utc) < cur_est - 120) return;
      if (llabs(static_cast<int64_t>(server_utc) - cur_est) > 30) log_it = true;
    } else {
      log_it = true;
    }
    g_apple_anchor_utc = static_cast<int64_t>(server_utc);
    g_apple_anchor_mono = mono_now;
  }
  if (log_it) {
    logf("CLOCK  Apple HTTP Date=%s local=%lld diff=%+lld s anchor_utc=%lld",
         cstr, static_cast<long long>(local_now), static_cast<long long>(diff),
         static_cast<long long>(server_utc));
  }
}

static void ensure_apple_clock_synced_quick();
'''

an_src = replace_once(
    an_src,
    'NSData* sync_https_request(NSString* method, NSString* urlStr, NSDictionary<NSString*, NSString*>* headers,',
    clock_helpers + '\nNSData* sync_https_request(NSString* method, NSString* urlStr, NSDictionary<NSString*, NSString*>* headers,',
    'idroid_anisetted insert clock helpers',
)
an_src = replace_once(
    an_src,
    '          if ([response isKindOfClass:[NSHTTPURLResponse class]]) {\n'
    '            status = static_cast<long>([(NSHTTPURLResponse*)response statusCode]);\n'
    '          }',
    '          if ([response isKindOfClass:[NSHTTPURLResponse class]]) {\n'
    '            NSHTTPURLResponse* hr = (NSHTTPURLResponse*)response;\n'
    '            status = static_cast<long>(hr.statusCode);\n'
    '            note_apple_http_date_header(hr);\n'
    '          }',
    'idroid_anisetted sync_https_request note Date',
)
an_src = replace_once(
    an_src,
    '          if ([response isKindOfClass:[NSHTTPURLResponse class]]) {\n'
    '            NSHTTPURLResponse* hr = (NSHTTPURLResponse*)response;\n'
    '            res.status = static_cast<long>(hr.statusCode);',
    '          if ([response isKindOfClass:[NSHTTPURLResponse class]]) {\n'
    '            NSHTTPURLResponse* hr = (NSHTTPURLResponse*)response;\n'
    '            res.status = static_cast<long>(hr.statusCode);\n'
    '            note_apple_http_date_header(hr);',
    'idroid_anisetted sync_https_request_ex note Date',
)

old_otp = '    time_t now = time(nullptr);\n    std::string otp;\n    std::string mid;'
assert an_src.count(old_otp) == 2, f'Expected 2 otp time sites, got {an_src.count(old_otp)}'
an_src = an_src.replace(old_otp, old_otp.replace('time(nullptr)', 'effective_apple_now()'))
for old_t, label in [
    ('    time_t now = time(nullptr);\n    std::string ctime = utc_iso8601(now);\n    return @{', 'gsa_headers_locked time'),
    ('          hw_, static_cast<uint32_t>(time(nullptr)), apple_auth::ProfilePlatform::mac);', 'provision_gsa_locked time'),
    ('          hw_, static_cast<uint32_t>(time(nullptr)), apple_auth::ProfileKind::store);', 'provision_store_locked time'),
]:
    an_src = replace_once(an_src, old_t, old_t.replace('time(nullptr)', 'effective_apple_now()'), label)

an_src = replace_once(
    an_src,
    '  NSDictionary* get_gsa_anisette(bool force_reprovision, std::string* err_out) {\n    std::lock_guard<std::mutex> lk(mu_);',
    '  NSDictionary* get_gsa_anisette(bool force_reprovision, std::string* err_out) {\n'
    '    ensure_apple_clock_synced_quick();\n'
    '    std::lock_guard<std::mutex> lk(mu_);',
    'idroid_anisetted ensure clock before GSA OTP',
)
an_src = replace_once(
    an_src,
    'bool is_apple_store_host(NSString* host) {',
    'static void ensure_apple_clock_synced_quick() {\n'
    '  { std::lock_guard<std::mutex> lk(g_clock_mu); if (g_apple_anchor_utc > 0) return; }\n'
    '  int64_t mono_now = monotonic_sec();\n'
    '  int64_t prev = g_apple_probe_last_mono.load(std::memory_order_acquire);\n'
    '  if (prev > 0 && (mono_now - prev) < 4) return;\n'
    '  if (!g_apple_probe_last_mono.compare_exchange_strong(prev, mono_now, std::memory_order_acq_rel)) return;\n'
    '  long st = 0;\n'
    '  std::string herr;\n'
    '  (void)sync_https_request(@"HEAD", @"https://gsa.apple.com/grandslam/GsService2/lookup", @{@"Cache-Control": @"no-cache"}, nil, &st, &herr);\n'
    '}\n\n'
    'bool is_apple_store_host(NSString* host) {',
    'idroid_anisetted define ensure_apple_clock_synced_quick',
)
an_src = replace_once(
    an_src,
    '    logf("READY  listening on http://127.0.0.1:%u", port);',
    '    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{\n'
    '      for (int attempt = 0; attempt < 45; ++attempt) {\n'
    '        { std::lock_guard<std::mutex> lk(g_clock_mu); if (g_apple_anchor_utc > 0) break; }\n'
    '        long st = 0;\n'
    '        std::string herr;\n'
    '        (void)sync_https_request(@"HEAD", @"https://gsa.apple.com/grandslam/GsService2/lookup", @{@"Cache-Control": @"no-cache"}, nil, &st, &herr);\n'
    '        if (st > 0) break;\n'
    '        sleep(2);\n'
    '      }\n'
    '    });\n'
    '    logf("READY  listening on http://127.0.0.1:%u", port);',
    'idroid_anisetted boot Apple Date probe',
)

an_mm = BUILD / 'src/idroid_anisetted.mm'
an_mm.write_text(an_src, encoding='utf-8')
an_bin = OUT / 'idroid-anisetted'
lib_aa = BUILD / 'lib/libapple_auth.a'
lib_mbed_x509 = BUILD / 'lib/libmbedx509.a'
lib_mbed_crypto = BUILD / 'lib/libmbedcrypto.a'

print('==> LD idroid-anisetted (v90)...', flush=True)
subprocess.run([
    CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-std=c++20', '-O2', '-fobjc-arc', '-DAPPLE_AUTH_STATIC_DEFINE',
    f'-DIDROID_PKG_VERSION="{VER}"',
    f'-I{BUILD / "include"}', f'-I{AA_DIR / "include"}',
    '-framework', 'Foundation', '-framework', 'CoreFoundation',
    str(an_mm), str(lib_aa), str(lib_mbed_x509), str(lib_mbed_crypto),
    '-o', str(an_bin),
], check=True)
print(f'IDROID_ANISETTED_V90_OK size={an_bin.stat().st_size} sha256={hashlib.sha256(an_bin.read_bytes()).hexdigest()}', flush=True)

# ---------------------------------------------------------------------------
# 2. Patch & compile libelish_appleid.dylib (FULL v87 + v89 + v90 unified!)
# ---------------------------------------------------------------------------
ac_src = rewrite_elish_paths((IAUTH / 'src/auth_compat.mm').read_text(encoding='utf-8'))

# 2a (v89): Coalesce concurrent nat_erase / nat_sync reprovisioning with 120s cooldown
old_reset_block = '''static std::atomic<int64_t> g_last_reprov_ms{0};

static bool trigger_anisette_reprovision(const char* reason) {
  int64_t now = monotonic_ms();
  int64_t prev = g_last_reprov_ms.load(std::memory_order_acquire);
  if (prev > 0 && (now - prev) < 15000LL) {
    return fetch_anisette_json(false) != nil;
  }
  if (!g_last_reprov_ms.compare_exchange_strong(prev, now, std::memory_order_acq_rel)) {
    return fetch_anisette_json(false) != nil;
  }
  NSDictionary* j = fetch_anisette_json(true);
  logf("reprovision (%s) -> ok=%d", reason, j != nil ? 1 : 0);
  return j != nil;
}

// GSA can answer a request with "provision again" (HTTP 433) or "sync" (434). AuthKit then erases or
// syncs, and sends the same request once more, for as long as it is told that this went well. If GSA
// does not take the new identity either, that never ends: hundreds of requests a minute, a new
// identity every 15 s, and a sign-in sheet that only spins. So a run of such orders gets one new
// identity, longer and longer waits, and in the end an error, which ends the request.
constexpr int64_t kResetRunGapMs = 60000;  // without an order for this long, the next one starts a run
constexpr uint32_t kResetRunMax = 6;       // orders carried out in a run, after 0, 1, 2, 4, 8, 16 s

static pthread_mutex_t g_reset_mu = PTHREAD_MUTEX_INITIALIZER;
static int64_t g_last_reset_ms = 0;
static uint32_t g_reset_run = 0;

static void answer_anisette_reset(const char* reason, void (^completion)(BOOL, NSError*)) {
  if (!completion) return;
  void (^cb)(BOOL, NSError*) = [completion copy];
  int64_t now = monotonic_ms();
  pthread_mutex_lock(&g_reset_mu);
  if (g_last_reset_ms == 0 || now - g_last_reset_ms > kResetRunGapMs) g_reset_run = 0;
  g_last_reset_ms = now;
  uint32_t run = ++g_reset_run;
  bool give_up = run > kResetRunMax;
  if (give_up) g_reset_run = 0;  // the next attempt is a new run
  pthread_mutex_unlock(&g_reset_mu);

  dispatch_queue_t q = dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0);
  if (give_up) {
    logf("%s: GSA refused the identity %u times in a row, giving up", reason, run);
    dispatch_async(q, ^{
      cb(NO, [NSError errorWithDomain:@"AKAnisetteError" code:-8004 userInfo:nil]);
    });
    return;
  }
  if (run == 1) {
    dispatch_async(q, ^{ cb(trigger_anisette_reprovision(reason) ? YES : NO, nil); });
    return;
  }
  int64_t wait_s = 1LL << (run - 2);
  logf("%s: order %u in a row, keeping the identity, retry in %lld s", reason, run,
       static_cast<long long>(wait_s));
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, wait_s * static_cast<int64_t>(NSEC_PER_SEC)), q, ^{
    cb(fetch_anisette_json(false) != nil ? YES : NO, nil);
  });
}'''

new_reset_block = '''static std::atomic<int64_t> g_last_reprov_ms{0};
static pthread_mutex_t g_reprov_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_reprov_cv = PTHREAD_COND_INITIALIZER;
static bool g_reprov_in_flight = false;
static bool g_reprov_last_ok = false;
static int64_t g_reprov_done_ms = 0;

static bool trigger_anisette_reprovision(const char* reason) {
  pthread_mutex_lock(&g_reprov_mu);
  while (g_reprov_in_flight) {
    pthread_cond_wait(&g_reprov_cv, &g_reprov_mu);
  }
  int64_t now = monotonic_ms();
  if (g_reprov_done_ms > 0 && (now - g_reprov_done_ms) < 120000LL) {
    bool ok = g_reprov_last_ok;
    pthread_mutex_unlock(&g_reprov_mu);
    return ok ? (fetch_anisette_json(false) != nil) : false;
  }
  g_reprov_in_flight = true;
  g_last_reprov_ms.store(now, std::memory_order_release);
  pthread_mutex_unlock(&g_reprov_mu);

  NSDictionary* j = fetch_anisette_json(true);
  bool ok = (j != nil);
  logf("reprovision (%s) -> ok=%d", reason, ok ? 1 : 0);

  pthread_mutex_lock(&g_reprov_mu);
  g_reprov_last_ok = ok;
  g_reprov_done_ms = monotonic_ms();
  g_reprov_in_flight = false;
  pthread_cond_broadcast(&g_reprov_cv);
  pthread_mutex_unlock(&g_reprov_mu);
  return ok;
}

constexpr int64_t kResetRunGapMs = 60000;
constexpr uint32_t kResetRunMax = 6;

static pthread_mutex_t g_reset_mu = PTHREAD_MUTEX_INITIALIZER;
static int64_t g_last_reset_ms = 0;
static uint32_t g_reset_run = 0;

static void answer_anisette_reset(const char* reason, void (^completion)(BOOL, NSError*)) {
  if (!completion) return;
  void (^cb)(BOOL, NSError*) = [completion copy];
  dispatch_queue_t q = dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0);

  pthread_mutex_lock(&g_reprov_mu);
  bool in_flight = g_reprov_in_flight;
  int64_t done_ms = g_reprov_done_ms;
  pthread_mutex_unlock(&g_reprov_mu);
  int64_t now = monotonic_ms();
  if (in_flight || (done_ms > 0 && (now - done_ms) < 12000LL)) {
    logf("%s: coalescing with %s reprovision", reason, in_flight ? "in-flight" : "recent");
    dispatch_async(q, ^{
      pthread_mutex_lock(&g_reprov_mu);
      while (g_reprov_in_flight) {
        pthread_cond_wait(&g_reprov_cv, &g_reprov_mu);
      }
      pthread_mutex_unlock(&g_reprov_mu);
      cb(fetch_anisette_json(false) != nil ? YES : NO, nil);
    });
    return;
  }

  pthread_mutex_lock(&g_reset_mu);
  if (g_last_reset_ms == 0 || now - g_last_reset_ms > kResetRunGapMs) g_reset_run = 0;
  g_last_reset_ms = now;
  uint32_t run = ++g_reset_run;
  bool give_up = run > kResetRunMax;
  if (give_up) g_reset_run = 0;
  pthread_mutex_unlock(&g_reset_mu);

  if (give_up) {
    logf("%s: GSA refused the identity %u times in a row, giving up", reason, run);
    dispatch_async(q, ^{
      cb(NO, [NSError errorWithDomain:@"AKAnisetteError" code:-8004 userInfo:nil]);
    });
    return;
  }
  if (run == 1) {
    dispatch_async(q, ^{ cb(trigger_anisette_reprovision(reason) ? YES : NO, nil); });
    return;
  }
  int64_t wait_s = 1LL << (run - 2);
  logf("%s: order %u in a row, keeping the identity, retry in %lld s", reason, run,
       static_cast<long long>(wait_s));
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, wait_s * static_cast<int64_t>(NSEC_PER_SEC)), q, ^{
    cb(fetch_anisette_json(false) != nil ? YES : NO, nil);
  });
}'''

ac_src = replace_once(ac_src, old_reset_block, new_reset_block, 'auth_compat coalesce nat_erase/reprovision')

# 2b (v89): Align Client-Time / TimeZone / Locale in AIASSession
ac_src = replace_once(
    ac_src,
    '        for (NSString* k in @[@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU", @"X-Apple-I-SRL-NO"]) {',
    '        for (NSString* k in @[@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU", @"X-Apple-I-SRL-NO", @"X-Apple-I-Client-Time", @"X-Apple-I-TimeZone", @"X-Apple-Locale"]) {',
    'auth_compat AIASSession headers align Client-Time',
)
ac_src = replace_once(
    ac_src,
    '            for (NSString* k in @[@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU"]) {',
    '            for (NSString* k in @[@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU", @"X-Apple-I-Client-Time", @"X-Apple-I-TimeZone", @"X-Apple-Locale"]) {',
    'auth_compat AIASSession cpd align Client-Time',
)

# 2c (v87): Block fmflocatord + fmfd FindMy renewal storm in accountsd
ac_src = replace_once(
    ac_src,
    '    bool is_findmy_daemon = (strstr(cstr, "findmy") != nullptr ||\n'
    '                             strstr(cstr, "searchpartyd") != nullptr);',
    '    bool is_findmy_daemon = (strstr(cstr, "findmy") != nullptr ||\n'
    '                             strstr(cstr, "fmflocatord") != nullptr ||\n'
    '                             strstr(cstr, "fmfd") != nullptr ||\n'
    '                             strstr(cstr, "searchpartyd") != nullptr);',
    'fmflocatord+fmfd renewal storm guard',
)

# 2d (v87): Keep BRAccountNotificationPlugin active on UniXNU Elish native APFS (iCloud Drive / bird)
ac_src = replace_once(
    ac_src,
    '      added += hook_method("BRAccountNotificationPlugin", "account:willChangeWithType:inStore:oldAccount:", false, (IMP)hook_br_will_change, (IMP*)&orig_br_will_change);\n'
    '      added += hook_method("BRAccountNotificationPlugin", "account:didChangeWithType:inStore:oldAccount:", false, (IMP)hook_br_did_change, (IMP*)&orig_br_did_change);',
    '      // UniXNU Elish uses native APFS: keep BRAccountNotificationPlugin active for iCloud Drive (bird)\n'
    '      (void)hook_br_will_change; (void)hook_br_did_change;',
    'enable BRAccountNotificationPlugin on native APFS',
)

# 2d2 (v91): Expand url_is_icloud_host to cover MMCS/CloudKit asset hosts (*.icloud-content.com/.cn, *.apple-cloudkit.com/.cn)
ac_src = replace_once(
    ac_src,
    '  return [host isEqualToString:@"icloud.com"] || [host hasSuffix:@".icloud.com"] ||\n'
    '         [host isEqualToString:@"icloud.com.cn"] || [host hasSuffix:@".icloud.com.cn"];',
    '  return [host isEqualToString:@"icloud.com"] || [host hasSuffix:@".icloud.com"] ||\n'
    '         [host isEqualToString:@"icloud.com.cn"] || [host hasSuffix:@".icloud.com.cn"] ||\n'
    '         [host hasSuffix:@".icloud-content.com"] || [host hasSuffix:@".icloud-content.com.cn"] ||\n'
    '         [host hasSuffix:@".apple-cloudkit.com"] || [host hasSuffix:@".apple-cloudkit.com.cn"];',
    'expand url_is_icloud_host for MMCS/CloudKit asset domains',
)

# 2e (v87 + v90): Add iCloud daemons to kAuthProcs + Preferences to kStoreProcs + host_wants_store_trace
ac_src = replace_once(
    ac_src,
    '      "identityservicesd", "familycircled",\n  };',
    '      "identityservicesd", "familycircled", "bird", "cloudphotod", "assetsd", "photolibraryd", "mstreamd", "remindd", "dataaccessd", "com.apple.sbd", "ProtectedCloudKeySyncing",\n  };',
    'add iCloud daemons to kAuthProcs',
)
ac_src = replace_once(
    ac_src,
    '      "WeatherWidget", "Stocks", "Music", "accountsd",\n  };',
    '      "WeatherWidget", "Stocks", "Music", "accountsd", "Preferences",\n  };',
    'add Preferences to kStoreProcs for Media & Purchases View Account',
)
ac_src = replace_once(
    ac_src,
    '  if (!g_is_accountsd && !g_is_appstored && !g_is_appstore && strcmp(g_proc, "amsaccountsd") != 0) {',
    '  if (!g_is_accountsd && !g_is_appstored && !g_is_appstore && !g_is_preferences && strcmp(g_proc, "amsaccountsd") != 0) {',
    'trace store requests in Preferences',
)
ac_src = replace_once(
    ac_src,
    '  g_wants_icloud_align = g_wants_aa_hooks;',
    '  g_wants_icloud_align = g_wants_aa_hooks ||\n'
    '                         strcmp(g_proc, "cloudd") == 0 ||\n'
    '                         strcmp(g_proc, "bird") == 0 ||\n'
    '                         strcmp(g_proc, "cloudphotod") == 0 ||\n'
    '                         strcmp(g_proc, "assetsd") == 0 ||\n'
    '                         strcmp(g_proc, "photolibraryd") == 0 ||\n'
    '                         strcmp(g_proc, "mstreamd") == 0 ||\n'
    '                         strcmp(g_proc, "remindd") == 0 ||\n'
    '                         strcmp(g_proc, "dataaccessd") == 0 ||\n'
    '                         strcmp(g_proc, "com.apple.sbd") == 0 ||\n'
    '                         strcmp(g_proc, "ProtectedCloudKeySyncing") == 0;',
    'enable g_wants_icloud_align for all iCloud daemons',
)

# 2f (v87): iCloud NSURLSession + C2Session alignment & tracing
icloud_sess_hooks = r'''
// UniXNU Elish iCloud NSURLSession alignment & HTTP status tracer (cloudd / bird / cloudphotod / sbd / PCS)
static bool hook_own_method(const char* cls_name, const char* sel_name, IMP replacement, IMP* orig_out) {
  Class cls = objc_getClass(cls_name);
  if (!cls) return false;
  SEL sel = sel_registerName(sel_name);
  Method m = class_getInstanceMethod(cls, sel);
  if (!m) return false;
  Class sup = class_getSuperclass(cls);
  if (sup && class_getInstanceMethod(sup, sel) == m) return false;
  if (method_getImplementation(m) == replacement) return false;
  IMP prev = method_setImplementation(m, replacement);
  if (orig_out) *orig_out = prev;
  return true;
}

static id elish_align_icloud_req(id req, const char* tag) {
  if (!g_wants_icloud_align || !req || ![req isKindOfClass:[NSURLRequest class]]) return req;
  NSURLRequest* ur = (NSURLRequest*)req;
  NSString* us = ur.URL.absoluteString;
  if (!url_is_icloud_host(us)) return req;
  NSMutableURLRequest* mreq = [ur isKindOfClass:[NSMutableURLRequest class]]
      ? (NSMutableURLRequest*)ur
      : [ur mutableCopy];
  if (!mreq) return req;
  apply_gsa_identity_to_mreq(mreq, nil, tag);
  static std::atomic<uint32_t> s_ic_req{0};
  uint32_t n = s_ic_req.fetch_add(1, std::memory_order_relaxed) + 1;
  if (n <= 25 || (n % 50) == 0) {
    NSString* hkeys = join_key_names(mreq.allHTTPHeaderFields);
    logf("ICloudReq #%u [%s] %s %s%s hkeys=[%s]", n, tag,
         mreq.HTTPMethod.UTF8String ?: "?",
         mreq.URL.host.UTF8String ?: "?",
         mreq.URL.path.UTF8String ?: "/",
         hkeys.UTF8String ?: "none");
  }
  return mreq;
}

static id (*orig_nsurl_dt)(id, SEL, id) = nullptr;
static id hook_nsurl_dt(id self, SEL _cmd, id req) {
  id eff = elish_align_icloud_req(req, "NSUrlDT");
  return orig_nsurl_dt ? orig_nsurl_dt(self, _cmd, eff) : nil;
}

static id (*orig_nsurl_dt_local)(id, SEL, id) = nullptr;
static id hook_nsurl_dt_local(id self, SEL _cmd, id req) {
  id eff = elish_align_icloud_req(req, "NSUrlDTL");
  return orig_nsurl_dt_local ? orig_nsurl_dt_local(self, _cmd, eff) : nil;
}

static id (*orig_nsurl_dt_comp)(id, SEL, id, id) = nullptr;
static id hook_nsurl_dt_comp(id self, SEL _cmd, id req, id comp) {
  id eff = elish_align_icloud_req(req, "NSUrlDTC");
  if (comp && [eff isKindOfClass:[NSURLRequest class]] &&
      url_is_icloud_host([(NSURLRequest*)eff URL].absoluteString)) {
    NSURL* u = [(NSURLRequest*)eff URL];
    NSString* hostCopy = [u.host copy];
    NSString* pathCopy = [u.path copy];
    void (^origCb)(NSData*, NSURLResponse*, NSError*) = [(void (^)(NSData*, NSURLResponse*, NSError*))comp copy];
    void (^wrapped)(NSData*, NSURLResponse*, NSError*) = ^(NSData* data, NSURLResponse* resp, NSError* err) {
      static std::atomic<uint32_t> s_ic_resp{0};
      uint32_t n = s_ic_resp.fetch_add(1, std::memory_order_relaxed) + 1;
      long st = [resp isKindOfClass:[NSHTTPURLResponse class]] ? (long)[(NSHTTPURLResponse*)resp statusCode] : 0L;
      if (n <= 25 || (n % 50) == 0 || (st >= 400)) {
        logf("ICloudResp #%u host=%s path=%s http=%ld bytes=%lu err=%s:%ld",
             n, hostCopy.UTF8String ?: "?", pathCopy.UTF8String ?: "/", st,
             (unsigned long)data.length,
             err ? (err.domain.UTF8String ?: "?") : "nil", err ? (long)err.code : 0L);
      }
      origCb(data, resp, err);
    };
    return orig_nsurl_dt_comp ? orig_nsurl_dt_comp(self, _cmd, eff, wrapped) : nil;
  }
  return orig_nsurl_dt_comp ? orig_nsurl_dt_comp(self, _cmd, eff, comp) : nil;
}

static id (*orig_nsurl_up_data)(id, SEL, id, id) = nullptr;
static id hook_nsurl_up_data(id self, SEL _cmd, id req, id data) {
  id eff = elish_align_icloud_req(req, "NSUrlUpD");
  return orig_nsurl_up_data ? orig_nsurl_up_data(self, _cmd, eff, data) : nil;
}

static id (*orig_nsurl_up_stream)(id, SEL, id) = nullptr;
static id hook_nsurl_up_stream(id self, SEL _cmd, id req) {
  id eff = elish_align_icloud_req(req, "NSUrlUpS");
  return orig_nsurl_up_stream ? orig_nsurl_up_stream(self, _cmd, eff) : nil;
}

static void (*orig_c2_did_resp)(id, SEL, id, id, id, id) = nullptr;
static void hook_c2_did_resp(id self, SEL _cmd, id sess, id task, id resp, id comp) {
  if ([resp isKindOfClass:[NSHTTPURLResponse class]]) {
    NSHTTPURLResponse* hr = (NSHTTPURLResponse*)resp;
    static std::atomic<uint32_t> s_c2_resp{0};
    uint32_t n = s_c2_resp.fetch_add(1, std::memory_order_relaxed) + 1;
    long st = (long)hr.statusCode;
    if (n <= 30 || (n % 50) == 0 || st >= 400) {
      logf("C2Resp #%u host=%s path=%s http=%ld",
           n, hr.URL.host.UTF8String ?: "?", hr.URL.path.UTF8String ?: "/", st);
    }
  }
  if (orig_c2_did_resp) orig_c2_did_resp(self, _cmd, sess, task, resp, comp);
}

// v91 zero-PII CloudKit/CPL error observer (cloudphotod & cloudd only, capped at 40)
static void (*orig_ck_op_finish)(id, SEL, id) = nullptr;
static void hook_ck_op_finish(id self, SEL _cmd, id err) {
  if ([err isKindOfClass:[NSError class]]) {
    static std::atomic<uint32_t> s_ck_err{0};
    uint32_t n = s_ck_err.fetch_add(1, std::memory_order_relaxed) + 1;
    if (n <= 40) {
      NSError* e = (NSError*)err;
      NSError* ue = [e.userInfo[NSUnderlyingErrorKey] isKindOfClass:[NSError class]]
          ? (NSError*)e.userInfo[NSUnderlyingErrorKey] : nil;
      logf("CKOpErr #%u cls=%s dom=%s code=%ld under=%s:%ld",
           n, object_getClassName(self),
           e.domain.UTF8String ?: "?", (long)e.code,
           ue ? (ue.domain.UTF8String ?: "?") : "none", ue ? (long)ue.code : 0L);
    }
  }
  if (orig_ck_op_finish) orig_ck_op_finish(self, _cmd, err);
}

static void (*orig_ckd_op_finish)(id, SEL, id) = nullptr;
static void hook_ckd_op_finish(id self, SEL _cmd, id err) {
  if ([err isKindOfClass:[NSError class]]) {
    static std::atomic<uint32_t> s_ckd_err{0};
    uint32_t n = s_ckd_err.fetch_add(1, std::memory_order_relaxed) + 1;
    if (n <= 40) {
      NSError* e = (NSError*)err;
      NSError* ue = [e.userInfo[NSUnderlyingErrorKey] isKindOfClass:[NSError class]]
          ? (NSError*)e.userInfo[NSUnderlyingErrorKey] : nil;
      logf("CKDOpErr #%u cls=%s dom=%s code=%ld under=%s:%ld",
           n, object_getClassName(self),
           e.domain.UTF8String ?: "?", (long)e.code,
           ue ? (ue.domain.UTF8String ?: "?") : "none", ue ? (long)ue.code : 0L);
    }
  }
  if (orig_ckd_op_finish) orig_ckd_op_finish(self, _cmd, err);
}
'''

# 2g (v87): iPadOS 17.7.11 AMSURLSession 4-arg + 2-arg + 1-arg hooks + AppInstallDownloadTask -main
ios17_ams_session_hook = r'''
// iPadOS 17.7.11 AMSURLSession fallback: dataTaskWithRequest:completionHandler:
static id (*orig_sess_dt_comp)(id, SEL, id, id) = nullptr;
static id hook_sess_dt_comp(id self, SEL _cmd, id req, id h2) {
  NSData* cfgAuthBody = extract_configurator_auth_payload(req);
  id effReq = rewrite_store_request(req);
  if (g_is_appstored) dd_capture_request(effReq);
  NSURL* u = [effReq respondsToSelector:@selector(URL)]
      ? ((NSURL* (*)(id, SEL))objc_msgSend)(effReq, @selector(URL))
      : nil;
  NSString* us = u.absoluteString;
  NSString* host = u.host.lowercaseString;
  NSString* path = u.path ?: @"/";
  bool want_api_tok = (us != nil && [us containsString:@"apiToken"]);
  bool want_store_trace = host_wants_store_trace(host) &&
                          ![host hasPrefix:@"bag."] &&
                          ![host hasPrefix:@"init."] &&
                          ![path containsString:@"/bag."];
  if (want_store_trace && [effReq isKindOfClass:[NSURLRequest class]]) {
    NSURLRequest* ur = (NSURLRequest*)effReq;
    NSString* ct = [ur valueForHTTPHeaderField:@"Content-Type"] ?: @"none";
    NSString* ua = [ur valueForHTTPHeaderField:@"User-Agent"] ?: @"none";
    NSString* sigHdr = [ur valueForHTTPHeaderField:@"X-Apple-ActionSignature"];
    NSString* ckNames = cookie_names_only([ur valueForHTTPHeaderField:@"Cookie"]);
    NSString* hkeys = join_key_names(ur.allHTTPHeaderFields);
    NSString* bkeys = @"none";
    NSString* bguid = @"none";
    NSString* bpp = @"none";
    const char* bkb = "none";
    NSData* bd = ur.HTTPBody;
    if (bd.length > 0 && bd.length < 262144) {
      id parsed = [NSJSONSerialization JSONObjectWithData:bd options:0 error:nil];
      if (![parsed isKindOfClass:[NSDictionary class]]) {
        parsed = [NSPropertyListSerialization propertyListWithData:bd options:0 format:NULL error:nil];
      }
      if ([parsed isKindOfClass:[NSDictionary class]]) {
        NSDictionary* pd = (NSDictionary*)parsed;
        bkeys = join_key_names(pd);
        if ([pd[@"guid"] isKindOfClass:[NSString class]]) bguid = pd[@"guid"];
        if ([pd[@"pricingParameters"] isKindOfClass:[NSString class]]) bpp = pd[@"pricingParameters"];
        if ([pd[@"kbsync"] isKindOfClass:[NSData class]]) bkb = "data";
        else if ([pd[@"kbsync"] isKindOfClass:[NSString class]]) bkb = "str";
      }
    }
    logf("StoreReq17 %s %s%s ct=%s sig=%lu guid=%s pp=%s kb=%s ck=[%s] ua=%.80s hkeys=[%s] body=%lu bkeys=[%s]",
         ur.HTTPMethod.UTF8String ?: "?", host.UTF8String ?: "?", path.UTF8String ?: "/",
         ct.UTF8String ?: "none", static_cast<unsigned long>(sigHdr.length),
         bguid.UTF8String ?: "none", bpp.UTF8String ?: "none", bkb,
         ckNames.UTF8String ?: "none",
         ua.UTF8String ?: "none", hkeys.UTF8String ?: "none",
         static_cast<unsigned long>(bd.length), bkeys.UTF8String ?: "none");
  }
  if ((want_api_tok || want_store_trace || cfgAuthBody != nil) && h2 != nil) {
    void (^origDone)(id, id) = [(void (^)(id, id))h2 copy];
    NSString* hostCopy = [host copy];
    NSString* pathCopy = [path copy];
    NSData* cfgAuthCopy = [cfgAuthBody copy];
    void (^wrapped)(id, id) = ^(id result, id error) {
      if (g_is_appstored && result) {
        id taskObj = [result respondsToSelector:sel_registerName("task")]
            ? ((id (*)(id, SEL))objc_msgSend)(result, sel_registerName("task")) : nil;
        NSDictionary* synth = taskObj
            ? objc_getAssociatedObject(taskObj, &kSynthBuyAssocKey) : nil;
        if (!synth) synth = objc_getAssociatedObject(result, &kSynthBuyAssocKey);
        if ([synth isKindOfClass:[NSDictionary class]]) {
          apply_synth_buy_to_result(result, synth);
          error = nil;
        }
      }
      if (want_api_tok && result && [result respondsToSelector:sel_registerName("data")]) {
        NSData* d = ((NSData* (*)(id, SEL))objc_msgSend)(result, sel_registerName("data"));
        capture_api_token(d);
      }
      if (want_store_trace) {
        long httpSt = 0;
        NSString* rct = nil;
        NSString* setCk = @"none";
        if (result && [result respondsToSelector:sel_registerName("response")]) {
          id r = ((id (*)(id, SEL))objc_msgSend)(result, sel_registerName("response"));
          if ([r isKindOfClass:[NSHTTPURLResponse class]]) {
            NSHTTPURLResponse* hr = (NSHTTPURLResponse*)r;
            httpSt = static_cast<long>(hr.statusCode);
            rct = [hr valueForHTTPHeaderField:@"Content-Type"];
            setCk = set_cookie_names_only(hr);
          }
        }
        long failType = 0;
        long statusNum = -9999;
        int hasAcct = 0;
        int hasTok = 0;
        int itemCnt = 0;
        unsigned long dlen = 0;
        NSString* pkeys = @"none";
        if (result && [result respondsToSelector:sel_registerName("data")]) {
          NSData* d = ((NSData* (*)(id, SEL))objc_msgSend)(result, sel_registerName("data"));
          if ([d isKindOfClass:[NSData class]]) {
            dlen = static_cast<unsigned long>(d.length);
            if (d.length > 0 && d.length < 524288) {
              id pl = [NSPropertyListSerialization propertyListWithData:d options:0 format:NULL error:nil];
              if (![pl isKindOfClass:[NSDictionary class]]) {
                pl = [NSJSONSerialization JSONObjectWithData:d options:0 error:nil];
              }
              if ([pl isKindOfClass:[NSDictionary class]]) {
                NSDictionary* pd = (NSDictionary*)pl;
                pkeys = join_key_names(pd);
                id ft = pd[@"failureType"];
                if ([ft respondsToSelector:@selector(integerValue)]) failType = [ft integerValue];
                id st = pd[@"status"];
                if ([st respondsToSelector:@selector(integerValue)]) statusNum = [st integerValue];
                hasAcct = (pd[@"accountInfo"] != nil || pd[@"dsPersonId"] != nil) ? 1 : 0;
                hasTok = (pd[@"passwordToken"] != nil) ? 1 : 0;
                NSArray* list = [pd[@"songList"] isKindOfClass:[NSArray class]] ? pd[@"songList"]
                              : ([pd[@"items"] isKindOfClass:[NSArray class]] ? pd[@"items"] : nil);
                if (list) itemCnt = static_cast<int>(list.count);
              }
            }
          }
        }
        logf("StoreResp17 host=%s path=%s http=%ld bytes=%lu ct=%s setck=[%s] keys=[%s] fail=%ld st=%ld acct=%d tok=%d items=%d err=%s",
             hostCopy.UTF8String ?: "?", pathCopy.UTF8String ?: "/", httpSt, dlen,
             rct ? rct.UTF8String : "none", setCk.UTF8String ?: "none", pkeys.UTF8String ?: "none",
             failType, statusNum, hasAcct, hasTok, itemCnt,
             describe_error_brief(error).UTF8String ?: "nil:0");
      }
      if (cfgAuthCopy.length > 0 && !error && result &&
          [result respondsToSelector:@selector(response)] &&
          [result respondsToSelector:@selector(data)]) {
        id r = ((id (*)(id, SEL))objc_msgSend)(result, sel_registerName("response"));
        NSData* d = ((NSData* (*)(id, SEL))objc_msgSend)(result, sel_registerName("data"));
        long st = [r isKindOfClass:[NSHTTPURLResponse class]]
            ? static_cast<long>([(NSHTTPURLResponse*)r statusCode]) : 0;
        if (st == 200 && [d isKindOfClass:[NSData class]] && d.length > 0 && d.length < 262144) {
          id pl = [NSPropertyListSerialization propertyListWithData:d options:0 format:NULL error:nil];
          if ([pl isKindOfClass:[NSDictionary class]] && ((NSDictionary*)pl)[@"passwordToken"] != nil) {
            id dsObj = ((NSDictionary*)pl)[@"dsPersonId"];
            NSString* dsidStr = [dsObj isKindOfClass:[NSString class]] ? (NSString*)dsObj
                              : ([dsObj isKindOfClass:[NSNumber class]] ? [(NSNumber*)dsObj stringValue] : nil);
            schedule_configurator_bootstrap(cfgAuthCopy, dsidStr);
          }
        }
      }
      origDone(result, error);
    };
    return orig_sess_dt_comp ? orig_sess_dt_comp(self, _cmd, effReq, wrapped) : nil;
  }
  return orig_sess_dt_comp ? orig_sess_dt_comp(self, _cmd, effReq, h2) : nil;
}

static id (*orig_sess_dt_sp_act_comp)(id, SEL, id, unsigned long long, id, id) = nullptr;
static id hook_sess_dt_sp_act_comp(id self, SEL _cmd, id req, unsigned long long sp, id activity, id h2) {
  NSData* cfgAuthBody = extract_configurator_auth_payload(req);
  id effReq = rewrite_store_request(req);
  if (g_is_appstored) dd_capture_request(effReq);
  NSURL* u = [effReq respondsToSelector:@selector(URL)]
      ? ((NSURL* (*)(id, SEL))objc_msgSend)(effReq, @selector(URL))
      : nil;
  NSString* us = u.absoluteString;
  NSString* host = u.host.lowercaseString;
  NSString* path = u.path ?: @"/";
  bool want_api_tok = (us != nil && [us containsString:@"apiToken"]);
  bool want_store_trace = host_wants_store_trace(host) &&
                          ![host hasPrefix:@"bag."] &&
                          ![host hasPrefix:@"init."] &&
                          ![path containsString:@"/bag."];
  if (want_store_trace && [effReq isKindOfClass:[NSURLRequest class]]) {
    NSURLRequest* ur = (NSURLRequest*)effReq;
    NSString* ct = [ur valueForHTTPHeaderField:@"Content-Type"] ?: @"none";
    NSString* ua = [ur valueForHTTPHeaderField:@"User-Agent"] ?: @"none";
    NSString* sigHdr = [ur valueForHTTPHeaderField:@"X-Apple-ActionSignature"];
    NSString* ckNames = cookie_names_only([ur valueForHTTPHeaderField:@"Cookie"]);
    NSString* hkeys = join_key_names(ur.allHTTPHeaderFields);
    NSString* bkeys = @"none";
    NSString* bguid = @"none";
    NSString* bpp = @"none";
    const char* bkb = "none";
    NSData* bd = ur.HTTPBody;
    if (bd.length > 0 && bd.length < 262144) {
      id parsed = [NSJSONSerialization JSONObjectWithData:bd options:0 error:nil];
      if (![parsed isKindOfClass:[NSDictionary class]]) {
        parsed = [NSPropertyListSerialization propertyListWithData:bd options:0 format:NULL error:nil];
      }
      if ([parsed isKindOfClass:[NSDictionary class]]) {
        NSDictionary* pd = (NSDictionary*)parsed;
        bkeys = join_key_names(pd);
        if ([pd[@"guid"] isKindOfClass:[NSString class]]) bguid = pd[@"guid"];
        if ([pd[@"pricingParameters"] isKindOfClass:[NSString class]]) bpp = pd[@"pricingParameters"];
        if ([pd[@"kbsync"] isKindOfClass:[NSData class]]) bkb = "data";
        else if ([pd[@"kbsync"] isKindOfClass:[NSString class]]) bkb = "str";
      }
    }
    logf("StoreReq17SP %s %s%s ct=%s sig=%lu guid=%s pp=%s kb=%s ck=[%s] ua=%.80s hkeys=[%s] body=%lu bkeys=[%s]",
         ur.HTTPMethod.UTF8String ?: "?", host.UTF8String ?: "?", path.UTF8String ?: "/",
         ct.UTF8String ?: "none", static_cast<unsigned long>(sigHdr.length),
         bguid.UTF8String ?: "none", bpp.UTF8String ?: "none", bkb,
         ckNames.UTF8String ?: "none",
         ua.UTF8String ?: "none", hkeys.UTF8String ?: "none",
         static_cast<unsigned long>(bd.length), bkeys.UTF8String ?: "none");
  }
  if ((want_api_tok || want_store_trace || cfgAuthBody != nil) && h2 != nil) {
    void (^origDone)(id, id) = [(void (^)(id, id))h2 copy];
    NSString* hostCopy = [host copy];
    NSString* pathCopy = [path copy];
    NSData* cfgAuthCopy = [cfgAuthBody copy];
    void (^wrapped)(id, id) = ^(id result, id error) {
      if (g_is_appstored && result) {
        id taskObj = [result respondsToSelector:sel_registerName("task")]
            ? ((id (*)(id, SEL))objc_msgSend)(result, sel_registerName("task")) : nil;
        NSDictionary* synth = taskObj
            ? objc_getAssociatedObject(taskObj, &kSynthBuyAssocKey) : nil;
        if (!synth) synth = objc_getAssociatedObject(result, &kSynthBuyAssocKey);
        if ([synth isKindOfClass:[NSDictionary class]]) {
          apply_synth_buy_to_result(result, synth);
          error = nil;
        }
      }
      if (want_api_tok && result && [result respondsToSelector:sel_registerName("data")]) {
        NSData* d = ((NSData* (*)(id, SEL))objc_msgSend)(result, sel_registerName("data"));
        capture_api_token(d);
      }
      if (want_store_trace) {
        long httpSt = 0;
        NSString* rct = nil;
        NSString* setCk = @"none";
        if (result && [result respondsToSelector:sel_registerName("response")]) {
          id r = ((id (*)(id, SEL))objc_msgSend)(result, sel_registerName("response"));
          if ([r isKindOfClass:[NSHTTPURLResponse class]]) {
            NSHTTPURLResponse* hr = (NSHTTPURLResponse*)r;
            httpSt = static_cast<long>(hr.statusCode);
            rct = [hr valueForHTTPHeaderField:@"Content-Type"];
            setCk = set_cookie_names_only(hr);
          }
        }
        long failType = 0;
        long statusNum = -9999;
        int hasAcct = 0;
        int hasTok = 0;
        int itemCnt = 0;
        unsigned long dlen = 0;
        NSString* pkeys = @"none";
        if (result && [result respondsToSelector:sel_registerName("data")]) {
          NSData* d = ((NSData* (*)(id, SEL))objc_msgSend)(result, sel_registerName("data"));
          if ([d isKindOfClass:[NSData class]]) {
            dlen = static_cast<unsigned long>(d.length);
            if (d.length > 0 && d.length < 524288) {
              id pl = [NSPropertyListSerialization propertyListWithData:d options:0 format:NULL error:nil];
              if (![pl isKindOfClass:[NSDictionary class]]) {
                pl = [NSJSONSerialization JSONObjectWithData:d options:0 error:nil];
              }
              if ([pl isKindOfClass:[NSDictionary class]]) {
                NSDictionary* pd = (NSDictionary*)pl;
                pkeys = join_key_names(pd);
                id ft = pd[@"failureType"];
                if ([ft respondsToSelector:@selector(integerValue)]) failType = [ft integerValue];
                id st = pd[@"status"];
                if ([st respondsToSelector:@selector(integerValue)]) statusNum = [st integerValue];
                hasAcct = (pd[@"accountInfo"] != nil || pd[@"dsPersonId"] != nil) ? 1 : 0;
                hasTok = (pd[@"passwordToken"] != nil) ? 1 : 0;
                NSArray* list = [pd[@"songList"] isKindOfClass:[NSArray class]] ? pd[@"songList"]
                              : ([pd[@"items"] isKindOfClass:[NSArray class]] ? pd[@"items"] : nil);
                if (list) itemCnt = static_cast<int>(list.count);
              }
            }
          }
        }
        logf("StoreResp17SP host=%s path=%s http=%ld bytes=%lu ct=%s setck=[%s] keys=[%s] fail=%ld st=%ld acct=%d tok=%d items=%d err=%s",
             hostCopy.UTF8String ?: "?", pathCopy.UTF8String ?: "/", httpSt, dlen,
             rct ? rct.UTF8String : "none", setCk.UTF8String ?: "none", pkeys.UTF8String ?: "none",
             failType, statusNum, hasAcct, hasTok, itemCnt,
             describe_error_brief(error).UTF8String ?: "nil:0");
      }
      if (cfgAuthCopy.length > 0 && !error && result &&
          [result respondsToSelector:@selector(response)] &&
          [result respondsToSelector:@selector(data)]) {
        id r = ((id (*)(id, SEL))objc_msgSend)(result, sel_registerName("response"));
        NSData* d = ((NSData* (*)(id, SEL))objc_msgSend)(result, sel_registerName("data"));
        long st = [r isKindOfClass:[NSHTTPURLResponse class]]
            ? static_cast<long>([(NSHTTPURLResponse*)r statusCode]) : 0;
        if (st == 200 && [d isKindOfClass:[NSData class]] && d.length > 0 && d.length < 262144) {
          id pl = [NSPropertyListSerialization propertyListWithData:d options:0 format:NULL error:nil];
          if ([pl isKindOfClass:[NSDictionary class]] && ((NSDictionary*)pl)[@"passwordToken"] != nil) {
            id dsObj = ((NSDictionary*)pl)[@"dsPersonId"];
            NSString* dsidStr = [dsObj isKindOfClass:[NSString class]] ? (NSString*)dsObj
                              : ([dsObj isKindOfClass:[NSNumber class]] ? [(NSNumber*)dsObj stringValue] : nil);
            schedule_configurator_bootstrap(cfgAuthCopy, dsidStr);
          }
        }
      }
      origDone(result, error);
    };
    return orig_sess_dt_sp_act_comp ? orig_sess_dt_sp_act_comp(self, _cmd, effReq, sp, activity, wrapped) : nil;
  }
  return orig_sess_dt_sp_act_comp ? orig_sess_dt_sp_act_comp(self, _cmd, effReq, sp, activity, h2) : nil;
}

static id (*orig_sess_dt_only)(id, SEL, id) = nullptr;
static id hook_sess_dt_only(id self, SEL _cmd, id req) {
  id effReq = rewrite_store_request(req);
  if (g_is_appstored) dd_capture_request(effReq);
  NSURL* u = [effReq respondsToSelector:@selector(URL)]
      ? ((NSURL* (*)(id, SEL))objc_msgSend)(effReq, @selector(URL))
      : nil;
  NSString* host = u.host.lowercaseString;
  NSString* path = u.path ?: @"/";
  if (host_wants_store_trace(host) && [effReq isKindOfClass:[NSURLRequest class]]) {
    NSURLRequest* ur = (NSURLRequest*)effReq;
    logf("StoreReq17DT %s %s%s ua=%.80s body=%lu",
         ur.HTTPMethod.UTF8String ?: "?", host.UTF8String ?: "?", path.UTF8String ?: "/",
         ([ur valueForHTTPHeaderField:@"User-Agent"] ?: @"none").UTF8String,
         (unsigned long)ur.HTTPBody.length);
  }
  return orig_sess_dt_only ? orig_sess_dt_only(self, _cmd, effReq) : nil;
}

static void (*orig_app_dl_main17)(id, SEL) = nullptr;
static void hook_app_dl_main17(id self, SEL _cmd) {
  hook_app_dl_main(self, _cmd, nil);
  if (orig_app_dl_main17) orig_app_dl_main17(self, _cmd);
}
'''

ac_src = replace_once(
    ac_src,
    '// Observe AMSAuthenticateTask result/error in store procs (zero PII)',
    icloud_sess_hooks + '\n' + ios17_ams_session_hook + '\n// Observe AMSAuthenticateTask result/error in store procs (zero PII)',
    'insert icloud_sess_hooks + ios17_ams_session_hook',
)

ac_src = replace_once(
    ac_src,
    '    if (g_wants_icloud_align) {\n'
    '      added += hook_method("AARequest", "urlRequest", false, (IMP)hook_aa_base_req_url_req, (IMP*)&orig_aa_base_req_url_req);\n'
    '      added += hook_method("NSMutableURLRequest", "aa_addDeviceIDHeader", false, (IMP)hook_aa_add_devid_hdr, (IMP*)&orig_aa_add_devid_hdr);\n'
    '      added += hook_method("AAURLSessionContext", "URLSession:task:getAppleIDHeadersForResponse:completionHandler:", false, (IMP)hook_aa_ctx_appleid_hdrs, (IMP*)&orig_aa_ctx_appleid_hdrs);\n'
    '    }',
    '    if (g_wants_icloud_align) {\n'
    '      added += hook_method("AARequest", "urlRequest", false, (IMP)hook_aa_base_req_url_req, (IMP*)&orig_aa_base_req_url_req);\n'
    '      added += hook_method("NSMutableURLRequest", "aa_addDeviceIDHeader", false, (IMP)hook_aa_add_devid_hdr, (IMP*)&orig_aa_add_devid_hdr);\n'
    '      added += hook_method("AAURLSessionContext", "URLSession:task:getAppleIDHeadersForResponse:completionHandler:", false, (IMP)hook_aa_ctx_appleid_hdrs, (IMP*)&orig_aa_ctx_appleid_hdrs);\n'
    '      added += hook_method("NSURLSession", "dataTaskWithRequest:", false, (IMP)hook_nsurl_dt, (IMP*)&orig_nsurl_dt);\n'
    '      added += hook_own_method("__NSURLSessionLocal", "dataTaskWithRequest:", (IMP)hook_nsurl_dt_local, (IMP*)&orig_nsurl_dt_local);\n'
    '      added += hook_method("NSURLSession", "dataTaskWithRequest:completionHandler:", false, (IMP)hook_nsurl_dt_comp, (IMP*)&orig_nsurl_dt_comp);\n'
    '      added += hook_method("NSURLSession", "uploadTaskWithRequest:fromData:", false, (IMP)hook_nsurl_up_data, (IMP*)&orig_nsurl_up_data);\n'
    '      added += hook_method("NSURLSession", "uploadTaskWithStreamedRequest:", false, (IMP)hook_nsurl_up_stream, (IMP*)&orig_nsurl_up_stream);\n'
    '      added += hook_method("C2Session", "URLSession:dataTask:didReceiveResponse:completionHandler:", false, (IMP)hook_c2_did_resp, (IMP*)&orig_c2_did_resp);\n'
    '      if (strcmp(g_proc, "cloudphotod") == 0) {\n'
    '        added += hook_method("CKOperation", "_finishOnCallbackQueueWithError:", false, (IMP)hook_ck_op_finish, (IMP*)&orig_ck_op_finish);\n'
    '      }\n'
    '      if (strcmp(g_proc, "cloudd") == 0) {\n'
    '        added += hook_method("CKDOperation", "_finishOnCallbackQueueWithError:", false, (IMP)hook_ckd_op_finish, (IMP*)&orig_ckd_op_finish);\n'
    '      }\n'
    '    }',
    'register icloud NSURLSession & C2Session hooks',
)

ac_src = replace_once(
    ac_src,
    '      added += hook_method("AMSURLSession", "createDataTaskWithRequest:signpostID:activity:dataTaskCreationCompletionHandler:requestCompletionHandler:", false, (IMP)hook_sess_create, (IMP*)&orig_sess_create);\n'
    '      added += hook_method("AMSAuthenticateTask", "performAuthentication", false, (IMP)hook_ams_auth_perform, (IMP*)&orig_ams_auth_perform);',
    '      int sc1 = hook_method("AMSURLSession", "createDataTaskWithRequest:signpostID:activity:dataTaskCreationCompletionHandler:requestCompletionHandler:", false, (IMP)hook_sess_create, (IMP*)&orig_sess_create);\n'
    '      if (!sc1) {\n'
    '        sc1 += hook_method("AMSURLSession", "dataTaskWithRequest:signpostID:activity:completionHandler:", false, (IMP)hook_sess_dt_sp_act_comp, (IMP*)&orig_sess_dt_sp_act_comp);\n'
    '        sc1 += hook_method("AMSURLSession", "dataTaskWithRequest:completionHandler:", false, (IMP)hook_sess_dt_comp, (IMP*)&orig_sess_dt_comp);\n'
    '        sc1 += hook_method("AMSURLSession", "dataTaskWithRequest:", false, (IMP)hook_sess_dt_only, (IMP*)&orig_sess_dt_only);\n'
    '      }\n'
    '      added += sc1;\n'
    '      added += hook_method("AMSAuthenticateTask", "performAuthentication", false, (IMP)hook_ams_auth_perform, (IMP*)&orig_ams_auth_perform);',
    'accountsd AMSURLSession iOS17 fallback',
)

ac_src = replace_once(
    ac_src,
    '      added += hook_method("AMSURLSession", "createDataTaskWithRequest:signpostID:activity:dataTaskCreationCompletionHandler:requestCompletionHandler:", false, (IMP)hook_sess_create, (IMP*)&orig_sess_create);\n'
    '      added += hook_method("AMSMediaTokenService", "fetchMediaToken", false, (IMP)hook_fetch_media_token, (IMP*)&orig_fetch_media_token);',
    '      int sc2 = hook_method("AMSURLSession", "createDataTaskWithRequest:signpostID:activity:dataTaskCreationCompletionHandler:requestCompletionHandler:", false, (IMP)hook_sess_create, (IMP*)&orig_sess_create);\n'
    '      if (!sc2) {\n'
    '        sc2 += hook_method("AMSURLSession", "dataTaskWithRequest:signpostID:activity:completionHandler:", false, (IMP)hook_sess_dt_sp_act_comp, (IMP*)&orig_sess_dt_sp_act_comp);\n'
    '        sc2 += hook_method("AMSURLSession", "dataTaskWithRequest:completionHandler:", false, (IMP)hook_sess_dt_comp, (IMP*)&orig_sess_dt_comp);\n'
    '        sc2 += hook_method("AMSURLSession", "dataTaskWithRequest:", false, (IMP)hook_sess_dt_only, (IMP*)&orig_sess_dt_only);\n'
    '      }\n'
    '      added += sc2;\n'
    '      added += hook_method("AMSMediaTokenService", "fetchMediaToken", false, (IMP)hook_fetch_media_token, (IMP*)&orig_fetch_media_token);',
    'store AMSURLSession iOS17 fallback',
)

ac_src = replace_once(
    ac_src,
    '        added += hook_method("AppInstallDownloadTask", "mainWithCompletionHandler:", false, (IMP)hook_app_dl_main, (IMP*)&orig_app_dl_main);',
    '        int dlh = hook_method("AppInstallDownloadTask", "mainWithCompletionHandler:", false, (IMP)hook_app_dl_main, (IMP*)&orig_app_dl_main);\n'
    '        if (!dlh) dlh = hook_method("AppInstallDownloadTask", "main", false, (IMP)hook_app_dl_main17, (IMP*)&orig_app_dl_main17);\n'
    '        added += dlh;',
    'appstored AppInstallDownloadTask -main iOS17 fallback',
)

caml_guard = r'''
// UniXNU Elish Adreno 650 CAMetalLayer pixel-format guard (Weather/AppStore safety)
namespace {
void (*g_orig_caml_set_pf)(id, SEL, NSUInteger) = nullptr;
void elish_hook_caml_set_pf(id self, SEL _cmd, NSUInteger fmt) {
  if (!g_orig_caml_set_pf) return;
  @try {
    g_orig_caml_set_pf(self, _cmd, fmt);
  } @catch (NSException*) {
    if (fmt != 80u) {
      @try { g_orig_caml_set_pf(self, _cmd, 80u); } @catch (NSException*) {}
    }
  }
}
__attribute__((constructor))
void elish_install_caml_guard() {
  const char* p = getprogname();
  if (!p) return;
  if (strcmp(p, "Weather") != 0 && strcmp(p, "WeatherWidget") != 0 &&
      strcmp(p, "WeatherPoster") != 0 && strcmp(p, "AppStore") != 0) return;
  Class cls = objc_getClass("CAMetalLayer");
  if (!cls) return;
  Method m = class_getInstanceMethod(cls, sel_registerName("setPixelFormat:"));
  if (!m) return;
  g_orig_caml_set_pf = reinterpret_cast<void (*)(id, SEL, NSUInteger)>(
      method_setImplementation(m, reinterpret_cast<IMP>(elish_hook_caml_set_pf)));
}
}
'''

ac_mm = BUILD / 'src/auth_compat_elish.mm'
ac_mm.write_text(ac_src + '\n' + caml_guard, encoding='utf-8')
ti_mm = BUILD / 'src/tweak_interpose_elish.mm'
assert ti_mm.exists(), f'Missing {ti_mm}'

dylib_out = OUT / 'libelish_appleid.dylib'
print('==> LD libelish_appleid.dylib (v91 unified)...', flush=True)
subprocess.run([
    CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-dynamiclib', '-std=c++20', '-O2', '-fobjc-arc',
    f'-DIDROID_PKG_VERSION="{VER}"',
    '-install_name', '/System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib',
    '-framework', 'Foundation', '-framework', 'CoreFoundation', '-framework', 'Security',
    str(ac_mm), str(ti_mm),
    '-o', str(dylib_out),
], check=True)
print(f'ELISH_APPLEID_DYLIB_V91_OK size={dylib_out.stat().st_size} sha256={hashlib.sha256(dylib_out.read_bytes()).hexdigest()}', flush=True)
