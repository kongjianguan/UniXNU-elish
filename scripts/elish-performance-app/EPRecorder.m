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
    if (row[@"frame_break"] && ![row[@"frame_break"] isKindOfClass:NSNumber.class]) return NO;
    for (NSString *key in @[@"bundle",@"process",@"fps_source",@"foreground_source",@"pid_source",@"cycles_reason"])
        if (row[key] && ![row[key] isKindOfClass:NSString.class]) return NO;
    for (NSString *key in @[@"net_rx_bps",@"net_tx_bps",@"app_disk_read_bps",@"app_disk_write_bps",@"app_ipc",@"app_rusage_cycles"])
        if (row[key] && (!numeric(row[key]) || [row[key] doubleValue] < 0)) return NO;
    for (NSString *key in @[@"span_us",@"pid",@"hz",@"fps",@"jank",@"missed",@"cpu_pct",@"app_cpu_pct",
                            @"orientation",@"task_errno",@"thread_list_errno",@"thread_errno",@"threads_truncated",@"thread_info_count",
                            @"cycles",@"instructions",@"gpu_pct",@"gpu_mhz",@"gpu_us",@"queue_us",@"draws",
                            @"temp_c",@"battery_pct",@"power_mw",@"rss_mb",@"collector_cpu_pct",@"collector_peak_bytes",@"collector_us",
                            @"physical_bytes",@"free_bytes",@"wired_bytes",
                            @"battery_voltage_mv",@"battery_current_ma",@"battery_power_mw",@"battery_temp_c",
                            @"battery_update_s",@"battery_read_us",
                            @"pmu_thread_count",@"busy_ticks",@"app_sequence",@"screen_sequence",@"compositor_sequence",
                            @"app_overrun",@"screen_overrun",@"compositor_overrun",@"gap_us",@"gpu_pct_adjusted"])
        if (row[key] && !numeric(row[key])) return NO;
    for (NSString *key in @[@"cores",@"threads",@"present"])
        if (row[key] && ![row[key] isKindOfClass:NSArray.class]) return NO;
    for (NSString *key in @[@"frames",@"app_frames",@"screen_frames",@"compositor_frames"]) {
        if (row[key] && ![row[key] isKindOfClass:NSArray.class]) return NO;
        for (id pair in row[key])
            if (![pair isKindOfClass:NSArray.class] || [pair count] != 2 || !integer(pair[0]) || !integer(pair[1])) return NO;
    }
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

NSString *EPForegroundChange(NSDictionary *previous, NSDictionary *point) {
    if (!previous) return @"起始前台";
    if ([point[@"seq"] unsignedLongLongValue] != [previous[@"seq"] unsignedLongLongValue] + 1 ||
        [point[@"gap_us"] unsignedLongLongValue]) return @"采样区间起点";
    for (NSString *key in @[@"bundle",@"target",@"pid",@"foreground_source",@"pid_source"]) {
        if (point[key] == previous[key] || [point[key] isEqual:previous[key]]) continue;
        if ([key hasSuffix:@"_source"]) return @"识别来源变化";
        if ([key isEqual:@"pid"]) return @"PID 变化";
        return @"前台变化";
    }
    return nil;
}

BOOL EPSplit(NSDictionary *p, NSDictionary *s) {
    if (!p || [s[@"frame_break"] boolValue] || [s[@"gap_us"] unsignedLongLongValue] ||
        [s[@"seq"] unsignedLongLongValue] != [p[@"seq"] unsignedLongLongValue]+1) return YES;
    for (NSString *key in @[@"pid",@"bundle",@"process",@"fps_source",@"hz"])
        if ((s[key] || p[key]) && ![s[key] isEqual:p[key]]) return YES;
    double dt = [s[@"t_us"] doubleValue] - [p[@"t_us"] doubleValue];
    return dt <= 0 || dt > MAX(1000000, 2 * [s[@"span_us"] doubleValue]);
}

NSNumber *EPGPULoad(uint64_t ticks, uint64_t span) {
    if (!span || span >= 1000000) return nil;
    double busy = ticks / 19.2;
    // 两个时钟的采样偏差限定在 4 µs 和区间的 0.01% 以内。
    if (busy > span + MIN(4.,span/10000.)) return nil;
    return @(MIN(100.,busy*100/span));
}

