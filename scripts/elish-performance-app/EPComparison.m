#import "EPComparison.h"
#import "EP.h"
#import "EPRecorder.h"
#import "EPLibraryIndex.h"
#import <math.h>

static NSString *relativeTime(uint64_t us) {
    return [NSString stringWithFormat:@"%@.%06u",EPDuration(us/1000000),(unsigned)(us%1000000)];
}

static id jsonValue(id value) {
    return value ?: NSNull.null;
}

static NSString *scopeText(NSDictionary *selection) {
    NSString *source = selection[@"source"];
    NSString *app = selection[@"bundle"] ?: @"全部前台";
    NSMutableArray *parts = [NSMutableArray arrayWithObject:app.length ? app : @"前台未知"];
    if (selection[@"pid"]) [parts addObject:[NSString stringWithFormat:@"PID %@",selection[@"pid"]]];
    [parts addObject:[source isEqual:@"primary"] ? @"录制主来源" : EPSource(@{@"fps_source":source ?: @""})];
    NSNumber *rate = selection[@"target_fps"];
    [parts addObject:rate ? [NSString stringWithFormat:@"目标 %@ FPS",rate] : @"物理刷新率"];
    NSString *end = selection[@"through_us"] ? relativeTime([selection[@"through_us"] unsignedLongLongValue]) : @"录制结束";
    return [NSString stringWithFormat:@"%@\n%@ 至 %@（含边界）",[parts componentsJoinedByString:@" · "],
        relativeTime([selection[@"from_us"] unsignedLongLongValue]),end];
}

static const NSUInteger curveLimit = 160;

typedef struct {
    uint64_t time;
    double load;
    NSUInteger run, sample;
} EPThreadPeak;

@interface EPUsage : NSObject
@property(nonatomic,copy) NSString *name, *bundle;
@property(nonatomic,strong) NSNumber *identifier;
@property(nonatomic) double cpu;
@property(nonatomic) uint64_t cycles;
@property(nonatomic) NSUInteger samples, valid, times, counters, lastSample;
@property(nonatomic) NSUInteger loadSamples;
@property(nonatomic) double meanLoad, peakLoad;
@property(nonatomic,strong) NSMutableDictionary<NSNumber *,EPUsage *> *threads;
- (void)addLoad:(double)load time:(uint64_t)time segment:(NSUInteger)segment;
- (NSArray *)curve;
@end

@implementation EPUsage {
    NSMutableData *_peaks;
    NSUInteger _previousLoadSample, _previousSegment, _run, _stride;
}
- (void)compactPeaks {
    _stride *= 2;
    EPThreadPeak *values = _peaks.mutableBytes;
    NSUInteger count = _peaks.length/sizeof(EPThreadPeak), kept = 0;
    for (NSUInteger i = 0; i < count; i++) {
        if (!kept || values[kept-1].sample/_stride != values[i].sample/_stride) {
            values[kept++] = values[i];
        } else if (values[i].load > values[kept-1].load) {
            values[kept-1] = values[i];
        }
    }
    _peaks.length = kept*sizeof(EPThreadPeak);
}
- (void)addLoad:(double)load time:(uint64_t)time segment:(NSUInteger)segment {
    if (!isfinite(load) || load < 0) return;
    _loadSamples++;
    _meanLoad += (load-_meanLoad)/_loadSamples;
    _peakLoad = MAX(_peakLoad,load);
    if (!_peaks) {
        _peaks = [NSMutableData data];
        _stride = 1;
    }
    if (_previousLoadSample+1 != _lastSample || segment != _previousSegment) _run++;
    EPThreadPeak peak = {time,load,_run,_lastSample-1};
    while (_peaks.length == curveLimit*sizeof(peak) && peak.sample/_stride != (_previousLoadSample-1)/_stride)
        [self compactPeaks];
    if (!_previousLoadSample || peak.sample/_stride != (_previousLoadSample-1)/_stride) {
        [_peaks appendBytes:&peak length:sizeof(peak)];
    } else {
        EPThreadPeak *values = _peaks.mutableBytes;
        EPThreadPeak *last = &values[_peaks.length/sizeof(peak)-1];
        if (load > last->load) *last = peak;
    }
    _previousLoadSample = _lastSample;
    _previousSegment = segment;
}
- (NSArray *)curve {
    const EPThreadPeak *values = _peaks.bytes;
    NSUInteger count = _peaks.length/sizeof(EPThreadPeak);
    NSMutableArray *points = [NSMutableArray arrayWithCapacity:count];
    for (NSUInteger i = 0; i < count; i++) {
        [points addObject:@{@"x":@(values[i].time/1e6), @"segment":@(values[i].run), @"pct":@(values[i].load)}];
    }
    return points;
}
- (void)addTime:(double)cpu cycles:(uint64_t)cycles timed:(BOOL)timed counted:(BOOL)counted {
    self.samples++;
    self.valid += timed || counted;
    if (timed) { self.cpu += cpu; self.times++; }
    if (counted) { self.cycles += cycles; self.counters++; }
}
- (NSString *)timeText {
    return _times ? [NSString stringWithFormat:@"%.3f ms",_cpu/1000] : @"—";
}
- (NSString *)details {
    NSString *text = [NSString stringWithFormat:@"用时有效样本 %@ / %@    CPU 周期 %@    周期有效样本 %@ / %@",
        @(_times),@(_samples),_counters ? @(_cycles).stringValue : @"—",@(_counters),@(_samples)];
    if (!_loadSamples) return text;
    return [text stringByAppendingFormat:@"\n负载有效样本 %@ / %@ · 曲线按采样顺序分组取峰值，共 %@ 点 · 时间相对录制开始",
            @(_loadSamples),@(_samples),@(_peaks.length/sizeof(EPThreadPeak))];
}
- (NSDictionary *)exportValues {
    NSMutableDictionary *values = [@{@"samples":@(_samples), @"valid_samples":@(_valid), @"cpu_samples":@(_times), @"cycle_samples":@(_counters),
             @"cpu_us":jsonValue(_times ? @(_cpu) : nil), @"cycles":jsonValue(_counters ? @(_cycles) : nil)} mutableCopy];
    if (_identifier && !_threads) {
        values[@"load_samples"] = @(_loadSamples);
        values[@"load_mean_pct"] = jsonValue(_loadSamples ? @(_meanLoad) : nil);
        values[@"load_peak_pct"] = jsonValue(_loadSamples ? @(_peakLoad) : nil);
    }
    return values;
}
@end

@interface EPComparisonReport : NSObject
@property(nonatomic,strong) NSMutableDictionary<NSArray *,EPUsage *> *processes;
@property(nonatomic,strong) EPUsage *total;
@property(nonatomic,copy) NSDictionary *summary;
@property(nonatomic,copy) NSString *date, *failure, *digest;
@property(nonatomic,copy) NSString *sessionID;
@property(nonatomic,strong) EPLibraryFile *file;
@property(nonatomic) uint64_t first, last;
@property(nonatomic) NSUInteger threadCount;
@end

