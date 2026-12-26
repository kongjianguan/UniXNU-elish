// SPDX-License-Identifier: GPL-3.0-or-later
/*
 * elish_appleid.m -- UniXNU Elish iPadOS 17.7.11 Apple ID / iCloud / Store
 * compatibility dylib (ported from tiann/iDroid PR #4065 redwood_store).
 *
 * Strictly process-scoped:
 *   1. Keychain protection-class remap (akpu/SecAccessControl -> cku) for
 *      AuthKit / AppleAccount / iCloud daemons so credentials persist cleanly
 *      into UniXNU's software AppleKeyStore (aks=1) without SEP passcode wrapping.
 *   2. BAA exclusion (AKDevice / AKStrongDeviceIdentitySigner / AKNativeAnisetteService /
 *      AKBAAAttestationData) so AuthKit uses Anisette instead of absent SEP BAA.
 *   3. Loopback Anisette-v3 relay (http://127.0.0.1:6969, served by on-device
 *      redwood_anisetted) for AKNativeAnisetteService, AKAnisetteProvisioningService,
 *      AKAnisetteProvisioningController, AADeviceProvisioningSession,
 *      AAURLSessionContext (Absinthe skip), and AMSAnisette.
 *   4. GSA / iCloud header alignment (X-MMe-Client-Info / X-Mme-Device-Id /
 *      X-Apple-I-MD-LU) strictly on gsa.apple.com / gsas.apple.com / idmsa.apple.com
 *      and *.icloud.com requests.
 */
#import <Foundation/Foundation.h>
#import <Security/Security.h>
#include <arpa/inet.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <mach-o/dyld.h>
#include <netinet/in.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <poll.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "fishhook.h"
#include "redwood_anisette_util.h"

#define ELISH_DYLD_INTERPOSE(_replacement, _replacee) \
	__attribute__((used)) static struct { \
		const void *replacement; \
		const void *replacee; \
	} _interpose_##_replacee __attribute__((section("__DATA,__interpose"))) = { \
		(const void *)(unsigned long)&_replacement, \
		(const void *)(unsigned long)&_replacee \
	}

static char g_proc[64] = "";
static bool g_enabled = false;
static bool g_is_akd = false;
static bool g_is_accountsd = false;
static bool g_is_appleaccountd = false;
static bool g_is_preferences = false;
static bool g_is_cloudd = false;
static bool g_is_cdpd = false;
static bool g_is_kc_proc = false;
static bool g_is_baa_proc = false;
static bool g_is_aa_proc = false;
static bool g_is_icloud_align_proc = false;
static bool g_is_appstore = false;
static bool g_is_store_proc = false;
static bool g_is_weather_proc = false;

static pthread_mutex_t g_storefront_mu = PTHREAD_MUTEX_INITIALIZER;
static NSString *g_storefront = nil;
static bool g_storefront_synced = false;
static pthread_mutex_t g_token_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_token_cv = PTHREAD_COND_INITIALIZER;
static char g_api_token[1536] = "";
static _Thread_local int t_in_sf_hook = 0;
static _Thread_local int t_in_acct_media = 0;
#define ELISH_DEFAULT_STOREFRONT "143465-19,29"
#define ELISH_RUNTIME_SF_PATH "/private/var/tmp/elish_storefront.txt"

static pthread_mutex_t g_log_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t g_hook_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t g_gsa_id_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t g_cb_mu = PTHREAD_MUTEX_INITIALIZER;

static NSString *g_gsa_ci = nil;
static NSString *g_gsa_did = nil;
static NSString *g_gsa_lu = nil;
static int64_t g_gsa_ts_ms = 0;
static int64_t g_cb_until_ms = 0;
static int64_t g_reprov_last_ms = 0;
static _Thread_local int t_in_sec = 0;
static _Thread_local int t_in_fetch = 0;
static _Thread_local int t_in_baa = 0;

static int64_t
elish_now_ms(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (int64_t)ts.tv_sec * 1000LL + (int64_t)(ts.tv_nsec / 1000000LL);
}

static int g_last_lb_errno = 0;
static int g_last_lb_stage = 0;

static NSData *
elish_loopback_post(const char *path, const void *body, size_t len, long *status_out, int timeout_ms)
{
	if (status_out) *status_out = 0;
	g_last_lb_errno = 0; g_last_lb_stage = 1;
	int fd = socket(AF_INET, SOCK_STREAM, 0);
	if (fd < 0) { g_last_lb_errno = errno; return nil; }
	int fl = fcntl(fd, F_GETFL, 0);
	if (fl >= 0) (void)fcntl(fd, F_SETFL, fl | O_NONBLOCK);
	struct sockaddr_in sa;
	memset(&sa, 0, sizeof(sa));
	sa.sin_family = AF_INET;
	sa.sin_port = htons(6969);
	sa.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	g_last_lb_stage = 2;
	int rc = connect(fd, (struct sockaddr *)&sa, sizeof(sa));
	if (rc < 0 && errno != EINPROGRESS) {
		g_last_lb_errno = errno;
		close(fd);
		return nil;
	}
	struct pollfd pfd = { fd, POLLOUT, 0 };
	if (rc < 0) {
		g_last_lb_stage = 3;
		if (poll(&pfd, 1, timeout_ms) <= 0) {
			g_last_lb_errno = ETIMEDOUT;
			close(fd);
			return nil;
		}
		int soerr = 0;
		socklen_t slen = sizeof(soerr);
		if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &soerr, &slen) != 0 || soerr != 0) {
			g_last_lb_errno = soerr ? soerr : errno;
			close(fd);
			return nil;
		}
	}
	g_last_lb_stage = 4;
	char hdr[256];
	int hn = snprintf(hdr, sizeof(hdr),
	    "POST %s HTTP/1.1\r\nHost: 127.0.0.1:6969\r\nContent-Type: application/octet-stream\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n",
	    path, len);
	if (hn <= 0) { close(fd); return nil; }
	const uint8_t *parts[2] = { (const uint8_t *)hdr, (const uint8_t *)body };
	size_t plens[2] = { (size_t)hn, len };
	for (int pi = 0; pi < 2; pi++) {
		size_t off = 0;
		while (off < plens[pi]) {
			pfd.events = POLLOUT;
			if (poll(&pfd, 1, timeout_ms) <= 0) { close(fd); return nil; }
			ssize_t nw = send(fd, parts[pi] + off, plens[pi] - off, 0);
			if (nw < 0 && errno == EINTR) continue;
			if (nw <= 0) { close(fd); return nil; }
			off += (size_t)nw;
		}
	}
	NSMutableData *raw = [NSMutableData dataWithCapacity:1024];
	uint8_t buf[2048];
	int64_t deadline = elish_now_ms() + (int64_t)timeout_ms;
	while (raw.length < 131072u) {
		int64_t rem = deadline - elish_now_ms();
		if (rem <= 0) break;
		pfd.events = POLLIN;
		int pr = poll(&pfd, 1, (int)rem);
		if (pr <= 0) break;
		ssize_t nr = recv(fd, buf, sizeof(buf), 0);
		if (nr < 0 && errno == EINTR) continue;
		if (nr <= 0) break;
		[raw appendBytes:buf length:(NSUInteger)nr];
	}
	close(fd);
	if (raw.length < 12) return nil;
	const uint8_t *bytes = (const uint8_t *)raw.bytes;
	NSUInteger total = raw.length;
	NSUInteger hdr_end = 0;
	for (NSUInteger i = 0; i + 3 < total; i++) {
		if (bytes[i] == '\r' && bytes[i+1] == '\n' && bytes[i+2] == '\r' && bytes[i+3] == '\n') {
			hdr_end = i + 4;
			break;
		}
	}
	if (hdr_end == 0) return nil;
	long st = 0;
	if (hdr_end >= 12 && memcmp(bytes, "HTTP/1.", 7) == 0) {
		st = strtol((const char *)bytes + 9, NULL, 10);
	}
	if (status_out) *status_out = st;
	if (total <= hdr_end) return nil;
	return [NSData dataWithBytes:(bytes + hdr_end) length:(total - hdr_end)];
}

static NSData *
elish_loopback_get(const char *path, long *status_out, int timeout_ms)
{
	if (status_out) *status_out = 0;
	g_last_lb_errno = 0; g_last_lb_stage = 11;
	int fd = socket(AF_INET, SOCK_STREAM, 0);
	if (fd < 0) { g_last_lb_errno = errno; return nil; }
	int fl = fcntl(fd, F_GETFL, 0);
	if (fl >= 0) (void)fcntl(fd, F_SETFL, fl | O_NONBLOCK);
	struct sockaddr_in sa;
	memset(&sa, 0, sizeof(sa));
	sa.sin_family = AF_INET;
	sa.sin_port = htons(6969);
	sa.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	g_last_lb_stage = 12;
	int rc = connect(fd, (struct sockaddr *)&sa, sizeof(sa));
	if (rc < 0 && errno != EINPROGRESS) {
		g_last_lb_errno = errno;
		close(fd);
		return nil;
	}
	struct pollfd pfd = { fd, POLLOUT, 0 };
	if (rc < 0) {
		g_last_lb_stage = 13;
		if (poll(&pfd, 1, timeout_ms) <= 0) {
			g_last_lb_errno = ETIMEDOUT;
			close(fd);
			return nil;
		}
		int soerr = 0;
		socklen_t slen = sizeof(soerr);
		if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &soerr, &slen) != 0 || soerr != 0) {
			g_last_lb_errno = soerr ? soerr : errno;
			close(fd);
			return nil;
		}
	}
	g_last_lb_stage = 14;
	char hdr[256];
	int hn = snprintf(hdr, sizeof(hdr),
	    "GET %s HTTP/1.1\r\nHost: 127.0.0.1:6969\r\nUser-Agent: RedwoodAnisette/1.0\r\nAccept: application/json\r\nConnection: close\r\n\r\n",
	    path);
	if (hn <= 0) { close(fd); return nil; }
	size_t off = 0;
	while (off < (size_t)hn) {
		pfd.events = POLLOUT;
		if (poll(&pfd, 1, timeout_ms) <= 0) { g_last_lb_errno = ETIMEDOUT; close(fd); return nil; }
		ssize_t nw = send(fd, hdr + off, (size_t)hn - off, 0);
		if (nw < 0 && errno == EINTR) continue;
		if (nw <= 0) { g_last_lb_errno = errno; close(fd); return nil; }
		off += (size_t)nw;
	}
	g_last_lb_stage = 15;
	NSMutableData *raw = [NSMutableData dataWithCapacity:2048];
	uint8_t buf[2048];
	int64_t deadline = elish_now_ms() + (int64_t)timeout_ms;
	while (raw.length < 65536u) {
		int64_t rem = deadline - elish_now_ms();
		if (rem <= 0) break;
		pfd.events = POLLIN;
		int pr = poll(&pfd, 1, (int)rem);
		if (pr <= 0) break;
		ssize_t nr = recv(fd, buf, sizeof(buf), 0);
		if (nr < 0 && errno == EINTR) continue;
		if (nr <= 0) break;
		[raw appendBytes:buf length:(NSUInteger)nr];
	}
	close(fd);
	if (raw.length < 12) return nil;
	const uint8_t *bytes = (const uint8_t *)raw.bytes;
	NSUInteger total = raw.length;
	NSUInteger hdr_end = 0;
	for (NSUInteger i = 0; i + 3 < total; i++) {
		if (bytes[i] == '\r' && bytes[i+1] == '\n' && bytes[i+2] == '\r' && bytes[i+3] == '\n') {
			hdr_end = i + 4;
			break;
		}
	}
	if (hdr_end == 0) return nil;
	long st = 0;
	if (hdr_end >= 12 && memcmp(bytes, "HTTP/1.", 7) == 0) {
		st = strtol((const char *)bytes + 9, NULL, 10);
	}
	if (status_out) *status_out = st;
	if (total <= hdr_end) return nil;
	return [NSData dataWithBytes:(bytes + hdr_end) length:(total - hdr_end)];
}

static void
elish_log(const char *fmt, ...)
{
	char buf[512];
	va_list ap;
	va_start(ap, fmt);
	int n = vsnprintf(buf, sizeof(buf), fmt, ap);
	va_end(ap);
	if (n <= 0) {
		return;
	}
	size_t len = (size_t)n >= sizeof(buf) ? sizeof(buf) - 1u : (size_t)n;
	pthread_mutex_lock(&g_log_mu);
	int fd = open("/private/var/tmp/elish-appleid.log", O_WRONLY | O_CREAT | O_APPEND, 0666);
	if (fd >= 0) {
		struct stat st;
		if (fstat(fd, &st) == 0 && st.st_size > (256 * 1024)) {
			(void)ftruncate(fd, 0);
		}
		(void)write(fd, buf, len);
		close(fd);
	}
	pthread_mutex_unlock(&g_log_mu);
}

static bool
elish_hook_method(const char *cls_name, const char *sel_name, bool is_class, IMP rep, IMP *orig_out)
{
	Class cls = objc_getClass(cls_name);
	if (cls == Nil) {
		return false;
	}
	SEL sel = sel_registerName(sel_name);
	Method m = is_class ? class_getClassMethod(cls, sel) : class_getInstanceMethod(cls, sel);
	if (m == NULL) {
		return false;
	}
	IMP old = method_setImplementation(m, rep);
	if (old == NULL || old == rep) {
		return false;
	}
	if (orig_out != NULL) {
		__atomic_store_n(orig_out, old, __ATOMIC_RELEASE);
	}
	return true;
}

/* ============================================================================
 * PART 1: Keychain akpu/SecAccessControl -> cku compatibility
 * ============================================================================ */
