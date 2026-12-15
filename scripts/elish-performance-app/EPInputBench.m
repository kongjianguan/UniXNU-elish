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
@property(atomic) uint64_t started;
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
    uint64_t _deadline, _stopped;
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

- (void)beginTimedLoad:(dispatch_group_t)group {
    @synchronized (self) {
        if (self.stopping) return;
        self.started = EPUptime();
        _deadline = _started + _seconds * 1000000;
    }
    dispatch_queue_t work = dispatch_get_global_queue(QOS_CLASS_UTILITY, 0);
    for (NSUInteger i = 0; i < _workers; i++) {
        dispatch_group_async(group, work, ^{ @autoreleasepool { [self cpuWork]; } });
    }
}

- (void)gpuWork:(dispatch_group_t)group {
    if (self.stopping) return;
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
    id<MTLCommandBuffer> setup = [queue commandBuffer];
    id<MTLBlitCommandEncoder> fill = [setup blitCommandEncoder];
    if (!fill) { [self stop:@"Metal 无法初始化复制缓冲区"]; return; }
    for (NSUInteger i=0; i<EPInFlightLimit; ++i) {
        [fill fillBuffer:sources[i] range:NSMakeRange(0,EPCopyBytes) value:0x5a];
        [fill copyFromBuffer:sources[i] sourceOffset:0 toBuffer:destinations[i] destinationOffset:0 size:EPCopyBytes];
    }
    [fill endEncoding];
    dispatch_semaphore_t ready = dispatch_semaphore_create(0);
    [setup addCompletedHandler:^(id<MTLCommandBuffer> command) {
        (void)command;
        dispatch_semaphore_signal(ready);
    }];
    [setup commit];
    if (dispatch_semaphore_wait(ready,dispatch_time(DISPATCH_TIME_NOW,2*NSEC_PER_SEC)) ||
        setup.status != MTLCommandBufferStatusCompleted) {
        [self stop:@"Metal 复制缓冲区初始化失败"];
        return;
    }
    [self beginTimedLoad:group];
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
    dispatch_group_t group = dispatch_group_create();
    if (_copies) dispatch_group_async(group,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
        @autoreleasepool { [self gpuWork:group]; }
    });
    else [self beginTimedLoad:group];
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

static double historyNumber(NSDictionary *source, NSString *key) {
    double value = EPNumber(source,key,NAN);
    return isfinite(value) && value >= 0 ? value : NAN;
}

static id historyValue(double value) {
    return isfinite(value) ? @(value) : NSNull.null;
}

static NSDictionary *historyTouch(NSDictionary *window) {
    NSDictionary *dispatch = window[@"dispatch"], *interval = window[@"interval"];
    double valid = historyNumber(dispatch,@"count"), intervals = historyNumber(interval,@"count");
    double gaps = intervals > 0 ? historyNumber(interval,@"at_least_threshold") : NAN;
    return @{@"contacts":historyValue(historyNumber(window,@"contacts")), @"samples":historyValue(historyNumber(window,@"samples")),
             @"delay_samples":historyValue(valid), @"intervals":historyValue(intervals),
             @"mean_ms":historyValue(valid > 0 ? historyNumber(dispatch,@"mean_us")/1000 : NAN),
             @"p95_ms":historyValue(valid > 0 ? historyNumber(window,@"p95_us")/1000 : NAN),
             @"p99_ms":historyValue(valid > 0 ? historyNumber(window,@"p99_us")/1000 : NAN),
             @"max_ms":historyValue(valid > 0 ? historyNumber(dispatch,@"max_us")/1000 : NAN),
             @"gaps":historyValue(gaps), @"gap_pct":historyValue(intervals > 0 ? 100*gaps/intervals : NAN)};
}

static double historyPower(NSDictionary *window) {
    if (historyNumber(window,@"updates") >= 2 && historyNumber(window,@"coverage_us") > 0)
        return historyNumber(window,@"mean_mw");
    return NAN;
}

