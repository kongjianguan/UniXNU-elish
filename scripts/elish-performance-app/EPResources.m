#import "EPResources.h"
#import "EPGlass.h"
#import <math.h>

typedef NS_ENUM(NSInteger, EPResourcePage) { EPCPUPage, EPGPUPage, EPMemoryPage, EPTemperaturePage, EPIOPage };

static NSArray<NSString *> *ioMetrics(void) {
    return @[@"net_rx_bps",@"net_tx_bps",@"app_disk_read_bps",@"app_disk_write_bps"];
}

static NSArray<NSString *> *memoryCounters(void) {
    return @[@"compressions",@"decompressions",@"pageins",@"pageouts",@"swapins",@"swapouts"];
}

static NSString *reading(NSDictionary *row, NSString *key, int precision, NSString *suffix) {
    return isfinite(EPNumber(row,key,NAN)) ? EPMetric(row,key,precision,suffix) : @"—";
}

static NSString *bytes(NSDictionary *row, NSString *key) {
    return EPNumber(row,key,-1) >= 0 ? EPBytes([row[key] unsignedLongLongValue]) : @"—";
}

static UILabel *label(CGFloat size, UIFontWeight weight, UIColor *color) {
    UILabel *v = [UILabel new];
    v.font = [UIFontMetrics.defaultMetrics scaledFontForFont:[EPTheme mono:size weight:weight]
                                       maximumPointSize:size*1.3];
    v.adjustsFontForContentSizeCategory = YES;
    v.textColor = color;
    v.numberOfLines = 0;
    return v;
}

static UIStackView *column(NSArray<UIView *> *views, CGFloat spacing) {
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:views];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = spacing;
    return stack;
}

static void embed(UIView *parent, UIView *child, CGFloat inset) {
    child.translatesAutoresizingMaskIntoConstraints = NO;
    [parent addSubview:child];
    [NSLayoutConstraint activateConstraints:@[
        [child.leadingAnchor constraintEqualToAnchor:parent.leadingAnchor constant:inset],
        [child.trailingAnchor constraintEqualToAnchor:parent.trailingAnchor constant:-inset],
        [child.topAnchor constraintEqualToAnchor:parent.topAnchor constant:inset],
        [child.bottomAnchor constraintEqualToAnchor:parent.bottomAnchor constant:-inset]
    ]];
}

static UILabel *addReading(UIStackView *stack, NSString *title) {
    UILabel *name = label(14,UIFontWeightRegular,EPTheme.subtext);
    name.text = title;
    UILabel *value = label(15,UIFontWeightMedium,EPTheme.text);
    value.textAlignment = NSTextAlignmentRight;
    [value setContentCompressionResistancePriority:UILayoutPriorityDefaultHigh+1 forAxis:UILayoutConstraintAxisHorizontal];
    UIStackView *row = [[UIStackView alloc] initWithArrangedSubviews:@[name,value]];
    row.alignment = UIStackViewAlignmentFirstBaseline;
    row.spacing = 8;
    [stack addArrangedSubview:row];
    return value;
}

@interface EPResourcePlot : EPCard
@property(nonatomic,strong,readonly) UIStackView *body;
@property(nonatomic,strong,readonly) UILabel *note;
- (void)show:(NSArray *)points key:(NSString *)key unit:(NSString *)unit precision:(int)precision;
@end

@implementation EPResourcePlot {
    EPLineChart *_chart;
    UILabel *_value;
}
- (instancetype)initWithTitle:(NSString *)title {
    if ((self = [super initWithTitle:title])) {
        _value = label(30,UIFontWeightSemibold,EPTheme.text);
        _value.numberOfLines = 1;
        _value.adjustsFontSizeToFitWidth = YES;
        _value.minimumScaleFactor = .64;
        _chart = [EPLineChart new];
        _chart.userInteractionEnabled = NO;
        _chart.emptyText = @"暂无有效样本";
        [_chart.heightAnchor constraintEqualToConstant:164].active = YES;
        _note = label(13,UIFontWeightRegular,EPTheme.subtext);
        _body = column(@[_value,_chart,_note],10);
        embed(self.contentView,_body,0);
    }
    return self;
}
- (void)show:(NSArray *)points key:(NSString *)key unit:(NSString *)unit precision:(int)precision {
    if (![_chart.metric isEqual:key] || ![_chart.unit isEqual:unit]) {
        _chart.metric = key;
        _chart.unit = unit;
        _chart.tint = self.tintColor;
        _value.textColor = self.tintColor;
        _value.accessibilityIdentifier = [@"resources." stringByAppendingString:key];
    }
    _chart.points = points;
    NSString *suffix = [unit isEqual:@"%"] ? unit : [@" " stringByAppendingString:unit];
    _value.text = reading(points.lastObject,key,precision,suffix);
    _value.accessibilityLabel = [NSString stringWithFormat:@"%@，%@",self.titleLabel.text,_value.text];
}
@end

@interface EPFrequencyBand : UIView
- (void)showMHz:(NSNumber *)mhz duration:(double)seconds total:(double)total;
@end