static CFDictionaryRef
elish_adjust_kc_dict(CFDictionaryRef dict)
{
	if (dict == NULL || CFGetTypeID(dict) != CFDictionaryGetTypeID()) {
		return NULL;
	}
	CFTypeRef ac = CFDictionaryGetValue(dict, kSecAttrAccessControl);
	CFTypeRef acc = CFDictionaryGetValue(dict, kSecAttrAccessible);
	CFTypeRef priv = CFDictionaryGetValue(dict, kSecPrivateKeyAttrs);
	CFTypeRef pub = CFDictionaryGetValue(dict, kSecPublicKeyAttrs);
	CFDictionaryRef privAdj = (priv != NULL && CFGetTypeID(priv) == CFDictionaryGetTypeID())
	    ? elish_adjust_kc_dict((CFDictionaryRef)priv) : NULL;
	CFDictionaryRef pubAdj = (pub != NULL && CFGetTypeID(pub) == CFDictionaryGetTypeID())
	    ? elish_adjust_kc_dict((CFDictionaryRef)pub) : NULL;
	bool needTop = (ac != NULL) ||
	    (acc != NULL && CFGetTypeID(acc) == CFStringGetTypeID() &&
	     CFEqual(acc, kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly));
	if (!needTop && privAdj == NULL && pubAdj == NULL) {
		return NULL;
	}
	CFMutableDictionaryRef copy = CFDictionaryCreateMutableCopy(NULL, 0, dict);
	if (copy != NULL) {
		if (ac != NULL) {
			CFDictionaryRemoveValue(copy, kSecAttrAccessControl);
			CFDictionarySetValue(copy, kSecAttrAccessible, kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly);
		} else if (needTop) {
			CFDictionarySetValue(copy, kSecAttrAccessible, kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly);
		}
		if (privAdj != NULL) {
			CFDictionarySetValue(copy, kSecPrivateKeyAttrs, privAdj);
		}
		if (pubAdj != NULL) {
			CFDictionarySetValue(copy, kSecPublicKeyAttrs, pubAdj);
		}
	}
	if (privAdj != NULL) CFRelease(privAdj);
	if (pubAdj != NULL) CFRelease(pubAdj);
	return copy;
}

static OSStatus (*orig_SecItemAdd)(CFDictionaryRef, CFTypeRef *) = NULL;
static OSStatus (*orig_SecItemUpdate)(CFDictionaryRef, CFDictionaryRef) = NULL;
static OSStatus (*orig_SecItemCopyMatching)(CFDictionaryRef, CFTypeRef *) = NULL;

static OSStatus
hook_SecItemAdd(CFDictionaryRef attrs, CFTypeRef *result)
{
	OSStatus (*fn)(CFDictionaryRef, CFTypeRef *) = orig_SecItemAdd ? orig_SecItemAdd : SecItemAdd;
	if (!g_is_kc_proc || t_in_sec > 0 || attrs == NULL) {
		return fn(attrs, result);
	}
	t_in_sec++;
	CFDictionaryRef adj = elish_adjust_kc_dict(attrs);
	OSStatus st = fn(adj != NULL ? adj : attrs, result);
	if (adj != NULL) CFRelease(adj);
	t_in_sec--;
	return st;
}

static OSStatus
hook_SecItemUpdate(CFDictionaryRef query, CFDictionaryRef attrs)
{
	OSStatus (*fn)(CFDictionaryRef, CFDictionaryRef) = orig_SecItemUpdate ? orig_SecItemUpdate : SecItemUpdate;
	if (!g_is_kc_proc || t_in_sec > 0 || attrs == NULL) {
		return fn(query, attrs);
	}
	t_in_sec++;
	CFDictionaryRef adj = elish_adjust_kc_dict(attrs);
	OSStatus st = fn(query, adj != NULL ? adj : attrs);
	if (adj != NULL) CFRelease(adj);
	t_in_sec--;
	return st;
}

static OSStatus
hook_SecItemCopyMatching(CFDictionaryRef query, CFTypeRef *result)
{
	OSStatus (*fn)(CFDictionaryRef, CFTypeRef *) = orig_SecItemCopyMatching ? orig_SecItemCopyMatching : SecItemCopyMatching;
	return fn(query, result);
}

ELISH_DYLD_INTERPOSE(hook_SecItemAdd, SecItemAdd);
ELISH_DYLD_INTERPOSE(hook_SecItemUpdate, SecItemUpdate);
ELISH_DYLD_INTERPOSE(hook_SecItemCopyMatching, SecItemCopyMatching);

static void
install_kc_fishhook(void)
{
	if (!g_is_kc_proc) {
		return;
	}
	struct rebinding rebs[3] = {
		{ "SecItemAdd", (void *)hook_SecItemAdd, (void **)&orig_SecItemAdd },
		{ "SecItemUpdate", (void *)hook_SecItemUpdate, (void **)&orig_SecItemUpdate },
		{ "SecItemCopyMatching", (void *)hook_SecItemCopyMatching, (void **)&orig_SecItemCopyMatching },
	};
	(void)rebind_symbols(rebs, 3);
}

/* ============================================================================
 * PART 2: Loopback Anisette-v3 HTTP client (http://127.0.0.1:6969)
 * ============================================================================ */
static NSURLSession *
elish_http_session(void)
{
	static NSURLSession *s = nil;
	static dispatch_once_t once;
	dispatch_once(&once, ^{
		NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
		cfg.timeoutIntervalForRequest = 20.0;
		cfg.timeoutIntervalForResource = 25.0;
		cfg.URLCache = nil;
		cfg.HTTPCookieStorage = nil;
		s = [NSURLSession sessionWithConfiguration:cfg];
	});
	return s;
}

static NSString *
elish_anisette_url(void)
{
	int fd = open(RW_ANISETTE_URL_PATH, O_RDONLY);
	if (fd < 0) {
		return @"http://127.0.0.1:6969";
	}
	char raw[256];
	ssize_t n = read(fd, raw, sizeof(raw) - 1u);
	close(fd);
	if (n <= 0) {
		return @"http://127.0.0.1:6969";
	}
	raw[n] = '\0';
	char clean[256];
	if (!rw_anisette_sanitize_url(raw, clean, sizeof(clean))) {
		return nil; /* Explicitly disabled (e.g. "off") */
	}
	return [NSString stringWithUTF8String:clean];
}

static NSData *
elish_sync_http(NSURLRequest *req, long *status_out)
{
	if (status_out) *status_out = 0;
	dispatch_semaphore_t sem = dispatch_semaphore_create(0);
	__block NSData *outData = nil;
	__block long status = 0;
	NSURLSessionDataTask *task = [elish_http_session() dataTaskWithRequest:req
	    completionHandler:^(NSData *data, NSURLResponse *resp, NSError *err) {
		if (err == nil && [resp isKindOfClass:[NSHTTPURLResponse class]]) {
			status = (long)[(NSHTTPURLResponse *)resp statusCode];
			if (data != nil && data.length <= 65536u) {
				outData = data;
			}
		}
		dispatch_semaphore_signal(sem);
	}];
	[task resume];
	if (dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, (int64_t)(8LL * NSEC_PER_SEC))) != 0) {
		[task cancel];
		return nil;
	}
	if (status_out) *status_out = status;
	return outData;
}

static NSDictionary *
elish_fetch_anisette(bool include_gsa_meta)
{
	if (t_in_fetch > 0) {
		return nil;
	}
	pthread_mutex_lock(&g_cb_mu);
	int64_t until = g_cb_until_ms;
	pthread_mutex_unlock(&g_cb_mu);
	if (elish_now_ms() < until) {
		return nil;
	}
	NSString *base = elish_anisette_url();
	if (base == nil) {
		return nil;
	}
	NSURL *url = [NSURL URLWithString:base];
	if (url == nil) {
		return nil;
	}
	t_in_fetch++;
	const bool isLocal6969 = [base isEqualToString:@"http://127.0.0.1:6969"] ||
	                         [base isEqualToString:@"http://127.0.0.1:6969/"];
	long st = 0;
	NSData *body = nil;
	for (int attempt = 0; attempt < 3; attempt++) {
		if (isLocal6969) {
			body = elish_loopback_get("/", &st, 6000);
		} else {
			NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url];
			req.HTTPMethod = @"GET";
			[req setValue:@"RedwoodAnisette/1.0" forHTTPHeaderField:@"User-Agent"];
			[req setValue:@"application/json" forHTTPHeaderField:@"Accept"];
			body = elish_sync_http(req, &st);
		}
		if (st == 200 && body.length > 0) {
			break;
		}
		if (st != 0 && st != 503) {
			break;
		}
		usleep(150000);
	}
	t_in_fetch--;

	if (st == 0 || st == 503) {
		pthread_mutex_lock(&g_cb_mu);
		g_cb_until_ms = elish_now_ms() + 3000LL;
		pthread_mutex_unlock(&g_cb_mu);
		elish_log("[elish-appleid][%s] anisette HTTP failed status=%ld stage=%d errno=%d\n",
		    g_proc, st, g_last_lb_stage, g_last_lb_errno);
		return nil;
	}
	if (st != 200 || body == nil) {
		return nil;
	}
	id parsed = [NSJSONSerialization JSONObjectWithData:body options:0 error:nil];
	if (![parsed isKindOfClass:[NSDictionary class]]) {
		return nil;
	}
	NSDictionary *dict = (NSDictionary *)parsed;
	id otp = dict[@"X-Apple-I-MD"];
	id mid = dict[@"X-Apple-I-MD-M"];
	if (![otp isKindOfClass:[NSString class]] || [(NSString *)otp length] == 0 ||
	    ![mid isKindOfClass:[NSString class]] || [(NSString *)mid length] == 0) {
		return nil;
	}
	NSMutableDictionary *out = [NSMutableDictionary dictionaryWithCapacity:8];
	static NSString *const kPubKeys[] = {
		@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO",
		@"X-Apple-I-MD-LU", @"X-Apple-I-SRL-NO", @"X-Apple-I-TimeZone",
		@"X-Apple-I-Client-Time", @"X-Apple-Locale",
	};
	for (size_t i = 0; i < sizeof(kPubKeys) / sizeof(kPubKeys[0]); i++) {
		id v = dict[kPubKeys[i]];
		if ([v isKindOfClass:[NSString class]] && [(NSString *)v length] > 0) {
			out[kPubKeys[i]] = v;
		}
	}
	if (include_gsa_meta) {
		id ci = dict[@"X-Redwood-GSA-Client-Info"];
		id did = dict[@"X-Redwood-GSA-Device-Id"];
		if ([ci isKindOfClass:[NSString class]] && [(NSString *)ci length] > 0) {
			out[@"X-Redwood-GSA-Client-Info"] = ci;
		}
		if ([did isKindOfClass:[NSString class]] && [(NSString *)did length] > 0) {
			out[@"X-Redwood-GSA-Device-Id"] = did;
		}
	}
	return out;
}

static bool
elish_reprovision_anisette(void)
{
	int64_t now = elish_now_ms();
	int64_t last = __atomic_load_n(&g_reprov_last_ms, __ATOMIC_ACQUIRE);
	if (last != 0 && (now - last) < 15000LL) {
		return elish_fetch_anisette(false) != nil;
	}
	__atomic_store_n(&g_reprov_last_ms, now, __ATOMIC_RELEASE);
	NSString *base = elish_anisette_url();
	if (base == nil) return false;
	const bool isLocal6969 = [base isEqualToString:@"http://127.0.0.1:6969"] ||
	                         [base isEqualToString:@"http://127.0.0.1:6969/"];
	long st = 0;
	t_in_fetch++;
	NSData *d = nil;
	if (isLocal6969) {
		d = elish_loopback_get("/reprovision", &st, 10000);
	} else {
		NSString *trimmed = [base hasSuffix:@"/"] ? [base substringToIndex:base.length - 1] : base;
		NSURL *u = [NSURL URLWithString:[trimmed stringByAppendingString:@"/reprovision"]];
		if (u != nil) {
			NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:u];
			req.HTTPMethod = @"GET";
			d = elish_sync_http(req, &st);
		}
	}
	t_in_fetch--;
	__atomic_store_n(&g_gsa_ts_ms, 0LL, __ATOMIC_RELEASE);
	elish_log("[elish-appleid][%s] /reprovision status=%ld len=%lu\n", g_proc, st, (unsigned long)d.length);
	return (st == 200 && d.length > 0) || (elish_fetch_anisette(false) != nil);
}

static bool
elish_get_gsa_identity(NSString *__autoreleasing *ci_out,
                       NSString *__autoreleasing *did_out,
                       NSString *__autoreleasing *lu_out)
{
	int64_t now = elish_now_ms();
	int64_t ts = __atomic_load_n(&g_gsa_ts_ms, __ATOMIC_ACQUIRE);
	if (ts != 0 && (now - ts) < 60000LL) {
		pthread_mutex_lock(&g_gsa_id_mu);
		NSString *ci = g_gsa_ci;
		NSString *did = g_gsa_did;
		NSString *lu = g_gsa_lu;
		pthread_mutex_unlock(&g_gsa_id_mu);
		if (ci.length > 0 && did.length > 0) {
			if (ci_out) *ci_out = ci;
			if (did_out) *did_out = did;
			if (lu_out) *lu_out = lu;
			return true;
		}
	}
	NSDictionary *h = elish_fetch_anisette(true);
	NSString *ci = [h[@"X-Redwood-GSA-Client-Info"] isKindOfClass:[NSString class]] ? h[@"X-Redwood-GSA-Client-Info"] : nil;
	NSString *did = [h[@"X-Redwood-GSA-Device-Id"] isKindOfClass:[NSString class]] ? h[@"X-Redwood-GSA-Device-Id"] : nil;
	NSString *lu = [h[@"X-Apple-I-MD-LU"] isKindOfClass:[NSString class]] ? h[@"X-Apple-I-MD-LU"] : nil;
	if (ci.length == 0 || did.length == 0) {
		return false;
	}
	pthread_mutex_lock(&g_gsa_id_mu);
	g_gsa_ci = [ci copy];
	g_gsa_did = [did copy];
	g_gsa_lu = [lu copy];
	pthread_mutex_unlock(&g_gsa_id_mu);
	__atomic_store_n(&g_gsa_ts_ms, now, __ATOMIC_RELEASE);
	if (ci_out) *ci_out = ci;
	if (did_out) *did_out = did;
	if (lu_out) *lu_out = lu;
	return true;
}

static bool
elish_url_is_gsa_or_icloud(NSString *urlStr, bool *is_icloud_out)
{
	if (is_icloud_out) *is_icloud_out = false;
	if (urlStr.length == 0) return false;
	NSURL *u = [NSURL URLWithString:urlStr];
	NSString *host = u.host.lowercaseString;
	if (host.length == 0) return false;
	if ([host isEqualToString:@"gsa.apple.com"] ||
	    [host isEqualToString:@"gsas.apple.com"] ||
	    [host isEqualToString:@"idmsa.apple.com"]) {
		return true;
	}
	if (g_is_icloud_align_proc &&
	    ([host isEqualToString:@"icloud.com"] || [host hasSuffix:@".icloud.com"])) {
		if (is_icloud_out) *is_icloud_out = true;
		return true;
	}
	return false;
}

