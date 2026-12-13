#import "EP.h"
#import <sys/socket.h>
#import <sys/un.h>
#import <unistd.h>
#import <fcntl.h>
#import <errno.h>
#import <string.h>

static int EPOpenSocket(NSError **error) {
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) {
        if (error) *error = [NSError errorWithDomain:@"EPClient" code:errno userInfo:@{NSLocalizedDescriptionKey: @"socket 创建失败"}];
        return -1;
    }
    int yes = 1;
    if (setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &yes, sizeof(yes))) { close(fd); return -1; }
    struct timeval tv;
    tv.tv_sec = 2;
    tv.tv_usec = 0;
    if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv)) ||
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv))) {
        close(fd);
        return -1;
    }
    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    addr.sun_len = (uint8_t)sizeof(addr);
    const char *path = EPRuntimeSocketPath.UTF8String;
    if (strlen(path) >= sizeof(addr.sun_path)) {
        close(fd);
        if (error) *error = [NSError errorWithDomain:@"EPClient" code:EINVAL userInfo:@{NSLocalizedDescriptionKey: @"服务路径过长"}];
        return -1;
    }
    strlcpy(addr.sun_path, path, sizeof(addr.sun_path));
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        int err = errno;
        close(fd);
        if (error) *error = [NSError errorWithDomain:@"EPClient" code:err userInfo:@{NSLocalizedDescriptionKey: [NSString stringWithFormat:@"无法连接性能服务 · %s",strerror(err)]}];
        return -1;
    }
    uid_t uid;
    gid_t gid;
    if (getpeereid(fd,&uid,&gid) || uid != 0) { close(fd); return -1; }
    return fd;
}

static BOOL EPWriteAll(int fd, const void *bytes, size_t length) {
    const uint8_t *cursor = bytes;
    size_t remaining = length;
    while (remaining > 0) {
        ssize_t wrote = write(fd, cursor, remaining);
        if (wrote <= 0) {
            if (errno == EINTR) continue;
            return NO;
        }
        cursor += wrote;
        remaining -= (size_t)wrote;
    }
    return YES;
}

static NSData *EPReadLine(int fd) {
    NSMutableData *data = [NSMutableData data];
    uint8_t buffer[4096];
    uint64_t start = EPUptime();
    while (data.length < 512*1024 && EPUptime()-start < 4000000) {
        ssize_t got = read(fd, buffer, sizeof(buffer));
        if (got > 0) {
            [data appendBytes:buffer length:(NSUInteger)got];
            if (memchr(buffer, '\n', (size_t)got)) return buffer[got-1]=='\n' ? data : nil;
            continue;
        }
        if (got == 0) break;
        if (errno == EINTR) continue;
        break;
    }
    return nil;
}


NSURL *EPDirectory(void) {
    NSURL *docs = [NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
    return [docs URLByAppendingPathComponent:@"Recordings" isDirectory:YES];
}

static NSError *issue(NSString *text) {
    return [NSError errorWithDomain:@"EPClient" code:1 userInfo:@{NSLocalizedDescriptionKey:text}];
}

static NSDictionary *request(NSDictionary *body, NSError **error) {
    int fd = EPOpenSocket(error);
    if (fd < 0) {
        if (!*error) *error = issue(@"无法确认本机服务身份");
        return nil;
    }
    NSMutableData *line = [[NSJSONSerialization dataWithJSONObject:body options:0 error:error] mutableCopy];
    [line appendBytes:"\n" length:1];
    NSData *data = line && EPWriteAll(fd,line.bytes,line.length) ? EPReadLine(fd) : nil;
    close(fd);
    NSDictionary *r = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:error] : nil;
    if (![r isKindOfClass:NSDictionary.class]) { *error = issue(@"未收到本机服务的完整回复"); return nil; }
    if (![r[@"ok"] isEqual:@YES]) {
        *error = issue([r[@"error"] isKindOfClass:NSString.class] ? r[@"error"] : @"本机服务拒绝请求");
        return nil;
    }
    return r;
}
static BOOL validID(id key) {
    return [key isKindOfClass:NSString.class] && [[[[NSUUID alloc] initWithUUIDString:key] UUIDString] isEqual:key];
}

