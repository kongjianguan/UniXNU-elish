#import "EPCoreReplay.h"
#import "EP.h"
#import <math.h>

// EPResources.m 中实时频率分布使用的同一行控件。
@interface EPFrequencyBand : UIView
- (void)showMHz:(NSNumber *)mhz duration:(double)seconds total:(double)total;
@end

static const NSUInteger domainBounds[] = {0,4,7,8};

static NSString *stamp(uint64_t us) {
    return [NSString stringWithFormat:@"%@.%03u",EPDuration(us/1000000),(unsigned)(us/1000%1000)];
}

static NSString *field(NSString *name, NSUInteger index) {
    return [name stringByAppendingFormat:@"%lu",(unsigned long)index];
}

static NSDictionary *corePoint(NSDictionary *sample, NSDictionary *point, NSDictionary *previous) {
    uint64_t t = [sample[@"t_us"] unsignedLongLongValue];
    uint64_t last = [previous[@"t_us"] unsignedLongLongValue];
    uint64_t span = [sample[@"span_us"] unsignedLongLongValue];
    BOOL continuous = previous && t>last && t-last==span && span<1000000 && ![sample[@"gap_us"] boolValue] &&
        [point[@"seq"] unsignedLongLongValue]==[previous[@"seq"] unsignedLongLongValue]+1 &&
        [point[@"segment"] isEqual:previous[@"sourceSegment"]] && last>=[point[@"boundary"] unsignedLongLongValue];
    NSMutableDictionary *row = [@{@"x":point[@"x"], @"seq":point[@"seq"], @"target":point[@"target"],
        @"sourceSegment":point[@"segment"], @"segment":@([previous[@"segment"] unsignedIntegerValue]+!continuous),
        @"t_us":sample[@"t_us"], @"span":@(continuous ? span : 0)} mutableCopy];
    NSDictionary *cores[8] = {nil};
    for (NSDictionary *core in sample[@"cores"]) {
        if (!core[@"id"]) continue;
        double index = EPNumber(core,@"id",NAN);
        if (!(index>=0 && index<8 && index==floor(index)) || cores[(NSUInteger)index]) return nil;
        cores[(NSUInteger)index] = core;
    }
    for (NSUInteger domain=0; domain<3; domain++) {
        NSUInteger begin = domainBounds[domain], end = domainBounds[domain+1];
        NSNumber *frequency = nil;
        BOOL conflict = NO;
        double load = 0, cycles = 0;
        for (NSUInteger i=begin; i<end; i++) {
            NSDictionary *core = cores[i];
            if (EPNumber(core,@"mhz",0)>0) {
                if (frequency && ![frequency isEqual:core[@"mhz"]]) conflict = YES;
                frequency = core[@"mhz"];
            }
            if (!continuous) continue;
            double pct = EPNumber(core,@"pct",NAN), count = EPNumber(core,@"cycles",NAN);
            if (pct>=0 && pct<=100) {
                row[field(@"load",i)] = core[@"pct"];
                load += pct;
            } else load = NAN;
            if (count>=0 && count<0x1p64 && count==floor(count)) {
                row[field(@"cycles",i)] = core[@"cycles"];
                cycles += count;
            } else cycles = NAN;
        }
        if (frequency && !conflict) row[field(@"mhz",domain)] = frequency;
        if (continuous && isfinite(load)) row[field(@"load",8+domain)] = @(load/(end-begin));
        if (continuous && isfinite(cycles)) row[field(@"cycles",8+domain)] = @(cycles);
    }
    return row;
}

typedef struct {
    uint64_t loadUS, cyclesUS, bins[5];
    double weightedLoad, totalCycles;
} EPCoreTotals;

@interface EPCoreSummary : NSObject {
@public
    EPCoreTotals totals[11];
    uint64_t spanUS, frequencyUS[3];
    NSMutableDictionary<NSNumber *,NSNumber *> *bands[3];
    NSMutableArray<NSDictionary *> *pageEnds;
}
- (void)add:(NSDictionary *)row previous:(NSDictionary *)previous;
@end