static void
elish_apply_gsa_identity(NSMutableURLRequest *mreq, NSDictionary *hdrs)
{
	if (mreq == nil) return;
	bool isIcloud = false;
	if (!elish_url_is_gsa_or_icloud(mreq.URL.absoluteString, &isIcloud)) {
		return;
	}
	NSString *ci = [hdrs[@"X-Redwood-GSA-Client-Info"] isKindOfClass:[NSString class]] ? hdrs[@"X-Redwood-GSA-Client-Info"] : nil;
	NSString *did = [hdrs[@"X-Redwood-GSA-Device-Id"] isKindOfClass:[NSString class]] ? hdrs[@"X-Redwood-GSA-Device-Id"] : nil;
	NSString *lu = [hdrs[@"X-Apple-I-MD-LU"] isKindOfClass:[NSString class]] ? hdrs[@"X-Apple-I-MD-LU"] : nil;
	if (ci.length == 0 || did.length == 0) {
		(void)elish_get_gsa_identity(&ci, &did, &lu);
	}
	if (ci.length > 0 && did.length > 0) {
		[mreq setValue:ci forHTTPHeaderField:@"X-MMe-Client-Info"];
		[mreq setValue:did forHTTPHeaderField:@"X-Mme-Device-Id"];
		[mreq setValue:did forHTTPHeaderField:@"X-Apple-I-Provisioning-Device-Id"];
		if (isIcloud) {
			[mreq setValue:did forHTTPHeaderField:@"Device-UDID"];
			[mreq setValue:did forHTTPHeaderField:@"X-Apple-Device-Id"];
			if ([mreq valueForHTTPHeaderField:@"X-Client-UDID"] != nil) {
				[mreq setValue:did forHTTPHeaderField:@"X-Client-UDID"];
			}
		}
		if (lu.length > 0) {
			[mreq setValue:lu forHTTPHeaderField:@"X-Apple-I-MD-LU"];
		}
	}
}

static id
elish_build_ak_anisette(NSDictionary *hdrs)
{
	if (hdrs == nil) return nil;
	Class cls = objc_getClass("AKAnisetteData");
	if (cls == Nil) return nil;
	id obj = ((id (*)(id, SEL))objc_msgSend)((id)cls, sel_registerName("alloc"));
	obj = obj ? ((id (*)(id, SEL))objc_msgSend)(obj, sel_registerName("init")) : nil;
	if (obj == nil) return nil;
	NSString *mid = hdrs[@"X-Apple-I-MD-M"];
	NSString *otp = hdrs[@"X-Apple-I-MD"];
	NSString *riStr = hdrs[@"X-Apple-I-MD-RINFO"];
	uint64_t rinfo = rw_anisette_parse_rinfo(riStr ? riStr.UTF8String : NULL);
	((void (*)(id, SEL, id))objc_msgSend)(obj, sel_registerName("setMachineID:"), mid);
	((void (*)(id, SEL, id))objc_msgSend)(obj, sel_registerName("setOneTimePassword:"), otp);
	((void (*)(id, SEL, uint64_t))objc_msgSend)(obj, sel_registerName("setRoutingInfo:"), rinfo);
	return obj;
}

static id
elish_build_ak_attestation(NSDictionary *hdrs)
{
	if (hdrs == nil) return nil;
	Class cls = objc_getClass("AKAttestationData");
	if (cls == Nil) return nil;
	NSMutableDictionary *d = [NSMutableDictionary dictionaryWithCapacity:4];
	for (NSString *k in @[ @"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU" ]) {
		if (hdrs[k]) d[k] = hdrs[k];
	}
	if (!d[@"X-Apple-I-MD"] || !d[@"X-Apple-I-MD-M"]) return nil;
	id obj = ((id (*)(id, SEL))objc_msgSend)((id)cls, sel_registerName("alloc"));
	return obj ? ((id (*)(id, SEL, id))objc_msgSend)(obj, sel_registerName("initWithDictionary:"), d) : nil;
}

static id
elish_build_ak_baa(NSDictionary *hdrs)
{
	id akd = elish_build_ak_anisette(hdrs);
	if (akd == nil) return nil;
	Class cls = objc_getClass("AKBAAAttestationData");
	if (cls == Nil) return nil;
	id baa = ((id (*)(id, SEL))objc_msgSend)((id)cls, sel_registerName("alloc"));
	baa = baa ? ((id (*)(id, SEL))objc_msgSend)(baa, sel_registerName("init")) : nil;
	if (baa == nil) return nil;
	SEL upd = sel_registerName("updateFromAnisetteData:");
	if ([baa respondsToSelector:upd]) {
		((void (*)(id, SEL, id))objc_msgSend)(baa, upd, akd);
	}
	SEL excl = sel_registerName("setClientOrHostExcludesBAA:");
	if ([baa respondsToSelector:excl]) {
		((void (*)(id, SEL, BOOL))objc_msgSend)(baa, excl, YES);
	}
	return baa;
}

/* ============================================================================
 * PART 3: AuthKit / AppleAccount / AMS ObjC hooks
 * ============================================================================ */
static BOOL (*orig_ak_strong_id)(id, SEL);
static BOOL hook_ak_strong_id(id self, SEL _cmd) {
	if (g_is_baa_proc && elish_anisette_url() != nil) return NO;
	return orig_ak_strong_id ? orig_ak_strong_id(self, _cmd) : NO;
}

static void (*orig_ak_excl_baa)(id, SEL, id, id, void (^)(BOOL, NSError *));
static void hook_ak_excl_baa(id self, SEL _cmd, id p, id h, void (^cb)(BOOL, NSError *)) {
	if (g_is_baa_proc && cb && elish_anisette_url() != nil) {
		void (^copy)(BOOL, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ copy(YES, nil); });
		return;
	}
	if (orig_ak_excl_baa) orig_ak_excl_baa(self, _cmd, p, h, cb);
}

static BOOL (*orig_nat_vm_baa)(id, SEL);
static BOOL hook_nat_vm_baa(id self, SEL _cmd) {
	if (g_is_baa_proc && elish_anisette_url() != nil) return YES;
	return orig_nat_vm_baa ? orig_nat_vm_baa(self, _cmd) : NO;
}

static NSDictionary *(*orig_baa_all_hdrs)(id, SEL);
static NSDictionary *hook_baa_all_hdrs(id self, SEL _cmd) {
	NSDictionary *orig = orig_baa_all_hdrs ? orig_baa_all_hdrs(self, _cmd) : nil;
	if (!g_is_baa_proc || t_in_baa > 0 || elish_anisette_url() == nil) return orig;
	if ([orig isKindOfClass:[NSDictionary class]] && orig[@"X-Apple-I-MD"] && orig[@"X-Apple-I-MD-M"]) {
		return orig;
	}
	t_in_baa++;
	NSDictionary *h = elish_fetch_anisette(false);
	t_in_baa--;
	if (!h) return orig;
	NSMutableDictionary *m = orig ? [orig mutableCopy] : [NSMutableDictionary dictionary];
	for (NSString *k in h) {
		if (![k hasPrefix:@"X-Redwood-"]) m[k] = h[k];
	}
	return m;
}

static void (*orig_nat_fetch)(id, SEL, BOOL, void (^)(id, NSError *));
static void hook_nat_fetch(id self, SEL _cmd, BOOL prov, void (^cb)(id, NSError *)) {
	if (cb && elish_anisette_url() != nil) {
		void (^copy)(id, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			NSDictionary *h = elish_fetch_anisette(false);
			id akd = elish_build_ak_anisette(h);
			if (akd) {
				elish_log("[elish-appleid][%s] AKNativeAnisetteService relay OK\n", g_proc);
				copy(akd, nil);
				return;
			}
			if (orig_nat_fetch) orig_nat_fetch(self, _cmd, prov, copy);
			else copy(nil, nil);
		});
		return;
	}
	if (orig_nat_fetch) orig_nat_fetch(self, _cmd, prov, cb);
}

static void (*orig_nat_prov)(id, SEL, void (^)(BOOL, NSError *));
static void hook_nat_prov(id self, SEL _cmd, void (^cb)(BOOL, NSError *)) {
	if (cb && elish_anisette_url() != nil) {
		void (^copy)(BOOL, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			copy(elish_fetch_anisette(false) != nil, nil);
		});
		return;
	}
	if (orig_nat_prov) orig_nat_prov(self, _cmd, cb);
}

static void (*orig_nat_sync)(id, SEL, id, void (^)(BOOL, NSError *));
static void hook_nat_sync(id self, SEL _cmd, id sim, void (^cb)(BOOL, NSError *)) {
	if (cb && elish_anisette_url() != nil) {
		void (^copy)(BOOL, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			copy(elish_fetch_anisette(false) != nil, nil);
		});
		return;
	}
	if (orig_nat_sync) orig_nat_sync(self, _cmd, sim, cb);
}

static void (*orig_nat_erase)(id, SEL, void (^)(BOOL, NSError *));
static void hook_nat_erase(id self, SEL _cmd, void (^cb)(BOOL, NSError *)) {
	if (cb && elish_anisette_url() != nil) {
		void (^copy)(BOOL, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			copy(elish_reprovision_anisette(), nil);
		});
		return;
	}
	if (orig_nat_erase) orig_nat_erase(self, _cmd, cb);
}

static void (*orig_nat_legacy)(id, SEL, id, void (^)(id, NSError *));
static void hook_nat_legacy(id self, SEL _cmd, id dsid, void (^cb)(id, NSError *)) {
	if (cb && elish_anisette_url() != nil) {
		void (^copy)(id, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			id akd = elish_build_ak_anisette(elish_fetch_anisette(false));
			if (akd) { copy(akd, nil); return; }
			if (orig_nat_legacy) orig_nat_legacy(self, _cmd, dsid, copy);
			else copy(nil, nil);
		});
		return;
	}
	if (orig_nat_legacy) orig_nat_legacy(self, _cmd, dsid, cb);
}

static void (*orig_svc_fetch)(id, SEL, id, BOOL, void (^)(id, NSError *));
static void hook_svc_fetch(id self, SEL _cmd, id ctx, BOOL prov, void (^cb)(id, NSError *)) {
	if (cb && elish_anisette_url() != nil) {
		void (^copy)(id, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			id akd = elish_build_ak_anisette(elish_fetch_anisette(false));
			if (akd) {
				elish_log("[elish-appleid][%s] AKAnisetteProvisioningService relay OK\n", g_proc);
				copy(akd, nil);
				return;
			}
			if (orig_svc_fetch) orig_svc_fetch(self, _cmd, ctx, prov, copy);
			else copy(nil, nil);
		});
		return;
	}
	if (orig_svc_fetch) orig_svc_fetch(self, _cmd, ctx, prov, cb);
}

static void (*orig_svc_fetch_dev)(id, SEL, BOOL, id, void (^)(id, NSError *));
static void hook_svc_fetch_dev(id self, SEL _cmd, BOOL prov, id dev, void (^cb)(id, NSError *)) {
	if (cb && elish_anisette_url() != nil) {
		void (^copy)(id, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			id akd = elish_build_ak_anisette(elish_fetch_anisette(false));
			if (akd) { copy(akd, nil); return; }
			if (orig_svc_fetch_dev) orig_svc_fetch_dev(self, _cmd, prov, dev, copy);
			else copy(nil, nil);
		});
		return;
	}
	if (orig_svc_fetch_dev) orig_svc_fetch_dev(self, _cmd, prov, dev, cb);
}

static void (*orig_svc_att_dev)(id, SEL, id, id, void (^)(id, NSError *));
static void hook_svc_att_dev(id self, SEL _cmd, id dev, id req, void (^cb)(id, NSError *)) {
	if (cb && elish_anisette_url() != nil) {
		void (^copy)(id, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			id att = elish_build_ak_attestation(elish_fetch_anisette(false));
			if (att) { copy(att, nil); return; }
			if (orig_svc_att_dev) orig_svc_att_dev(self, _cmd, dev, req, copy);
			else copy(nil, nil);
		});
		return;
	}
	if (orig_svc_att_dev) orig_svc_att_dev(self, _cmd, dev, req, cb);
}

static id (*orig_apc_data_err)(id, SEL, NSError **);
static id hook_apc_data_err(id self, SEL _cmd, NSError **err) {
	if (elish_anisette_url() != nil) {
		id akd = elish_build_ak_anisette(elish_fetch_anisette(false));
		if (akd) { if (err) *err = nil; return akd; }
	}
	return orig_apc_data_err ? orig_apc_data_err(self, _cmd, err) : nil;
}

static void (*orig_apc_data_comp)(id, SEL, void (^)(id, NSError *));
static void hook_apc_data_comp(id self, SEL _cmd, void (^cb)(id, NSError *)) {
	if (cb && elish_anisette_url() != nil) {
		void (^copy)(id, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			id akd = elish_build_ak_anisette(elish_fetch_anisette(false));
			if (akd) { copy(akd, nil); return; }
			if (orig_apc_data_comp) orig_apc_data_comp(self, _cmd, copy);
			else copy(nil, nil);
		});
		return;
	}
	if (orig_apc_data_comp) orig_apc_data_comp(self, _cmd, cb);
}

static id (*orig_apc_req_err)(id, SEL, id, NSError **);
static id hook_apc_req_err(id self, SEL _cmd, id req, NSError **err) {
	if (elish_anisette_url() != nil) {
		id akd = elish_build_ak_anisette(elish_fetch_anisette(false));
		if (akd) { if (err) *err = nil; return akd; }
	}
	return orig_apc_req_err ? orig_apc_req_err(self, _cmd, req, err) : nil;
}

static id (*orig_apc_fetch_err)(id, SEL, BOOL, NSError **);
static id hook_apc_fetch_err(id self, SEL _cmd, BOOL prov, NSError **err) {
	if (elish_anisette_url() != nil) {
		id akd = elish_build_ak_anisette(elish_fetch_anisette(false));
		if (akd) { if (err) *err = nil; return akd; }
	}
	return orig_apc_fetch_err ? orig_apc_fetch_err(self, _cmd, prov, err) : nil;
}

static void (*orig_apc_fetch_comp)(id, SEL, BOOL, void (^)(id, NSError *));
static void hook_apc_fetch_comp(id self, SEL _cmd, BOOL prov, void (^cb)(id, NSError *)) {
	if (cb && elish_anisette_url() != nil) {
		void (^copy)(id, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			id akd = elish_build_ak_anisette(elish_fetch_anisette(false));
			if (akd) { copy(akd, nil); return; }
			if (orig_apc_fetch_comp) orig_apc_fetch_comp(self, _cmd, prov, copy);
			else copy(nil, nil);
		});
		return;
	}
	if (orig_apc_fetch_comp) orig_apc_fetch_comp(self, _cmd, prov, cb);
}

