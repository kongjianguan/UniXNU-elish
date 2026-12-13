#import "Monitor.h"
#import <sys/un.h>
#import <mach/mach.h>
#import <sys/stat.h>
#import <sys/param.h>
#import <unistd.h>
#import <signal.h>
#import <fcntl.h>
#import <dispatch/dispatch.h>
#import <errno.h>
#import <CommonCrypto/CommonDigest.h>
#include <atomic>

extern "C" int launch_activate_socket(const char *,int **,size_t *);
extern "C" int proc_pidpath(int,void *,uint32_t);
extern "C" int csops_audittoken(pid_t,unsigned,void *,size_t,audit_token_t *);
extern "C" int csops(pid_t,unsigned,void *,size_t);
static constexpr uint32_t validPlatform = 0x04000001;
static constexpr unsigned statusOp = 0, hashOp = 5;

static constexpr char installed[] = "/private/var/containers/Bundle/Application/DA9B0422-7531-4F3D-8D44-81A03E709D63/ElishPerformance.app/ElishPerformance";
static constexpr char bundled[] = "/private/var/ngpu/apps/ElishPerformance.app/ElishPerformance";
static std::atomic<int> registration{-1};
#if EP_BOOTSTRAP
extern "C" int ElishRegisterPerformanceApp(void);
static void bootstrap(dispatch_queue_t queue) {
    dispatch_async(queue,^{
        @autoreleasepool {
            int rc = ElishRegisterPerformanceApp();
            registration.store(rc);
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
    if (fstat(fd,&st) || st.st_uid != 0 || (st.st_mode & 0022) || !S_ISREG(st.st_mode) ||
        !(st.st_mode & 0111) || st.st_size <= 0 || st.st_size > 32*1024*1024) return false;
    idn = {st.st_dev,st.st_ino,st.st_size,st.st_mtimespec,st.st_ctimespec};
    return true;
}
static int openBinary(const char *path) {
    NSString *parent = [NSString stringWithUTF8String:path].stringByDeletingLastPathComponent;
    int dir = open(parent.fileSystemRepresentation,O_RDONLY|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);
    if (dir < 0) return -1;
    struct stat st = {};
    int fd = -1;
    if (!fstat(dir,&st) && st.st_uid == 0 && !(st.st_mode & 0022))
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
static bool images(pid_t pid) {
    static pid_t last = -1;
    static BinaryIdentity first = {}, second = {};
    int a = openBinary(installed), b = openBinary(bundled);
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

static bool authorize(int fd, bool &cli) {
    uid_t uid = 0;
    gid_t gid = 0;
    pid_t pid = 0;
    audit_token_t token = {};
    socklen_t length = sizeof(pid), tokenSize = sizeof(token);
    if (getpeereid(fd,&uid,&gid) || (uid != 501 && uid != 0) ||
        getsockopt(fd,SOL_LOCAL,LOCAL_PEERPID,&pid,&length) || length != sizeof(pid) || pid <= 0 ||
        getsockopt(fd,SOL_LOCAL,LOCAL_PEERTOKEN,&token,&tokenSize) || tokenSize != sizeof(token) ||
        token.val[5] != uint32_t(pid) || token.val[1] != uid) return false;
    uint32_t flags = 0;
    uint8_t actual[20] = {};
    char path[4096] = {};
    if (proc_pidpath(pid,path,sizeof(path)) <= 0 ||
        csops_audittoken(pid,statusOp,&flags,sizeof(flags),&token) ||
        (flags & validPlatform) != validPlatform ||
        csops_audittoken(pid,hashOp,actual,sizeof(actual),&token)) return false;
    cli = uid == 0 && !strcmp(path,EP_DAEMON);
    if (cli) {
        uint8_t own[20] = {};
        return !csops(getpid(),hashOp,own,sizeof(own)) && !memcmp(actual,own,sizeof(own));
    }
    if (uid != 501 || strcmp(path,installed)) return false;
    const unsigned char expected[] = {EP_APP_HASH};
    static_assert(sizeof(expected) == sizeof(actual));
    return !memcmp(actual,expected,sizeof(actual)) && images(pid);
}

static bool configure(int fd) {
    int yes = 1;
    timeval timeout = {2,0};
    return !setsockopt(fd,SOL_SOCKET,SO_NOSIGPIPE,&yes,sizeof(yes)) &&
           !setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout)) &&
           !setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));
}

static NSDictionary *receiveJSON(int fd, size_t limit) {
    NSMutableData *data = [NSMutableData data];
    uint64_t start = EPUptime();
    while (data.length < limit && EPUptime()-start < 2500000) {
        char buf[4096];
        ssize_t n = recv(fd,buf,MIN(sizeof(buf),limit-data.length),0);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return nil;
        [data appendBytes:buf length:n];
        if (!memchr(buf,'\n',n)) continue;
        if (buf[n-1]!='\n') return nil;
        id value = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
        return [value isKindOfClass:NSDictionary.class] ? value : nil;
    }
    return nil;
}

static bool sendJSON(int fd, NSDictionary *value) {
    NSMutableData *line = [[NSJSONSerialization dataWithJSONObject:value options:0 error:NULL] mutableCopy];
    if (!line || line.length >= 512*1024) return false;
    [line appendBytes:"\n" length:1];
    size_t offset = 0;
    while (offset < line.length) {
        ssize_t n = send(fd,static_cast<const char *>(line.bytes)+offset,line.length-offset,0);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return false;
        offset += n;
    }
    return true;
}

static int diagnostic() {
    int code = 0;
    uint64_t first = 0;
    for (int i=0;i<2;i++) @autoreleasepool {
        int fd = socket(AF_UNIX,SOCK_STREAM,0);
        sockaddr_un addr = {};
        addr.sun_family = AF_UNIX;
        addr.sun_len = sizeof(addr);
        strlcpy(addr.sun_path,EP_SOCKET,sizeof(addr.sun_path));
        uid_t uid;
        gid_t gid;
        if (fd < 0 || !configure(fd) || connect(fd,reinterpret_cast<sockaddr *>(&addr),sizeof(addr)) ||
            getpeereid(fd,&uid,&gid) || uid || !sendJSON(fd,@{@"op":@"sample",@"after":@0})) {
            perror("diagnostic"); return 2;
        }
        NSDictionary *response = receiveJSON(fd,512*1024);
        close(fd);
        if (![response[@"ok"] isEqual:@YES]) { fprintf(stderr,"diagnostic: service unavailable or access denied\n"); return 3; }
        if (!i) { first = [response[@"next"] unsignedLongLongValue]; usleep(850000); continue; }
        NSDictionary *sample = [response[@"samples"] lastObject];
        NSDictionary *health = response[@"health"];
        BOOL imageOK = images(getpid());
        BOOL progress = [response[@"next"] unsignedLongLongValue] > first;
        BOOL registered = !EP_BOOTSTRAP || [response[@"registration"] intValue] == 0;
        BOOL good = imageOK && progress && registered && [health[@"kernel"] boolValue] && [health[@"sbs"] boolValue] &&
                    [health[@"pid"] intValue] > 0 && sample[@"hz"] && [response[@"samples"] count] >= 2;
        NSDictionary *report = @{@"ok":@(good),@"images":@(imageOK),@"progress":@(progress),@"registration":response[@"registration"],@"health":health,@"recording":response[@"recording"],
            @"next":response[@"next"],@"samples":@([response[@"samples"] count]),
            @"fields":[sample.allKeys sortedArrayUsingSelector:@selector(compare:)] ?: @[]};
        NSData *json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingSortedKeys error:NULL];
        fwrite(json.bytes,1,json.length,stdout);
        putchar('\n');
        if (!good) code = 4;
    }
    return code;
}