static NSDictionary *historyMetrics(NSDictionary *run) {
    NSDictionary *final = run[@"final"], *before = run[@"before_power"], *during = run[@"load_power"];
    double seconds = (historyNumber(run,@"stop_requested_us")-historyNumber(run,@"start_us"))/1e6;
    if (seconds < 0) seconds = NAN;
    double copies = historyNumber(run,@"gpu_copies_per_batch");
    double batch = copies*historyNumber(run,@"gpu_copy_bytes")/1048576.;
    double blocks = historyNumber(final,@"cpu_blocks"), completed = historyNumber(final,@"gpu_completed");
    double submitted = historyNumber(final,@"gpu_submitted"), measured = historyNumber(final,@"gpu_measured_batches");
    double idlePower = historyPower(before), loadPower = historyPower(during);
    // 提交与回调累计所有已提交命令，执行时间仅累计带有效 GPU 时间戳的命令。
    return @{
        @"settings":@{@"seconds":historyValue(historyNumber(run,@"requested_seconds")),
            @"workers":historyValue(historyNumber(run,@"cpu_workers")), @"duty_pct":historyValue(historyNumber(run,@"cpu_duty_pct")),
            @"period_ms":historyValue(historyNumber(run,@"cpu_period_us")/1000),
            @"block_kib":historyValue(historyNumber(run,@"sha256_block_bytes")/1024),
            @"batch_mib":historyValue(batch), @"copies":historyValue(copies),
            @"copy_mib":historyValue(historyNumber(run,@"gpu_copy_bytes")/1048576.),
            @"target_batches_per_s":historyValue(historyNumber(run,@"gpu_target_batches_per_second"))},
        @"before_touch":historyTouch(run[@"before_touch"]), @"load_touch":historyTouch(run[@"load_touch"]),
        @"work":@{@"seconds":historyValue(seconds), @"cpu_blocks":historyValue(blocks),
            @"blocks_per_s":historyValue(seconds > 0 ? blocks/seconds : NAN),
            @"completed":historyValue(completed),
            @"batches_per_s":historyValue(seconds > 0 ? completed/seconds : NAN),
            @"copied_mib":historyValue(completed*batch), @"mib_per_s":historyValue(seconds > 0 ? completed*batch/seconds : NAN),
            @"skipped":historyValue(historyNumber(final,@"gpu_skipped")),
            @"late":historyValue(historyNumber(final,@"gpu_late_periods")),
            @"timeouts":historyValue(historyNumber(final,@"gpu_queue_timeouts"))},
        @"batch":@{@"submitted":historyValue(submitted),
            @"commit_ms":historyValue(submitted > 0 ? historyNumber(final,@"gpu_commit_total_us")/submitted/1000 : NAN),
            @"callback_ms":historyValue(submitted > 0 ? historyNumber(final,@"gpu_callback_total_us")/submitted/1000 : NAN),
            @"execution_ms":historyValue(measured > 0 ? historyNumber(final,@"gpu_execution_total_ns")/measured/1e6 : NAN),
            @"measured":historyValue(measured)},
        @"power":@{@"before_mw":historyValue(idlePower), @"load_mw":historyValue(loadPower),
            @"change_mw":historyValue(loadPower-idlePower),
            @"before_s":historyValue(historyNumber(before,@"coverage_us")/1e6),
            @"load_s":historyValue(historyNumber(during,@"coverage_us")/1e6),
            @"before_updates":historyValue(historyNumber(before,@"updates")),
            @"load_updates":historyValue(historyNumber(during,@"updates"))}
    };
}

static NSString *historyMissing(NSDictionary *values, NSString *key) {
    if ([key isEqual:@"change_mw"]) return @"缺少功率读数";
    if ([key hasSuffix:@"_mw"]) {
        BOOL before = [key isEqual:@"before_mw"];
        if (historyNumber(values,before ? @"before_s" : @"load_s") == 0) return @"无放电覆盖";
        if (historyNumber(values,before ? @"before_updates" : @"load_updates") < 2) return @"更新不足";
    }
    if ([key isEqual:@"gaps"] || [key isEqual:@"gap_pct"]) {
        if (historyNumber(values,@"intervals") == 0) return @"无连续移动";
    } else if ([key hasSuffix:@"_ms"] && historyNumber(values,@"delay_samples") == 0) return @"无有效触点";
    if ([key hasSuffix:@"_ms"] && historyNumber(values,@"submitted") == 0) return @"未提交批次";
    if ([key isEqual:@"execution_ms"] && historyNumber(values,@"measured") == 0) return @"无有效计时";
    return @"缺少数据";
}

