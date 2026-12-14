#import "EPPower.h"
#import "EP.h"
#import "EPLibraryIndex.h"
#import <math.h>

typedef NS_ENUM(NSUInteger, PowerMetric) {
    Watts, Milliamps, Volts, Celsius, Percent, MetricCount
};

static NSString *const keys[] = {@"watts", @"ma", @"volts", @"temp", @"level"};
static NSString *const units[] = {@"W", @"mA", @"V", @"°C", @"%"};
static const int decimals[] = {3, 0, 3, 1, 0};
static const uint64_t windows[] = {300, 900, 3600, 21600};
static const uint64_t second = 1000000;

static NSString *valueText(PowerMetric metric, double value, BOOL unit) {
    if (!isfinite(value)) return @"—";
    NSString *number = [NSString stringWithFormat:@"%.*f",decimals[metric],value];
    return unit ? [NSString stringWithFormat:@"%@ %@",number,units[metric]] : number;
}

static uint64_t counter(NSDictionary *sample, NSString *key) {
    double number = EPNumber(sample,key,0);
    return number > 0 && number < 0x1p63 && floor(number) == number ? (uint64_t)number : 0;
}

static NSInteger flag(NSDictionary *sample, NSString *key) {
    id value = sample[key];
    return [value isKindOfClass:NSNumber.class] ? [value boolValue] : -1;
}

@interface EPBatteryReading : NSObject
@property(nonatomic) uint64_t begin, end, read, update;
@property(nonatomic) NSUInteger segment;
@property(nonatomic) NSInteger direction, external, charging;
@property(nonatomic,copy) NSDictionary<NSString *,NSNumber *> *values;
@property(nonatomic,copy) NSString *bundle, *process;
@property(nonatomic) BOOL mixed, unknown;
- (void)observe:(NSDictionary *)sample;
@end

@implementation EPBatteryReading
- (void)observe:(NSDictionary *)sample {
    NSString *bundle = sample[@"bundle"];
    if (!bundle.length || bundle.length > 512) { _unknown = YES; return; }
    if (_bundle && ![_bundle isEqual:bundle]) _mixed = YES;
    if (!_bundle) {
        _bundle = [bundle copy];
        NSString *name = sample[@"process"];
        if (name.length && name.length <= 128) _process = [name copy];
    }
}
@end

static EPBatteryReading *reading(NSDictionary *sample, uint64_t time, uint64_t read) {
    double level = EPNumber(sample,@"battery_pct",NAN);
    double mv = EPNumber(sample,@"battery_voltage_mv",NAN);
    double ma = EPNumber(sample,@"battery_current_ma",NAN);
    double mw = EPNumber(sample,@"battery_power_mw",NAN);
    double temp = EPNumber(sample,@"battery_temp_c",NAN);
    NSMutableDictionary *values = [NSMutableDictionary dictionary];
    if (level >= 0 && level <= 100) values[keys[Percent]] = @(level);
    if (isfinite(mv) && mv > 0) values[keys[Volts]] = @(mv/1000);
    if (isfinite(ma)) values[keys[Milliamps]] = @(ma);
    if (isfinite(mw)) values[keys[Watts]] = @(mw/1000);
    if (isfinite(temp)) values[keys[Celsius]] = @(temp);
    if (!values.count) return nil;
    EPBatteryReading *point = [EPBatteryReading new];
    point.begin = point.end = time;
    point.read = read;
    point.update = counter(sample,@"battery_update_s");
    [point observe:sample];
    point.external = flag(sample,@"battery_external");
    point.charging = flag(sample,@"battery_charging");
    point.values = values;
    double flow = isfinite(mw) ? mw : ma;
    point.direction = (flow > 0) - (flow < 0);
    return point;
}

@interface EPPowerStream : NSObject
@property(nonatomic,strong) EPBatteryReading *latest;
@property(nonatomic) uint64_t time, sequence;
@property(nonatomic) NSUInteger segment;
- (EPBatteryReading *)consume:(NSDictionary *)sample;
@end

@implementation EPPowerStream
- (EPBatteryReading *)consume:(NSDictionary *)sample {
    uint64_t time = counter(sample,@"t_us"), read = counter(sample,@"battery_read_us");
    uint64_t sequence = counter(sample,@"seq"), update = counter(sample,@"battery_update_s");
    uint64_t dt = time > _time ? time-_time : 0;
    BOOL valid = time && (!sample[@"battery_read_us"] || (read && read <= time && time-read <= 25*second));
    BOOL continuous = valid && _latest && dt && dt <= 3*second && !EPNumber(sample,@"gap_us",0) &&
        (!sequence || !_sequence || sequence == _sequence+1) && (!read || read >= _latest.read) &&
        (!sample[@"span_us"] || counter(sample,@"span_us") == dt);
    _time = time;
    _sequence = sequence;
    if (continuous && read && read == _latest.read && sample[@"battery_pct"] && sample[@"battery_power_mw"] &&
        sample[@"battery_current_ma"] && sample[@"battery_voltage_mv"] && sample[@"battery_temp_c"] &&
        _latest.values.count == MetricCount && _latest.update == update) {
        [_latest observe:sample];
        _latest.end = time;
        return nil;
    }
    EPBatteryReading *previous = _latest;
    _latest = valid ? reading(sample,time,read) : nil;
    if (!_latest) return previous;
    BOOL same = continuous && previous.direction == _latest.direction && previous.external == _latest.external &&
        previous.charging == _latest.charging && previous.values.count == _latest.values.count;
    if (same && previous.values.count < MetricCount) {
        for (NSString *key in previous.values) if (!_latest.values[key]) { same = NO; break; }
    }
    if (same) {
        // 同一电池更新期间的所有前台身份共同决定分组，跨越采样断点时终止积分。
        [previous observe:sample];
        previous.end = time;
        if (update && update == previous.update && [previous.values isEqual:_latest.values]) {
            previous.read = read;
            _latest = previous;
            return nil;
        }
    } else ++_segment;
    _latest.segment = _segment;
    return previous;
}
@end

typedef struct {
    double minimum, maximum, sum, seconds;
    BOOL measured;
} MetricStats;

static void accumulate(MetricStats *stats, double value, double seconds) {
    if (!isfinite(value)) return;
    stats->minimum = stats->measured ? MIN(stats->minimum,value) : value;
    stats->maximum = stats->measured ? MAX(stats->maximum,value) : value;
    stats->measured = YES;
    stats->seconds += seconds;
    stats->sum += value * seconds;
}

static const NSUInteger intervalPageSize = 6;
static const NSUInteger intervalBatchSize = 600;

@interface EPPowerInterval : NSObject
@property(nonatomic) uint64_t begin, end;
@property(nonatomic) double powerTime, wattSeconds;
@property(nonatomic,strong) NSDictionary *anchor;
@end
@implementation EPPowerInterval
@end

@interface EPPowerGroup : NSObject
@property(nonatomic,copy) NSString *key, *title;
@property(nonatomic) double duration, powerTime, wattSeconds, temperatureTime, temperatureSeconds;
@property(nonatomic) NSUInteger intervalCount;
@property(nonatomic,strong) NSMutableArray<EPPowerInterval *> *intervals;
@end
@implementation EPPowerGroup
@end

@interface EPPowerReport : NSObject {
@public
    MetricStats stats[MetricCount];
}
@property(nonatomic) uint64_t start, end, origin;
@property(nonatomic) double duration, delta;
@property(nonatomic) BOOL hasDelta, reduced;
@property(nonatomic,strong) EPBatteryReading *last;
@property(nonatomic,readonly) NSMutableArray<NSDictionary *> *points;
@property(nonatomic,readonly) NSMutableDictionary<NSString *,EPPowerGroup *> *groups;
@property(nonatomic,copy) NSString *detailKey;
@property(nonatomic) NSUInteger detailOffset;
- (void)add:(EPBatteryReading *)point;
- (void)finish;
@end

