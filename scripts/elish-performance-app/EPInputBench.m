#import "EPInputBench.h"
#import "EP.h"
#import <CommonCrypto/CommonDigest.h>
#import <Metal/Metal.h>
#import <mach/mach_time.h>
#import <math.h>
#import <stdatomic.h>
#import <stdbool.h>
#import <unistd.h>

enum {
    EPBlockBytes = 64 * 1024,
    EPPeriodUS = 20000,
    EPCopyBytes = 4 * 1024 * 1024,
    EPBatchesPerSecond = 60,
    EPInFlightLimit = 2,
    EPInputLimit = 65536,
    EPGapUS = 25000,
    EPTrailLength = 160
};

@interface EPBenchLoad : NSObject
@property(nonatomic, readonly) uint64_t started, deadline;
@property(nonatomic, readonly) NSUInteger workers, duty, copies, seconds;
@property(nonatomic, readonly) BOOL stopping;
- (instancetype)initWithWorkers:(NSUInteger)workers duty:(NSUInteger)duty copies:(NSUInteger)copies seconds:(NSUInteger)seconds;
- (void)start:(void (^)(NSDictionary *result))completion;
- (void)stop:(NSString *)reason;
- (NSDictionary *)counters;
@end

@implementation EPBenchLoad {
    atomic_bool _stop;
    atomic_uint_fast64_t _blocks, _submitted, _completed, _skipped;
    atomic_uint_fast64_t _lateWakeups, _saturated, _completionUS, _commitUS;
    atomic_uint_fast64_t _measuredBatches, _executionNS;
    uint64_t _stopped;
    NSString *_reason;
}

- (instancetype)initWithWorkers:(NSUInteger)workers duty:(NSUInteger)duty copies:(NSUInteger)copies seconds:(NSUInteger)seconds {
    if ((self = [super init])) {
        _workers = workers;
        _duty = duty;
        _copies = copies;
        _seconds = seconds;
        atomic_init(&_stop, false);
        atomic_init(&_blocks, 0);
        atomic_init(&_submitted, 0);
        atomic_init(&_completed, 0);
        atomic_init(&_skipped, 0);
        atomic_init(&_lateWakeups, 0);
        atomic_init(&_saturated, 0);
        atomic_init(&_completionUS, 0);
        atomic_init(&_commitUS, 0);
        atomic_init(&_measuredBatches, 0);
        atomic_init(&_executionNS, 0);
    }
    return self;
}

- (BOOL)stopping { return atomic_load(&_stop); }

- (void)stop:(NSString *)reason {
    @synchronized (self) {
        if (atomic_exchange(&_stop, true)) return;
        _stopped = EPUptime();
        _reason = [reason copy];
    }
}

- (BOOL)canContinue {
    if (self.stopping) return NO;
    if (NSProcessInfo.processInfo.thermalState >= NSProcessInfoThermalStateSerious) [self stop:@"系统温度过高"];
    if (EPUptime() >= _deadline) [self stop:@"已到设定时长"];
    return !self.stopping;
}

- (void)cpuWork {
    static const unsigned char input[EPBlockBytes] = {0};
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    const uint64_t active = EPPeriodUS * _duty / 100;
    while ([self canContinue]) {
        uint64_t start = EPUptime();
        uint64_t until = MIN(start + active, _deadline);
        while (!atomic_load(&_stop) && EPUptime() < until) {
            CC_SHA256(input, EPBlockBytes, digest);
            atomic_fetch_add_explicit(&_blocks, 1, memory_order_relaxed);
        }
        uint64_t next = MIN(start + EPPeriodUS, _deadline);
        uint64_t now = EPUptime();
        if (next > now && !self.stopping) usleep((useconds_t)(next-now));
    }
}

- (void)gpuWork:(dispatch_group_t)group {
    if (![self canContinue]) return;
    id<MTLDevice> device = MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue> queue = [device newCommandQueueWithMaxCommandBufferCount:EPInFlightLimit];
    id<MTLBuffer> sources[EPInFlightLimit], destinations[EPInFlightLimit];
    dispatch_semaphore_t permits[EPInFlightLimit];
    for (NSUInteger i=0; i<EPInFlightLimit; ++i) {
        sources[i] = [device newBufferWithLength:EPCopyBytes options:MTLResourceStorageModePrivate];
        destinations[i] = [device newBufferWithLength:EPCopyBytes options:MTLResourceStorageModePrivate];
        if (!queue || !sources[i] || !destinations[i]) {
            [self stop:@"Metal 队列或缓冲区不可用"];
            return;
        }
        permits[i] = dispatch_semaphore_create(1);
    }
    mach_timebase_info_data_t timebase;
    if (mach_timebase_info(&timebase) != KERN_SUCCESS || !timebase.numer) {
        [self stop:@"GPU 负载时钟不可用"];
        return;
    }
    uint64_t index = 0;
    while ([self canContinue]) {
        uint64_t now = EPUptime();
        uint64_t next = _started + index*1000000/EPBatchesPerSecond;
        if (now < next) {
            uint64_t ticks = (next-now)*1000*timebase.denom/timebase.numer;
            mach_wait_until(mach_absolute_time()+ticks);
            continue;
        }
        if (now >= _deadline) {
            [self stop:@"已到设定时长"];
            break;
        }
        uint64_t missed = (now-next)*EPBatchesPerSecond/1000000;
        index += missed+1;
        atomic_fetch_add(&_skipped, missed);
        atomic_fetch_add(&_lateWakeups, missed);
        uint64_t limit = MIN(_deadline, _started+index*1000000/EPBatchesPerSecond);
        int64_t waitNS = (int64_t)(limit-MIN(limit,now))*1000;
        uint64_t batch = atomic_load(&_submitted);
        NSUInteger position = batch%EPInFlightLimit;
        dispatch_semaphore_t slot = permits[position];
        if (dispatch_semaphore_wait(slot, dispatch_time(DISPATCH_TIME_NOW,waitNS))) {
            atomic_fetch_add(&_skipped, 1);
            atomic_fetch_add(&_saturated, 1);
            continue;
        }
        @autoreleasepool {
            id<MTLCommandBuffer> command = [queue commandBuffer];
            id<MTLBlitCommandEncoder> blit = [command blitCommandEncoder];
            if (!blit) {
                dispatch_semaphore_signal(slot);
                [self stop:@"Metal 无法创建复制命令"];
                return;
            }
            id<MTLBuffer> first = sources[position], second = destinations[position];
            if (batch < EPInFlightLimit) [blit fillBuffer:first range:NSMakeRange(0, EPCopyBytes) value:0x5a];
            for (NSUInteger i = 0; i < _copies; i++) {
                [blit copyFromBuffer:i%2 ? second : first sourceOffset:0
                            toBuffer:i%2 ? first : second destinationOffset:0 size:EPCopyBytes];
            }
            [blit endEncoding];
            if (![self canContinue]) {
                dispatch_semaphore_signal(slot);
                return;
            }
            dispatch_group_enter(group);
            uint64_t submitted = EPUptime();
            [command addCompletedHandler:^(id<MTLCommandBuffer> completed) {
                atomic_fetch_add(&self->_completionUS,EPUptime()-submitted);
                if (completed.status == MTLCommandBufferStatusCompleted) {
                    atomic_fetch_add(&self->_completed, 1);
                    double start = completed.GPUStartTime, end = completed.GPUEndTime;
                    if (start > 0 && end > start && isfinite(end)) {
                        atomic_fetch_add(&self->_executionNS,(uint64_t)llround((end-start)*1e9));
                        atomic_fetch_add(&self->_measuredBatches,1);
                    }
                } else [self stop:@"Metal 复制失败"];
                dispatch_semaphore_signal(slot);
                dispatch_group_leave(group);
            }];
            atomic_fetch_add(&_submitted, 1);
            [command commit];
            atomic_fetch_add(&_commitUS,EPUptime()-submitted);
        }
    }
}