@implementation EPComparisonReport
- (instancetype)init {
    if ((self = [super init])) {
        _total = [EPUsage new];
        _processes = [NSMutableDictionary dictionary];
    }
    return self;
}
- (void)consume:(NSDictionary *)sample relative:(uint64_t)time segment:(NSUInteger)segment {
    if (!_total.samples) _first = time;
    _last = time;
    NSNumber *pid = sample[@"pid"];
    if (pid.longLongValue <= 0) {
        _total.samples++;
        return;
    }
    NSString *bundle = sample[@"bundle"] ?: @"", *name = sample[@"process"] ?: @"";
    NSArray *key = @[bundle,name,pid];
    EPUsage *process = _processes[key];
    if (!process) {
        process = [EPUsage new];
        process.name = name.length ? name : @"未知进程";
        process.bundle = bundle;
        process.identifier = pid;
        process.threads = [NSMutableDictionary dictionary];
        _processes[key] = process;
    }
    double cpu = 0;
    uint64_t cycles = 0;
    BOOL timed = NO, counted = NO;
    for (NSDictionary *entry in sample[@"threads"]) {
        NSNumber *tid = entry[@"tid"];
        if (tid.longLongValue <= 0 || tid.doubleValue != floor(tid.doubleValue)) continue;
        EPUsage *thread = process.threads[tid];
        if (!thread) {
            thread = [EPUsage new];
            thread.identifier = tid;
            process.threads[tid] = thread;
            _threadCount++;
        }
        if (thread.lastSample == _total.samples+1) continue;
        thread.lastSample = _total.samples+1;
        [thread addLoad:EPNumber(entry,@"pct",NAN) time:time segment:segment];
        if ([entry[@"name"] isKindOfClass:NSString.class] && [entry[@"name"] length]) thread.name = entry[@"name"];
        double us = EPNumber(entry,@"cpu_us",NAN);
        NSNumber *ticks = entry[@"cycles"];
        BOOL hasTime = isfinite(us) && us >= 0;
        BOOL hasTicks = ticks && ticks.doubleValue >= 0 && ticks.doubleValue < 0x1p64 && ticks.doubleValue == floor(ticks.doubleValue);
        uint64_t increment = hasTicks ? ticks.unsignedLongLongValue : 0;
        if (increment > UINT64_MAX-cycles || cycles+increment > UINT64_MAX-_total.cycles) {
            self.failure = @"线程周期总数超出范围";
            return;
        }
        [thread addTime:us cycles:increment timed:hasTime counted:hasTicks];
        if (hasTime) { cpu += us; timed = YES; }
        if (hasTicks) { cycles += increment; counted = YES; }
    }
    [process addTime:cpu cycles:cycles timed:timed counted:counted];
    [_total addTime:cpu cycles:cycles timed:timed counted:counted];
}
- (void)finishRecording:(EPRecording *)recording {
    _summary = recording.summary;
    _date = recording.header[@"session"][@"started_utc"];
    _digest = recording.footer[@"sha256"];
    id identifier = recording.header[@"session"][@"id"];
    if ([identifier isKindOfClass:NSString.class] && [identifier length]) _sessionID = identifier;
    if (_total.samples != [_summary[@"selected_samples"] unsignedIntegerValue]) self.failure = @"样本覆盖不完整，请重新打开录制";
}
- (NSString *)coverage {
    if (!_total.samples) return [NSString stringWithFormat:@"当前条件下没有样本，整次录制 %@ 个样本",_summary[@"samples"]];
    return [NSString stringWithFormat:@"实际 %@ 至 %@ · %@ 段\n已选 %@ / %@ 个样本 · 有效 %@ · %@ 个进程 · %@ 个线程",
        relativeTime(_first),relativeTime(_last),_summary[@"segments"],@(_total.samples),_summary[@"samples"],@(_total.valid),
        @(_processes.count),@(_threadCount)];
}
- (NSArray *)groupsSortedBy:(NSInteger)mode {
    NSComparator compare = ^NSComparisonResult(id left, id right) {
        EPUsage *a = left, *b = right;
        if (mode == 0) {
            if (!!a.times != !!b.times) return a.times ? NSOrderedAscending : NSOrderedDescending;
            if (a.cpu != b.cpu) return a.cpu > b.cpu ? NSOrderedAscending : NSOrderedDescending;
        }
        if (mode == 1) {
            if (!!a.counters != !!b.counters) return a.counters ? NSOrderedAscending : NSOrderedDescending;
            if (a.cycles != b.cycles) return a.cycles > b.cycles ? NSOrderedAscending : NSOrderedDescending;
        }
        if (mode == 2 && a.valid != b.valid) return a.valid > b.valid ? NSOrderedAscending : NSOrderedDescending;
        NSComparisonResult result = [a.identifier compare:b.identifier];
        if (result == NSOrderedSame) result = [a.bundle compare:b.bundle];
        if (result == NSOrderedSame) result = [a.name compare:b.name];
        return result;
    };
    NSMutableArray *groups = [NSMutableArray array];
    for (EPUsage *process in [_processes.allValues sortedArrayUsingComparator:compare]) @autoreleasepool {
        NSArray *threads = [process.threads.allValues sortedArrayUsingComparator:compare];
        [groups addObject:[@[process] arrayByAddingObjectsFromArray:threads]];
    }
    return groups;
}
- (NSDictionary *)exportReportSortedBy:(NSInteger)mode {
    NSMutableArray *processes = [NSMutableArray arrayWithCapacity:_processes.count];
    for (NSArray<EPUsage *> *group in [self groupsSortedBy:mode]) @autoreleasepool {
        EPUsage *process = group.firstObject;
        NSMutableArray *threads = [NSMutableArray arrayWithCapacity:process.threads.count];
        for (NSUInteger i = 1; i < group.count; i++) @autoreleasepool {
            EPUsage *thread = group[i];
            [threads addObject:@{@"tid":thread.identifier, @"name":jsonValue(thread.name), @"usage":thread.exportValues}];
        }
        [processes addObject:@{@"pid":process.identifier, @"bundle":process.bundle, @"process":process.name,
                               @"usage":process.exportValues, @"threads":threads}];
    }
    return @{@"started_utc":_date, @"sha256":jsonValue(_digest), @"summary":_summary,
             @"first_sample_us":jsonValue(_total.samples ? @(_first) : nil), @"last_sample_us":jsonValue(_total.samples ? @(_last) : nil),
             @"thread_count":@(_threadCount), @"usage":_total.exportValues, @"processes":processes};
}
@end

static NSString *number(NSNumber *value, int precision) {
    if (!value) return @"—";
    return precision ? [NSString stringWithFormat:@"%.*f",precision,value.doubleValue] : value.stringValue;
}

