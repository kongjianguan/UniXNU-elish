#import "Monitor.h"
#import "EPHUDSettings.h"
#import "EPTransport.h"
#import <mach/mach.h>
#import <sys/stat.h>
#import <sys/param.h>
#import <sys/sysctl.h>
#import <unistd.h>
#import <signal.h>
#import <fcntl.h>
#import <dispatch/dispatch.h>
#import <errno.h>
#import <CommonCrypto/CommonDigest.h>
#include <atomic>

extern "C" int proc_pidpath(int,void *,uint32_t);
extern "C" int csops_audittoken(pid_t,unsigned,void *,size_t,audit_token_t *);
extern "C" int csops(pid_t,unsigned,void *,size_t);
static constexpr uint32_t validPlatform = 0x04000001;
static constexpr unsigned statusOp = 0, hashOp = 5;

static constexpr char bundled[] = "/private/var/ngpu/apps/ElishPerformance.app/ElishPerformance";
static std::atomic<int> registration{-1};
static void state(const char *phase, int code) {
    const int saved = errno;
    int fd = open("/private/var/run/elish-performance.state",O_WRONLY|O_CREAT|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK,0600);
    int failure = 0;
    struct stat st = {};
    if (fd < 0 || fstat(fd,&st)) {
        failure = errno;
    } else if (!S_ISREG(st.st_mode) || st.st_uid || st.st_nlink != 1 || (st.st_mode & 0077)) {
        failure = EPERM;
    } else if (ftruncate(fd,0) || dprintf(fd,"pid=%d stage=%s code=%d registration=%d\n",
                                        getpid(),phase,code,registration.load()) < 0) {
        failure = errno;
    }
    if (fd >= 0 && close(fd) && !failure) failure = errno;
    if (failure) dprintf(STDERR_FILENO,"pid=%d stage=%s code=%d state_errno=%d\n",getpid(),phase,code,failure);
    errno = saved;
}
#if EP_BOOTSTRAP
extern "C" int ElishRegisterPerformanceApp(void);
static void bootstrap(dispatch_queue_t queue) {
    dispatch_async(queue,^{
        @autoreleasepool {
            int rc = ElishRegisterPerformanceApp();
            registration.store(rc);
            state("registration",rc);
            if (rc) dispatch_after(dispatch_time(DISPATCH_TIME_NOW,10*NSEC_PER_SEC),queue,^{bootstrap(queue);});
        }
    });
}
#endif

struct BinaryIdentity {
    dev_t dev;
    ino_t inode;
    off_t size;
    timespec modified, changed;
    bool operator==(const BinaryIdentity &b) const {
        return dev == b.dev && inode == b.inode && size == b.size &&
            modified.tv_sec == b.modified.tv_sec && modified.tv_nsec == b.modified.tv_nsec &&
            changed.tv_sec == b.changed.tv_sec && changed.tv_nsec == b.changed.tv_nsec;
    }
};
static bool identity(int fd, BinaryIdentity &idn) {
    struct stat st = {};
    if (fstat(fd,&st) || st.st_uid != 0 || (st.st_mode & 07777) != 0755 || !S_ISREG(st.st_mode) ||
        st.st_nlink != 1 || st.st_size <= 0 || st.st_size > 32*1024*1024) return false;
    idn = {st.st_dev,st.st_ino,st.st_size,st.st_mtimespec,st.st_ctimespec};
    return true;
}
static int openBinary(const char *path) {
    NSString *parent = [NSString stringWithUTF8String:path].stringByDeletingLastPathComponent;
    int dir = open(parent.fileSystemRepresentation,O_RDONLY|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);
    if (dir < 0) return -1;
    struct stat st = {};
    int fd = -1;
    if (!fstat(dir,&st) && st.st_uid == 0 && (st.st_mode & 07777) == 0755)
        fd = openat(dir,"ElishPerformance",O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    close(dir);
    if (fd < 0) return -1;
    char resolved[MAXPATHLEN] = {};
    if (fcntl(fd,F_GETPATH,resolved) || strcmp(resolved,path)) { close(fd); return -1; }
    return fd;
}
static bool matches(int fd, const BinaryIdentity &before) {
    static constexpr uint8_t expected[] = {EP_IMAGE_HASH};
    static_assert(sizeof(expected)==CC_SHA256_DIGEST_LENGTH);
    CC_SHA256_CTX context;
    CC_SHA256_Init(&context);
    unsigned char bytes[16384], hash[CC_SHA256_DIGEST_LENGTH];
    for (;;) {
        ssize_t n = read(fd,bytes,sizeof(bytes));
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) return false;
        if (!n) break;
        CC_SHA256_Update(&context,bytes,CC_LONG(n));
    }
    CC_SHA256_Final(hash,&context);
    BinaryIdentity after = {};
    return identity(fd,after) && before == after && !memcmp(expected,hash,sizeof(hash));
}
static bool images(pid_t pid, NSString *application) {
    if (!application.length) return false;
    static pid_t last = -1;
    static BinaryIdentity first = {}, second = {};
    NSString *installed = [application stringByAppendingPathComponent:@"ElishPerformance"];
    int a = openBinary(installed.fileSystemRepresentation), b = openBinary(bundled);
    BinaryIdentity ia = {}, ib = {};
    bool ok = a >= 0 && b >= 0 && identity(a,ia) && identity(b,ib);
    if (ok && (last != pid || !(first == ia) || !(second == ib))) {
        ok = matches(a,ia) && matches(b,ib);
        if (ok) { last = pid; first = ia; second = ib; }
    }
    if (a >= 0) close(a);
    if (b >= 0) close(b);
    return ok;
}