@implementation EPPowerReport {
    NSUInteger _stride, _count, _savedIntervals;
    NSDictionary *_tail;
    EPPowerGroup *_previousGroup;
    EPPowerInterval *_interval;
}
- (instancetype)init {
    if ((self = [super init])) {
        _points = [NSMutableArray array];
        _groups = [NSMutableDictionary dictionary];
        _stride = 1;
    }
    return self;
}
- (void)add:(EPBatteryReading *)point {
    if (!point || point.end < _start || point.begin > _end) return;
    uint64_t begin = MAX(point.begin,_start), end = MIN(point.end,_end);
    if (end <= begin && point.begin < _start) return;
    double elapsed = (end-begin)/1e6;
    _duration += elapsed;
    for (NSUInteger i = 0; i < MetricCount; ++i)
        accumulate(&stats[i],EPNumber(point.values,keys[i],NAN),elapsed);
    if (_last && _last.segment == point.segment && point.begin > _start &&
        _last.values[keys[Percent]] && point.values[keys[Percent]]) {
        _delta += [point.values[keys[Percent]] doubleValue]-[_last.values[keys[Percent]] doubleValue];
        _hasDelta = YES;
    }
    NSString *groupKey, *title;
    if (point.mixed) {
        groupKey = @"mixed";
        title = @"混合区间 · 前台发生切换";
    } else if (point.unknown || !point.bundle.length) {
        groupKey = @"unknown";
        title = @"前台身份不完整";
    } else {
        groupKey = [@"app/" stringByAppendingString:point.bundle];
        title = point.process.length && ![point.process isEqual:point.bundle] ?
            [NSString stringWithFormat:@"%@ · %@",point.process,point.bundle] : point.bundle;
        if (_groups.count >= 256 && !_groups[groupKey]) {
            groupKey = @"others";
            title = @"其他前台应用合计";
        }
    }
    NSMutableDictionary *entry = point.values.mutableCopy;
    entry[@"x"] = @((begin-_origin)/1e6);
    entry[@"segment"] = @(point.segment);
    entry[@"foreground"] = title;
    if (elapsed > 0) {
        EPPowerGroup *group = _groups[groupKey];
        if (!group) {
            group = [EPPowerGroup new];
            group.key = groupKey;
            group.title = title;
            group.intervals = [NSMutableArray array];
            _groups[groupKey] = group;
        }
        BOOL continuous = group == _previousGroup && _last.end == begin && _last.segment == point.segment;
        if ([groupKey isEqual:@"others"] && ![_last.bundle isEqual:point.bundle]) continuous = NO;
        if (!continuous) {
            NSUInteger index = group.intervalCount++;
            // 实时窗口最多 2400 条。长录制仅缓存有限明细，超出时按组分批读取。
            BOOL save = _savedIntervals < 4096 || index < intervalPageSize;
            if (_detailKey) save = [groupKey isEqual:_detailKey] && index >= _detailOffset && index-_detailOffset < intervalBatchSize;
            _interval = nil;
            if (save) {
                _interval = [EPPowerInterval new];
                _interval.begin = begin;
                _interval.anchor = entry;
                [group.intervals addObject:_interval];
                ++_savedIntervals;
            }
        }
        _previousGroup = group;
        _interval.end = end;
        group.duration += elapsed;
        if (point.values[keys[Watts]]) {
            double energy = elapsed * [point.values[keys[Watts]] doubleValue];
            group.powerTime += elapsed;
            group.wattSeconds += energy;
            _interval.powerTime += elapsed;
            _interval.wattSeconds += energy;
        }
        if (point.values[keys[Celsius]]) {
            group.temperatureTime += elapsed;
            group.temperatureSeconds += elapsed * [point.values[keys[Celsius]] doubleValue];
        }
    } else _previousGroup = nil;
    _last = point;
    if (_detailKey) return;
    // 抽样只影响绘图，区间起止点成对保留。
    if (_points.count >= 4800) {
        NSMutableArray *compact = [NSMutableArray arrayWithCapacity:2400];
        for (NSUInteger i = 0; i < _points.count; i += 4) {
            [compact addObject:_points[i]];
            [compact addObject:_points[i+1]];
        }
        _points = compact;
        _stride *= 2;
        _reduced = YES;
    }
    NSMutableDictionary *finish = entry.mutableCopy;
    finish[@"x"] = @((end-_origin)/1e6);
    _tail = finish;
    if (_count++ % _stride == 0) {
        [_points addObject:entry];
        [_points addObject:finish];
    }
}
- (void)finish {
    if (_tail && _points.lastObject != _tail) [_points addObject:_tail];
}
@end

@interface EPPowerHistory : NSObject
@property(nonatomic,copy) NSString *failure, *stamp;
@property(nonatomic,copy) NSArray<EPPowerReport *> *reports, *selected;
@property(nonatomic,strong) EPRecording *recording;
@property(nonatomic,strong) EPLibraryFile *file;
- (void)scan:(EPRecording *)recording range:(NSDictionary *)range task:(NSOperation *)task;
@end

static NSArray<EPPowerReport *> *reportsForRange(uint64_t origin, uint64_t from, uint64_t through) {
    NSArray *reports = @[[EPPowerReport new],[EPPowerReport new],[EPPowerReport new]];
    for (EPPowerReport *report in reports) {
        report.origin = origin;
        report.start = origin+from;
        report.end = origin+through;
    }
    return reports;
}

static NSString *scanBattery(EPRecording *recording, NSOperation *task, BOOL (^include)(EPBatteryReading *)) {
    EPPowerStream *stream = [EPPowerStream new];
    NSUInteger count = 0;
    for (NSUInteger i = 0; i < recording.pages; ++i) @autoreleasepool {
        if (task.cancelled) return nil;
        EPRecording *page = i == recording.page ? recording : [recording readPage:i];
        if (page.failure) return page.failure;
        for (NSDictionary *point in page.points) @autoreleasepool {
            if (task.cancelled) return nil;
            NSDictionary *sample = [page sampleAt:point];
            if (!sample) return @"无法读取电池样本，请重新打开录制";
            EPBatteryReading *completed = [stream consume:sample];
            if (completed && !include(completed)) return nil;
            ++count;
        }
    }
    if (count != [recording.footer[@"samples"] unsignedIntegerValue]) return @"录制样本数量不一致";
    if (stream.latest && !task.cancelled) include(stream.latest);
    return nil;
}

@implementation EPPowerHistory
- (void)include:(EPBatteryReading *)point {
    if (!point) return;
    [_reports[0] add:point];
    [_selected[0] add:point];
    if (point.direction) {
        NSUInteger mode = point.direction < 0 ? 1 : 2;
        [_reports[mode] add:point];
        [_selected[mode] add:point];
    }
}
- (void)scan:(EPRecording *)recording range:(NSDictionary *)range task:(NSOperation *)task {
    uint64_t origin = [recording.header[@"session"][@"started_us"] unsignedLongLongValue];
    uint64_t length = [recording.footer[@"duration_us"] unsignedLongLongValue];
    _reports = reportsForRange(origin,0,length);
    if (range[@"from_us"] || range[@"through_us"]) {
        uint64_t from = [range[@"from_us"] unsignedLongLongValue];
        uint64_t through = [(range[@"through_us"] ?: recording.footer[@"duration_us"]) unsignedLongLongValue];
        if (from > through || through > length) { _failure = @"录制时段超出范围"; return; }
        _selected = reportsForRange(origin,from,through);
    }
    _failure = scanBattery(recording,task,^BOOL(EPBatteryReading *point) {
        [self include:point];
        return YES;
    });
    if (task.cancelled || _failure) return;
    for (EPPowerReport *report in _reports) [report finish];
    for (EPPowerReport *report in _selected) [report finish];
    _stamp = recording.header[@"session"][@"started_utc"];
    for (EPPowerReport *report in [_reports arrayByAddingObjectsFromArray:_selected ?: @[]]) {
        for (EPPowerGroup *group in report.groups.allValues) {
            if (group.intervalCount > group.intervals.count) {
                _recording = recording;
                return;
            }
        }
    }
}
@end

