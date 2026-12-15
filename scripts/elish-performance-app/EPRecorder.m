#import "EPRecorder.h"
#import <CommonCrypto/CommonDigest.h>
#import <fcntl.h>
#import <unistd.h>
#import <time.h>
#import <math.h>
#import <stdlib.h>
#import <sys/stat.h>
#import <string.h>

NSString *const EPRecordFileExtension = @"elishperf";
NSString *const EPRule = @"以屏幕当前刷新周期为基准，帧间隔超过 1.5 倍周期计为慢帧。错过刷新数为四舍五入后的周期数减 1。切换前台、录制断点分段。无持续刷新证据时不推算慢帧。";
static NSString *const format = @"elish.performance.recording";
static const NSUInteger pageSize = 1200;
static const NSUInteger lineLimit = 2 * 1024 * 1024;
static NSString *const sourceChanged = @"录制文件已变化，请重新打开";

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

static BOOL validCPURanking(NSDictionary *ranking, uint64_t sampleTime) {
    if (![ranking isKindOfClass:NSDictionary.class] || !integer(ranking[@"t_us"])) return NO;
    uint64_t time = [ranking[@"t_us"] unsignedLongLongValue];
    if (!time || time > sampleTime || sampleTime-time > 2000000) return NO;
    NSArray *rows = ranking[@"rows"];
    if (![rows isKindOfClass:NSArray.class] || !rows.count || rows.count > 3) return NO;
    NSMutableSet *pids = [NSMutableSet setWithCapacity:rows.count];
    double previous = INFINITY;
    for (NSDictionary *entry in rows) {
        if (![entry isKindOfClass:NSDictionary.class]) return NO;
        NSString *name = entry[@"name"];
        NSNumber *pid = entry[@"pid"], *pct = entry[@"pct"], *span = entry[@"span_us"];
        if (![name isKindOfClass:NSString.class] || !name.length) return NO;
        if (!integer(pid) || !pid.unsignedLongLongValue || [pids containsObject:pid]) return NO;
        if (!numeric(pct) || pct.doubleValue < 0 || pct.doubleValue > previous) return NO;
        if (!integer(entry[@"resident"]) || !integer(span) || !span.unsignedLongLongValue || span.unsignedLongLongValue > 3000000) return NO;
        [pids addObject:pid];
        previous = pct.doubleValue;
    }
    return YES;
}