@implementation EPFrequencyBand {
    UILabel *_frequency, *_share;
    UIProgressView *_bar;
}
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        _frequency = label(13,UIFontWeightMedium,EPTheme.text);
        _share = label(13,UIFontWeightRegular,EPTheme.subtext);
        _share.textAlignment = NSTextAlignmentRight;
        _bar = [[UIProgressView alloc] initWithProgressViewStyle:UIProgressViewStyleDefault];
        _bar.trackTintColor = EPTheme.divider;
        _bar.progressTintColor = EPTheme.accent;
        _bar.isAccessibilityElement = NO;
        UIStackView *row = [[UIStackView alloc] initWithArrangedSubviews:@[_frequency,_share]];
        row.spacing = 8;
        embed(self,column(@[row,_bar],5),0);
        self.isAccessibilityElement = YES;
    }
    return self;
}
- (void)showMHz:(NSNumber *)mhz duration:(double)seconds total:(double)total {
    double fraction = seconds/total;
    _frequency.text = [NSString stringWithFormat:@"%@ MHz",mhz];
    _share.text = [NSString stringWithFormat:@"%.2f 秒    %.1f%%",seconds,100*fraction];
    _bar.progress = fraction;
    self.accessibilityLabel = _frequency.text;
    self.accessibilityValue = _share.text;
}
@end

static void addCores(NSMutableDictionary *point, NSArray *cores) {
    for (NSDictionary *core in cores) {
        NSInteger i = EPNumber(core,@"id",-1);
        if (i<0 || i>7) continue;
        if (EPNumber(core,@"pct",-1)>=0) point[[NSString stringWithFormat:@"load%ld",(long)i]] = core[@"pct"];
        if (EPNumber(core,@"cycles",-1)>=0) point[[NSString stringWithFormat:@"cycles%ld",(long)i]] = core[@"cycles"];
        if (EPNumber(core,@"mhz",0)>0) {
            NSString *domain = i<4 ? @"mhz0" : i<7 ? @"mhz1" : @"mhz2";
            point[domain] = core[@"mhz"];
        }
    }
}

static void addMemory(NSMutableDictionary *point, NSDictionary *sample, NSDictionary *previous, uint64_t interval) {
    double total = EPNumber(sample,@"physical_bytes",0), free = EPNumber(sample,@"free_bytes",-1);
    if (total>0 && free>=0 && free<=total) {
        point[@"used_bytes"] = @(total-free);
        point[@"memory_pct"] = @(100*(total-free)/total);
    }
    if (EPNumber(sample,@"footprint_bytes",-1)>=0) point[@"footprint_mib"] = @([sample[@"footprint_bytes"] doubleValue]/1048576.);
    if (point[@"page_bytes"] && previous[@"page_bytes"] && ![point[@"page_bytes"] isEqual:previous[@"page_bytes"]])
        interval = 0;
    for (NSString *key in memoryCounters()) {
        if (EPNumber(sample,key,-1)<0) continue;
        point[key] = sample[key];
        if (!interval || !previous[key]) continue;
        uint64_t a = [previous[key] unsignedLongLongValue], b = [sample[key] unsignedLongLongValue];
        if (b>=a) point[[key stringByAppendingString:@"_rate"]] = @((b-a)*1e6/interval);
    }
}

static BOOL continuousIO(NSDictionary *point) {
    uint64_t span = [point[@"interval"] unsignedLongLongValue];
    return span && span<=500000;
}

static NSDictionary *ioPoint(NSDictionary *point, NSDictionary *sample, NSDictionary *previous) {
    // I/O 按前台身份分段，独立于全机频率和内存的连续区间。
    NSUInteger segment = [previous[@"io"][@"segment"] unsignedIntegerValue];
    if (!continuousIO(point) || EPSplit(previous,sample)) segment++;
    NSMutableDictionary *io = [@{@"x":point[@"x"],@"segment":@(segment)} mutableCopy];
    for (NSString *key in ioMetrics()) {
        if ([key hasPrefix:@"app_disk_"] && [sample[@"pid"] intValue]<=0) continue;
        double value = EPNumber(sample,key,NAN);
        if (!isfinite(value) || value<0 || CFGetTypeID((__bridge CFTypeRef)sample[key])==CFBooleanGetTypeID()) continue;
        io[key] = sample[key];
    }
    return io;
}

