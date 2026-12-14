#import "EP.h"
#import "EPGlass.h"
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>

static UILabel *label(NSString *text, CGFloat size, UIColor *color) {
    UILabel *l = [UILabel new];
    l.text = text;
    l.textColor = color;
    l.font = [EPTheme mono:size weight:size >= 18 ? UIFontWeightSemibold : UIFontWeightMedium];
    l.numberOfLines = 0;
    return l;
}

static UIStackView *group(NSArray *views, BOOL horizontal) {
    UIStackView *v = [[UIStackView alloc] initWithArrangedSubviews:views];
    v.axis = horizontal ? UILayoutConstraintAxisHorizontal : UILayoutConstraintAxisVertical;
    v.spacing = 12;
    if (horizontal) v.distribution = UIStackViewDistributionFillEqually;
    return v;
}

static void pin(UIView *child, UIView *host) {
    child.translatesAutoresizingMaskIntoConstraints = NO;
    [host addSubview:child];
    [NSLayoutConstraint activateConstraints:@[
        [child.leadingAnchor constraintEqualToAnchor:host.leadingAnchor],
        [child.trailingAnchor constraintEqualToAnchor:host.trailingAnchor],
        [child.topAnchor constraintEqualToAnchor:host.topAnchor],
        [child.bottomAnchor constraintEqualToAnchor:host.bottomAnchor]]];
}

static EPCard *card(NSString *title, NSArray *views) {
    EPCard *view = [[EPCard alloc] initWithTitle:title];
    pin(group(views,NO),view.contentView);
    return view;
}

static UIButton *button(NSString *title, NSString *icon, id target, SEL action, BOOL filled) {
    UIButton *b = [UIButton buttonWithType:UIButtonTypeSystem];
    UIButtonConfiguration *config = filled ? UIButtonConfiguration.filledButtonConfiguration : UIButtonConfiguration.tintedButtonConfiguration;
    config.title = title;
    if (icon.length) config.image = [UIImage systemImageNamed:icon];
    config.imagePadding = 7;
    config.cornerStyle = UIButtonConfigurationCornerStyleLarge;
    config.baseBackgroundColor = EPTheme.accent;
    config.baseForegroundColor = filled ? UIColor.whiteColor : [UIColor colorWithRed:.49 green:.73 blue:1 alpha:1];
    b.configuration = config;
    [b.heightAnchor constraintGreaterThanOrEqualToConstant:46].active = YES;
    if (action) [b addTarget:target action:action forControlEvents:UIControlEventTouchUpInside];
    return b;
}
static void alert(UIViewController *vc, NSString *text) {
    UIAlertController *a = [UIAlertController alertControllerWithTitle:@"帧率监测" message:text preferredStyle:UIAlertControllerStyleAlert];
    [a addAction:[UIAlertAction actionWithTitle:@"知道了" style:UIAlertActionStyleDefault handler:nil]];
    [vc presentViewController:a animated:YES completion:nil];
}
static NSString *when(NSDictionary *p) {
    uint64_t ms = (uint64_t)llround([p[@"x"] doubleValue]*1e6)/1000;
    return [NSString stringWithFormat:@"%@.%03lu",EPDuration(ms/1000),(unsigned long)(ms%1000)];
}
static NSString *localDate(NSDate *date) {
    if (!date) return @"时间不可用";
    return [NSDateFormatter localizedStringFromDate:date dateStyle:NSDateFormatterMediumStyle timeStyle:NSDateFormatterMediumStyle];
}
static NSString *recordingTime(NSString *stamp) {
    NSISO8601DateFormatter *parser = [NSISO8601DateFormatter new];
    if ([stamp containsString:@"."]) parser.formatOptions |= NSISO8601DateFormatWithFractionalSeconds;
    return localDate([parser dateFromString:stamp]);
}
static NSDate *downloadedRecordingStart(NSString *name) {
    static NSDateFormatter *parser;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        parser = [NSDateFormatter new];
        parser.locale = [NSLocale localeWithLocaleIdentifier:@"en_US_POSIX"];
        parser.dateFormat = @"'Performance-'yyyy-MM-dd'T'HH-mm-ss.SSSXXXXX";
    });
    return [parser dateFromString:name];
}
static NSArray *metrics(void) {
    return @[@[@"帧率",@"fps",@"FPS"],@[@"最长帧间隔",@"frame_ms",@"ms"],@[@"全机 CPU",@"cpu_pct",@"%"],
             @[@"进程 CPU",@"app_cpu_pct",@"%"],@[@"进程 CPU cycles",@"cycles",@"cycles"],
             @[@"最高核心频率",@"core_mhz",@"MHz"],@[@"最高线程负载",@"thread_pct",@"%"],
             @[@"全机 GPU 负载",@"gpu_pct",@"%"],@[@"全机 GPU 频率",@"gpu_mhz",@"MHz"],@[@"常驻内存",@"rss_mb",@"MiB"],
             @[@"系统内存占用（含缓存）",@"memory_pct",@"%"],@[@"前台内存足迹",@"footprint_mib",@"MiB"],
             @[@"文件页",@"file_backed_mib",@"MiB"],@[@"压缩器占用",@"compressor_mib",@"MiB"],
             @[@"芯片温度",@"temp_c",@"°C"],@[@"电池放电功率",@"power_mw",@"mW"]];
}

@interface EPPage : UIViewController
@property(nonatomic,strong) UIStackView *body, *columns;
@property(nonatomic,strong) UIScrollView *scroll;
@property(nonatomic,strong) EPLineChart *chart;
@property(nonatomic,strong) UIButton *metric;
- (void)metricChanged;
@end
@implementation EPPage
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = EPTheme.background;
    _scroll = [UIScrollView new];
    pin(_scroll,self.view);
    _scroll.alwaysBounceVertical = YES;
    _body = group(@[],NO);
    _body.translatesAutoresizingMaskIntoConstraints = NO;
    [_scroll addSubview:_body];
    UILayoutGuide *guide = _scroll.contentLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [_body.topAnchor constraintEqualToAnchor:guide.topAnchor constant:16],
        [_body.leadingAnchor constraintEqualToAnchor:guide.leadingAnchor constant:18],
        [_body.trailingAnchor constraintEqualToAnchor:guide.trailingAnchor constant:-18],
        [_body.bottomAnchor constraintEqualToAnchor:guide.bottomAnchor constant:-28],
        [_body.widthAnchor constraintEqualToAnchor:_scroll.frameLayoutGuide.widthAnchor constant:-36]]];
    _chart = [EPLineChart new];
    [_chart.heightAnchor constraintEqualToConstant:206].active = YES;
    _metric = button(@"帧率",@"chart.xyaxis.line",nil,NULL,NO);
    _metric.showsMenuAsPrimaryAction = YES;
    _metric.changesSelectionAsPrimaryAction = YES;
    NSMutableArray *actions = [NSMutableArray array];
    __weak EPPage *weak = self;
    for (NSArray *m in metrics()) {
        UIAction *a = [UIAction actionWithTitle:m[0] image:nil identifier:nil handler:^(UIAction *action) {
            (void)action;
            weak.chart.metric = m[1];
            weak.chart.unit = m[2];
            [weak.chart setNeedsDisplay];
            [weak metricChanged];
        }];
        if (!actions.count) a.state = UIMenuElementStateOn;
        [actions addObject:a];
    }
    _metric.menu = [UIMenu menuWithTitle:@"选择曲线" children:actions];
}
- (void)metricChanged {}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    BOOL wide = self.view.bounds.size.width >= 880;
    if ((_columns.axis == UILayoutConstraintAxisHorizontal) == wide) return;
    _columns.axis = wide ? UILayoutConstraintAxisHorizontal : UILayoutConstraintAxisVertical;
    _columns.distribution = wide ? UIStackViewDistributionFillEqually : UIStackViewDistributionFill;
    _columns.alignment = wide ? UIStackViewAlignmentTop : UIStackViewAlignmentFill;
}
@end

@interface EPReplay : EPPage <UITableViewDataSource,UITableViewDelegate>
@property(nonatomic,strong) EPRecording *recording;
@end

static const NSUInteger eventsPerPage = 32;

static void setButtonTitle(UIButton *button, NSString *title) {
    UIButtonConfiguration *config = button.configuration;
    config.title = title;
    config.titleLineBreakMode = NSLineBreakByTruncatingMiddle;
    button.configuration = config;
}