static NSDictionary *comparisonRow(NSString *name, NSNumber *a, NSNumber *b, int precision) {
    NSNumber *delta = nil;
    if (a && b) {
        if (precision) delta = @(b.doubleValue-a.doubleValue);
        else {
            NSDecimalNumber *left = [NSDecimalNumber decimalNumberWithDecimal:a.decimalValue];
            NSDecimalNumber *right = [NSDecimalNumber decimalNumberWithDecimal:b.decimalValue];
            delta = [right decimalNumberBySubtracting:left];
        }
    }
    return @{@"metric":name, @"current":jsonValue(a), @"other":jsonValue(b),
             @"delta":jsonValue(delta), @"precision":@(precision)};
}

static NSNumber *slowPercent(NSDictionary *frame) {
    double count = [frame[@"rated_intervals"] doubleValue];
    return count > 0 && frame[@"slow_frames"] ? @([frame[@"slow_frames"] doubleValue]*100/count) : nil;
}

static NSArray *comparisonGroups(EPComparisonReport *current, EPComparisonReport *other) {
    EPUsage *a = current.total, *b = other.total;
    NSMutableArray *groups = [NSMutableArray arrayWithObject:@[@"已采集线程",
        comparisonRow(@"用时有效样本",@(a.times),@(b.times),0),
        comparisonRow(@"累计用时（ms）",a.times ? @(a.cpu/1000) : nil,b.times ? @(b.cpu/1000) : nil,3),
        comparisonRow(@"周期有效样本",@(a.counters),@(b.counters),0),
        comparisonRow(@"累计周期",a.counters ? @(a.cycles) : nil,b.counters ? @(b.cycles) : nil,0)]];
    for (NSString *source in @[@"app",@"screen",@"compositor"]) {
        NSDictionary *x = current.summary[@"frames"][source], *y = other.summary[@"frames"][source];
        if (!x && !y) continue;
        NSDictionary *leftStats = current.summary[@"stability"][source], *rightStats = other.summary[@"stability"][source];
        NSString *title = EPSource(@{@"fps_source":source});
        if (!x || !y) title = [title stringByAppendingString:x ? @" · 仅当前录制有数据" : @" · 仅对照录制有数据"];
        NSMutableArray *rows = [NSMutableArray arrayWithArray:@[title,
            comparisonRow(@"平均帧率（FPS）",x[@"fps"],y[@"fps"],3),
            comparisonRow(@"最低 5% 均值（FPS）",leftStats[@"fps_low5"],rightStats[@"fps_low5"],3),
            comparisonRow(@"最高帧率（FPS）",leftStats[@"fps_max"],rightStats[@"fps_max"],3),
            comparisonRow(@"最低帧率（FPS）",leftStats[@"fps_min"],rightStats[@"fps_min"],3),
            comparisonRow(@"帧率标准差（FPS）",leftStats[@"fps_sd"],rightStats[@"fps_sd"],3),
            comparisonRow(@"变异系数（%）",leftStats[@"fps_cv_pct"],rightStats[@"fps_cv_pct"],3),
            comparisonRow(@"最长帧间隔（ms）",leftStats[@"frame_ms"],rightStats[@"frame_ms"],3),
            comparisonRow(@"帧率有效样本",leftStats[@"fps_samples"],rightStats[@"fps_samples"],0),
            comparisonRow(@"来源样本",leftStats[@"samples"],rightStats[@"samples"],0),
            comparisonRow(@"来源分段",leftStats[@"segments"],rightStats[@"segments"],0),
            comparisonRow(@"有效帧间隔",x[@"intervals"],y[@"intervals"],0),
            comparisonRow(@"间隔总时长（秒）",x ? @([x[@"duration_us"] doubleValue]/1e6) : nil,
                y ? @([y[@"duration_us"] doubleValue]/1e6) : nil,3),
            comparisonRow(@"有刷新率的间隔",x[@"rated_intervals"],y[@"rated_intervals"],0),
            comparisonRow(@"物理慢帧",x[@"slow_frames"],y[@"slow_frames"],0),
            comparisonRow(@"物理慢帧占比（%）",slowPercent(x),slowPercent(y),2),
            comparisonRow(@"错过刷新",x[@"missed_refreshes"],y[@"missed_refreshes"],0),
            comparisonRow(@"恢复间隔",x[@"recovery_intervals"],y[@"recovery_intervals"],0)]];
        NSDictionary *left = x[@"target"], *right = y[@"target"];
        if (left || right) {
            [rows addObject:comparisonRow(@"目标慢帧",left[@"slow_frames"],right[@"slow_frames"],0)];
            [rows addObject:comparisonRow(@"目标慢帧占比（%）",slowPercent(left),slowPercent(right),2)];
            [rows addObject:comparisonRow(@"错过目标帧",left[@"missed_frames"],right[@"missed_frames"],0)];
        }
        [groups addObject:rows];
    }
    return groups;
}

static NSString *columnText(NSDictionary *row, NSString *key) {
    if (!EPHas(row,key)) return @"—";
    NSNumber *value = row[key];
    NSString *text = number(value,[row[@"precision"] intValue]);
    if ([key isEqual:@"delta"] && value.doubleValue > 0) return [@"+" stringByAppendingString:text];
    return text;
}

@interface EPComparisonCell : UITableViewCell
- (void)configure:(NSArray<NSString *> *)columns detail:(NSString *)detail tint:(UIColor *)tint
           header:(BOOL)header toggle:(BOOL)toggle expanded:(BOOL)expanded;
- (void)showCurve:(EPUsage *)usage;
@end