- (NSDictionary *)counters {
    return @{@"uptime_us":@(EPUptime()), @"cpu_blocks":@(atomic_load(&_blocks)),
             @"gpu_submitted":@(atomic_load(&_submitted)), @"gpu_completed":@(atomic_load(&_completed)),
             @"gpu_skipped":@(atomic_load(&_skipped)), @"gpu_late_periods":@(atomic_load(&_lateWakeups)),
             @"gpu_queue_timeouts":@(atomic_load(&_saturated)), @"gpu_commit_total_us":@(atomic_load(&_commitUS)),
             @"gpu_measured_batches":@(atomic_load(&_measuredBatches)),@"gpu_execution_total_ns":@(atomic_load(&_executionNS)),
             @"gpu_callback_total_us":@(atomic_load(&_completionUS))};
}

- (void)start:(void (^)(NSDictionary *result))completion {
    _started = EPUptime();
    _deadline = _started + _seconds * 1000000;
    dispatch_group_t group = dispatch_group_create();
    dispatch_queue_t work = dispatch_get_global_queue(QOS_CLASS_UTILITY, 0);
    if (_copies) dispatch_group_async(group,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
        @autoreleasepool { [self gpuWork:group]; }
    });
    for (NSUInteger i = 0; i < _workers; i++) {
        dispatch_group_async(group, work, ^{ @autoreleasepool { [self cpuWork]; } });
    }
    dispatch_group_notify(group, dispatch_get_main_queue(), ^{
        NSDictionary *result;
        @synchronized (self) {
            result = @{@"start_us":@(self->_started), @"stop_requested_us":@(self->_stopped),
                       @"requested_seconds":@(self->_seconds), @"stop_reason":self->_reason,
                       @"cpu_workers":@(self->_workers), @"cpu_duty_pct":@(self->_workers ? self->_duty : 0),
                       @"cpu_period_us":@(EPPeriodUS), @"sha256_block_bytes":@(EPBlockBytes),
                       @"gpu_copy_bytes":@(EPCopyBytes), @"gpu_copies_per_batch":@(self->_copies),
                       @"gpu_target_batches_per_second":@(self->_copies ? EPBatchesPerSecond : 0),
                       @"final":self.counters};
        }
        completion(result);
    });
}
@end

typedef struct {
    uint64_t touchUS, callbackUS, uptimeUS;
    int64_t intervalUS, eventIntervalUS, delayUS;
    uint32_t contact, callback;
    float x, y, width, height, scale;
    uint8_t phase, coalesced;
} EPInputSample;

typedef struct {
    uint64_t count, sum, maximum, gaps;
} EPInputStats;

static void recordValue(EPInputStats *stats, int64_t value) {
    if (value < 0) return;
    stats->count++;
    stats->sum += (uint64_t)value;
    stats->maximum = MAX(stats->maximum, (uint64_t)value);
    if (value >= EPGapUS) stats->gaps++;
}

static NSDictionary *statValues(EPInputStats stats) {
    if (!stats.count) return @{@"count":@0};
    return @{@"count":@(stats.count), @"mean_us":@((double)stats.sum/stats.count), @"max_us":@(stats.maximum),
             @"at_least_threshold":@(stats.gaps)};
}

static NSString *meanText(EPInputStats stats) {
    if (!stats.count) return @"—";
    return [NSString stringWithFormat:@"%.2f ms", stats.sum / (1000.0 * stats.count)];
}

static NSString *maxText(EPInputStats stats) {
    return stats.count ? [NSString stringWithFormat:@"最长 %.2f ms", stats.maximum / 1000.0] : @"等待滑动";
}

@interface EPContact : NSObject
@property(nonatomic) uint32_t number;
@property(nonatomic) uint64_t lastMove, lastEvent;
- (instancetype)initWithNumber:(uint32_t)number inView:(UIView *)view;
- (void)addPoint:(CGPoint)point;
- (void)display:(BOOL)active;
- (void)remove;
@end

@implementation EPContact {
    CGPoint _points[EPTrailLength];
    NSUInteger _count;
    CAShapeLayer *_line;
    UILabel *_marker;
}
- (instancetype)initWithNumber:(uint32_t)number inView:(UIView *)view {
    if ((self = [super init])) {
        _number = number;
        UIColor *color = [UIColor colorWithHue:fmod((number-1)*.618+.57, 1) saturation:.64 brightness:1 alpha:1];
        _line = [CAShapeLayer layer];
        _line.frame = view.bounds;
        _line.lineWidth = 3;
        _line.lineCap = kCALineCapRound;
        _line.lineJoin = kCALineJoinRound;
        _line.strokeColor = color.CGColor;
        _line.fillColor = nil;
        [view.layer addSublayer:_line];
        _marker = [[UILabel alloc] initWithFrame:CGRectMake(0, 0, 36, 36)];
        _marker.layer.cornerRadius = 18;
        _marker.clipsToBounds = YES;
        _marker.textAlignment = NSTextAlignmentCenter;
        _marker.font = [EPTheme mono:15 weight:UIFontWeightBold];
        _marker.adjustsFontSizeToFitWidth = YES;
        _marker.backgroundColor = color;
        _marker.textColor = EPTheme.background;
        _marker.text = [NSString stringWithFormat:@"%u", number];
        [view addSubview:_marker];
    }
    return self;
}
- (void)addPoint:(CGPoint)point {
    _points[_count++ % EPTrailLength] = point;
}
- (void)display:(BOOL)active {
    if (!_count) return;
    NSUInteger start = _count > EPTrailLength ? _count-EPTrailLength : 0;
    CGMutablePathRef path = CGPathCreateMutable();
    CGPoint initial = _points[start % EPTrailLength];
    CGPathMoveToPoint(path, NULL, initial.x, initial.y);
    for (NSUInteger i = start+1; i < _count; i++) {
        CGPoint point = _points[i % EPTrailLength];
        CGPathAddLineToPoint(path, NULL, point.x, point.y);
    }
    _line.path = path;
    CGPathRelease(path);
    _marker.center = _points[(_count-1) % EPTrailLength];
    if (!active) {
        [_marker removeFromSuperview];
        _line.opacity = .35;
    }
}
- (void)remove {
    [_line removeFromSuperlayer];
    [_marker removeFromSuperview];
}
@end