@implementation EPCoreSummary
- (instancetype)init {
    if ((self = [super init])) {
        pageEnds = [NSMutableArray array];
        for (NSUInteger d=0; d<3; d++) bands[d] = [NSMutableDictionary dictionary];
    }
    return self;
}
- (void)add:(NSDictionary *)row previous:(NSDictionary *)previous {
    uint64_t dt = [row[@"span"] unsignedLongLongValue];
    if (!dt) return;
    spanUS += dt;
    for (NSUInteger i=0; i<11; i++) {
        NSNumber *load = row[field(@"load",i)], *cycles = row[field(@"cycles",i)];
        if (load) {
            totals[i].loadUS += dt;
            totals[i].weightedLoad += load.doubleValue*dt;
            totals[i].bins[MIN(4U,(unsigned)(load.doubleValue/20))] += dt;
        }
        if (cycles) {
            totals[i].cyclesUS += dt;
            totals[i].totalCycles += cycles.doubleValue;
        }
    }
    // 频率是瞬时读数，负载与周期已经是当前采样区间的计数。
    for (NSUInteger d=0; d<3; d++) {
        NSString *key = field(@"mhz",d);
        NSNumber *mhz = previous[key];
        if (!mhz || !row[key]) continue;
        frequencyUS[d] += dt;
        bands[d][mhz] = @([bands[d][mhz] unsignedLongLongValue]+dt);
    }
}
@end

@interface EPCorePage : NSObject
@property(nonatomic,strong) EPCoreSummary *summary;
@property(nonatomic,copy) NSArray<NSDictionary *> *points;
@property(nonatomic) NSUInteger page, cursor;
@property(nonatomic,copy) NSString *failure;
@end

@implementation EPCorePage
- (void)read:(EPRecording *)recording page:(NSUInteger)requested time:(NSNumber *)time
     summary:(EPCoreSummary *)summary task:(NSOperation *)task {
    if (recording.failure || !recording.pages) {
        _failure = recording.failure ?: @"当前筛选范围没有样本";
        return;
    }
    _summary = summary ?: [EPCoreSummary new];
    NSUInteger first = summary ? requested : 0, limit = summary ? requested+1 : recording.pages;
    NSDictionary *previous = first ? summary->pageEnds[first-1] : nil;
    uint64_t origin = [recording.header[@"session"][@"started_us"] unsignedLongLongValue];
    uint64_t target = time.unsignedLongLongValue, nearest = UINT64_MAX;
    NSUInteger count = 0;
    for (NSUInteger i=first; i<limit; i++) @autoreleasepool {
        if (task.cancelled) return;
        EPRecording *section = i==recording.page ? recording : [recording readPage:i];
        if (section.failure || !section.points.count) {
            _failure = section.failure ?: @"录制页没有可读样本";
            return;
        }
        NSMutableArray *rows = [NSMutableArray arrayWithCapacity:section.points.count];
        for (NSDictionary *point in section.points) @autoreleasepool {
            if (task.cancelled) return;
            NSDictionary *sample = [section sampleAt:point];
            uint64_t t = [sample[@"t_us"] unsignedLongLongValue];
            if (!sample || t<origin || t-origin!=(uint64_t)llround([point[@"x"] doubleValue]*1e6)) {
                _failure = @"录制样本与索引不符，请重新打开录制";
                return;
            }
            NSDictionary *row = corePoint(sample,point,previous);
            if (!row) { _failure = @"样本核心编号无效或重复"; return; }
            if (!summary) [_summary add:row previous:previous];
            uint64_t relative = t-origin;
            uint64_t distance = relative>=target ? relative-target : target-relative;
            if ((time && distance<nearest) || (!time && i==requested && !rows.count)) {
                nearest = distance;
                _page = i;
                _cursor = rows.count;
            }
            [rows addObject:row];
            previous = row;
            count++;
        }
        if (!summary) [_summary->pageEnds addObject:previous];
        if (i==_page) _points = rows.copy;
    }
    if (!summary && count!=[recording.summary[@"selected_samples"] unsignedIntegerValue])
        _failure = @"筛选样本数量不一致，请重新打开录制";
}
@end