@implementation EPComparisonCell {
    UILabel *_title, *_detail, *_values[3];
    UIStackView *_line, *_numbers, *_body;
    EPLineChart *_chart;
    UILabel *_reading;
    UIImageView *_arrow;
    NSLayoutConstraint *_wideWidth;
}
- (instancetype)initWithStyle:(UITableViewCellStyle)style reuseIdentifier:(NSString *)identifier {
    if ((self = [super initWithStyle:style reuseIdentifier:identifier])) {
        _title = [UILabel new];
        _title.numberOfLines = 0;
        _detail = [UILabel new];
        _detail.numberOfLines = 0;
        _detail.font = [EPTheme mono:14 weight:UIFontWeightMedium];
        _detail.textColor = EPTheme.subtext;
        _numbers = [UIStackView new];
        _numbers.distribution = UIStackViewDistributionFillEqually;
        _numbers.spacing = 8;
        for (NSUInteger i = 0; i < 3; i++) {
            UILabel *label = [UILabel new];
            label.textAlignment = NSTextAlignmentRight;
            label.adjustsFontSizeToFitWidth = YES;
            label.minimumScaleFactor = .8;
            label.numberOfLines = 0;
            [_numbers addArrangedSubview:label];
            _values[i] = label;
        }
        _arrow = [UIImageView new];
        _arrow.contentMode = UIViewContentModeScaleAspectFit;
        _arrow.tintColor = EPTheme.subtext;
        [_arrow.widthAnchor constraintEqualToConstant:13].active = YES;
        UIStackView *name = [[UIStackView alloc] initWithArrangedSubviews:@[_arrow,_title]];
        name.spacing = 6;
        name.alignment = UIStackViewAlignmentCenter;
        _line = [[UIStackView alloc] initWithArrangedSubviews:@[name,_numbers]];
        _line.spacing = 8;
        _wideWidth = [_numbers.widthAnchor constraintEqualToAnchor:_line.widthAnchor multiplier:.63];
        UIStackView *body = [[UIStackView alloc] initWithArrangedSubviews:@[_line,_detail]];
        _body = body;
        body.axis = UILayoutConstraintAxisVertical;
        body.spacing = 8;
        body.translatesAutoresizingMaskIntoConstraints = NO;
        [self.contentView addSubview:body];
        [NSLayoutConstraint activateConstraints:@[
            [body.leadingAnchor constraintEqualToAnchor:self.contentView.leadingAnchor constant:14],
            [body.trailingAnchor constraintEqualToAnchor:self.contentView.trailingAnchor constant:-14],
            [body.topAnchor constraintEqualToAnchor:self.contentView.topAnchor constant:12],
            [body.bottomAnchor constraintEqualToAnchor:self.contentView.bottomAnchor constant:-12]]];
        self.isAccessibilityElement = YES;
    }
    return self;
}
- (void)inspectPeak:(NSUInteger)index {
    if (index >= _chart.points.count) return;
    NSDictionary *point = _chart.points[index];
    _reading.text = [NSString stringWithFormat:@"录制起点后 %.3f 秒 · 负载 %.2f%%",
                     [point[@"x"] doubleValue],[point[@"pct"] doubleValue]];
}
- (void)showCurve:(EPUsage *)usage {
    if (!_chart) {
        _chart = [EPLineChart new];
        __weak EPComparisonCell *weak = self;
        _chart.inspect = ^(NSUInteger index) { [weak inspectPeak:index]; };
        _chart.tint = EPTheme.accent;
        _chart.metric = @"pct";
        _chart.unit = @"%";
        NSLayoutConstraint *height = [_chart.heightAnchor constraintEqualToConstant:132];
        height.priority = UILayoutPriorityDefaultHigh;
        height.active = YES;
        [_body addArrangedSubview:_chart];
        _reading = [UILabel new];
        _reading.font = [EPTheme mono:13 weight:UIFontWeightMedium];
        _reading.textColor = EPTheme.subtext;
        _reading.numberOfLines = 0;
        [_body addArrangedSubview:_reading];
    }
    _chart.points = usage.curve;
    _chart.hidden = _reading.hidden = NO;
    NSUInteger peak = 0;
    for (NSUInteger i = 0; i < _chart.points.count; i++) {
        if ([_chart.points[i][@"pct"] doubleValue] == usage.peakLoad) { peak = i; break; }
    }
    _chart.cursor = peak;
    [self inspectPeak:peak];
}
- (void)adaptToWidth:(CGFloat)width {
    BOOL wide = width >= 590;
    if (_wideWidth.active == wide && (_line.axis == UILayoutConstraintAxisHorizontal) == wide) return;
    if (!wide) _wideWidth.active = NO;
    _line.axis = wide ? UILayoutConstraintAxisHorizontal : UILayoutConstraintAxisVertical;
    _line.alignment = wide ? UIStackViewAlignmentCenter : UIStackViewAlignmentFill;
    if (wide) _wideWidth.active = YES;
}
- (CGSize)systemLayoutSizeFittingSize:(CGSize)size withHorizontalFittingPriority:(UILayoutPriority)horizontal
                verticalFittingPriority:(UILayoutPriority)vertical {
    [self adaptToWidth:size.width];
    return [super systemLayoutSizeFittingSize:size withHorizontalFittingPriority:horizontal verticalFittingPriority:vertical];
}
- (void)layoutSubviews {
    [self adaptToWidth:self.bounds.size.width];
    [super layoutSubviews];
}
- (void)configure:(NSArray<NSString *> *)columns detail:(NSString *)detail tint:(UIColor *)tint
           header:(BOOL)header toggle:(BOOL)toggle expanded:(BOOL)expanded {
    BOOL comparing = columns.count == 4;
    _chart.hidden = _reading.hidden = YES;
    self.backgroundColor = header ? EPTheme.cardAlt : EPTheme.card;
    _title.textColor = tint;
    _title.font = [EPTheme font:15 weight:header ? UIFontWeightSemibold : UIFontWeightMedium];
    _title.text = columns.firstObject;
    _arrow.image = toggle ? [UIImage systemImageNamed:expanded ? @"chevron.down" : @"chevron.right"] : nil;
    _detail.hidden = !detail.length;
    _detail.text = detail;
    NSMutableArray *spoken = [NSMutableArray arrayWithObject:columns.firstObject];
    NSArray *labels = comparing ? @[@"当前",@"对照",@"差值"] : @[@"CPU 用时",@"有效样本"];
    for (NSUInteger i = 0; i < 3; i++) {
        UILabel *value = _values[i];
        value.hidden = i+1 >= columns.count;
        if (value.hidden) continue;
        value.text = columns[i+1];
        value.font = [EPTheme mono:header ? 14 : 15 weight:UIFontWeightMedium];
        value.textColor = comparing && i < 2 ? (i ? EPTheme.good : EPTheme.accent) : EPTheme.text;
        [spoken addObject:comparing && header ? value.text : [NSString stringWithFormat:@"%@ %@",labels[i],value.text]];
    }
    if (detail.length) [spoken addObject:detail];
    self.accessibilityLabel = [spoken componentsJoinedByString:@"，"];
    self.accessibilityTraits = toggle ? UIAccessibilityTraitButton : UIAccessibilityTraitStaticText;
    self.accessibilityHint = toggle ? (expanded ? @"收起详情" : @"展开详情") : nil;
    self.selectionStyle = toggle ? UITableViewCellSelectionStyleDefault : UITableViewCellSelectionStyleNone;
}
@end

@interface EPComparisonPicker : UITableViewController
@property(nonatomic,copy) NSArray<EPLibraryFile *> *files;
@property(nonatomic,copy) NSDictionary *selection;
@property(nonatomic,copy) void (^choose)(EPLibraryFile *file);
@end