@interface EPInputSurface : UIView
@property(nonatomic, copy) void (^limitReached)(void);
@property(nonatomic, readonly) NSData *records;
@property(nonatomic, readonly) NSUInteger count;
- (void)interrupt;
- (void)clear;
- (NSDictionary *)summary;
- (NSDictionary *)measureBetween:(uint64_t)start and:(uint64_t)end;
- (void)updateTiles:(NSArray<EPStatTile *> *)tiles;
@end

@implementation EPInputSurface {
    NSMapTable<UITouch *, EPContact *> *_contacts;
    NSMutableArray<EPContact *> *_finished;
    NSMutableData *_rows;
    UILabel *_prompt;
    CAShapeLayer *_grid;
    uint32_t _starts, _ends, _cancelled, _interrupted, _calls, _merged, _invalidDelay, _nonIncreasing;
    NSUInteger _peak;
    EPInputStats _interval, _eventInterval, _delay;
}

- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        self.multipleTouchEnabled = YES;
        self.backgroundColor = EPTheme.card;
        self.clipsToBounds = YES;
        self.layer.cornerCurve = kCACornerCurveContinuous;
        self.layer.cornerRadius = 20;
        _grid = [CAShapeLayer layer];
        _grid.strokeColor = EPTheme.divider.CGColor;
        _grid.lineWidth = .5;
        [self.layer addSublayer:_grid];
        _prompt = [UILabel new];
        _prompt.textColor = EPTheme.subtext;
        _prompt.font = [EPTheme font:17 weight:UIFontWeightMedium];
        _prompt.textAlignment = NSTextAlignmentCenter;
        _prompt.numberOfLines = 0;
        [self addSubview:_prompt];
        _contacts = [NSMapTable mapTableWithKeyOptions:NSPointerFunctionsObjectPointerPersonality | NSPointerFunctionsStrongMemory
                                          valueOptions:NSPointerFunctionsStrongMemory];
        _finished = [NSMutableArray array];
        _rows = [NSMutableData data];
        [self clear];
    }
    return self;
}

- (void)layoutSubviews {
    [super layoutSubviews];
    if (CGRectEqualToRect(_grid.frame, self.bounds)) return;
    [self interrupt];
    _grid.frame = self.bounds;
    _prompt.frame = CGRectInset(self.bounds, 16, 8);
    UIBezierPath *path = [UIBezierPath bezierPath];
    CGSize size = self.bounds.size;
    for (CGFloat x = fmod(size.width/2, 48); x < size.width; x += 48) {
        [path moveToPoint:CGPointMake(x, 0)];
        [path addLineToPoint:CGPointMake(x, size.height)];
    }
    for (CGFloat y = fmod(size.height/2, 48); y < size.height; y += 48) {
        [path moveToPoint:CGPointMake(0, y)];
        [path addLineToPoint:CGPointMake(size.width, y)];
    }
    _grid.path = path.CGPath;
}

- (NSUInteger)count { return _rows.length/sizeof(EPInputSample); }
- (NSData *)records { return [_rows copy]; }

- (void)interrupt {
    _interrupted += (uint32_t)_contacts.count;
    for (EPContact *contact in _contacts.objectEnumerator) [contact remove];
    [_contacts removeAllObjects];
    for (EPContact *contact in _finished) [contact remove];
    [_finished removeAllObjects];
    _prompt.hidden = NO;
    _prompt.text = self.count == EPInputLimit ? @"已记录 65536 个样本，请导出或清空" : @"用一根或多根手指在此滑动";
}

- (void)clear {
    _rows.length = 0;
    [self interrupt];
    _starts = _ends = _cancelled = _interrupted = _calls = _merged = _nonIncreasing = _invalidDelay = 0;
    _peak = 0;
    _interval = _eventInterval = _delay = (EPInputStats){0};
}

- (void)append:(UITouch *)touch contact:(EPContact *)contact callback:(uint64_t)callback
        uptime:(uint64_t)uptime coalesced:(BOOL)extra {
    CGPoint p = [touch preciseLocationInView:self];
    uint64_t stamp = (uint64_t)llround(touch.timestamp * 1e6);
    EPInputSample row = {.touchUS=stamp, .callbackUS=callback, .uptimeUS=uptime, .contact=contact.number,
                         .callback=_calls, .x=p.x, .y=p.y, .width=self.bounds.size.width, .height=self.bounds.size.height,
                         .scale=self.window.screen.scale, .phase=(uint8_t)touch.phase, .coalesced=extra,
                         .intervalUS=-1, .eventIntervalUS=-1, .delayUS=-1};
    if (touch.phase == UITouchPhaseMoved) {
        if (contact.lastMove && stamp > contact.lastMove) row.intervalUS = (int64_t)(stamp-contact.lastMove);
        if (stamp <= contact.lastMove) _nonIncreasing++;
        contact.lastMove = MAX(contact.lastMove, stamp);
        recordValue(&_interval, row.intervalUS);
        if (extra) {
            _merged++;
        } else {
            if (contact.lastEvent && stamp > contact.lastEvent) row.eventIntervalUS = (int64_t)(stamp-contact.lastEvent);
            contact.lastEvent = MAX(contact.lastEvent, stamp);
            recordValue(&_eventInterval, row.eventIntervalUS);
            if (callback >= stamp) row.delayUS = (int64_t)(callback-stamp);
            else _invalidDelay++;
            recordValue(&_delay, row.delayUS);
        }
    }
    [_rows appendBytes:&row length:sizeof(row)];
    [contact addPoint:p];
}