static NSString *cyclesReason(NSDictionary *prev, NSDictionary *s) {
    if (s[@"cycles_reason"]) return s[@"cycles_reason"];
    if (![s[@"pid"] intValue]) return @"no_pid";
    for (NSString *key in @[@"thread_list_errno",@"task_errno",@"threads_truncated",@"io_return"])
        if (s[key]) return key;
    if (!prev || [s[@"gap_us"] unsignedLongLongValue] ||
        [s[@"seq"] unsignedLongLongValue] != [prev[@"seq"] unsignedLongLongValue]+1 ||
        ![s[@"pid"] isEqual:prev[@"pid"]] || ![(s[@"bundle"] ?: @"") isEqual:(prev[@"bundle"] ?: @"")] ||
        ![s[@"span_us"] unsignedLongLongValue] || [s[@"span_us"] unsignedLongLongValue] >= 1000000) return @"baseline";
    NSArray *threads = s[@"threads"], *before = prev[@"threads"];
    if (!threads.count || !before.count) return @"unknown";
    if (threads.count != before.count ||
        ![[NSSet setWithArray:[threads valueForKey:@"tid"]] isEqual:[NSSet setWithArray:[before valueForKey:@"tid"]]])
        return @"threads_changed";
    if (s[@"pmu_thread_count"] && [s[@"pmu_thread_count"] unsignedIntegerValue] < threads.count) return @"pmu_incomplete";
    return @"unknown";
}

NSArray *EPFramePairs(NSDictionary *s, NSString *source) {
    if (!s || !source.length || ![@[@"app",@"screen",@"compositor"] containsObject:source]) return nil;
    NSArray *pairs = s[[source stringByAppendingString:@"_frames"]];
    if ([source isEqual:s[@"fps_source"]]) return pairs ?: s[@"frames"];
    if (pairs.count || [s[[source stringByAppendingString:@"_sequence"]] unsignedLongLongValue]) return pairs;
    return nil;
}

BOOL EPValidInterval(NSArray *pair, uint64_t boundary, uint64_t time) {
    uint64_t end = [pair[0] unsignedLongLongValue], dt = [pair[1] unsignedLongLongValue];
    return dt && end >= dt && end-dt >= boundary && end <= time;
}

static uint64_t missedPeriods(uint64_t dt, double rate) {
    double periods = dt * rate / 1e6;
    return periods > 1.5 ? (uint64_t)llround(periods)-1 : 0;
}