static UILabel *textLabel(CGFloat size, UIColor *color) {
    UILabel *label = [UILabel new];
    label.font = [EPTheme mono:size weight:UIFontWeightMedium];
    label.textColor = color;
    label.numberOfLines = 0;
    return label;
}

static UIStackView *column(NSArray<UIView *> *views, CGFloat spacing) {
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:views];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = spacing;
    return stack;
}

static EPCard *card(NSString *title, UIView *body) {
    EPCard *panel = [[EPCard alloc] initWithTitle:title];
    UIView *content = panel.contentView;
    body.translatesAutoresizingMaskIntoConstraints = NO;
    [content addSubview:body];
    [NSLayoutConstraint activateConstraints:@[
        [body.topAnchor constraintEqualToAnchor:content.topAnchor],
        [body.bottomAnchor constraintEqualToAnchor:content.bottomAnchor],
        [body.leadingAnchor constraintEqualToAnchor:content.leadingAnchor],
        [body.trailingAnchor constraintEqualToAnchor:content.trailingAnchor]
    ]];
    return panel;
}

@interface EPCoreReplay : UIViewController
- (instancetype)initWithRecording:(EPRecording *)recording time:(NSNumber *)time;
@end

@implementation EPCoreReplay {
    EPRecording *_recording;
    NSNumber *_time;
    NSOperationQueue *_reads;
    EPCorePage *_data;
    UISegmentedControl *_domains, *_cores;
    UIBarButtonItem *_back, *_next;
    UIStackView *_selectors, *_columns, *_bands, *_loads;
    UILabel *_position, *_readout, *_scope, *_coverage, *_loadSummary, *_frequencySummary;
    NSArray<EPLineChart *> *_charts;
    NSArray<EPCard *> *_plots;
}

- (instancetype)initWithRecording:(EPRecording *)recording time:(NSNumber *)time {
    if ((self = [super initWithNibName:nil bundle:nil])) {
        _recording = recording;
        _time = time;
        _reads = [NSOperationQueue new];
        _reads.maxConcurrentOperationCount = 1;
        _reads.qualityOfService = NSQualityOfServiceUserInitiated;
        self.title = @"逐核回看";
    }
    return self;
}

- (void)dealloc { [_reads cancelAllOperations]; }