static NSOperationQueue *powerReads(void) {
    static NSOperationQueue *queue;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        queue = [NSOperationQueue new];
        queue.maxConcurrentOperationCount = 1;
        queue.qualityOfService = NSQualityOfServiceUtility;
    });
    return queue;
}

static EPPowerHistory *loadHistory(EPLibraryFile *file, EPRecording *base, NSOperation *task, NSFileCoordinator *coordinator) {
    EPPowerHistory *history = [EPPowerHistory new];
    history.file = file;
    if (base && (base.failure || !base.footer)) {
        history.failure = base.failure ?: @"电池历史需要带完整校验信息的录制";
        return history;
    }
    if (!file.isCurrent) { history.failure = @"录制文件已变化，请重新选择"; return history; }
    NSError *error = nil;
    [coordinator coordinateReadingItemAtURL:file.url options:0 error:&error byAccessor:^(NSURL *url) {
        if (task.cancelled) return;
        EPRecording *recording = [[EPRecording alloc] initWithURL:url];
        if (task.cancelled) return;
        if (recording.failure || !recording.footer) {
            history.failure = recording.failure ?: @"录制中断，缺少完整校验信息";
            return;
        }
        if (base && (![base.footer isEqual:recording.footer] || ![base.header isEqual:recording.header])) {
            history.failure = @"录制内容已变化，请重新打开";
            return;
        }
        [history scan:recording range:base.selection task:task];
        if (!task.cancelled && !file.isCurrent) history.failure = @"读取期间录制发生变化，请重新选择";
    }];
    if (error) history.failure = error.localizedDescription;
    return history;
}

static NSString *readIntervals(EPPowerHistory *archive, EPPowerReport *detail, NSInteger mode,
                               NSOperation *task, NSFileCoordinator *coordinator) {
    __block NSString *failure = nil;
    NSError *error = nil;
    [coordinator coordinateReadingItemAtURL:archive.file.url options:0 error:&error byAccessor:^(NSURL *url) {
        if (task.cancelled) return;
        if (![archive.recording.url isEqual:url] || !archive.file.isCurrent) {
            failure = @"录制已变化，请重新选择";
            return;
        }
        failure = scanBattery(archive.recording,task,^BOOL(EPBatteryReading *point) {
            if (point.begin > detail.end) return NO;
            if (!mode || point.direction == (mode == 1 ? -1 : 1)) [detail add:point];
            return detail.groups[detail.detailKey].intervalCount <= detail.detailOffset + intervalBatchSize;
        });
        if (!task.cancelled && !archive.file.isCurrent) failure = @"读取期间录制发生变化，请重新选择";
    }];
    return error.localizedDescription ?: failure;
}

static UILabel *textLabel(CGFloat size, UIColor *color) {
    UILabel *label = [UILabel new];
    label.font = [EPTheme mono:size weight:size >= 18 ? UIFontWeightSemibold : UIFontWeightMedium];
    label.textColor = color;
    label.numberOfLines = 0;
    return label;
}

static UIStackView *stack(NSArray<UIView *> *views, BOOL horizontal) {
    UIStackView *group = [[UIStackView alloc] initWithArrangedSubviews:views];
    group.axis = horizontal ? UILayoutConstraintAxisHorizontal : UILayoutConstraintAxisVertical;
    group.spacing = 10;
    if (horizontal) group.distribution = UIStackViewDistributionFillEqually;
    return group;
}

static EPCard *panel(NSString *title, NSArray<UIView *> *views) {
    EPCard *card = [[EPCard alloc] initWithTitle:title];
    card.layer.borderWidth = .75;
    card.layer.borderColor = [UIColor colorWithWhite:1 alpha:.10].CGColor;
    UIView *content = stack(views,NO);
    content.translatesAutoresizingMaskIntoConstraints = NO;
    [card.contentView addSubview:content];
    [NSLayoutConstraint activateConstraints:@[
        [content.leadingAnchor constraintEqualToAnchor:card.contentView.leadingAnchor],
        [content.trailingAnchor constraintEqualToAnchor:card.contentView.trailingAnchor],
        [content.topAnchor constraintEqualToAnchor:card.contentView.topAnchor],
        [content.bottomAnchor constraintEqualToAnchor:card.contentView.bottomAnchor]]];
    return card;
}

static UISegmentedControl *picker(NSArray *titles, NSString *identifier, id target, SEL action) {
    UISegmentedControl *control = [[UISegmentedControl alloc] initWithItems:titles];
    control.selectedSegmentIndex = 0;
    control.accessibilityIdentifier = identifier;
    control.selectedSegmentTintColor = [EPTheme.accent colorWithAlphaComponent:.34];
    [control addTarget:target action:action forControlEvents:UIControlEventValueChanged];
    return control;
}

static NSString *intervalTime(uint64_t time) {
    uint64_t ms = time / 1000;
    return [NSString stringWithFormat:@"%@.%03u",EPDuration(ms/1000),(unsigned)(ms%1000)];
}

static NSString *netEnergy(double wattSeconds, double coverage) {
    return coverage > 0 ? [NSString stringWithFormat:@"%+.2f mWh",wattSeconds/3.6] : @"—";
}

static UIButton *powerButton(NSString *identifier, id target, SEL action) {
    UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem];
    button.accessibilityIdentifier = identifier;
    button.contentHorizontalAlignment = UIControlContentHorizontalAlignmentLeading;
    [button.heightAnchor constraintGreaterThanOrEqualToConstant:44].active = YES;
    [button addTarget:target action:action forControlEvents:UIControlEventTouchUpInside];
    return button;
}

static void configureRow(UIButton *button, NSString *symbol, NSString *title, NSString *detail) {
    UIButtonConfiguration *config = UIButtonConfiguration.plainButtonConfiguration;
    config.image = [UIImage systemImageNamed:symbol];
    config.imagePadding = 8;
    config.baseForegroundColor = EPTheme.accent;
    config.contentInsets = NSDirectionalEdgeInsetsMake(7,4,7,4);
    config.titleAlignment = UIButtonConfigurationTitleAlignmentLeading;
    config.titleLineBreakMode = config.subtitleLineBreakMode = NSLineBreakByWordWrapping;
    config.attributedTitle = [[NSAttributedString alloc] initWithString:title attributes:@{
        NSFontAttributeName:[EPTheme font:15 weight:UIFontWeightSemibold],NSForegroundColorAttributeName:EPTheme.text}];
    config.attributedSubtitle = [[NSAttributedString alloc] initWithString:detail attributes:@{
        NSFontAttributeName:[EPTheme mono:14 weight:UIFontWeightMedium],NSForegroundColorAttributeName:EPTheme.subtext}];
    button.configuration = config;
    button.accessibilityLabel = title;
    button.accessibilityValue = detail;
}

@interface EPPowerPicker : UITableViewController
@property(nonatomic,copy) NSArray<EPLibraryFile *> *files;
@property(nonatomic,copy) void (^choose)(EPLibraryFile *file);
@end