@implementation EPReplay {
    UILabel *_summary,*_readout,*_detail,*_range,*_slow,*_rule;
    UIButton *_back,*_next,*_scope,*_source,*_targetRate,*_report;
    UIButton *_previousEvents,*_nextEvents,*_eventPageButton;
    UIStackView *_eventPager,*_eventBody,*_filters;
    UISegmentedControl *_eventMode;
    NSRange _eventRange;
    UITableView *_table;
    NSUInteger _requested;
    BOOL _loading;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"录制回看";
    self.navigationItem.rightBarButtonItems = @[
        [[UIBarButtonItem alloc] initWithBarButtonSystemItem:UIBarButtonSystemItemAction target:self action:@selector(share:)],
        [[UIBarButtonItem alloc] initWithTitle:@"存到文件" style:UIBarButtonItemStylePlain target:self action:@selector(exportFile)]];
    _summary = label(@"",15,EPTheme.text);
    _readout = label(@"",16,EPTheme.text);
    _detail = label(@"",15,EPTheme.text);
    _range = label(@"",13,EPTheme.subtext);
    _range.textAlignment = NSTextAlignmentCenter;
    _slow = label(@"",14,EPTheme.subtext);
    _scope = button(@"全部前台",nil,nil,NULL,NO);
    _source = button(@"录制主来源",nil,nil,NULL,NO);
    _targetRate = button(@"设置目标帧率",nil,nil,NULL,NO);
    _scope.accessibilityLabel = @"选择应用和进程";
    _source.accessibilityLabel = @"选择帧来源";
    _targetRate.accessibilityLabel = @"设置目标帧率";
    _scope.showsMenuAsPrimaryAction = _source.showsMenuAsPrimaryAction = _targetRate.showsMenuAsPrimaryAction = YES;
    _filters = group(@[_scope,_source,_targetRate],YES);
    _eventMode = [[UISegmentedControl alloc] initWithItems:@[@"物理刷新率",@"目标帧率",@"恢复间隔"]];
    _eventMode.selectedSegmentIndex = 0;
    [_eventMode addTarget:self action:@selector(eventModeChanged) forControlEvents:UIControlEventValueChanged];
    _back = button(@"上一段",@"chevron.left",self,@selector(change:),NO);
    _next = button(@"下一段",@"chevron.right",self,@selector(change:),NO);
    _previousEvents = button(@"上一页",@"chevron.left",self,@selector(changeEvents:),NO);
    _nextEvents = button(@"下一页",@"chevron.right",self,@selector(changeEvents:),NO);
    _eventPageButton = button(@"",@"number",self,@selector(jumpToEvents),NO);
    _eventPager = group(@[_previousEvents,_eventPageButton,_nextEvents],YES);
    _table = [[UITableView alloc] initWithFrame:CGRectZero style:UITableViewStylePlain];
    _table.delegate = self;
    _table.dataSource = self;
    _table.backgroundColor = UIColor.clearColor;
    _table.rowHeight = UITableViewAutomaticDimension;
    _table.estimatedRowHeight = 72;
    NSLayoutConstraint *tableHeight = [_table.heightAnchor constraintEqualToConstant:260];
    tableHeight.priority = UILayoutPriorityDefaultHigh;
    tableHeight.active = YES;
    __weak EPReplay *weak = self;
    self.chart.inspect = ^(NSUInteger i){ [weak inspect:i]; };
    [_table registerClass:UITableViewCell.class forCellReuseIdentifier:@"event"];
    _rule = label(EPRule,13,EPTheme.subtext);
    _eventBody = group(@[_eventMode,_slow,_table,_rule],NO);
    self.columns = group(@[group(@[
        card(@"时间轴   /   拖动曲线查看样本",@[self.metric,self.chart,_readout,group(@[_back,_range,_next],YES)]),
        card(@"帧间隔   /   点击定位",@[_eventBody])],NO),
        card(@"所选样本   /   核心与线程",@[_detail])],NO);
    _report = button(@"导出分析报告",@"doc.text",self,@selector(exportReport),NO);
    [self.body addArrangedSubview:card(@"录制报告",@[_filters,_summary,_report])];
    [self.body addArrangedSubview:self.columns];
    [self refresh];
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    UILayoutConstraintAxis axis = self.view.bounds.size.width < 600 ? UILayoutConstraintAxisVertical : UILayoutConstraintAxisHorizontal;
    if (_filters.axis != axis) _filters.axis = axis;
}
- (UIAction *)choice:(NSString *)title selection:(NSDictionary *)selection {
    NSDictionary *options = selection.copy;
    __weak EPReplay *weak = self;
    UIAction *item = [UIAction actionWithTitle:title image:nil identifier:nil handler:^(UIAction *action) {
        (void)action;
        [weak loadSelection:options page:0];
    }];
    if ([options isEqual:_recording.selection]) item.state = UIMenuElementStateOn;
    return item;
}
- (NSDictionary *)selectionWithRate:(NSInteger)rate {
    NSMutableDictionary *selection = _recording.selection.mutableCopy;
    selection[@"target_fps"] = rate ? @(rate) : nil;
    selection[@"target_fps_source"] = rate ? @"user" : nil;
    return selection;
}
- (void)customRate {
    UIAlertController *picker = [UIAlertController alertControllerWithTitle:@"指定目标帧率"
        message:@"输入应用的目标 FPS（1 至 1000）。物理刷新统计始终保留。" preferredStyle:UIAlertControllerStyleAlert];
    [picker addTextFieldWithConfigurationHandler:^(UITextField *field) {
        field.keyboardType = UIKeyboardTypeNumberPad;
        field.accessibilityLabel = @"目标 FPS";
    }];
    __block NSInteger rate = 0;
    UIAlertAction *apply = [UIAlertAction actionWithTitle:@"应用" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        (void)action;
        [self loadSelection:[self selectionWithRate:rate] page:0];
    }];
    apply.enabled = NO;
    [picker.textFields.firstObject addAction:[UIAction actionWithHandler:^(UIAction *action) {
        UITextField *field = action.sender;
        rate = field.text.integerValue;
        apply.enabled = rate > 0 && rate <= 1000 &&
            [field.text rangeOfCharacterFromSet:NSCharacterSet.decimalDigitCharacterSet.invertedSet].location == NSNotFound;
    }] forControlEvents:UIControlEventEditingChanged];
    [picker addAction:[UIAlertAction actionWithTitle:@"取消" style:UIAlertActionStyleCancel handler:nil]];
    [picker addAction:apply];
    [self presentViewController:picker animated:YES completion:nil];
}
- (void)refreshMenus {
    NSDictionary *selection = _recording.selection;
    NSMutableDictionary *scope = selection.mutableCopy;
    [scope removeObjectsForKeys:@[@"bundle",@"pid"]];
    NSMutableArray *apps = [NSMutableArray arrayWithObject:[self choice:@"全部前台" selection:scope]];
    NSMutableDictionary<NSString *,NSMutableArray *> *groups = [NSMutableDictionary dictionary];
    NSMutableSet *sources = [NSMutableSet set];
    NSString *scopeTitle = @"全部前台";
    for (NSDictionary *entry in _recording.targets) {
        NSString *bundle = entry[@"bundle"];
        NSNumber *pid = entry[@"pid"];
        if ((!selection[@"bundle"] || [selection[@"bundle"] isEqual:bundle]) &&
            (!selection[@"pid"] || [selection[@"pid"] isEqual:pid])) [sources addObjectsFromArray:entry[@"sources"]];
        scope[@"bundle"] = bundle;
        [scope removeObjectForKey:@"pid"];
        if (!groups[bundle]) {
            NSString *title = bundle.length ? @"全部进程" : @"前台未知";
            groups[bundle] = [NSMutableArray arrayWithObject:[self choice:title selection:scope]];
            if ([scope isEqual:selection]) scopeTitle = bundle.length ? bundle : title;
        }
        if (!bundle.length && !pid.intValue) continue;
        scope[@"pid"] = pid;
        NSString *title = [NSString stringWithFormat:@"%@ · PID %@",entry[@"process"] ?: @"进程",pid.intValue ? pid.stringValue : @"不可用"];
        [groups[bundle] addObject:[self choice:title selection:scope]];
        if ([scope isEqual:selection]) scopeTitle = title;
    }
    for (NSString *bundle in [groups.allKeys sortedArrayUsingSelector:@selector(compare:)]) {
        NSArray *choices = groups[bundle];
        if (choices.count == 1 && !bundle.length) [apps addObject:choices.firstObject];
        else [apps addObject:[UIMenu menuWithTitle:bundle.length ? bundle : @"前台未知" children:choices]];
    }
    _scope.menu = [UIMenu menuWithTitle:@"应用与进程" children:apps];
    setButtonTitle(_scope,scopeTitle);
    _scope.accessibilityValue = scopeTitle;
    NSMutableArray *streamItems = [NSMutableArray array];
    for (NSString *source in @[@"primary",@"app",@"screen",@"compositor"]) {
        if (![source isEqual:@"primary"] && ![sources containsObject:source] && ![source isEqual:selection[@"source"]]) continue;
        NSString *title = [source isEqual:@"primary"] ? @"录制主来源" : EPSource(@{@"fps_source":source});
        NSMutableDictionary *option = selection.mutableCopy;
        option[@"source"] = source;
        [streamItems addObject:[self choice:title selection:option]];
        if ([source isEqual:selection[@"source"]]) {
            setButtonTitle(_source,title);
            _source.accessibilityValue = title;
        }
    }
    _source.menu = [UIMenu menuWithTitle:@"帧来源" children:streamItems];
    NSMutableArray *rates = [NSMutableArray arrayWithObject:[self choice:@"仅物理刷新" selection:[self selectionWithRate:0]]];
    for (NSNumber *rate in @[@30,@60,@90,@120]) {
        NSString *title = [NSString stringWithFormat:@"%@ FPS",rate];
        [rates addObject:[self choice:title selection:[self selectionWithRate:rate.integerValue]]];
    }
    __weak EPReplay *weak = self;
    [rates addObject:[UIAction actionWithTitle:@"自定义" image:nil identifier:nil handler:^(UIAction *action) {
        (void)action;
        [weak customRate];
    }]];
    _targetRate.menu = [UIMenu menuWithTitle:@"用户指定目标" children:rates];
    NSNumber *rate = selection[@"target_fps"];
    setButtonTitle(_targetRate,rate ? [NSString stringWithFormat:@"目标 %@ FPS",rate] : @"设置目标帧率");
    _targetRate.accessibilityValue = rate ? [NSString stringWithFormat:@"用户指定 %@ FPS",rate] : @"仅物理刷新";
    if (!rate && _eventMode.selectedSegmentIndex == 1) _eventMode.selectedSegmentIndex = 0;
    [_eventMode setEnabled:rate != nil forSegmentAtIndex:1];
}
- (void)refresh {
    [self refreshMenus];
    NSDictionary *s = _recording.summary;
    NSString *start = recordingTime(_recording.header[@"session"][@"started_utc"]);
    NSString *end = _recording.footer ? [@"    结束 " stringByAppendingString:recordingTime(_recording.footer[@"ended_utc"])] : @"";
    NSMutableString *summary = [NSMutableString stringWithFormat:@"开始 %@%@    时长 %@    %@\n选中 %@ / %@ 个样本    %@ 个分段    录制丢失 %@    按刷新率计慢帧 %@",
        start,end,EPDuration([s[@"duration_us"] doubleValue]/1e6),
        _recording.footer ? @"SHA-256 校验通过" : @"录制中断 · 仅显示完整行",
        s[@"selected_samples"],s[@"samples"],s[@"segments"],s[@"lost"],EPMetricInt(s,@"slow",@"")];
    for (NSString *key in [[s[@"frames"] allKeys] sortedArrayUsingSelector:@selector(compare:)]) {
        NSDictionary *f = s[@"frames"][key], *target = f[@"target"];
        [summary appendFormat:@"\n%@    %@    %@ 个间隔    慢帧 %@    错过刷新 %@    恢复 %@",
            EPSource(@{@"fps_source":key}),EPReading(f,@"fps",@" FPS"),f[@"intervals"],
            EPMetricInt(f,@"slow_frames",@""),EPMetricInt(f,@"missed_refreshes",@""),f[@"recovery_intervals"]];
        if (target) [summary appendFormat:@"\n用户指定 %@ FPS    目标慢帧 %@    错过目标帧 %@",
                     target[@"fps"],target[@"slow_frames"],target[@"missed_frames"]];
    }
    if (![s[@"frames"] count]) [summary appendString:@"\n当前选择没有有效帧间隔"];
    if ([s[@"gaps"] unsignedIntegerValue]) [summary appendFormat:@"\n采样中断 %@ 次",s[@"gaps"]];
    if ([s[@"end_reason"] length]) [summary appendFormat:@"\n服务结束原因    %@",s[@"end_reason"]];
    _summary.text = summary;
    _range.text = _recording.pages ? [NSString stringWithFormat:@"%lu / %lu",(unsigned long)_recording.page+1,(unsigned long)_recording.pages] : @"无样本";
    _back.enabled = _recording.page > 0;
    _next.enabled = _recording.page+1 < _recording.pages;
    self.chart.points = _recording.points;
    [self eventModeChanged];
    if (_recording.points.count) [self inspect:0];
    else {
        _requested++;
        self.chart.cursor = -1;
        _readout.text = @"请更换应用、进程或帧来源";
        _detail.text = @"当前选择没有可用样本";
    }
}
- (NSArray *)visibleEvents {
    if (_eventMode.selectedSegmentIndex == 1) return _recording.targetEvents;
    if (_eventMode.selectedSegmentIndex == 2) return _recording.recoveries;
    return _recording.events;
}
- (void)eventModeChanged {
    if (_eventMode.selectedSegmentIndex == UISegmentedControlNoSegment) _eventMode.selectedSegmentIndex = 0;
    self.chart.eventKey = @[@"slow",@"target_slow",@"recoveries"][_eventMode.selectedSegmentIndex];
    if (_eventMode.selectedSegmentIndex == 1) {
        NSNumber *rate = _recording.selection[@"target_fps"];
        _rule.text = [NSString stringWithFormat:@"用户指定 %@ FPS。间隔超过 %.3f ms（1.5 倍目标周期）计为目标慢帧。",
                      rate,1500./rate.doubleValue];
    } else if (_eventMode.selectedSegmentIndex == 2) {
        _rule.text = @"跨过完整无刷新采样区间的间隔保留全部时长。主动等待、加载和阻塞都可能产生此类间隔。";
    } else _rule.text = EPRule;
    [self.chart setNeedsDisplay];
    [self showEventPage:0];
}
- (NSUInteger)eventPageCount {
    return (self.visibleEvents.count + eventsPerPage - 1) / eventsPerPage;
}
- (void)showEventPage:(NSUInteger)page {
    NSUInteger count = self.visibleEvents.count;
    NSUInteger pages = self.eventPageCount;
    if (page && page >= pages) return;
    NSUInteger first = page * eventsPerPage;
    _eventRange = NSMakeRange(first,MIN(eventsPerPage,count-first));
    _table.hidden = count == 0;
    _previousEvents.enabled = page > 0;
    _nextEvents.enabled = page+1 < pages;
    NSString *kind = @[@"慢帧",@"目标慢帧",@"恢复间隔"][_eventMode.selectedSegmentIndex];
    _slow.text = count ? [NSString stringWithFormat:@"本段%@ %lu–%lu / %lu    时间从录制开始计算",kind,
                          (unsigned long)first+1,(unsigned long)NSMaxRange(_eventRange),(unsigned long)count] :
                          [NSString stringWithFormat:@"本段没有可定位的%@",kind];
    if (pages > 1) {
        if (!_eventPager.superview) [_eventBody insertArrangedSubview:_eventPager atIndex:2];
        _previousEvents.accessibilityLabel = [kind stringByAppendingString:@"上一页"];
        _nextEvents.accessibilityLabel = [kind stringByAppendingString:@"下一页"];
        _eventPageButton.accessibilityLabel = [NSString stringWithFormat:@"跳转到%@页码",kind];
        setButtonTitle(_eventPageButton,[NSString stringWithFormat:@"%lu / %lu",(unsigned long)page+1,(unsigned long)pages]);
        _eventPageButton.accessibilityValue = [NSString stringWithFormat:@"第 %lu 页，共 %lu 页",
                                               (unsigned long)page+1,(unsigned long)pages];
    } else [_eventPager removeFromSuperview];
    [_table reloadData];
    if (count) [_table setContentOffset:CGPointZero animated:NO];
}
- (void)changeEvents:(UIButton *)sender {
    if (!sender.enabled) return;
    NSUInteger page = _eventRange.location / eventsPerPage;
    [self showEventPage:sender == _nextEvents ? page+1 : page-1];
    UIAccessibilityPostNotification(UIAccessibilityPageScrolledNotification,_eventPageButton.accessibilityValue);
}
- (void)jumpToEvents {
    NSUInteger pages = self.eventPageCount;
    NSString *range = [NSString stringWithFormat:@"输入 1 至 %lu 之间的页码",(unsigned long)pages];
    UIAlertController *picker = [UIAlertController alertControllerWithTitle:_eventPageButton.accessibilityLabel message:range
                                                            preferredStyle:UIAlertControllerStyleAlert];
    [picker addTextFieldWithConfigurationHandler:^(UITextField *field) {
        field.keyboardType = UIKeyboardTypeNumberPad;
        field.accessibilityLabel = @"页码";
        field.placeholder = self->_eventPageButton.accessibilityValue;
    }];
    __block NSUInteger selectedPage = 0;
    UIAlertAction *jump = [UIAlertAction actionWithTitle:@"跳转" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        (void)action;
        [self showEventPage:selectedPage-1];
        UIAccessibilityPostNotification(UIAccessibilityLayoutChangedNotification,self->_eventPageButton);
    }];
    jump.enabled = NO;
    [picker.textFields.firstObject addAction:[UIAction actionWithHandler:^(UIAction *action) {
        UITextField *field = action.sender;
        NSString *text = field.text;
        NSInteger page = text.integerValue;
        jump.enabled = page > 0 && (NSUInteger)page <= pages &&
            [text rangeOfCharacterFromSet:NSCharacterSet.decimalDigitCharacterSet.invertedSet].location == NSNotFound;
        if (jump.enabled) selectedPage = (NSUInteger)page;
    }] forControlEvents:UIControlEventEditingChanged];
    [picker addAction:[UIAlertAction actionWithTitle:@"取消" style:UIAlertActionStyleCancel handler:nil]];
    [picker addAction:jump];
    [self presentViewController:picker animated:YES completion:nil];
}
- (void)change:(UIButton *)sender {
    NSUInteger page = sender == _next ? _recording.page+1 : _recording.page-1;
    [self loadSelection:_recording.selection page:page];
}
- (void)loadSelection:(NSDictionary *)selection page:(NSUInteger)page {
    BOOL changed = ![selection isEqual:_recording.selection];
    if (_loading || (!changed && page == _recording.page)) return;
    EPRecording *before = _recording;
    _loading = YES;
    _back.enabled = _next.enabled = _eventPageButton.enabled = _report.enabled = NO;
    _scope.enabled = _source.enabled = _targetRate.enabled = NO;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        EPRecording *r = changed ? [[EPRecording alloc] initWithURL:before.url selection:selection] : [before readPage:page];
        dispatch_async(dispatch_get_main_queue(),^{
            self->_loading = NO;
            self->_scope.enabled = self->_source.enabled = self->_targetRate.enabled = YES;
            self->_eventPageButton.enabled = self->_report.enabled = YES;
            if (r.failure) {
                self->_back.enabled = before.page > 0;
                self->_next.enabled = before.page+1 < before.pages;
                alert(self,r.failure);
                return;
            }
            if (selection[@"target_fps"] && ![selection[@"target_fps"] isEqual:before.selection[@"target_fps"]]) {
                [self->_eventMode setEnabled:YES forSegmentAtIndex:1];
                self->_eventMode.selectedSegmentIndex = 1;
            }
            self.recording = r;
            [self refresh];
            UIAccessibilityPostNotification(UIAccessibilityLayoutChangedNotification,self->_summary);
        });
    });
}
- (void)metricChanged {
    if (self.chart.cursor >= 0) [self inspect:self.chart.cursor];
}
- (void)inspect:(NSUInteger)i {
    NSDictionary *p = _recording.points[i];
    self.chart.cursor = i;
    NSString *value = EPReading(p,self.chart.metric,[@" " stringByAppendingString:self.chart.unit]);
    _readout.text = [NSString stringWithFormat:@"%@    %@\n%@    %@    分段 %@%@",
                     when(p),value,p[@"target"],p[@"source"],p[@"segment"],[p[@"recoveries"] count] ? @"    恢复刷新" : @""];
    NSUInteger ticket = ++_requested;
    EPRecording *r = _recording;
    _detail.text = @"正在读取样本";
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,40*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
        if (ticket != self->_requested) return;
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
            NSDictionary *sample = [r sampleAt:p];
            NSMutableString *text = [NSMutableString stringWithFormat:@"序号 %@    %@\n%@",p[@"seq"],when(p),EPDetails(sample,p)];
            NSArray *pairs = EPFramePairs(sample,p[@"source_id"]);
            if (pairs.count) {
                NSArray *resumed = [p[@"recoveries"] valueForKey:@"end_us"];
                [text appendFormat:@"\n%@时间  /  间隔（µs）\n",p[@"source"]];
                for (NSArray *f in pairs) {
                    NSString *mark = [resumed containsObject:f[0]] ? @"    恢复刷新" : @"";
                    if (!EPValidInterval(f,[p[@"boundary"] unsignedLongLongValue],[sample[@"t_us"] unsignedLongLongValue]))
                        mark = @"    分段外";
                    [text appendFormat:@"%@  /  %@%@\n",f[0],f[1],mark];
                }
            }
            dispatch_async(dispatch_get_main_queue(),^{
                if (ticket != self->_requested) return;
                self->_detail.text = text;
                self->_detail.textColor = EPTheme.text;
            });
        });
    });
}
- (NSString *)frameText:(NSDictionary *)f {
    NSMutableString *text = [NSMutableString stringWithFormat:@"%@    %.3f ms",when(f),[f[@"dt"] doubleValue]/1000];
    if (f[@"recovery"]) [text appendString:@"    恢复刷新"];
    if (f[@"missed"]) [text appendFormat:@"    错过刷新 %@",f[@"missed"]];
    if (f[@"target_missed"]) [text appendFormat:@"    错过目标帧 %@",f[@"target_missed"]];
    return text;
}
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    (void)table; (void)section;
    return _eventRange.length;
}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    UITableViewCell *cell = [table dequeueReusableCellWithIdentifier:@"event" forIndexPath:path];
    NSUInteger index = _eventRange.location + path.row;
    NSDictionary *event = self.visibleEvents[index], *p = event[@"point"], *f = event[@"frame"];
    UIListContentConfiguration *c = [UIListContentConfiguration subtitleCellConfiguration];
    c.text = f ? [self frameText:f] :
                 [NSString stringWithFormat:@"%@    服务报告 %@ 个慢帧",when(p),p[@"reported"]];
    c.textProperties.color = EPTheme.orange;
    c.textProperties.numberOfLines = 0;
    c.secondaryText = [NSString stringWithFormat:@"%@    PID %@    %@    %@",p[@"target"],p[@"pid"] ?: @"不可用",
                       p[@"source"],EPMetric(p,@"hz",0,@" Hz")];
    c.secondaryTextProperties.color = EPTheme.subtext;
    cell.contentConfiguration = c;
    cell.backgroundColor = UIColor.clearColor;
    cell.isAccessibilityElement = YES;
    cell.contentView.accessibilityElementsHidden = YES;
    cell.accessibilityTraits |= UIAccessibilityTraitButton;
    cell.accessibilityLabel = [NSString stringWithFormat:@"%@ %lu，%@，%@",[_eventMode titleForSegmentAtIndex:_eventMode.selectedSegmentIndex],
                               (unsigned long)index+1,c.text,c.secondaryText];
    cell.accessibilityHint = [NSString stringWithFormat:@"定位到样本 %@",p[@"seq"]];
    return cell;
}
- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)path {
    [table deselectRowAtIndexPath:path animated:YES];
    NSDictionary *event = self.visibleEvents[_eventRange.location + path.row], *f = event[@"frame"];
    [self inspect:[event[@"point"][@"index"] unsignedIntegerValue]];
    if (f) _readout.text = [NSString stringWithFormat:@"%@\n%@",_readout.text,[self frameText:f]];
    [self.view layoutIfNeeded];
    [self.scroll scrollRectToVisible:[self.chart convertRect:self.chart.bounds toView:self.scroll] animated:YES];
    UIAccessibilityPostNotification(UIAccessibilityLayoutChangedNotification,_readout);
}
- (void)exportReport {
    NSDictionary *report = @{@"format":@"elish.performance.report",@"format_version":@1,
        @"header":_recording.header,@"footer":_recording.footer ?: NSNull.null,@"summary":_recording.summary};
    NSError *error = nil;
    NSData *json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted|NSJSONWritingSortedKeys error:&error];
    if (!json) { alert(self,error.localizedDescription); return; }
    NSFileManager *files = NSFileManager.defaultManager;
    NSURL *cache = [files URLForDirectory:NSCachesDirectory inDomain:NSUserDomainMask appropriateForURL:nil create:YES error:&error];
    if (!cache) { alert(self,error.localizedDescription); return; }
    NSString *name = [_recording.url.URLByDeletingPathExtension.lastPathComponent stringByAppendingString:@"-report.json"];
    NSURL *url = [cache URLByAppendingPathComponent:name];
    if (![json writeToURL:url options:NSDataWritingAtomic error:&error]) { alert(self,error.localizedDescription); return; }
    [self exportURL:url];
}
- (void)share:(UIBarButtonItem *)sender {
    UIActivityViewController *a = [[UIActivityViewController alloc] initWithActivityItems:@[_recording.url] applicationActivities:nil];
    a.popoverPresentationController.barButtonItem = sender;
    [self presentViewController:a animated:YES completion:nil];
}
- (void)exportFile {
    [self exportURL:_recording.url];
}
- (void)exportURL:(NSURL *)url {
    [self presentViewController:[[UIDocumentPickerViewController alloc] initForExportingURLs:@[url] asCopy:YES]
                       animated:YES completion:nil];
}
@end