static void (*orig_ak_add_ani)(id, SEL);
static void hook_ak_add_ani(id self, SEL _cmd) {
	if (elish_anisette_url() != nil && [self isKindOfClass:[NSMutableURLRequest class]]) {
		NSMutableURLRequest *mreq = (NSMutableURLRequest *)self;
		bool wantAlign = elish_url_is_gsa_or_icloud(mreq.URL.absoluteString, NULL);
		NSDictionary *h = elish_fetch_anisette(wantAlign);
		if (h != nil) {
			for (NSString *k in h) {
				if (![k hasPrefix:@"X-Redwood-"]) {
					[mreq setValue:h[k] forHTTPHeaderField:k];
				}
			}
			if (wantAlign) elish_apply_gsa_identity(mreq, h);
			return;
		}
	}
	if (orig_ak_add_ani) orig_ak_add_ani(self, _cmd);
}

static void (*orig_ak_add_att)(id, SEL);
static void hook_ak_add_att(id self, SEL _cmd) {
	if (orig_ak_add_att) orig_ak_add_att(self, _cmd);
	if (elish_anisette_url() != nil && [self isKindOfClass:[NSMutableURLRequest class]]) {
		NSMutableURLRequest *mreq = (NSMutableURLRequest *)self;
		if (elish_url_is_gsa_or_icloud(mreq.URL.absoluteString, NULL)) {
			NSDictionary *h = elish_fetch_anisette(true);
			if (h) {
				for (NSString *k in @[ @"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU" ]) {
					if (h[k]) [mreq setValue:h[k] forHTTPHeaderField:k];
				}
				elish_apply_gsa_identity(mreq, h);
			}
		}
	}
}

static void (*orig_ak_add_ci)(id, SEL);
static void hook_ak_add_ci(id self, SEL _cmd) {
	if (orig_ak_add_ci) orig_ak_add_ci(self, _cmd);
	if (elish_anisette_url() != nil && [self isKindOfClass:[NSMutableURLRequest class]]) {
		elish_apply_gsa_identity((NSMutableURLRequest *)self, nil);
	}
}

static void (*orig_ak_add_udid)(id, SEL);
static void hook_ak_add_udid(id self, SEL _cmd) {
	if (orig_ak_add_udid) orig_ak_add_udid(self, _cmd);
	if (elish_anisette_url() != nil && [self isKindOfClass:[NSMutableURLRequest class]]) {
		elish_apply_gsa_identity((NSMutableURLRequest *)self, nil);
	}
}

static id (*orig_aa_dev_prov)(id, SEL);
static id hook_aa_dev_prov(id self, SEL _cmd) {
	if (g_is_aa_proc && elish_anisette_url() != nil) {
		NSDictionary *h = elish_fetch_anisette(false);
		Class infoCls = objc_getClass("AADeviceProvisioningInfo");
		if (h && infoCls && h[@"X-Apple-I-MD-M"] && h[@"X-Apple-I-MD"]) {
			id obj = ((id (*)(id, SEL))objc_msgSend)((id)infoCls, sel_registerName("alloc"));
			SEL initSel = sel_registerName("initWithDSID:mid:otp:");
			if (obj && [obj respondsToSelector:initSel]) {
				NSString *dsid = @"";
				Ivar iv = class_getInstanceVariable([self class], "_dsid");
				if (iv) {
					id v = object_getIvar(self, iv);
					if ([v isKindOfClass:[NSString class]]) dsid = v;
				}
				return ((id (*)(id, SEL, id, id, id))objc_msgSend)(obj, initSel, dsid, h[@"X-Apple-I-MD-M"], h[@"X-Apple-I-MD"]);
			}
		}
	}
	return orig_aa_dev_prov ? orig_aa_dev_prov(self, _cmd) : nil;
}

static void (*orig_aa_absinthe)(id, SEL, id, id, void (^)(NSDictionary *, NSError *));
static void hook_aa_absinthe(id self, SEL _cmd, id data, id flowId, void (^cb)(NSDictionary *, NSError *)) {
	if (g_is_aa_proc && cb && elish_anisette_url() != nil) {
		void (^copy)(NSDictionary *, NSError *) = [cb copy];
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ copy(@{}, nil); });
		return;
	}
	if (orig_aa_absinthe) orig_aa_absinthe(self, _cmd, data, flowId, cb);
}

static id (*orig_aa_base_req)(id, SEL);
static id hook_aa_base_req(id self, SEL _cmd) {
	id req = orig_aa_base_req ? orig_aa_base_req(self, _cmd) : nil;
	if ([req isKindOfClass:[NSMutableURLRequest class]] && elish_anisette_url() != nil) {
		elish_apply_gsa_identity((NSMutableURLRequest *)req, nil);
	}
	return req;
}

static id (*orig_ams_ani_hdrs)(id, SEL, id, id, long);
static id hook_ams_ani_hdrs(id self, SEL _cmd, id req, id acct, long type) {
	if (type == 2 && !g_is_appstore && !g_is_weather_proc && elish_anisette_url() != nil) {
		NSString *base = elish_anisette_url();
		NSString *trimmed = [base hasSuffix:@"/"] ? [base substringToIndex:base.length - 1] : base;
		NSURL *u = [NSURL URLWithString:[trimmed stringByAppendingString:@"/store"]];
		if (u && t_in_fetch == 0) {
			NSMutableURLRequest *r = [NSMutableURLRequest requestWithURL:u];
			r.HTTPMethod = @"GET";
			long st = 0;
			t_in_fetch++;
			NSData *d = elish_sync_http(r, &st);
			t_in_fetch--;
			if (st == 200 && d.length > 0) {
				id j = [NSJSONSerialization JSONObjectWithData:d options:0 error:nil];
				if ([j isKindOfClass:[NSDictionary class]] && j[@"X-Apple-AMD"] && j[@"X-Apple-AMD-M"]) {
					return @{ @"X-Apple-AMD": j[@"X-Apple-AMD"], @"X-Apple-AMD-M": j[@"X-Apple-AMD-M"] };
				}
			}
		}
	}
	return orig_ams_ani_hdrs ? orig_ams_ani_hdrs(self, _cmd, req, acct, type) : nil;
}

/* ============================================================================
 * PART 5: Store catalog, storefront, PAT fast-fallback & HTTP/3 opt-out
 * ============================================================================ */

static const char *const kElishAbsintheJSON =
	"[{\"criteria\":{\"path\":\"/buyProduct\",\"buyParams\":{\"addFunds\":\"true\"},\"host\":\"buy.itunes.apple.com\"},\"body\":true},"
	"{\"headers\":[\"X-Apple-I-Client-Time\"],\"criteria\":{\"regex\":\"^https://.*-?buy[.]itunes[.]apple[.]com.*/offers/device($|[?].*)\"},\"body\":true},"
	"{\"criteria\":{\"regex\":\"^(http|https)://.*-?buy[.]itunes[.]apple[.]com/commerce/adoption/eligibility.*\"},\"body\":true},"
	"{\"criteria\":{\"regex\":\"^(http|https)://.*-?buy[.]itunes[.]apple[.]com/WebObjects/MZFinance[.]woa/wa((/com[.]apple[.]jingle[.]app[.]finance[.]DirectAction)?)/adopt.*\"},\"body\":false,\"params\":[\"udid\",\"serial-no\"]},"
	"{\"criteria\":{\"regex\":\"^(http|https)://play[.]itunes[.]apple[.]com/WebObjects/MZPlay[.]woa/wa/eligibility/deviceAccountCheck.*\"},\"body\":true},"
	"{\"criteria\":{\"regex\":\"^(http|https)://musicstatus[.]itunes[.]apple[.]com/v1/eligibility/deviceAccountCheck.*\"},\"body\":true},"
	"{\"criteria\":{\"regex\":\"^(http|https)://mzstorekit(-sb)?[.]itunes[.]apple[.]com/inApps/v1/refund.*\"},\"body\":false,\"params\":[\"guid\"]},"
	"{\"criteria\":{\"path\":\"/v1/owl/signToken\",\"host\":\"news-client.apple.com\",\"params\":[\"udid\",\"serial-no\"]},\"body\":true},"
	"{\"criteria\":{\"path\":\"/account/reengagement/token/evaluate\"},\"body\":true},"
	"{\"criteria\":{\"path\":\"/adAttribution/reengagement/token/evaluate\"},\"body\":true}]";

static bool
elish_sf_valid(const char *s)
{
	if (s == NULL || s[0] < '0' || s[0] > '9') return false;
	size_t n = 0;
	while (s[n] >= '0' && s[n] <= '9') n++;
	return (n >= 6 && n <= 8);
}

static NSString *
elish_get_storefront(void)
{
	pthread_mutex_lock(&g_storefront_mu);
	if (g_storefront == nil) {
		int fd = open(ELISH_RUNTIME_SF_PATH, O_RDONLY);
		if (fd >= 0) {
			char buf[64] = "";
			ssize_t nr = read(fd, buf, sizeof(buf) - 1);
			close(fd);
			if (nr > 0) {
				buf[nr] = '\0';
				char *nl = strpbrk(buf, "\r\n");
				if (nl) *nl = '\0';
				if (elish_sf_valid(buf)) {
					g_storefront = [NSString stringWithUTF8String:buf];
					g_storefront_synced = true;
				}
			}
		}
	}
	NSString *sf = g_storefront != nil ? [g_storefront copy] : @ELISH_DEFAULT_STOREFRONT;
	pthread_mutex_unlock(&g_storefront_mu);
	return sf;
}

static void
elish_sync_storefront(id sfObj, const char *src)
{
	if (![sfObj isKindOfClass:[NSString class]]) return;
	NSString *sf = [(NSString *)sfObj stringByTrimmingCharactersInSet:
	    [NSCharacterSet whitespaceAndNewlineCharacterSet]];
	const char *sfs = sf.UTF8String;
	if (!elish_sf_valid(sfs)) return;
	bool changed = false;
	pthread_mutex_lock(&g_storefront_mu);
	if (!g_storefront_synced || g_storefront == nil || ![g_storefront isEqualToString:sf]) {
		g_storefront = [sf copy];
		g_storefront_synced = true;
		changed = true;
	}
	pthread_mutex_unlock(&g_storefront_mu);
	if (changed) {
		int fd = open(ELISH_RUNTIME_SF_PATH, O_WRONLY | O_CREAT | O_TRUNC, 0666);
		if (fd >= 0) {
			char line[80];
			int ln = snprintf(line, sizeof(line), "%s\n", sfs);
			if (ln > 0) (void)write(fd, line, (size_t)ln);
			close(fd);
		}
		elish_log("[elish-appleid][%s] storefront=%s (src=%s)\n", g_proc, sfs, src ? src : "?");
	}
}

static bool
elish_acct_is_local(id acct)
{
	if (acct == nil) return true;
	SEL localSel = sel_registerName("ams_isLocalAccount");
	if ([acct respondsToSelector:localSel]) {
		return ((BOOL (*)(id, SEL))objc_msgSend)(acct, localSel) != NO;
	}
	return false;
}

static id
elish_resolve_sf(id was, bool allow_sync, const char *src)
{
	const char *ws = [was isKindOfClass:[NSString class]] ? [(NSString *)was UTF8String] : NULL;
	if (elish_sf_valid(ws)) {
		if (allow_sync) elish_sync_storefront(was, src);
		return was;
	}
	return elish_get_storefront();
}

static void (*orig_pat_fetch)(id, SEL, dispatch_queue_t, id);
static void
hook_pat_fetch(id self, SEL _cmd, dispatch_queue_t queue, id handler)
{
	(void)self; (void)_cmd;
	if (handler == nil) return;
	static int logged = 0;
	if (__atomic_fetch_add(&logged, 1, __ATOMIC_RELAXED) < 2) {
		elish_log("[elish-appleid][%s] PAT fast fallback\n", g_proc);
	}
	void (^done)(NSData *, NSError *) = [(void (^)(NSData *, NSError *))handler copy];
	NSError *err = [NSError errorWithDomain:@"NSPErrorDomain" code:1
	    userInfo:@{ NSLocalizedDescriptionKey: @"PAT unavailable" }];
	dispatch_queue_t q = queue != nil ? queue : dispatch_get_global_queue(QOS_CLASS_DEFAULT, 0);
	dispatch_async(q, ^{ done(nil, err); });
}

static id (*orig_acd_moc)(id, SEL);
static id
hook_acd_moc(id self, SEL _cmd)
{
	static int ran = 0;
	id ctx = orig_acd_moc != NULL ? orig_acd_moc(self, _cmd) : nil;
	if (__atomic_exchange_n(&ran, 1, __ATOMIC_ACQ_REL) == 0) {
		Class initCls = objc_getClass("ACDDatabaseInitializer");
		if (initCls != Nil) {
			typedef id (*alloc_fn_t)(id, SEL) __attribute__((ns_returns_retained));
			typedef id (*init1_fn_t)(__attribute__((ns_consumed)) id, SEL, id) __attribute__((ns_returns_retained));
			id alloc = ((alloc_fn_t)objc_msgSend)((id)initCls, sel_registerName("alloc"));
			id initr = alloc != nil ? ((init1_fn_t)objc_msgSend)(alloc, sel_registerName("initWithDatabaseConnection:"), self) : nil;
			if (initr != nil && [initr respondsToSelector:sel_registerName("_addiTunesStoreAccountType")]) {
				((void (*)(id, SEL))objc_msgSend)(initr, sel_registerName("_addiTunesStoreAccountType"));
				NSError *err = nil;
				BOOL ok = ((BOOL (*)(id, SEL, NSError *__autoreleasing *))objc_msgSend)(
				    self, sel_registerName("saveWithError:"), &err);
				elish_log("[elish-appleid][accountsd] _addiTunesStoreAccountType saved=%d err=%s\n",
				    ok ? 1 : 0, err ? err.localizedDescription.UTF8String : "none");
			}
		}
	}
	return ctx;
}

static void
elish_apply_req_h3_optout(id req)
{
	if (req == nil) return;
	SEL s1 = sel_registerName("set_preventsAppSSO:");
	if ([req respondsToSelector:s1]) ((void (*)(id, SEL, BOOL))objc_msgSend)(req, s1, YES);
	SEL s2 = sel_registerName("setAssumesHTTP3Capable:");
	if ([req respondsToSelector:s2]) ((void (*)(id, SEL, BOOL))objc_msgSend)(req, s2, NO);
	SEL s3 = sel_registerName("set_assumesHTTP3Capable:");
	if ([req respondsToSelector:s3]) ((void (*)(id, SEL, BOOL))objc_msgSend)(req, s3, NO);
	SEL s4 = sel_registerName("set_allowsQUIC:");
	if ([req respondsToSelector:s4]) ((void (*)(id, SEL, BOOL))objc_msgSend)(req, s4, NO);
}