@implementation EPPowerPicker
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"选择本地录制";
    self.navigationItem.leftBarButtonItem = [[UIBarButtonItem alloc] initWithBarButtonSystemItem:UIBarButtonSystemItemCancel
        target:self action:@selector(close)];
    self.tableView.backgroundColor = EPTheme.background;
    [self.tableView registerClass:UITableViewCell.class forCellReuseIdentifier:@"recording"];
}
- (void)close { [self dismissViewControllerAnimated:YES completion:nil]; }
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    (void)table; (void)section;
    return _files.count;
}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    EPLibraryFile *file = _files[path.row];
    UITableViewCell *cell = [table dequeueReusableCellWithIdentifier:@"recording" forIndexPath:path];
    UIListContentConfiguration *content = [UIListContentConfiguration subtitleCellConfiguration];
    NSString *date = file.summary.startedUTC ?: [NSDateFormatter localizedStringFromDate:file.modified
        dateStyle:NSDateFormatterMediumStyle timeStyle:NSDateFormatterMediumStyle];
    content.text = [NSString stringWithFormat:@"%@   ·   %@",date,file.summary.duration ?: EPBytes(file.bytes)];
    content.secondaryText = file.url.lastPathComponent;
    content.secondaryTextProperties.numberOfLines = 2;
    cell.contentConfiguration = content;
    cell.backgroundColor = EPTheme.card;
    cell.accessoryType = UITableViewCellAccessoryDisclosureIndicator;
    return cell;
}
- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)path {
    table.userInteractionEnabled = NO;
    self.choose(_files[path.row]);
}
@end

@interface EPPowerController () <UIScrollViewDelegate>
@end

@implementation EPPowerController {
    NSMutableArray<EPBatteryReading *> *_history;
    EPPowerStream *_stream;
    uint64_t _lastRender;
    BOOL _scrolling, _visible;
    UIScrollView *_scroll;
    UIStackView *_tiles, *_filters, *_columns;
    UILabel *_level, *_status, *_duration, *_energy, *_cursor;
    UIProgressView *_meter;
    EPStatTile *_live[4];
    UILabel *_cells[MetricCount][3];
    UISegmentedControl *_mode, *_period, *_metric, *_secondMetric, *_sort;
    EPLineChart *_chart, *_secondChart;
    UIButton *_follow;
    NSOperationQueue *_catalogQueue;
    NSOperation *_readTask;
    NSFileCoordinator *_readCoordinator;
    EPRecording *_base;
    EPLibraryFile *_file;
    EPPowerHistory *_archive;
    EPPowerReport *_report;
    UILabel *_source, *_coverage, *_pageLabel;
    UIButton *_previous, *_next;
    UIStackView *_groupRows, *_pager;
    NSArray<EPPowerGroup *> *_shownGroups;
    EPPowerGroup *_expanded;
    UIStackView *_intervalRows;
    UILabel *_intervalStatus;
    NSArray<EPPowerInterval *> *_batch;
    NSUInteger _batchOffset;
    EPPowerInterval *_located;
    NSUInteger _groupPage, _generation;
}

- (instancetype)initWithRecording:(EPRecording *)recording {
    if ((self = [super initWithNibName:nil bundle:nil])) _base = recording;
    return self;
}

- (void)dealloc {
    [_readTask cancel];
    [_readCoordinator cancel];
    [_catalogQueue cancelAllOperations];
}

- (void)cancelPowerRead {
    [_readTask cancel];
    [_readCoordinator cancel];
    _readTask = nil;
    _readCoordinator = nil;
}

- (void)cancelReads {
    ++_generation;
    [self cancelPowerRead];
    [_catalogQueue cancelAllOperations];
}

- (void)readPower:(id (^)(NSOperation *, NSFileCoordinator *))read completion:(void (^)(EPPowerController *, id))completion {
    [self cancelPowerRead];
    NSUInteger generation = _generation;
    NSFileCoordinator *coordinator = [[NSFileCoordinator alloc] initWithFilePresenter:nil];
    NSBlockOperation *operation = [NSBlockOperation new];
    __weak NSBlockOperation *weakTask = operation;
    __weak EPPowerController *weak = self;
    [operation addExecutionBlock:^{
        NSOperation *task = weakTask;
        if (task.cancelled) return;
        id result = read(task,coordinator);
        if (task.cancelled) return;
        dispatch_async(dispatch_get_main_queue(),^{
            EPPowerController *owner = weak;
            if (!owner || task.cancelled || generation != owner->_generation || !owner->_visible || owner->_readTask != task) return;
            owner->_readTask = nil;
            owner->_readCoordinator = nil;
            completion(owner,result);
        });
    }];
    _readTask = operation;
    _readCoordinator = coordinator;
    [powerReads() addOperation:operation];
}

- (BOOL)historical { return _base || _file; }

- (void)updateSample:(NSDictionary *)sample {
    NSAssert(NSThread.isMainThread,@"电池样本需要在主线程更新");
    if ([self historical]) return;
    uint64_t time = counter(sample,@"t_us");
    if (!time || time <= _stream.time) return;
    if (!_history) {
        _history = [NSMutableArray array];
        _stream = [EPPowerStream new];
        [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(enteredBackground:)
            name:UIApplicationDidEnterBackgroundNotification object:nil];
    }
    EPBatteryReading *previous = _stream.latest;
    [_stream consume:sample];
    if (_stream.latest && _stream.latest != previous) [_history addObject:_stream.latest];
    while (_history.count && (_history.count > 2400 || time-_history.firstObject.end > windows[3]*second))
        [_history removeObjectAtIndex:0];
    if (!_visible || _scrolling) return;
    if (_stream.latest != previous || time-_lastRender >= second) [self refresh];
}

