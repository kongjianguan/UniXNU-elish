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
#import "PerformanceTrust.h"
#include <atomic>

extern "C" int proc_pidpath(int,void *,uint32_t);
extern "C" int csops_audittoken(pid_t,unsigned,void *,size_t,audit_token_t *);
extern "C" int csops(pid_t,unsigned,void *,size_t);
static constexpr uint32_t validPlatform = 0x04000001;
static constexpr unsigned statusOp = 0, hashOp = 5;
[[gnu::used]] static constexpr char authority[] = "elish-owner-receipt/1";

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

static NSDictionary *images(pid_t pid,NSString *application) {
    if (!application.length) return nil;
    static pid_t last = -1;
    static NSDictionary *verified;
    static NSArray *previous;
    static NSArray *paths = @[@"",@"ElishPerformance",@"Info.plist",@"_CodeSignature",@"_CodeSignature/CodeResources",
                              @"Icon-76@2x~ipad.png",@"Icon-83.5@2x~ipad.png"];
    auto identity = [&]() -> NSArray * {
        NSMutableArray *stamps = [NSMutableArray arrayWithObject:application];
        for (NSString *relative in paths) {
            NSString *path = relative.length ? [application stringByAppendingPathComponent:relative] : application;
            struct stat st = {};
            bool dir = !relative.length || [relative isEqual:@"_CodeSignature"];
            mode_t mode = dir || [relative isEqual:@"ElishPerformance"] ? 0755 : 0644;
            if (lstat(path.fileSystemRepresentation,&st) || st.st_uid || (st.st_mode&07777)!=mode ||
                (dir ? !S_ISDIR(st.st_mode) : !S_ISREG(st.st_mode) || st.st_nlink!=1)) return nil;
            [stamps addObject:@[@(st.st_dev),@(st.st_ino),@(st.st_size),@(st.st_ctimespec.tv_sec),
                                @(st.st_ctimespec.tv_nsec),@(st.st_mtimespec.tv_sec),@(st.st_mtimespec.tv_nsec)]];
        }
        return stamps;
    };
    NSArray *before = identity();
    if (!before) return nil;
    if (pid!=last || ![previous isEqual:before]) {
        NSDictionary *record = eptrust::verify(application,eptrust::receipt(application));
        if (!record || ![before isEqual:identity()]) return nil;
        previous = before;
        verified = record;
        last = pid;
    }
    return verified;
}

static int authorize(xpc_object_t request,bool &cli,pid_t &sender,NSDictionary **app) {
    audit_token_t token = {};
    xpc_dictionary_get_audit_token(request,&token);
    const uid_t uid = token.val[1];
    const pid_t pid = pid_t(token.val[5]);
    sender = pid;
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
    NSString *application = nil;
    if (EPResolveApplication(NO,&application)) return 10;
    NSString *installed = [application stringByAppendingPathComponent:@"ElishPerformance"];
    if (strcmp(path,installed.fileSystemRepresentation)) return 7;
    *app = images(pid,application);
    if (!*app) return 9;
    NSString *live = eptrust::hex([NSData dataWithBytes:actual length:sizeof(actual)]);
    return [(*app)[@"code_objects"][0][@"cdhash"] isEqual:live] ? 0 : 8;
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

// 进程列表和排行共用同一份 CPU 差值基准，仅在进程队列内访问。
static NSDictionary *processSnapshot(uint64_t *timestamp = nullptr) {
    static NSDictionary *snapshot;
    static uint64_t taken;
    uint64_t now = EPUptime();
    if (!snapshot || now-taken >= 900000) {
        snapshot = [processMonitor() snapshot];
        taken = EPUptime();
    }
    if (timestamp) *timestamp = taken;
    return snapshot;
}

dispatch_block_t EPRequestRanking(void (^completion)(NSDictionary *ranking)) {
    dispatch_block_t work = dispatch_block_create(DISPATCH_BLOCK_INHERIT_QOS_CLASS,^{
        @autoreleasepool {
            uint64_t taken;
            NSDictionary *snapshot = processSnapshot(&taken);
            NSMutableArray<NSDictionary *> *leaders = [NSMutableArray arrayWithCapacity:EPHUDRankCount];
            for (NSDictionary *row in snapshot[@"rows"]) {
                NSNumber *load = row[@"pct"];
                if (!EPHUDNumber(load) || load.doubleValue < 0 || ![row[@"name"] length]) continue;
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
                [rows addObject:@{@"name":row[@"name"],@"pid":row[@"pid"],@"pct":row[@"pct"],
                                  @"resident":row[@"resident"],@"span_us":row[@"span_us"]}];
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
    pid_t sender = 0;
    NSDictionary *app = nil;
    int code = authorize(message,cli,sender,&app);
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
        static NSDictionary *client;
        static uint64_t sent,ack,taken;
        if (app && [request[@"op"] isEqual:@"sample"] && [response[@"ok"] isEqual:@YES]) {
            if (![client[@"pid"] isEqual:@(sender)] || ![client[@"cdhash"] isEqual:app[@"code_objects"][0][@"cdhash"]]) {
                sent = ack = taken = 0;
                client = @{@"pid":@(sender),@"cdhash":app[@"code_objects"][0][@"cdhash"],
                           @"version":app[@"version"],@"build":app[@"build"]};
            }
            if (sent>ack && [request[@"epoch"] isEqual:response[@"epoch"]] && [request[@"after"] isEqual:@(sent)]) {
                ack = sent;
                taken = EPUptime();
            }
            if ([response[@"samples"] count] && [response[@"health"][@"kernel"] boolValue])
                sent = [response[@"next"] unsignedLongLongValue];
        }
        if (cli) {
            NSMutableDictionary *result = [response mutableCopy];
            result[@"registration"] = @(registration.load());
            result[@"daemon_pid"] = @(getpid());
            result[@"authority"] = [NSString stringWithUTF8String:authority];
            if (client && ack && EPUptime()-taken<3000000) {
                result[@"client"] = client;
                result[@"acknowledged"] = @(ack);
            }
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
                    i+1,flags,statusError,containerError,images(getpid(),application)!=nil,reason.UTF8String);
            return 3;
        }
        if (!i) { first = [response[@"next"] unsignedLongLongValue]; usleep(850000); continue; }
        NSDictionary *sample = [response[@"samples"] lastObject];
        NSDictionary *health = response[@"health"];
        NSString *application = nil;
        int containerError = EPResolveApplication(NO,&application);
        BOOL imageOK = images(getpid(),application)!=nil;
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
            @"client":response[@"client"] ?: @{},@"acknowledged":response[@"acknowledged"] ?: @0,
            @"daemon_pid":response[@"daemon_pid"] ?: @0,@"epoch":response[@"epoch"] ?: @"",
            @"authority":response[@"authority"] ?: @"",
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