static int authorize(xpc_object_t request, bool &cli) {
    audit_token_t token = {};
    xpc_dictionary_get_audit_token(request,&token);
    const uid_t uid = token.val[1];
    const pid_t pid = pid_t(token.val[5]);
    if (pid <= 1 || (uid != 501 && uid != 0)) return 1;
    uint32_t flags = 0;
    uint8_t actual[20] = {};
    char path[4096] = {};
    if (proc_pidpath(pid,path,sizeof(path)) <= 0) return 2;
    if (csops_audittoken(pid,statusOp,&flags,sizeof(flags),&token)) return 3;
    if ((flags & validPlatform) != validPlatform) return 4;
    if (csops_audittoken(pid,hashOp,actual,sizeof(actual),&token)) return 5;
    cli = uid == 0 && !strcmp(path,EP_DAEMON);
    if (cli) {
        uint8_t own[20] = {};
        return !csops(getpid(),hashOp,own,sizeof(own)) && !memcmp(actual,own,sizeof(own)) ? 0 : 6;
    }
    if (uid != 501) return 7;
    const unsigned char expected[] = {EP_APP_HASH};
    static_assert(sizeof(expected) == sizeof(actual));
    if (memcmp(actual,expected,sizeof(actual))) return 8;
    NSString *application = nil;
    if (EPResolveApplication(NO,&application)) return 10;
    NSString *installed = [application stringByAppendingPathComponent:@"ElishPerformance"];
    if (strcmp(path,installed.fileSystemRepresentation)) return 7;
    return images(pid,application) ? 0 : 9;
}

static void respond(xpc_connection_t peer, xpc_object_t reply, NSDictionary *response) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:response options:0 error:NULL];
    if (data.length && data.length <= 512*1024) xpc_dictionary_set_data(reply,"payload",data.bytes,data.length);
    xpc_connection_send_message(peer,reply);
}

static dispatch_queue_t sampleQueue;

static dispatch_queue_t processQueue() {
    static dispatch_queue_t queue = dispatch_queue_create("local.elish.monitor.processes",DISPATCH_QUEUE_SERIAL);
    return queue;
}

static EPProcessMonitor *processMonitor() {
    static EPProcessMonitor *monitor = [EPProcessMonitor new];
    return monitor;
}

// 两个入口共用同一份 CPU 差值基准，仅在进程队列内访问。
static NSDictionary *processSnapshot(uint64_t *timestamp = nullptr) {
    static NSDictionary *snapshot;
    static uint64_t taken;
    uint64_t now = EPUptime();
    if (!snapshot || now-taken >= 900000) {
        taken = now;
        snapshot = [processMonitor() snapshot];
    }
    if (timestamp) *timestamp = taken;
    return snapshot;
}

