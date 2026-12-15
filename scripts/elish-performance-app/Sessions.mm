#import "Monitor.h"
#if TARGET_OS_IOS
#import <IOKit/IOKitLib.h>
#endif
#import <dirent.h>
#import <errno.h>
#import <sys/stat.h>
#import <sys/statvfs.h>
#import <sys/utsname.h>
#import <fcntl.h>
#import <unistd.h>

namespace {
#if TARGET_OS_IOS
NSDictionary *bootMemory() {
    io_registry_entry_t chosen = IORegistryEntryFromPath(MACH_PORT_NULL,"IODeviceTree:/chosen");
    if (!chosen) return @{};
    NSMutableDictionary *properties = [NSMutableDictionary dictionary];
    for (NSString *key in @[@"dram-base",@"dram-size",@"darwinboot-memory-size",@"darwinboot-memory-outside",
                            @"darwinboot-memory-outside-kept",@"darwinboot-memory-excluded"]) {
        NSData *data = CFBridgingRelease(IORegistryEntryCreateCFProperty(chosen,(__bridge CFStringRef)key,
                                                                        kCFAllocatorDefault,0));
        if ([data isKindOfClass:NSData.class] && data.length) properties[key] = [data base64EncodedStringWithOptions:0];
    }
    IOObjectRelease(chosen);
    return properties;
}
#endif
NSDictionary *error(NSString *message) {
    return @{@"ok":@NO,@"error":message};
}
BOOL identifier(id value) {
    return [value isKindOfClass:NSString.class] && [value length] == 36 &&
        [[[[NSUUID alloc] initWithUUIDString:value] UUIDString] isEqual:value];
}
BOOL integer(id value) {
    return [value isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)value) != CFBooleanGetTypeID()
        && [value longLongValue] >= 0 && [value longLongValue] == [value doubleValue];
}
BOOL trusted(const struct stat &st) {
    return S_ISREG(st.st_mode) && st.st_uid == geteuid() && st.st_nlink == 1 && !(st.st_mode & 0077);
}
BOOL space(int fd) {
    struct statvfs v = {};
    return fstatvfs(fd,&v) == 0 && uint64_t(v.f_bavail)*v.f_frsize > 128ull*1024*1024;
}
}