static void
elish_apply_cfg_h3_optout(id cfg)
{
	if (cfg == nil) return;
	SEL s1 = sel_registerName("set_allowsHTTP3:");
	if ([cfg respondsToSelector:s1]) ((void (*)(id, SEL, BOOL))objc_msgSend)(cfg, s1, NO);
	SEL s2 = sel_registerName("set_allowsQUIC:");
	if ([cfg respondsToSelector:s2]) ((void (*)(id, SEL, BOOL))objc_msgSend)(cfg, s2, NO);
}

typedef id (*elish_mreq_init_fn_t)(__attribute__((ns_consumed)) id, SEL, NSURL *, NSURLRequestCachePolicy, NSTimeInterval) __attribute__((ns_returns_retained));
static elish_mreq_init_fn_t orig_mreq_init;
__attribute__((ns_returns_retained))
static id
hook_mreq_init(__attribute__((ns_consumed)) id self, SEL _cmd, NSURL *url, NSURLRequestCachePolicy pol, NSTimeInterval to)
{
	id r = orig_mreq_init != NULL ? orig_mreq_init(self, _cmd, url, pol, to) : nil;
	elish_apply_req_h3_optout(r);
	return r;
}

static void (*orig_mreq_set_url)(id, SEL, NSURL *);
static void
hook_mreq_set_url(id self, SEL _cmd, NSURL *url)
{
	if (orig_mreq_set_url != NULL) orig_mreq_set_url(self, _cmd, url);
	elish_apply_req_h3_optout(self);
}

static id (*orig_cfg_def)(id, SEL);
static id hook_cfg_def(id self, SEL _cmd) {
	id c = orig_cfg_def ? orig_cfg_def(self, _cmd) : nil;
	elish_apply_cfg_h3_optout(c);
	return c;
}
static id (*orig_cfg_eph)(id, SEL);
static id hook_cfg_eph(id self, SEL _cmd) {
	id c = orig_cfg_eph ? orig_cfg_eph(self, _cmd) : nil;
	elish_apply_cfg_h3_optout(c);
	return c;
}
static id (*orig_cfg_bg)(id, SEL, id);
static id hook_cfg_bg(id self, SEL _cmd, id ident) {
	id c = orig_cfg_bg ? orig_cfg_bg(self, _cmd, ident) : nil;
	elish_apply_cfg_h3_optout(c);
	return c;
}

static id (*orig_ams_sf)(id, SEL);
static id hook_ams_sf(id self, SEL _cmd) {
	id was = orig_ams_sf ? orig_ams_sf(self, _cmd) : nil;
	if (t_in_sf_hook > 0) return was ?: elish_get_storefront();
	t_in_sf_hook++;
	id ret = elish_resolve_sf(was, !elish_acct_is_local(self), "ACAccount.ams_storefront");
	t_in_sf_hook--;
	return ret;
}

static id (*orig_ams_sf_media)(id, SEL, id);
static id hook_ams_sf_media(id self, SEL _cmd, id mt) {
	id was = orig_ams_sf_media ? orig_ams_sf_media(self, _cmd, mt) : nil;
	if (t_in_sf_hook > 0) return was ?: elish_get_storefront();
	t_in_sf_hook++;
	id ret = elish_resolve_sf(was, !elish_acct_is_local(self), "ACAccount.ams_storefrontForMedia");
	t_in_sf_hook--;
	return ret;
}

static void (*orig_ams_set_sf)(id, SEL, id);
static void hook_ams_set_sf(id self, SEL _cmd, id sf) {
	if (orig_ams_set_sf) orig_ams_set_sf(self, _cmd, sf);
	if (t_in_sf_hook == 0) {
		t_in_sf_hook++;
		if (!elish_acct_is_local(self)) elish_sync_storefront(sf, "setStorefront");
		t_in_sf_hook--;
	}
}

static void (*orig_ams_set_sf_media)(id, SEL, id, id);
static void hook_ams_set_sf_media(id self, SEL _cmd, id sf, id mt) {
	if (orig_ams_set_sf_media) orig_ams_set_sf_media(self, _cmd, sf, mt);
	if (t_in_sf_hook == 0) {
		t_in_sf_hook++;
		if (!elish_acct_is_local(self)) elish_sync_storefront(sf, "setStorefrontMedia");
		t_in_sf_hook--;
	}
}

static id (*orig_cached_sf)(id, SEL);
static id hook_cached_sf(id self, SEL _cmd) {
	id was = orig_cached_sf ? orig_cached_sf(self, _cmd) : nil;
	return elish_resolve_sf(was, false, "AMSBag.cachedStorefront");
}
static id (*orig_bag_sf_fixed)(id, SEL, id);
static id hook_bag_sf_fixed(id self, SEL _cmd, id mt) {
	id was = orig_bag_sf_fixed ? orig_bag_sf_fixed(self, _cmd, mt) : nil;
	return elish_resolve_sf(was, false, "AMSBagFixed");
}
static id (*orig_bag_sf_active)(id, SEL, id);
static id hook_bag_sf_active(id self, SEL _cmd, id mt) {
	id was = orig_bag_sf_active ? orig_bag_sf_active(self, _cmd, mt) : nil;
	return elish_resolve_sf(was, false, "AMSBagActive");
}

static id hook_fp_devtype_store(id self, SEL _cmd) {
	(void)self; (void)_cmd;
	return g_is_accountsd ? nil : @"ELISH-STORE-CLIENT";
}

static id elish_acct_continue_block(id self, SEL _cmd, id block) {
	(void)_cmd;
	if (block != nil) {
		void (^cb)(id, id) = (void (^)(id, id))block;
		cb(self, nil);
	}
	Class pCls = objc_getClass("AMSPromise");
	return pCls ? ((id (*)(id, SEL, id))objc_msgSend)((id)pCls, sel_registerName("promiseWithResult:"), nil) : nil;
}

static void elish_teach_acct_promise(void) {
	static int done = 0;
	if (__atomic_exchange_n(&done, 1, __ATOMIC_ACQ_REL) != 0) return;
	Class c = objc_getClass("ACAccount");
	if (c == Nil) return;
	if (class_getInstanceMethod(c, sel_registerName("continueWithBlock:")) == NULL)
		class_addMethod(c, sel_registerName("continueWithBlock:"), (IMP)elish_acct_continue_block, "@@:@?");
	if (class_getInstanceMethod(c, sel_registerName("thenWithBlock:")) == NULL)
		class_addMethod(c, sel_registerName("thenWithBlock:"), (IMP)elish_acct_continue_block, "@@:@?");
}

static id (*orig_acct_for_media)(id, SEL, id, BOOL);
static id hook_acct_for_media(id self, SEL _cmd, id mt, BOOL updSf) {
	if (t_in_acct_media > 0) return orig_acct_for_media ? orig_acct_for_media(self, _cmd, mt, updSf) : nil;
	elish_teach_acct_promise();
	t_in_acct_media++;
	if (updSf && [self respondsToSelector:sel_registerName("ams_activeiTunesAccount")]) {
		id active = ((id (*)(id, SEL))objc_msgSend)(self, sel_registerName("ams_activeiTunesAccount"));
		if (active && !elish_acct_is_local(active) && [active respondsToSelector:sel_registerName("ams_storefront")]) {
			elish_sync_storefront(((id (*)(id, SEL))objc_msgSend)(active, sel_registerName("ams_storefront")), "acctForMedia");
		}
	}
	id local = [self respondsToSelector:sel_registerName("ams_localiTunesAccount")]
	    ? ((id (*)(id, SEL))objc_msgSend)(self, sel_registerName("ams_localiTunesAccount")) : nil;
	t_in_acct_media--;
	Class pCls = objc_getClass("AMSPromise");
	if (local && pCls && [local isKindOfClass:pCls]) return local;
	if (local && pCls) return ((id (*)(id, SEL, id))objc_msgSend)((id)pCls, sel_registerName("promiseWithResult:"), local);
	return orig_acct_for_media ? orig_acct_for_media(self, _cmd, mt, updSf) : nil;
}

static id (*orig_update_sf)(id, SEL, id);
static id hook_update_sf(id self, SEL _cmd, id acct) {
	if (acct && [acct respondsToSelector:sel_registerName("ams_storefront")]) {
		id sf = ((id (*)(id, SEL))objc_msgSend)(acct, sel_registerName("ams_storefront"));
		elish_sync_storefront(sf, "updateLocalSf");
	}
	Class bpCls = objc_getClass("AMSBinaryPromise");
	if (bpCls) return ((id (*)(id, SEL))objc_msgSend)((id)bpCls, sel_registerName("promiseWithSuccess"));
	return orig_update_sf ? orig_update_sf(self, _cmd, acct) : nil;
}

static void (*orig_add_cookies4)(id, SEL, id, id, id, BOOL);
static void hook_add_cookies4(id self, SEL _cmd, id acct, id client, id bag, BOOL cleanup) {
	if (acct == nil || elish_acct_is_local(acct)) return;
	if (orig_add_cookies4) orig_add_cookies4(self, _cmd, acct, client, bag, cleanup);
}

static BOOL hook_ret_no(id self, SEL _cmd) { (void)self; (void)_cmd; return NO; }
static NSInteger hook_ret_zero(id self, SEL _cmd) { (void)self; (void)_cmd; return 0; }

static id (*orig_should_enable_rp)(id, SEL, id);
static id hook_should_enable_rp(id self, SEL _cmd, id task) {
	Class pCls = objc_getClass("AMSPromise");
	Class bCls = objc_getClass("AMSBoolean");
	if (pCls && bCls) {
		id noObj = ((id (*)(id, SEL, BOOL))objc_msgSend)((id)bCls, sel_registerName("booleanWithBool:"), NO);
		if (noObj) return ((id (*)(id, SEL, id))objc_msgSend)((id)pCls, sel_registerName("promiseWithResult:"), noObj);
	}
	return orig_should_enable_rp ? orig_should_enable_rp(self, _cmd, task) : nil;
}

static void elish_capture_api_token(NSData *data) {
	if (data == nil || data.length < 40 || data.length > 65536) return;
	NSString *str = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
	const char *body = str.UTF8String;
	if (!body) return;
	char best[1536] = "";
	size_t best_len = 0;
	for (const char *p = body; *p; p++) {
		if (*p == '"') {
			const char *end = strchr(p + 1, '"');
			if (!end) break;
			size_t len = (size_t)(end - p - 1);
			if (len > best_len && len < sizeof(best)) {
				best_len = len;
				memcpy(best, p + 1, len);
				best[len] = '\0';
			}
			p = end;
		}
	}
	if (best_len > 40) {
		pthread_mutex_lock(&g_token_mu);
		bool chg = (strcmp(g_api_token, best) != 0);
		if (chg) {
			strlcpy(g_api_token, best, sizeof(g_api_token));
			pthread_cond_broadcast(&g_token_cv);
		}
		pthread_mutex_unlock(&g_token_mu);
		if (chg) elish_log("[elish-appleid][%s] captured apiToken (%zu chars)\n", g_proc, best_len);
	}
}

static id (*orig_ams_dt_cb)(id, SEL, id, id);
static id hook_ams_dt_cb(id self, SEL _cmd, id req, id cb) {
	if (g_is_appstore && cb != nil && orig_ams_dt_cb != NULL) {
		NSURL *u = [req respondsToSelector:@selector(URL)] ? ((NSURL *(*)(id, SEL))objc_msgSend)(req, @selector(URL)) : nil;
		NSString *us = u.absoluteString;
		bool want_tok = (us != nil && [us containsString:@"apiToken"]);
		NSString *host = u.host ? [u.host copy] : @"";
		NSString *path = u.path ? [u.path copy] : @"";
		void (^origCb)(id, id) = [(void (^)(id, id))cb copy];
		static uint32_t cb_cnt = 0;
		void (^wrapCb)(id, id) = ^(id res, id err) {
			if (want_tok && res && [res respondsToSelector:sel_registerName("data")]) {
				elish_capture_api_token(((NSData *(*)(id, SEL))objc_msgSend)(res, sel_registerName("data")));
			}
			if (__atomic_fetch_add(&cb_cnt, 1u, __ATOMIC_RELAXED) < 20u) {
				long sc = 0;
				if (res && [res respondsToSelector:sel_registerName("responseStatusCode")])
					sc = ((NSInteger (*)(id, SEL))objc_msgSend)(res, sel_registerName("responseStatusCode"));
				NSError *eo = [err isKindOfClass:[NSError class]] ? (NSError *)err : nil;
				elish_log("[elish-appleid][AppStore] DTCB %ld host=%s path=%.60s err=%s:%ld\n",
				    sc, host.UTF8String ?: "", path.UTF8String ?: "",
				    eo ? (eo.domain.UTF8String ?: "") : "none", eo ? (long)eo.code : 0L);
			}
			origCb(res, err);
		};
		return orig_ams_dt_cb(self, _cmd, req, wrapCb);
	}
	return orig_ams_dt_cb ? orig_ams_dt_cb(self, _cmd, req, cb) : nil;
}

static _Thread_local int t_in_err_log = 0;
typedef id (*elish_err_init_fn_t)(__attribute__((ns_consumed)) id, SEL, id, NSInteger, id) __attribute__((ns_returns_retained));
static elish_err_init_fn_t orig_err_init = NULL;
__attribute__((ns_returns_retained))
static id hook_err_init(__attribute__((ns_consumed)) id self, SEL _cmd, id dom, NSInteger code, id info) {
	id obj = orig_err_init ? orig_err_init(self, _cmd, dom, code, info) : nil;
	if (g_is_appstore && t_in_err_log == 0 && obj != nil && [dom isKindOfClass:[NSString class]]) {
		const char *ds = [(NSString *)dom UTF8String];
		bool benign = (ds == NULL) ||
		    (strcmp(ds, "NSCocoaErrorDomain") == 0 && (code == 4 || code == 260 || code == 516)) ||
		    (strcmp(ds, "NSPOSIXErrorDomain") == 0 && (code == 2 || code == 17)) ||
		    (strcmp(ds, "NSURLErrorDomain") == 0 && code == -999) ||
		    (strcmp(ds, "NSOSStatusErrorDomain") == 0 && (code == -10813 || code == -10814 || code == -9499)) ||
		    (strcmp(ds, "com.apple.AppSSO.AuthorizationError") == 0);
		if (!benign) {
			static uint32_t err_log_cnt = 0;
			if (__atomic_fetch_add(&err_log_cnt, 1u, __ATOMIC_RELAXED) < 25u) {
				t_in_err_log++;
				NSDictionary *ui = [info isKindOfClass:[NSDictionary class]] ? (NSDictionary *)info : nil;
				NSString *desc = ui ? (ui[NSLocalizedDescriptionKey] ?: ui[@"NSDebugDescription"] ?: ui[@"AMSFailureReason"]) : nil;
				NSString *dbg = ui ? (ui[@"AMSFailureReason"] ?: ui[@"NSDebugDescription"]) : nil;
				const char *dsc = [desc isKindOfClass:[NSString class]] ? desc.UTF8String : "";
				const char *dbc = [dbg isKindOfClass:[NSString class]] ? dbg.UTF8String : "";
				elish_log("[elish-appleid][AppStore] ERR %s:%ld %.64s | %.64s\n", ds, (long)code, dsc ?: "", dbc ?: "");
				t_in_err_log--;
			}
		}
	}
	return obj;
}