dispatch_block_t EPHUDRequestRanking(void (^completion)(NSDictionary *ranking)) {
    dispatch_block_t work = dispatch_block_create(DISPATCH_BLOCK_INHERIT_QOS_CLASS,^{
        @autoreleasepool {
            uint64_t taken;
            NSDictionary *snapshot = processSnapshot(&taken);
            NSMutableArray<NSDictionary *> *leaders = [NSMutableArray arrayWithCapacity:EPHUDRankCount];
            for (NSDictionary *row in snapshot[@"rows"]) {
                NSNumber *load = row[@"pct"];
                if (!EPHUDNumber(load) || load.doubleValue < 0) continue;
                NSUInteger index = 0;
                for (NSDictionary *other in leaders) {
                    if ([other[@"pid"] isEqual:row[@"pid"]]) { index = EPHUDRankCount; break; }
                    NSComparisonResult order = [load compare:other[@"pct"]];
                    if (order == NSOrderedAscending || (order == NSOrderedSame && [row[@"pid"] intValue] > [other[@"pid"] intValue])) ++index;
                }
                if (index >= EPHUDRankCount) continue;
                [leaders insertObject:row atIndex:index];
                if (leaders.count > EPHUDRankCount) [leaders removeLastObject];
            }
            NSMutableArray *rows = [NSMutableArray arrayWithCapacity:leaders.count];
            for (NSDictionary *row in leaders) {
                NSMutableDictionary *entry = [@{@"name":row[@"name"],@"pid":row[@"pid"],@"pct":row[@"pct"]} mutableCopy];
                if (row[@"resident"]) entry[@"resident"] = row[@"resident"];
                [rows addObject:entry];
            }
            NSDictionary *ranking = @{@"rows":rows,@"available":snapshot[@"ok"],@"t_us":@(taken)};
            dispatch_async(sampleQueue,^{ completion(ranking); });
        }
    });
    dispatch_async(processQueue(),work);
    return work;
}

static void serve(EPSessions *service, xpc_object_t message) {
    if (xpc_get_type(message) != XPC_TYPE_DICTIONARY) return;
    xpc_connection_t peer = xpc_dictionary_get_remote_connection(message);
    xpc_object_t reply = xpc_dictionary_create_reply(message);
    if (!peer || !reply) return;
    bool cli = false;
    int code = authorize(message,cli);
    static int previous = -1;
    if (code != previous) {
        state("client",code);
        previous = code;
    }
    NSDictionary *request = code ? nil : EPDecode(message,2048);
    BOOL listing = [request[@"op"] isEqual:@"processes"];
    if (!cli && (listing || [request[@"op"] isEqual:@"process-detail"])) {
        dispatch_async(processQueue(),^{
            @autoreleasepool { respond(peer,reply,listing ? processSnapshot() : [processMonitor() detail:request]); }
        });
        return;
    }
    NSDictionary *response;
    if (request && (!cli || [request[@"op"] isEqual:@"sample"])) {
        response = [service request:request];
        if (cli) {
            NSMutableDictionary *result = [response mutableCopy];
            result[@"registration"] = @(registration.load());
            response = result;
        }
    } else {
        response = @{@"ok":@NO,@"error":code ? [NSString stringWithFormat:@"无法验证客户端身份（%d）",code] : @"无效请求"};
    }
    respond(peer,reply,response);
}