@implementation EPSessions {
    NSURL *_dir;
    int _fd;
    EPRecorder *_writer;
    EPCollector *_collector;
#if TARGET_OS_IOS
    EPOverlay *_overlay;
    dispatch_block_t _rankingWork;
    NSDictionary *_ranking;
    uint64_t _rankingRequested;
#endif
    NSString *_session, *_closed, *_error, *_epoch;
    NSMutableArray<NSData *> *_ring;
    uint64_t _next, _lastPoll, _lastTick, _ringBytes, _spaceCheck, _stopTime;
}
- (instancetype)initAt:(NSURL *)directory {
    if (!(self = [super init])) return nil;
    _fd = -1;
    if (mkdir(directory.fileSystemRepresentation,0700) && errno != EEXIST) return nil;
    _fd = open(directory.fileSystemRepresentation,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
    struct stat st = {};
    if (_fd < 0 || fstat(_fd,&st)) return nil;
    if (!S_ISDIR(st.st_mode) || st.st_uid != geteuid() || (st.st_mode & 0777) != 0700) {
        dprintf(STDERR_FILENO,"stage=storage uid=%u mode=%o\n",st.st_uid,unsigned(st.st_mode));
        errno = EPERM;
        return nil;
    }
    _dir = directory;
#if TARGET_OS_IOS
    _overlay = [EPOverlay new];
#endif
    _ring = [NSMutableArray array];
    _epoch = NSUUID.UUID.UUIDString;
    return self;
}
- (void)dealloc { if (_fd >= 0) close(_fd); }
- (void)closeRecording:(NSString *)reason {
    if (!_writer) return;
    if (reason && !_writer.failure) [_writer mark:reason lost:0 next:_next];
    [_writer finish];
    _error = _writer.failure ?: reason;
    _closed = _session;
    _session = nil;
    _writer = nil;
    _stopTime = 0;
}
- (void)shutdown {
#if TARGET_OS_IOS
    [_overlay close];
    [self cancelRanking];
#endif
    [self closeRecording:@"daemon_shutdown"];
}
#if TARGET_OS_IOS
- (void)cancelRanking {
    if (_rankingWork) dispatch_block_cancel(_rankingWork);
    _rankingWork = nil;
    _ranking = nil;
    _rankingRequested = 0;
}
- (void)collectRanking:(NSMutableDictionary *)sample {
    uint64_t now = [sample[@"t_us"] unsignedLongLongValue];
    uint64_t taken = [_ranking[@"t_us"] unsignedLongLongValue];
    if (taken > now || now-taken > 2000000) _ranking = nil;
    if (_writer && taken >= _writer.started && [_ranking[@"rows"] count]) sample[@"cpu_ranking"] = _ranking;
    if (_rankingWork || (_rankingRequested && now-_rankingRequested < 950000)) return;
    _rankingRequested = now;
    __weak EPSessions *weak = self;
    _rankingWork = EPRequestRanking(^(NSDictionary *ranking) {
        EPSessions *owner = weak;
        if (!owner || owner->_rankingRequested != now) return;
        owner->_rankingWork = nil;
        owner->_ranking = ranking;
    });
}
#endif
- (void)tick {
    uint64_t now = EPUptime();
    if (_stopTime && now >= _stopTime) [self closeRecording:nil];
    BOOL active = _writer != nil;
#if TARGET_OS_IOS
    BOOL rank = active || _overlay.wantsRanking;
    if (!rank && _rankingRequested) [self cancelRanking];
    active = active || _overlay.enabled;
#endif
    if (!active && (!_lastPoll || now-_lastPoll > 60000000)) {
        _collector = nil;
        [_ring removeAllObjects];
        _ringBytes = _lastTick = 0;
        return;
    }
    if (_writer && now-_spaceCheck >= 1000000) {
        _spaceCheck = now;
        if (!space(_fd)) { [self closeRecording:@"disk_reserve"]; return; }
    }
    if (!_collector) _collector = [EPCollector new];
    NSMutableDictionary *sample = [[_collector sample] mutableCopy];
    if (_lastTick && now-_lastTick > 500000) {
        sample[@"frame_break"] = @1;
        sample[@"gap_us"] = @(now-_lastTick);
        [_writer mark:@"sampling_gap" lost:0 next:_next];
    }
    _lastTick = now;
    sample[@"seq"] = @(++_next);
#if TARGET_OS_IOS
    if (rank) [self collectRanking:sample];
#endif
    if (!EPValidSample(sample)) { [self closeRecording:@"invalid_sample"]; return; }
    [_writer append:sample];
    if (_writer.failure) [self closeRecording:nil];
#if TARGET_OS_IOS
    if (_stopTime && _overlay.enabled) {
        NSMutableDictionary *display = [sample mutableCopy];
        display[@"stop_us"] = @(_stopTime);
        [_overlay update:display recordingSince:_writer.started ranking:_ranking];
    } else [_overlay update:sample recordingSince:_writer.started ranking:_ranking];
#endif
    NSData *data = [NSJSONSerialization dataWithJSONObject:sample options:0 error:NULL];
    if (!data || data.length > 256*1024) {
        [_ring removeAllObjects];
        _ringBytes = 0;
        return;
    }
    [_ring addObject:data];
    _ringBytes += data.length;
    while (_ring.count > 240 || _ringBytes > 4*1024*1024) {
        _ringBytes -= _ring.firstObject.length;
        [_ring removeObjectAtIndex:0];
    }
}
- (NSMutableDictionary *)status {
    NSMutableDictionary *status = [@{@"ok":@YES,@"protocol":@2,@"epoch":_epoch,@"recording":@(_writer != nil),
              @"session":_session ?: @"",@"closed":_closed ?: @"",@"failure":_error ?: @"",
              @"started_us":@(_writer.started),@"stop_us":@(_stopTime),@"samples_written":@(_writer.count),
              @"bytes":@(_writer.bytes),@"lost_total":@(_writer.lost),@"next":@(_next),
              @"health":_collector ? [_collector health] : @{}} mutableCopy];
#if TARGET_OS_IOS
    status[@"hud"] = [_overlay status];
#endif
    return status;
}
- (NSDictionary *)catalog:(NSString *)after {
    if (after && !identifier(after)) return error(@"无效的列表位置");
    int fd = openat(_fd,".",O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    if (fd < 0) return error(@"无法访问录制目录");
    DIR *dir = fdopendir(fd);
    if (!dir) { close(fd); return error(@"无法列出录制目录"); }
    NSMutableArray *keys = [NSMutableArray array];
    NSMutableDictionary *values = [NSMutableDictionary dictionary];
    int failure = 0;
    for (;;) @autoreleasepool {
        errno = 0;
        dirent *entry = readdir(dir);
        if (!entry) { failure = errno; break; }
        NSString *file = [NSString stringWithUTF8String:entry->d_name];
        if (![file.pathExtension isEqual:EPRecordFileExtension]) continue;
        NSString *key = file.stringByDeletingPathExtension;
        if (!identifier(key) || [key isEqual:_session] || (after && [key compare:after] != NSOrderedDescending)) continue;
        struct stat st = {};
        if (fstatat(_fd,entry->d_name,&st,AT_SYMLINK_NOFOLLOW) || !trusted(st) || !st.st_size) continue;
        NSUInteger pos = [keys indexOfObject:key inSortedRange:NSMakeRange(0,keys.count) options:NSBinarySearchingInsertionIndex
                              usingComparator:^NSComparisonResult(NSString *a,NSString *b){return [a compare:b];}];
        if (pos >= 65) continue;
        [keys insertObject:key atIndex:pos];
        values[key] = @{@"id":key,@"size":@(st.st_size),@"date":@(st.st_mtimespec.tv_sec)};
        if (keys.count > 65) { [values removeObjectForKey:keys.lastObject]; [keys removeLastObject]; }
    }
    closedir(dir);
    if (failure) return error(@"无法读取目录");
    BOOL more = keys.count > 64;
    if (more) [keys removeLastObject];
    return @{@"ok":@YES,@"records":[values objectsForKeys:keys notFoundMarker:NSNull.null],
             @"cursor":more ? keys.lastObject : @""};
}
- (NSDictionary *)read:(NSString *)key offset:(NSNumber *)number {
    if (!identifier(key) || !integer(number) || [key isEqual:_session]) return error(@"无效或尚未结束的记录");
    NSString *file = [key stringByAppendingPathExtension:EPRecordFileExtension];
    int fd = openat(_fd,file.fileSystemRepresentation,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    if (fd < 0) return error(@"无法打开记录");
    struct stat st = {};
    off_t offset = number.longLongValue;
    if (fstat(fd,&st) || !trusted(st) || offset >= st.st_size) { close(fd); return error(@"记录身份或偏移错误"); }
    NSMutableData *data = [NSMutableData dataWithLength:128*1024];
    ssize_t n = pread(fd,data.mutableBytes,data.length,offset);
    close(fd);
    if (n <= 0) return error(@"读取记录失败");
    data.length = n;
    return @{@"ok":@YES,@"id":key,@"offset":number,@"size":@(st.st_size),@"data":[data base64EncodedStringWithOptions:0]};
}
- (NSDictionary *)request:(NSDictionary *)r {
    id op = r[@"op"];
#if TARGET_OS_IOS
    if ([op isEqual:@"configure-hud"]) {
        if (![r[@"options"] isKindOfClass:NSDictionary.class] || ![_overlay configure:r[@"options"]])
            return error(@"无法保存悬浮窗设置");
        return [self status];
    }
    if ([op isEqual:@"hud"]) {
        id enabled = r[@"enabled"];
        if (![enabled isKindOfClass:NSNumber.class] || CFGetTypeID((__bridge CFTypeRef)enabled) != CFBooleanGetTypeID())
            return error(@"无效的悬浮窗开关");
        if ([enabled boolValue]) [_overlay open];
        else [_overlay close];
        return [self status];
    }
#endif
    if ([op isEqual:@"status"]) return [self status];
    if ([op isEqual:@"list"]) return [self catalog:r[@"after"]];
    if ([op isEqual:@"read"]) return [self read:r[@"id"] offset:r[@"offset"]];
    if ([op isEqual:@"stop"]) {
        if (!identifier(r[@"id"])) return error(@"无效录制编号");
        if (!_writer && [r[@"id"] isEqual:_closed]) return [self status];
        if (![r[@"id"] isEqual:_session]) return error(@"当前录制编号已变化");
        [self closeRecording:nil];
        return [self status];
    }
    if ([op isEqual:@"start"]) {
        if (_writer) return [self status];
        NSNumber *minutes = r[@"minutes"] ?: @0;
        if (!integer(minutes) || ![@[@0,@1,@5,@10,@15,@30] containsObject:minutes]) return error(@"无效的录制时长");
        if (!space(_fd)) return error(@"可用空间不足，需保留 128 MiB");
        struct utsname u = {};
        if (uname(&u)) return error(@"无法读取设备信息");
        NSMutableDictionary *device = [@{@"machine":@(u.machine),@"system_name":@(u.sysname),
            @"system_version":NSProcessInfo.processInfo.operatingSystemVersionString,@"kernel":@(u.release),
            @"collector":@"elish-performanced",@"period_us":@250000,@"abi":@1} mutableCopy];
#if TARGET_OS_IOS
        device[@"boot_memory_base64"] = bootMemory();
#endif
        _error = nil;
        _writer = [[EPRecorder alloc] initAt:_dir device:device];
        _session = _writer.url.lastPathComponent.stringByDeletingPathExtension;
        if (_writer.failure) { [self closeRecording:nil]; return error(_error); }
        if (minutes.unsignedIntegerValue) _stopTime = _writer.started + minutes.unsignedLongLongValue*60000000;
        _collector = nil;
        _lastTick = 0;
        _spaceCheck = EPUptime();
        [self tick];
        return [self status];
    }
    if (![op isEqual:@"sample"] || !integer(r[@"after"])) return error(@"无效请求");
    uint64_t after = [r[@"after"] unsignedLongLongValue];
    _lastPoll = EPUptime();
    if (!_lastTick) [self tick];
    NSMutableDictionary *reply = [self status];
    if (after > _next || (r[@"epoch"] && ![r[@"epoch"] isEqual:_epoch])) after = 0;
    NSUInteger count = 0, size = 0;
    for (NSData *data in _ring.reverseObjectEnumerator) {
        if ((after && count >= _next-after) || (!after && count >= 4) || size+data.length > 384*1024) break;
        count++;
        size += data.length;
    }
    NSMutableArray *rows = [NSMutableArray arrayWithCapacity:count];
    for (NSUInteger i=_ring.count-count;i<_ring.count;i++) {
        id row = [NSJSONSerialization JSONObjectWithData:_ring[i] options:0 error:NULL];
        if (!row) return error(@"实时样本读取失败");
        [rows addObject:row];
    }
    reply[@"lost"] = @(after ? _next-after-count : 0);
    reply[@"samples"] = rows;
    return reply;
}
@end