- (UISegmentedControl *)picker:(NSArray *)titles label:(NSString *)label identifier:(NSString *)identifier {
    UISegmentedControl *picker = [[UISegmentedControl alloc] initWithItems:titles];
    picker.accessibilityLabel = label;
    picker.accessibilityIdentifier = identifier;
    picker.selectedSegmentTintColor = [EPTheme.accent colorWithAlphaComponent:.36];
    [picker addTarget:self action:@selector(change:) forControlEvents:UIControlEventValueChanged];
    return picker;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = EPTheme.background;
    self.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
    self.navigationItem.largeTitleDisplayMode = UINavigationItemLargeTitleDisplayModeNever;
    if (_recording.pages>1) {
        _back = [[UIBarButtonItem alloc] initWithTitle:@"上一页" style:UIBarButtonItemStylePlain target:self action:@selector(turn:)];
        _next = [[UIBarButtonItem alloc] initWithTitle:@"下一页" style:UIBarButtonItemStylePlain target:self action:@selector(turn:)];
        self.navigationItem.rightBarButtonItems = @[_next,_back];
    }
    _domains = [self picker:@[@"核心 0–3",@"核心 4–6",@"核心 7"] label:@"CPU 频率域" identifier:@"coreReplay.domains"];
    _domains.selectedSegmentIndex = 0;
    _cores = [self picker:@[] label:@"选择核心" identifier:@"coreReplay.cores"];
    [self configureCores];
    _selectors = column(@[_domains,_cores],10);
    _position = textLabel(13,EPTheme.subtext);
    _position.accessibilityIdentifier = @"coreReplay.position";
    _readout = textLabel(15,EPTheme.text);
    _readout.accessibilityIdentifier = @"coreReplay.cursor";
    UIStackView *header = column(@[_selectors,_position,_readout],7);
    header.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:header];

    NSMutableArray *charts = [NSMutableArray array], *cards = [NSMutableArray array];
    NSArray *titles = @[@"核心负载",@"频率域",@"采样区间周期数"];
    NSArray *units = @[@"%",@"MHz",@"周期"];
    NSArray *colors = @[EPTheme.accent,EPTheme.orange,EPTheme.good];
    __weak EPCoreReplay *weak = self;
    for (NSUInteger i=0; i<titles.count; i++) {
        EPLineChart *plot = [EPLineChart new];
        plot.unit = units[i];
        plot.tint = colors[i];
        plot.emptyText = @"本页没有有效读数";
        plot.inspect = ^(NSUInteger index) { [weak inspect:index]; };
        plot.accessibilityIdentifier = @[@"coreReplay.load",@"coreReplay.frequency",@"coreReplay.cycles"][i];
        [plot.heightAnchor constraintEqualToConstant:155].active = YES;
        [charts addObject:plot];
        [cards addObject:card(titles[i],plot)];
    }
    _charts = charts.copy;
    _plots = cards.copy;
    _scope = textLabel(13,EPTheme.subtext);
    _coverage = textLabel(14,EPTheme.text);
    _coverage.accessibilityIdentifier = @"coreReplay.coverage";
    _frequencySummary = textLabel(13,EPTheme.subtext);
    _loadSummary = textLabel(13,EPTheme.subtext);
    _bands = column(@[],12);
    _loads = column(@[],12);
    UIStackView *stats = column(@[
        card(@"所选范围",column(@[_scope,_coverage],10)),
        card(@"频率分布 · 采样估计",column(@[_frequencySummary,_bands],12)),
        card(@"负载分布",column(@[_loadSummary,_loads],12))
    ],12);
    _columns = column(@[column(_plots,12),stats],12);
    _columns.translatesAutoresizingMaskIntoConstraints = NO;
    UIScrollView *scroll = [UIScrollView new];
    scroll.translatesAutoresizingMaskIntoConstraints = NO;
    scroll.alwaysBounceVertical = YES;
    [self.view addSubview:scroll];
    [scroll addSubview:_columns];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide, *content = scroll.contentLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [header.topAnchor constraintEqualToAnchor:safe.topAnchor constant:8],
        [header.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:16],
        [header.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-16],
        [scroll.topAnchor constraintEqualToAnchor:header.bottomAnchor constant:8],
        [scroll.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [scroll.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [scroll.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor],
        [_columns.topAnchor constraintEqualToAnchor:content.topAnchor constant:4],
        [_columns.bottomAnchor constraintEqualToAnchor:content.bottomAnchor constant:-20],
        [_columns.leadingAnchor constraintEqualToAnchor:content.leadingAnchor constant:14],
        [_columns.trailingAnchor constraintEqualToAnchor:content.trailingAnchor constant:-14],
        [_columns.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor constant:-28]
    ]];
    [self loadPage:_recording.page time:_time];
}

- (void)viewWillLayoutSubviews {
    [super viewWillLayoutSubviews];
    BOOL wide = self.view.safeAreaLayoutGuide.layoutFrame.size.width>=730;
    for (UIStackView *row in @[_selectors,_columns]) {
        UILayoutConstraintAxis axis = wide ? UILayoutConstraintAxisHorizontal : UILayoutConstraintAxisVertical;
        if (row.axis==axis) continue;
        row.axis = axis;
        row.distribution = wide ? UIStackViewDistributionFillEqually : UIStackViewDistributionFill;
        row.alignment = wide ? UIStackViewAlignmentTop : UIStackViewAlignmentFill;
    }
}

- (void)turn:(UIBarButtonItem *)sender {
    [self loadPage:sender==_next ? _data.page+1 : _data.page-1 time:nil];
}

