#import "EPStore.h"
#import <CommonCrypto/CommonDigest.h>
#import <fcntl.h>
#import <unistd.h>
#import <time.h>
#import <math.h>

NSString *const EPRecordFileExtension = @"elishperf";
NSString *const EPRule = @"以屏幕当前刷新周期为基准，帧间隔超过 1.5 倍周期计为慢帧。错过刷新数为四舍五入后的周期数减 1。切换前台、录制断点分段。无持续刷新证据时不推算慢帧。";
static NSString *const format = @"elish.performance.recording";
static const NSUInteger pageSize = 1200;
static const NSUInteger lineLimit = 2 * 1024 * 1024;

uint64_t EPUptime(void) { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1000; }

static NSString *utc(void) {
    NSISO8601DateFormatter *f = [NSISO8601DateFormatter new];
    f.formatOptions = NSISO8601DateFormatWithInternetDateTime | NSISO8601DateFormatWithFractionalSeconds;
    return [f stringFromDate:NSDate.date];
}

static NSString *digest(CC_SHA256_CTX context) {
    unsigned char bytes[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(bytes, &context);
    NSMutableString *s = [NSMutableString string];
    for (size_t i = 0; i < sizeof(bytes); i++) [s appendFormat:@"%02x", bytes[i]];
    return s;
}

static BOOL numeric(id n) {
    return [n isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)n) != CFBooleanGetTypeID()
        && isfinite([n doubleValue]);
}

static BOOL integer(id n) {
    return numeric(n) && [n doubleValue] >= 0 && [n doubleValue] < 9.23e18 &&
           [n doubleValue] == floor([n doubleValue]);
}

BOOL EPValidSample(id row) {
    if (![row isKindOfClass:NSDictionary.class] || !integer(row[@"seq"]) || !integer(row[@"t_us"])) return NO;
    for (NSString *key in @[@"bundle",@"process",@"fps_source",@"foreground_source",@"pid_source"])
        if (row[key] && ![row[key] isKindOfClass:NSString.class]) return NO;
    for (NSString *key in @[@"span_us",@"pid",@"hz",@"fps",@"jank",@"missed",@"cpu_pct",@"app_cpu_pct",
                            @"orientation",@"task_errno",@"thread_list_errno",@"thread_errno",@"threads_truncated",@"thread_info_count",
                            @"cycles",@"instructions",@"gpu_pct",@"gpu_mhz",@"gpu_us",@"queue_us",@"draws",
                            @"temp_c",@"battery_pct",@"power_mw",@"rss_mb",@"collector_cpu_pct",@"collector_peak_bytes",@"collector_us"])
        if (row[key] && !numeric(row[key])) return NO;
    for (NSString *key in @[@"frames",@"cores",@"threads"])
        if (row[key] && ![row[key] isKindOfClass:NSArray.class]) return NO;
    for (id pair in row[@"frames"])
        if (![pair isKindOfClass:NSArray.class] || [pair count] != 2 || !integer(pair[0]) || !integer(pair[1])) return NO;
    for (NSString *key in @[@"cores",@"threads"]) {
        for (id entry in row[key]) {
            if (![entry isKindOfClass:NSDictionary.class]) return NO;
            for (NSString *field in @[@"id",@"pct",@"mhz",@"cycles",@"tid",@"cpu_us"])
                if (entry[field] && !numeric(entry[field])) return NO;
            for (NSString *field in @[@"name",@"state"])
                if (entry[field] && ![entry[field] isKindOfClass:NSString.class] && !numeric(entry[field])) return NO;
        }
    }
    return YES;
}

NSString *EPSource(NSDictionary *s) {
    return @{@"app":@"应用完成", @"screen":@"屏幕呈现", @"compositor":@"合成完成"}[s[@"fps_source"] ?: @""] ?: @"来源不可用";
}