- (void)enteredBackground:(NSNotification *)notification {
    (void)notification;
    _stream.latest = nil;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = [self historical] ? @"录制电池统计" : @"电池统计";
    _catalogQueue = [NSOperationQueue new];
    _catalogQueue.maxConcurrentOperationCount = 1;
    _catalogQueue.qualityOfService = NSQualityOfServiceUtility;
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"选择录制" style:UIBarButtonItemStylePlain
        target:self action:@selector(chooseRecording)];
    self.navigationItem.rightBarButtonItem.accessibilityIdentifier = @"power.recordings";
    self.view.backgroundColor = EPTheme.background;
    UIScrollView *scroll = [UIScrollView new];
    _scroll = scroll;
    scroll.translatesAutoresizingMaskIntoConstraints = NO;
    scroll.alwaysBounceVertical = YES;
    scroll.delegate = self;
    [self.view addSubview:scroll];
    _level = textLabel(32,EPTheme.text);
    _level.accessibilityIdentifier = @"power.level";
    _status = textLabel(14,EPTheme.subtext);
    _status.textAlignment = NSTextAlignmentRight;
    _status.accessibilityIdentifier = @"power.status";
    _meter = [[UIProgressView alloc] initWithProgressViewStyle:UIProgressViewStyleDefault];
    _meter.trackTintColor = EPTheme.divider;
    [_meter.heightAnchor constraintEqualToConstant:7].active = YES;
    NSArray *names = @[@"净功率",@"电流",@"电压",@"温度",@"电量"];
    for (NSUInteger i = 0; i < 4; i++) {
        EPStatTile *tile = [[EPStatTile alloc] initWithCaption:names[i]];
        tile.backgroundColor = [EPTheme.cardAlt colorWithAlphaComponent:.62];
        tile.valueLabel.font = [EPTheme mono:22 weight:UIFontWeightSemibold];
        tile.valueLabel.accessibilityIdentifier = [@"power.live." stringByAppendingString:keys[i]];
        _live[i] = tile;
    }
    _tiles = stack(@[stack(@[_live[0],_live[1]],YES),stack(@[_live[2],_live[3]],YES)],YES);
    EPCard *battery = panel([self historical] ? @"所选时段末次读数" : @"当前电池",@[stack(@[_level,_status],YES),_meter,_tiles]);
    _source = textLabel(14,EPTheme.subtext);
    _source.accessibilityIdentifier = @"power.source";
    _source.hidden = ![self historical];
    _mode = picker(@[@"全部",@"放电",@"充电"],@"power.mode",self,@selector(changeRange));
    if ([self historical]) {
        if (_base.selection[@"from_us"] || _base.selection[@"through_us"])
            _period = picker(@[@"回看选区",@"整段录制"],@"power.period",self,@selector(changeRange));
    } else {
        _period = picker(@[@"5 分钟",@"15 分钟",@"1 小时",@"6 小时"],@"power.period",self,@selector(changeRange));
    }
    _filters = stack(_period ? @[_mode,_period] : @[_mode],YES);
    NSArray *metrics = @[@"功率",@"电流",@"电压",@"温度",@"电量"];
    _metric = picker(metrics,@"power.metric",self,@selector(changeMetric));
    _secondMetric = picker(metrics,@"power.secondary.metric",self,@selector(changeMetric));
    _secondMetric.selectedSegmentIndex = Celsius;
    _chart = [EPLineChart new];
    _chart.accessibilityIdentifier = @"power.chart";
    _secondChart = [EPLineChart new];
    _secondChart.accessibilityIdentifier = @"power.secondary.chart";
    __weak EPPowerController *weak = self;
    for (EPLineChart *chart in @[_chart,_secondChart]) {
        chart.emptyText = @"当前时段没有有效读数";
        [chart.heightAnchor constraintEqualToConstant:175].active = YES;
        chart.inspect = ^(NSUInteger index) { [weak inspect:index]; };
    }
    _cursor = textLabel(14,EPTheme.text);
    _cursor.accessibilityIdentifier = @"power.cursor";
    _cursor.isAccessibilityElement = YES;
    _follow = [UIButton buttonWithType:UIButtonTypeSystem];
    [_follow setTitle:[self historical] ? @"返回末尾" : @"跟随最新" forState:UIControlStateNormal];
    _follow.accessibilityIdentifier = @"power.follow";
    [_follow addTarget:self action:@selector(changeRange) forControlEvents:UIControlEventTouchUpInside];
    UIStackView *readout = stack(@[_cursor,_follow],YES);
    readout.distribution = UIStackViewDistributionFill;
    [_follow setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [_follow setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    EPCard *trend = panel(@"电池趋势",@[_metric,_chart,readout,_secondMetric,_secondChart]);
    _duration = textLabel(15,EPTheme.text);
    _duration.accessibilityIdentifier = @"power.duration";
    _energy = textLabel(15,EPTheme.accent);
    _energy.accessibilityIdentifier = @"power.energy";
    NSMutableArray *rows = [NSMutableArray arrayWithObjects:_duration,_energy,nil];
    for (NSInteger i = -1; i < (NSInteger)MetricCount; i++) {
        NSMutableArray *columns = [NSMutableArray array];
        for (NSInteger column = 0; column < 4; column++) {
            UILabel *cell = textLabel(14,column == 2 && i >= 0 ? EPTheme.text : EPTheme.subtext);
            cell.numberOfLines = 1;
            cell.adjustsFontSizeToFitWidth = YES;
            cell.minimumScaleFactor = .65;
            cell.textAlignment = column ? NSTextAlignmentRight : NSTextAlignmentLeft;
            if (i < 0) cell.text = @[@"指标",@"最低",@"时间均值",@"最高"][column];
            else if (!column) cell.text = [NSString stringWithFormat:@"%@ %@",names[i],units[i]];
            else _cells[i][column-1] = cell;
            [columns addObject:cell];
        }
        [rows addObject:stack(columns,YES)];
    }
    UILabel *note = textLabel(13,EPTheme.subtext);
    note.text = @"正值流入电池，负值流出电池。均值按有效时间加权，采样中断处停止累计。";
    [rows addObject:note];
    _coverage = textLabel(14,EPTheme.subtext);
    _coverage.accessibilityIdentifier = @"power.coverage";
    _sort = picker(@[@"有效时长",@"净能量"],@"power.sort",self,@selector(changeSort));
    UILabel *explanation = textLabel(13,EPTheme.subtext);
    explanation.text = @"应用名称仅标记前台时段。功率和净能量均为整机电池端读数，包含后台活动。跨应用的读数单列为混合区间。";
    _groupRows = stack(@[],NO);
    _previous = [UIButton buttonWithType:UIButtonTypeSystem];
    _next = [UIButton buttonWithType:UIButtonTypeSystem];
    [_previous setTitle:@"上一页" forState:UIControlStateNormal];
    [_next setTitle:@"下一页" forState:UIControlStateNormal];
    for (UIButton *button in @[_previous,_next])
        [button addTarget:self action:@selector(changeGroupPage:) forControlEvents:UIControlEventTouchUpInside];
    _pageLabel = textLabel(14,EPTheme.subtext);
    _pageLabel.textAlignment = NSTextAlignmentCenter;
    _pager = stack(@[_previous,_pageLabel,_next],YES);
    _pager.hidden = YES;
    EPCard *groups = panel(@"前台时段 · 整机电池统计",@[explanation,_coverage,_sort,_groupRows,_pager]);
    _columns = stack(@[trend,stack(@[panel(@"时段统计",rows),groups],NO)],NO);
    UIStackView *body = stack(@[_source,battery,_filters,_columns],NO);
    body.spacing = 16;
    body.translatesAutoresizingMaskIntoConstraints = NO;
    [scroll addSubview:body];
    UILayoutGuide *guide = scroll.contentLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [scroll.leadingAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.leadingAnchor],
        [scroll.trailingAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.trailingAnchor],
        [scroll.topAnchor constraintEqualToAnchor:self.view.topAnchor],
        [scroll.bottomAnchor constraintEqualToAnchor:self.view.bottomAnchor],
        [body.leadingAnchor constraintEqualToAnchor:guide.leadingAnchor constant:18],
        [body.trailingAnchor constraintEqualToAnchor:guide.trailingAnchor constant:-18],
        [body.topAnchor constraintEqualToAnchor:guide.topAnchor constant:16],
        [body.bottomAnchor constraintEqualToAnchor:guide.bottomAnchor constant:-24],
        [body.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor constant:-36]]];
    [self changeMetric];
}

- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    CGFloat width = self.view.safeAreaLayoutGuide.layoutFrame.size.width;
    UILayoutConstraintAxis axis = width >= 650 ? UILayoutConstraintAxisHorizontal : UILayoutConstraintAxisVertical;
    if (_tiles.axis != axis) _tiles.axis = _filters.axis = axis;
    BOOL wide = width >= 880;
    if ((_columns.axis == UILayoutConstraintAxisHorizontal) == wide) return;
    _columns.axis = wide ? UILayoutConstraintAxisHorizontal : UILayoutConstraintAxisVertical;
    _columns.distribution = wide ? UIStackViewDistributionFillEqually : UIStackViewDistributionFill;
    _columns.alignment = wide ? UIStackViewAlignmentTop : UIStackViewAlignmentFill;
}

- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    if (_visible) return;
    _visible = YES;
    if ([self historical] && !_archive) [self loadRecording];
    else [self changeRange];
}