- (void)receive:(NSSet<UITouch *> *)touches event:(UIEvent *)event {
    uint64_t callback = (uint64_t)llround(NSProcessInfo.processInfo.systemUptime * 1e6);
    uint64_t uptime = EPUptime();
    if (self.count == EPInputLimit) return;
    BOOL counted = NO;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    for (UITouch *touch in touches) {
        if (touch.type != UITouchTypeDirect || touch.phase == UITouchPhaseStationary) continue;
        if (touch.phase == UITouchPhaseBegan) {
            EPContact *created = [[EPContact alloc] initWithNumber:++_starts inView:self];
            [_contacts setObject:created forKey:touch];
            _peak = MAX(_peak, _contacts.count);
            _prompt.hidden = YES;
        }
        EPContact *contact = [_contacts objectForKey:touch];
        if (!contact) continue;
        if (!counted) {
            _calls++;
            counted = YES;
        }
        if (touch.phase == UITouchPhaseMoved) {
            // UIKit 合并数组包含主触点的副本，原始事件只记录一次。
            for (UITouch *sample in [event coalescedTouchesForTouch:touch]) {
                if (sample.phase != UITouchPhaseMoved || sample.timestamp >= touch.timestamp ||
                    (uint64_t)llround(sample.timestamp*1e6) <= contact.lastMove) continue;
                if (self.count+1 >= EPInputLimit) break;
                [self append:sample contact:contact callback:callback uptime:uptime coalesced:YES];
            }
        }
        [self append:touch contact:contact callback:callback uptime:uptime coalesced:NO];
        BOOL finished = touch.phase == UITouchPhaseEnded || touch.phase == UITouchPhaseCancelled;
        [contact display:!finished];
        if (finished) {
            if (touch.phase == UITouchPhaseEnded) _ends++;
            else _cancelled++;
            [_contacts removeObjectForKey:touch];
            [_finished addObject:contact];
            if (_finished.count > 10) {
                [_finished.firstObject remove];
                [_finished removeObjectAtIndex:0];
            }
        }
        if (self.count == EPInputLimit) {
            [self interrupt];
            if (self.limitReached) self.limitReached();
            break;
        }
    }
    [CATransaction commit];
}

- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event { [self receive:touches event:event]; }
- (void)touchesMoved:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event { [self receive:touches event:event]; }
- (void)touchesEnded:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event { [self receive:touches event:event]; }
- (void)touchesCancelled:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event { [self receive:touches event:event]; }

- (NSDictionary *)summary {
    return @{@"samples":@(self.count), @"sample_limit":@(EPInputLimit), @"limit_reached":@(self.count == EPInputLimit),
             @"callbacks":@(_calls), @"coalesced_moves":@(_merged), @"began":@(_starts), @"ended":@(_ends),
             @"cancelled":@(_cancelled), @"interrupted":@(_interrupted), @"active":@(_contacts.count), @"peak":@(_peak),
             @"non_increasing_moves":@(_nonIncreasing), @"negative_delays":@(_invalidDelay), @"threshold_us":@(EPGapUS),
             @"move_sample_interval":statValues(_interval), @"move_event_interval":statValues(_eventInterval),
             @"move_dispatch_delay":statValues(_delay)};
}

- (NSDictionary *)measureBetween:(uint64_t)start and:(uint64_t)end {
    const EPInputSample *rows = _rows.bytes;
    NSMutableArray<NSNumber *> *delays = [NSMutableArray array];
    EPInputStats latency = {}, gaps = {};
    NSUInteger contacts = 0, samples = 0;
    for (NSUInteger i=0; i<self.count; i++) {
        const EPInputSample *row = rows+i;
        if (row->uptimeUS < start || row->uptimeUS >= end) continue;
        samples++;
        if (row->phase == UITouchPhaseBegan) contacts++;
        if (row->delayUS < 0) continue;
        [delays addObject:@(row->delayUS)];
        recordValue(&latency,row->delayUS);
        if (row->eventIntervalUS >= 0 && (uint64_t)row->eventIntervalUS <= row->uptimeUS-start)
            recordValue(&gaps,row->eventIntervalUS);
    }
    NSMutableDictionary *summary = [@{@"samples":@(samples),@"contacts":@(contacts),
        @"dispatch":statValues(latency),@"interval":statValues(gaps)} mutableCopy];
    if (delays.count) {
        [delays sortUsingSelector:@selector(compare:)];
        summary[@"p95_us"] = delays[(delays.count*95-1)/100];
        summary[@"p99_us"] = delays[(delays.count*99-1)/100];
    }
    return summary;
}

- (void)updateTiles:(NSArray<EPStatTile *> *)tiles {
    [tiles[0] setValue:[NSString stringWithFormat:@"%lu 指", (unsigned long)_contacts.count]
                detail:[NSString stringWithFormat:@"峰值 %lu 指 · %lu 个样本", (unsigned long)_peak, (unsigned long)self.count]
                  tint:EPTheme.accent];
    [tiles[1] setValue:meanText(_eventInterval) detail:maxText(_eventInterval) tint:EPTheme.text];
    [tiles[2] setValue:meanText(_delay) detail:maxText(_delay) tint:EPTheme.good];
    [tiles[3] setValue:[NSString stringWithFormat:@"%llu 次", (unsigned long long)_eventInterval.gaps]
                detail:[NSString stringWithFormat:@"含合并样本 %llu 次", (unsigned long long)_interval.gaps]
                  tint:_eventInterval.gaps ? EPTheme.warn : EPTheme.text];
}
@end

static BOOL appendJSON(NSMutableData *output, NSDictionary *row, NSError **error) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:row options:0 error:error];
    if (!data) return NO;
    [output appendData:data];
    [output appendBytes:"\n" length:1];
    return YES;
}

static id measuredUS(int64_t value) {
    return value < 0 ? NSNull.null : @(value);
}