BOOL EPSplit(NSDictionary *p, NSDictionary *s) {
    if (!p || [s[@"frame_break"] isEqual:@1] || [s[@"seq"] unsignedLongLongValue] != [p[@"seq"] unsignedLongLongValue]+1) return YES;
    for (NSString *key in @[@"pid",@"bundle",@"process",@"fps_source",@"hz"])
        if ((s[key] || p[key]) && ![s[key] isEqual:p[key]]) return YES;
    double dt = [s[@"t_us"] doubleValue] - [p[@"t_us"] doubleValue];
    return dt <= 0 || dt > MAX(1000000, 2 * [s[@"span_us"] doubleValue]);
}

NSDictionary *EPPoint(NSDictionary *s, uint64_t start, uint64_t boundary, NSUInteger segment) {
    uint64_t t = [s[@"t_us"] unsignedLongLongValue];
    NSMutableDictionary *p = [@{@"x":@((t-start)/1e6), @"segment":@(segment), @"source":EPSource(s),
                                @"target":s[@"process"] ?: s[@"bundle"] ?: @"前台不可用", @"seq":s[@"seq"]} mutableCopy];
    for (NSString *k in @[@"hz",@"fps",@"cpu_pct",@"app_cpu_pct",@"cycles",@"gpu_pct",@"gpu_mhz",@"temp_c",@"power_mw",@"rss_mb"])
        if (s[k]) p[k] = s[k];
    for (NSDictionary *core in s[@"cores"]) {
        if (core[@"mhz"] && (!p[@"core_mhz"] || [core[@"mhz"] doubleValue] > [p[@"core_mhz"] doubleValue]))
            p[@"core_mhz"] = core[@"mhz"];
    }
    for (NSDictionary *thread in s[@"threads"]) {
        if (thread[@"pct"] && (!p[@"thread_pct"] || [thread[@"pct"] doubleValue] > [p[@"thread_pct"] doubleValue]))
            p[@"thread_pct"] = thread[@"pct"];
    }
    double hz = [s[@"hz"] doubleValue];
    NSArray *frames = s[@"frames"];
    BOOL idle = (frames && !frames.count && !s[@"fps"]) ||
                (s[@"fps"] && [s[@"fps"] doubleValue] <= 0 && frames.count < 2);
    if (idle) {
        [p removeObjectForKey:@"fps"];
        p[@"idle"] = @YES;
    }
    double peak = 0;
    NSMutableArray *slow = [NSMutableArray array];
    BOOL evidence = !idle && (frames.count >= 2 || [s[@"fps"] doubleValue] > 0 || [s[@"jank"] doubleValue] > 0);
    NSUInteger eligible = 0;
    for (NSArray *pair in frames) {
        uint64_t end = [pair[0] unsignedLongLongValue], dt = [pair[1] unsignedLongLongValue];
        if (!dt || end < dt || end-dt < boundary || end > t) continue;
        peak = MAX(peak, (double)dt);
        if (!evidence || hz <= 0 || hz > 10000) continue;
        eligible++;
        double cycles = dt * hz / 1e6;
        if (cycles > 1.5) [slow addObject:@{@"x":@((end-start)/1e6), @"dt":@(dt), @"missed":@(llround(cycles)-1)}];
    }
    if (peak) p[@"frame_ms"] = @(peak/1000.);
    if (eligible) {
        p[@"slow"] = slow;
        uint64_t missed = 0;
        for (NSDictionary *event in slow) missed += [event[@"missed"] unsignedLongLongValue];
        p[@"missed"] = @(missed);
        p[@"jank"] = @(slow.count);
    }
    if (!frames.count && s[@"jank"] && !idle && t > boundary && t-boundary >= [s[@"span_us"] unsignedLongLongValue])
    {
        p[@"reported"] = p[@"jank"] = s[@"jank"];
        if (s[@"missed"]) p[@"missed"] = s[@"missed"];
    }
    return p;
}