@implementation EPClient {
    dispatch_queue_t _queue;
    dispatch_source_t _timer;
    NSString *_message, *_failure, *_saved, *_session, *_epoch;
    NSDictionary *_last, *_status;
    NSMutableArray *_history;
    uint64_t _next, _boundary;
    NSUInteger _segment;
    BOOL _online, _enabled;
    double _interval;
}
+ (NSArray *)catalog:(NSError **)error {
    NSMutableArray *all = [NSMutableArray array];
    NSString *cursor = @"";
    do {
        NSDictionary *r = request(cursor.length ? @{@"op":@"list",@"after":cursor} : @{@"op":@"list"},error);
        if (!r) return nil;
        if (![r[@"records"] isKindOfClass:NSArray.class] || ![r[@"cursor"] isKindOfClass:NSString.class]) {
            *error = issue(@"服务记录列表无效"); return nil;
        }
        for (NSDictionary *item in r[@"records"]) {
            if (![item isKindOfClass:NSDictionary.class] || !validID(item[@"id"]) ||
                ![item[@"size"] isKindOfClass:NSNumber.class] || ![item[@"date"] isKindOfClass:NSNumber.class]) {
                *error = issue(@"服务记录格式错误"); return nil;
            }
            [all addObject:item];
        }
        if ([r[@"cursor"] length] && (!validID(r[@"cursor"]) || [r[@"cursor"] compare:cursor] != NSOrderedDescending)) {
            *error = issue(@"服务记录分页错误"); return nil;
        }
        cursor = r[@"cursor"];
    } while (cursor.length);
    return [all sortedArrayUsingDescriptors:@[[NSSortDescriptor sortDescriptorWithKey:@"date" ascending:NO]]];
}
+ (NSURL *)retrieve:(NSDictionary *)item error:(NSError **)error {
    NSString *key = item[@"id"];
    if (!validID(key)) { *error = issue(@"记录编号无效"); return nil; }
    NSFileManager *fm = NSFileManager.defaultManager;
    NSURL *dir = [fm URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask].firstObject;
    dir = [dir URLByAppendingPathComponent:@"Transfers" isDirectory:YES];
    if (![fm createDirectoryAtURL:dir withIntermediateDirectories:YES attributes:nil error:error] ||
        ![fm createDirectoryAtURL:EPDirectory() withIntermediateDirectories:YES attributes:nil error:error]) return nil;
    NSURL *part = [dir URLByAppendingPathComponent:key];
    int fd = open(part.fileSystemRepresentation,O_WRONLY|O_NOFOLLOW|O_CREAT|O_APPEND|O_CLOEXEC,0600);
    if (fd < 0) { *error = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:nil]; return nil; }
    off_t total = [item[@"size"] longLongValue], offset = lseek(fd,0,SEEK_END);
    if (offset < 0 || !total || offset > total) { close(fd); *error = issue(@"本机文件大小异常"); return nil; }
    while (offset < total) {
        NSError *failure = nil;
        @autoreleasepool {
            NSDictionary *r = request(@{@"op":@"read",@"id":key,@"offset":@(offset)},&failure);
            NSData *bytes = [r[@"data"] isKindOfClass:NSString.class] ?
                [[NSData alloc] initWithBase64EncodedString:r[@"data"] options:0] : nil;
            if (![r[@"id"] isEqual:key] || ![r[@"size"] isEqual:@(total)] || ![r[@"offset"] isEqual:@(offset)] ||
                !bytes.length || bytes.length > 128*1024 || bytes.length > (NSUInteger)(total-offset))
                failure = failure ?: issue(@"传输内容不一致");
            if (!failure) {
                for (NSUInteger pos = 0; pos < bytes.length;) {
                    ssize_t n = write(fd,(const char *)bytes.bytes+pos,bytes.length-pos);
                    if (n < 0 && errno == EINTR) continue;
                    if (n <= 0) { failure = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:nil]; break; }
                    pos += n;
                    offset += n;
                }
            }
        }
        if (failure) { close(fd); *error = failure; return nil; }
    }
    int syncError = fsync(fd);
    if (close(fd) || syncError) { *error = issue(@"记录同步失败"); return nil; }
    EPRecording *r = [[EPRecording alloc] initWithURL:part];
    if (r.failure || ![r.header[@"session"][@"id"] isEqual:key]) {
        *error = issue(r.failure ?: @"记录身份不匹配"); return nil;
    }
    NSString *stamp = [r.header[@"session"][@"started_utc"] stringByReplacingOccurrencesOfString:@":" withString:@"-"];
    NSString *name = [NSString stringWithFormat:@"Performance-%@-%@.elishperf",stamp,key];
    if (![name.lastPathComponent isEqual:name]) { *error = issue(@"日期格式异常"); return nil; }
    NSURL *dest = [EPDirectory() URLByAppendingPathComponent:name];
    if (![fm moveItemAtURL:part toURL:dest error:error]) return nil;
    return dest;
}
- (instancetype)init {
    if ((self = [super init])) {
        _queue = dispatch_queue_create("local.elish.performance.sampling", DISPATCH_QUEUE_SERIAL);
        _history = [NSMutableArray array];
        _interval = .5;
        _timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER,0,0,_queue);
        __weak EPClient *weak = self;
        dispatch_source_set_event_handler(_timer, ^{ @autoreleasepool { [weak poll]; } });
        dispatch_source_set_timer(_timer,DISPATCH_TIME_FOREVER,DISPATCH_TIME_FOREVER,0);
        dispatch_resume(_timer);
    }
    return self;
}
- (void)dealloc { dispatch_source_cancel(_timer); }
- (void)schedule {
    dispatch_source_set_timer(_timer, _enabled ? DISPATCH_TIME_NOW : DISPATCH_TIME_FOREVER,
                              _interval*NSEC_PER_SEC, 30*NSEC_PER_MSEC);
}
- (void)setInterval:(double)interval {
    dispatch_async(_queue, ^{
        self->_interval = MAX(.25,MIN(2,interval));
        [self schedule];
    });
}
- (void)setEnabled:(BOOL)enabled {
    dispatch_async(_queue, ^{
        if (self->_enabled == enabled) return;
        self->_enabled = enabled;
        [self schedule];
    });
}
- (void)record:(BOOL)record {
    dispatch_async(_queue, ^{
        NSError *error = nil;
        NSDictionary *r = request(record ? @{@"op":@"start"} : @{@"op":@"stop",@"id":self->_session ?: @""},&error);
        if (!r) {
            self->_failure = error.localizedDescription;
            [self publish];
            return;
        }
        [self apply:r];
        [self publish];
        [self poll];
    });
}
- (void)apply:(NSDictionary *)r {
    _status = r;
    _session = r[@"session"];
    _saved = r[@"closed"];
    _failure = [r[@"failure"] length] ? [NSString stringWithFormat:@"录制异常结束 · %@",r[@"failure"]] : nil;
}
- (void)publish {
    uint64_t now = EPUptime(), start = [_status[@"started_us"] unsignedLongLongValue];
    NSDictionary *state = @{@"recording":@(_session.length > 0),@"file":_session ?: @"",
       @"saved":_saved ?: @"",@"error":_failure ?: @"",@"message":_message ?: @"正在连接",
       @"online":@(_online),@"sample":_online && _last ? _last : @{},@"series":_history.copy,
       @"elapsed":@(start && now >= start ? (now-start)/1e6 : 0),
       @"count":_status[@"samples_written"] ?: @0,@"bytes":_status[@"bytes"] ?: @0,
       @"lost":_status[@"lost_total"] ?: @0,@"health":_status[@"health"] ?: @{}};
    dispatch_async(dispatch_get_main_queue(),^{ if (self.update) self.update(state); });
}
- (void)poll {
    if (!_enabled) return;
    NSError *error = nil;
    NSDictionary *r = request(@{@"op":@"sample",@"after":@(_next),@"epoch":_epoch ?: @""},&error);
    if (![r[@"protocol"] isEqual:@2] || !validID(r[@"epoch"]) ||
        ![r[@"samples"] isKindOfClass:NSArray.class] || ![r[@"next"] isKindOfClass:NSNumber.class] ||
        ![r[@"lost"] isKindOfClass:NSNumber.class] || ([r[@"recording"] boolValue] && !validID(r[@"session"]))) {
        _online = NO;
        _message = error.localizedDescription ?: @"本机协议不匹配";
        _failure = @"录制状态待确认，正在重新连接";
        [self publish];
        return;
    }
    uint64_t next = [r[@"next"] unsignedLongLongValue];
    BOOL reset = ![_epoch isEqual:r[@"epoch"]] || next < _next || [r[@"lost"] unsignedLongLongValue];
    uint64_t seq = reset ? 0 : _next;
    for (NSDictionary *s in r[@"samples"]) {
        if (!EPValidSample(s) || [s[@"seq"] unsignedLongLongValue] <= seq ||
            [s[@"seq"] unsignedLongLongValue] > next || [s[@"t_us"] unsignedLongLongValue] > EPUptime()) {
            _online = NO;
            _message = @"样本格式或时间顺序异常";
            [self publish];
            return;
        }
        seq = [s[@"seq"] unsignedLongLongValue];
    }
    [self apply:r];
    if (reset) { _last = nil; [_history removeAllObjects]; }
    for (NSDictionary *s in r[@"samples"]) {
        uint64_t t = [s[@"t_us"] unsignedLongLongValue];
        if (EPSplit(_last,s)) {
            _boundary = MAX([_last[@"t_us"] unsignedLongLongValue],t-MIN(t,[s[@"span_us"] unsignedLongLongValue]));
            _segment++;
        }
        [_history addObject:EPPoint(s,0,_boundary,_segment)];
        while (_history.count > 240 || [_history.firstObject[@"x"] doubleValue] < t/1e6-60)
            [_history removeObjectAtIndex:0];
        _last = s;
    }
    _next = next;
    _epoch = r[@"epoch"];
    _online = _last && EPUptime()-[_last[@"t_us"] unsignedLongLongValue] < 3000000;
    _message = !_online ? @"等待新样本" : ![r[@"health"][@"kernel"] boolValue] ? @"内核采集不可用" :
        ![r[@"health"][@"pid"] intValue] ? @"前台进程不可用" : @"本机服务已连接";
    [self publish];
}
@end