static NSURL *writeInput(NSData *records, NSDictionary *summary, NSArray *runs, NSError **error) {
    NSFileManager *files = NSFileManager.defaultManager;
    NSURL *cache = [files URLForDirectory:NSCachesDirectory inDomain:NSUserDomainMask appropriateForURL:nil
                                 create:YES error:error];
    if (!cache) return nil;
    NSString *name = [NSString stringWithFormat:@"Touch-%@.jsonl", NSUUID.UUID.UUIDString];
    NSURL *url = [cache URLByAppendingPathComponent:name];
    NSMutableData *output = [NSMutableData data];
    NSDictionary *header = @{@"record":@"header", @"format":@"elish.uikit.touch", @"version":@1,
        @"event_clock":@"UITouch.timestamp", @"callback_clock":@"NSProcessInfo.systemUptime",
        @"uptime_clock":@"CLOCK_UPTIME_RAW", @"coordinates":@"view_points_top_left",
        @"summary":summary, @"load_runs":runs,
        @"columns":@[@"contact", @"callback", @"phase", @"coalesced", @"touch_us", @"callback_us", @"uptime_us",
                     @"x_pt", @"y_pt", @"width_pt", @"height_pt", @"scale", @"sample_interval_us",
                     @"event_interval_us", @"dispatch_delay_us"]};
    if (!appendJSON(output, header, error)) return nil;
    NSDictionary *phases = @{@(UITouchPhaseBegan):@"began", @(UITouchPhaseMoved):@"moved",
                             @(UITouchPhaseEnded):@"ended", @(UITouchPhaseCancelled):@"cancelled"};
    const EPInputSample *points = records.bytes;
    NSUInteger count = records.length/sizeof(*points);
    for (NSUInteger start = 0; start < count; start += 256) {
        @autoreleasepool {
            NSMutableArray *rows = [NSMutableArray arrayWithCapacity:256];
            for (NSUInteger i = start; i < MIN(start+256, count); i++) {
                EPInputSample p = points[i];
                [rows addObject:@[@(p.contact), @(p.callback), phases[@(p.phase)], @(p.coalesced != 0),
                                  @(p.touchUS), @(p.callbackUS), @(p.uptimeUS), @(p.x), @(p.y),
                                  @(p.width), @(p.height), @(p.scale), measuredUS(p.intervalUS),
                                  measuredUS(p.eventIntervalUS), measuredUS(p.delayUS)]];
            }
            if (!appendJSON(output, @{@"record":@"touches", @"rows":rows}, error)) return nil;
        }
    }
    if (![output writeToURL:url options:NSDataWritingAtomic error:error]) return nil;
    return url;
}

static UIStackView *benchRow(NSArray<UIView *> *items) {
    UIStackView *row = [[UIStackView alloc] initWithArrangedSubviews:items];
    row.distribution = UIStackViewDistributionFillEqually;
    row.spacing = 10;
    return row;
}

static UILabel *benchNote(UIColor *color) {
    UILabel *label = [UILabel new];
    label.font = [EPTheme mono:14 weight:UIFontWeightMedium];
    label.textColor = color;
    label.adjustsFontSizeToFitWidth = YES;
    label.minimumScaleFactor = .68;
    return label;
}

static NSDictionary *powerWindow(NSArray *values, uint64_t start, uint64_t end) {
    uint64_t last = 0, timestamp = 0, covered = 0, updates = 0;
    double energy = 0, previous = 0;
    for (NSDictionary *sample in values) {
        uint64_t time = [sample[@"t_us"] unsignedLongLongValue];
        if (time < start || time > end) continue;
        uint64_t stamp = [sample[@"battery_update_s"] unsignedLongLongValue];
        if (!sample[@"power_mw"] || [sample[@"battery_external"] boolValue] || !stamp) {
            last = timestamp = 0;
            continue;
        }
        if (last && time > last && time-last <= 1000000 && stamp >= timestamp) {
            energy += previous*(time-last);
            covered += time-last;
        }
        if (stamp != timestamp) updates++;
        timestamp = stamp;
        previous = [sample[@"power_mw"] doubleValue];
        last = time;
    }
    NSMutableDictionary *result = [@{@"updates":@(updates),@"coverage_us":@(covered)} mutableCopy];
    if (updates >= 2 && covered) result[@"mean_mw"] = @(energy/covered);
    return result;
}

static NSString *intervalText(NSDictionary *window) {
    NSDictionary *stats = window[@"dispatch"];
    NSString *heading = [NSString stringWithFormat:@"%@ 次按下    %@ 个触点样本",window[@"contacts"],window[@"samples"]];
    if (![stats[@"count"] unsignedIntegerValue]) return heading;
    return [heading stringByAppendingFormat:@"\n派发延时    平均 %.2f ms    P95 %.2f ms    P99 %.2f ms    最长 %.2f ms\n事件间隔达到 25 ms    %@ 次",
         [stats[@"mean_us"] doubleValue]/1000.,[window[@"p95_us"] doubleValue]/1000.,[window[@"p99_us"] doubleValue]/1000.,
         [stats[@"max_us"] doubleValue]/1000.,window[@"interval"][@"at_least_threshold"] ?: @0];
}

@interface EPBenchHistory : UITableViewController
@property(nonatomic,copy) NSArray<NSDictionary *> *records;
@end

@implementation EPBenchHistory
- (void)viewDidLoad {
    [super viewDidLoad];
    self.tableView.backgroundColor = EPTheme.background;
    self.title = @"负载记录";
}
- (NSInteger)numberOfSectionsInTableView:(UITableView *)tableView {
    (void)tableView;
    return _records.count;
}
- (NSInteger)tableView:(UITableView *)tableView numberOfRowsInSection:(NSInteger)section {
    (void)tableView; (void)section;
    return 4;
}
- (NSString *)tableView:(UITableView *)tableView titleForHeaderInSection:(NSInteger)section {
    (void)tableView;
    NSDictionary *run = _records[section];
    NSDate *date = [NSDate dateWithTimeIntervalSince1970:[run[@"date"] doubleValue]];
    return [NSString stringWithFormat:@"%@    ·    %@",[NSDateFormatter localizedStringFromDate:date dateStyle:NSDateFormatterShortStyle timeStyle:NSDateFormatterMediumStyle],run[@"stop_reason"]];
}
- (UITableViewCell *)tableView:(UITableView *)tableView cellForRowAtIndexPath:(NSIndexPath *)path {
    UITableViewCell *cell = [tableView dequeueReusableCellWithIdentifier:@"result"] ?: [[UITableViewCell alloc] initWithStyle:UITableViewCellStyleDefault reuseIdentifier:@"result"];
    NSDictionary *run = _records[path.section], *final = run[@"final"];
    UIListContentConfiguration *content = UIListContentConfiguration.subtitleCellConfiguration;
    content.text = @[@"实际负载",@"负载前 30 秒",@"负载期间",@"整机放电功率"][path.row];
    content.secondaryTextProperties.color = EPTheme.subtext;
    content.secondaryTextProperties.numberOfLines = 0;
    if (path.row == 0) {
        double seconds = ([run[@"stop_requested_us"] doubleValue]-[run[@"start_us"] doubleValue])/1e6;
        NSMutableString *text = [NSMutableString stringWithFormat:@"持续 %.2f 秒    CPU %@ 线程 × %@%%    SHA-256 %@ 次",seconds,run[@"cpu_workers"],run[@"cpu_duty_pct"],final[@"cpu_blocks"]];
        if ([run[@"gpu_copies_per_batch"] intValue]) {
            double count = [final[@"gpu_completed"] doubleValue];
            [text appendFormat:@"\nGPU 每批 %d MiB    完成 %@ 批    跳过 %@ 批",[run[@"gpu_copies_per_batch"] intValue]*4,final[@"gpu_completed"],final[@"gpu_skipped"]];
            [text appendFormat:@"\n调度迟到 %@ 批    队列等待超时 %@ 批",final[@"gpu_late_periods"],final[@"gpu_queue_timeouts"]];
            if (count && seconds > 0) [text appendFormat:@"\n平均 %.1f 批/秒    提交 %.2f ms    提交至回调 %.2f ms",count/seconds,
                [final[@"gpu_commit_total_us"] doubleValue]/count/1000.,[final[@"gpu_callback_total_us"] doubleValue]/count/1000.];
            double measured = [final[@"gpu_measured_batches"] doubleValue];
            if (measured) [text appendFormat:@"\nGPU 平均执行 %.3f ms    有效 %.0f 批",[final[@"gpu_execution_total_ns"] doubleValue]/measured/1e6,measured];
        }
        content.secondaryText = text;
    } else if (path.row < 3) {
        content.secondaryText = intervalText(run[path.row==1 ? @"before_touch" : @"load_touch"]);
    } else {
        NSDictionary *before = run[@"before_power"], *during = run[@"load_power"];
        NSMutableString *text = [NSMutableString stringWithFormat:@"负载前 %@    负载期间 %@",EPMetric(before,@"mean_mw",0,@" mW"),EPMetric(during,@"mean_mw",0,@" mW")];
        if (before[@"mean_mw"] && during[@"mean_mw"]) [text appendFormat:@"\n变化 %+.0f mW",[during[@"mean_mw"] doubleValue]-[before[@"mean_mw"] doubleValue]];
        [text appendFormat:@"\n放电覆盖 %.1f 秒 / %.1f 秒    各需两次电池更新",[before[@"coverage_us"] doubleValue]/1e6,[during[@"coverage_us"] doubleValue]/1e6];
        content.secondaryText = text;
    }
    cell.contentConfiguration = content;
    cell.selectionStyle = UITableViewCellSelectionStyleNone;
    cell.backgroundColor = EPTheme.card;
    return cell;
}
@end