static NSString *historyText(NSDictionary *values, NSString *key, int digits, NSString *unit) {
    return EPHas(values,key) ? EPMetric(values,key,digits,unit) : historyMissing(values,key);
}

static NSString *intervalText(NSDictionary *window) {
    NSMutableString *text = [NSMutableString stringWithFormat:@"%@ 次按下    %@ 个触点样本",
        EPMetricInt(window,@"contacts",@""),EPMetricInt(window,@"samples",@"")];
    if (historyNumber(window,@"delay_samples") > 0) {
        [text appendFormat:@"\n派发延时    平均 %@    P95 %@    P99 %@    最长 %@",
            historyText(window,@"mean_ms",2,@" ms"),historyText(window,@"p95_ms",2,@" ms"),
            historyText(window,@"p99_ms",2,@" ms"),historyText(window,@"max_ms",2,@" ms")];
    } else [text appendFormat:@"\n派发延时    %@",historyMissing(window,@"mean_ms")];
    [text appendFormat:@"\n事件间隔达到 %d ms    %@",EPGapUS/1000,historyText(window,@"gaps",0,@" 次")];
    return text;
}

static NSString *historyTitle(NSDictionary *run) {
    double stamp = historyNumber(run,@"date");
    NSString *time = isfinite(stamp) ? [NSDateFormatter localizedStringFromDate:[NSDate dateWithTimeIntervalSince1970:stamp]
        dateStyle:NSDateFormatterShortStyle timeStyle:NSDateFormatterMediumStyle] : @"时间未知";
    return [NSString stringWithFormat:@"%@    ·    %@",time,run[@"stop_reason"] ?: @"停止原因未知"];
}

static NSArray *historyGroups(void) {
    NSArray *touch = @[@[@"mean_ms",@"平均派发延时",@"ms",@2], @[@"p95_ms",@"派发延时 P95",@"ms",@2],
        @[@"p99_ms",@"派发延时 P99",@"ms",@2], @[@"max_ms",@"最长派发延时",@"ms",@2],
        @[@"gaps",@"长空档 ≥ 25 ms",@"次",@0], @[@"gap_pct",@"长空档占比",@"%",@2],
        @[@"intervals",@"连续移动间隔",@"个",@0], @[@"contacts",@"按下次数",@"次",@0],
        @[@"samples",@"触点样本",@"个",@0], @[@"delay_samples",@"有效延时样本",@"个",@0]];
    return @[
        @[@"settings",@"测试参数",@[@[@"seconds",@"设定时长",@"秒",@0], @[@"workers",@"CPU 工作线程",@"个",@0],
            @[@"duty_pct",@"每线程占空比",@"%",@0], @[@"period_ms",@"CPU 周期",@"ms",@1],
            @[@"block_kib",@"SHA-256 每次",@"KiB",@0], @[@"batch_mib",@"GPU 每批复制量",@"MiB",@1],
            @[@"copies",@"每批复制次数",@"次",@0], @[@"copy_mib",@"每次复制量",@"MiB",@1],
            @[@"target_batches_per_s",@"目标批次",@"批/秒",@0]]],
        @[@"load_touch",@"负载期间的触控",touch],
        @[@"batch",@"GPU 每批耗时",@[@[@"commit_ms",@"平均提交耗时",@"ms",@3],
            @[@"callback_ms",@"提交至回调",@"ms",@3], @[@"execution_ms",@"平均执行耗时",@"ms",@3],
            @[@"submitted",@"GPU 提交",@"批",@0], @[@"measured",@"有效执行计时",@"批",@0]]],
        @[@"work",@"实际完成负载",@[@[@"seconds",@"实际时长",@"秒",@2], @[@"cpu_blocks",@"SHA-256 完成",@"次",@0],
            @[@"blocks_per_s",@"CPU 计算速率",@"次/秒",@1],
            @[@"completed",@"GPU 完成",@"批",@0], @[@"batches_per_s",@"完成速率",@"批/秒",@2],
            @[@"copied_mib",@"实际复制量",@"MiB",@1], @[@"mib_per_s",@"复制速率",@"MiB/s",@2],
            @[@"skipped",@"跳过",@"批",@0], @[@"late",@"调度迟到",@"批",@0], @[@"timeouts",@"队列等待超时",@"批",@0]]],
        @[@"power",@"电池放电功率",@[@[@"before_mw",@"负载前",@"mW",@1], @[@"load_mw",@"负载期间",@"mW",@1],
            @[@"change_mw",@"期间减负载前",@"mW",@1], @[@"before_s",@"负载前覆盖",@"秒",@2],
            @[@"load_s",@"负载期间覆盖",@"秒",@2], @[@"before_updates",@"负载前电池更新",@"次",@0],
            @[@"load_updates",@"期间电池更新",@"次",@0]]],
        @[@"before_touch",@"负载前最多 30 秒的触控",touch]
    ];
}