static int diagnostic() {
    int code = 0;
    uint64_t first = 0;
    for (int i=0;i<2;i++) @autoreleasepool {
        NSDictionary *response = EPExchange(@{@"op":@"sample",@"after":@0});
        if (![response[@"ok"] isEqual:@YES]) {
            uint32_t flags = 0;
            int statusError = csops(getpid(),statusOp,&flags,sizeof(flags)) ? errno : 0;
            NSString *reason = response ? response[@"error"] : @"未收到完整的 XPC 回复";
            if (![reason isKindOfClass:NSString.class]) reason = @"服务返回了无效的错误信息";
            NSString *application = nil;
            int containerError = EPResolveApplication(NO,&application);
            fprintf(stderr,"diagnostic sample=%d flags=0x%08x csops_errno=%d container_error=%d images=%d error=%s\n",
                    i+1,flags,statusError,containerError,images(getpid(),application),reason.UTF8String);
            return 3;
        }
        if (!i) { first = [response[@"next"] unsignedLongLongValue]; usleep(850000); continue; }
        NSDictionary *sample = [response[@"samples"] lastObject];
        NSDictionary *health = response[@"health"];
        NSString *application = nil;
        int containerError = EPResolveApplication(NO,&application);
        BOOL imageOK = images(getpid(),application);
        BOOL progress = [response[@"next"] unsignedLongLongValue] > first;
        BOOL registered = EPApplicationRegistered(application);
        BOOL installation = imageOK && registered && (!EP_BOOTSTRAP || [response[@"registration"] isEqual:@0]);
        BOOL foreground = [health[@"pid"] intValue] > 1 && [sample[@"bundle"] length] &&
                          [sample[@"pid"] isEqual:health[@"pid"]];
        BOOL threads = [health[@"thread_delta_count"] unsignedIntegerValue] && [sample[@"threads"] count];
        BOOL capture = progress && [health[@"kernel"] boolValue] && foreground && threads &&
                       [sample[@"hz"] unsignedIntegerValue] > 0 && [response[@"samples"] count] >= 2;
        BOOL good = installation && capture;
        NSDictionary *report = @{@"ok":@(good),@"images":@(imageOK),@"progress":@(progress),@"registration":response[@"registration"],@"health":health,@"recording":response[@"recording"],
            @"installation":@(installation),@"capture":@(capture),@"registered":@(registered),
            @"container_error":@(containerError),@"bundle_path":application ?: @"",
            @"foreground":@(foreground),@"thread_deltas":@(threads),@"hud":response[@"hud"],
            @"next":response[@"next"],@"samples":@([response[@"samples"] count]),
            @"fields":[sample.allKeys sortedArrayUsingSelector:@selector(compare:)] ?: @[]};
        NSData *json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingSortedKeys error:NULL];
        fwrite(json.bytes,1,json.length,stdout);
        putchar('\n');
        if (!good) code = 4;
    }
    return code;
}

static int memoryCheck() {
    const task_t task = mach_task_self();
    const vm_size_t bytes = 640ULL << 20;
    const vm_size_t page = vm_page_size;
    uint32_t pressure = 0;
    size_t count = sizeof(pressure);
    if (sysctlbyname("kern.memorystatus_vm_pressure_level",&pressure,&count,nullptr,0) ||
        pressure != DISPATCH_MEMORYPRESSURE_NORMAL) return 75;
    const uint64_t start = EPUptime();
    vm_address_t original = 0, shared = 0;
    if (!page || bytes % page || vm_allocate(task,&original,bytes,VM_FLAGS_ANYWHERE) != KERN_SUCCESS) return 71;
    auto words = reinterpret_cast<volatile uint64_t *>(original);
    const uint64_t stride = page/sizeof(uint64_t);
    for (uint64_t i = 0; i < bytes/page; ++i) {
        words[i*stride] = start ^ i;
        words[(i+1)*stride-1] = ~(start ^ i);
    }
    vm_prot_t current = 0, maximum = 0;
    kern_return_t mapped = vm_remap(task,&shared,bytes,0,VM_FLAGS_ANYWHERE,task,original,
                                    FALSE,&current,&maximum,VM_INHERIT_NONE);
    if (mapped != KERN_SUCCESS || shared == original || (current & VM_PROT_DEFAULT) != VM_PROT_DEFAULT) return 72;
    auto alias = reinterpret_cast<volatile uint64_t *>(shared);
    for (uint64_t i = 0; i < bytes/page; ++i) {
        if (alias[i*stride] != (start ^ i) || alias[(i+1)*stride-1] != ~(start ^ i)) return 73;
        alias[i*stride] = ~(start ^ i);
    }
    task_vm_info_data_t info = {};
    mach_msg_type_number_t size = TASK_VM_INFO_COUNT;
    if (task_info(task,TASK_VM_INFO,reinterpret_cast<task_info_t>(&info),&size) != KERN_SUCCESS ||
        size < TASK_VM_INFO_REV1_COUNT) return 74;
    usleep(550000);
    if (vm_deallocate(task,shared,bytes) != KERN_SUCCESS) return 76;
    for (uint64_t i = 0; i < bytes/page; ++i) {
        if (words[i*stride] != ~(start ^ i) || words[(i+1)*stride-1] != ~(start ^ i)) return 77;
    }
    if (vm_deallocate(task,original,bytes) != KERN_SUCCESS) return 78;
    NSDictionary *result = @{@"pid":@(getpid()),@"bytes":@(bytes),@"page_bytes":@(page),@"pages_checked":@(bytes/page),
        @"resident_bytes":@(info.resident_size),@"footprint_bytes":@(info.phys_footprint),
        @"start_us":@(start),@"end_us":@(EPUptime())};
    NSData *data = [NSJSONSerialization dataWithJSONObject:result options:NSJSONWritingSortedKeys error:NULL];
    return data && fwrite(data.bytes,1,data.length,stdout) == data.length ? 0 : 79;
}