@implementation EPComparisonPicker
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"选择本地录制";
    self.navigationItem.leftBarButtonItem = [[UIBarButtonItem alloc] initWithBarButtonSystemItem:UIBarButtonSystemItemCancel
        target:self action:@selector(close)];
    self.tableView.backgroundColor = EPTheme.background;
    [self.tableView registerClass:UITableViewCell.class forCellReuseIdentifier:@"file"];
}
- (void)close { [self dismissViewControllerAnimated:YES completion:nil]; }
- (NSString *)tableView:(UITableView *)table titleForHeaderInSection:(NSInteger)section {
    (void)table; (void)section;
    return scopeText(_selection);
}
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    (void)table; (void)section;
    return _files.count;
}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    EPLibraryFile *file = _files[path.row];
    UITableViewCell *cell = [table dequeueReusableCellWithIdentifier:@"file" forIndexPath:path];
    UIListContentConfiguration *content = [UIListContentConfiguration subtitleCellConfiguration];
    EPLibrarySummary *summary = file.summary;
    NSString *date = summary.startedUTC ?: [NSDateFormatter localizedStringFromDate:file.modified
        dateStyle:NSDateFormatterMediumStyle timeStyle:NSDateFormatterMediumStyle];
    content.text = [NSString stringWithFormat:@"%@    %@",date,summary.duration ?: EPBytes(file.bytes)];
    content.textProperties.color = EPTheme.text;
    content.secondaryText = file.url.lastPathComponent;
    if (summary.appTitle.length) {
        NSString *app = summary.appTitle;
        if (summary.apps.count > 1) app = [NSString stringWithFormat:@"%@ 等 %@ 个应用",app,@(summary.apps.count)];
        content.secondaryText = [NSString stringWithFormat:@"%@\n%@",app,file.url.lastPathComponent];
    }
    content.secondaryTextProperties.numberOfLines = 3;
    content.secondaryTextProperties.color = EPTheme.subtext;
    cell.contentConfiguration = content;
    cell.accessibilityIdentifier = [@"comparison.file." stringByAppendingString:file.url.lastPathComponent];
    cell.backgroundColor = EPTheme.card;
    return cell;
}
- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)path {
    [table deselectRowAtIndexPath:path animated:YES];
    table.userInteractionEnabled = NO;
    EPLibraryFile *file = _files[path.row];
    void (^choose)(EPLibraryFile *) = self.choose;
    [self dismissViewControllerAnimated:YES completion:^{ choose(file); }];
}
@end

static EPComparisonReport *analyze(EPRecording *base, EPLibraryFile *selected, EPComparisonReport *current, NSOperation *task) {
    EPComparisonReport *report = [EPComparisonReport new];
    EPLibraryFile *file = selected ?: [[EPLibraryFile alloc] initWithURL:base.url];
    report.file = file;
    NSDictionary *whole = @{@"source":@"primary"};
    NSDictionary *selection = current ? current.summary[@"selection"] : (base.selection ?: whole);
    if (!file.isCurrent) { report.failure = @"录制文件已变化，请重新选择"; return report; }
    NSFileCoordinator *coordinator = [[NSFileCoordinator alloc] initWithFilePresenter:nil];
    NSError *error = nil;
    [coordinator coordinateReadingItemAtURL:file.url options:0 error:&error byAccessor:^(NSURL *url) {
        if (task.cancelled) return;
        if (!file.isCurrent) { report.failure = @"录制文件已变化，请重新选择"; return; }
        EPRecording *recording = [[EPRecording alloc] initWithURL:url selection:selection task:task
            selectedSample:^BOOL(NSDictionary *sample, uint64_t time, NSUInteger segment) {
                [report consume:sample relative:time segment:segment];
                return !report.failure;
            }];
        if (task.cancelled || report.failure) return;
        if (recording.failure) { report.failure = recording.failure; return; }
        if (selected && !recording.footer) { report.failure = @"所选录制缺少完整的校验信息"; return; }
        if (current) {
            if ([recording.footer[@"sha256"] isEqual:current.digest] ||
                [recording.header[@"session"][@"id"] isEqual:current.sessionID]) {
                report.failure = @"请选择另一条录制";
                return;
            }
            if (![recording.summary[@"selection"] isEqual:selection] || ![recording.summary[@"selected_samples"] unsignedIntegerValue]) {
                report.failure = @"对照录制在相同筛选条件下没有匹配样本，请选择其他录制";
                return;
            }
        } else if (base && ![recording hasSameSourceAs:base]) {
            report.failure = @"当前录制已变化，请重新打开";
            return;
        } else if (selected && ![recording.summary[@"selected_samples"] unsignedIntegerValue]) {
            report.failure = @"当前录制没有可对比的样本";
            return;
        }
        [report finishRecording:recording];
        if (!file.isCurrent || (current && !current.file.isCurrent)) report.failure = @"读取期间文件发生变化，请重新选择";
        if (!report.failure && !task.cancelled && [recording.selection isEqual:whole])
            [EPLibraryFile cacheRecording:recording forFile:file];
    }];
    if (error) report.failure = error.localizedDescription;
    return report;
}

@interface EPComparison () <UITableViewDataSource,UITableViewDelegate,UIDocumentPickerDelegate>
@end

@implementation EPComparison {
    EPRecording *_base;
    EPLibraryFile *_firstFile, *_secondFile;
    EPComparisonReport *_current, *_other;
    NSOperationQueue *_queue;
    UITableView *_table;
    UISegmentedControl *_mode, *_sort, *_threadScope;
    UIBarButtonItem *_choose, *_export;
    NSURL *_exportURL;
    NSMutableSet<EPUsage *> *_expanded;
    NSMutableIndexSet *_expandedMetrics;
    BOOL _scopeExpanded;
    UILabel *_status;
    NSArray<NSArray *> *_groups, *_comparison;
    NSUInteger _generation;
}