- (void)loadPage:(NSUInteger)page time:(NSNumber *)time {
    _back.enabled = _next.enabled = _domains.enabled = _cores.enabled = NO;
    _position.text = @"正在读取逐核样本";
    _readout.text = nil;
    _columns.hidden = YES;
    EPRecording *recording = _recording;
    EPCoreSummary *summary = _data.summary;
    NSBlockOperation *operation = [NSBlockOperation new];
    __weak NSOperation *weakOperation = operation;
    __weak EPCoreReplay *weak = self;
    [operation addExecutionBlock:^{
        NSOperation *task = weakOperation;
        EPCorePage *data = [EPCorePage new];
        [data read:recording page:page time:time summary:summary task:task];
        if (task.cancelled) return;
        dispatch_async(dispatch_get_main_queue(),^{
            EPCoreReplay *owner = weak;
            if (!owner || task.cancelled) return;
            [owner display:data];
        });
    }];
    [_reads addOperation:operation];
}

- (void)display:(EPCorePage *)data {
    if (data.failure) {
        _position.text = data.failure;
        return;
    }
    _data = data;
    _back.enabled = data.page>0;
    _next.enabled = data.page+1<_recording.pages;
    _domains.enabled = _cores.enabled = YES;
    _columns.hidden = NO;
    NSDictionary *selection = _recording.selection;
    NSString *source = [selection[@"source"] isEqual:@"primary"] ? @"录制主来源" : EPSource(@{@"fps_source":selection[@"source"] ?: @""});
    NSString *target = selection[@"bundle"] ?: @"全部前台";
    if (!target.length) target = @"前台未知";
    if (selection[@"pid"]) target = [target stringByAppendingFormat:@" · PID %@",selection[@"pid"]];
    uint64_t begin = [selection[@"from_us"] unsignedLongLongValue];
    uint64_t end = [(selection[@"through_us"] ?: _recording.summary[@"duration_us"]) unsignedLongLongValue];
    _scope.text = [NSString stringWithFormat:@"%@ · %@\n%@ 至 %@\n%@ 个样本 · %@ 段 · 连续 %.3f 秒%@",target,source,
        stamp(begin),stamp(end),_recording.summary[@"selected_samples"],_recording.summary[@"segments"],
        data.summary->spanUS/1e6,_recording.footer ? @"" : @" · 录制中断"];
    for (EPLineChart *chart in _charts) chart.points = data.points;
    [self refresh];
}

- (void)configureCores {
    [_cores removeAllSegments];
    NSUInteger domain = _domains.selectedSegmentIndex;
    NSUInteger first = domainBounds[domain], end = domainBounds[domain+1];
    if (end-first>1) [_cores insertSegmentWithTitle:@"全域" atIndex:0 animated:NO];
    for (NSUInteger i=first; i<end; i++) {
        NSString *name = [NSString stringWithFormat:@"核心 %lu",(unsigned long)i];
        [_cores insertSegmentWithTitle:name atIndex:_cores.numberOfSegments animated:NO];
    }
    _cores.selectedSegmentIndex = 0;
    _cores.hidden = end-first==1;
}

- (void)change:(UISegmentedControl *)sender {
    if (sender==_domains) [self configureCores];
    [self refresh];
}

- (void)inspect:(NSUInteger)index {
    _data.cursor = index;
    NSDictionary *point = _data.points[index];
    for (EPLineChart *chart in _charts) chart.cursor = (NSInteger)index;
    NSString *time = stamp((uint64_t)llround([point[@"x"] doubleValue]*1e6));
    NSString *page = _recording.pages>1 ? [NSString stringWithFormat:@"第 %lu / %lu 页 · ",
        (unsigned long)_data.page+1,(unsigned long)_recording.pages] : @"";
    NSString *span = [point[@"span"] unsignedLongLongValue] ? [NSString stringWithFormat:@"%.3f ms",[point[@"span"] doubleValue]/1000] : @"—";
    _position.text = [NSString stringWithFormat:@"%@%@ · 序号 %@ · 区间 %@ · %@",page,time,point[@"seq"],span,point[@"target"]];
    NSString *load = _charts[0].metric, *frequency = _charts[1].metric, *cycles = _charts[2].metric;
    _readout.text = [NSString stringWithFormat:@"负载 %@    频率 %@    周期数 %@",
        point[load] ? EPMetric(point,load,1,@"%") : @"—",point[frequency] ? EPMetric(point,frequency,0,@" MHz") : @"—",
        point[cycles] ?: @"—"];
}