static NSString *historyParameters(NSDictionary *settings) {
    NSString *cpu = historyNumber(settings,@"workers") == 0 ? @"CPU 关闭" :
        [NSString stringWithFormat:@"CPU %@ × %@",EPMetricInt(settings,@"workers",@" 线程"),EPMetricInt(settings,@"duty_pct",@"%")];
    NSString *gpu = historyNumber(settings,@"copies") == 0 ? @"GPU 关闭" :
        [NSString stringWithFormat:@"GPU %@ · %@",EPMetric(settings,@"batch_mib",0,@" MiB/批"),EPMetricInt(settings,@"target_batches_per_s",@" 批/秒")];
    return [NSString stringWithFormat:@"%@    %@    设定 %@",cpu,gpu,EPMetricInt(settings,@"seconds",@" 秒")];
}

static NSString *historyWork(NSDictionary *metrics) {
    NSDictionary *work = metrics[@"work"], *batch = metrics[@"batch"], *settings = metrics[@"settings"];
    NSMutableString *text = [NSMutableString stringWithFormat:@"持续 %@    CPU %@ × %@    SHA-256 %@",
        EPMetric(work,@"seconds",2,@" 秒"),EPMetricInt(settings,@"workers",@" 线程"),
        EPMetricInt(settings,@"duty_pct",@"%"),EPMetricInt(work,@"cpu_blocks",@" 次")];
    if (historyNumber(settings,@"copies") == 0) return [text stringByAppendingString:@"\nGPU 关闭"];
    [text appendFormat:@"\nGPU 每批 %@    完成 %@    跳过 %@",EPMetric(settings,@"batch_mib",0,@" MiB"),
        EPMetricInt(work,@"completed",@" 批"),EPMetricInt(work,@"skipped",@" 批")];
    [text appendFormat:@"\n调度迟到 %@    队列等待超时 %@",EPMetricInt(work,@"late",@" 批"),EPMetricInt(work,@"timeouts",@" 批")];
    [text appendFormat:@"\n平均 %@    提交 %@    提交至回调 %@",historyText(work,@"batches_per_s",1,@" 批/秒"),
        historyText(batch,@"commit_ms",2,@" ms"),historyText(batch,@"callback_ms",2,@" ms")];
    [text appendFormat:@"\nGPU 平均执行 %@    有效 %@",historyText(batch,@"execution_ms",3,@" ms"),EPMetricInt(batch,@"measured",@" 批")];
    return text;
}