@interface EPInputBench () <UIDocumentPickerDelegate>
@end

@implementation EPInputBench {
    EPInputSurface *_surface;
    NSArray<EPStatTile *> *_tiles;
    UIStackView *_metrics, *_options, *_bottom;
    UIButton *_cpu, *_duty, *_gpu, *_duration, *_toggle;
    UIBarButtonItem *_reset, *_export, *_history;
    UILabel *_progress, *_sensors, *_units, *_explanation;
    NSTimer *_timer;
    EPClient *_client;
    EPBenchLoad *_load;
    NSMutableArray *_runs, *_observations, *_baseline;
    NSDictionary *_reading, *_beforePower, *_beforeTouch;
    uint64_t _idleStart;
    NSURL *_exportURL;
    BOOL _visible, _exporting;
}

- (UIButton *)choice:(NSString *)label titles:(NSArray<NSString *> *)titles values:(NSArray<NSNumber *> *)values
              initial:(NSUInteger)initial {
    UIButtonConfiguration *style = UIButtonConfiguration.tintedButtonConfiguration;
    style.baseBackgroundColor = EPTheme.accent;
    style.baseForegroundColor = EPTheme.text;
    style.contentInsets = NSDirectionalEdgeInsetsMake(8, 5, 8, 5);
    style.cornerStyle = UIButtonConfigurationCornerStyleLarge;
    style.title = titles[initial];
    UIButton *button = [UIButton buttonWithConfiguration:style primaryAction:nil];
    button.tag = values[initial].integerValue;
    button.accessibilityLabel = label;
    button.accessibilityValue = titles[initial];
    button.titleLabel.adjustsFontSizeToFitWidth = YES;
    [button.heightAnchor constraintGreaterThanOrEqualToConstant:44].active = YES;
    button.showsMenuAsPrimaryAction = YES;
    __weak UIButton *weakButton = button;
    __weak EPInputBench *weak = self;
    NSMutableArray *items = [NSMutableArray array];
    for (NSUInteger i = 0; i < titles.count; i++) {
        UIAction *action = [UIAction actionWithTitle:titles[i] image:nil identifier:nil handler:^(UIAction *item) {
            UIButton *sender = weakButton;
            sender.tag = values[i].integerValue;
            sender.accessibilityValue = item.title;
            UIButtonConfiguration *config = sender.configuration;
            config.title = item.title;
            sender.configuration = config;
            [weak refreshControls];
        }];
        action.state = i == initial ? UIMenuElementStateOn : UIMenuElementStateOff;
        [items addObject:action];
    }
    button.menu = [UIMenu menuWithTitle:label image:nil identifier:nil options:UIMenuOptionsSingleSelection children:items];
    return button;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"触控测试";
    self.view.backgroundColor = EPTheme.background;
    _runs = [NSMutableArray array];
    _baseline = [NSMutableArray array];
    _reset = [[UIBarButtonItem alloc] initWithTitle:@"清空" style:UIBarButtonItemStylePlain target:self action:@selector(clear)];
    _export = [[UIBarButtonItem alloc] initWithTitle:@"导出" style:UIBarButtonItemStylePlain target:self action:@selector(exportInput)];
    _history = [[UIBarButtonItem alloc] initWithTitle:@"负载记录" style:UIBarButtonItemStylePlain target:self action:@selector(history)];
    self.navigationItem.rightBarButtonItems = @[_export, _reset, _history];
    _tiles = @[[[EPStatTile alloc] initWithCaption:@"当前触点"], [[EPStatTile alloc] initWithCaption:@"平均事件间隔"],
               [[EPStatTile alloc] initWithCaption:@"平均派发延时"], [[EPStatTile alloc] initWithCaption:@"长空档 ≥ 25 ms"]];
    _metrics = benchRow(@[benchRow(@[_tiles[0], _tiles[1]]), benchRow(@[_tiles[2], _tiles[3]])]);
    _explanation = benchNote(EPTheme.subtext);
    _explanation.numberOfLines = 0;
    _explanation.text = @"按同指连续移动统计。派发延时从触点时间戳算到 UIKit 回调入口。手指停顿也会产生长空档。";
    _surface = [EPInputSurface new];
    __weak EPInputBench *weak = self;
    _surface.limitReached = ^{ [weak stopForLimit]; };
    _cpu = [self choice:@"CPU 工作线程" titles:@[@"CPU 关闭", @"CPU 1 线程", @"CPU 2 线程", @"CPU 3 线程", @"CPU 4 线程"]
                 values:@[@0, @1, @2, @3, @4] initial:0];
    _duty = [self choice:@"每线程目标占空比" titles:@[@"占空比 25%", @"占空比 50%", @"占空比 75%", @"占空比 100%"]
                  values:@[@25, @50, @75, @100] initial:1];
    _gpu = [self choice:@"GPU 每批复制量" titles:@[@"GPU 关闭", @"GPU 4 MiB", @"GPU 8 MiB", @"GPU 16 MiB", @"GPU 32 MiB"]
                 values:@[@0, @1, @2, @4, @8] initial:0];
    _duration = [self choice:@"负载时长" titles:@[@"15 秒", @"30 秒", @"60 秒", @"120 秒"]
                      values:@[@15, @30, @60, @120] initial:1];
    _options = benchRow(@[benchRow(@[_cpu, _duty]), benchRow(@[_gpu, _duration])]);
    _units = benchNote(EPTheme.subtext);
    _units.numberOfLines = 0;
    _units.text = @"CPU 每 20 ms 按占空比计算 SHA-256，每次 64 KiB。GPU 使用 Metal 复制，每秒目标 60 批，最多两批在途。";
    _progress = benchNote(EPTheme.text);
    _progress.text = @"选择 CPU 或 GPU 负载，可同时开启";
    _sensors = benchNote(EPTheme.subtext);
    _sensors.text = @"正在读取系统负载";
    UIStackView *readings = [[UIStackView alloc] initWithArrangedSubviews:@[_progress, _sensors]];
    readings.axis = UILayoutConstraintAxisVertical;
    readings.spacing = 4;
    _toggle = [UIButton buttonWithType:UIButtonTypeSystem];
    [_toggle addTarget:self action:@selector(toggleLoad) forControlEvents:UIControlEventTouchUpInside];
    [_toggle.widthAnchor constraintGreaterThanOrEqualToConstant:132].active = YES;
    [_toggle.heightAnchor constraintGreaterThanOrEqualToConstant:46].active = YES;
    [_toggle setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    _bottom = [[UIStackView alloc] initWithArrangedSubviews:@[readings, _toggle]];
    _bottom.spacing = 12;
    UIStackView *column = [[UIStackView alloc] initWithArrangedSubviews:@[_metrics, _explanation, _surface, _options, _units, _bottom]];
    column.axis = UILayoutConstraintAxisVertical;
    column.spacing = 12;
    column.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:column];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [column.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:16],
        [column.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-16],
        [column.topAnchor constraintEqualToAnchor:safe.topAnchor constant:12],
        [column.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor constant:-16]]];
    _client = [EPClient new];
    _client.update = ^(NSDictionary *state) { [weak observeSample:state[@"sample"]]; };
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    for (NSNotificationName name in @[UIApplicationWillResignActiveNotification, UIApplicationDidEnterBackgroundNotification,
                                      UISceneWillDeactivateNotification, UISceneDidEnterBackgroundNotification]) {
        [center addObserver:self selector:@selector(deactivate:) name:name object:nil];
    }
    [center addObserver:self selector:@selector(activate:) name:UISceneDidActivateNotification object:nil];
    [center addObserver:self selector:@selector(activate:) name:UIApplicationDidBecomeActiveNotification object:nil];
    [center addObserver:self selector:@selector(checkHeat:) name:NSProcessInfoThermalStateDidChangeNotification object:nil];
    [self refreshControls];
    [self refresh];
}

- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    CGFloat width = self.view.safeAreaLayoutGuide.layoutFrame.size.width;
    _metrics.axis = _options.axis = width < 630 ? UILayoutConstraintAxisVertical : UILayoutConstraintAxisHorizontal;
    _bottom.axis = width < 560 ? UILayoutConstraintAxisVertical : UILayoutConstraintAxisHorizontal;
}

- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    _visible = YES;
    [self activate:nil];
}

- (void)viewWillDisappear:(BOOL)animated {
    [super viewWillDisappear:animated];
    _visible = NO;
    [self deactivate:nil];
}

- (void)activate:(NSNotification *)note {
    (void)note;
    if (!_visible || _timer || self.view.window.windowScene.activationState != UISceneActivationStateForegroundActive) return;
    _idleStart = EPUptime();
    [_baseline removeAllObjects];
    [_client setEnabled:YES];
    __weak EPInputBench *weak = self;
    _timer = [NSTimer timerWithTimeInterval:.2 repeats:YES block:^(NSTimer *timer) {
        (void)timer;
        [weak refresh];
    }];
    [NSRunLoop.mainRunLoop addTimer:_timer forMode:NSRunLoopCommonModes];
    [self refresh];
}

- (void)deactivate:(NSNotification *)note {
    (void)note;
    [_load stop:@"页面已离开前台"];
    [_surface interrupt];
    [_timer invalidate];
    _timer = nil;
    [_client setEnabled:NO];
}

- (void)didReceiveMemoryWarning {
    [super didReceiveMemoryWarning];
    [_load stop:@"系统内存紧张"];
}

- (void)stopForLimit {
    [_load stop:@"采样已满"];
    [self refreshControls];
}

- (NSString *)heatReason {
    if (NSProcessInfo.processInfo.thermalState >= NSProcessInfoThermalStateSerious) return @"系统温度过高";
    if (EPNumber(_reading, @"temp_c", 0) >= 80) return @"芯片温度达到 80 °C";
    if (EPNumber(_reading, @"battery_temp_c", 0) >= 45) return @"电池温度达到 45 °C";
    return nil;
}

- (void)checkHeat:(NSNotification *)note {
    (void)note;
    dispatch_async(dispatch_get_main_queue(), ^{
        NSString *reason = [self heatReason];
        if (reason) [self->_load stop:reason];
    });
}

- (void)observeSample:(NSDictionary *)sample {
    if (!_timer) return;
    _reading = sample;
    NSString *reason = [self heatReason];
    if (reason) [_load stop:reason];
    _sensors.text = [NSString stringWithFormat:@"全机 CPU %@    GPU %@    芯片 %@",
                     EPMetric(sample,@"cpu_pct",1,@"%"), EPMetric(sample,@"gpu_pct",1,@"%"),
                     EPMetric(sample,@"temp_c",1,@" °C")];
    if (_load.stopping || !sample[@"t_us"]) return;
    NSMutableDictionary *reading = _load ? [_load.counters mutableCopy] : [NSMutableDictionary dictionary];
    reading[@"thermal_state"] = @(NSProcessInfo.processInfo.thermalState);
    for (NSString *key in @[@"t_us", @"cpu_pct", @"gpu_pct", @"gpu_mhz", @"temp_c", @"battery_temp_c",@"power_mw",@"battery_external",@"battery_update_s"]) {
        if (EPHas(sample,key)) reading[key] = sample[key];
    }
    if (_load) [_observations addObject:reading];
    else {
        [_baseline addObject:reading];
        if (_baseline.count > 120) [_baseline removeObjectAtIndex:0];
    }
}