@interface EPLibrary : UITableViewController <UIDocumentPickerDelegate>
@property(nonatomic,copy) NSString *active;
- (void)open:(NSURL *)url importing:(BOOL)importing;
@end
@implementation EPLibrary {
    NSArray<NSURL *> *_files;
    NSArray<NSDictionary *> *_remote;
    NSUInteger _generation;
    BOOL _busy;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"录制记录";
    self.tableView.backgroundColor = EPTheme.background;
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"从文件导入" style:UIBarButtonItemStylePlain
                                                                            target:self action:@selector(pick)];
    [self.tableView registerClass:UITableViewCell.class forCellReuseIdentifier:@"file"];
}
- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    [self reload];
}
- (void)reload {
    NSFileManager *fm = NSFileManager.defaultManager;
    NSError *error = nil;
    if (![fm createDirectoryAtURL:EPDirectory() withIntermediateDirectories:YES attributes:nil error:&error]) {
        alert(self,error.localizedDescription); return;
    }
    NSArray *items = [fm contentsOfDirectoryAtURL:EPDirectory() includingPropertiesForKeys:@[NSURLFileSizeKey,
        NSURLContentModificationDateKey,NSURLIsRegularFileKey,NSURLIsSymbolicLinkKey] options:NSDirectoryEnumerationSkipsHiddenFiles error:&error];
    if (!items) { alert(self,error.localizedDescription); return; }
    NSMutableArray *urls = [NSMutableArray array];
    for (NSURL *url in items) {
        NSNumber *regular = nil, *link = nil;
        [url getResourceValue:&regular forKey:NSURLIsRegularFileKey error:NULL];
        [url getResourceValue:&link forKey:NSURLIsSymbolicLinkKey error:NULL];
        if (regular.boolValue && !link.boolValue && [url.pathExtension.lowercaseString isEqual:EPRecordFileExtension] &&
            ![url.lastPathComponent isEqual:self.active]) [urls addObject:url];
    }
    _files = [urls sortedArrayUsingComparator:^NSComparisonResult(NSURL *a,NSURL *b) {
        NSDate *x = nil,*y = nil;
        [a getResourceValue:&x forKey:NSURLContentModificationDateKey error:NULL];
        [b getResourceValue:&y forKey:NSURLContentModificationDateKey error:NULL];
        return x && y ? [y compare:x] : [b.lastPathComponent compare:a.lastPathComponent];
    }];
    [self.tableView reloadData];
    UILabel *empty = label(@"还没有已结束的记录\n停止录制后可在这里回看，或从“文件”导入。",16,EPTheme.subtext);
    empty.textAlignment = NSTextAlignmentCenter;
    self.tableView.backgroundView = _files.count || _remote.count ? nil : empty;
    NSUInteger generation = ++_generation;
    NSSet *names = [NSSet setWithArray:[_files valueForKey:@"lastPathComponent"]];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        NSError *failure = nil;
        NSArray *catalog = [EPClient catalog:&failure];
        NSMutableArray *missing = [NSMutableArray array];
        for (NSDictionary *item in catalog) {
            NSString *suffix = [NSString stringWithFormat:@"-%@.elishperf",item[@"id"]];
            BOOL found = NO;
            for (NSString *name in names) {
                if ([name hasSuffix:suffix] && [name hasPrefix:@"Performance-"]) { found = YES; break; }
            }
            if (!found) [missing addObject:item];
        }
        dispatch_async(dispatch_get_main_queue(),^{
            if (generation != self->_generation) return;
            self->_remote = missing;
            self.tableView.backgroundView = self->_files.count || missing.count ? nil : empty;
            if (failure) empty.text = failure.localizedDescription;
            self.navigationItem.prompt = failure ? @"服务目录暂时不可用，仍可打开已取回的记录" : nil;
            [self.tableView reloadData];
        });
    });
}
- (NSInteger)numberOfSectionsInTableView:(UITableView *)table {
    (void)table;
    return 2;
}
- (NSString *)tableView:(UITableView *)table titleForHeaderInSection:(NSInteger)section {
    (void)table;
    if (section == 0) return _remote.count ? @"本机服务   /   点击取回并校验" : nil;
    return _files.count ? @"已取回及导入的记录" : nil;
}
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    (void)table; return section == 0 ? _remote.count : _files.count;
}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    UITableViewCell *cell = [table dequeueReusableCellWithIdentifier:@"file" forIndexPath:path];
    UIListContentConfiguration *c = [UIListContentConfiguration subtitleCellConfiguration];
    BOOL remote = path.section == 0;
    NSString *source, *identifier;
    NSNumber *bytes = nil;
    if (remote) {
        NSDictionary *item = _remote[path.row];
        source = @"本机服务";
        identifier = item[@"id"];
        bytes = item[@"size"];
        c.image = [UIImage systemImageNamed:@"internaldrive"];
        NSDate *date = [NSDate dateWithTimeIntervalSince1970:[item[@"date"] doubleValue]];
        c.text = [@"更新于 " stringByAppendingString:localDate(date)];
    } else {
        NSURL *url = _files[path.row];
        NSString *name = url.URLByDeletingPathExtension.lastPathComponent;
        NSString *suffix = name.length > 37 ? [name substringFromIndex:name.length-36] : nil;
        BOOL generated = ([name hasPrefix:@"Performance-"] || [name hasPrefix:@"导入-"]) &&
            suffix && [name characterAtIndex:name.length-37] == '-' && [[NSUUID alloc] initWithUUIDString:suffix];
        identifier = generated ? suffix : name;
        BOOL retrieved = generated && [name hasPrefix:@"Performance-"];
        source = retrieved ? @"已取回的录制" : @"本地录制";
        c.image = [UIImage systemImageNamed:@"waveform.path.ecg.rectangle"];
        [url getResourceValue:&bytes forKey:NSURLFileSizeKey error:NULL];
        NSDate *start = retrieved ? downloadedRecordingStart([name substringToIndex:name.length-37]) : nil;
        if (start) {
            c.text = [@"开始于 " stringByAppendingString:localDate(start)];
        } else {
            NSDate *modified = nil;
            [url getResourceValue:&modified forKey:NSURLContentModificationDateKey error:NULL];
            c.text = [@"文件更新于 " stringByAppendingString:localDate(modified)];
        }
    }
    NSString *size = bytes ? EPBytes(bytes.unsignedLongLongValue) : @"大小不可用";
    NSString *caption = [[NSUUID alloc] initWithUUIDString:identifier] ? [identifier substringToIndex:8] : identifier;
    c.secondaryText = [NSString stringWithFormat:@"%@    %@",size,caption];
    c.secondaryTextProperties.color = EPTheme.subtext;
    cell.contentConfiguration = c;
    cell.backgroundColor = EPTheme.card;
    cell.accessoryType = UITableViewCellAccessoryDisclosureIndicator;
    cell.isAccessibilityElement = YES;
    cell.contentView.accessibilityElementsHidden = YES;
    cell.accessibilityTraits |= UIAccessibilityTraitButton;
    cell.accessibilityIdentifier = [NSString stringWithFormat:@"recording.%@.%@",remote ? @"service" : @"local",identifier];
    cell.accessibilityLabel = [NSString stringWithFormat:@"%@，%@，%@",source,c.text,size];
    cell.accessibilityValue = identifier;
    cell.accessibilityHint = remote ? @"取回并校验后打开回看" : @"打开录制回看";
    return cell;
}
- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)path {
    [table deselectRowAtIndexPath:path animated:YES];
    if (_busy) return;
    if (path.section == 0) {
        NSDictionary *item = _remote[path.row];
        _busy = YES;
        self.title = @"正在取回并校验";
        self.navigationItem.rightBarButtonItem.enabled = NO;
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
            NSError *error = nil;
            NSURL *url = [EPClient retrieve:item error:&error];
            dispatch_async(dispatch_get_main_queue(),^{
                self->_busy = NO;
                self.title = @"录制记录";
                self.navigationItem.rightBarButtonItem.enabled = YES;
                if (self.navigationController.topViewController != self) return;
                if (!url) { alert(self,error.localizedDescription); return; }
                [self open:url importing:NO];
            });
        });
        return;
    }
    [self open:_files[path.row] importing:NO];
}
- (void)pick {
    UTType *type = [UTType typeWithIdentifier:@"local.elish.performance.recording"];
    UIDocumentPickerViewController *picker = [[UIDocumentPickerViewController alloc] initForOpeningContentTypes:@[type] asCopy:NO];
    picker.delegate = self;
    [self presentViewController:picker animated:YES completion:nil];
}
- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {
    (void)controller;
    if (urls.count) [self open:urls.firstObject importing:YES];
}
- (void)open:(NSURL *)url importing:(BOOL)importing {
    if (_busy) return;
    if (!url.isFileURL || ![url.pathExtension.lowercaseString isEqual:EPRecordFileExtension] ||
        [url.lastPathComponent isEqual:self.active]) { alert(self,@"请选择已结束的 .elishperf 文件"); return; }
    _busy = YES;
    self.title = @"正在校验记录";
    self.navigationItem.rightBarButtonItem.enabled = NO;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        BOOL scoped = importing && [url startAccessingSecurityScopedResource];
        __block EPRecording *result = nil;
        __block NSString *failure = nil;
        NSError *coordError = nil;
        NSFileCoordinator *coordinator = [[NSFileCoordinator alloc] initWithFilePresenter:nil];
        [coordinator coordinateReadingItemAtURL:url options:0 error:&coordError byAccessor:^(NSURL *source) {
            NSError *error = nil;
            NSNumber *regular = nil, *link = nil;
            if (![source getResourceValue:&regular forKey:NSURLIsRegularFileKey error:&error] ||
                ![source getResourceValue:&link forKey:NSURLIsSymbolicLinkKey error:&error] || link.boolValue || !regular.boolValue) {
                failure = error.localizedDescription ?: @"请选择普通记录文件"; return;
            }
            result = [[EPRecording alloc] initWithURL:source];
            if (result.failure || !importing) return;
            NSString *name = [NSString stringWithFormat:@"导入-%@.elishperf",NSUUID.UUID.UUIDString];
            NSURL *dest = [EPDirectory() URLByAppendingPathComponent:name];
            NSFileManager *fm = NSFileManager.defaultManager;
            if (![fm createDirectoryAtURL:EPDirectory() withIntermediateDirectories:YES attributes:nil error:&error] ||
                ![fm copyItemAtURL:source toURL:dest error:&error]) { failure = error.localizedDescription; return; }
            result = [[EPRecording alloc] initWithURL:dest];
        }];
        if (scoped) [url stopAccessingSecurityScopedResource];
        dispatch_async(dispatch_get_main_queue(),^{
            self->_busy = NO;
            self.title = @"录制记录";
            self.navigationItem.rightBarButtonItem.enabled = YES;
            if (self.navigationController.topViewController != self) return;
            NSString *message = coordError.localizedDescription ?: failure ?: result.failure;
            if (message || !result) { alert(self,message ?: @"无法读取记录"); return; }
            EPReplay *replay = [EPReplay new];
            replay.recording = result;
            [self.navigationController pushViewController:replay animated:YES];
        });
    });
}
@end