static id (*orig_nsurl_dt_cb)(id, SEL, id, id);
static id hook_nsurl_dt_cb(id self, SEL _cmd, id req, id cb) {
	if (g_is_appstore && cb != nil && orig_nsurl_dt_cb != NULL && [req isKindOfClass:[NSURLRequest class]]) {
		NSURL *u = ((NSURLRequest *)req).URL;
		NSString *host = u.host ? [u.host copy] : @"";
		NSString *path = u.path ? [u.path copy] : @"";
		NSString *us = u.absoluteString;
		bool want_tok = (us != nil && [us containsString:@"apiToken"]);
		void (^origCb)(NSData *, NSURLResponse *, NSError *) = [(void (^)(NSData *, NSURLResponse *, NSError *))cb copy];
		static uint32_t u_cnt = 0;
		void (^wrapCb)(NSData *, NSURLResponse *, NSError *) = ^(NSData *data, NSURLResponse *resp, NSError *err) {
			if (want_tok && data.length > 0) elish_capture_api_token(data);
			if (__atomic_fetch_add(&u_cnt, 1u, __ATOMIC_RELAXED) < 25u) {
				long sc = [resp isKindOfClass:[NSHTTPURLResponse class]] ? (long)[(NSHTTPURLResponse *)resp statusCode] : 0L;
				elish_log("[elish-appleid][AppStore] URL %ld len=%lu host=%s path=%.55s err=%s:%ld\n",
				    sc, (unsigned long)data.length, host.UTF8String ?: "", path.UTF8String ?: "",
				    err ? (err.domain.UTF8String ?: "") : "none", err ? (long)err.code : 0L);
			}
			origCb(data, resp, err);
		};
		return orig_nsurl_dt_cb(self, _cmd, req, wrapCb);
	}
	return orig_nsurl_dt_cb ? orig_nsurl_dt_cb(self, _cmd, req, cb) : nil;
}

static unsigned int hook_fp_ctx_zero(id self, SEL _cmd, NSError *__autoreleasing *err) {
	(void)self; (void)_cmd;
	if (err) *err = [NSError errorWithDomain:@"AMSErrorDomain" code:505 userInfo:@{ NSLocalizedDescriptionKey: @"FairPlay context unavailable" }];
	return 0u;
}

static id (*orig_ams_dt_prom)(id, SEL, id);
static id hook_ams_dt_prom(id self, SEL _cmd, id req) {
	id prom = orig_ams_dt_prom ? orig_ams_dt_prom(self, _cmd, req) : nil;
	if ((g_is_appstore || g_is_store_proc) && prom && [prom respondsToSelector:sel_registerName("addFinishBlock:")]) {
		NSURL *u = [req respondsToSelector:@selector(URL)] ? ((NSURL *(*)(id, SEL))objc_msgSend)(req, @selector(URL)) : nil;
		NSString *us = u.absoluteString;
		bool want_tok = (!g_is_accountsd && us != nil && [us containsString:@"apiToken"]);
		NSString *host = u.host ? [u.host copy] : @"";
		NSString *path = u.path ? [u.path copy] : @"";
		static uint32_t p_cnt = 0;
		((void (*)(id, SEL, void (^)(id, id)))objc_msgSend)(prom, sel_registerName("addFinishBlock:"), ^(id res, id err) {
			if (want_tok && res && [res respondsToSelector:sel_registerName("data")]) {
				elish_capture_api_token(((NSData *(*)(id, SEL))objc_msgSend)(res, sel_registerName("data")));
			}
			if (res && [res respondsToSelector:sel_registerName("responseHeaders")]) {
				id rh = ((id (*)(id, SEL))objc_msgSend)(res, sel_registerName("responseHeaders"));
				if ([rh isKindOfClass:[NSDictionary class]]) {
					for (id rk in (NSDictionary *)rh) {
						if ([rk isKindOfClass:[NSString class]] &&
						    [(NSString *)rk caseInsensitiveCompare:@"X-Set-Apple-Store-Front"] == NSOrderedSame) {
							elish_sync_storefront(((NSDictionary *)rh)[rk], "X-Set-Apple-Store-Front");
							break;
						}
					}
				}
			}
			if (g_is_appstore && __atomic_fetch_add(&p_cnt, 1u, __ATOMIC_RELAXED) < 20u) {
				long sc = 0;
				if (res && [res respondsToSelector:sel_registerName("responseStatusCode")])
					sc = ((NSInteger (*)(id, SEL))objc_msgSend)(res, sel_registerName("responseStatusCode"));
				NSError *eo = [err isKindOfClass:[NSError class]] ? (NSError *)err : nil;
				elish_log("[elish-appleid][AppStore] PROM %ld host=%s path=%.60s err=%s:%ld\n",
				    sc, host.UTF8String ?: "", path.UTF8String ?: "",
				    eo ? (eo.domain.UTF8String ?: "") : "none", eo ? (long)eo.code : 0L);
			}
		});
	}
	return prom;
}

static void (*orig_sess_create)(id, SEL, id, unsigned long long, id, id, id);
static void hook_sess_create(id self, SEL _cmd, id req, unsigned long long sp, id act, id h1, id h2) {
	NSURL *u = [req respondsToSelector:@selector(URL)] ? ((NSURL *(*)(id, SEL))objc_msgSend)(req, @selector(URL)) : nil;
	NSString *us = u.absoluteString;
	bool want_tok = (!g_is_accountsd && us != nil && [us containsString:@"apiToken"]);
	if ((want_tok || g_is_appstore) && h2 != nil && orig_sess_create != NULL) {
		void (^origDone)(id, id) = [(void (^)(id, id))h2 copy];
		NSString *host = u.host ? [u.host copy] : @"";
		NSString *path = u.path ? [u.path copy] : @"";
		static uint32_t diag_cnt = 0;
		void (^wrapDone)(id, id) = ^(id res, id err) {
			if (want_tok && res && [res respondsToSelector:sel_registerName("data")]) {
				elish_capture_api_token(((NSData *(*)(id, SEL))objc_msgSend)(res, sel_registerName("data")));
			}
			if (res && [res respondsToSelector:sel_registerName("responseHeaders")]) {
				id rh = ((id (*)(id, SEL))objc_msgSend)(res, sel_registerName("responseHeaders"));
				if ([rh isKindOfClass:[NSDictionary class]]) {
					for (id rk in (NSDictionary *)rh) {
						if ([rk isKindOfClass:[NSString class]] &&
						    [(NSString *)rk caseInsensitiveCompare:@"X-Set-Apple-Store-Front"] == NSOrderedSame) {
							elish_sync_storefront(((NSDictionary *)rh)[rk], "X-Set-Apple-Store-Front");
							break;
						}
					}
				}
			}
			if (g_is_appstore && __atomic_fetch_add(&diag_cnt, 1u, __ATOMIC_RELAXED) < 16u) {
				long sc = 0;
				if (res && [res respondsToSelector:sel_registerName("responseStatusCode")])
					sc = ((NSInteger (*)(id, SEL))objc_msgSend)(res, sel_registerName("responseStatusCode"));
				NSError *eo = [err isKindOfClass:[NSError class]] ? (NSError *)err : nil;
				elish_log("[elish-appleid][AppStore] HTTP %ld host=%s path=%.60s err=%s:%ld\n",
				    sc, host.UTF8String ?: "", path.UTF8String ?: "",
				    eo ? (eo.domain.UTF8String ?: "") : "none", eo ? (long)eo.code : 0L);
			}
			origDone(res, err);
		};
		orig_sess_create(self, _cmd, req, sp, act, h1, wrapDone);
		return;
	}
	if (orig_sess_create) orig_sess_create(self, _cmd, req, sp, act, h1, h2);
}

static id (*orig_fetch_media_tok)(id, SEL);
static id hook_fetch_media_tok(id self, SEL _cmd) {
	if (!orig_fetch_media_tok) return nil;
	if (!g_is_appstore) return orig_fetch_media_tok(self, _cmd);
	Class mutCls = objc_getClass("AMSMutablePromise");
	id ours = mutCls ? [[mutCls alloc] init] : nil;
	id real = orig_fetch_media_tok(self, _cmd);
	if (!ours || !real || ![real respondsToSelector:sel_registerName("addFinishBlock:")]) return real;
	void (^fb)(id, id) = ^(id res, id err) {
		if (((BOOL (*)(id, SEL))objc_msgSend)(ours, sel_registerName("isFinished"))) return;
		if (res) {
			((void (*)(id, SEL, id))objc_msgSend)(ours, sel_registerName("finishWithResult:"), res);
			return;
		}
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_DEFAULT, 0), ^{
			int64_t end_ms = elish_now_ms() + 8000LL;
			pthread_mutex_lock(&g_token_mu);
			while (g_api_token[0] == '\0') {
				int64_t rem = end_ms - elish_now_ms();
				if (rem <= 0) break;
				struct timespec rel = { (time_t)(rem / 1000LL), (long)((rem % 1000LL) * 1000000LL) };
				if (pthread_cond_timedwait_relative_np(&g_token_cv, &g_token_mu, &rel) != 0) break;
			}
			char buf[1536] = "";
			strlcpy(buf, g_api_token, sizeof(buf));
			pthread_mutex_unlock(&g_token_mu);
			if (((BOOL (*)(id, SEL))objc_msgSend)(ours, sel_registerName("isFinished"))) return;
			Class tokCls = objc_getClass("AMSMediaToken");
			if (buf[0] && tokCls) {
				NSString *ts = [NSString stringWithUTF8String:buf];
				NSDate *exp = [NSDate dateWithTimeIntervalSinceNow:36000.0];
				typedef id (*alloc_fn_t)(id, SEL) __attribute__((ns_returns_retained));
				typedef id (*mt_init_t)(__attribute__((ns_consumed)) id, SEL, id, id, double, BOOL) __attribute__((ns_returns_retained));
				id al = ((alloc_fn_t)objc_msgSend)((id)tokCls, sel_registerName("alloc"));
				id made = al ? ((mt_init_t)objc_msgSend)(al, sel_registerName("initWithString:expirationDate:lifetime:valid:"), ts, exp, 36000.0, YES) : nil;
				if (made) {
					elish_log("[elish-appleid][AppStore] fetchMediaToken -> apiToken fallback OK\n");
					((void (*)(id, SEL, id))objc_msgSend)(ours, sel_registerName("finishWithResult:"), made);
					return;
				}
			}
			NSError *ferr = [err isKindOfClass:[NSError class]] ? (NSError *)err
			    : [NSError errorWithDomain:@"AMSErrorDomain" code:301 userInfo:@{ NSLocalizedDescriptionKey: @"token unavailable" }];
			((void (*)(id, SEL, id))objc_msgSend)(ours, sel_registerName("finishWithError:"), ferr);
		});
	};
	((void (*)(id, SEL, id))objc_msgSend)(real, sel_registerName("addFinishBlock:"), fb);
	return ours;
}

static id elish_absinthe_array(void) {
	static id cached = nil;
	static dispatch_once_t once;
	dispatch_once(&once, ^{
		NSData *d = [NSData dataWithBytes:kElishAbsintheJSON length:strlen(kElishAbsintheJSON)];
		id obj = [NSJSONSerialization JSONObjectWithData:d options:0 error:nil];
		if ([obj isKindOfClass:[NSArray class]]) cached = obj;
	});
	return cached;
}
static id (*orig_shim_arr)(id, SEL, id);
static id hook_shim_arr(id self, SEL _cmd, id key) {
	id r = orig_shim_arr ? orig_shim_arr(self, _cmd, key) : nil;
	if (!r && [key isKindOfClass:[NSString class]] && [(NSString *)key isEqualToString:@"absinthe-requests"])
		return elish_absinthe_array();
	return r;
}
static id (*orig_shim_val)(id, SEL, id, NSInteger);
static id hook_shim_val(id self, SEL _cmd, id key, NSInteger vt) {
	id r = orig_shim_val ? orig_shim_val(self, _cmd, key, vt) : nil;
	if (!r && [key isKindOfClass:[NSString class]] && [(NSString *)key isEqualToString:@"absinthe-requests"])
		return elish_absinthe_array();
	return r;
}

/* ============================================================================
 * PART 6: FairPlay SAP / AMSMescal signing bridge -> 127.0.0.1:6969/sign
 * ============================================================================ */

static NSData *
elish_sap_sign(NSData *data)
{
	if (data == nil || ![data isKindOfClass:[NSData class]] || data.length == 0 || data.length > 2 * 1024 * 1024) {
		return nil;
	}
	long st = 0;
	NSData *sig = elish_loopback_post("/sign", data.bytes, (size_t)data.length, &st, 10000);
	if (st == 200 && sig.length > 0) {
		static uint32_t ok_cnt = 0;
		if (__atomic_fetch_add(&ok_cnt, 1u, __ATOMIC_RELAXED) < 2u) {
			elish_log("[elish-appleid][%s] SAP /sign OK %lu->%lu B\n", g_proc, (unsigned long)data.length, (unsigned long)sig.length);
		}
		return sig;
	}
	static uint32_t err_cnt = 0;
	if (__atomic_fetch_add(&err_cnt, 1u, __ATOMIC_RELAXED) < 6u) {
		elish_log("[elish-appleid][%s] SAP /sign fail http=%ld len=%lu stg=%d err=%d\n", g_proc, st, (unsigned long)sig.length, g_last_lb_stage, g_last_lb_errno);
	}
	return nil;
}