@implementation EPRecorder {
    int _fd;
    CC_SHA256_CTX _sha;
    uint64_t _checkpoint;
}
- (void)fail:(NSString *)reason {
    _failure = reason;
    if (_fd >= 0) close(_fd);
    _fd = -1;
}
- (BOOL)write:(NSDictionary *)row sync:(BOOL)sync {
    if (_fd < 0) return NO;
    NSError *error = nil;
    NSMutableData *line = [[NSJSONSerialization dataWithJSONObject:row options:0 error:&error] mutableCopy];
    if (!line || line.length >= lineLimit) {
        [self fail:error.localizedDescription ?: @"样本超过文件格式上限"];
        return NO;
    }
    [line appendBytes:"\n" length:1];
    for (size_t offset = 0; offset < line.length;) {
        ssize_t n = write(_fd, (const uint8_t *)line.bytes + offset, line.length-offset);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) {
            [self fail:[NSString stringWithFormat:@"记录写入失败 · %s",strerror(errno)]];
            return NO;
        }
        offset += n;
    }
    if (sync && fsync(_fd)) {
        [self fail:[NSString stringWithFormat:@"记录同步失败 · %s",strerror(errno)]];
        return NO;
    }
    CC_SHA256_Update(&_sha, line.bytes, (CC_LONG)line.length);
    _bytes += line.length;
    return YES;
}
- (instancetype)initAt:(NSURL *)directory device:(NSDictionary *)device {
    if (!(self = [super init])) return nil;
    _fd = -1;
    NSError *error = nil;
    if (![NSFileManager.defaultManager createDirectoryAtURL:directory withIntermediateDirectories:YES attributes:nil error:&error]) {
        [self fail:error.localizedDescription];
        return self;
    }
    _started = _checkpoint = EPUptime();
    NSString *stamp = utc();
    NSString *name = [NSUUID.UUID.UUIDString stringByAppendingPathExtension:EPRecordFileExtension];
    _url = [directory URLByAppendingPathComponent:name];
    _fd = open(_url.fileSystemRepresentation, O_CREAT|O_EXCL|O_WRONLY|O_APPEND|O_CLOEXEC|O_NOFOLLOW, 0600);
    if (_fd < 0) {
        [self fail:[NSString stringWithFormat:@"无法创建记录 · %s",strerror(errno)]];
        return self;
    }
    CC_SHA256_Init(&_sha);
    [self write:@{@"record":@"header",@"format":format,@"format_version":@1,@"device":device,
                  @"session":@{@"id":name.stringByDeletingPathExtension,@"started_utc":stamp,@"started_us":@(_started)},
                  @"timebase":@{@"name":@"CLOCK_UPTIME_RAW",@"unit":@"microseconds"},@"jank_rule":EPRule} sync:YES];
    return self;
}
- (void)append:(NSDictionary *)sample {
    if ([sample[@"t_us"] unsignedLongLongValue] < _started) return;
    if (![self write:@{@"record":@"sample",@"sample":sample} sync:NO]) return;
    _count++;
    uint64_t now = EPUptime();
    if (now-_checkpoint >= 1000000) {
        [self write:@{@"record":@"checkpoint",@"samples":@(_count),@"bytes":@(_bytes),@"t_us":@(now)} sync:YES];
        _checkpoint = now;
    }
}
- (void)mark:(NSString *)reason lost:(uint64_t)lost next:(uint64_t)next {
    _lost += lost;
    [self write:@{@"record":@"break",@"reason":reason,@"lost":@(lost),@"next":@(next),@"t_us":@(EPUptime())} sync:YES];
}
- (void)finish {
    if (_fd < 0) return;
    uint64_t end = EPUptime();
    if (![self write:@{@"record":@"footer",@"ended_utc":utc(),@"ended_us":@(end),@"duration_us":@(end-_started),
                       @"samples":@(_count),@"lost_total":@(_lost),@"bytes":@(_bytes),@"sha256":digest(_sha)} sync:YES]) return;
    if (close(_fd)) _failure = @"文件关闭失败";
    _fd = -1;
}
- (void)dealloc { if (_fd >= 0) close(_fd); }
@end

static NSDictionary *readRow(FILE *file, char *line, size_t *length) {
    *length = 0;
    off_t offset = ftello(file);
    if (!fgets(line, (int)lineLimit+1, file)) return nil;
    *length = (size_t)(ftello(file)-offset);
    if (!*length || line[*length-1] != '\n') return nil;
    NSData *data = [NSData dataWithBytesNoCopy:line length:*length freeWhenDone:NO];
    id row = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
    return [row isKindOfClass:NSDictionary.class] ? row : nil;
}