- (void)viewDidDisappear:(BOOL)animated {
    [super viewDidDisappear:animated];
    if (self.presentedViewController && self.navigationController.topViewController == self) return;
    _visible = _scrolling = NO;
    [self cancelReads];
    self.navigationItem.rightBarButtonItem.enabled = YES;
}

- (void)chooseRecording {
    if (self.presentedViewController || !self.navigationItem.rightBarButtonItem.enabled) return;
    self.navigationItem.rightBarButtonItem.enabled = NO;
    NSUInteger generation = _generation;
    __weak EPPowerController *weak = self;
    [_catalogQueue addOperationWithBlock:^{
        NSError *error = nil;
        NSArray *files = [EPLibraryFile filesExcept:@"" error:&error];
        dispatch_async(dispatch_get_main_queue(),^{
            EPPowerController *owner = weak;
            if (!owner || generation != owner->_generation || !owner->_visible || owner.navigationController.topViewController != owner) return;
            owner.navigationItem.rightBarButtonItem.enabled = YES;
            if (!files.count) {
                NSString *message = error.localizedDescription ?: @"请先在录制记录中取回或导入文件。";
                UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"没有可用的本地录制" message:message
                    preferredStyle:UIAlertControllerStyleAlert];
                [alert addAction:[UIAlertAction actionWithTitle:@"知道了" style:UIAlertActionStyleDefault handler:nil]];
                [owner presentViewController:alert animated:YES completion:nil];
                return;
            }
            EPPowerPicker *picker = [[EPPowerPicker alloc] initWithStyle:UITableViewStyleInsetGrouped];
            picker.files = files;
            picker.choose = ^(EPLibraryFile *file) {
                EPPowerController *parent = weak;
                if (!parent || generation != parent->_generation || parent.navigationController.topViewController != parent) return;
                [parent cancelReads];
                NSUInteger selection = parent->_generation;
                [parent dismissViewControllerAnimated:YES completion:^{
                    UINavigationController *nav = parent.navigationController;
                    if (selection != parent->_generation || nav.topViewController != parent) return;
                    EPPowerController *history = [EPPowerController new];
                    history->_file = file;
                    if ([parent historical]) {
                        NSMutableArray *pages = nav.viewControllers.mutableCopy;
                        pages[pages.count-1] = history;
                        [nav setViewControllers:pages animated:YES];
                    } else [nav pushViewController:history animated:YES];
                }];
            };
            UINavigationController *nav = [[UINavigationController alloc] initWithRootViewController:picker];
            nav.modalPresentationStyle = UIModalPresentationFormSheet;
            [owner presentViewController:nav animated:YES completion:nil];
        });
    }];
}

- (void)loadRecording {
    [self cancelReads];
    EPRecording *base = _base;
    EPLibraryFile *file = _file;
    _archive = nil;
    _source.textColor = EPTheme.subtext;
    _source.text = @"正在校验录制并统计整机电池读数";
    self.navigationItem.rightBarButtonItem.enabled = YES;
    _period.enabled = _mode.enabled = NO;
    [self changeRange];
    [self readPower:^id(NSOperation *task, NSFileCoordinator *coordinator) {
        EPLibraryFile *input = file ?: [[EPLibraryFile alloc] initWithURL:base.url];
        return loadHistory(input,base,task,coordinator);
    } completion:^(EPPowerController *owner, id result) {
        EPPowerHistory *archive = result;
        if (archive.failure || !archive.reports.count) {
            owner->_source.textColor = EPTheme.orange;
            owner->_source.text = archive.failure ?: @"无法读取录制，请重新选择";
            return;
        }
        owner->_archive = archive;
        owner->_period.enabled = owner->_mode.enabled = YES;
        [owner changeRange];
    }];
}

- (void)scrollViewWillBeginDragging:(UIScrollView *)scrollView {
    (void)scrollView;
    _scrolling = YES;
}

- (void)scrollViewDidEndDragging:(UIScrollView *)scrollView willDecelerate:(BOOL)decelerate {
    if (!decelerate) [self scrollViewDidEndDecelerating:scrollView];
}

- (void)scrollViewDidEndDecelerating:(UIScrollView *)scrollView {
    (void)scrollView;
    _scrolling = NO;
    if (![self historical]) [self refresh];
}

- (void)changeRange {
    [self collapseGroup];
    _groupPage = 0;
    _located = nil;
    _chart.cursor = _secondChart.cursor = -1;
    _follow.enabled = NO;
    [self refresh];
}

- (void)changeMetric {
    PowerMetric metric = _metric.selectedSegmentIndex;
    PowerMetric other = _secondMetric.selectedSegmentIndex;
    _chart.metric = keys[metric];
    _chart.unit = units[metric];
    _chart.tint = @[EPTheme.accent,EPTheme.good,EPTheme.warn,EPTheme.orange,EPTheme.accent][metric];
    _secondChart.metric = keys[other];
    _secondChart.unit = units[other];
    _secondChart.tint = @[EPTheme.accent,EPTheme.good,EPTheme.warn,EPTheme.orange,EPTheme.accent][other];
    [self updateCursor];
}

- (void)inspect:(NSUInteger)index {
    if (index >= _chart.points.count) return;
    if (_located && ![_chart.points[index] isEqual:_located.anchor]) _located = nil;
    _chart.cursor = _secondChart.cursor = index;
    _follow.enabled = YES;
    [self updateCursor];
}

- (void)updateCursor {
    BOOL inspecting = _chart.cursor >= 0;
    NSDictionary *point = inspecting ? _chart.points[_chart.cursor] : _chart.points.lastObject;
    if (!point) { _cursor.text = @"—"; return; }
    PowerMetric metric = _metric.selectedSegmentIndex;
    PowerMetric other = _secondMetric.selectedSegmentIndex;
    NSString *time = intervalTime((uint64_t)llround([point[@"x"] doubleValue]*1e6));
    if (_located) time = [NSString stringWithFormat:@"%@ 至 %@ · 起点",time,intervalTime(_located.end-_report.origin)];
    _cursor.text = [NSString stringWithFormat:@"%@    %@ %@    %@ %@\n%@",time,
        [_metric titleForSegmentAtIndex:metric],valueText(metric,EPNumber(point,keys[metric],NAN),YES),
        [_secondMetric titleForSegmentAtIndex:other],valueText(other,EPNumber(point,keys[other],NAN),YES),point[@"foreground"]];
}

- (void)showReading:(EPBatteryReading *)latest {
    NSDictionary *values = latest.values;
    double level = EPNumber(values,keys[Percent],NAN);
    _level.text = valueText(Percent,level,YES);
    _meter.progress = isfinite(level) ? level/100 : 0;
    _meter.alpha = isfinite(level) ? 1 : 0;
    UIColor *flowColor = latest.direction > 0 ? EPTheme.good : latest.direction < 0 ? EPTheme.orange : EPTheme.accent;
    _meter.progressTintColor = flowColor;
    NSMutableArray *state = [NSMutableArray array];
    if (latest && latest.external >= 0) [state addObject:latest.external ? @"外接电源" : @"电池供电"];
    if (latest && latest.charging >= 0) [state addObject:latest.charging ? @"系统充电中" : @"系统未充电"];
    NSString *empty = [self historical] ? @"时段内无有效读数" : @"等待电池读数";
    _status.text = state.count ? [state componentsJoinedByString:@" · "] : (latest ? @"供电状态未知" : empty);
    NSString *flow = latest.direction > 0 ? @"流入电池" : latest.direction < 0 ? @"流出电池" : @"无净流动";
    NSArray *details = @[flow,@"瞬时电流",@"电池端电压",@"电池温度"];
    for (NSUInteger i = 0; i < 4; i++) {
        double value = EPNumber(values,keys[i],NAN);
        [_live[i] setValue:valueText(i,value,YES) detail:isfinite(value) ? details[i] : @"暂无读数"
                     tint:i < 2 ? flowColor : EPTheme.text];
    }
}