BOOL EPValidSample(id row) {
    if (![row isKindOfClass:NSDictionary.class] || !integer(row[@"seq"]) || !integer(row[@"t_us"])) return NO;
    if (row[@"cpu_ranking"] && !validCPURanking(row[@"cpu_ranking"],[row[@"t_us"] unsignedLongLongValue])) return NO;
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
                          @"battery_current_ma",@"battery_voltage_mv",@"battery_power_mw",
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
    double load = [p[@"gpu_pct"] doubleValue];
    BOOL gpuInterval = p[@"gpu_pct"] && load >= 0 && load <= 100 && span && span < 1000000 &&
        t > previousTime && t-previousTime == span && previousTime >= boundary && !EPSplit(prev,s);
    if (gpuInterval) {
        p[@"gpu_span_us"] = @(span);
        p[@"gpu_end_us"] = @(t);
    }
    BOOL gpuRated = NO;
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
        if (gpuInterval && rated && end > previousTime) gpuRated = YES;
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
    if (gpuRated) p[@"gpu_rated"] = @YES;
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
            p[@"target_jank"] = @(targetSlow.count);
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

static NSDictionary *decodeRow(NSData *data) {
    id row = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
    return [row isKindOfClass:NSDictionary.class] ? row : nil;
}

static NSDictionary *readRow(FILE *file, char *line, size_t *length) {
    *length = 0;
    off_t offset = ftello(file);
    if (!fgets(line, (int)lineLimit+1, file)) return nil;
    *length = (size_t)(ftello(file)-offset);
    if (!*length || line[*length-1] != '\n') return nil;
    NSData *data = [NSData dataWithBytesNoCopy:line length:*length freeWhenDone:NO];
    return decodeRow(data);
}

static NSDictionary *location(NSDictionary *point, NSUInteger position) {
    return @{@"x":point[@"x"], @"seq":point[@"seq"], @"page":@(position/pageSize), @"index":@(position%pageSize)};
}

typedef struct {
    uint64_t start, end;
} EPBusyRange;

@interface EPGPUThreshold : NSObject
- (void)addSpan:(uint64_t)span point:(NSDictionary *)point position:(NSUInteger)position continuous:(BOOL)continuous;
- (NSDictionary *)report;
@end

@implementation EPGPUThreshold {
    uint64_t _total, _current, _longest;
    NSUInteger _runs, _samples, _rated, _slow;
    NSDictionary *_start, *_longestStart;
    NSMutableData *_ranges;
}
- (void)addSpan:(uint64_t)span point:(NSDictionary *)point position:(NSUInteger)position continuous:(BOOL)continuous {
    if (!continuous) _ranges.length = 0;
    if (!continuous || !span) _current = 0;
    if (span) {
        uint64_t end = [point[@"gpu_end_us"] unsignedLongLongValue];
        if (!_current) {
            _start = location(point,position);
            _runs++;
            if (!_ranges) _ranges = [NSMutableData data];
            EPBusyRange range = {end-span,end};
            [_ranges appendBytes:&range length:sizeof(range)];
        } else {
            EPBusyRange *ranges = _ranges.mutableBytes;
            ranges[_ranges.length/sizeof(EPBusyRange)-1].end = end;
        }
        _samples++;
        _current += span;
        _total += span;
        if (_current > _longest) {
            _longest = _current;
            _longestStart = _start;
        }
        if (point[@"gpu_rated"]) _rated++;
    }
    if (!_ranges.length) return;
    const EPBusyRange *ranges = _ranges.bytes;
    for (NSDictionary *event in point[@"slow"]) {
        uint64_t end = [event[@"end_us"] unsignedLongLongValue];
        uint64_t start = end-[event[@"dt"] unsignedLongLongValue];
        NSUInteger left = 0, right = _ranges.length/sizeof(EPBusyRange);
        while (left < right) {
            NSUInteger mid = left+(right-left)/2;
            if (ranges[mid].start < end) left = mid+1;
            else right = mid;
        }
        if (left && ranges[left-1].end > start) _slow++;
    }
}
- (NSDictionary *)report {
    NSMutableDictionary *result = [@{@"duration_us":@(_total), @"longest_us":@(_longest), @"runs":@(_runs),
                                      @"samples":@(_samples), @"rated_samples":@(_rated)} mutableCopy];
    if (_rated || _slow) result[@"slow_frames"] = @(_slow);
    if (_longestStart) result[@"longest_start"] = _longestStart;
    return result;
}
@end

static int compareRates(const void *left, const void *right) {
    double a = *(const double *)left, b = *(const double *)right;
    return (a > b) - (a < b);
}

@interface EPFrameTotals : NSObject
- (void)addPoint:(NSDictionary *)point position:(NSUInteger)position;
- (NSDictionary *)statistics;
- (NSDictionary *)reportWithTarget:(NSNumber *)target;
@end

@implementation EPFrameTotals {
    uint64_t _intervals, _duration, _rated, _slow, _missed, _targetSlow, _targetMissed;
    uint64_t _recoveries, _recoveryTime;
    NSMutableData *_rates;
    NSUInteger _samples, _temperatures, _powers, _segments, _lastSegment, _lastPosition;
    double _first, _last, _mean, _varianceSum, _minimum, _maximum, _peak, _temperature, _power;
    NSDictionary *_minLocation, *_maxLocation, *_peakLocation;
    EPGPUThreshold *_gpu96, *_gpu98;
    uint64_t _gpuDuration;
    double _gpuWeighted, _gpuPeak;
}
- (instancetype)init {
    if ((self = [super init])) {
        _rates = [NSMutableData data];
        _gpu96 = [EPGPUThreshold new];
        _gpu98 = [EPGPUThreshold new];
    }
    return self;
}
- (void)addPoint:(NSDictionary *)p position:(NSUInteger)position {
    NSUInteger segment = [p[@"segment"] unsignedIntegerValue];
    BOOL continuous = _samples && segment == _lastSegment && position == _lastPosition+1;
    if (!continuous) _segments++;
    _lastPosition = position;
    _lastSegment = segment;
    _last = [p[@"x"] doubleValue];
    if (!_samples) _first = _last;
    _samples++;
    if (p[@"temp_c"]) {
        _temperature += [p[@"temp_c"] doubleValue];
        _temperatures++;
    }
    if (p[@"power_mw"]) {
        _power += [p[@"power_mw"] doubleValue];
        _powers++;
    }
    uint64_t span = [p[@"gpu_span_us"] unsignedLongLongValue];
    double gpu = [p[@"gpu_pct"] doubleValue];
    if (span) {
        _gpuDuration += span;
        _gpuWeighted += gpu*span;
        _gpuPeak = MAX(_gpuPeak,gpu);
    }
    [_gpu96 addSpan:gpu >= 96 ? span : 0 point:p position:position continuous:continuous];
    [_gpu98 addSpan:gpu >= 98 ? span : 0 point:p position:position continuous:continuous];
    uint64_t count = [p[@"intervals"] unsignedLongLongValue];
    if (!count) return;
    double fps = [p[@"fps"] doubleValue], frame = [p[@"frame_ms"] doubleValue];
    [_rates appendBytes:&fps length:sizeof(fps)];
    double delta = fps-_mean;
    _mean += delta/(_rates.length/sizeof(fps));
    _varianceSum += delta*(fps-_mean);
    if (!_minLocation || fps < _minimum) {
        _minimum = fps;
        _minLocation = location(p,position);
    }
    if (!_maxLocation || fps > _maximum) {
        _maximum = fps;
        _maxLocation = location(p,position);
    }
    if (!_peakLocation || frame > _peak) {
        _peak = frame;
        _peakLocation = location(p,position);
    }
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
- (NSDictionary *)statistics {
    NSUInteger n = _rates.length/sizeof(double);
    NSMutableDictionary *result = [@{@"samples":@(_samples), @"fps_samples":@(n), @"segments":@(_segments),
        @"first_s":@(_first), @"last_s":@(_last), @"temperature_samples":@(_temperatures), @"power_samples":@(_powers),
        @"gpu_duration_us":@(_gpuDuration)} mutableCopy];
    if (_temperatures) result[@"temp_c"] = @(_temperature/_temperatures);
    if (_powers) result[@"power_w"] = @(_power/_powers/1000.);
    if (_gpuDuration) {
        result[@"gpu_mean_pct"] = @(_gpuWeighted/_gpuDuration);
        result[@"gpu_peak_pct"] = @(_gpuPeak);
        result[@"gpu_96"] = _gpu96.report;
        result[@"gpu_98"] = _gpu98.report;
    }
    if (!n) return result;
    double *rates = _rates.mutableBytes;
    qsort(rates,n,sizeof(double),compareRates);
    NSUInteger lowCount = (n+19)/20;
    double sum = 0;
    for (NSUInteger i = 0; i < lowCount; i++) sum += rates[i];
    result[@"fps"] = @(_intervals*1e6/_duration);
    result[@"fps_min"] = @(_minimum);
    result[@"fps_max"] = @(_maximum);
    result[@"fps_low5"] = @(sum/lowCount);
    result[@"low5_samples"] = @(lowCount);
    result[@"frame_ms"] = @(_peak);
    result[@"min_location"] = _minLocation;
    result[@"max_location"] = _maxLocation;
    result[@"peak_location"] = _peakLocation;
    if (n > 1) {
        double deviation = sqrt(MAX(0.,_varianceSum/n));
        result[@"fps_sd"] = @(deviation);
        if (_mean > 0) result[@"fps_cv_pct"] = @(100*deviation/_mean);
    }
    return result;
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

static void collectPoint(NSMutableDictionary<NSString *, EPFrameTotals *> *totals, NSDictionary *point, NSUInteger position) {
    NSString *source = point[@"source_id"];
    if (![@[@"app",@"screen",@"compositor"] containsObject:source]) source = @"unknown";
    if (!totals[source]) totals[source] = [EPFrameTotals new];
    [totals[source] addPoint:point position:position];
}

static NSDictionary *statisticsBySource(NSDictionary<NSString *, EPFrameTotals *> *totals) {
    NSMutableDictionary *result = [NSMutableDictionary dictionary];
    for (NSString *key in totals) result[key] = totals[key].statistics;
    return result;
}

NSDictionary<NSString *, NSDictionary *> *EPReplayPageStatistics(EPRecording *recording) {
    NSMutableDictionary *totals = [NSMutableDictionary dictionary];
    NSUInteger position = recording.page*pageSize;
    for (NSDictionary *point in recording.points) collectPoint(totals,point,position++);
    return statisticsBySource(totals);
}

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

typedef struct {
    uint64_t time, coverage;
    double update, power, weighted;
    BOOL valid;
} EPBatteryMean;

static void addBatteryReading(EPBatteryMean *mean, NSDictionary *sample, uint64_t time, uint64_t lowerBound) {
    if (!sample[@"battery_power_mw"]) {
        mean->valid = NO;
        return;
    }
    NSNumber *stamp = sample[@"battery_update_s"];
    uint64_t read = [sample[@"battery_read_us"] unsignedLongLongValue];
    if (read > time) return;
    if (read && (read < lowerBound || time-read > 25000000)) {
        mean->valid = NO;
        return;
    }
    if (!read) read = time;
    double update = stamp ? stamp.doubleValue : (double)read;
    if (mean->valid && update == mean->update) return;
    double power = [sample[@"battery_power_mw"] doubleValue];
    if (mean->valid && update > mean->update && read > mean->time && read-mean->time <= 25000000) {
        uint64_t span = read-mean->time;
        mean->weighted += (mean->power+power)*.5*span;
        mean->coverage += span;
    }
    mean->valid = YES;
    mean->time = read;
    mean->update = update;
    mean->power = power;
}

static BOOL sameRevision(const struct stat *a, const struct stat *b) {
    return a->st_dev == b->st_dev && a->st_ino == b->st_ino && a->st_size == b->st_size &&
           a->st_mtimespec.tv_sec == b->st_mtimespec.tv_sec && a->st_mtimespec.tv_nsec == b->st_mtimespec.tv_nsec;
}

static BOOL matchesRowHash(NSData *hashes, NSUInteger ordinal, const void *bytes, size_t length) {
    if (ordinal >= hashes.length/CC_SHA256_DIGEST_LENGTH) return NO;
    unsigned char actual[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(bytes,(CC_LONG)length,actual);
    const unsigned char *expected = hashes.bytes;
    return memcmp(actual,expected+ordinal*sizeof(actual),sizeof(actual)) == 0;
}

@implementation EPRecording {
    NSArray *_index;
    uint64_t _start;
    struct stat _revision;
    NSString *_sourceDigest;
    NSData *_rowHashes;
    FILE *_sampleFile;
}
- (instancetype)initWithURL:(NSURL *)url {
    return [self initWithURL:url selection:@{@"source":@"primary"}];
}
- (instancetype)initWithURL:(NSURL *)url selection:(NSDictionary *)selection {
    return [self initWithURL:url selection:selection task:nil selectedSample:nil];
}
- (instancetype)initWithURL:(NSURL *)url selection:(NSDictionary *)selection task:(NSOperation *)task
             selectedSample:(EPSelectedSampleHandler)handler {
    if (!(self = [super init])) return nil;
    _url = url;
    _selection = [selection copy];
    [self scan:0 indexing:YES task:task selectedSample:handler];
    return self;
}
- (void)dealloc {
    if (_sampleFile) fclose(_sampleFile);
}
- (BOOL)sourceMatchesFile:(FILE *)file {
    struct stat info;
    if (file && (fstat(fileno(file),&info) || !sameRevision(&_revision,&info))) return NO;
    return !lstat(_url.fileSystemRepresentation,&info) && sameRevision(&_revision,&info);
}
- (BOOL)hasSameSourceAs:(EPRecording *)recording {
    return recording && !_failure && !recording.failure && sameRevision(&_revision,&recording->_revision) &&
        [_sourceDigest isEqual:recording->_sourceDigest] && (_footer == recording.footer || [_footer isEqual:recording.footer]);
}
- (EPRecording *)recordingWithSelection:(NSDictionary *)selection {
    EPRecording *result = [[EPRecording alloc] initWithURL:_url selection:selection];
    if (!result.failure && ![self hasSameSourceAs:result]) result->_failure = sourceChanged;
    return result;
}
- (EPRecording *)readPage:(NSUInteger)page {
    EPRecording *r = [EPRecording new];
    r->_url = _url;
    r->_start = _start;
    r->_header = _header;
    r->_footer = _footer;
    r->_index = _index;
    r->_revision = _revision;
    r->_rowHashes = _rowHashes;
    r->_sourceDigest = _sourceDigest;
    r->_pages = _pages;
    r->_summary = _summary;
    r->_selection = _selection;
    r->_targets = _targets;
    if (page >= _pages) { r->_failure = @"记录页码超出范围"; return r; }
    [r scan:page indexing:NO task:nil selectedSample:nil];
    return r;
}
- (NSDictionary *)sampleAt:(NSDictionary *)point {
    NSUInteger length = [point[@"row_bytes"] unsignedIntegerValue];
    if (_failure || !length || length > lineLimit || !point[@"ordinal"]) return nil;
    FILE *file;
    @synchronized (self) {
        if (!_sampleFile) _sampleFile = fopen(_url.fileSystemRepresentation,"rb");
        file = _sampleFile;
    }
    if (!file || ![self sourceMatchesFile:file]) return nil;
    NSMutableData *data = [NSMutableData dataWithLength:length];
    off_t offset = [point[@"offset"] longLongValue];
    for (NSUInteger done = 0; done < length;) {
        ssize_t n = pread(fileno(file),(char *)data.mutableBytes+done,length-done,offset+done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return nil;
        done += n;
    }
    if (!matchesRowHash(_rowHashes,[point[@"ordinal"] unsignedIntegerValue],data.bytes,length)) return nil;
    NSDictionary *sample = decodeRow(data)[@"sample"];
    return EPValidSample(sample) && [sample[@"seq"] isEqual:point[@"seq"]] && [self sourceMatchesFile:file] ? sample : nil;
}
- (NSURL *)exportCSV:(NSError **)error {
    if (_failure || ![self sourceMatchesFile:NULL]) {
        if (error) *error = [NSError errorWithDomain:@"EPRecording" code:1 userInfo:@{NSLocalizedDescriptionKey:_failure ?: sourceChanged}];
        return nil;
    }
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
    [header addObject:@"cpu_ranking_json"];
    NSString *line = [[header componentsJoinedByString:@","] stringByAppendingString:@"\r\n"];
    if (![line writeToURL:partial atomically:NO encoding:NSUTF8StringEncoding error:error]) return nil;
    NSFileHandle *file = [NSFileHandle fileHandleForWritingToURL:partial error:error];
    BOOL ok = file && [file seekToEndReturningOffset:NULL error:error];
    NSError *pageError = nil;
    for (NSUInteger page=0; ok && page<_pages; ++page) @autoreleasepool {
        EPRecording *section = [self readPage:page];
        if (section.failure) {
            pageError = [NSError errorWithDomain:@"EPRecording" code:1 userInfo:@{NSLocalizedDescriptionKey:section.failure}];
            ok = NO;
            break;
        }
        NSMutableString *lines = [NSMutableString string];
        for (NSDictionary *point in section.points) @autoreleasepool {
            NSMutableArray *values = [NSMutableArray arrayWithCapacity:header.count];
            for (NSString *key in columns) {
                id value = point[key];
                BOOL source = [key isEqual:@"source_id"] && [@[@"screen",@"app",@"compositor"] containsObject:value];
                [values addObject:source || [value isKindOfClass:NSNumber.class] ? [value description] : @""];
            }
            NSString *field = @"";
            if (point[@"cpu_ranking"]) {
                NSData *data = [NSJSONSerialization dataWithJSONObject:point[@"cpu_ranking"] options:0 error:&pageError];
                if (!data) { ok = NO; break; }
                NSString *json = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
                NSString *escaped = [json stringByReplacingOccurrencesOfString:@"\"" withString:@"\"\""];
                field = [NSString stringWithFormat:@"\"%@\"",escaped];
            }
            [values addObject:field];
            [lines appendFormat:@"%@\r\n",[values componentsJoinedByString:@","]];
        }
        if (ok) ok = [file writeData:[lines dataUsingEncoding:NSUTF8StringEncoding] error:&pageError];
    }
    if (!ok && pageError && error) *error = pageError;
    if (![file closeAndReturnError:ok ? error : NULL]) ok = NO;
    if (ok && ![self sourceMatchesFile:NULL]) {
        if (error) *error = [NSError errorWithDomain:@"EPRecording" code:1 userInfo:@{NSLocalizedDescriptionKey:sourceChanged}];
        ok = NO;
    }
    if (ok && !rename(partial.fileSystemRepresentation,destination.fileSystemRepresentation)) return destination;
    if (ok && error) *error = [NSError errorWithDomain:NSPOSIXErrorDomain code:errno userInfo:nil];
    [manager removeItemAtURL:partial error:NULL];
    return nil;
}
- (void)scan:(NSUInteger)page indexing:(BOOL)indexing task:(NSOperation *)task selectedSample:(EPSelectedSampleHandler)handler {
    _page = page;
    FILE *file = fopen(_url.fileSystemRepresentation, "rb");
    if (!file) { _failure = @"无法打开记录"; return; }
    if ((indexing && (fstat(fileno(file),&_revision) || !S_ISREG(_revision.st_mode))) || ![self sourceMatchesFile:file]) {
        fclose(file);
        _failure = sourceChanged;
        return;
    }
    char *line = malloc(lineLimit+1);
    if (!line) { fclose(file); _failure = @"可用内存不足"; return; }
    CC_SHA256_CTX sha;
    CC_SHA256_Init(&sha);
    NSMutableData *hashes = indexing ? [NSMutableData data] : nil;
    NSUInteger ordinal = 0, previousOrdinal = 0;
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
    EPBatteryMean battery = {0};
    uint64_t batteryStart = _start;
    if (!indexing) {
        NSDictionary *entry = _index[page];
        ordinal = [entry[@"ordinal"] unsignedIntegerValue];
        previousOffset = [entry[@"previous"] longLongValue];
        if (previousOffset) {
            size_t n;
            if (!fseeko(file,previousOffset,SEEK_SET)) prev = readRow(file,line,&n)[@"sample"];
            if (!EPValidSample(prev)) _failure = @"无法读取前一个样本";
            else if (!matchesRowHash(_rowHashes,[entry[@"previousOrdinal"] unsignedIntegerValue],line,n)) _failure = sourceChanged;
            else last = [prev[@"t_us"] unsignedLongLongValue];
        }
        if (fseeko(file,[entry[@"offset"] longLongValue],SEEK_SET)) _failure = @"记录定位失败";
        segment = [entry[@"segment"] unsignedIntegerValue];
        boundary = [entry[@"boundary"] unsignedLongLongValue];
    }
    NSMutableArray *foregroundEvents = [NSMutableArray array];
    NSUInteger requested = indexing ? 0 : MIN(pageSize, [_summary[@"selected_samples"] unsignedIntegerValue]-page*pageSize);
    while (!_failure && (indexing || points.count < requested)) @autoreleasepool {
        if (task.cancelled) { _failure = @"已取消读取录制"; break; }
        off_t offset = ftello(file);
        size_t n;
        NSDictionary *row = readRow(file,line,&n);
        if (!row) {
            if (!feof(file) || (n && line[n-1]=='\n') || ferror(file) || !_header || (_footer && n && indexing) ||
                (!indexing && points.count != requested))
                _failure = @"记录损坏或读取中断";
            break;
        }
        NSUInteger rowIndex = ordinal++;
        if (indexing) {
            unsigned char hash[CC_SHA256_DIGEST_LENGTH];
            CC_SHA256(line,(CC_LONG)n,hash);
            [hashes appendBytes:hash length:sizeof(hash)];
        } else if (!matchesRowHash(_rowHashes,rowIndex,line,n)) {
            _failure = sourceChanged;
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
        if (indexing && matches) {
            if (!previousSelected || [s[@"gap_us"] unsignedLongLongValue] || t <= last || t-last > 1000000 ||
                [s[@"seq"] unsignedLongLongValue] != [prev[@"seq"] unsignedLongLongValue]+1) {
                battery.valid = NO;
                batteryStart = MAX(_start+from,t-MIN(t,[s[@"span_us"] unsignedLongLongValue]));
            }
            addBatteryReading(&battery,s,t,batteryStart);
        }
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
            [index addObject:@{@"offset":@(offset),@"segment":@(segment),@"boundary":@(boundary),@"previous":@(previousOffset),
                               @"ordinal":@(rowIndex),@"previousOrdinal":@(previousOrdinal)}];
        NSDictionary *prior = prev;
        last = t;
        prev = s;
        previousOffset = offset;
        previousOrdinal = rowIndex;
        previousSelected = matches;
        count++;
        if (!matches) continue;
        selected++;
        if (handler && !handler(s,t-_start,segment)) { _failure = @"已停止读取样本"; break; }
        NSDictionary *p = EPPoint(s,prior,_start,boundary,segment,_selection);
        if (indexing) {
            if (p[@"slow"] || p[@"reported"]) {
                measured++;
                slow += [p[@"jank"] unsignedIntegerValue];
                missed += [p[@"missed"] unsignedLongLongValue];
            }
            collectPoint(totals,p,selected-1);
            NSString *reason = p[@"cycles_reason"];
            if (reason) cyclesMissing[reason] = @([cyclesMissing[reason] unsignedIntegerValue]+1);
            if ([p[@"gpu_pct_adjusted"] boolValue]) adjusted++;
        }
        if (points.count >= pageSize) continue;
        NSMutableDictionary *point = [p mutableCopy];
        if (s[@"cpu_ranking"]) point[@"cpu_ranking"] = s[@"cpu_ranking"];
        point[@"offset"] = @(offset);
        point[@"ordinal"] = @(rowIndex);
        point[@"row_bytes"] = @(n);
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
    if (!_failure && ![self sourceMatchesFile:file]) _failure = sourceChanged;
    fclose(file);
    if (_failure) return;
    _events = events;
    _targetEvents = targetEvents;
    _recoveries = recoveries;
    _foregroundEvents = foregroundEvents;
    _points = points;
    if (indexing) {
        _rowHashes = hashes;
        _sourceDigest = _footer[@"sha256"] ?: digest(sha);
        _index = index;
        _pages = index.count;
        _targets = [catalog.allValues sortedArrayUsingDescriptors:@[
            [NSSortDescriptor sortDescriptorWithKey:@"bundle" ascending:YES],
            [NSSortDescriptor sortDescriptorWithKey:@"pid" ascending:YES]]];
        NSMutableDictionary *frames = [NSMutableDictionary dictionary];
        NSMutableDictionary *means = [NSMutableDictionary dictionary];
        NSDictionary *statistics = statisticsBySource(totals);
        for (NSString *key in totals) {
            if (!statistics[key][@"fps"]) continue;
            frames[key] = [totals[key] reportWithTarget:_selection[@"target_fps"]];
            means[EPSource(@{@"fps_source":key})] = frames[key][@"fps"];
        }
        NSMutableDictionary *summary = [@{@"samples":@(count),@"selected_samples":@(selected),@"selection":_selection,@"frames":frames,
                     @"stability":statistics,
                     @"segments":@(segment),@"lost":@(lost),@"gaps":@(gaps),@"end_reason":endReason,@"mean_fps":means,
                     @"slow":measured ? @(slow) : NSNull.null,@"missed":measured ? @(missed) : NSNull.null,@"measured":@(measured),
                     @"cycles_missing":cyclesMissing,@"gpu_pct_adjusted":@(adjusted),
                     @"duration_us":_footer[@"duration_us"] ?: @(last ? last-_start : 0)} mutableCopy];
        summary[@"battery_coverage_us"] = @(battery.coverage);
        if (battery.coverage && isfinite(battery.weighted)) summary[@"mean_battery_mw"] = @(battery.weighted/battery.coverage);
        _summary = summary.copy;
    }
}
@end
