#import "EPPower.h"
#import "EP.h"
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
@property(nonatomic) uint64_t begin, end, read;
@property(nonatomic) NSUInteger segment;
@property(nonatomic) NSInteger direction, external, charging;
@property(nonatomic,copy) NSDictionary<NSString *,NSNumber *> *values;
@end

@implementation EPBatteryReading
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
    point.external = flag(sample,@"battery_external");
    point.charging = flag(sample,@"battery_charging");
    point.values = values;
    double flow = isfinite(mw) ? mw : ma;
    point.direction = (flow > 0) - (flow < 0);
    return point;
}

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

@interface EPPowerController () <UIScrollViewDelegate>
@end

@implementation EPPowerController {
    NSMutableArray<EPBatteryReading *> *_history;
    EPBatteryReading *_latest;
    uint64_t _lastTime, _lastSequence, _lastRender;
    BOOL _scrolling, _visible;
    UIStackView *_tiles, *_filters, *_columns;
    UILabel *_level, *_status, *_duration, *_energy, *_cursor;
    UIProgressView *_meter;
    EPStatTile *_live[4];
    UILabel *_cells[MetricCount][3];
    UISegmentedControl *_mode, *_period, *_metric;
    EPLineChart *_chart;
    UIButton *_follow;
}

- (void)updateSample:(NSDictionary *)sample {
    NSAssert(NSThread.isMainThread,@"电池样本需要在主线程更新");
    uint64_t time = counter(sample,@"t_us");
    if (time && time <= _lastTime) return;
    uint64_t read = counter(sample,@"battery_read_us");
    uint64_t sequence = counter(sample,@"seq");
    BOOL valid = time && (!sample[@"battery_read_us"] || (read && read <= time && time-read <= 25*second));
    // EPClient 每次提供最新样本，前台轮询周期为 0.25 至 2 秒。
    BOOL continuous = valid && _latest && time-_lastTime <= 3*second && !EPNumber(sample,@"gap_us",0) &&
        (!sequence || !_lastSequence || sequence > _lastSequence) && (!read || read >= _latest.read);
    if (time) _lastTime = time;
    _lastSequence = sequence;
    if (!_history) {
        _history = [NSMutableArray array];
        [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(enteredBackground:)
            name:UIApplicationDidEnterBackgroundNotification object:nil];
    }
    EPBatteryReading *previous = _latest;
    if (continuous && read && read == previous.read) {
        previous.end = time;
    } else {
        _latest = valid ? reading(sample,time,read) : nil;
        if (_latest) {
            BOOL same = continuous && previous.direction == _latest.direction &&
                previous.external == _latest.external && previous.charging == _latest.charging &&
                previous.values.count == _latest.values.count;
            if (same && previous.values.count < MetricCount) {
                for (NSString *key in previous.values) {
                    if (!_latest.values[key]) { same = NO; break; }
                }
            }
            // 服务重复发送缓存读数，按它实际覆盖的时间累计。
            if (same) previous.end = time;
            _latest.segment = same ? previous.segment : _history.lastObject.segment+1;
            [_history addObject:_latest];
        }
    }
    while (_history.count && (_history.count > 2400 || _lastTime-_history.firstObject.end > windows[3]*second))
        [_history removeObjectAtIndex:0];
    if (!_visible || _scrolling) return;
    if (_latest != previous || _lastTime-_lastRender >= second) [self refresh];
}

