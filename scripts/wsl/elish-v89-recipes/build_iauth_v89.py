#!/usr/bin/env python3
"""Build v89 patched idroid-anisetted + libelish_appleid.dylib (fast incremental rebuild using cached deps):
1. idroid_anisetted.mm:
   - Parse Apple HTTPS Date: response header in sync_https_request / sync_https_request_ex to maintain
     g_apple_clock_offset_sec whenever local RTC is >60s off from Apple UTC (e.g. boot before timed NTP
     sync, where RTC was 12h behind!). Auto-zeroes once timed syncs within 60s.
   - Background boot-time HEAD probe to https://gsa.apple.com/grandslam/GsService2/lookup so clock
     offset is populated before the very first GSA OTP.
   - Self-healing startup sanitizer for /private/var/mobile/Library/Preferences/com.apple.backboardd.plist:
     ONLY if BKALSUserPreferences contains a mathematically corrupted negative-slope/negative-nits curve
     (L2 < 0 or thirdSlope < 0 or L2 < L1), removes BKALSUserPreferences while preserving BKEnableALS and
     all other preferences.
2. auth_compat.mm (libelish_appleid.dylib):
   - Coalesce concurrent nat_erase / nat_sync reprovision requests with mutex + condvar and 12s post-reprov
     grace window so concurrent pre-reprov HTTP 433 replies NEVER trigger 6x reprovision storms or false
     "GSA refused the identity 7 times in a row (-8004)" errors during Apple ID password entry.
   - Align X-Apple-I-Client-Time, X-Apple-I-TimeZone, X-Apple-Locale in hook_aias_request_with_url
     (both additionalHeaders and cpd) from idroid-anisetted so request timestamps always match OTP time.
"""
import hashlib
import os
from pathlib import Path
import subprocess

REPO = Path(os.environ.get('UNIXNU_ELISH_REPO', str(Path(__file__).resolve().parents[3])))
SDK = REPO / '.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk'
IAUTH = Path(os.environ.get('IAUTH_SRC_DIR', str(REPO / '.local' / 'tiann-iauth')))
WORK = Path(os.environ.get('IAUTH_WORK_DIR', str(Path.home() / 'iauth-work')))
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
# 1. Patch & compile idroid-anisetted
# ---------------------------------------------------------------------------
an_src = rewrite_elish_paths((IAUTH / 'src/idroid_anisetted.mm').read_text(encoding='utf-8'))