static id
elish_sap_async_promise(id data, id (^fallback)(void))
{
	if (data == nil || ![data isKindOfClass:[NSData class]]) {
		return fallback ? fallback() : nil;
	}
	Class mutCls = objc_getClass("AMSMutablePromise");
	if (mutCls == Nil) return fallback ? fallback() : nil;
	id mp = [[mutCls alloc] init];
	NSData *payload = [(NSData *)data copy];
	id (^fb)(void) = fallback ? [fallback copy] : nil;
	dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
		NSData *sig = elish_sap_sign(payload);
		if (sig.length > 0) {
			((void (*)(id, SEL, id))objc_msgSend)(mp, sel_registerName("finishWithResult:"), sig);
			return;
		}
		id origP = fb ? fb() : nil;
		if (origP && [origP respondsToSelector:sel_registerName("addFinishBlock:")]) {
			((void (*)(id, SEL, void (^)(id, NSError *)))objc_msgSend)(origP, sel_registerName("addFinishBlock:"), ^(id r, NSError *e) {
				if (r) ((void (*)(id, SEL, id))objc_msgSend)(mp, sel_registerName("finishWithResult:"), r);
				else ((void (*)(id, SEL, id))objc_msgSend)(mp, sel_registerName("finishWithError:"), e ?: [NSError errorWithDomain:@"AMSErrorDomain" code:204 userInfo:nil]);
			});
			return;
		}
		((void (*)(id, SEL, id))objc_msgSend)(mp, sel_registerName("finishWithError:"), [NSError errorWithDomain:@"AMSErrorDomain" code:204 userInfo:nil]);
	});
	return mp;
}

static id (*orig_mescal_sess_sign_err)(id, SEL, id, id, NSError *__autoreleasing *);
static id hook_mescal_sess_sign_err(id self, SEL _cmd, id data, id bag, NSError *__autoreleasing *err) {
	NSData *sig = elish_sap_sign(data);
	if (sig.length > 0) { if (err) *err = nil; return sig; }
	return orig_mescal_sess_sign_err ? orig_mescal_sess_sign_err(self, _cmd, data, bag, err) : nil;
}
static id (*orig_mescal_sess_sign_bag)(id, SEL, id, id);
static id hook_mescal_sess_sign_bag(id self, SEL _cmd, id data, id bag) {
	return elish_sap_async_promise(data, ^id { return orig_mescal_sess_sign_bag ? orig_mescal_sess_sign_bag(self, _cmd, data, bag) : nil; });
}
static id (*orig_mescal_sig_prom)(id, SEL, id, NSInteger, id);
static id hook_mescal_sig_prom(id self, SEL _cmd, id data, NSInteger type, id bag) {
	return elish_sap_async_promise(data, ^id { return orig_mescal_sig_prom ? orig_mescal_sig_prom(self, _cmd, data, type, bag) : nil; });
}
static id (*orig_fp_sign_data)(id, SEL, id, NSError *__autoreleasing *);
static id hook_fp_sign_data(id self, SEL _cmd, id data, NSError *__autoreleasing *err) {
	NSData *sig = elish_sap_sign(data);
	if (sig.length > 0) { if (err) *err = nil; return sig; }
	return orig_fp_sign_data ? orig_fp_sign_data(self, _cmd, data, err) : nil;
}

typedef id (*elish_fp_init_fn_t)(__attribute__((ns_consumed)) id, SEL, NSInteger, id, NSError *__autoreleasing *) __attribute__((ns_returns_retained));
static elish_fp_init_fn_t orig_fp_init_type = NULL;
static const void *kElishFpStubKey = &kElishFpStubKey;
__attribute__((ns_returns_retained))
static id hook_fp_init_type(__attribute__((ns_consumed)) id self, SEL _cmd, NSInteger type, id logKey, NSError *__autoreleasing *err) {
	(void)_cmd; (void)type; (void)logKey;
	if (err) *err = nil;
	if (self != nil) {
		struct objc_super sup = { self, class_getSuperclass(object_getClass(self)) };
		typedef id (*super_init_t)(struct objc_super *, SEL) __attribute__((ns_returns_retained));
		id inited = ((super_init_t)objc_msgSendSuper)(&sup, sel_registerName("init"));
		if (inited) {
			objc_setAssociatedObject(inited, kElishFpStubKey, @YES, OBJC_ASSOCIATION_RETAIN);
			return inited;
		}
	}
	Class cls = objc_getClass("AMSMescalFairPlay");
	if (cls == Nil) return nil;
	typedef id (*alloc_fn_t)(id, SEL) __attribute__((ns_returns_retained));
	id stub = ((alloc_fn_t)objc_msgSend)((id)cls, sel_registerName("alloc"));
	if (stub) objc_setAssociatedObject(stub, kElishFpStubKey, @YES, OBJC_ASSOCIATION_RETAIN);
	return stub;
}
static id (*orig_fp_exchange)(id, SEL, id, NSError *__autoreleasing *);
static id hook_fp_exchange(id self, SEL _cmd, id data, NSError *__autoreleasing *err) {
	if (objc_getAssociatedObject(self, kElishFpStubKey) != nil) {
		if (err) *err = nil;
		return [NSData data];
	}
	return orig_fp_exchange ? orig_fp_exchange(self, _cmd, data, err) : nil;
}
static BOOL hook_fp_ret_yes(id self, SEL _cmd) { (void)self; (void)_cmd; return YES; }
static BOOL hook_fp_verify_sig(id self, SEL _cmd, id sig, id data, NSError *__autoreleasing *err) {
	(void)self; (void)_cmd; (void)sig; (void)data;
	if (err) *err = nil;
	return YES;
}
static BOOL hook_fp_verify_prime(id self, SEL _cmd, id sig, NSError *__autoreleasing *err) {
	(void)self; (void)_cmd; (void)sig;
	if (err) *err = nil;
	return YES;
}
static id (*orig_ssv_sig_err)(id, SEL, id, NSError *__autoreleasing *);
static id hook_ssv_sig_err(id self, SEL _cmd, id data, NSError *__autoreleasing *err) {
	NSData *sig = elish_sap_sign(data);
	if (sig.length > 0) { if (err) *err = nil; return sig; }
	return orig_ssv_sig_err ? orig_ssv_sig_err(self, _cmd, data, err) : nil;
}
static void (*orig_ssv_sign_comp)(id, SEL, id, id);
static void hook_ssv_sign_comp(id self, SEL _cmd, id data, id cb) {
	if (cb) {
		void (^done)(NSData *, NSError *) = [(void (^)(NSData *, NSError *))cb copy];
		NSData *payload = [data isKindOfClass:[NSData class]] ? [(NSData *)data copy] : nil;
		dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
			NSData *sig = elish_sap_sign(payload);
			if (sig.length > 0) { done(sig, nil); return; }
			if (orig_ssv_sign_comp) orig_ssv_sign_comp(self, _cmd, payload, done);
			else done(nil, [NSError errorWithDomain:@"SSErrorDomain" code:100 userInfo:nil]);
		});
		return;
	}
	if (orig_ssv_sign_comp) orig_ssv_sign_comp(self, _cmd, data, cb);
}

static void (*orig_caml_set_pf)(id, SEL, NSUInteger);
static void hook_caml_set_pf(id self, SEL _cmd, NSUInteger fmt) {
	if (!orig_caml_set_pf) return;
	@try {
		orig_caml_set_pf(self, _cmd, fmt);
	} @catch (NSException *ex) {
		(void)ex;
		if (fmt != 80u) {
			@try { orig_caml_set_pf(self, _cmd, 80u); } @catch (NSException *ex2) { (void)ex2; }
		}
	}
}