int main(int argc,char **argv) {
    @autoreleasepool {
        if (geteuid()) return 77;
        if (argc == 2 && !strcmp(argv[1],"--self-check")) return diagnostic();
        if (argc != 1) return 64;
        umask(0077);
        size_t count = 0;
        int *fds = nullptr;
        if (launch_activate_socket("Monitor",&fds,&count) || count != 1) return 71;
        int listener = fds[0];
        free(fds);
        sockaddr_un address = {};
        socklen_t size = sizeof(address);
        if (getsockname(listener,reinterpret_cast<sockaddr *>(&address),&size) || address.sun_family != AF_UNIX ||
            strcmp(address.sun_path,EP_SOCKET) || listen(listener,8)) return 71;
        struct stat st = {};
        if (lstat(EP_SOCKET,&st) || !S_ISSOCK(st.st_mode) || st.st_uid != 0 ||
            chown(EP_SOCKET,0,501) || chmod(EP_SOCKET,0660)) return 77;
        EPSessions *service = [[EPSessions alloc] initAt:[NSURL fileURLWithPath:@EP_DIRECTORY isDirectory:YES]];
        if (!service) return 73;
        dispatch_queue_t queue = dispatch_queue_create("local.elish.monitor.samples",DISPATCH_QUEUE_SERIAL);
        __attribute__((objc_precise_lifetime)) dispatch_source_t timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER,0,0,queue);
        dispatch_source_set_timer(timer,DISPATCH_TIME_NOW,250*NSEC_PER_MSEC,10*NSEC_PER_MSEC);
        dispatch_source_set_event_handler(timer,^{ @autoreleasepool { [service tick]; } });
        dispatch_resume(timer);
#if EP_BOOTSTRAP
        registration.store(-2);
        bootstrap(dispatch_queue_create("local.elish.monitor.registration",DISPATCH_QUEUE_SERIAL));
#endif
        signal(SIGTERM,SIG_IGN);
        __attribute__((objc_precise_lifetime)) dispatch_source_t term = dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL,SIGTERM,0,queue);
        dispatch_source_set_event_handler(term,^{ [service shutdown]; exit(0); });
        dispatch_resume(term);
        for (;;) @autoreleasepool {
            int fd = accept(listener,nullptr,nullptr);
            if (fd < 0 && errno == EINTR) continue;
            if (fd < 0) return 71;
            bool cli = false;
            if (configure(fd) && authorize(fd,cli)) {
                NSDictionary *request = receiveJSON(fd,2048);
                if (request && (!cli || [request[@"op"] isEqual:@"sample"])) {
                    __block NSDictionary *response;
                    dispatch_sync(queue,^{ @autoreleasepool { response = [service request:request]; } });
                    if (cli) {
                        NSMutableDictionary *result = [response mutableCopy];
                        result[@"registration"] = @(registration.load());
                        response = result;
                    }
                    sendJSON(fd,response);
                }
            }
            close(fd);
        }
    }
}
