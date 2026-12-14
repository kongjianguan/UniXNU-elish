#import "EP.h"
#import "EPTransport.h"
#import <fcntl.h>
#import <unistd.h>

NSURL *EPDirectory(void) {
    NSURL *docs = [NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
    return [docs URLByAppendingPathComponent:@"Recordings" isDirectory:YES];
}

static NSError *issue(NSString *text) {
    return [NSError errorWithDomain:@"EPClient" code:1 userInfo:@{NSLocalizedDescriptionKey:text}];
}

static NSDictionary *request(NSDictionary *body, NSError **error) {
    NSDictionary *r = EPExchange(body);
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
    NSArray *_processes, *_leaders;
    NSArray *_batch;
    NSString *_processError;
    uint64_t _lastProcesses;
    NSMutableArray *_history, *_coreHistory;
    uint64_t _next, _boundary;
    NSUInteger _segment;
    BOOL _online, _enabled, _processesVisible;
    NSString *_overlayError;
    double _interval;
}
+ (NSDictionary *)processDetail:(NSDictionary *)row error:(NSError **)error {
    return request(@{@"op":@"process-detail",@"pid":row[@"pid"],@"id":row[@"id"]},error);
}
- (void)pollProcesses {
    uint64_t now = EPUptime();
    if (_lastProcesses && now-_lastProcesses < 950000) return;
    _lastProcesses = now;
    NSError *error = nil;
    NSArray *rows = request(@{@"op":@"processes"},&error)[@"rows"];
    _processes = [rows isKindOfClass:NSArray.class] ? rows : @[];
    _processError = _processes.count ? nil : error.localizedDescription ?: @"进程统计不可用";
    _leaders = [_processes sortedArrayUsingDescriptors:@[[NSSortDescriptor sortDescriptorWithKey:@"pct" ascending:NO],
        [NSSortDescriptor sortDescriptorWithKey:@"pid" ascending:YES]]];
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
        _coreHistory = [NSMutableArray array];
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
        self->_lastProcesses = 0;
        [self schedule];
    });
}
- (void)setProcessesVisible:(BOOL)visible {
    dispatch_async(_queue, ^{
        if (self->_processesVisible == visible) return;
        self->_processesVisible = visible;
        self->_lastProcesses = 0;
        if (visible && self->_enabled) [self schedule];
    });
}
- (void)record:(BOOL)record minutes:(NSInteger)minutes {
    dispatch_async(_queue, ^{
        NSError *error = nil;
        NSDictionary *r = request(record ? @{@"op":@"start",@"minutes":@(minutes)} : @{@"op":@"stop",@"id":self->_session ?: @""},&error);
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
- (void)setOverlayEnabled:(BOOL)enabled {
    [self sendHUD:@{@"op":@"hud",@"enabled":@(enabled)}];
}
- (void)configureHUD:(NSDictionary *)options {
    [self sendHUD:@{@"op":@"configure-hud",@"options":options.copy}];
}
- (void)sendHUD:(NSDictionary *)body {
    dispatch_async(_queue, ^{
        NSError *error = nil;
        NSDictionary *reply = request(body,&error);
        if (reply) [self apply:reply];
        else self->_overlayError = error.localizedDescription;
        [self publish];
    });
}
- (void)apply:(NSDictionary *)r {
    _status = r;
    _overlayError = nil;
    _session = r[@"session"];
    _saved = r[@"closed"];
    _failure = [r[@"failure"] length] ? [NSString stringWithFormat:@"录制异常结束 · %@",r[@"failure"]] : nil;
}
- (void)publish {
    uint64_t now = EPUptime(), start = [_status[@"started_us"] unsignedLongLongValue];
    NSDictionary *state = @{@"recording":@(_session.length > 0),@"file":_session ?: @"",
       @"saved":_saved ?: @"",@"error":_failure ?: @"",@"message":_message ?: @"正在连接",
       @"online":@(_online),@"sample":_online && _last ? _last : @{},@"series":_history.copy,
       @"coreHistory":_online ? _coreHistory.copy : @[],
       @"processes":_online ? _processes ?: @[] : @[],@"leaders":_online ? _leaders ?: @[] : @[],
       @"processError":_online ? _processError ?: @"" : _message ?: @"正在连接",
       @"hud":_status[@"hud"] ?: @{},@"hud_error":_overlayError ?: @"",
       @"batch":_batch ?: @[],@"stop_us":_status[@"stop_us"] ?: @0,
       @"elapsed":@(start && now >= start ? (now-start)/1e6 : 0),
       @"count":_status[@"samples_written"] ?: @0,@"bytes":_status[@"bytes"] ?: @0,
       @"lost":_status[@"lost_total"] ?: @0,@"health":_status[@"health"] ?: @{}};
    _batch = nil;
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
    _batch = r[@"samples"];
    if (reset) { _last = nil; [_history removeAllObjects]; [_coreHistory removeAllObjects]; }
    for (NSDictionary *s in r[@"samples"]) {
        uint64_t t = [s[@"t_us"] unsignedLongLongValue];
        if (EPSplit(_last,s)) {
            _boundary = MAX([_last[@"t_us"] unsignedLongLongValue],t-MIN(t,[s[@"span_us"] unsignedLongLongValue]));
            _segment++;
        }
        [_history addObject:EPPoint(s,_last,0,_boundary,_segment,nil)];
        if ([s[@"seq"] unsignedLongLongValue] != [_last[@"seq"] unsignedLongLongValue] + 1 ||
            [s[@"span_us"] unsignedLongLongValue] >= 1000000) [_coreHistory removeAllObjects];
        [_coreHistory addObject:s[@"cores"] ?: @[]];
        if (_coreHistory.count > 5) [_coreHistory removeObjectAtIndex:0];
        while (_history.count > 240 || [_history.firstObject[@"x"] doubleValue] < t/1e6-60)
            [_history removeObjectAtIndex:0];
        _last = s;
    }
    _next = next;
    _epoch = r[@"epoch"];
    _online = _last && EPUptime()-[_last[@"t_us"] unsignedLongLongValue] < 3000000;
    if (_online && _processesVisible) [self pollProcesses];
    _message = !_online ? @"等待新样本" : ![r[@"health"][@"kernel"] boolValue] ? @"内核采集不可用" :
        ![r[@"health"][@"pid"] intValue] ? @"前台进程不可用" :
        ![r[@"health"][@"thread_info_count"] unsignedIntegerValue] ? @"线程详情不可用" : @"本机服务已连接";
    [self publish];
}
@end