- (instancetype)initWithRecording:(EPRecording *)recording {
    if ((self = [super initWithNibName:nil bundle:nil])) _base = recording;
    return self;
}
- (instancetype)initWithCurrentFile:(EPLibraryFile *)current comparisonFile:(EPLibraryFile *)other {
    if ((self = [super initWithNibName:nil bundle:nil])) {
        _firstFile = current;
        _secondFile = other;
    }
    return self;
}
- (void)dealloc { [_queue cancelAllOperations]; }

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"线程统计与对比";
    _expanded = [NSMutableSet set];
    _expandedMetrics = [NSMutableIndexSet indexSet];
    _queue = [NSOperationQueue new];
    _queue.maxConcurrentOperationCount = 1;
    _queue.qualityOfService = NSQualityOfServiceUserInitiated;
    self.view.backgroundColor = EPTheme.background;
    _choose = [[UIBarButtonItem alloc] initWithTitle:@"选择对照录制" style:UIBarButtonItemStylePlain target:self action:@selector(pick)];
    _choose.accessibilityIdentifier = @"comparison.choose";
    __weak EPComparison *weak = self;
    UIAction *image = [UIAction actionWithTitle:@"当前可见区域（PNG）" image:[UIImage systemImageNamed:@"photo"]
        identifier:nil handler:^(UIAction *action) { (void)action; [weak exportImage:YES]; }];
    UIAction *data = [UIAction actionWithTitle:@"全部汇总数据（JSON）" image:[UIImage systemImageNamed:@"doc.text"]
        identifier:nil handler:^(UIAction *action) { (void)action; [weak exportImage:NO]; }];
    _export = [[UIBarButtonItem alloc] initWithImage:[UIImage systemImageNamed:@"square.and.arrow.up"]
        menu:[UIMenu menuWithTitle:@"导出统计" children:@[image,data]]];
    _export.accessibilityIdentifier = @"comparison.export";
    _export.accessibilityLabel = @"导出统计";
    self.navigationItem.rightBarButtonItems = @[_export,_choose];
    _mode = [[UISegmentedControl alloc] initWithItems:@[@"当前线程",@"录制对比",@"对照线程"]];
    _mode.selectedSegmentIndex = 0;
    _mode.hidden = YES;
    _mode.accessibilityIdentifier = @"comparison.mode";
    [_mode addTarget:self action:@selector(changeMode) forControlEvents:UIControlEventValueChanged];
    _sort = [[UISegmentedControl alloc] initWithItems:@[@"CPU 用时 ↓",@"CPU 周期 ↓",@"有效样本 ↓",@"PID / TID ↑"]];
    _sort.selectedSegmentIndex = 0;
    _sort.accessibilityLabel = @"进程与线程排序";
    _sort.accessibilityIdentifier = @"comparison.sort";
    [_sort addTarget:self action:@selector(sortRows) forControlEvents:UIControlEventValueChanged];
    _threadScope = [[UISegmentedControl alloc] initWithItems:@[@"主要线程（每进程前 15）",@"全部线程"]];
    _threadScope.selectedSegmentIndex = 0;
    _threadScope.accessibilityIdentifier = @"comparison.threadScope";
    _threadScope.accessibilityLabel = @"按当前排序显示线程";
    [_threadScope addTarget:self action:@selector(changeThreadScope) forControlEvents:UIControlEventValueChanged];
    for (UISegmentedControl *control in @[_sort,_mode,_threadScope]) control.selectedSegmentTintColor = [EPTheme.accent colorWithAlphaComponent:.35];
    _status = [UILabel new];
    _status.font = [EPTheme font:14 weight:UIFontWeightMedium];
    _status.textColor = EPTheme.subtext;
    _status.numberOfLines = 0;
    _status.accessibilityIdentifier = @"comparison.status";
    _table = [[UITableView alloc] initWithFrame:CGRectZero style:UITableViewStyleInsetGrouped];
    _table.backgroundColor = UIColor.clearColor;
    _table.dataSource = self;
    _table.delegate = self;
    _table.rowHeight = UITableViewAutomaticDimension;
    _table.estimatedRowHeight = 72;
    _table.accessibilityIdentifier = @"comparison.results";
    [_table registerClass:UITableViewCell.class forCellReuseIdentifier:@"row"];
    [_table registerClass:EPComparisonCell.class forCellReuseIdentifier:@"values"];
    UIStackView *controls = [[UIStackView alloc] initWithArrangedSubviews:@[_mode,_sort,_threadScope,_status]];
    controls.axis = UILayoutConstraintAxisVertical;
    controls.spacing = 8;
    controls.translatesAutoresizingMaskIntoConstraints = _table.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:controls];
    [self.view addSubview:_table];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [controls.topAnchor constraintEqualToAnchor:safe.topAnchor constant:10],
        [controls.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:20],
        [controls.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-20],
        [_table.topAnchor constraintEqualToAnchor:controls.bottomAnchor constant:4],
        [_table.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [_table.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [_table.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor]]];
    [self loadFile:nil];
}

- (void)busy:(NSString *)message {
    BOOL idle = !message;
    _choose.enabled = idle && _current.total.samples && _current.digest.length;
    _export.enabled = idle && _current;
    _mode.enabled = _sort.enabled = _threadScope.enabled = idle;
    _status.hidden = idle;
    _status.text = message;
    _status.textColor = EPTheme.subtext;
}

- (UIImage *)visibleImage {
    [self.view layoutIfNeeded];
    CGRect visible = CGRectIntersection(self.view.bounds,self.view.safeAreaLayoutGuide.layoutFrame);
    if (CGRectIsEmpty(visible) || CGRectIsNull(visible)) return nil;
    UIGraphicsImageRendererFormat *format = [UIGraphicsImageRendererFormat preferredFormat];
    format.opaque = YES;
    format.preferredRange = UIGraphicsImageRendererFormatRangeStandard;
    CGFloat longest = MAX(visible.size.width,visible.size.height);
    format.scale = MIN(MAX(1.,self.view.traitCollection.displayScale),MIN(2.,2048./longest));
    UIGraphicsImageRenderer *renderer = [[UIGraphicsImageRenderer alloc] initWithSize:visible.size format:format];
    return [renderer imageWithActions:^(UIGraphicsImageRendererContext *context) {
        CGContextTranslateCTM(context.CGContext,-visible.origin.x,-visible.origin.y);
        [self.view.layer renderInContext:context.CGContext];
    }];
}

- (void)exportImage:(BOOL)image {
    if (!_export.enabled || self.presentedViewController) return;
    UIImage *snapshot = image ? [self visibleImage] : nil;
    if (image && !snapshot) {
        _status.hidden = NO;
        _status.text = @"当前区域无法生成图片";
        return;
    }
    [self busy:image ? @"正在生成图片…" : @"正在导出全部汇总数据…"];
    EPComparisonReport *current = _current, *other = _other;
    NSArray *comparison = _comparison;
    NSInteger mode = _sort.selectedSegmentIndex;
    NSString *kind = image ? [_mode titleForSegmentAtIndex:_mode.selectedSegmentIndex] : @"线程统计";
    NSString *name = [NSString stringWithFormat:@"%@-%@.%@",kind,[NSUUID.UUID.UUIDString substringToIndex:8],image ? @"png" : @"json"];
    __weak EPComparison *weak = self;
    [_queue addOperationWithBlock:^{ @autoreleasepool {
        NSError *error = nil;
        NSFileManager *manager = NSFileManager.defaultManager;
        NSURL *cache = [manager URLForDirectory:NSCachesDirectory inDomain:NSUserDomainMask appropriateForURL:nil create:YES error:&error];
        NSURL *url = [cache URLByAppendingPathComponent:name];
        BOOL written = NO;
        if (url && image) {
            written = [UIImagePNGRepresentation(snapshot) writeToURL:url options:NSDataWritingAtomic error:&error];
        } else if (url) {
            NSMutableDictionary *payload = [@{@"format":@"elish.performance.thread_stats", @"format_version":@1,
                @"selection":current.summary[@"selection"], @"sort":@[@"cpu_us",@"cycles",@"valid_samples",@"id"][mode],
                @"current":[current exportReportSortedBy:mode]} mutableCopy];
            if (other) {
                payload[@"other"] = [other exportReportSortedBy:mode];
                NSMutableArray *sections = [NSMutableArray array];
                for (NSArray *group in comparison) {
                    [sections addObject:@{@"title":group.firstObject,@"rows":[group subarrayWithRange:NSMakeRange(1,group.count-1)]}];
                }
                payload[@"other_minus_current"] = sections;
            }
            NSOutputStream *stream = [NSOutputStream outputStreamWithURL:url append:NO];
            if (stream) {
                [stream open];
                if (stream.streamStatus == NSStreamStatusOpen) {
                    NSInteger bytes = [NSJSONSerialization writeJSONObject:payload toStream:stream options:0 error:&error];
                    written = bytes > 0 && !error;
                }
                error = error ?: stream.streamError;
                [stream close];
                if (error || stream.streamError) written = NO;
            }
        }
        dispatch_async(dispatch_get_main_queue(),^{
            EPComparison *owner = weak;
            BOOL present = written && owner.viewIfLoaded.window && !owner.presentedViewController;
            if (!present && url) dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{
                [manager removeItemAtURL:url error:NULL];
            });
            if (!owner) return;
            [owner busy:nil];
            if (!written) {
                owner->_status.hidden = NO;
                owner->_status.textColor = EPTheme.orange;
                owner->_status.text = error.localizedDescription ?: @"统计导出失败";
                return;
            }
            if (!present) return;
            owner->_exportURL = url;
            UIDocumentPickerViewController *picker = [[UIDocumentPickerViewController alloc] initForExportingURLs:@[url] asCopy:YES];
            picker.delegate = owner;
            [owner presentViewController:picker animated:YES completion:nil];
        });
    }}];
}