static NSString *historyPowerText(NSDictionary *power) {
    NSMutableString *text = [NSMutableString stringWithFormat:@"负载前 %@    负载期间 %@",
        EPMetric(power,@"before_mw",0,@" mW"),EPMetric(power,@"load_mw",0,@" mW")];
    if (EPHas(power,@"change_mw")) [text appendFormat:@"\n变化 %+.0f mW",[power[@"change_mw"] doubleValue]];
    [text appendFormat:@"\n放电覆盖 %@ / %@    各需两次电池更新",EPMetric(power,@"before_s",1,@" 秒"),EPMetric(power,@"load_s",1,@" 秒")];
    if (!EPHas(power,@"before_mw")) [text appendFormat:@"\n负载前%@",historyMissing(power,@"before_mw")];
    if (!EPHas(power,@"load_mw")) [text appendFormat:@"\n负载期间%@",historyMissing(power,@"load_mw")];
    return text;
}

@interface EPBenchComparisonCell : UITableViewCell
- (void)showColumns:(NSArray<NSString *> *)columns heading:(BOOL)heading;
@end

@implementation EPBenchComparisonCell {
    UILabel *_columns[4];
}
- (instancetype)initWithStyle:(UITableViewCellStyle)style reuseIdentifier:(NSString *)identifier {
    if ((self = [super initWithStyle:style reuseIdentifier:identifier])) {
        for (NSUInteger i = 0; i < 4; i++) {
            _columns[i] = benchNote(i == 1 ? EPTheme.accent : i == 2 ? EPTheme.good : EPTheme.text);
            _columns[i].numberOfLines = 0;
            _columns[i].textAlignment = i ? NSTextAlignmentRight : NSTextAlignmentLeft;
        }
        UIStackView *row = benchRow(@[_columns[0],_columns[1],_columns[2],_columns[3]]);
        row.alignment = UIStackViewAlignmentCenter;
        row.translatesAutoresizingMaskIntoConstraints = NO;
        [self.contentView addSubview:row];
        UILayoutGuide *margins = self.contentView.layoutMarginsGuide;
        [NSLayoutConstraint activateConstraints:@[
            [row.leadingAnchor constraintEqualToAnchor:margins.leadingAnchor],
            [row.trailingAnchor constraintEqualToAnchor:margins.trailingAnchor],
            [row.topAnchor constraintEqualToAnchor:self.contentView.topAnchor constant:11],
            [row.bottomAnchor constraintEqualToAnchor:self.contentView.bottomAnchor constant:-11]]];
        self.selectionStyle = UITableViewCellSelectionStyleNone;
        self.isAccessibilityElement = YES;
    }
    return self;
}
- (void)showColumns:(NSArray<NSString *> *)columns heading:(BOOL)heading {
    self.backgroundColor = heading ? EPTheme.cardAlt : EPTheme.card;
    _columns[0].font = [EPTheme font:15 weight:heading ? UIFontWeightSemibold : UIFontWeightRegular];
    for (NSUInteger i = 0; i < 4; i++) _columns[i].text = columns[i];
    self.accessibilityTraits = heading ? UIAccessibilityTraitHeader : UIAccessibilityTraitStaticText;
    self.accessibilityLabel = heading ? [columns componentsJoinedByString:@"，"] :
        [NSString stringWithFormat:@"%@，基准 %@，对照 %@，差值 %@",columns[0],columns[1],columns[2],columns[3]];
}
@end

@interface EPBenchHistory : UITableViewController <UIDocumentPickerDelegate, UIAdaptivePresentationControllerDelegate>
@property(nonatomic,copy) NSArray<NSDictionary *> *records;
@end