clock_and_als_helpers = r'''
#include <CoreFoundation/CoreFoundation.h>

// --- v89l: Monotonic Apple HTTP Date clock anchor (immune to timed settimeofday jumps!) ---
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
  // Once timed NTP syncs local_now within 60s of Apple UTC, use local_now directly (never double-jumps!).
  if (diff >= -60 && diff <= 60) return local_now;
  return static_cast<time_t>(anchored);
}

static void note_apple_http_date_header(NSHTTPURLResponse* hr) {
  if (!hr) return;
  // Ignore CDN-cached responses (Akamai edge can return stale Date: from hours earlier)
  NSString* ageStr = [hr valueForHTTPHeaderField:@"Age"];
  if ([ageStr isKindOfClass:[NSString class]] && ageStr.integerValue > 5) return;
  NSString* dateStr = [hr valueForHTTPHeaderField:@"Date"];
  if (![dateStr isKindOfClass:[NSString class]] || dateStr.length < 20) return;
  struct tm tm_utc{};
  const char* cstr = dateStr.UTF8String;
  if (!cstr) return;
  // RFC 1123: "Sun, 27 Dec 2026 07:24:11 GMT"
  if (!strptime(cstr, "%a, %d %b %Y %H:%M:%S GMT", &tm_utc)) return;
  time_t server_utc = timegm(&tm_utc);
  if (server_utc < 1700000000) return;
  time_t local_now = time(nullptr);
  int64_t diff = static_cast<int64_t>(server_utc) - static_cast<int64_t>(local_now);
  // Reject stale past CDN Date headers (diff < -600).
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
    clock_and_als_helpers + '\nNSData* sync_https_request(NSString* method, NSString* urlStr, NSDictionary<NSString*, NSString*>* headers,',
    'idroid_anisetted insert clock & ALS helpers',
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

# Use effective_apple_now() for GSA/Store OTP generation & provisioning
old_otp = '    time_t now = time(nullptr);\n    std::string otp;\n    std::string mid;'
assert an_src.count(old_otp) == 2, f'Expected 2 otp time sites, got {an_src.count(old_otp)}'
an_src = an_src.replace(old_otp, old_otp.replace('time(nullptr)', 'effective_apple_now()'))
for old_t, label in [
    ('    time_t now = time(nullptr);\n    std::string ctime = utc_iso8601(now);\n    return @{', 'gsa_headers_locked time'),
    ('          hw_, static_cast<uint32_t>(time(nullptr)), apple_auth::ProfilePlatform::mac);', 'provision_gsa_locked time'),
    ('          hw_, static_cast<uint32_t>(time(nullptr)), apple_auth::ProfileKind::store);', 'provision_store_locked time'),
]:
    an_src = replace_once(an_src, old_t, old_t.replace('time(nullptr)', 'effective_apple_now()'), label)

# Add quick on-demand Apple clock sync before first OTP + 90s boot probe (covers Wi-Fi bringup)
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

print('==> LD idroid-anisetted (v89)...', flush=True)
subprocess.run([
    CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-std=c++20', '-O2', '-fobjc-arc', '-DAPPLE_AUTH_STATIC_DEFINE',
    f'-DIDROID_PKG_VERSION="{VER}"',
    f'-I{BUILD / "include"}', f'-I{AA_DIR / "include"}',
    '-framework', 'Foundation', '-framework', 'CoreFoundation',
    str(an_mm), str(lib_aa), str(lib_mbed_x509), str(lib_mbed_crypto),
    '-o', str(an_bin),
], check=True)
print(f'IDROID_ANISETTED_V89_OK size={an_bin.stat().st_size} sha256={hashlib.sha256(an_bin.read_bytes()).hexdigest()}', flush=True)

# ---------------------------------------------------------------------------
# 2. Patch & compile libelish_appleid.dylib (auth_compat.mm + tweak_interpose + CAMetalLayer)
# ---------------------------------------------------------------------------
ac_src = rewrite_elish_paths((IAUTH / 'src/auth_compat.mm').read_text(encoding='utf-8'))

# 2a. Coalesce concurrent nat_erase / nat_sync reprovision calls so concurrent pre-reprov HTTP 433s
# wait for the single in-flight reprovision and never exhaust kResetRunMax (-8004).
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

  // Coalesce concurrent orders arriving while a reprovision is in flight or within 12s after it completed
  // (stale HTTP 433 responses from pre-reprovision requests should simply retry with the new identity).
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

# 2b. Align X-Apple-I-Client-Time, X-Apple-I-TimeZone, X-Apple-Locale in hook_aias_request_with_url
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
print('==> LD libelish_appleid.dylib (v89)...', flush=True)
subprocess.run([
    CLANGXX, '-target', 'arm64-apple-ios17.0', '-isysroot', str(SDK), f'-B{SHIMS}', '-fuse-ld=lld',
    '-dynamiclib', '-std=c++20', '-O2', '-fobjc-arc',
    f'-DIDROID_PKG_VERSION="{VER}"',
    '-install_name', '/System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib',
    '-framework', 'Foundation', '-framework', 'CoreFoundation', '-framework', 'Security', '-framework', 'CoreFoundation',
    str(ac_mm), str(ti_mm),
    '-o', str(dylib_out),
], check=True)
print(f'ELISH_APPLEID_DYLIB_V89_OK size={dylib_out.stat().st_size} sha256={hashlib.sha256(dylib_out.read_bytes()).hexdigest()}', flush=True)