- (void)finishExport {
    NSURL *url = _exportURL;
    _exportURL = nil;
    if (url) dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{
        [NSFileManager.defaultManager removeItemAtURL:url error:NULL];
    });
}
- (void)documentPickerWasCancelled:(UIDocumentPickerViewController *)controller {
    (void)controller;
    [self finishExport];
}
- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {
    (void)controller; (void)urls;
    [self finishExport];
}

- (void)loadFile:(EPLibraryFile *)file {
    [self busy:file ? @"正在校验对照录制并统计线程…" : _firstFile ? @"正在校验当前录制并统计线程…" : @"正在统计全部选中样本…"];
    EPRecording *base = _base;
    EPComparisonReport *current = _current;
    EPLibraryFile *selected = file ?: _firstFile;
    __weak EPComparison *weak = self;
    NSBlockOperation *operation = [NSBlockOperation new];
    __weak NSBlockOperation *weakTask = operation;
    [operation addExecutionBlock:^{
        NSOperation *task = weakTask;
        EPComparisonReport *report = analyze(base,selected,current,task);
        if (task.cancelled) return;
        NSArray *groups = nil, *comparison = nil;
        if (!report.failure) {
            if (file) comparison = comparisonGroups(current,report);
            else groups = [report groupsSortedBy:0];
        }
        dispatch_async(dispatch_get_main_queue(),^{
            EPComparison *owner = weak;
            if (!owner || task.cancelled) return;
            if (report.failure) {
                [owner busy:nil];
                owner->_status.hidden = NO;
                owner->_status.textColor = EPTheme.orange;
                owner->_status.text = report.failure;
                return;
            }
            if (file) {
                [owner->_expanded removeAllObjects];
                [owner->_expandedMetrics removeAllIndexes];
                owner->_other = report;
                owner->_comparison = comparison;
                for (NSUInteger i = 1; i < comparison.count; i++) {
                    NSDictionary *fps = comparison[i][1];
                    if (EPHas(fps,@"current") && EPHas(fps,@"other")) [owner->_expandedMetrics addIndex:i];
                }
                owner->_mode.hidden = NO;
                owner->_mode.selectedSegmentIndex = 1;
                owner->_choose.title = @"更换对照录制";
                [owner changeMode];
            } else {
                owner->_current = report;
                owner->_groups = groups;
                owner->_base = nil;
                owner->_firstFile = nil;
                [owner->_table reloadData];
                if (owner->_secondFile) {
                    [owner loadFile:owner->_secondFile];
                    owner->_secondFile = nil;
                    return;
                }
            }
            [owner busy:nil];
        });
    }];
    [_queue addOperation:operation];
}

- (void)pick {
    [self busy:@"正在读取本地录制…"];
    NSString *name = _current.file.url.lastPathComponent;
    NSString *noteKey = [@"recording.note." stringByAppendingString:_current.digest];
    NSString *bundle = _current.summary[@"selection"][@"bundle"];
    NSString *appKey = bundle.length ? [@"bundle:" stringByAppendingString:bundle] : nil;
    __weak EPComparison *weak = self;
    [_queue addOperationWithBlock:^{
        NSError *error = nil;
        NSArray *files = [EPLibraryFile filesExcept:name error:&error];
        NSMutableArray *choices = [NSMutableArray array];
        for (EPLibraryFile *file in files) {
            if (file.summary && (file.summary.failure || [file.summary.noteKey isEqual:noteKey] ||
                ![file.summary.noteKey hasPrefix:@"recording.note."])) continue;
            if (appKey && file.summary && !file.summary.apps[appKey]) continue;
            [choices addObject:file];
        }
        dispatch_async(dispatch_get_main_queue(),^{
            EPComparison *owner = weak;
            if (!owner) return;
            [owner busy:nil];
            if (!choices.count) {
                owner->_status.hidden = NO;
                owner->_status.text = error.localizedDescription ?: @"没有符合筛选条件的其他本地录制";
                return;
            }
            if (!owner.view.window) return;
            EPComparisonPicker *picker = [[EPComparisonPicker alloc] initWithStyle:UITableViewStyleInsetGrouped];
            picker.files = choices;
            picker.selection = owner->_current.summary[@"selection"];
            picker.choose = ^(EPLibraryFile *file) { [weak loadFile:file]; };
            UINavigationController *navigation = [[UINavigationController alloc] initWithRootViewController:picker];
            navigation.modalPresentationStyle = UIModalPresentationFormSheet;
            [owner presentViewController:navigation animated:YES completion:nil];
        });
    }];
}

- (void)changeMode {
    _generation++;
    _threadScope.hidden = _sort.hidden = _mode.selectedSegmentIndex == 1;
    _groups = nil;
    [_table reloadData];
    [_table setContentOffset:CGPointZero animated:NO];
    if (!_sort.hidden) [self sortRows];
}
- (void)changeThreadScope {
    [_table reloadData];
    [_table setContentOffset:CGPointZero animated:NO];
}
- (void)sortRows {
    EPComparisonReport *report = _mode.selectedSegmentIndex == 2 ? _other : _current;
    NSInteger mode = _sort.selectedSegmentIndex;
    NSUInteger generation = ++_generation;
    __weak EPComparison *weak = self;
    [_queue addOperationWithBlock:^{
        NSArray *groups = [report groupsSortedBy:mode];
        dispatch_async(dispatch_get_main_queue(),^{
            EPComparison *owner = weak;
            if (!owner || generation != owner->_generation) return;
            owner->_groups = groups;
            [owner->_table reloadData];
            [owner->_table setContentOffset:CGPointZero animated:NO];
        });
    }];
}