@interface EPDashboard : EPPage <UITableViewDelegate>
@property(nonatomic,strong) EPClient *client;
@property(nonatomic) BOOL foreground;
- (void)openURL:(NSURL *)url;
@end

@implementation EPDashboard {
    UILabel *_target,*_status,*_progress,*_caption,*_battery,*_system,*_touch;
    EPStatTile *_fps,*_slow,*_cycles,*_intervalTile;
    EPOverview *_overview;
    EPSectionPicker *_picker;
    EPGlass *_dock;
    UIStackView *_summary,*_overviewPage,*_trends,*_footer,*_titleRow,*_graphs;
    EPThreadList *_threadPage;
    EPLineChart *_cpuChart,*_gpuChart;
    CAGradientLayer *_sky;
    UIButton *_record,*_floating;
    NSDictionary *_state,*_deferred;
    BOOL _pending, _desired, _scrolling;
    NSInteger _interval;
    uint64_t _lastDetail;
    __weak EPLibrary *_library;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"帧率监测";
    self.scroll.delegate = self;
    self.scroll.delaysContentTouches = NO;
    self.scroll.contentInset = UIEdgeInsetsMake(0,0,84,0);
    self.scroll.verticalScrollIndicatorInsets = self.scroll.contentInset;
    self.scroll.alwaysBounceVertical = NO;
    _sky = [CAGradientLayer layer];
    _sky.colors = @[(id)[UIColor colorWithRed:.09 green:.19 blue:.31 alpha:1].CGColor,
                    (id)[UIColor colorWithRed:.07 green:.10 blue:.19 alpha:1].CGColor,
                    (id)EPTheme.background.CGColor];
    _sky.startPoint = CGPointMake(.15,0);
    _sky.endPoint = CGPointMake(.48,1);
    [self.view.layer insertSublayer:_sky atIndex:0];
    UINavigationBarAppearance *navigation = [UINavigationBarAppearance new];
    [navigation configureWithTransparentBackground];
    self.navigationItem.standardAppearance = self.navigationItem.scrollEdgeAppearance = navigation;
    _picker = [[EPSectionPicker alloc] initWithFrame:CGRectMake(0,0,326,44)];
    self.navigationItem.titleView = _picker;
    __weak EPDashboard *weak = self;
    _picker.changed = ^(NSInteger index) { [weak showPage:index]; };
    UIBarButtonItem *settings = [[UIBarButtonItem alloc] initWithImage:[UIImage systemImageNamed:@"slider.horizontal.3"] menu:nil];
    settings.accessibilityLabel = @"监测设置";
    self.navigationItem.leftBarButtonItem = settings;
    UIBarButtonItem *history = [[UIBarButtonItem alloc] initWithImage:[UIImage systemImageNamed:@"clock.arrow.circlepath"]
                                                              style:UIBarButtonItemStylePlain target:self action:@selector(history)];
    history.accessibilityLabel = @"录制记录";
    self.navigationItem.rightBarButtonItem = history;
    _client = [EPClient new];
    _target = label(@"性能概览",30,EPTheme.text);
    _status = label(@"正在连接本机服务",15,EPTheme.subtext);
    _status.textAlignment = NSTextAlignmentRight;
    _caption = label(@"",15,EPTheme.subtext);
    _progress = label(@"",14,EPTheme.text);
    _battery = label(@"等待电池读数",15,EPTheme.text);
    _system = label(@"",15,EPTheme.text);
    _touch = label(@"",15,EPTheme.subtext);
    for (UILabel *item in @[_target,_status,_battery,_system,_progress]) {
        item.numberOfLines = 1;
        item.adjustsFontSizeToFitWidth = YES;
        item.minimumScaleFactor = .68;
    }
    _progress.numberOfLines = 2;
    _titleRow = group(@[_target,_status],YES);
    _titleRow.alignment = UIStackViewAlignmentCenter;
    [_titleRow.heightAnchor constraintEqualToConstant:44].active = YES;
    [self.body addArrangedSubview:_titleRow];
    _record = button(@"开始录制",@"record.circle",self,@selector(toggleRecord),YES);
    _floating = button(@"开启悬浮窗",@"pip.enter",self,@selector(toggleHUD),NO);
    _record.enabled = _floating.enabled = NO;
    for (UIButton *control in @[_record,_floating]) {
        UIButtonConfiguration *config = control.configuration;
        config.cornerStyle = UIButtonConfigurationCornerStyleCapsule;
        config.titleLineBreakMode = NSLineBreakByTruncatingTail;
        control.configuration = config;
    }
    _dock = [EPGlass new];
    _dock.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:_dock];
    UIStackView *commands = group(@[_progress,_floating,_record],YES);
    commands.translatesAutoresizingMaskIntoConstraints = NO;
    commands.alignment = UIStackViewAlignmentCenter;
    [_dock addSubview:commands];
    NSLayoutConstraint *width = [_dock.widthAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.widthAnchor constant:-36];
    width.priority = UILayoutPriorityDefaultHigh;
    [NSLayoutConstraint activateConstraints:@[
        [_dock.bottomAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.bottomAnchor constant:-12],
        [_dock.centerXAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.centerXAnchor],
        [_dock.widthAnchor constraintLessThanOrEqualToConstant:730],width,
        [_dock.heightAnchor constraintEqualToConstant:66],
        [commands.leadingAnchor constraintEqualToAnchor:_dock.leadingAnchor constant:22],
        [commands.trailingAnchor constraintEqualToAnchor:_dock.trailingAnchor constant:-10],
        [commands.centerYAnchor constraintEqualToAnchor:_dock.centerYAnchor],
    ]];
    _fps = [[EPStatTile alloc] initWithCaption:@"帧率  ·  FPS"];
    _slow = [[EPStatTile alloc] initWithCaption:@"区间慢帧"];
    _cycles = [[EPStatTile alloc] initWithCaption:@"进程 CPU 周期"];
    _intervalTile = [[EPStatTile alloc] initWithCaption:@"最长帧间隔"];
    _summary = group(@[group(@[_fps,_slow],YES),group(@[_intervalTile,_cycles],YES)],YES);
    [self.body addArrangedSubview:_summary];
    _overview = [EPOverview new];
    _overview.showMetric = ^(NSString *key) { [weak selectMetric:key]; };
    _overview.showThreads = ^{ [weak showPage:2]; };
    _footer = group(@[card(@"电池   ·   净功率",@[_battery]),card(@"设备",@[_system])],YES);
    _overviewPage = group(@[_overview,_footer],NO);
    [_overviewPage setCustomSpacing:14 afterView:_overview];
    _cpuChart = [EPLineChart new];
    _cpuChart.metric = @"cpu_pct";
    _gpuChart = [EPLineChart new];
    _gpuChart.metric = @"gpu_pct";
    _gpuChart.tint = EPTheme.good;
    for (EPLineChart *chart in @[_cpuChart,_gpuChart]) {
        chart.unit = @"%";
        [chart.heightAnchor constraintEqualToConstant:183].active = YES;
    }
    _graphs = group(@[card(@"CPU 负载",@[_cpuChart]),card(@"GPU 负载",@[_gpuChart])],YES);
    _trends = group(@[card(@"最近一分钟",@[self.metric,self.chart,_caption]),_graphs,
                      card(@"触摸与帧间隔",@[_touch,label(EPRule,14,EPTheme.subtext)])],NO);
    _threadPage = [[EPThreadList alloc] initWithFrame:self.view.bounds style:UITableViewStyleInsetGrouped];
    _threadPage.delegate = self;
    _threadPage.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    _threadPage.hidden = YES;
    [self.view insertSubview:_threadPage belowSubview:_dock];
    [self.body addArrangedSubview:_overviewPage];
    for (NSNumber *direction in @[@(UISwipeGestureRecognizerDirectionLeft),@(UISwipeGestureRecognizerDirectionRight)]) {
        UISwipeGestureRecognizer *swipe = [[UISwipeGestureRecognizer alloc] initWithTarget:self action:@selector(pageSwipe:)];
        swipe.direction = direction.unsignedIntegerValue;
        [self.scroll addGestureRecognizer:swipe];
        UISwipeGestureRecognizer *listSwipe = [[UISwipeGestureRecognizer alloc] initWithTarget:self action:@selector(pageSwipe:)];
        listSwipe.direction = direction.unsignedIntegerValue;
        [_threadPage addGestureRecognizer:listSwipe];
    }
    NSInteger selection = [NSUserDefaults.standardUserDefaults objectForKey:@"poll"] ?
        [NSUserDefaults.standardUserDefaults integerForKey:@"poll"] : 1;
    _interval = MIN(3,MAX(0,selection));
    [self interval];
    _client.update = ^(NSDictionary *state){ [weak refresh:state]; };
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    CGFloat width = self.view.bounds.size.width;
    _sky.frame = CGRectMake(0,0,width,380);
    BOOL compact = width > 905 && self.view.bounds.size.height < 915;
    _titleRow.hidden = compact;
    if (compact) {
        _battery.textAlignment = NSTextAlignmentLeft;
        _system.textAlignment = NSTextAlignmentRight;
    } else {
        _battery.textAlignment = _system.textAlignment = NSTextAlignmentLeft;
    }
    BOOL narrow = width < 550;
    UILayoutConstraintAxis axis = narrow ? UILayoutConstraintAxisVertical : UILayoutConstraintAxisHorizontal;
    if (_summary.axis != axis) {
        _summary.axis = _footer.axis = _graphs.axis = axis;
        _progress.hidden = narrow;
    }
}
- (void)pageSwipe:(UISwipeGestureRecognizer *)gesture {
    NSInteger next = _picker.selected + (gesture.direction == UISwipeGestureRecognizerDirectionLeft ? 1 : -1);
    if (next >= 0 && next < 3) [self showPage:next];
}
- (void)selectMetric:(NSString *)key {
    NSArray *items = metrics();
    NSUInteger position = [items indexOfObjectPassingTest:^BOOL(NSArray *m, NSUInteger idx, BOOL *stop) {
        (void)idx; (void)stop;
        return [key isEqual:m[1]];
    }];
    if (position == NSNotFound) return;
    NSArray *options = self.metric.menu.children;
    for (UIAction *item in options) item.state = item == options[position] ? UIMenuElementStateOn : UIMenuElementStateOff;
    [self.metric sendAction:options[position]];
    setButtonTitle(self.metric,items[position][0]);
    [self showPage:1];
}
- (void)showPage:(NSInteger)index {
    NSInteger prior = _picker.selected;
    if (index==prior) return;
    NSArray *pages = @[_overviewPage,_trends,_threadPage];
    if (prior != 2) [pages[prior] removeFromSuperview];
    UIView *content = pages[index];
    self.scroll.hidden = index == 2;
    _threadPage.hidden = index != 2;
    if (index != 2) [self.body addArrangedSubview:content];
    _picker.selected = index;
    _target.text = @[@"性能概览",@"实时趋势",@"线程详情"][index];
    _lastDetail = 0;
    [self setScrolling:NO];
    [self refresh:_deferred ?: _state];
    [self.view layoutIfNeeded];
    UIScrollView *container = index == 2 ? _threadPage : self.scroll;
    [container setContentOffset:CGPointMake(0,-container.adjustedContentInset.top) animated:NO];
    if (!UIAccessibilityIsReduceMotionEnabled()) {
        content.transform = CGAffineTransformMakeTranslation(index > prior ? 20 : -20,0);
        [UIView animateWithDuration:.25 delay:0 usingSpringWithDamping:.9 initialSpringVelocity:.2
                            options:UIViewAnimationOptionAllowUserInteraction | UIViewAnimationOptionBeginFromCurrentState animations:^{
            content.transform = CGAffineTransformIdentity;
        } completion:nil];
    }
}
- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    [_client setEnabled:_foreground];
}
- (void)setScrolling:(BOOL)scrolling {
    _scrolling = scrolling;
    [_dock setScrolling:scrolling];
    [_picker setScrolling:scrolling];
}
- (void)scrollViewWillBeginDragging:(UIScrollView *)scrollView {
    (void)scrollView;
    [self setScrolling:YES];
}
- (void)scrollViewDidEndDragging:(UIScrollView *)scrollView willDecelerate:(BOOL)decelerate {
    if (!decelerate) [self scrollViewDidEndDecelerating:scrollView];
}
- (void)scrollViewDidEndDecelerating:(UIScrollView *)scrollView {
    (void)scrollView;
    [self setScrolling:NO];
    if (_deferred) [self refresh:_deferred];
}
- (void)viewDidDisappear:(BOOL)animated {
    [super viewDidDisappear:animated];
    [self setScrolling:NO];
    _deferred = nil;
    [_client setEnabled:NO];
}
- (void)setForeground:(BOOL)foreground {
    _foreground = foreground;
    [_client setEnabled:foreground && self.navigationController.topViewController == self];
}
- (void)interval {
    NSArray *intervals = @[@.25,@.5,@1,@2];
    [_client setInterval:[intervals[_interval] doubleValue]];
    NSMutableArray *options = [NSMutableArray array];
    __weak EPDashboard *weak = self;
    for (NSInteger i=0;i<4;i++) {
        NSString *title = [NSString stringWithFormat:@"%@ 秒",intervals[i]];
        UIAction *item = [UIAction actionWithTitle:title image:nil identifier:nil handler:^(UIAction *action) {
            (void)action;
            EPDashboard *owner = weak;
            if (!owner) return;
            owner->_interval = i;
            [NSUserDefaults.standardUserDefaults setInteger:i forKey:@"poll"];
            [owner interval];
        }];
        if (i==_interval) item.state = UIMenuElementStateOn;
        [options addObject:item];
    }
    UIAction *display = [UIAction actionWithTitle:@"显示诊断" image:[UIImage systemImageNamed:@"display"] identifier:nil handler:^(UIAction *action) {
        (void)action;
        [weak diagnostics];
    }];
    UIAction *details = [UIAction actionWithTitle:@"采样详情" image:[UIImage systemImageNamed:@"doc.text.magnifyingglass"] identifier:nil handler:^(UIAction *action) {
        (void)action;
        [weak sampleDetails];
    }];
    UIMenu *menu = [UIMenu menuWithTitle:@"界面刷新间隔" image:nil identifier:nil options:UIMenuOptionsDisplayInline children:options];
    self.navigationItem.leftBarButtonItem.menu = [UIMenu menuWithChildren:@[menu,details,display]];
}
- (void)sampleDetails {
    UIViewController *details = [UIViewController new];
    details.title = @"采样详情";
    UITextView *text = [UITextView new];
    text.backgroundColor = EPTheme.background;
    text.textColor = EPTheme.text;
    text.font = [EPTheme mono:16 weight:UIFontWeightRegular];
    text.editable = NO;
    text.textContainerInset = UIEdgeInsetsMake(20,20,20,20);
    text.text = EPLiveDetails(_state[@"sample"]);
    details.view = text;
    [self.navigationController pushViewController:details animated:YES];
}
- (void)diagnostics {
    [self.navigationController pushViewController:[EPDiagnostics new] animated:YES];
}
- (void)toggleHUD {
    _floating.enabled = NO;
    [_client setOverlayEnabled:![_state[@"hud"][@"enabled"] boolValue]];
}
- (void)toggleRecord {
    _pending = YES;
    _record.enabled = NO;
    _desired = ![_state[@"recording"] boolValue];
    [_client record:_desired];
}
- (void)history { [self openURL:nil]; }
- (void)openURL:(NSURL *)url {
    [self.navigationController popToRootViewControllerAnimated:NO];
    EPLibrary *vc = [[EPLibrary alloc] initWithStyle:UITableViewStyleInsetGrouped];
    _library = vc;
    vc.active = _state[@"file"];
    [self.navigationController pushViewController:vc animated:url == nil];
    if (url) [vc open:url importing:YES];
}
- (void)refresh:(NSDictionary *)state {
    if (!state) return;
    BOOL rec = [state[@"recording"] boolValue], online = [state[@"online"] boolValue];
    BOOL saved = [state[@"saved"] length] && ![state[@"saved"] isEqual:_state[@"saved"]];
    _library.active = state[@"file"];
    if (saved && _library.viewIfLoaded.window) [_library reload];
    if (!_foreground || self.navigationController.topViewController != self) return;
    BOOL recordChanged = ![state[@"recording"] isEqual:_state[@"recording"]];
    NSDictionary *hud = state[@"hud"];
    BOOL enabled = [hud[@"enabled"] boolValue];
    BOOL hudChanged = enabled != [_state[@"hud"][@"enabled"] boolValue];
    BOOL targetChanged = [state[@"sample"][@"pid"] intValue] != [_state[@"sample"][@"pid"] intValue];
    if (_scrolling && !recordChanged && !hudChanged && !_pending && ![state[@"error"] length] && ![state[@"hud_error"] length]) {
        _deferred = state;
        return;
    }
    _deferred = nil;
    _state = state;
    if (rec == _desired || [state[@"error"] length]) _pending = NO;
    _record.enabled = !_pending && (rec || online);
    _floating.enabled = (online || enabled) && hud[@"enabled"] != nil;
    if (hudChanged) {
        UIButtonConfiguration *config = _floating.configuration;
        config.title = enabled ? @"关闭悬浮窗" : @"开启悬浮窗";
        config.image = [UIImage systemImageNamed:enabled ? @"pip.exit" : @"pip.enter"];
        _floating.configuration = config;
    }
    NSString *hudError = [state[@"hud_error"] length] ? state[@"hud_error"] : hud[@"error"];
    _floating.accessibilityValue = hudError.length ? hudError : [hud[@"pending"] boolValue] ? @"等待显示" :
        [hud[@"hidden"] boolValue] ? @"暂时隐藏" : enabled ? @"已开启" : @"已关闭";
    if (recordChanged) {
        UIButtonConfiguration *config = _record.configuration;
        config.title = rec ? @"停止录制" : @"开始录制";
        config.image = [UIImage systemImageNamed:rec ? @"stop.circle" : @"record.circle"];
        config.baseBackgroundColor = rec ? [UIColor colorWithRed:.76 green:.17 blue:.23 alpha:1] : [UIColor colorWithRed:.06 green:.38 blue:.84 alpha:1];
        _record.configuration = config;
    }
    NSDictionary *s = state[@"sample"], *p = online ? [state[@"series"] lastObject] : nil;
    BOOL idle = online && [p[@"idle"] boolValue];
    NSString *process = [s[@"bundle"] isEqual:@"local.elish.Performance"] ? @"帧率监测" : EPForeground(s);
    _status.text = online ? [NSString stringWithFormat:@"%@    ·    %@",process,EPMetric(s,@"hz",0,@" Hz")] : state[@"message"];
    _status.textColor = online ? EPTheme.subtext : EPTheme.orange;
    _progress.textColor = [state[@"error"] length] || hudError.length ? EPTheme.bad : EPTheme.text;
    if ([state[@"error"] length]) _progress.text = state[@"error"];
    else if (hudError.length) _progress.text = hudError;
    else if (rec) _progress.text = [NSString stringWithFormat:@"录制中  %@   %@\n%@ 个样本   丢失 %@",
        EPDuration([state[@"elapsed"] doubleValue]),EPBytes([state[@"bytes"] unsignedLongLongValue]),state[@"count"],state[@"lost"]];
    else if (enabled && ([hud[@"pending"] boolValue] || [hud[@"hidden"] boolValue])) _progress.text = _floating.accessibilityValue;
    else _progress.text = [state[@"saved"] length] ? @"已保存到录制记录" : state[@"message"];
    [_fps setValue:p[@"fps"] ? EPMetric(p,@"fps",1,@"") : @"—" detail:idle ? @"画面静止" : EPSource(s) tint:EPTheme.good];
    [_slow setValue:p[@"jank"] ? EPMetricInt(p,@"jank",@"") : @"—"
             detail:p[@"missed"] ? [@"错过刷新  " stringByAppendingString:EPMetricInt(p,@"missed",@"")] : @"等待连续帧" tint:EPTheme.orange];
    NSString *period = [s[@"hz"] integerValue] ? [NSString stringWithFormat:@"刷新周期  %.2f ms",1000./[s[@"hz"] doubleValue]] : @"等待采样";
    [_intervalTile setValue:p[@"frame_ms"] ? EPMetric(p,@"frame_ms",2,@" ms") : @"—" detail:period tint:EPTheme.text];
    NSString *cycleDetail = s[@"cycles"] ? [@"进程负载  " stringByAppendingString:EPMetric(s,@"app_cpu_pct",1,@"%")] : EPCyclesReason(s,p[@"cycles_reason"]);
    [_cycles setValue:s[@"cycles"] ? EPMetricInt(s,@"cycles",@"") : @"—" detail:online ? cycleDetail : @"等待采样" tint:EPTheme.text];
    if (_picker.selected == 0) {
        [_overview updateSample:s series:online ? state[@"series"] : @[] history:state[@"coreHistory"]];
        _system.text = [NSString stringWithFormat:@"iPadOS %@    ·    运行 %@",UIDevice.currentDevice.systemVersion,EPDuration(NSProcessInfo.processInfo.systemUptime)];
        if (s[@"battery_pct"]) {
            _battery.text = [NSString stringWithFormat:@"%@   ·   %.2f V   ·   %.1f °C   ·   %+.2f W",EPMetric(s,@"battery_pct",0,@"%"),
                [s[@"battery_voltage_mv"] doubleValue]/1000,[s[@"battery_temp_c"] doubleValue],[s[@"battery_power_mw"] doubleValue]/1000];
        } else _battery.text = @"等待电池读数";
    } else if (_picker.selected == 1) {
        self.chart.points = online ? state[@"series"] : @[];
        _cpuChart.points = _gpuChart.points = self.chart.points;
        [self metricChanged];
        _touch.text = [NSString stringWithFormat:@"触摸中断 %@ 次    触点上报失败 %@ 次",EPMetricInt(s[@"touch"],@"irq",@""),EPMetricInt(s[@"touch"],@"hid_errors",@"")];
    } else if (targetChanged || EPUptime()-_lastDetail >= 1000000) {
        _lastDetail = EPUptime();
        [_threadPage updateSample:s];
    }
}
- (void)metricChanged {
    NSDictionary *last = self.chart.points.lastObject;
    _caption.text = [NSString stringWithFormat:@"%@    ·    %@    ·    橙色标记为慢帧",EPSource(_state[@"sample"]),
        EPReading(last,self.chart.metric,[@" " stringByAppendingString:self.chart.unit])];
}
@end