static void addGPU(NSMutableDictionary *point, NSDictionary *sample, NSDictionary *previous, uint64_t interval) {
    if (!point[@"gpu_pct"] && interval && point[@"busy_ticks"] && previous[@"busy_ticks"]) {
        uint64_t a = [previous[@"busy_ticks"] unsignedLongLongValue], b = [point[@"busy_ticks"] unsignedLongLongValue];
        if (b>=a) point[@"gpu_pct"] = EPGPULoad(b-a,interval);
        if (point[@"gpu_pct"]) point[@"derived_load"] = @YES;
    }
    if (![sample[@"fps_source"] isEqual:@"app"] || [sample[@"pid"] intValue]<=0) return;
    NSArray *frames = sample[@"present"];
    if (!frames.count) return;
    double gpu = 0, queue = 0, draws = 0;
    NSUInteger gn = 0, qn = 0, dn = 0;
    for (NSDictionary *f in frames) {
        if (![f isKindOfClass:NSDictionary.class]) continue;
        unsigned flags = (unsigned)EPNumber(f,@"flags",0);
        if ((flags&2) && EPNumber(f,@"gpu_us",-1)>=0) { gpu += [f[@"gpu_us"] doubleValue]; gn++; }
        if ((flags&1) && EPNumber(f,@"queue_us",-1)>=0) { queue += [f[@"queue_us"] doubleValue]; qn++; }
        if ((flags&4) && EPNumber(f,@"draws",-1)>=0) { draws += [f[@"draws"] doubleValue]; dn++; }
    }
    point[@"completed"] = @(frames.count);
    point[@"valid_frames"] = @[@(gn),@(qn),@(dn)];
    if (gn) point[@"gpu_ms"] = @(gpu/(1000*gn));
    if (qn) point[@"queue_ms"] = @(queue/(1000*qn));
    if (dn) point[@"draws"] = @(draws);
}

@interface EPResources () <UIScrollViewDelegate>
@end

@implementation EPResources {
    NSMutableArray<NSDictionary *> *_history;
    EPResourcePage _page;
    UIScrollView *_scroll;
    UIStackView *_body, *_bands;
    NSMutableArray<UIStackView *> *_pairs;
    EPGlass *_glass;
    CAGradientLayer *_sky;
    UISegmentedControl *_pages, *_domains, *_cores, *_mode;
    EPResourcePlot *_first, *_second, *_third, *_fourth;
    UILabel *_sampling, *_distribution;
    NSMutableDictionary<NSString *,UILabel *> *_values;
    BOOL _visible, _scrolling, _pending;
}

- (void)updateSample:(NSDictionary *)sample {
    NSAssert(NSThread.isMainThread,@"资源样本需要在主线程更新");
    uint64_t t = [sample[@"t_us"] unsignedLongLongValue];
    NSDictionary *prev = _history.lastObject;
    uint64_t prior = [prev[@"t_us"] unsignedLongLongValue];
    if (!t) {
        [_history removeAllObjects];
        [self scheduleRefresh];
        return;
    }
    if (t==prior) return;
    if (!_history) _history = [NSMutableArray arrayWithCapacity:240];
    if (t<prior || (sample[@"seq"] && prev[@"seq"] && [sample[@"seq"] compare:prev[@"seq"]]!=NSOrderedDescending)) {
        [_history removeAllObjects];
        prev = nil;
    }
    uint64_t dt = prev ? t-prior : 0;
    // 前台切换只中断应用序列。系统频率与内存计数仍按服务的采样时钟计算。
    BOOL continuous = dt && dt<1000000 && ![sample[@"gap_us"] unsignedLongLongValue] &&
        (!sample[@"span_us"] || [sample[@"span_us"] unsignedLongLongValue]==dt) &&
        (!sample[@"seq"] || [sample[@"seq"] unsignedLongLongValue]==[prev[@"seq"] unsignedLongLongValue]+1);
    NSUInteger segment = [prev[@"segment"] unsignedIntegerValue]+!continuous;
    NSMutableDictionary *point = [@{@"x":@(t/1e6),@"t_us":@(t),@"segment":@(segment)} mutableCopy];
    if (continuous) point[@"interval"] = @(dt);
    for (NSString *key in @[@"seq",@"pid",@"process",@"bundle",@"fps_source",@"hz",@"frame_break",@"app_overrun",@"span_us",
                            @"cpu_pct",@"app_cpu_pct",@"temp_c",
                            @"gpu_pct",@"gpu_pct_adjusted",@"gpu_mhz",@"busy_ticks",@"memory_pressure",@"physical_bytes",
                            @"free_bytes",@"wired_bytes",@"file_backed_bytes",@"compressor_bytes",@"purgeable_bytes",
                            @"speculative_bytes",@"page_bytes"]) {
        if (EPHas(sample,key)) point[key] = sample[key];
    }
    uint64_t read = [sample[@"battery_read_us"] unsignedLongLongValue];
    if ((!sample[@"battery_read_us"] || (read && read<=t && t-read<=25000000)) && EPNumber(sample,@"battery_update_s",0)>0 &&
        isfinite(EPNumber(sample,@"battery_temp_c",NAN))) {
        point[@"battery_update_s"] = sample[@"battery_update_s"];
        point[@"battery_temp_c"] = sample[@"battery_temp_c"];
    }
    NSArray *temperatures = sample[@"thermal_c"];
    if ([temperatures isKindOfClass:NSArray.class] && temperatures.count==2) {
        if ([temperatures[0] isKindOfClass:NSNumber.class]) point[@"tsens0"] = temperatures[0];
        if ([temperatures[1] isKindOfClass:NSNumber.class]) point[@"tsens1"] = temperatures[1];
    }
    addCores(point,sample[@"cores"]);
    addMemory(point,sample,prev,continuous ? dt : 0);
    addGPU(point,sample,prev,continuous ? dt : 0);
    point[@"io"] = ioPoint(point,sample,prev);
    [_history addObject:point];
    while (_history.count>240 || t-[_history.firstObject[@"t_us"] unsignedLongLongValue]>60000000)
        [_history removeObjectAtIndex:0];
    [self scheduleRefresh];
}