@implementation EPBenchHistory {
    NSArray<NSDictionary *> *_metrics;
    NSInteger _baseline;
    NSArray<NSArray *> *_groups;
    NSDictionary *_comparison;
    UIBarButtonItem *_export;
    NSURL *_exportURL;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.tableView.backgroundColor = EPTheme.background;
    self.tableView.separatorColor = EPTheme.divider;
    self.tableView.rowHeight = UITableViewAutomaticDimension;
    self.tableView.estimatedRowHeight = 72;
    [self.tableView registerClass:UITableViewCell.class forCellReuseIdentifier:@"result"];
    [self.tableView registerClass:EPBenchComparisonCell.class forCellReuseIdentifier:@"comparison"];
    NSMutableArray *metrics = [NSMutableArray arrayWithCapacity:_records.count];
    for (NSDictionary *run in _records) [metrics addObject:historyMetrics(run)];
    _metrics = metrics.copy;
    _export = [[UIBarButtonItem alloc] initWithTitle:@"导出 JSON" style:UIBarButtonItemStylePlain target:self action:@selector(exportHistory)];
    self.navigationItem.rightBarButtonItem = _export;
    if (_groups) {
        self.title = @"负载对比";
        self.navigationItem.prompt = @"差值为对照减基准，百分比差值以百分点表示";
        [self prepareComparison];
    } else {
        self.title = @"负载记录";
        [self selectBaseline:_records.count == 1 ? 0 : NSNotFound];
    }
}

- (void)selectBaseline:(NSInteger)section {
    _baseline = section;
    _export.enabled = section != NSNotFound;
    if (_records.count < 2) return;
    self.navigationItem.prompt = section == NSNotFound ? @"点选一份记录作为基准，可导出或继续选择对照" :
        @"点选另一份记录进行对比，再次点选基准可取消选择";
    [self.tableView reloadData];
}

- (void)prepareComparison {
    NSMutableDictionary *differences = [NSMutableDictionary dictionary];
    NSMutableArray *changed = [NSMutableArray array], *missing = [NSMutableArray array];
    NSMutableArray *parameterRows = [NSMutableArray array];
    for (NSArray *group in _groups) {
        NSString *name = group[0];
        NSDictionary *base = _metrics[0][name], *other = _metrics[1][name];
        NSMutableDictionary *delta = [NSMutableDictionary dictionary];
        for (NSArray *field in group[2]) {
            NSString *key = field[0];
            double a = EPNumber(base,key,NAN), b = EPNumber(other,key,NAN);
            delta[key] = historyValue(b-a);
            if (![name isEqual:@"settings"] || a == b) continue;
            if (isfinite(a) && isfinite(b)) [changed addObject:key];
            else [missing addObject:key];
            [parameterRows addObject:field];
        }
        differences[name] = delta;
    }
    _comparison = @{@"changed_parameters":changed, @"missing_parameters":missing,
                    @"comparison_minus_baseline":differences, @"percentage_delta_unit":@"percentage_points"};
    NSMutableArray *groups = _groups.mutableCopy;
    groups[0] = @[@"settings",@"参数差异",parameterRows];
    _groups = groups.copy;
}

- (void)tableView:(UITableView *)tableView didSelectRowAtIndexPath:(NSIndexPath *)path {
    [tableView deselectRowAtIndexPath:path animated:YES];
    if (_groups || _records.count < 2 || self.presentedViewController) return;
    if (_baseline == NSNotFound || _baseline == path.section) {
        [self selectBaseline:_baseline == path.section ? NSNotFound : path.section];
        return;
    }
    EPBenchHistory *detail = [[EPBenchHistory alloc] initWithStyle:UITableViewStyleInsetGrouped];
    detail.records = @[_records[_baseline],_records[path.section]];
    detail->_groups = historyGroups();
    [self.navigationController pushViewController:detail animated:YES];
}

- (NSInteger)numberOfSectionsInTableView:(UITableView *)tableView {
    (void)tableView;
    return _groups ? _groups.count : _records.count;
}
- (NSInteger)tableView:(UITableView *)tableView numberOfRowsInSection:(NSInteger)section {
    (void)tableView;
    if (!_groups) return 4;
    NSArray *fields = _groups[section][2];
    return (section == 0 ? 2 : 0) + (fields.count ? fields.count+1 : 0);
}
- (NSString *)tableView:(UITableView *)tableView titleForHeaderInSection:(NSInteger)section {
    (void)tableView;
    if (_groups) {
        if (section) return nil;
        NSUInteger changed = [_comparison[@"changed_parameters"] count], missing = [_comparison[@"missing_parameters"] count];
        if (!changed && !missing) return @"已记录的测试参数一致";
        return [NSString stringWithFormat:@"%lu 项参数不同    %lu 项参数缺失",(unsigned long)changed,(unsigned long)missing];
    }
    NSString *title = historyTitle(_records[section]);
    return _records.count > 1 && section == _baseline ? [@"基准    " stringByAppendingString:title] : title;
}
- (NSString *)tableView:(UITableView *)tableView titleForFooterInSection:(NSInteger)section {
    (void)tableView;
    if (!_groups) return nil;
    NSString *name = _groups[section][0];
    if ([name isEqual:@"load_touch"]) return @"按同指连续移动统计长空档，手指停顿也会产生空档。";
    if ([name isEqual:@"batch"]) return @"提交和回调按提交批数平均，GPU 执行仅统计有效计时批次。";
    if ([name isEqual:@"power"]) return @"仅计算电池放电时段。每个时段至少需要两次电池更新和有效覆盖。";
    return nil;
}