@interface EPScene : UIResponder <UIWindowSceneDelegate>
@property(nonatomic,strong) UIWindow *window;
@property(nonatomic,strong) EPDashboard *dashboard;
@end
@implementation EPScene
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    (void)session;
    _window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    _dashboard = [EPDashboard new];
    UINavigationController *nav = [[UINavigationController alloc] initWithRootViewController:_dashboard];
    nav.navigationBar.tintColor = [UIColor colorWithRed:.45 green:.7 blue:1 alpha:1];
    _window.rootViewController = nav;
    [_window makeKeyAndVisible];
    [_dashboard loadViewIfNeeded];
    if (options.URLContexts.count) [_dashboard openURL:options.URLContexts.anyObject.URL];
}
- (void)scene:(UIScene *)scene openURLContexts:(NSSet<UIOpenURLContext *> *)contexts {
    (void)scene;
    if (contexts.count) [_dashboard openURL:contexts.anyObject.URL];
}
- (void)sceneDidBecomeActive:(UIScene *)scene { (void)scene; _dashboard.foreground = YES; }
- (void)sceneDidEnterBackground:(UIScene *)scene { (void)scene; _dashboard.foreground = NO; }
@end

@interface EPApp : UIResponder <UIApplicationDelegate>
@end
@implementation EPApp
@end
int main(int argc, char **argv) {
    @autoreleasepool { return UIApplicationMain(argc,argv,nil,NSStringFromClass(EPApp.class)); }
}