- (void)refresh {
    NSUInteger domain = _domains.selectedSegmentIndex, selection = _cores.selectedSegmentIndex;
    BOOL aggregate = domain!=2 && selection==0;
    NSUInteger index = aggregate ? 8+domain : domainBounds[domain]+(domain==2 ? 0 : selection-1);
    NSString *name = [_domains titleForSegmentAtIndex:domain];
    NSString *core = [_cores titleForSegmentAtIndex:selection];
    _charts[0].metric = field(@"load",index);
    _charts[1].metric = field(@"mhz",domain);
    _charts[2].metric = field(@"cycles",index);
    _plots[0].titleLabel.text = aggregate ? [name stringByAppendingString:@" · 平均负载"] : [core stringByAppendingString:@" · 负载"];
    _plots[1].titleLabel.text = [name stringByAppendingString:@" · 频率"];
    _plots[2].titleLabel.text = aggregate ? [name stringByAppendingString:@" · 区间周期总和"] : [core stringByAppendingString:@" · 区间周期数"];
    [self inspect:_data.cursor];
    EPCoreSummary *summary = _data.summary;
    EPCoreTotals stats = summary->totals[index];
    uint64_t freq = summary->frequencyUS[domain];
    NSString *total = stats.cyclesUS ? [NSString stringWithFormat:@"%.0f",stats.totalCycles] : @"—";
    _coverage.text = [NSString stringWithFormat:@"负载有效 %.3f 秒 · 缺测 %.3f 秒\n频率有效 %.3f 秒 · 缺测 %.3f 秒\n周期有效 %.3f 秒 · 缺测 %.3f 秒\n累计 %@ 周期 · 仅计同段连续区间",
        stats.loadUS/1e6,(summary->spanUS-stats.loadUS)/1e6,freq/1e6,(summary->spanUS-freq)/1e6,
        stats.cyclesUS/1e6,(summary->spanUS-stats.cyclesUS)/1e6,total];
    _frequencySummary.text = freq ? @"按区间起始频率统计，占比以有效时长计算。" : @"没有连续的频率读数";
    for (UIView *row in _bands.arrangedSubviews) [row removeFromSuperview];
    NSDictionary *durations = summary->bands[domain];
    NSArray *frequencies = [durations.allKeys sortedArrayUsingSelector:@selector(compare:)];
    for (NSNumber *mhz in frequencies.reverseObjectEnumerator) {
        EPFrequencyBand *row = [EPFrequencyBand new];
        [row showMHz:mhz duration:[durations[mhz] doubleValue]/1e6 total:freq/1e6];
        [_bands addArrangedSubview:row];
    }
    _bands.hidden = !freq;
    for (UIView *row in _loads.arrangedSubviews) [row removeFromSuperview];
    _loads.hidden = !stats.loadUS;
    if (!stats.loadUS) { _loadSummary.text = @"没有有效的负载区间"; return; }
    _loadSummary.text = [NSString stringWithFormat:@"按时长加权平均 %.1f%%",stats.weightedLoad/stats.loadUS];
    NSArray *labels = @[@"0 至不足 20%",@"20 至不足 40%",@"40 至不足 60%",@"60 至不足 80%",@"80 至 100%"];
    for (NSUInteger i=0; i<labels.count; i++) {
        double fraction = (double)stats.bins[i]/stats.loadUS;
        UILabel *label = textLabel(13,EPTheme.text);
        label.text = [NSString stringWithFormat:@"%@    %.3f 秒    %.1f%%",labels[i],stats.bins[i]/1e6,100*fraction];
        UIProgressView *bar = [[UIProgressView alloc] initWithProgressViewStyle:UIProgressViewStyleDefault];
        bar.trackTintColor = EPTheme.divider;
        bar.progressTintColor = EPTheme.accent;
        bar.progress = fraction;
        bar.isAccessibilityElement = NO;
        [_loads addArrangedSubview:column(@[label,bar],5)];
    }
}
@end

UIViewController *EPCoreReplayController(EPRecording *recording, NSNumber *relativeUS) {
    return [[EPCoreReplay alloc] initWithRecording:recording time:relativeUS];
}