- (UITableViewCell *)comparisonCell:(UITableView *)tableView path:(NSIndexPath *)path {
    if (path.section == 0 && path.row < 2) {
        UITableViewCell *cell = [tableView dequeueReusableCellWithIdentifier:@"result" forIndexPath:path];
        UIListContentConfiguration *content = UIListContentConfiguration.subtitleCellConfiguration;
        content.text = [NSString stringWithFormat:@"%@    %@",path.row ? @"对照" : @"基准",historyTitle(_records[path.row])];
        content.textProperties.color = path.row ? EPTheme.good : EPTheme.accent;
        content.textProperties.numberOfLines = 0;
        content.secondaryText = historyParameters(_metrics[path.row][@"settings"]);
        content.secondaryTextProperties.color = EPTheme.subtext;
        content.secondaryTextProperties.numberOfLines = 0;
        cell.contentConfiguration = content;
        cell.selectionStyle = UITableViewCellSelectionStyleNone;
        cell.backgroundColor = EPTheme.card;
        return cell;
    }
    EPBenchComparisonCell *cell = [tableView dequeueReusableCellWithIdentifier:@"comparison" forIndexPath:path];
    NSArray *group = _groups[path.section];
    NSInteger row = path.row - (path.section == 0 ? 2 : 0);
    if (!row) {
        [cell showColumns:@[group[1],@"基准",@"对照",@"差值"] heading:YES];
        return cell;
    }
    NSArray *field = group[2][row-1];
    NSString *name = group[0], *key = field[0], *unit = [@" " stringByAppendingString:field[2]];
    int digits = [field[3] intValue];
    NSDictionary *delta = _comparison[@"comparison_minus_baseline"][name];
    NSString *change = @"—";
    if (EPHas(delta,key)) {
        NSString *suffix = [field[2] isEqual:@"%"] ? @" 个百分点" : unit;
        double value = [delta[key] doubleValue];
        change = value == 0 ? [@"0" stringByAppendingString:suffix] : [NSString stringWithFormat:@"%+.*f%@",digits,value,suffix];
    }
    [cell showColumns:@[field[1],historyText(_metrics[0][name],key,digits,unit),
                        historyText(_metrics[1][name],key,digits,unit),change] heading:NO];
    return cell;
}