@implementation EPRecording {
    NSArray *_index;
    uint64_t _start;
}
- (instancetype)initWithURL:(NSURL *)url {
    if (!(self = [super init])) return nil;
    _url = url;
    [self scan:0 indexing:YES];
    return self;
}
- (EPRecording *)readPage:(NSUInteger)page {
    EPRecording *r = [EPRecording new];
    r->_url = _url;
    r->_start = _start;
    r->_header = _header;
    r->_footer = _footer;
    r->_index = _index;
    r->_pages = _pages;
    r->_summary = _summary;
    [r scan:page indexing:NO];
    return r;
}
- (NSDictionary *)sampleAt:(NSDictionary *)point {
    FILE *file = fopen(_url.fileSystemRepresentation,"rb");
    if (!file) return nil;
    char *line = malloc(lineLimit+1);
    size_t n;
    NSDictionary *s = line && !fseeko(file,[point[@"offset"] longLongValue],SEEK_SET) ? readRow(file,line,&n)[@"sample"] : nil;
    free(line);
    fclose(file);
    return EPValidSample(s) && [s[@"seq"] isEqual:point[@"seq"]] ? s : nil;
}
- (void)scan:(NSUInteger)page indexing:(BOOL)indexing {
    _page = page;
    FILE *file = fopen(_url.fileSystemRepresentation, "rb");
    if (!file) { _failure = @"无法打开记录"; return; }
    char *line = malloc(lineLimit+1);
    if (!line) { fclose(file); _failure = @"可用内存不足"; return; }
    CC_SHA256_CTX sha;
    CC_SHA256_Init(&sha);
    NSMutableArray *index = [NSMutableArray array], *points = [NSMutableArray array], *events = [NSMutableArray array];
    NSUInteger segment = 0, count = 0, slow = 0, measured = 0;
    uint64_t last = 0, boundary = 0, lost = 0;
    NSUInteger gaps = 0;
    NSString *endReason = @"";
    NSDictionary *prev = nil;
    NSMutableDictionary *totals = [NSMutableDictionary dictionary], *counts = [NSMutableDictionary dictionary];
    if (!indexing) {
        NSDictionary *entry = _index[page];
        if (fseeko(file,[entry[@"offset"] longLongValue],SEEK_SET)) _failure = @"记录定位失败";
        segment = [entry[@"segment"] unsignedIntegerValue];
        boundary = [entry[@"boundary"] unsignedLongLongValue];
    }
    NSUInteger requested = indexing ? 0 : MIN(pageSize, [_summary[@"samples"] unsignedIntegerValue]-page*pageSize);
    while (!_failure && (indexing || points.count < requested)) @autoreleasepool {
        off_t offset = ftello(file);
        size_t n;
        NSDictionary *row = readRow(file,line,&n);
        if (!row) {
            if (!feof(file) || (n && line[n-1]=='\n') || ferror(file) || !_header || (_footer && n && indexing) ||
                (!indexing && points.count != requested))
                _failure = @"记录损坏或读取中断";
            break;
        }
        id kind = row[@"record"];
        if (indexing && _footer) { _failure = @"结束行之后存在额外数据"; break; }
        if ([kind isEqual:@"footer"] && indexing) {
            if (!_header || ![row[@"sha256"] isEqual:digest(sha)] || ![row[@"samples"] isEqual:@(count)] ||
                ![row[@"bytes"] isEqual:@(offset)] || ![row[@"lost_total"] isEqual:@(lost)] ||
                !integer(row[@"ended_us"]) || [row[@"ended_us"] unsignedLongLongValue] < MAX(last,_start) ||
                ![row[@"duration_us"] isEqual:@([row[@"ended_us"] unsignedLongLongValue]-_start)] ||
                ![row[@"ended_utc"] isKindOfClass:NSString.class]) _failure = @"文件校验失败";
            else _footer = row;
            continue;
        }
        if (indexing) CC_SHA256_Update(&sha,line,(CC_LONG)n);
        if (!_header) {
            if (![kind isEqual:@"header"] || ![row[@"format"] isEqual:format] || ![row[@"format_version"] isEqual:@1] ||
                ![row[@"device"] isKindOfClass:NSDictionary.class] || ![row[@"session"] isKindOfClass:NSDictionary.class] ||
                !integer(row[@"session"][@"started_us"]) || ![row[@"session"][@"started_utc"] isKindOfClass:NSString.class] ||
                ![row[@"timebase"] isKindOfClass:NSDictionary.class] ||
                ![row[@"timebase"][@"name"] isEqual:@"CLOCK_UPTIME_RAW"] || ![row[@"timebase"][@"unit"] isEqual:@"microseconds"]) {
                _failure = @"格式、版本或时基无法识别"; break;
            }
            _header = row;
            _start = [row[@"session"][@"started_us"] unsignedLongLongValue];
            continue;
        }
        if ([kind isEqual:@"checkpoint"]) {
            if (indexing && (![row[@"samples"] isEqual:@(count)] || ![row[@"bytes"] isEqual:@(offset)])) _failure = @"检查点不一致";
            continue;
        }
        if ([kind isEqual:@"break"]) {
            if (!integer(row[@"lost"])) { _failure = @"断点数据损坏"; break; }
            if (![row[@"reason"] isKindOfClass:NSString.class]) { _failure = @"断点原因无效"; break; }
            if ([row[@"reason"] isEqual:@"sampling_gap"]) gaps++;
            else endReason = row[@"reason"];
            prev = nil;
            lost += [row[@"lost"] unsignedLongLongValue];
            continue;
        }
        NSDictionary *s = row[@"sample"];
        if (![kind isEqual:@"sample"] || !EPValidSample(s)) { _failure = @"无法识别的样本"; break; }
        uint64_t t = [s[@"t_us"] unsignedLongLongValue];
        if (t < MAX(_start,last)) { _failure = @"样本时间倒退"; break; }
        if ((indexing || count) && EPSplit(prev,s)) {
            uint64_t span = [s[@"span_us"] unsignedLongLongValue];
            boundary = MAX(MAX(last,_start), t - MIN(t,span));
            segment++;
        }
        last = t;
        prev = s;
        if (indexing && count % pageSize == 0)
            [index addObject:@{@"offset":@(offset),@"segment":@(segment),@"boundary":@(boundary)}];
        NSDictionary *p = EPPoint(s,_start,boundary,segment);
        count++;
        if (p[@"slow"] || p[@"reported"]) {
            measured++;
            slow += [p[@"slow"] count] + [p[@"reported"] unsignedIntegerValue];
        }
        if (p[@"fps"]) {
            NSString *key = p[@"source"];
            totals[key] = @([totals[key] doubleValue]+[p[@"fps"] doubleValue]);
            counts[key] = @([counts[key] integerValue]+1);
        }
        if (points.count >= pageSize) continue;
        NSMutableDictionary *point = [p mutableCopy];
        point[@"offset"] = @(offset);
        point[@"index"] = @(points.count);
        [points addObject:point];
        for (NSDictionary *event in p[@"slow"])
            [events addObject:@{@"point":point,@"frame":event}];
        if ([p[@"reported"] integerValue] > 0) [events addObject:@{@"point":point}];
    }
    free(line);
    fclose(file);
    if (_failure) return;
    _events = events;
    _points = points;
    if (indexing) {
        _index = index;
        _pages = index.count;
        NSMutableDictionary *means = [NSMutableDictionary dictionary];
        for (NSString *key in totals) means[key] = @([totals[key] doubleValue]/[counts[key] doubleValue]);
        _summary = @{@"samples":@(count),@"segments":@(segment),@"lost":@(lost),@"gaps":@(gaps),@"end_reason":endReason,@"mean_fps":means,
                     @"slow":measured ? @(slow) : NSNull.null,@"measured":@(measured),
                     @"duration_us":_footer[@"duration_us"] ?: @(last ? last-_start : 0)};
    }
}
@end