- (void)enteredBackground:(NSNotification *)notification {
    (void)notification;
    _latest = nil;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"电池统计";
    self.view.backgroundColor = EPTheme.background;
    UIScrollView *scroll = [UIScrollView new];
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
    EPCard *battery = panel(@"当前电池",@[stack(@[_level,_status],YES),_meter,_tiles]);
    _mode = picker(@[@"全部",@"放电",@"充电"],@"power.mode",self,@selector(changeRange));
    _period = picker(@[@"5 分钟",@"15 分钟",@"1 小时",@"6 小时"],@"power.period",self,@selector(changeRange));
    _filters = stack(@[_mode,_period],YES);
    _metric = picker(@[@"功率",@"电流",@"电压",@"温度",@"电量"],@"power.metric",self,@selector(changeMetric));
    _chart = [EPLineChart new];
    _chart.accessibilityIdentifier = @"power.chart";
    _chart.emptyText = @"当前时段没有有效读数";
    [_chart.heightAnchor constraintEqualToConstant:205].active = YES;
    __weak EPPowerController *weak = self;
    _chart.inspect = ^(NSUInteger index) { [weak inspect:index]; };
    _cursor = textLabel(14,EPTheme.text);
    _cursor.accessibilityIdentifier = @"power.cursor";
    _follow = [UIButton buttonWithType:UIButtonTypeSystem];
    [_follow setTitle:@"跟随最新" forState:UIControlStateNormal];
    _follow.accessibilityIdentifier = @"power.follow";
    [_follow addTarget:self action:@selector(changeRange) forControlEvents:UIControlEventTouchUpInside];
    UIStackView *readout = stack(@[_cursor,_follow],YES);
    readout.distribution = UIStackViewDistributionFill;
    [_follow setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [_follow setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    EPCard *trend = panel(@"电池趋势",@[_metric,_chart,readout]);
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
    note.text = @"正值流入电池，负值流出电池。仅累计前台连续采样时段。";
    [rows addObject:note];
    _columns = stack(@[trend,panel(@"时段统计",rows)],NO);
    UIStackView *body = stack(@[battery,_filters,_columns],NO);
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
    _visible = YES;
    [self changeRange];
}

- (void)viewDidDisappear:(BOOL)animated {
    [super viewDidDisappear:animated];
    _visible = _scrolling = NO;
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
    [self refresh];
}

- (void)changeRange {
    _chart.cursor = -1;
    _follow.enabled = NO;
    [self refresh];
}

- (void)changeMetric {
    PowerMetric metric = _metric.selectedSegmentIndex;
    _chart.metric = keys[metric];
    _chart.unit = units[metric];
    _chart.tint = @[EPTheme.accent,EPTheme.good,EPTheme.warn,EPTheme.orange,EPTheme.accent][metric];
    [self updateCursor];
}

- (void)inspect:(NSUInteger)index {
    _chart.cursor = index;
    _follow.enabled = YES;
    [self updateCursor];
}

- (void)updateCursor {
    BOOL inspecting = _chart.cursor >= 0;
    NSDictionary *point = inspecting ? _chart.points[_chart.cursor] : _chart.points.lastObject;
    if (!point) { _cursor.text = @"—"; return; }
    PowerMetric metric = _metric.selectedSegmentIndex;
    NSString *value = valueText(metric,EPNumber(point,keys[metric],NAN),YES);
    _cursor.text = [NSString stringWithFormat:@"%@    %@    %@",EPDuration([point[@"x"] doubleValue]),
        [_metric titleForSegmentAtIndex:metric],value];
}

- (void)refresh {
    _lastRender = _lastTime;
    NSDictionary *values = _latest.values;
    double level = EPNumber(values,keys[Percent],NAN);
    _level.text = valueText(Percent,level,YES);
    _meter.progress = isfinite(level) ? level/100 : 0;
    _meter.alpha = isfinite(level) ? 1 : 0;
    UIColor *flowColor = _latest.direction > 0 ? EPTheme.good : _latest.direction < 0 ? EPTheme.orange : EPTheme.accent;
    _meter.progressTintColor = flowColor;
    NSMutableArray *state = [NSMutableArray array];
    if (_latest && _latest.external >= 0) [state addObject:_latest.external ? @"外接电源" : @"电池供电"];
    if (_latest && _latest.charging >= 0) [state addObject:_latest.charging ? @"系统充电中" : @"系统未充电"];
    _status.text = state.count ? [state componentsJoinedByString:@" · "] : (_latest ? @"供电状态未知" : @"等待电池读数");
    NSString *flow = _latest.direction > 0 ? @"流入电池" : _latest.direction < 0 ? @"流出电池" : @"无净流动";
    NSArray *details = @[flow,@"瞬时电流",@"电池端电压",@"电池温度"];
    for (NSUInteger i = 0; i < 4; i++) {
        double value = EPNumber(values,keys[i],NAN);
        [_live[i] setValue:valueText(i,value,YES) detail:isfinite(value) ? details[i] : @"暂无读数"
                     tint:i < 2 ? flowColor : EPTheme.text];
    }
    if (_chart.cursor >= 0) return;
    uint64_t window = windows[_period.selectedSegmentIndex]*second;
    uint64_t start = MAX(_history.firstObject.begin,_lastTime-MIN(window,_lastTime));
    NSInteger direction = _mode.selectedSegmentIndex == 1 ? -1 : _mode.selectedSegmentIndex == 2 ? 1 : 0;
    NSMutableArray *points = [NSMutableArray array];
    MetricStats stats[MetricCount] = {0};
    double duration = 0, delta = 0;
    BOOL hasDelta = NO;
    EPBatteryReading *previous = nil;
    for (EPBatteryReading *point in _history) {
        if (point.end <= start && point.begin < start) continue;
        if (direction && point.direction != direction) continue;
        uint64_t begin = MAX(point.begin,start);
        double elapsed = (point.end-begin)/1e6;
        duration += elapsed;
        for (NSUInteger i = 0; i < MetricCount; i++)
            accumulate(&stats[i],EPNumber(point.values,keys[i],NAN),elapsed);
        if (previous && previous.segment == point.segment && point.begin > start &&
            previous.values[keys[Percent]] && point.values[keys[Percent]]) {
            delta += [point.values[keys[Percent]] doubleValue]-[previous.values[keys[Percent]] doubleValue];
            hasDelta = YES;
        }
        NSMutableDictionary *entry = point.values.mutableCopy;
        entry[@"x"] = @((begin-start)/1e6);
        entry[@"segment"] = @(point.segment);
        [points addObject:entry];
        if (point.end > begin) {
            NSMutableDictionary *end = entry.mutableCopy;
            end[@"x"] = @((point.end-start)/1e6);
            [points addObject:end];
        }
        previous = point;
    }
    _chart.points = points;
    [self updateCursor];
    NSString *change = hasDelta ? [NSString stringWithFormat:@"%+.0f 个百分点",delta] : @"—";
    _duration.text = [NSString stringWithFormat:@"有效时间 %@    电量变化 %@",duration > 0 ? EPDuration(duration) : @"—",change];
    NSString *energy = stats[Watts].seconds > 0 ? [NSString stringWithFormat:@"%+.2f mWh",stats[Watts].sum/3.6] : @"—";
    NSString *charge = stats[Milliamps].seconds > 0 ? [NSString stringWithFormat:@"%+.2f mAh",stats[Milliamps].sum/3600] : @"—";
    _energy.text = [NSString stringWithFormat:@"净能量 %@    净电荷量 %@",energy,charge];
    for (NSUInteger i = 0; i < MetricCount; i++) {
        MetricStats metric = stats[i];
        _cells[i][0].text = valueText(i,metric.measured ? metric.minimum : NAN,NO);
        _cells[i][1].text = metric.seconds > 0 ? [NSString stringWithFormat:@"%.*f",MAX(1,decimals[i]),metric.sum/metric.seconds] : @"—";
        _cells[i][2].text = valueText(i,metric.measured ? metric.maximum : NAN,NO);
    }
}
@end