static void
install_objc_hooks(void)
{
	if (!g_enabled) return;
	pthread_mutex_lock(&g_hook_mu);
	static bool d_baa = false, d_nat = false, d_svc = false, d_apc = false, d_req = false, d_aa = false, d_ams = false;
	if (!d_baa && g_is_baa_proc && objc_getClass("AKDevice") != Nil) {
		d_baa = true;
		elish_hook_method("AKDevice", "isStrongDeviceIdentitySupported", false, (IMP)hook_ak_strong_id, (IMP *)&orig_ak_strong_id);
		elish_hook_method("AKStrongDeviceIdentitySigner", "_shouldExcludeBAAForProcessName:requestHostName:completion:", false, (IMP)hook_ak_excl_baa, (IMP *)&orig_ak_excl_baa);
		elish_hook_method("AKBAAAttestationData", "allHeaders", false, (IMP)hook_baa_all_hdrs, (IMP *)&orig_baa_all_hdrs);
	}
	if (!d_nat && objc_getClass("AKNativeAnisetteService") != Nil) {
		d_nat = true;
		int c = 0;
		c += elish_hook_method("AKNativeAnisetteService", "fetchAnisetteDataAndProvisionIfNecessary:withCompletion:", false, (IMP)hook_nat_fetch, (IMP *)&orig_nat_fetch);
		c += elish_hook_method("AKNativeAnisetteService", "provisionAnisetteWithCompletion:", false, (IMP)hook_nat_prov, (IMP *)&orig_nat_prov);
		c += elish_hook_method("AKNativeAnisetteService", "syncAnisetteWithSIMData:completion:", false, (IMP)hook_nat_sync, (IMP *)&orig_nat_sync);
		c += elish_hook_method("AKNativeAnisetteService", "eraseAnisetteWithCompletion:", false, (IMP)hook_nat_erase, (IMP *)&orig_nat_erase);
		c += elish_hook_method("AKNativeAnisetteService", "legacyAnisetteDataForDSID:withCompletion:", false, (IMP)hook_nat_legacy, (IMP *)&orig_nat_legacy);
		if (g_is_baa_proc) {
			c += elish_hook_method("AKNativeAnisetteService", "_isProcessExemptedFromVMBAA", false, (IMP)hook_nat_vm_baa, (IMP *)&orig_nat_vm_baa);
		}
		elish_log("[elish-appleid][%s] armed AKNativeAnisetteService (%d)\n", g_proc, c);
	}
	if (!d_svc && objc_getClass("AKAnisetteProvisioningService") != Nil) {
		d_svc = true;
		int c = 0;
		c += elish_hook_method("AKAnisetteProvisioningService", "fetchAnisetteDataForContext:provisionIfNecessary:withCompletion:", false, (IMP)hook_svc_fetch, (IMP *)&orig_svc_fetch);
		c += elish_hook_method("AKAnisetteProvisioningService", "fetchAnisetteDataAndProvisionIfNecessary:device:completion:", false, (IMP)hook_svc_fetch_dev, (IMP *)&orig_svc_fetch_dev);
		c += elish_hook_method("AKAnisetteProvisioningService", "attestationDataForDevice:withRequest:completion:", false, (IMP)hook_svc_att_dev, (IMP *)&orig_svc_att_dev);
		elish_log("[elish-appleid][%s] armed AKAnisetteProvisioningService (%d)\n", g_proc, c);
	}
	if (!d_apc && objc_getClass("AKAnisetteProvisioningController") != Nil) {
		d_apc = true;
		int c = 0;
		c += elish_hook_method("AKAnisetteProvisioningController", "anisetteDataWithError:", false, (IMP)hook_apc_data_err, (IMP *)&orig_apc_data_err);
		c += elish_hook_method("AKAnisetteProvisioningController", "anisetteDataWithCompletion:", false, (IMP)hook_apc_data_comp, (IMP *)&orig_apc_data_comp);
		c += elish_hook_method("AKAnisetteProvisioningController", "anisetteDataForURLRequest:error:", false, (IMP)hook_apc_req_err, (IMP *)&orig_apc_req_err);
		c += elish_hook_method("AKAnisetteProvisioningController", "fetchAnisetteDataAndProvisionIfNecessary:error:", false, (IMP)hook_apc_fetch_err, (IMP *)&orig_apc_fetch_err);
		c += elish_hook_method("AKAnisetteProvisioningController", "fetchAnisetteDataAndProvisionIfNecessary:withCompletion:", false, (IMP)hook_apc_fetch_comp, (IMP *)&orig_apc_fetch_comp);
		elish_log("[elish-appleid][%s] armed AKAnisetteProvisioningController (%d)\n", g_proc, c);
	}
	if (!d_req && objc_getClass("AKAnisetteData") != Nil) {
		int c = 0;
		c += elish_hook_method("NSMutableURLRequest", "ak_addAnisetteHeaders", false, (IMP)hook_ak_add_ani, (IMP *)&orig_ak_add_ani);
		c += elish_hook_method("NSMutableURLRequest", "ak_addAttestationDataHeaders", false, (IMP)hook_ak_add_att, (IMP *)&orig_ak_add_att);
		c += elish_hook_method("NSMutableURLRequest", "ak_addClientInfoHeader", false, (IMP)hook_ak_add_ci, (IMP *)&orig_ak_add_ci);
		c += elish_hook_method("NSMutableURLRequest", "ak_addDeviceUDIDHeader", false, (IMP)hook_ak_add_udid, (IMP *)&orig_ak_add_udid);
		if (c > 0) {
			d_req = true;
			elish_log("[elish-appleid][%s] armed AuthKit NSMutableURLRequest (%d)\n", g_proc, c);
		}
	}
	if (!d_aa && g_is_aa_proc && objc_getClass("AADeviceProvisioningSession") != Nil) {
		d_aa = true;
		elish_hook_method("AADeviceProvisioningSession", "deviceProvisioningInfo", false, (IMP)hook_aa_dev_prov, (IMP *)&orig_aa_dev_prov);
		elish_hook_method("AAURLSessionContext", "_additionalAbsintheHeadersForData:withFlowID:completion:", false, (IMP)hook_aa_absinthe, (IMP *)&orig_aa_absinthe);
		if (g_is_icloud_align_proc) {
			elish_hook_method("AARequest", "urlRequest", false, (IMP)hook_aa_base_req, (IMP *)&orig_aa_base_req);
		}
	}
	if (!d_ams && !g_is_preferences && !g_is_weather_proc && objc_getClass("AMSAnisette") != Nil) {
		d_ams = true;
		elish_hook_method("AMSAnisette", "_headersForRequest:account:type:", true, (IMP)hook_ams_ani_hdrs, (IMP *)&orig_ams_ani_hdrs);
	}
	/* Store & Weather hooks */
	static bool d_pat = false, d_acd = false, d_h3 = false, d_store_ams = false, d_rp = false, d_shim = false;
	if (!d_pat && (g_is_store_proc || g_is_weather_proc) && objc_getClass("NSPPrivateAccessTokenFetcher") != Nil) {
		if (elish_hook_method("NSPPrivateAccessTokenFetcher", "fetchTokenWithQueue:completionHandler:", false, (IMP)hook_pat_fetch, (IMP *)&orig_pat_fetch)) {
			d_pat = true;
		}
	}
	if (!d_acd && g_is_accountsd && objc_getClass("ACDDatabaseConnection") != Nil) {
		if (elish_hook_method("ACDDatabaseConnection", "managedObjectContext", false, (IMP)hook_acd_moc, (IMP *)&orig_acd_moc)) {
			d_acd = true;
		}
	}
	if (!d_h3 && (g_is_store_proc || g_is_weather_proc) && objc_getClass("NSMutableURLRequest") != Nil && objc_getClass("NSURLSessionConfiguration") != Nil) {
		d_h3 = true;
		elish_hook_method("NSMutableURLRequest", "initWithURL:cachePolicy:timeoutInterval:", false, (IMP)hook_mreq_init, (IMP *)&orig_mreq_init);
		elish_hook_method("NSMutableURLRequest", "setURL:", false, (IMP)hook_mreq_set_url, (IMP *)&orig_mreq_set_url);
		elish_hook_method("NSURLSessionConfiguration", "defaultSessionConfiguration", true, (IMP)hook_cfg_def, (IMP *)&orig_cfg_def);
		elish_hook_method("NSURLSessionConfiguration", "ephemeralSessionConfiguration", true, (IMP)hook_cfg_eph, (IMP *)&orig_cfg_eph);
		elish_hook_method("NSURLSessionConfiguration", "backgroundSessionConfigurationWithIdentifier:", true, (IMP)hook_cfg_bg, (IMP *)&orig_cfg_bg);
	}
	if (!d_rp && g_is_store_proc && (objc_getClass("AMSDefaults") != Nil || objc_getClass("AMSURLProtocolHandler") != Nil)) {
		int c = 0;
		c += elish_hook_method("AMSDefaults", "reversePushEnabled", true, (IMP)hook_ret_zero, NULL);
		c += elish_hook_method("AMSURLProtocolHandler", "shouldEnableReversePushForTask:", false, (IMP)hook_should_enable_rp, (IMP *)&orig_should_enable_rp);
		if (c > 0) d_rp = true;
	}
	if (!d_store_ams && g_is_store_proc && !g_is_accountsd && objc_getClass("AMSBagNetworkDataSource") != Nil) {
		int c = 0;
		c += elish_hook_method("ACAccount", "ams_storefront", false, (IMP)hook_ams_sf, (IMP *)&orig_ams_sf);
		c += elish_hook_method("ACAccount", "ams_storefrontForMediaType:", false, (IMP)hook_ams_sf_media, (IMP *)&orig_ams_sf_media);
		c += elish_hook_method("ACAccount", "ams_setStorefront:", false, (IMP)hook_ams_set_sf, (IMP *)&orig_ams_set_sf);
		c += elish_hook_method("ACAccount", "ams_setStorefront:forMediaType:", false, (IMP)hook_ams_set_sf_media, (IMP *)&orig_ams_set_sf_media);
		c += elish_hook_method("AMSBagNetworkDataSource", "cachedStorefront", false, (IMP)hook_cached_sf, (IMP *)&orig_cached_sf);
		c += elish_hook_method("AMSBagFixedAccountProvider", "bagStorefrontForAccountMediaType:", false, (IMP)hook_bag_sf_fixed, (IMP *)&orig_bag_sf_fixed);
		c += elish_hook_method("AMSBagActiveAccountProvider", "bagStorefrontForAccountMediaType:", false, (IMP)hook_bag_sf_active, (IMP *)&orig_bag_sf_active);
		c += elish_hook_method("AMSUserAgent", "_sharedComponentFairPlayDeviceType", false, (IMP)hook_fp_devtype_store, NULL);
		c += elish_hook_method("NSMutableURLRequest", "ams_addCookiesForAccount:clientInfo:bag:cleanupGlobalCookies:", false, (IMP)hook_add_cookies4, (IMP *)&orig_add_cookies4);
		c += elish_hook_method("AMSDefaults", "enableRemoteSecuritySigning", true, (IMP)hook_ret_no, NULL);
		c += elish_hook_method("AMSURLRequestEncoder", "enableRemoteSecuritySigning", false, (IMP)hook_ret_no, NULL);
		c += elish_hook_method("AMSURLSession", "dataTaskPromiseWithRequest:", false, (IMP)hook_ams_dt_prom, (IMP *)&orig_ams_dt_prom);
		c += elish_hook_method("AMSURLSession", "dataTaskWithRequest:completionHandler:", false, (IMP)hook_ams_dt_cb, (IMP *)&orig_ams_dt_cb);
		c += elish_hook_method("AMSURLSession", "createDataTaskWithRequest:signpostID:activity:dataTaskCreationCompletionHandler:requestCompletionHandler:", false, (IMP)hook_sess_create, (IMP *)&orig_sess_create);
		c += elish_hook_method("AMSMediaTokenService", "fetchMediaToken", false, (IMP)hook_fetch_media_tok, (IMP *)&orig_fetch_media_tok);
		if (g_is_appstore) {
			elish_hook_method("NSURLSession", "dataTaskWithRequest:completionHandler:", false, (IMP)hook_nsurl_dt_cb, (IMP *)&orig_nsurl_dt_cb);
		}
		elish_hook_method("AMSFairPlayContext", "fairplayContextIDWithError:", false, (IMP)hook_fp_ctx_zero, NULL);
		elish_hook_method("AMSKeybag", "fairplayContextWithError:", false, (IMP)hook_fp_ctx_zero, NULL);
		if (c > 0) {
			d_store_ams = true;
			elish_log("[elish-appleid][%s] armed Store AMS (%d sf=%s dtProm=%d dtCb=%d)\n",
			    g_proc, c, elish_get_storefront().UTF8String ?: "", orig_ams_dt_prom != NULL ? 1 : 0, orig_ams_dt_cb != NULL ? 1 : 0);
		}
	}
	if (!d_shim && g_is_store_proc && objc_getClass("ISAMSBagShim") != Nil) {
		d_shim = true;
		elish_hook_method("ISAMSBagShim", "arrayForKey:", false, (IMP)hook_shim_arr, (IMP *)&orig_shim_arr);
		elish_hook_method("ISAMSBagShim", "_bagValueForKey:valueType:", false, (IMP)hook_shim_val, (IMP *)&orig_shim_val);
	}
	static bool d_mescal = false, d_ssv = false;
	if (!d_mescal && (g_is_store_proc || g_is_weather_proc) &&
	    (objc_getClass("AMSMescalSession") != Nil || objc_getClass("AMSMescal") != Nil || objc_getClass("AMSMescalFairPlay") != Nil)) {
		int c = 0;
		c += elish_hook_method("AMSMescalSession", "signData:bag:error:", false, (IMP)hook_mescal_sess_sign_err, (IMP *)&orig_mescal_sess_sign_err);
		c += elish_hook_method("AMSMescalSession", "signData:bag:", false, (IMP)hook_mescal_sess_sign_bag, (IMP *)&orig_mescal_sess_sign_bag);
		c += elish_hook_method("AMSMescal", "signaturePromiseFromData:type:bag:", true, (IMP)hook_mescal_sig_prom, (IMP *)&orig_mescal_sig_prom);
		c += elish_hook_method("AMSMescalFairPlay", "signData:error:", false, (IMP)hook_fp_sign_data, (IMP *)&orig_fp_sign_data);
		c += elish_hook_method("AMSMescalFairPlay", "initWithMescalType:logKey:error:", false, (IMP)hook_fp_init_type, (IMP *)&orig_fp_init_type);
		c += elish_hook_method("AMSMescalFairPlay", "exchangeData:error:", false, (IMP)hook_fp_exchange, (IMP *)&orig_fp_exchange);
		c += elish_hook_method("AMSMescalFairPlay", "isComplete", false, (IMP)hook_fp_ret_yes, NULL);
		c += elish_hook_method("AMSMescalFairPlay", "verifySignature:forData:error:", false, (IMP)hook_fp_verify_sig, NULL);
		c += elish_hook_method("AMSMescalFairPlay", "verifyPrimeSignature:error:", false, (IMP)hook_fp_verify_prime, NULL);
		if (c > 0) {
			d_mescal = true;
			elish_log("[elish-appleid][%s] armed AMSMescal SAP (%d)\n", g_proc, c);
		}
	}
	if (!d_ssv && g_is_store_proc && objc_getClass("SSVFairPlaySAPSession") != Nil) {
		int c = 0;
		c += elish_hook_method("SSVFairPlaySAPSession", "signatureWithData:error:", false, (IMP)hook_ssv_sig_err, (IMP *)&orig_ssv_sig_err);
		c += elish_hook_method("SSVFairPlaySAPSession", "_signData:error:", false, (IMP)hook_ssv_sig_err, NULL);
		c += elish_hook_method("SSVFairPlaySAPSession", "signData:completionBlock:", false, (IMP)hook_ssv_sign_comp, (IMP *)&orig_ssv_sign_comp);
		c += elish_hook_method("SSVFairPlaySAPSession", "primed", false, (IMP)hook_fp_ret_yes, NULL);
		if (c > 0) {
			d_ssv = true;
			elish_log("[elish-appleid][%s] armed SSVFairPlaySAPSession (%d)\n", g_proc, c);
		}
	}
	static bool d_caml = false;
	if (!d_caml && (g_is_weather_proc || g_is_appstore) && objc_getClass("CAMetalLayer") != Nil) {
		if (elish_hook_method("CAMetalLayer", "setPixelFormat:", false, (IMP)hook_caml_set_pf, (IMP *)&orig_caml_set_pf)) {
			d_caml = true;
		}
	}
	pthread_mutex_unlock(&g_hook_mu);
}

static void
on_dyld_image_added(const struct mach_header *mh __unused, intptr_t slide __unused)
{
	install_objc_hooks();
}

__attribute__((constructor))
static void
elish_appleid_init(void)
{
	const char *p = getprogname();
	if (p == NULL || p[0] == '\0') return;
	strlcpy(g_proc, p, sizeof(g_proc));

	static const char *const kAllowed[] = {
		"akd", "accountsd", "appleaccountd", "Preferences",
		"AuthKitUIService", "cdpd", "cloudd", "bird", "apsd",
		"ind", "familycircled", "AppStore", "appstored",
		"amsaccountsd", "amsengagementd", "AMSUIAuthenticationViewService",
		"AMSEngagementViewService", "StoreKitUIService", "StoreKitUISceneService",
		"itunesstored", "storekitd", "jetpackassetd",
		"com.apple.sbd", "ProtectedCloudKeySyncing", "absd",
		"followupd", "appleidsetupd",
		"Weather", "weatherd", "WeatherWidget", "WeatherPoster",
	};
	for (size_t i = 0; i < sizeof(kAllowed) / sizeof(kAllowed[0]); i++) {
		if (strcmp(g_proc, kAllowed[i]) == 0) {
			g_enabled = true;
			break;
		}
	}
	if (!g_enabled) return;

	g_is_akd = (strcmp(g_proc, "akd") == 0);
	g_is_accountsd = (strcmp(g_proc, "accountsd") == 0);
	g_is_appleaccountd = (strcmp(g_proc, "appleaccountd") == 0);
	g_is_preferences = (strcmp(g_proc, "Preferences") == 0);
	g_is_cloudd = (strcmp(g_proc, "cloudd") == 0);
	g_is_cdpd = (strcmp(g_proc, "cdpd") == 0);
	g_is_appstore = (strcmp(g_proc, "AppStore") == 0);
	g_is_weather_proc = (strcmp(g_proc, "Weather") == 0 || strcmp(g_proc, "weatherd") == 0 ||
	                     strcmp(g_proc, "WeatherWidget") == 0 || strcmp(g_proc, "WeatherPoster") == 0);
	g_is_store_proc = g_is_appstore || g_is_accountsd ||
	                  strcmp(g_proc, "appstored") == 0 ||
	                  strcmp(g_proc, "amsaccountsd") == 0 ||
	                  strcmp(g_proc, "amsengagementd") == 0 ||
	                  strcmp(g_proc, "AMSUIAuthenticationViewService") == 0 ||
	                  strcmp(g_proc, "AMSEngagementViewService") == 0 ||
	                  strcmp(g_proc, "StoreKitUIService") == 0 ||
	                  strcmp(g_proc, "StoreKitUISceneService") == 0 ||
	                  strcmp(g_proc, "itunesstored") == 0 ||
	                  strcmp(g_proc, "storekitd") == 0 ||
	                  strcmp(g_proc, "jetpackassetd") == 0 ||
	                  strcmp(g_proc, "absd") == 0;
	g_is_kc_proc = g_is_akd || g_is_accountsd || g_is_appleaccountd || g_is_cdpd || g_is_cloudd ||
	               strcmp(g_proc, "bird") == 0 || strcmp(g_proc, "com.apple.sbd") == 0 ||
	               strcmp(g_proc, "ProtectedCloudKeySyncing") == 0 ||
	               strcmp(g_proc, "followupd") == 0 || strcmp(g_proc, "appleidsetupd") == 0;
	g_is_baa_proc = g_is_akd || g_is_preferences || g_is_appleaccountd || g_is_accountsd ||
	                strcmp(g_proc, "AuthKitUIService") == 0 ||
	                strcmp(g_proc, "AMSUIAuthenticationViewService") == 0 ||
	                strcmp(g_proc, "AMSEngagementViewService") == 0 ||
	                strcmp(g_proc, "followupd") == 0 || strcmp(g_proc, "appleidsetupd") == 0;
	g_is_aa_proc = g_is_appleaccountd || g_is_preferences || g_is_accountsd || g_is_akd ||
	               strcmp(g_proc, "ind") == 0 || strcmp(g_proc, "familycircled") == 0 ||
	               strcmp(g_proc, "followupd") == 0 || strcmp(g_proc, "appleidsetupd") == 0;
	g_is_icloud_align_proc = g_is_akd || g_is_appleaccountd || g_is_preferences || g_is_accountsd || g_is_cdpd ||
	                         strcmp(g_proc, "followupd") == 0 || strcmp(g_proc, "appleidsetupd") == 0;

	install_kc_fishhook();
	install_objc_hooks();
	_dyld_register_func_for_add_image(on_dyld_image_added);
	elish_log("[elish-appleid][%s] loaded pid=%d kc=%d baa=%d aa=%d store=%d weather=%d\n",
	    g_proc, (int)getpid(), g_is_kc_proc, g_is_baa_proc, g_is_aa_proc, g_is_store_proc, g_is_weather_proc);
}