- (void)refreshControls {
    BOOL idle = !_load && !_exporting;
    _cpu.enabled = _gpu.enabled = _duration.enabled = idle;
    _duty.enabled = idle && _cpu.tag > 0;
    _toggle.enabled = _load ? !_load.stopping : idle && (_cpu.tag || _gpu.tag) && _surface.count < EPInputLimit;
    UIButtonConfiguration *config = UIButtonConfiguration.filledButtonConfiguration;
    config.cornerStyle = UIButtonConfigurationCornerStyleLarge;
    config.title = _load ? (_load.stopping ? @"正在停止" : @"停止负载") : @"开始负载";
    config.baseBackgroundColor = _load ? EPTheme.bad : EPTheme.accent;
    config.baseForegroundColor = UIColor.whiteColor;
    _toggle.configuration = config;
    _export.enabled = _reset.enabled = idle && (_surface.count || _runs.count);
    _history.enabled = idle && [NSUserDefaults.standardUserDefaults arrayForKey:@"bench.history"].count;
}

- (void)refresh {
    [_surface updateTiles:_tiles];
    if (!_load) {
        _export.enabled = _reset.enabled = !_exporting && (_surface.count || _runs.count);
        return;
    }
    if (_load.stopping) {
        if (_toggle.enabled) [self refreshControls];
        return;
    }
    NSDictionary *counters = _load.counters;
    uint64_t now = [counters[@"uptime_us"] unsignedLongLongValue];
    double elapsed = MAX(1, now-_load.started)/1e6;
    double blocks = [counters[@"cpu_blocks"] doubleValue]/elapsed;
    double copied = [counters[@"gpu_completed"] doubleValue]*_load.copies*EPCopyBytes/(1024.0*1024*elapsed);
    _progress.text = [NSString stringWithFormat:@"剩余 %.0f 秒    平均 %.0f 次/s    复制 %.1f MiB/s",
                      ceil(MAX(0., _load.seconds-elapsed)), blocks, copied];
}

- (void)toggleLoad {
    if (_load) {
        [_load stop:@"手动停止"];
        [self refreshControls];
        return;
    }
    if ((!_cpu.tag && !_gpu.tag) || _exporting || !_timer || _surface.count >= EPInputLimit ||
        self.view.window.windowScene.activationState != UISceneActivationStateForegroundActive) return;
    NSString *reason = [self heatReason];
    if (reason) {
        _progress.text = reason;
        return;
    }
    _observations = [NSMutableArray array];
    uint64_t now = EPUptime(), start = MAX(_idleStart,now-MIN(now,30000000ULL));
    _beforePower = powerWindow(_baseline,start,now);
    _beforeTouch = [_surface measureBetween:start and:now];
    _load = [[EPBenchLoad alloc] initWithWorkers:_cpu.tag duty:_duty.tag copies:_gpu.tag seconds:_duration.tag];
    __weak EPInputBench *weak = self;
    [_load start:^(NSDictionary *result) { [weak finished:result]; }];
    [self refreshControls];
    [self refresh];
}

- (void)finished:(NSDictionary *)result {
    NSMutableDictionary *run = [result mutableCopy];
    uint64_t begin = [run[@"start_us"] unsignedLongLongValue], end = [run[@"stop_requested_us"] unsignedLongLongValue];
    run[@"date"] = @(NSDate.date.timeIntervalSince1970);
    run[@"before_touch"] = _beforeTouch;
    run[@"before_power"] = _beforePower;
    run[@"load_touch"] = [_surface measureBetween:begin and:end];
    run[@"load_power"] = powerWindow(_observations,begin,end);
    _idleStart = EPUptime();
    [_baseline removeAllObjects];
    NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
    NSMutableArray *history = [[defaults arrayForKey:@"bench.history"] mutableCopy] ?: [NSMutableArray array];
    [history insertObject:run.copy atIndex:0];
    if (history.count > 30) [history removeLastObject];
    [defaults setObject:history forKey:@"bench.history"];
    run[@"observations"] = _observations;
    [_runs addObject:run];
    _observations = nil;
    _load = nil;
    NSDictionary *final = result[@"final"];
    _progress.text = [NSString stringWithFormat:@"%@ · CPU %@ 次 · GPU %@ 批 · 跳过 %@ 批",
                      result[@"stop_reason"], final[@"cpu_blocks"], final[@"gpu_completed"], final[@"gpu_skipped"]];
    [self refreshControls];
    [self refresh];
}

- (void)history {
    EPBenchHistory *controller = [[EPBenchHistory alloc] initWithStyle:UITableViewStyleInsetGrouped];
    controller.records = [NSUserDefaults.standardUserDefaults arrayForKey:@"bench.history"];
    [self.navigationController pushViewController:controller animated:YES];
}

- (void)clear {
    if (_load || _exporting) return;
    [_surface clear];
    [_runs removeAllObjects];
    [_baseline removeAllObjects];
    _idleStart = EPUptime();
    _progress.text = @"触控与负载记录已清空";
    [self refreshControls];
    [self refresh];
}

- (void)exportInput {
    if (_load || _exporting || self.presentedViewController) return;
    _exporting = YES;
    [self refreshControls];
    NSData *records = _surface.records;
    NSDictionary *summary = _surface.summary;
    NSArray *runs = _runs.copy;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSError *error = nil;
        NSURL *url = writeInput(records, summary, runs, &error);
        dispatch_async(dispatch_get_main_queue(), ^{
            self->_exporting = NO;
            [self refreshControls];
            if (!url) {
                self->_progress.text = error.localizedDescription;
                return;
            }
            if (!self->_timer || self.presentedViewController) {
                [NSFileManager.defaultManager removeItemAtURL:url error:nil];
                return;
            }
            self->_exportURL = url;
            UIDocumentPickerViewController *picker = [[UIDocumentPickerViewController alloc] initForExportingURLs:@[url] asCopy:YES];
            picker.delegate = self;
            [self presentViewController:picker animated:YES completion:nil];
        });
    });
}

- (void)finishExport {
    if (_exportURL) [NSFileManager.defaultManager removeItemAtURL:_exportURL error:nil];
    _exportURL = nil;
}
- (void)documentPickerWasCancelled:(UIDocumentPickerViewController *)controller {
    (void)controller;
    [self finishExport];
}
- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {
    (void)controller;
    if (urls.count) _progress.text = @"已导出触控与负载记录";
    [self finishExport];
}
@end