- (void)selectMetric:(NSString *)key {
    NSUInteger page = [@[@"cpu_pct",@"gpu_pct",@"memory_pct",@"temp_c",@"io"] indexOfObject:key];
    if ([ioMetrics() containsObject:key]) page = EPIOPage;
    if (page==NSNotFound || (NSInteger)page==_page) return;
    _page = (EPResourcePage)page;
    if (self.isViewLoaded) [self buildPage];
}

- (UISegmentedControl *)picker:(NSArray *)items label:(NSString *)name {
    UISegmentedControl *picker = [[UISegmentedControl alloc] initWithItems:items];
    if (items.count) picker.selectedSegmentIndex = 0;
    picker.accessibilityLabel = name;
    picker.selectedSegmentTintColor = [EPTheme.accent colorWithAlphaComponent:.34];
    [picker setTitleTextAttributes:@{NSForegroundColorAttributeName:EPTheme.text,
                                     NSFontAttributeName:[EPTheme font:13 weight:UIFontWeightSemibold]}
                         forState:UIControlStateSelected];
    [picker addTarget:self action:@selector(change:) forControlEvents:UIControlEventValueChanged];
    return picker;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    if (!_history) _history = [NSMutableArray arrayWithCapacity:240];
    self.title = @"硬件监测";
    self.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
    self.view.backgroundColor = EPTheme.background;
    _sky = [CAGradientLayer layer];
    _sky.colors = @[(id)[UIColor colorWithRed:.09 green:.19 blue:.31 alpha:1].CGColor,(id)EPTheme.background.CGColor];
    _sky.startPoint = CGPointMake(.18,0);
    _sky.endPoint = CGPointMake(.54,.82);
    [self.view.layer insertSublayer:_sky atIndex:0];
    _glass = [EPGlass new];
    _glass.translatesAutoresizingMaskIntoConstraints = NO;
    _pages = [self picker:@[@"CPU",@"GPU",@"内存",@"温度",@"I/O"] label:@"资源类型"];
    _pages.accessibilityIdentifier = @"resources.pages";
    embed(_glass,_pages,6);
    [self.view addSubview:_glass];
    _scroll = [UIScrollView new];
    _scroll.delegate = self;
    _scroll.delaysContentTouches = NO;
    _scroll.translatesAutoresizingMaskIntoConstraints = NO;
    _scroll.contentInsetAdjustmentBehavior = UIScrollViewContentInsetAdjustmentNever;
    [self.view addSubview:_scroll];
    _sampling = label(13,UIFontWeightMedium,EPTheme.subtext);
    _sampling.accessibilityIdentifier = @"resources.sampling";
    _sampling.textAlignment = NSTextAlignmentCenter;
    _body = column(@[],14);
    _body.translatesAutoresizingMaskIntoConstraints = NO;
    [_scroll addSubview:_body];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide, *content = _scroll.contentLayoutGuide;
    NSLayoutConstraint *width = [_glass.widthAnchor constraintEqualToConstant:420];
    width.priority = UILayoutPriorityDefaultHigh;
    [NSLayoutConstraint activateConstraints:@[
        [_glass.topAnchor constraintEqualToAnchor:safe.topAnchor constant:6],
        [_glass.centerXAnchor constraintEqualToAnchor:safe.centerXAnchor],
        [_glass.widthAnchor constraintLessThanOrEqualToAnchor:safe.widthAnchor constant:-28],width,
        [_glass.heightAnchor constraintEqualToConstant:48],
        [_scroll.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [_scroll.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [_scroll.topAnchor constraintEqualToAnchor:_glass.bottomAnchor constant:4],
        [_scroll.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor],
        [_body.leadingAnchor constraintEqualToAnchor:content.leadingAnchor constant:14],
        [_body.trailingAnchor constraintEqualToAnchor:content.trailingAnchor constant:-14],
        [_body.topAnchor constraintEqualToAnchor:content.topAnchor constant:10],
        [_body.bottomAnchor constraintEqualToAnchor:content.bottomAnchor constant:-26],
        [_body.widthAnchor constraintEqualToAnchor:_scroll.frameLayoutGuide.widthAnchor constant:-28]
    ]];
    [self buildPage];
}

- (void)pair:(UIView *)left with:(UIView *)right {
    UIStackView *row = column(@[left,right],14);
    [_pairs addObject:row];
    [_body addArrangedSubview:row];
}

- (void)viewWillLayoutSubviews {
    [super viewWillLayoutSubviews];
    BOOL wide = self.view.safeAreaLayoutGuide.layoutFrame.size.width>=720;
    for (UIStackView *row in _pairs) {
        UILayoutConstraintAxis axis = wide ? UILayoutConstraintAxisHorizontal : UILayoutConstraintAxisVertical;
        if (row.axis==axis) continue;
        row.axis = axis;
        row.distribution = wide ? UIStackViewDistributionFillEqually : UIStackViewDistributionFill;
        row.alignment = wide ? UIStackViewAlignmentTop : UIStackViewAlignmentFill;
    }
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _sky.frame = self.view.bounds;
    [CATransaction commit];
}

- (void)configureCores {
    [_cores removeAllSegments];
    NSInteger domain = _domains.selectedSegmentIndex;
    NSInteger first = domain==0 ? 0 : domain==1 ? 4 : 7;
    NSInteger last = domain==0 ? 3 : domain==1 ? 6 : 7;
    for (NSInteger i=first;i<=last;i++) {
        NSString *title = [NSString stringWithFormat:@"核心 %ld",(long)i];
        [_cores insertSegmentWithTitle:title atIndex:i-first animated:NO];
    }
    _cores.tag = first;
    _cores.selectedSegmentIndex = 0;
    _cores.hidden = first==last;
}

- (void)buildPage {
    for (UIView *view in _body.arrangedSubviews) [view removeFromSuperview];
    _pairs = [NSMutableArray array];
    _values = [NSMutableDictionary dictionary];
    _domains = _cores = _mode = nil;
    _bands = nil;
    _distribution = nil;
    _third = _fourth = nil;
    _pages.selectedSegmentIndex = _page;
    [_body addArrangedSubview:_sampling];
    if (_page==EPCPUPage) {
        _domains = [self picker:@[@"核心 0–3",@"核心 4–6",@"核心 7"] label:@"CPU 频率域"];
        _cores = [self picker:@[] label:@"选择核心"];
        [self configureCores];
        [_body addArrangedSubview:_domains];
        _first = [[EPResourcePlot alloc] initWithTitle:@"全机 CPU 负载"];
        _second = [[EPResourcePlot alloc] initWithTitle:@"核心负载"];
        _mode = [self picker:@[@"负载",@"频率",@"周期"] label:@"核心曲线"];
        [self pair:_cores with:_mode];
        [self pair:_first with:_second];
        EPCard *card = [[EPCard alloc] initWithTitle:@"各档频率时长占比 · 采样估计"];
        _bands = column(@[],12);
        _distribution = label(13,UIFontWeightRegular,EPTheme.subtext);
        embed(card.contentView,column(@[_distribution,_bands],12),0);
        [_body addArrangedSubview:card];
    } else if (_page==EPGPUPage) {
        _first = [[EPResourcePlot alloc] initWithTitle:@"全机 GPU 负载"];
        _second = [[EPResourcePlot alloc] initWithTitle:@"全机 GPU 频率"];
        [self pair:_first with:_second];
        _third = [[EPResourcePlot alloc] initWithTitle:@"前台应用完成帧"];
        _mode = [self picker:@[@"平均执行",@"平均等待",@"绘制次数"] label:@"应用帧指标"];
        [_third.body insertArrangedSubview:_mode atIndex:0];
        [_body addArrangedSubview:_third];
    } else if (_page==EPMemoryPage) {
        _first = [[EPResourcePlot alloc] initWithTitle:@"系统内存占用 · 含缓存"];
        _second = [[EPResourcePlot alloc] initWithTitle:@"前台进程物理足迹"];
        _values[@"memory_pressure"] = addReading(_first.body,@"系统压力");
        [self pair:_first with:_second];
        EPCard *card = [[EPCard alloc] initWithTitle:@"内存状态"];
        UIStackView *stack = column(@[],12);
        embed(card.contentView,stack,0);
        for (NSArray *item in @[@[@"free_bytes",@"空闲"],
                                 @[@"speculative_bytes",@"空闲中的预读页"],@[@"wired_bytes",@"固定内存"],
                                 @[@"file_backed_bytes",@"文件页"],@[@"purgeable_bytes",@"可清除内存"],
                                 @[@"compressor_bytes",@"压缩器占用"]])
            _values[item[0]] = addReading(stack,item[1]);
        _third = [[EPResourcePlot alloc] initWithTitle:@"内存回收与换页"];
        _mode = [self picker:@[@"压缩",@"解压",@"调入",@"调出",@"换入",@"换出"] label:@"内存活动"];
        [_third.body insertArrangedSubview:_mode atIndex:0];
        [self pair:card with:_third];
    } else if (_page==EPTemperaturePage) {
        _first = [[EPResourcePlot alloc] initWithTitle:@"TSENS 0 · 最高有效温度"];
        _second = [[EPResourcePlot alloc] initWithTitle:@"TSENS 1 · 最高有效温度"];
        [self pair:_first with:_second];
        _third = [[EPResourcePlot alloc] initWithTitle:@"电池温度"];
        [_body addArrangedSubview:_third];
    } else {
        _first = [[EPResourcePlot alloc] initWithTitle:@"Wi-Fi 接收"];
        _second = [[EPResourcePlot alloc] initWithTitle:@"Wi-Fi 发送"];
        _third = [[EPResourcePlot alloc] initWithTitle:@"前台磁盘读取"];
        _fourth = [[EPResourcePlot alloc] initWithTitle:@"前台磁盘写入"];
        _fourth.tintColor = EPTheme.warn;
        [self pair:_first with:_second];
        [self pair:_third with:_fourth];
        UILabel *explanation = label(13,UIFontWeightRegular,EPTheme.subtext);
        explanation.text = @"B/s 表示每秒字节数。磁盘读写按采样时的前台进程统计。前台切换、采样中断或缺测时曲线断开。";
        [_body addArrangedSubview:explanation];
    }
    _first.tintColor = _page==EPTemperaturePage ? EPTheme.orange : EPTheme.accent;
    _second.tintColor = EPTheme.good;
    _third.tintColor = _page==EPTemperaturePage ? EPTheme.accent : EPTheme.orange;
    _domains.accessibilityIdentifier = @"resources.domains";
    _cores.accessibilityIdentifier = @"resources.cores";
    _mode.accessibilityIdentifier = @"resources.mode";
    _scrolling = NO;
    [_glass setScrolling:NO];
    [_scroll setContentOffset:CGPointZero animated:NO];
    [self.view setNeedsLayout];
    [self scheduleRefresh];
}

- (void)change:(UISegmentedControl *)sender {
    if (sender==_pages) {
        _page = (EPResourcePage)sender.selectedSegmentIndex;
        [self buildPage];
        return;
    }
    if (sender==_domains) [self configureCores];
    [self scheduleRefresh];
}

- (void)showDistribution:(NSString *)key {
    NSMutableDictionary<NSNumber *,NSNumber *> *durations = [NSMutableDictionary dictionary];
    double total = 0;
    NSDictionary *previous = nil;
    for (NSDictionary *row in _history) {
        NSNumber *frequency = previous[key];
        double span = [row[@"interval"] doubleValue]/1e6;
        if (span>0 && frequency && row[key]) {
            durations[frequency] = @([durations[frequency] doubleValue]+span);
            total += span;
        }
        previous = row;
    }
    NSArray *ordered = [durations.allKeys sortedArrayUsingSelector:@selector(compare:)];
    while (_bands.arrangedSubviews.count>ordered.count) [_bands.arrangedSubviews.lastObject removeFromSuperview];
    while (_bands.arrangedSubviews.count<ordered.count) [_bands addArrangedSubview:[EPFrequencyBand new]];
    NSUInteger index = 0;
    for (NSNumber *mhz in ordered.reverseObjectEnumerator) {
        EPFrequencyBand *band = (EPFrequencyBand *)_bands.arrangedSubviews[index++];
        [band showMHz:mhz duration:[durations[mhz] doubleValue] total:total];
    }
    _bands.hidden = !ordered.count;
    _distribution.text = total>0 ? [NSString stringWithFormat:@"%@    ·    有效 %.2f 秒    ·    按区间起始频率统计",
        [_domains titleForSegmentAtIndex:_domains.selectedSegmentIndex],total] : @"等待连续的频率样本";
}

- (void)showCPU:(NSDictionary *)s {
    [_first show:_history key:@"cpu_pct" unit:@"%" precision:1];
    _first.note.text = s[@"app_cpu_pct"] ? [NSString stringWithFormat:@"%@    %@\n前台进程以单个核心为 100%%",
        EPForeground(s),reading(s,@"app_cpu_pct",1,@"%")] : @"";
    NSInteger core = _cores.tag + _cores.selectedSegmentIndex;
    NSString *load = [NSString stringWithFormat:@"load%ld",(long)core];
    NSString *frequency = [NSString stringWithFormat:@"mhz%ld",(long)_domains.selectedSegmentIndex];
    NSString *cycles = [NSString stringWithFormat:@"cycles%ld",(long)core];
    NSInteger mode = _mode.selectedSegmentIndex;
    _second.titleLabel.text = [NSString stringWithFormat:@"核心 %ld · %@",(long)core,
                               @[@"负载",@"频率",@"采样区间周期数"][mode]];
    [_second show:_history key:@[load,frequency,cycles][mode] unit:@[@"%",@"MHz",@"周期"][mode] precision:mode==0 ? 1 : 0];
    NSMutableArray *details = [@[reading(s,load,1,@"%"),reading(s,frequency,0,@" MHz"),reading(s,cycles,0,@" 周期")] mutableCopy];
    [details removeObjectAtIndex:mode];
    _second.note.text = [details componentsJoinedByString:@"    ·    "];
    [self showDistribution:frequency];
}

- (NSArray *)foregroundHistory:(BOOL)frames {
    NSDictionary *last = _history.lastObject;
    if (!last[@"pid"]) return @[];
    NSUInteger start = _history.count-1;
    while (start) {
        NSDictionary *current = _history[start], *prior = _history[start-1];
        if (!current[@"interval"] || ![last[@"pid"] isEqual:prior[@"pid"]] ||
            ![(last[@"bundle"] ?: @"") isEqual:(prior[@"bundle"] ?: @"")]) break;
        if (frames && (EPSplit(prior,current) || [current[@"app_overrun"] boolValue])) break;
        start--;
    }
    return [_history subarrayWithRange:NSMakeRange(start,_history.count-start)];
}

- (void)showGPU:(NSDictionary *)s {
    [_first show:_history key:@"gpu_pct" unit:@"%" precision:1];
    _first.note.text = s[@"derived_load"] ? @"按忙碌计数与实际采样间隔复算" :
        [s[@"gpu_pct_adjusted"] boolValue] ? @"已修正计时偏差" : @"";
    [_second show:_history key:@"gpu_mhz" unit:@"MHz" precision:0];
    NSUInteger mode = _mode.selectedSegmentIndex;
    _third.titleLabel.numberOfLines = 0;
    _third.titleLabel.text = [NSString stringWithFormat:@"%@    ·    %@",EPForeground(s),EPSource(s)];
    [_third show:[self foregroundHistory:YES] key:@[@"gpu_ms",@"queue_ms",@"draws"][mode]
            unit:mode==2 ? @"次" : @"ms" precision:mode==2 ? 0 : 2];
    if (!s[@"completed"]) {
        _third.note.text = @"当前区间缺少应用完成帧数据";
        return;
    }
    _third.note.text = [NSString stringWithFormat:@"%@    ·    有效 %@ / %@ 帧%@\n平均执行 %@    平均等待 %@    合计绘制 %@",
        mode==2 ? @"区间合计" : @"每帧平均",s[@"valid_frames"][mode],s[@"completed"],
        [s[@"app_overrun"] boolValue] ? @"    ·    部分帧已被覆盖" : @"",
        reading(s,@"gpu_ms",2,@" ms"),reading(s,@"queue_ms",2,@" ms"),reading(s,@"draws",0,@" 次")];
}

- (void)showMemory:(NSDictionary *)s {
    [_first show:_history key:@"memory_pct" unit:@"%" precision:1];
    _first.note.text = [NSString stringWithFormat:@"已用 %@    ·    总计 %@",bytes(s,@"used_bytes"),bytes(s,@"physical_bytes")];
    [_second show:[self foregroundHistory:NO] key:@"footprint_mib" unit:@"MiB" precision:1];
    _second.note.text = s[@"pid"] ? [NSString stringWithFormat:@"%@    ·    PID %@",EPForeground(s),s[@"pid"]] : @"—";
    for (NSString *key in _values) {
        if (![key isEqual:@"memory_pressure"]) _values[key].text = bytes(s,key);
    }
    UILabel *pressure = _values[@"memory_pressure"];
    pressure.text = [@[@"normal",@"warning",@"critical"] containsObject:s[@"memory_pressure"] ?: @""] ? EPMemoryPressure(s) : @"—";
    pressure.textColor = [s[@"memory_pressure"] isEqual:@"critical"] ? EPTheme.bad :
                         [s[@"memory_pressure"] isEqual:@"warning"] ? EPTheme.warn : EPTheme.text;
    NSUInteger mode = _mode.selectedSegmentIndex;
    NSString *key = memoryCounters()[mode];
    NSString *rate = [key stringByAppendingString:@"_rate"];
    [_third show:_history key:rate unit:@"页/秒" precision:1];
    _third.note.text = [NSString stringWithFormat:@"开机以来%@ %@    ·    每页 %@",[_mode titleForSegmentAtIndex:mode],
                        reading(s,key,0,@" 页"),bytes(s,@"page_bytes")];
}

- (void)temperature:(EPResourcePlot *)plot key:(NSString *)key points:(NSArray *)points time:(NSString *)time {
    [plot show:points key:key unit:@"°C" precision:1];
    double sum = 0, peak = -INFINITY;
    NSUInteger count = 0;
    for (NSDictionary *p in points) {
        double value = EPNumber(p,key,NAN);
        if (!isfinite(value)) continue;
        sum += value;
        peak = MAX(value,peak);
        count++;
    }
    plot.note.text = count ? [NSString stringWithFormat:@"平均 %.1f °C    ·    最高 %.1f °C\n%lu 次采样    ·    %@",
                              sum/count,peak,(unsigned long)count,time] : @"";
}

- (void)showTemperatures:(NSDictionary *)s {
    NSString *time = [NSString stringWithFormat:@"开机后 %.3f 秒",[s[@"x"] doubleValue]];
    [self temperature:_first key:@"tsens0" points:_history time:s[@"tsens0"] ? time : @"当前缺测"];
    [self temperature:_second key:@"tsens1" points:_history time:s[@"tsens1"] ? time : @"当前缺测"];
    NSMutableArray *battery = [NSMutableArray array];
    NSMutableSet *updates = [NSMutableSet set];
    for (NSDictionary *p in _history.reverseObjectEnumerator) {
        NSNumber *stamp = p[@"battery_update_s"];
        if (!stamp || !p[@"battery_temp_c"]) {
            if (!battery.count || [battery.lastObject objectForKey:@"battery_temp_c"])
                [battery addObject:@{@"x":p[@"x"],@"segment":p[@"segment"]}];
        } else if (![updates containsObject:stamp]) {
            [battery addObject:p];
            [updates addObject:stamp];
        }
    }
    NSString *updated = @"当前缺测";
    if (s[@"battery_update_s"] && s[@"battery_temp_c"]) {
        NSDate *date = [NSDate dateWithTimeIntervalSince1970:[s[@"battery_update_s"] doubleValue]];
        NSString *clock = [NSDateFormatter localizedStringFromDate:date dateStyle:NSDateFormatterNoStyle timeStyle:NSDateFormatterMediumStyle];
        updated = [@"更新于 " stringByAppendingString:clock];
    }
    [self temperature:_third key:@"battery_temp_c" points:battery.reverseObjectEnumerator.allObjects time:updated];
}

- (void)showIO:(NSDictionary *)s {
    NSArray<NSDictionary *> *points = [_history valueForKey:@"io"];
    NSArray<NSString *> *keys = ioMetrics();
    NSArray<EPResourcePlot *> *plots = @[_first,_second,_third,_fourth];
    NSDictionary *prior = _history.count>1 ? _history[_history.count-2] : nil;
    BOOL changed = prior && (![s[@"pid"] isEqual:prior[@"pid"]] ||
                             ![(s[@"bundle"] ?: @"") isEqual:(prior[@"bundle"] ?: @"")]);
    NSString *process = [s[@"pid"] intValue]>0 ? [NSString stringWithFormat:@"%@    ·    PID %@",EPForeground(s),s[@"pid"]] : nil;
    for (NSUInteger i=0; i<keys.count; ++i) {
        EPResourcePlot *plot = plots[i];
        NSString *key = keys[i];
        NSNumber *rate = points.lastObject[key];
        [plot show:points key:key unit:@"B/s" precision:rate.doubleValue>0 && rate.doubleValue<100 ? 1 : 0];
        BOOL disk = [key hasPrefix:@"app_disk_"];
        NSString *note = disk ? process : @"全机 Wi-Fi 物理接口 · en0";
        if (!s) note = @"等待本机样本";
        else if (disk && !process) note = @"缺测 · 无法识别前台进程";
        else if (!rate && !continuousIO(s)) note = @"缺测 · 等待连续采样";
        else if (!rate && disk && changed) note = @"缺测 · 等待新进程的连续采样";
        else if (!rate) note = disk ? @"缺测 · 进程磁盘计数不可用或权限不足" : @"缺测 · en0 接口计数不可用或权限不足";
        plot.note.text = note;
        plot.note.textColor = rate || !s ? EPTheme.subtext : EPTheme.warn;
    }
}

- (void)refresh {
    NSDictionary *s = _history.lastObject;
    double elapsed = [s[@"x"] doubleValue]-[_history.firstObject[@"x"] doubleValue];
    NSString *interval = s[@"interval"] ? [NSString stringWithFormat:@"采样间隔 %.1f ms",[s[@"interval"] doubleValue]/1000.] : @"等待连续采样";
    _sampling.text = s ? [NSString stringWithFormat:@"%@    ·    最近 %.1f 秒",interval,elapsed] : @"等待本机样本";
    if (_page==EPTemperaturePage && s[@"temp_c"])
        _sampling.text = [_sampling.text stringByAppendingFormat:@"    ·    当前芯片温度 %@",reading(s,@"temp_c",1,@" °C")];
    switch (_page) {
        case EPCPUPage: [self showCPU:s]; break;
        case EPGPUPage: [self showGPU:s]; break;
        case EPMemoryPage: [self showMemory:s]; break;
        case EPTemperaturePage: [self showTemperatures:s]; break;
        case EPIOPage: [self showIO:s]; break;
    }
}

- (void)scheduleRefresh {
    if (!_visible || _scrolling || _pending) return;
    _pending = YES;
    dispatch_async(dispatch_get_main_queue(),^{
        self->_pending = NO;
        if (self->_visible && !self->_scrolling && self.viewIfLoaded.window) [self refresh];
    });
}

- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    _visible = YES;
    [self refresh];
}
- (void)viewDidDisappear:(BOOL)animated {
    [super viewDidDisappear:animated];
    _visible = _scrolling = NO;
    [_glass setScrolling:NO];
}
- (void)scrollViewWillBeginDragging:(UIScrollView *)scrollView {
    (void)scrollView;
    _scrolling = YES;
    [_glass setScrolling:YES];
}
- (void)scrollViewDidEndDragging:(UIScrollView *)scrollView willDecelerate:(BOOL)decelerate {
    if (!decelerate) [self scrollViewDidEndDecelerating:scrollView];
}
- (void)scrollViewDidEndDecelerating:(UIScrollView *)scrollView {
    (void)scrollView;
    _scrolling = NO;
    [_glass setScrolling:NO];
    [self scheduleRefresh];
}
@end