int main(int argc,char **argv) {
    const bool selfCheck = argc == 2 && !strcmp(argv[1],"--self-check");
    const bool checkMemory = argc == 2 && !strcmp(argv[1],"--memory-check");
    const uid_t uid = geteuid();
    if ((!selfCheck && !checkMemory) || uid) dprintf(STDERR_FILENO,"pid=%d stage=main euid=%u argc=%d\n",getpid(),uid,argc);
    if (uid) return 77;
    if (!selfCheck && !checkMemory && argc != 1) return 64;
    @autoreleasepool {
        if (selfCheck) return diagnostic();
        if (checkMemory) return memoryCheck();
        umask(0077);
        state("start",0);
        EPSessions *service = [[EPSessions alloc] initAt:[NSURL fileURLWithPath:@EP_DIRECTORY isDirectory:YES]];
        if (!service) { state("storage",errno); return 73; }
        sampleQueue = dispatch_queue_create("local.elish.monitor.samples",DISPATCH_QUEUE_SERIAL);
        dispatch_queue_t queue = sampleQueue;
        __attribute__((objc_precise_lifetime)) dispatch_source_t timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER,0,0,queue);
        dispatch_source_set_timer(timer,DISPATCH_TIME_NOW,250*NSEC_PER_MSEC,10*NSEC_PER_MSEC);
        dispatch_source_set_event_handler(timer,^{ @autoreleasepool { [service tick]; } });
        dispatch_resume(timer);
#if EP_BOOTSTRAP
        registration.store(-2);
        dispatch_queue_t installer = dispatch_queue_create("local.elish.monitor.registration",DISPATCH_QUEUE_SERIAL);
        xpc_set_event_stream_handler("com.apple.notifyd.matching",installer,^(xpc_object_t event) {
            const char *key = xpc_dictionary_get_string(event,XPC_EVENT_KEY_NAME);
            if (key && !strcmp(key,"com.apple.springboard.finishedstartup") && registration.load() == 0)
                bootstrap(installer);
        });
        bootstrap(installer);
#endif
        signal(SIGTERM,SIG_IGN);
        __attribute__((objc_precise_lifetime)) dispatch_source_t term = dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL,SIGTERM,0,queue);
        dispatch_source_set_event_handler(term,^{ [service shutdown]; exit(0); });
        dispatch_resume(term);
        static xpc_connection_t listener;
        listener = xpc_connection_create_mach_service(EP_SERVICE,queue,XPC_CONNECTION_MACH_SERVICE_LISTENER);
        if (!listener) { state("listener",errno); return 71; }
        xpc_connection_set_event_handler(listener,^(xpc_object_t event) {
            if (xpc_get_type(event) != XPC_TYPE_CONNECTION) {
                state("interrupted",event == XPC_ERROR_CONNECTION_INVALID ? 1 : 2);
                exit(71);
            }
            xpc_connection_t peer = (xpc_connection_t)event;
            xpc_connection_set_target_queue(peer,queue);
            xpc_connection_set_event_handler(peer,^(xpc_object_t message) {
                @autoreleasepool { serve(service,message); }
            });
            xpc_connection_resume(peer);
        });
        state("listening",0);
        xpc_connection_resume(listener);
        dispatch_main();
    }
}