- (EPPowerReport *)liveReport {
    EPPowerReport *report = [EPPowerReport new];
    uint64_t window = windows[_period.selectedSegmentIndex]*second;
    report.end = _stream.time;
    report.start = MAX(_history.firstObject.begin,report.end-MIN(window,report.end));
    report.origin = report.start;
    NSInteger direction = _mode.selectedSegmentIndex == 1 ? -1 : _mode.selectedSegmentIndex == 2 ? 1 : 0;
    for (EPBatteryReading *point in _history) {
        if (!direction || point.direction == direction) [report add:point];
    }
    [report finish];
    return report;
}

- (void)refresh {
    _lastRender = _stream.time;
    if (![self historical]) [self showReading:_stream.latest];
    if (_chart.cursor >= 0 || _expanded) return;
    NSArray<EPPowerReport *> *reports = _period && _period.selectedSegmentIndex == 0 && _archive.selected ? _archive.selected : _archive.reports;
    _report = [self historical] ? reports[_mode.selectedSegmentIndex] : [self liveReport];
    if (!_report) _report = [EPPowerReport new];
    if (_archive) {
        _source.text = [NSString stringWithFormat:@"%@    ·    %@ 至 %@\n按录制起点计时，包含时段内全部前台应用。",
            _archive.stamp,EPDuration((_report.start-_report.origin)/1e6),EPDuration((_report.end-_report.origin)/1e6)];
    }
    if ([self historical]) [self showReading:_report.last];
    MetricStats *stats = _report->stats;
    double duration = _report.duration;
    _chart.points = _secondChart.points = _report.points.copy;
    [self updateCursor];
    NSString *change = _report.hasDelta ? [NSString stringWithFormat:@"%+.0f 个百分点",_report.delta] : @"—";
    _duration.text = [NSString stringWithFormat:@"有效时间 %@    电量变化 %@",duration > 0 ? EPDuration(duration) : @"—",change];
    NSString *energy = netEnergy(stats[Watts].sum,stats[Watts].seconds);
    NSString *charge = stats[Milliamps].seconds > 0 ? [NSString stringWithFormat:@"%+.2f mAh",stats[Milliamps].sum/3600] : @"—";
    _energy.text = [NSString stringWithFormat:@"净能量 %@    净电荷量 %@",energy,charge];
    for (NSUInteger i = 0; i < MetricCount; i++) {
        MetricStats metric = stats[i];
        _cells[i][0].text = valueText(i,metric.measured ? metric.minimum : NAN,NO);
        _cells[i][1].text = metric.seconds > 0 ? [NSString stringWithFormat:@"%.*f",MAX(1,decimals[i]),metric.sum/metric.seconds] : @"—";
        _cells[i][2].text = valueText(i,metric.measured ? metric.maximum : NAN,NO);
    }
    double span = (_report.end-_report.start)/1e6;
    EPPowerReport *all = reports.firstObject;
    double covered = all ? all->stats[Watts].seconds : stats[Watts].seconds;
    NSString *scope = all || !_mode.selectedSegmentIndex ? @"时段功率覆盖" : @"所选流向占时段";
    NSMutableString *coverage = [NSMutableString string];
    if (span > 0) [coverage appendFormat:@"%@ %.2f / %.2f 秒（%.1f%%）",scope,covered,span,100*covered/span];
    if (_mode.selectedSegmentIndex) [coverage appendFormat:@"\n%@功率有效 %.2f 秒",[_mode titleForSegmentAtIndex:_mode.selectedSegmentIndex],stats[Watts].seconds];
    if (_report.reduced) [coverage appendString:@"\n曲线已抽样，统计使用全部有效区间"];
    if (!duration) [coverage appendString:[self historical] ? @"\n没有连续的有效电池区间" : @"\n等待连续读数"];
    _coverage.text = [coverage stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    [self showGroups];
}

- (void)changeSort {
    [self collapseGroup];
    _groupPage = 0;
    [self showGroups];
}

- (void)changeGroupPage:(UIButton *)button {
    [self collapseGroup];
    if (button == _next) ++_groupPage;
    else if (_groupPage) --_groupPage;
    [self showGroups];
}

- (void)collapseGroup {
    if (!_expanded) return;
    [self cancelPowerRead];
    [_intervalRows removeFromSuperview];
    _intervalRows = nil;
    _intervalStatus = nil;
    _expanded = nil;
    _batch = nil;
    _follow.enabled = _chart.cursor >= 0;
}

- (void)toggleGroup:(UIButton *)button {
    NSUInteger index = button.tag;
    if (index >= _shownGroups.count) return;
    EPPowerGroup *group = _shownGroups[index];
    BOOL opening = group != _expanded;
    [self collapseGroup];
    if (opening) {
        _expanded = group;
        _batch = group.intervals;
        _batchOffset = 0;
        if (![self historical]) _follow.enabled = YES;
    }
    [self showGroups];
    if (opening) [self showIntervalPage:0];
    else UIAccessibilityPostNotification(UIAccessibilityLayoutChangedNotification,button);
}

- (void)locateInterval:(UIButton *)button {
    NSUInteger index = button.tag;
    if (button.superview != _intervalRows || index >= _batch.count) return;
    _located = _batch[index];
    NSArray<NSDictionary *> *points = _report.points;
    NSUInteger cursor = [points indexOfObject:_located.anchor];
    if (cursor == NSNotFound) {
        // 抽样可能移除起点，同一时间还可能有上一段的终点。定位保留的原始读数。
        NSMutableArray *restored = points.mutableCopy;
        cursor = [points indexOfObject:_located.anchor inSortedRange:NSMakeRange(0,points.count)
            options:NSBinarySearchingInsertionIndex | NSBinarySearchingLastEqual
            usingComparator:^NSComparisonResult(NSDictionary *a, NSDictionary *b) {
                return [a[@"x"] compare:b[@"x"]];
            }];
        [restored insertObject:_located.anchor atIndex:cursor];
        points = restored.copy;
    }
    _chart.points = _secondChart.points = points;
    [self inspect:cursor];
    [self.view layoutIfNeeded];
    CGRect rect = CGRectUnion([_chart convertRect:_chart.bounds toView:_scroll],
                              [_secondChart convertRect:_secondChart.bounds toView:_scroll]);
    UIEdgeInsets inset = _scroll.adjustedContentInset;
    if (CGRectGetHeight(rect) > CGRectGetHeight(_scroll.bounds)-inset.top-inset.bottom)
        rect = [_cursor convertRect:_cursor.bounds toView:_scroll];
    [_scroll scrollRectToVisible:rect animated:!UIAccessibilityIsReduceMotionEnabled()];
    UIAccessibilityPostNotification(UIAccessibilityLayoutChangedNotification,_cursor);
}

- (void)loadIntervalPage:(NSUInteger)page {
    EPPowerGroup *group = _expanded;
    EPPowerHistory *archive = _archive;
    EPPowerReport *detail = [EPPowerReport new];
    detail.start = _report.start;
    detail.end = _report.end;
    detail.origin = _report.origin;
    detail.detailKey = group.key;
    detail.detailOffset = page * intervalPageSize / intervalBatchSize * intervalBatchSize;
    NSInteger mode = _mode.selectedSegmentIndex;
    _intervalStatus.text = @"正在读取连续时段";
    _intervalRows.userInteractionEnabled = NO;
    [self readPower:^id(NSOperation *task, NSFileCoordinator *coordinator) {
        return readIntervals(archive,detail,mode,task,coordinator);
    } completion:^(EPPowerController *owner, id result) {
        if (owner->_expanded != group) return;
        owner->_intervalRows.userInteractionEnabled = YES;
        NSArray *intervals = detail.groups[group.key].intervals;
        if (result || intervals.count != MIN(intervalBatchSize,group.intervalCount-detail.detailOffset)) {
            owner->_intervalStatus.text = result ?: @"时段数量不一致，请重新打开录制";
            UIAccessibilityPostNotification(UIAccessibilityAnnouncementNotification,owner->_intervalStatus.text);
            return;
        }
        owner->_batchOffset = detail.detailOffset;
        owner->_batch = intervals;
        [owner showIntervalPage:page];
    }];
}

- (void)changeIntervalPage:(UIButton *)button {
    if (!_readTask && button.superview.superview == _intervalRows) [self showIntervalPage:button.tag];
}

- (void)showIntervalPage:(NSUInteger)page {
    NSUInteger start = page * intervalPageSize;
    if (start >= _expanded.intervalCount) return;
    NSUInteger end = MIN(start+intervalPageSize,_expanded.intervalCount);
    if (start < _batchOffset || end > _batchOffset+_batch.count) {
        if (end > _expanded.intervals.count) {
            [self loadIntervalPage:page];
            return;
        }
        _batch = _expanded.intervals;
        _batchOffset = 0;
    }
    [_intervalRows removeFromSuperview];
    _intervalStatus = textLabel(13,EPTheme.subtext);
    _intervalStatus.text = [NSString stringWithFormat:@"%@ · 第 %lu–%lu 段，共 %lu 段\n点击时段定位两条曲线的起点",
        [self historical] ? @"从录制起点计时" : @"从窗口起点计时，展开时暂停跟随",
        (unsigned long)start+1,(unsigned long)end,(unsigned long)_expanded.intervalCount];
    _intervalRows = stack(@[_intervalStatus],NO);
    _intervalRows.spacing = 4;
    for (NSUInteger i = start; i < end; ++i) {
        EPPowerInterval *interval = _batch[i-_batchOffset];
        NSString *identifier = [NSString stringWithFormat:@"power.interval.%lu",(unsigned long)i];
        UIButton *row = powerButton(identifier,self,@selector(locateInterval:));
        row.tag = i-_batchOffset;
        NSString *time = [NSString stringWithFormat:@"%@ 至 %@",intervalTime(interval.begin-_report.origin),intervalTime(interval.end-_report.origin)];
        NSString *values = [NSString stringWithFormat:@"时长 %.2f 秒    功率覆盖 %.2f 秒\n整机净能量 %@",
            (interval.end-interval.begin)/1e6,interval.powerTime,netEnergy(interval.wattSeconds,interval.powerTime)];
        configureRow(row,@"chart.xyaxis.line",time,values);
        row.accessibilityLabel = [NSString stringWithFormat:@"%@，第 %lu 段，%@",_expanded.title,(unsigned long)i+1,time];
        row.accessibilityHint = @"定位两条电池曲线并查看起点读数";
        [_intervalRows addArrangedSubview:row];
    }
    if (start || end < _expanded.intervalCount) {
        UIButton *back = powerButton(@"power.intervals.previous",self,@selector(changeIntervalPage:));
        UIButton *next = powerButton(@"power.intervals.next",self,@selector(changeIntervalPage:));
        [back setTitle:@"上一页时段" forState:UIControlStateNormal];
        [next setTitle:@"下一页时段" forState:UIControlStateNormal];
        back.enabled = start > 0;
        back.tag = page ? page-1 : 0;
        next.enabled = end < _expanded.intervalCount;
        next.tag = page+1;
        [_intervalRows addArrangedSubview:stack(@[back,next],YES)];
    }
    NSUInteger index = [_shownGroups indexOfObjectIdenticalTo:_expanded];
    [_groupRows insertArrangedSubview:_intervalRows atIndex:index+1];
    [self.view layoutIfNeeded];
    UIView *first = _intervalRows.arrangedSubviews[1];
    CGRect target = CGRectUnion([_intervalStatus convertRect:_intervalStatus.bounds toView:_scroll],
                                [first convertRect:first.bounds toView:_scroll]);
    [_scroll scrollRectToVisible:target animated:!UIAccessibilityIsReduceMotionEnabled()];
    UIAccessibilityPostNotification(UIAccessibilityLayoutChangedNotification,_intervalStatus);
}

- (void)showGroups {
    BOOL energy = _sort.selectedSegmentIndex == 1;
    NSArray<EPPowerGroup *> *groups = [_report.groups.allValues sortedArrayUsingComparator:^NSComparisonResult(EPPowerGroup *a,EPPowerGroup *b) {
        if (energy && (a.powerTime > 0) != (b.powerTime > 0)) return a.powerTime > 0 ? NSOrderedAscending : NSOrderedDescending;
        double left = energy ? a.wattSeconds : a.duration;
        double right = energy ? b.wattSeconds : b.duration;
        if (left == right) return [a.title compare:b.title];
        return left > right ? NSOrderedAscending : NSOrderedDescending;
    }];
    const NSUInteger pageSize = 8;
    NSUInteger pages = MAX(1,(groups.count+pageSize-1)/pageSize);
    _groupPage = MIN(_groupPage,pages-1);
    _previous.enabled = _groupPage > 0;
    _next.enabled = _groupPage+1 < pages;
    _pager.hidden = pages == 1;
    _pageLabel.text = [NSString stringWithFormat:@"%lu / %lu",(unsigned long)_groupPage+1,(unsigned long)pages];
    NSUInteger start = _groupPage*pageSize;
    NSUInteger count = MIN(pageSize,groups.count-start);
    _shownGroups = [groups subarrayWithRange:NSMakeRange(start,count)];
    while (_groupRows.arrangedSubviews.count > count) [_groupRows.arrangedSubviews.lastObject removeFromSuperview];
    for (NSUInteger i = 0; i < count; ++i) {
        EPPowerGroup *group = _shownGroups[i];
        if (_groupRows.arrangedSubviews.count <= i) {
            NSString *identifier = [NSString stringWithFormat:@"power.group.%lu",(unsigned long)i];
            UIButton *row = powerButton(identifier,self,@selector(toggleGroup:));
            row.tag = i;
            [_groupRows addArrangedSubview:row];
        }
        UIButton *row = (UIButton *)_groupRows.arrangedSubviews[i];
        NSString *watts = group.powerTime > 0 ? [NSString stringWithFormat:@"%+.3f W",group.wattSeconds/group.powerTime] : @"—";
        NSString *temp = group.temperatureTime > 0 ? [NSString stringWithFormat:@"%.1f °C",group.temperatureSeconds/group.temperatureTime] : @"—";
        NSString *values = [NSString stringWithFormat:@"%lu 段    有效 %.2f 秒    功率覆盖 %.2f 秒\n整机均值 %@    净能量 %@    平均温度 %@",
            (unsigned long)group.intervalCount,group.duration,group.powerTime,watts,netEnergy(group.wattSeconds,group.powerTime),temp];
        BOOL expanded = group == _expanded;
        configureRow(row,expanded ? @"chevron.down" : @"chevron.right",group.title,values);
        row.accessibilityValue = [NSString stringWithFormat:@"%@，%@",expanded ? @"已展开" : @"已收起",values];
        row.accessibilityHint = expanded ? @"收起连续时段" : @"展开连续时段，查看整机电池统计";
    }
}
@end