- (UITableViewCell *)tableView:(UITableView *)tableView cellForRowAtIndexPath:(NSIndexPath *)path {
    if (_groups) return [self comparisonCell:tableView path:path];
    UITableViewCell *cell = [tableView dequeueReusableCellWithIdentifier:@"result" forIndexPath:path];
    NSDictionary *metrics = _metrics[path.section];
    BOOL selectable = _records.count > 1;
    BOOL selected = selectable && _baseline == path.section;
    UIListContentConfiguration *content = UIListContentConfiguration.subtitleCellConfiguration;
    content.text = @[@"实际负载",@"负载前 30 秒",@"负载期间",@"整机放电功率"][path.row];
    content.textProperties.color = selected ? EPTheme.accent : EPTheme.text;
    content.secondaryTextProperties.color = EPTheme.subtext;
    content.secondaryTextProperties.numberOfLines = 0;
    if (path.row == 0) content.secondaryText = historyWork(metrics);
    else if (path.row < 3) content.secondaryText = intervalText(metrics[path.row == 1 ? @"before_touch" : @"load_touch"]);
    else content.secondaryText = historyPowerText(metrics[@"power"]);
    cell.contentConfiguration = content;
    cell.selectionStyle = selectable ? UITableViewCellSelectionStyleDefault : UITableViewCellSelectionStyleNone;
    cell.backgroundColor = selected ? EPTheme.cardAlt : EPTheme.card;
    cell.accessoryType = selected && !path.row ? UITableViewCellAccessoryCheckmark : UITableViewCellAccessoryNone;
    cell.accessibilityTraits = selectable ? UIAccessibilityTraitButton : UIAccessibilityTraitStaticText;
    if (selected) cell.accessibilityTraits |= UIAccessibilityTraitSelected;
    cell.accessibilityHint = !selectable ? nil : selected ? @"取消基准" : _baseline == NSNotFound ? @"选为基准" : @"与基准对比";
    return cell;
}

- (void)exportHistory {
    if (!_export.enabled || _exportURL || self.presentedViewController || !self.view.window) return;
    NSUInteger index = _groups ? 0 : _baseline;
    NSMutableDictionary *document = [@{@"format":@"elish.performance.bench_history", @"format_version":@1,
        @"gap_threshold_us":@(EPGapUS), @"baseline":_records[index], @"baseline_metrics":_metrics[index]} mutableCopy];
    if (_groups) {
        document[@"comparison"] = _records[1];
        document[@"comparison_metrics"] = _metrics[1];
        [document addEntriesFromDictionary:_comparison];
    }
    NSError *error = nil;
    NSData *json = [NSJSONSerialization dataWithJSONObject:document options:NSJSONWritingPrettyPrinted|NSJSONWritingSortedKeys error:&error];
    NSFileManager *files = NSFileManager.defaultManager;
    NSURL *cache = json ? [files URLForDirectory:NSCachesDirectory inDomain:NSUserDomainMask appropriateForURL:nil create:YES error:&error] : nil;
    NSString *name = [NSString stringWithFormat:@"%@-%@.json",self.title,NSUUID.UUID.UUIDString];
    NSURL *url = [cache URLByAppendingPathComponent:name];
    if (!url || ![json writeToURL:url options:NSDataWritingAtomic error:&error]) {
        UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"导出失败" message:error.localizedDescription
            preferredStyle:UIAlertControllerStyleAlert];
        [alert addAction:[UIAlertAction actionWithTitle:@"好" style:UIAlertActionStyleDefault handler:nil]];
        [self presentViewController:alert animated:YES completion:nil];
        return;
    }
    _exportURL = url;
    UIDocumentPickerViewController *picker = [[UIDocumentPickerViewController alloc] initForExportingURLs:@[url] asCopy:YES];
    picker.delegate = self;
    picker.presentationController.delegate = self;
    [self presentViewController:picker animated:YES completion:nil];
}
- (void)finishExport {
    if (_exportURL) [NSFileManager.defaultManager removeItemAtURL:_exportURL error:NULL];
    _exportURL = nil;
}
- (void)documentPickerWasCancelled:(UIDocumentPickerViewController *)controller {
    (void)controller;
    [self finishExport];
}
- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {
    (void)controller; (void)urls;
    [self finishExport];
}
- (void)presentationControllerDidDismiss:(UIPresentationController *)presentationController {
    (void)presentationController;
    [self finishExport];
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
    if (_load.stopping || (_load && !_load.started) || !sample[@"t_us"]) return;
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
    uint64_t started = _load.started;
    if (!started) {
        _progress.text = @"正在准备 Metal 复制缓冲区";
        return;
    }
    NSDictionary *counters = _load.counters;
    uint64_t now = [counters[@"uptime_us"] unsignedLongLongValue];
    double elapsed = MAX(1, now-started)/1e6;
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
    if (!begin) {
        _load = nil;
        _observations = nil;
        _progress.text = result[@"stop_reason"];
        [self refreshControls];
        return;
    }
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