NSDictionary *EPPoint(NSDictionary *s, NSDictionary *prev, uint64_t start, uint64_t boundary,
                      NSUInteger segment, NSDictionary *selection) {
    uint64_t t = [s[@"t_us"] unsignedLongLongValue];
    NSString *source = selection[@"source"];
    if (!source || [source isEqual:@"primary"]) source = s[@"fps_source"] ?: @"";
    NSMutableDictionary *p = [@{@"x":@((t-start)/1e6), @"segment":@(segment), @"boundary":@(boundary),
                                @"source_id":source, @"source":EPSource(@{@"fps_source":source}),
                                @"target":s[@"process"] ?: s[@"bundle"] ?: @"前台不可用", @"seq":s[@"seq"]} mutableCopy];
    for (NSString *k in @[@"pid",@"bundle",@"hz",@"cpu_pct",@"app_cpu_pct",@"cycles",@"gpu_pct",@"gpu_mhz",@"temp_c",
                          @"power_mw",@"rss_mb",@"gpu_pct_adjusted",@"gap_us",@"foreground_source",@"pid_source",
                          @"net_rx_bps",@"net_tx_bps",@"app_disk_read_bps",@"app_disk_write_bps",
                          @"instructions",@"app_rusage_cycles",@"app_ipc"])
        if (s[k]) p[k] = s[k];
    double physical = [s[@"physical_bytes"] doubleValue], available = [s[@"free_bytes"] doubleValue];
    if (physical > 0 && s[@"free_bytes"] && available >= 0 && available <= physical)
        p[@"memory_pct"] = @(100 * (physical-available)/physical);
    if (s[@"file_backed_bytes"]) p[@"file_backed_mib"] = @([s[@"file_backed_bytes"] doubleValue]/1048576.);
    if (s[@"compressor_bytes"]) p[@"compressor_mib"] = @([s[@"compressor_bytes"] doubleValue]/1048576.);
    if (s[@"footprint_bytes"]) p[@"footprint_mib"] = @([s[@"footprint_bytes"] doubleValue]/1048576.);
    if (s[@"memory_pressure"]) p[@"memory_pressure"] = s[@"memory_pressure"];
    if (!s[@"cycles"]) p[@"cycles_reason"] = cyclesReason(prev,s);
    uint64_t span = [s[@"span_us"] unsignedLongLongValue], previousTime = [prev[@"t_us"] unsignedLongLongValue];
    if (!s[@"gpu_pct"] && prev[@"busy_ticks"] && s[@"busy_ticks"] && ![s[@"gap_us"] unsignedLongLongValue] &&
        [s[@"seq"] unsignedLongLongValue] == [prev[@"seq"] unsignedLongLongValue]+1 && t-previousTime == span) {
        uint64_t ticks = [s[@"busy_ticks"] unsignedLongLongValue], before = [prev[@"busy_ticks"] unsignedLongLongValue];
        if (ticks >= before) {
            p[@"gpu_pct"] = EPGPULoad(ticks-before,span);
            if (p[@"gpu_pct"]) p[@"gpu_pct_adjusted"] = @1;
        }
    }
    for (NSDictionary *core in s[@"cores"]) {
        if (core[@"mhz"] && (!p[@"core_mhz"] || [core[@"mhz"] doubleValue] > [p[@"core_mhz"] doubleValue]))
            p[@"core_mhz"] = core[@"mhz"];
    }
    for (NSDictionary *thread in s[@"threads"]) {
        if (thread[@"pct"] && (!p[@"thread_pct"] || [thread[@"pct"] doubleValue] > [p[@"thread_pct"] doubleValue]))
            p[@"thread_pct"] = thread[@"pct"];
    }
    double hz = [s[@"hz"] doubleValue], target = [selection[@"target_fps"] doubleValue];
    BOOL rated = hz > 0 && hz <= 10000;
    NSArray *frames = EPFramePairs(s,source);
    BOOL app = [source isEqual:@"app"];
    if (frames && !frames.count && !(app && [s[@"present"] count])) p[@"idle"] = @YES;
    NSArray *priorPairs = EPFramePairs(prev,source);
    uint64_t priorSpan = [prev[@"span_us"] unsignedLongLongValue];
    BOOL afterEmpty = priorPairs && !priorPairs.count && priorSpan && priorSpan <= previousTime &&
        !(app && [prev[@"present"] count]) && previousTime > boundary;
    uint64_t peak = 0, duration = 0, missed = 0, targetMissed = 0, recoveryTime = 0;
    NSMutableArray *slow = [NSMutableArray array], *targetSlow = [NSMutableArray array], *recoveries = [NSMutableArray array];
    NSUInteger count = 0;
    for (NSArray *pair in frames) {
        if (!EPValidInterval(pair,boundary,t)) continue;
        uint64_t end = [pair[0] unsignedLongLongValue], dt = [pair[1] unsignedLongLongValue];
        peak = MAX(peak,dt);
        count++;
        duration += dt;
        uint64_t lost = rated ? missedPeriods(dt,hz) : 0, targetLost = missedPeriods(dt,target);
        BOOL recovery = afterEmpty && end-dt <= previousTime-priorSpan && previousTime < end;
        if (!lost && !targetLost && !recovery) continue;
        NSMutableDictionary *event = [@{@"x":@((end-start)/1e6),@"end_us":@(end),@"dt":@(dt)} mutableCopy];
        if (rated) event[@"missed"] = @(lost);
        if (target) event[@"target_missed"] = @(targetLost);
        if (lost) { missed += lost; [slow addObject:event]; }
        if (targetLost) { targetMissed += targetLost; [targetSlow addObject:event]; }
        if (recovery) {
            event[@"recovery"] = @YES;
            recoveryTime += dt;
            [recoveries addObject:event];
        }
    }
    if (count) {
        p[@"intervals"] = @(count);
        p[@"duration_us"] = @(duration);
        p[@"fps"] = @(count*1e6/duration);
        p[@"frame_ms"] = @(peak/1000.);
        if (rated) {
            p[@"slow"] = slow;
            p[@"missed"] = @(missed);
            p[@"jank"] = @(slow.count);
        }
        if (target) {
            p[@"target_slow"] = targetSlow;
            p[@"target_missed"] = @(targetMissed);
        }
        if (recoveries.count) {
            p[@"recoveries"] = recoveries;
            p[@"recovery_us"] = @(recoveryTime);
        }
    }
    if (!frames && [source isEqual:s[@"fps_source"]] && s[@"jank"] && t > boundary && t-boundary >= span) {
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

@interface EPFrameTotals : NSObject
- (void)addPoint:(NSDictionary *)point;
- (NSDictionary *)reportWithTarget:(NSNumber *)target;
@end

@implementation EPFrameTotals {
    uint64_t _intervals, _duration, _rated, _slow, _missed, _targetSlow, _targetMissed;
    uint64_t _recoveries, _recoveryTime;
}
- (void)addPoint:(NSDictionary *)p {
    uint64_t count = [p[@"intervals"] unsignedLongLongValue];
    _intervals += count;
    _duration += [p[@"duration_us"] unsignedLongLongValue];
    if (p[@"slow"]) _rated += count;
    _slow += [p[@"slow"] count];
    _missed += [p[@"missed"] unsignedLongLongValue];
    _targetSlow += [p[@"target_slow"] count];
    _targetMissed += [p[@"target_missed"] unsignedLongLongValue];
    _recoveries += [p[@"recoveries"] count];
    _recoveryTime += [p[@"recovery_us"] unsignedLongLongValue];
}
- (NSDictionary *)reportWithTarget:(NSNumber *)target {
    NSMutableDictionary *result = [@{@"intervals":@(_intervals),@"duration_us":@(_duration),
        @"fps":@(round(_intervals*1e9/_duration)/1000.),@"rated_intervals":@(_rated),
        @"recovery_intervals":@(_recoveries),@"recovery_us":@(_recoveryTime)} mutableCopy];
    if (_rated) {
        result[@"slow_frames"] = @(_slow);
        result[@"missed_refreshes"] = @(_missed);
    }
    if (target) result[@"target"] = @{@"fps":target,@"source":@"user",@"rated_intervals":@(_intervals),
                                      @"slow_frames":@(_targetSlow),@"missed_frames":@(_targetMissed)};
    return result;
}
@end

static BOOL matchesSelection(NSDictionary *s, NSDictionary *selection) {
    if (selection[@"bundle"] && ![selection[@"bundle"] isEqual:(s[@"bundle"] ?: @"")]) return NO;
    if (selection[@"pid"] && ![selection[@"pid"] isEqual:(s[@"pid"] ?: @0)]) return NO;
    NSString *source = selection[@"source"];
    return [source isEqual:@"primary"] || [source isEqual:s[@"fps_source"]] || EPFramePairs(s,source) != nil;
}

static void addTarget(NSMutableDictionary *catalog, NSDictionary *s) {
    NSString *bundle = s[@"bundle"] ?: @"";
    NSNumber *pid = s[@"pid"] ?: @0;
    NSArray *key = @[bundle,pid];
    NSMutableDictionary *entry = catalog[key];
    if (!entry) {
        entry = [@{@"bundle":bundle,@"pid":pid,@"sources":[NSMutableArray array]} mutableCopy];
        catalog[key] = entry;
    }
    if (s[@"process"]) entry[@"process"] = s[@"process"];
    NSMutableArray *sources = entry[@"sources"];
    for (NSString *name in @[@"app",@"screen",@"compositor"])
        if (![sources containsObject:name] && ([name isEqual:s[@"fps_source"]] || EPFramePairs(s,name).count))
            [sources addObject:name];
}

static void addEvents(NSMutableArray *list, NSDictionary *point, NSString *key) {
    for (NSDictionary *event in point[key]) [list addObject:@{@"point":point,@"frame":event}];
}

@implementation EPRecording {
    NSArray *_index;
    uint64_t _start;
}
- (instancetype)initWithURL:(NSURL *)url {
    return [self initWithURL:url selection:@{@"source":@"primary"}];
}
- (instancetype)initWithURL:(NSURL *)url selection:(NSDictionary *)selection {
    if (!(self = [super init])) return nil;
    _url = url;
    _selection = [selection copy];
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
    r->_selection = _selection;
    r->_targets = _targets;
    if (page >= _pages) { r->_failure = @"记录页码超出范围"; return r; }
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
- (NSURL *)exportCSV:(NSError **)error {
    NSFileManager *manager = NSFileManager.defaultManager;
    NSURL *cache = [manager URLForDirectory:NSCachesDirectory inDomain:NSUserDomainMask appropriateForURL:nil create:YES error:error];
    if (!cache) return nil;
    NSURL *destination = [cache URLByAppendingPathComponent:[_url.URLByDeletingPathExtension.lastPathComponent stringByAppendingString:@"-samples.csv"]];
    NSURL *partial = [cache URLByAppendingPathComponent:NSUUID.UUID.UUIDString];
    NSArray *columns = @[@"seq",@"x",@"pid",@"segment",@"source_id",@"hz",@"intervals",@"duration_us",@"fps",@"frame_ms",
                         @"jank",@"missed",@"target_missed",@"cpu_pct",@"app_cpu_pct",@"cycles",@"core_mhz",@"gpu_pct",
                         @"gpu_mhz",@"temp_c",@"power_mw",@"memory_pct",@"rss_mb",@"footprint_mib",
                         @"net_rx_bps",@"net_tx_bps",@"app_disk_read_bps",@"app_disk_write_bps",
                         @"instructions",@"app_rusage_cycles",@"app_ipc"];
    NSMutableArray *header = columns.mutableCopy;
    header[1] = @"elapsed_s";
    NSString *line = [[header componentsJoinedByString:@","] stringByAppendingString:@"\r\n"];
    if (![line writeToURL:partial atomically:NO encoding:NSUTF8StringEncoding error:error]) return nil;
    NSFileHandle *file = [NSFileHandle fileHandleForWritingToURL:partial error:error];
    BOOL ok = file && [file seekToEndReturningOffset:NULL error:error];
    for (NSUInteger page=0; ok && page<_pages; ++page) @autoreleasepool {
        EPRecording *section = page == _page ? self : [self readPage:page];
        if (section.failure) {
            *error = [NSError errorWithDomain:@"EPRecording" code:1 userInfo:@{NSLocalizedDescriptionKey:section.failure}];
            ok = NO;
            break;
        }
        NSMutableString *lines = [NSMutableString string];
        for (NSDictionary *point in section.points) {
            NSMutableArray *values = [NSMutableArray arrayWithCapacity:columns.count];
            for (NSString *key in columns) {
                id value = point[key];
                BOOL source = [key isEqual:@"source_id"] && [@[@"screen",@"app",@"compositor"] containsObject:value];
                [values addObject:source || [value isKindOfClass:NSNumber.class] ? [value description] : @""];
            }
            [lines appendFormat:@"%@\r\n",[values componentsJoinedByString:@","]];
        }
        ok = [file writeData:[lines dataUsingEncoding:NSUTF8StringEncoding] error:error];
    }
    if (![file closeAndReturnError:ok ? error : NULL]) ok = NO;
    if (ok && !rename(partial.fileSystemRepresentation,destination.fileSystemRepresentation)) return destination;
    if (ok) *error = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:nil];
    [manager removeItemAtURL:partial error:NULL];
    return nil;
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
    NSMutableArray *targetEvents = [NSMutableArray array], *recoveries = [NSMutableArray array];
    NSMutableDictionary *catalog = [NSMutableDictionary dictionary], *cyclesMissing = [NSMutableDictionary dictionary];
    NSMutableDictionary<NSString *, EPFrameTotals *> *totals = [NSMutableDictionary dictionary];
    NSUInteger segment = 0, count = 0, selected = 0, slow = 0, measured = 0, adjusted = 0;
    uint64_t last = 0, boundary = 0, lost = 0, missed = 0;
    uint64_t from = [_selection[@"from_us"] unsignedLongLongValue];
    uint64_t through = _selection[@"through_us"] ? [_selection[@"through_us"] unsignedLongLongValue] : UINT64_MAX;
    off_t previousOffset = 0;
    NSUInteger gaps = 0;
    NSString *endReason = @"";
    NSDictionary *prev = nil;
    BOOL previousSelected = NO;
    if (!indexing) {
        NSDictionary *entry = _index[page];
        previousOffset = [entry[@"previous"] longLongValue];
        if (previousOffset) {
            size_t n;
            if (!fseeko(file,previousOffset,SEEK_SET)) prev = readRow(file,line,&n)[@"sample"];
            if (!EPValidSample(prev)) _failure = @"无法读取前一个样本";
            else last = [prev[@"t_us"] unsignedLongLongValue];
        }
        if (fseeko(file,[entry[@"offset"] longLongValue],SEEK_SET)) _failure = @"记录定位失败";
        segment = [entry[@"segment"] unsignedIntegerValue];
        boundary = [entry[@"boundary"] unsignedLongLongValue];
    }
    NSMutableArray *foregroundEvents = [NSMutableArray array];
    NSUInteger requested = indexing ? 0 : MIN(pageSize, [_summary[@"selected_samples"] unsignedIntegerValue]-page*pageSize);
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
            previousOffset = 0;
            previousSelected = NO;
            lost += [row[@"lost"] unsignedLongLongValue];
            continue;
        }
        NSDictionary *s = row[@"sample"];
        if (![kind isEqual:@"sample"] || !EPValidSample(s)) { _failure = @"无法识别的样本"; break; }
        uint64_t t = [s[@"t_us"] unsignedLongLongValue];
        if (t < MAX(_start,last)) { _failure = @"样本时间倒退"; break; }
        if (indexing) addTarget(catalog,s);
        BOOL matches = t-_start >= from && t-_start <= through && matchesSelection(s,_selection);
        NSString *source = _selection[@"source"];
        if ([source isEqual:@"primary"]) source = s[@"fps_source"];
        BOOL overrun = source && [@[@"app",@"screen",@"compositor"] containsObject:source] &&
                       [s[[source stringByAppendingString:@"_overrun"]] unsignedLongLongValue];
        if (matches && (indexing || count) && (!previousSelected || EPSplit(prev,s) || overrun)) {
            uint64_t span = [s[@"span_us"] unsignedLongLongValue];
            boundary = MAX(MAX(last,_start+from), t - MIN(t,span));
            segment++;
        }
        if (indexing && matches && selected % pageSize == 0)
            [index addObject:@{@"offset":@(offset),@"segment":@(segment),@"boundary":@(boundary),@"previous":@(previousOffset)}];
        NSDictionary *prior = prev;
        last = t;
        prev = s;
        previousOffset = offset;
        previousSelected = matches;
        count++;
        if (!matches) continue;
        selected++;
        NSDictionary *p = EPPoint(s,prior,_start,boundary,segment,_selection);
        if (indexing) {
            if (p[@"slow"] || p[@"reported"]) {
                measured++;
                slow += [p[@"jank"] unsignedIntegerValue];
                missed += [p[@"missed"] unsignedLongLongValue];
            }
            if (p[@"intervals"]) {
                NSString *key = p[@"source_id"];
                if (!totals[key]) totals[key] = [EPFrameTotals new];
                [totals[key] addPoint:p];
            }
            NSString *reason = p[@"cycles_reason"];
            if (reason) cyclesMissing[reason] = @([cyclesMissing[reason] unsignedIntegerValue]+1);
            if ([p[@"gpu_pct_adjusted"] boolValue]) adjusted++;
        }
        if (points.count >= pageSize) continue;
        NSMutableDictionary *point = [p mutableCopy];
        point[@"offset"] = @(offset);
        point[@"index"] = @(points.count);
        NSString *change = EPForegroundChange(points.lastObject,point);
        if (change) {
            point[@"foreground_events"] = @[change];
            [foregroundEvents addObject:@{@"point":point,@"change":change}];
        }
        [points addObject:point];
        addEvents(events,point,@"slow");
        addEvents(targetEvents,point,@"target_slow");
        addEvents(recoveries,point,@"recoveries");
        if ([p[@"reported"] integerValue] > 0) [events addObject:@{@"point":point}];
    }
    free(line);
    fclose(file);
    if (_failure) return;
    _events = events;
    _targetEvents = targetEvents;
    _recoveries = recoveries;
    _foregroundEvents = foregroundEvents;
    _points = points;
    if (indexing) {
        _index = index;
        _pages = index.count;
        _targets = [catalog.allValues sortedArrayUsingDescriptors:@[
            [NSSortDescriptor sortDescriptorWithKey:@"bundle" ascending:YES],
            [NSSortDescriptor sortDescriptorWithKey:@"pid" ascending:YES]]];
        NSMutableDictionary *frames = [NSMutableDictionary dictionary];
        NSMutableDictionary *means = [NSMutableDictionary dictionary];
        for (NSString *key in totals) {
            frames[key] = [totals[key] reportWithTarget:_selection[@"target_fps"]];
            means[EPSource(@{@"fps_source":key})] = frames[key][@"fps"];
        }
        _summary = @{@"samples":@(count),@"selected_samples":@(selected),@"selection":_selection,@"frames":frames,
                     @"segments":@(segment),@"lost":@(lost),@"gaps":@(gaps),@"end_reason":endReason,@"mean_fps":means,
                     @"slow":measured ? @(slow) : NSNull.null,@"missed":measured ? @(missed) : NSNull.null,@"measured":@(measured),
                     @"cycles_missing":cyclesMissing,@"gpu_pct_adjusted":@(adjusted),
                     @"duration_us":_footer[@"duration_us"] ?: @(last ? last-_start : 0)};
    }
}
@end