- (NSInteger)numberOfSectionsInTableView:(UITableView *)table {
    (void)table;
    if (!_current) return 0;
    return 1 + (_mode.selectedSegmentIndex == 1 ? _comparison.count : _groups.count);
}
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    (void)table;
    BOOL comparing = _mode.selectedSegmentIndex == 1;
    if (!section) return comparing ? 3 : 2;
    if (!comparing) {
        NSUInteger rows = _groups[section-1].count;
        return _threadScope.selectedSegmentIndex ? rows : MIN(rows,16);
    }
    if ([_expandedMetrics containsIndex:section-1]) return _comparison[section-1].count;
    return section == 1 ? 3 : 2;
}
- (NSString *)tableView:(UITableView *)table titleForHeaderInSection:(NSInteger)section {
    (void)table;
    if (!section) return @"筛选与覆盖";
    if (_mode.selectedSegmentIndex == 1) return nil;
    EPUsage *process = _groups[section-1][0];
    NSUInteger count = process.threads.count;
    return [NSString stringWithFormat:@"%@ · PID %@ · 显示 %@ / %@ 个线程",process.name,process.identifier,
            @(_threadScope.selectedSegmentIndex ? count : MIN(count,15)),@(count)];
}
- (EPComparisonReport *)reportForRow:(NSInteger)row {
    return _mode.selectedSegmentIndex == 2 || row == 2 ? _other : _current;
}
- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)path {
    [table deselectRowAtIndexPath:path animated:NO];
    if (!path.section && !path.row) {
        _scopeExpanded = !_scopeExpanded;
    } else if (path.section && _mode.selectedSegmentIndex == 1) {
        if (path.row) return;
        NSUInteger index = path.section-1;
        if ([_expandedMetrics containsIndex:index]) [_expandedMetrics removeIndex:index];
        else [_expandedMetrics addIndex:index];
        [table reloadSections:[NSIndexSet indexSetWithIndex:path.section] withRowAnimation:UITableViewRowAnimationNone];
        return;
    } else {
        EPUsage *usage = path.section ? _groups[path.section-1][path.row] : [self reportForRow:path.row].total;
        if ([_expanded containsObject:usage]) [_expanded removeObject:usage];
        else [_expanded addObject:usage];
    }
    [table reloadRowsAtIndexPaths:@[path] withRowAnimation:UITableViewRowAnimationNone];
}

- (UITableViewCell *)dataCellInTable:(UITableView *)table path:(NSIndexPath *)path {
    EPComparisonCell *cell = [table dequeueReusableCellWithIdentifier:@"values" forIndexPath:path];
    cell.accessibilityIdentifier = nil;
    if (_mode.selectedSegmentIndex == 1) {
        NSArray *group = _comparison[path.section-1];
        if (!path.row) {
            BOOL expanded = [_expandedMetrics containsIndex:path.section-1];
            NSString *title = path.section == 1 ? @"线程统计详情" : group.firstObject;
            [cell configure:@[title,@"当前",@"对照",@"差值"] detail:nil tint:EPTheme.text header:YES toggle:YES expanded:expanded];
            cell.accessibilityIdentifier = [NSString stringWithFormat:@"comparison.section.%@",@(path.section)];
        } else {
            NSDictionary *row = group[path.row];
            [cell configure:@[row[@"metric"],columnText(row,@"current"),columnText(row,@"other"),columnText(row,@"delta")]
                    detail:nil tint:EPTheme.subtext header:NO toggle:NO expanded:NO];
        }
        return cell;
    }
    NSArray<EPUsage *> *group = _groups[path.section-1];
    EPUsage *usage = group[path.row];
    BOOL expanded = [_expanded containsObject:usage];
    NSString *title = usage.bundle.length ? usage.bundle : usage.name;
    if (path.row) {
        title = usage.name.length ? [NSString stringWithFormat:@"%@ · TID %@",usage.name,usage.identifier] :
            [NSString stringWithFormat:@"TID %@",usage.identifier];
        NSString *load = usage.loadSamples ? [NSString stringWithFormat:@"平均 %.1f%% · 峰值 %.1f%%",usage.meanLoad,usage.peakLoad] : @"负载缺测";
        title = [title stringByAppendingFormat:@"\n%@",load];
        cell.accessibilityIdentifier = [NSString stringWithFormat:@"comparison.thread.%@.%@",group.firstObject.identifier,usage.identifier];
    } else {
        title = [NSString stringWithFormat:@"%@ · 合计",title];
        cell.accessibilityIdentifier = [NSString stringWithFormat:@"comparison.process.%@",usage.identifier];
    }
    NSString *valid = [NSString stringWithFormat:@"%@ / %@",@(usage.valid),@(usage.samples)];
    [cell configure:@[title,usage.timeText,[@"有效 " stringByAppendingString:valid]]
            detail:expanded ? usage.details : nil tint:path.row ? EPTheme.text : EPTheme.accent
            header:!path.row toggle:YES expanded:expanded];
    if (expanded && path.row && usage.loadSamples) [cell showCurve:usage];
    return cell;
}

- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    if (path.section) return [self dataCellInTable:table path:path];
    UITableViewCell *cell = [table dequeueReusableCellWithIdentifier:@"row" forIndexPath:path];
    UIListContentConfiguration *content = [UIListContentConfiguration subtitleCellConfiguration];
    content.textProperties.color = EPTheme.text;
    content.textProperties.numberOfLines = 0;
    content.secondaryTextProperties.color = EPTheme.subtext;
    content.secondaryTextProperties.numberOfLines = 0;
    content.secondaryTextProperties.font = [EPTheme mono:14 weight:UIFontWeightMedium];
    content.textToSecondaryTextVerticalPadding = 5;
    cell.backgroundColor = EPTheme.card;
    BOOL expanded;
    if (!path.row) {
        expanded = _scopeExpanded;
        content.text = scopeText(_current.summary[@"selection"]);
        NSString *status = _current.digest.length ? @"SHA-256 校验通过" : @"录制中断 · 仅统计完整样本";
        if (_mode.selectedSegmentIndex == 1) {
            status = [status stringByAppendingString:@" · 按帧来源跨页汇总 · 差值为对照减当前，百分比差值用百分点表示"];
        } else {
            status = [status stringByAppendingString:@" · 线程负载按单核计算，均值取有效样本 · 合计含全部线程"];
        }
        if (expanded) status = [status stringByAppendingString:@"\n有效样本含用时或周期读数。时间相对于各自录制起点，前台切换或中断时曲线分段。平均帧率按有效间隔时长计算，波动和最低 5% 按同来源帧率样本计算。"];
        content.secondaryText = status;
        cell.accessibilityIdentifier = @"comparison.scope";
    } else {
        EPComparisonReport *report = [self reportForRow:path.row];
        BOOL other = report == _other;
        expanded = [_expanded containsObject:report.total];
        content.text = [NSString stringWithFormat:@"%@    %@",other ? @"对照录制" : @"当前录制",report.date];
        content.textProperties.color = other ? EPTheme.good : EPTheme.accent;
        NSMutableString *text = report.coverage.mutableCopy;
        if (report.total.samples) [text appendFormat:@" · CPU 用时 %@",report.total.timeText];
        if (expanded) [text appendFormat:@"\n%@",report.total.details];
        content.secondaryText = text;
        cell.accessibilityIdentifier = other ? @"comparison.other" : @"comparison.current";
    }
    content.image = [UIImage systemImageNamed:expanded ? @"chevron.down" : @"chevron.right"];
    content.imageProperties.tintColor = EPTheme.subtext;
    content.imageProperties.reservedLayoutSize = CGSizeMake(14,16);
    cell.accessibilityTraits |= UIAccessibilityTraitButton;
    cell.accessibilityHint = expanded ? @"收起详情" : @"展开详情";
    cell.contentConfiguration = content;
    return cell;
}
@end
