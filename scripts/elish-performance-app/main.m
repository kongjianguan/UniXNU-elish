#import "EP.h"
#import "EPGlass.h"
#import "EPHUDSettings.h"
#import "EPPower.h"
#import "EPResources.h"
#import "EPInputBench.h"
#import "EPApplicationInstall.h"
#import "EPLibraryIndex.h"
#import "EPRecorder.h"
#import "EPCoreReplay.h"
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
static void editRecordingNote(UIViewController *owner, NSString *key, void (^saved)(void)) {
    NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
    UIAlertController *editor = [UIAlertController alertControllerWithTitle:@"录制备注" message:@"仅保存在本机，分享时只发送原始录制。"
                                                             preferredStyle:UIAlertControllerStyleAlert];
    [editor addTextFieldWithConfigurationHandler:^(UITextField *field) {
        field.placeholder = @"填写备注，留空可清除";
        field.text = [defaults stringForKey:key];
        field.clearButtonMode = UITextFieldViewModeWhileEditing;
        field.accessibilityIdentifier = @"library.note.text";
    }];
    [editor addAction:[UIAlertAction actionWithTitle:@"取消" style:UIAlertActionStyleCancel handler:nil]];
    __weak UIAlertController *weakEditor = editor;
    [editor addAction:[UIAlertAction actionWithTitle:@"保存" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        (void)action;
        NSString *text = [weakEditor.textFields.firstObject.text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        if (text.length) [defaults setObject:text forKey:key];
        else [defaults removeObjectForKey:key];
        saved();
    }]];
    [owner presentViewController:editor animated:YES completion:nil];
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
    return @[@[@"帧率",@"fps",@"FPS"],@[@"最长帧间隔",@"frame_ms",@"ms"],@[@"区间慢帧",@"jank",@"帧"],
             @[@"目标慢帧",@"target_jank",@"帧"],@[@"错过刷新",@"missed",@"次"],@[@"全机 CPU",@"cpu_pct",@"%"],
             @[@"进程 CPU",@"app_cpu_pct",@"%"],@[@"进程 CPU cycles",@"cycles",@"cycles"],
             @[@"最高核心频率",@"core_mhz",@"MHz"],@[@"最高线程负载",@"thread_pct",@"%"],
             @[@"全机 GPU 负载",@"gpu_pct",@"%"],@[@"全机 GPU 频率",@"gpu_mhz",@"MHz"],@[@"常驻内存",@"rss_mb",@"MiB"],
             @[@"系统内存占用（含缓存）",@"memory_pct",@"%"],@[@"前台内存足迹",@"footprint_mib",@"MiB"],
             @[@"文件页",@"file_backed_mib",@"MiB"],@[@"压缩器占用",@"compressor_mib",@"MiB"],
             @[@"Wi-Fi 接收",@"net_rx_bps",@"B/s"],@[@"Wi-Fi 发送",@"net_tx_bps",@"B/s"],
             @[@"前台磁盘读取",@"app_disk_read_bps",@"B/s"],@[@"前台磁盘写入",@"app_disk_write_bps",@"B/s"],
             @[@"芯片温度",@"temp_c",@"°C"],@[@"电池放电功率",@"power_mw",@"mW"],
             @[@"电池电流",@"battery_current_ma",@"mA"],@[@"电池电压",@"battery_voltage_mv",@"mV"],
             @[@"整机净功率",@"battery_power_mw",@"mW"]];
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

#import "EPReplayStats.h"
#import "EPComparison.h"

static const NSUInteger eventsPerPage = 32;

static void setButtonTitle(UIButton *button, NSString *title) {
    UIButtonConfiguration *config = button.configuration;
    config.title = title;
    config.titleLineBreakMode = NSLineBreakByTruncatingMiddle;
    button.configuration = config;
}

@implementation EPReplay {
    UILabel *_summary,*_readout,*_detail,*_range,*_slow,*_rule;
    EPReplayStats *_stats;
    EPReplayDistribution *_distribution;
    NSArray<NSDictionary *> *_visibleEvents;
    NSDictionary *_selectedFrame;
    UIButton *_compareMode,*_cores;
    NSString *_comparisonKey;
    EPLineChart *_comparison;
    EPGlass *_glass;
    UIButton *_minimum,*_maximum;
    UIButton *_begin,*_end,*_all,*_data,*_compare,*_powerHistory;
    NSNumber *_startMark;
    UILabel *_legend;
    NSString *_metricName, *_comparisonName;
    UIButton *_back,*_next,*_scope,*_source,*_targetRate,*_report;
    UIButton *_previousEvents,*_nextEvents,*_eventPageButton;
    UIStackView *_eventPager,*_eventBody,*_filters,*_exports;
    UISegmentedControl *_eventMode;
    NSRange _eventRange;
    UITableView *_table;
    NSUInteger _requested;
    BOOL _loading;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"录制回看";
    UIBarButtonItem *note = [[UIBarButtonItem alloc] initWithImage:[UIImage systemImageNamed:@"square.and.pencil"]
        style:UIBarButtonItemStylePlain target:self action:@selector(editNote)];
    note.accessibilityLabel = @"编辑备注";
    note.enabled = [EPLibrarySummary noteKeyForRecording:_recording].length > 0;
    self.navigationItem.rightBarButtonItems = @[note,
        [[UIBarButtonItem alloc] initWithBarButtonSystemItem:UIBarButtonSystemItemAction target:self action:@selector(share:)],
        [[UIBarButtonItem alloc] initWithTitle:@"存到文件" style:UIBarButtonItemStylePlain target:self action:@selector(exportFile)]];
    _summary = label(@"",14,EPTheme.subtext);
    _summary.accessibilityIdentifier = @"replay.summary";
    _readout = label(@"",16,EPTheme.text);
    _readout.accessibilityIdentifier = @"replay.cursor";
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
    _eventMode = [[UISegmentedControl alloc] initWithItems:@[@"物理刷新率",@"目标帧率",@"恢复间隔",@"前台变化"]];
    _eventMode.accessibilityIdentifier = @"replay.events.mode";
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
    self.chart.accessibilityIdentifier = @"replay.chart";
    self.metric.accessibilityIdentifier = @"replay.metric";
    _stats = [EPReplayStats new];
    _stats.locate = ^(NSString *key, NSUInteger index) { [weak openMetric:key index:index]; };
    _stats.locatePage = ^(NSString *key, NSUInteger page, NSUInteger index) {
        [weak loadMetric:key page:page index:index];
    };
    _minimum = button(@"最低值",@"arrow.down",self,@selector(locateExtreme:),NO);
    _maximum = button(@"最高值",@"arrow.up",self,@selector(locateExtreme:),NO);
    _minimum.accessibilityIdentifier = @"replay.minimum";
    _maximum.accessibilityIdentifier = @"replay.maximum";
    _compareMode = button(@"添加对照曲线",@"chart.xyaxis.line",nil,NULL,NO);
    _compareMode.accessibilityIdentifier = @"replay.compare";
    _compareMode.accessibilityLabel = @"对照曲线";
    _compareMode.showsMenuAsPrimaryAction = YES;
    _comparisonKey = [NSUserDefaults.standardUserDefaults stringForKey:@"replay.secondary"] ?: @"";
    UIDeferredMenuElement *curves = [UIDeferredMenuElement elementWithUncachedProvider:^(void (^completion)(NSArray<UIMenuElement *> *)) {
        completion([weak comparisonOptions] ?: @[]);
    }];
    _compareMode.menu = [UIMenu menuWithChildren:@[curves]];
    _cores = button(@"核心分析",@"cpu",self,@selector(showCores),NO);
    _glass = [EPGlass new];
    _glass.directionalLayoutMargins = NSDirectionalEdgeInsetsMake(6,12,6,12);
    UIStackView *chartTools = group(@[_compareMode,_cores],YES);
    chartTools.translatesAutoresizingMaskIntoConstraints = NO;
    [_glass addSubview:chartTools];
    UILayoutGuide *guide = _glass.layoutMarginsGuide;
    [NSLayoutConstraint activateConstraints:@[
        [chartTools.leadingAnchor constraintEqualToAnchor:guide.leadingAnchor],
        [chartTools.trailingAnchor constraintEqualToAnchor:guide.trailingAnchor],
        [chartTools.topAnchor constraintEqualToAnchor:guide.topAnchor],
        [chartTools.bottomAnchor constraintEqualToAnchor:guide.bottomAnchor]]];
    self.scroll.delegate = self;
    _comparison = [EPLineChart new];
    _comparison.inspect = self.chart.inspect;
    _comparison.tint = EPTheme.good;
    _comparison.accessibilityIdentifier = @"replay.comparison";
    NSLayoutConstraint *height = [_comparison.heightAnchor constraintEqualToConstant:136];
    height.priority = UILayoutPriorityDefaultHigh;
    height.active = YES;
    _legend = label(@"",13,EPTheme.subtext);
    _distribution = [EPReplayDistribution new];
    _distribution.selectRange = ^(NSArray<NSDictionary *> *events, NSUInteger longest) {
        [weak selectEvents:events longest:longest];
    };
    [_table registerClass:UITableViewCell.class forCellReuseIdentifier:@"event"];
    _table.accessibilityIdentifier = @"replay.events";
    _rule = label(EPRule,13,EPTheme.subtext);
    _eventBody = group(@[_eventMode,_slow,_table,_rule],NO);
    _begin = button(@"设为起点",@"arrow.right.to.line",self,@selector(beginRange),NO);
    _end = button(@"设为终点",@"arrow.left.to.line",self,@selector(endRange),NO);
    _all = button(@"全部时段",nil,self,@selector(resetRange),NO);
    self.columns = group(@[
        card(@"时间轴   /   拖动曲线查看样本",@[self.metric,_glass,_legend,self.chart,_comparison,_readout,
            group(@[_minimum,_maximum],YES),group(@[_begin,_end,_all],YES),group(@[_back,_range,_next],YES)]),
        card(@"卡顿分布   /   点击定位",@[_eventBody])],NO);
    _report = button(@"导出分析报告",@"doc.text",self,@selector(exportReport),NO);
    _compare = button(@"线程与对比",@"square.split.2x1",self,@selector(compareRecordings),NO);
    _powerHistory = button(@"电池统计",@"battery.75percent",self,@selector(powerHistory),NO);
    _data = button(@"导出数据",@"square.and.arrow.up",nil,NULL,NO);
    _data.showsMenuAsPrimaryAction = YES;
    _data.menu = [UIMenu menuWithChildren:@[
        [UIAction actionWithTitle:@"样本 CSV" image:[UIImage systemImageNamed:@"tablecells"] identifier:nil handler:^(UIAction *action){
            (void)action;
            [weak exportSamples];
        }],
        [UIAction actionWithTitle:@"当前图表长图" image:[UIImage systemImageNamed:@"photo"] identifier:nil handler:^(UIAction *action){
            (void)action;
            [weak exportCharts];
        }]]];
    [self.body addArrangedSubview:card(@"录制报告",@[_filters,_summary,_stats])];
    [self.body addArrangedSubview:self.columns];
    _exports = group(@[group(@[_compare,_powerHistory],YES),group(@[_report,_data],YES)],YES);
    [self.body addArrangedSubview:_exports];
    [self.body addArrangedSubview:card(@"所选样本   /   核心与线程",@[_detail])];
    NSString *primary = [NSUserDefaults.standardUserDefaults stringForKey:@"replay.primary"];
    for (NSArray *m in metrics()) {
        if (![m[1] isEqual:primary] || ([primary isEqual:@"target_jank"] && !_recording.selection[@"target_fps"])) continue;
        self.chart.metric = primary;
        self.chart.unit = m[2];
        setButtonTitle(self.metric,m[0]);
        break;
    }
    [self refresh];
}
- (void)showCores {
    if (!_loading && self.chart.cursor >= 0)
        [self.navigationController pushViewController:EPCoreReplayController(_recording,self.cursorTime) animated:YES];
}
- (void)editNote {
    NSString *key = [EPLibrarySummary noteKeyForRecording:_recording];
    if (key.length) editRecordingNote(self,key,^{ [self updateSummary]; });
}
- (void)scrollViewWillBeginDragging:(UIScrollView *)scrollView {
    if (scrollView == self.scroll) [_glass setScrolling:YES];
}
- (void)scrollViewDidEndDragging:(UIScrollView *)scrollView willDecelerate:(BOOL)decelerate {
    if (scrollView == self.scroll && !decelerate) [_glass setScrolling:NO];
}
- (void)scrollViewDidEndDecelerating:(UIScrollView *)scrollView {
    if (scrollView == self.scroll) [_glass setScrolling:NO];
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    UILayoutConstraintAxis axis = self.view.bounds.size.width < 600 ? UILayoutConstraintAxisVertical : UILayoutConstraintAxisHorizontal;
    if (_filters.axis != axis) _filters.axis = axis;
    _exports.axis = self.view.bounds.size.width < 670 ? UILayoutConstraintAxisVertical : UILayoutConstraintAxisHorizontal;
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
    [self updateSummary];
    [self updateCharts];
}
- (void)updateSummary {
    NSDictionary *s = _recording.summary;
    NSDictionary *device = _recording.header[@"device"];
    NSString *start = recordingTime(_recording.header[@"session"][@"started_utc"]);
    NSString *end = _recording.footer ? [@"    结束 " stringByAppendingString:recordingTime(_recording.footer[@"ended_utc"])] : @"";
    NSMutableString *summary = [NSMutableString stringWithFormat:@"开始 %@%@    时长 %@    %@\n选中 %@ / %@ 个样本    %@ 个分段    录制丢失 %@    按刷新率计慢帧 %@",
        start,end,EPDuration([s[@"duration_us"] doubleValue]/1e6),
        _recording.footer ? @"SHA-256 校验通过" : @"录制中断 · 仅显示完整行",
        s[@"selected_samples"],s[@"samples"],s[@"segments"],s[@"lost"],EPMetricInt(s,@"slow",@"")];
    if ([device isKindOfClass:NSDictionary.class]) {
        NSMutableArray *info = [NSMutableArray array];
        for (NSString *key in @[@"machine",@"system_version"]) {
            if ([device[key] isKindOfClass:NSString.class] && [device[key] length]) [info addObject:device[key]];
        }
        if (EPNumber(device,@"period_us",0) > 0) [info addObject:[NSString stringWithFormat:@"采样周期 %.1f ms",[device[@"period_us"] doubleValue]/1000]];
        if (info.count) [summary appendFormat:@"\n%@",[info componentsJoinedByString:@"    "]];
    }
    for (NSString *key in [[s[@"frames"] allKeys] sortedArrayUsingSelector:@selector(compare:)]) {
        NSDictionary *f = s[@"frames"][key], *target = f[@"target"];
        [summary appendFormat:@"\n%@    %@    %@ 个间隔    慢帧 %@    错过刷新 %@    恢复 %@",
            EPSource(@{@"fps_source":key}),EPReading(f,@"fps",@" FPS"),f[@"intervals"],
            EPMetricInt(f,@"slow_frames",@""),EPMetricInt(f,@"missed_refreshes",@""),f[@"recovery_intervals"]];
        if (target) [summary appendFormat:@"\n用户指定 %@ FPS    目标慢帧 %@    错过目标帧 %@",
                     target[@"fps"],target[@"slow_frames"],target[@"missed_frames"]];
    }
    if (![s[@"frames"] count]) [summary appendString:@"\n当前选择没有有效帧间隔"];
    if (_recording.selection[@"through_us"]) {
        [summary appendFormat:@"\n所选时段    %.3f – %.3f 秒",[_recording.selection[@"from_us"] doubleValue]/1e6,
            [_recording.selection[@"through_us"] doubleValue]/1e6];
    }
    if ([s[@"gaps"] unsignedIntegerValue]) [summary appendFormat:@"\n采样中断 %@ 次",s[@"gaps"]];
    if ([s[@"end_reason"] length]) [summary appendFormat:@"\n服务结束原因    %@",s[@"end_reason"]];
    NSString *key = [EPLibrarySummary noteKeyForRecording:_recording];
    NSString *note = key.length ? [NSUserDefaults.standardUserDefaults stringForKey:key] : nil;
    _summary.text = note.length ? [NSString stringWithFormat:@"%@\n%@",note,summary] : summary;
}
- (void)updateCharts {
    [_stats updateRecording:_recording];
    _range.text = _recording.pages ? [NSString stringWithFormat:@"%lu / %lu",(unsigned long)_recording.page+1,(unsigned long)_recording.pages] : @"无样本";
    _back.enabled = _recording.page > 0;
    _next.enabled = _recording.page+1 < _recording.pages;
    _cores.enabled = _data.enabled = _compare.enabled = _powerHistory.enabled = _begin.enabled = _recording.points.count > 0;
    _end.enabled = _startMark && _begin.enabled;
    _all.enabled = _recording.selection[@"from_us"] || _startMark;
    self.chart.points = _recording.points;
    _comparison.points = self.chart.points;
    self.chart.cursor = _comparison.cursor = -1;
    [self eventModeChanged];
    [self metricChanged];
    if (_recording.points.count) [self inspect:0];
    else {
        _requested++;
        self.chart.cursor = -1;
        _readout.text = @"请更换应用、进程或帧来源";
        _detail.text = @"当前选择没有可用样本";
    }
}
- (NSArray *)modeEvents {
    if (_eventMode.selectedSegmentIndex == 1) return _recording.targetEvents;
    if (_eventMode.selectedSegmentIndex == 2) return _recording.recoveries;
    if (_eventMode.selectedSegmentIndex == 3) return _recording.foregroundEvents;
    return _recording.events;
}
- (NSString *)eventName {
    return @[@"慢帧",@"目标慢帧",@"恢复间隔",@"前台记录"][_eventMode.selectedSegmentIndex];
}
- (void)selectEvents:(NSArray<NSDictionary *> *)events longest:(NSUInteger)longest {
    _visibleEvents = events;
    [self showEventPage:longest == NSNotFound ? 0 : longest / eventsPerPage];
    if (longest == NSNotFound) return;
    NSIndexPath *path = [NSIndexPath indexPathForRow:longest % eventsPerPage inSection:0];
    [_table selectRowAtIndexPath:path animated:NO scrollPosition:UITableViewScrollPositionMiddle];
    [self locateEvent:events[longest]];
}
- (void)eventModeChanged {
    if (_eventMode.selectedSegmentIndex == UISegmentedControlNoSegment) _eventMode.selectedSegmentIndex = 0;
    self.chart.eventKey = _comparison.eventKey = @[@"slow",@"target_slow",@"recoveries",@"foreground_events"][_eventMode.selectedSegmentIndex];
    if (_eventMode.selectedSegmentIndex == 1) {
        NSNumber *rate = _recording.selection[@"target_fps"];
        _rule.text = [NSString stringWithFormat:@"用户指定 %@ FPS。间隔超过 %.3f ms（1.5 倍目标周期）计为目标慢帧。",
                      rate,1500./rate.doubleValue];
    } else if (_eventMode.selectedSegmentIndex == 2) {
        _rule.text = @"跨过完整无刷新采样区间的间隔保留全部时长。主动等待、加载和阻塞都可能产生此类间隔。";
    } else if (_eventMode.selectedSegmentIndex == 3) {
        _rule.text = @"记录本页起点、前台应用、PID 和识别来源的变化。点击一条记录查看对应样本。";
    } else _rule.text = EPRule;
    _selectedFrame = nil;
    [self updateLegend];
    [self updateReadout];
    [_distribution updateEvents:self.modeEvents];
    if (_distribution.hidden) [_distribution removeFromSuperview];
    else if (!_distribution.superview) [_eventBody insertArrangedSubview:_distribution atIndex:1];
    [self selectEvents:self.modeEvents longest:NSNotFound];
}
- (NSUInteger)eventPageCount {
    return (_visibleEvents.count + eventsPerPage - 1) / eventsPerPage;
}
- (void)showEventPage:(NSUInteger)page {
    NSUInteger count = _visibleEvents.count;
    NSUInteger pages = self.eventPageCount;
    if (page && page >= pages) return;
    NSUInteger first = page * eventsPerPage;
    _eventRange = NSMakeRange(first,MIN(eventsPerPage,count-first));
    _table.hidden = count == 0;
    _previousEvents.enabled = page > 0;
    _nextEvents.enabled = page+1 < pages;
    NSString *kind = self.eventName;
    NSString *scope = _visibleEvents == self.modeEvents ? @"本页" : @"再次点击已选区间可取消筛选\n筛选后";
    _slow.text = count ? [NSString stringWithFormat:@"%@%@ %lu–%lu / %lu    时间从录制开始计算",scope,kind,
                          (unsigned long)first+1,(unsigned long)NSMaxRange(_eventRange),(unsigned long)count] :
                          [NSString stringWithFormat:@"本段没有可定位的%@",kind];
    if (pages > 1) {
        if (!_eventPager.superview) [_eventBody insertArrangedSubview:_eventPager atIndex:[_eventBody.arrangedSubviews indexOfObject:_table]];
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
    [self loadSelection:selection page:page metric:nil index:NSNotFound];
}
- (void)loadMetric:(NSString *)key page:(NSUInteger)page index:(NSUInteger)index {
    if (_loading) return;
    if (page == _recording.page) [self openMetric:key index:index];
    else [self loadSelection:_recording.selection page:page metric:key index:index];
}
- (void)loadSelection:(NSDictionary *)selection page:(NSUInteger)page metric:(NSString *)metric index:(NSUInteger)index {
    BOOL changed = ![selection isEqual:_recording.selection];
    if (_loading || (!changed && page == _recording.page)) return;
    EPRecording *before = _recording;
    _loading = YES;
    _data.enabled = _compare.enabled = _powerHistory.enabled = _begin.enabled = _end.enabled = _all.enabled = NO;
    _back.enabled = _next.enabled = _eventPageButton.enabled = _report.enabled = NO;
    _scope.enabled = _source.enabled = _targetRate.enabled = NO;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        EPRecording *r = changed ? [before recordingWithSelection:selection] : [before readPage:page];
        dispatch_async(dispatch_get_main_queue(),^{
            self->_loading = NO;
            self->_scope.enabled = self->_source.enabled = self->_targetRate.enabled = YES;
            self->_eventPageButton.enabled = self->_report.enabled = YES;
            if (r.failure) {
                [self refresh];
                alert(self,r.failure);
                return;
            }
            if (selection[@"target_fps"] && ![selection[@"target_fps"] isEqual:before.selection[@"target_fps"]]) {
                [self->_eventMode setEnabled:YES forSegmentAtIndex:1];
                self->_eventMode.selectedSegmentIndex = 1;
            }
            self.recording = r;
            if (changed) [self clearMark];
            [self refresh];
            if (metric && index < r.points.count) [self openMetric:metric index:index];
            UIAccessibilityPostNotification(UIAccessibilityLayoutChangedNotification,self->_summary);
        });
    });
}
- (void)openMetric:(NSString *)key index:(NSUInteger)index {
    NSArray *items = metrics(), *actions = self.metric.menu.children;
    for (NSUInteger i = 0; i < items.count; i++) {
        if (![items[i][1] isEqual:key]) continue;
        for (UIAction *item in actions) item.state = item == actions[i] ? UIMenuElementStateOn : UIMenuElementStateOff;
        [self.metric sendAction:actions[i]];
        setButtonTitle(self.metric,items[i][0]);
        if (index != NSNotFound) [self inspect:index];
        [self revealChart];
        return;
    }
}
- (void)locateExtreme:(UIButton *)sender {
    [self inspect:sender.tag];
    [self revealChart];
}
- (void)revealChart {
    [self.view layoutIfNeeded];
    CGRect chart = [self.chart convertRect:self.chart.bounds toView:self.scroll];
    CGRect readout = [_readout convertRect:_readout.bounds toView:self.scroll];
    [self.scroll scrollRectToVisible:CGRectUnion(chart,readout) animated:YES];
    UIAccessibilityPostNotification(UIAccessibilityLayoutChangedNotification,_readout);
}
- (void)metricChanged {
    NSString *key = self.chart.metric;
    if ([key isEqual:@"target_jank"] && !_recording.selection[@"target_fps"]) {
        key = self.chart.metric = @"fps";
        self.chart.unit = @"FPS";
    }
    [NSUserDefaults.standardUserDefaults setObject:key forKey:@"replay.primary"];
    NSArray *items = metrics();
    for (NSUInteger i=0; i<items.count; i++) {
        UIAction *action = (UIAction *)self.metric.menu.children[i];
        action.state = [items[i][1] isEqual:key] ? UIMenuElementStateOn : UIMenuElementStateOff;
        if (action.state == UIMenuElementStateOn) setButtonTitle(self.metric,items[i][0]);
        if ([items[i][1] isEqual:@"target_jank"])
            action.attributes = _recording.selection[@"target_fps"] ? 0 : UIMenuElementAttributesDisabled;
    }
    NSDictionary *minimum = nil, *maximum = nil;
    for (NSDictionary *point in _recording.points) {
        if (!point[key]) continue;
        if (!minimum || [point[key] compare:minimum[key]] == NSOrderedAscending) minimum = point;
        if (!maximum || [point[key] compare:maximum[key]] == NSOrderedDescending) maximum = point;
    }
    _minimum.enabled = _maximum.enabled = minimum != nil;
    _minimum.tag = [minimum[@"index"] integerValue];
    _maximum.tag = [maximum[@"index"] integerValue];
    setButtonTitle(_minimum,[@"最低 " stringByAppendingString:EPReading(minimum,key,@"")]);
    setButtonTitle(_maximum,[@"最高 " stringByAppendingString:EPReading(maximum,key,@"")]);
    [self compareChanged];
}
- (NSArray *)comparisonOptions {
    NSMutableArray *options = [NSMutableArray array];
    __weak EPReplay *weak = self;
    for (NSArray *metric in [@[@[@"单图",@""]] arrayByAddingObjectsFromArray:metrics()]) {
        NSString *key = metric[1];
        if ([key isEqual:self.chart.metric] || ([key isEqual:@"target_jank"] && !_recording.selection[@"target_fps"])) continue;
        UIAction *item = [UIAction actionWithTitle:metric[0] image:nil identifier:nil handler:^(UIAction *action) {
            (void)action;
            EPReplay *owner = weak;
            if (!owner) return;
            owner->_comparisonKey = key;
            [NSUserDefaults.standardUserDefaults setObject:key forKey:@"replay.secondary"];
            [owner compareChanged];
        }];
        if ([key isEqual:_comparison.hidden ? @"" : _comparisonKey]) item.state = UIMenuElementStateOn;
        [options addObject:item];
    }
    return options;
}
- (void)compareChanged {
    NSString *key = _comparisonKey;
    _comparison.hidden = YES;
    for (NSArray *metric in metrics()) {
        if ([metric[1] isEqual:self.chart.metric]) _metricName = metric[0];
        if (![metric[1] isEqual:key] || [key isEqual:self.chart.metric]) continue;
        if ([key isEqual:@"target_jank"] && !_recording.selection[@"target_fps"]) continue;
        _comparisonName = metric[0];
        _comparison.metric = key;
        _comparison.unit = metric[2];
        _comparison.hidden = NO;
    }
    NSString *title = _comparison.hidden ? @"添加对照曲线" : [@"对照 · " stringByAppendingString:_comparisonName];
    setButtonTitle(_compareMode,title);
    _compareMode.accessibilityValue = _comparison.hidden ? @"单图" : _comparisonName;
    [self updateLegend];
    [self updateReadout];
}
- (void)updateLegend {
    if (!_metricName) return;
    NSString *kind = self.eventName;
    NSMutableAttributedString *legend = [[NSMutableAttributedString alloc] initWithString:_metricName
        attributes:@{NSForegroundColorAttributeName:self.chart.tint}];
    if (!_comparison.hidden) [legend appendAttributedString:[[NSAttributedString alloc]
        initWithString:[@"     " stringByAppendingString:_comparisonName] attributes:@{NSForegroundColorAttributeName:_comparison.tint}]];
    [legend appendAttributedString:[[NSAttributedString alloc] initWithString:[@"     本页全部" stringByAppendingString:kind]
        attributes:@{NSForegroundColorAttributeName:EPTheme.orange}]];
    _legend.attributedText = legend;
}
- (void)updateReadout {
    if (self.chart.cursor < 0) return;
    NSDictionary *p = _recording.points[self.chart.cursor];
    NSString *value = EPReading(p,self.chart.metric,[@" " stringByAppendingString:self.chart.unit]);
    NSMutableString *text = [NSMutableString stringWithFormat:@"%@    %@ %@",when(p),_metricName,value];
    if (!_comparison.hidden) [text appendFormat:@"    %@ %@",_comparisonName,
        EPReading(p,_comparison.metric,[@" " stringByAppendingString:_comparison.unit])];
    [text appendFormat:@"\n%@    %@    分段 %@%@",p[@"target"],p[@"source"],p[@"segment"],[p[@"recoveries"] count] ? @"    恢复刷新" : @""];
    if (_selectedFrame) [text appendFormat:@"\n%@",[self frameText:_selectedFrame]];
    _readout.text = text;
}
- (void)inspect:(NSUInteger)i {
    NSIndexPath *selection = _table.indexPathForSelectedRow;
    if (selection) [_table deselectRowAtIndexPath:selection animated:NO];
    [self inspect:i frame:nil];
}
- (void)inspect:(NSUInteger)i frame:(NSDictionary *)frame {
    NSDictionary *p = _recording.points[i];
    _selectedFrame = frame;
    self.chart.cursor = _comparison.cursor = i;
    [self updateReadout];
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
    NSDictionary *event = _visibleEvents[index], *p = event[@"point"], *f = event[@"frame"];
    UIListContentConfiguration *c = [UIListContentConfiguration subtitleCellConfiguration];
    c.text = f ? [self frameText:f] :
                 [NSString stringWithFormat:@"%@    服务报告 %@ 个慢帧",when(p),p[@"reported"]];
    c.textProperties.color = EPTheme.orange;
    c.textProperties.numberOfLines = 0;
    c.secondaryText = [NSString stringWithFormat:@"%@    PID %@    %@    %@",p[@"target"],p[@"pid"] ?: @"不可用",
                       p[@"source"],EPMetric(p,@"hz",0,@" Hz")];
    if (event[@"change"]) {
        c.text = [NSString stringWithFormat:@"%@    %@    %@",when(p),event[@"change"],p[@"target"]];
        c.secondaryText = [NSString stringWithFormat:@"PID %@    前台识别 %@    进程识别 %@",
                           p[@"pid"] ?: @"—",p[@"foreground_source"] ?: @"—",p[@"pid_source"] ?: @"—"];
        c.secondaryTextProperties.numberOfLines = 0;
    }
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
    [self locateEvent:_visibleEvents[_eventRange.location + path.row]];
}
- (void)locateEvent:(NSDictionary *)event {
    [self inspect:[event[@"point"][@"index"] unsignedIntegerValue] frame:event[@"frame"]];
    [self revealChart];
}
- (NSNumber *)cursorTime {
    return @(llround([_recording.points[self.chart.cursor][@"x"] doubleValue]*1e6));
}
- (void)beginRange {
    _startMark = [self cursorTime];
    setButtonTitle(_begin,when(_recording.points[self.chart.cursor]));
    _all.enabled = _end.enabled = YES;
}
- (void)endRange {
    NSNumber *end = [self cursorTime];
    if (end.longLongValue <= _startMark.longLongValue) {
        alert(self,@"请在起点之后选择终点");
        return;
    }
    NSMutableDictionary *selection = _recording.selection.mutableCopy;
    selection[@"from_us"] = _startMark;
    selection[@"through_us"] = end;
    [self loadSelection:selection page:0];
}
- (void)clearMark {
    _startMark = nil;
    setButtonTitle(_begin,@"设为起点");
    _end.enabled = NO;
}
- (void)resetRange {
    [self clearMark];
    _all.enabled = NO;
    if (!_recording.selection[@"from_us"]) return;
    NSMutableDictionary *selection = _recording.selection.mutableCopy;
    [selection removeObjectsForKeys:@[@"from_us",@"through_us"]];
    [self loadSelection:selection page:0];
}
- (void)compareRecordings {
    EPComparison *view = [[EPComparison alloc] initWithRecording:_recording];
    [self.navigationController pushViewController:view animated:YES];
}
- (void)powerHistory {
    EPPowerController *power = [[EPPowerController alloc] initWithRecording:_recording];
    [self.navigationController pushViewController:power animated:YES];
}
- (void)exportSamples {
    EPRecording *recording = _recording;
    _data.enabled = NO;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        NSError *error = nil;
        NSURL *url = [recording exportCSV:&error];
        dispatch_async(dispatch_get_main_queue(),^{
            self->_data.enabled = self.recording.points.count > 0;
            if (self.recording != recording || !self.view.window) return;
            if (url) [self exportURL:url];
            else alert(self,error.localizedDescription);
        });
    });
}
- (void)exportCharts {
    NSArray<UIView *> *views = @[self.body.arrangedSubviews.firstObject,self.columns];
    CGFloat width = self.body.bounds.size.width, height = 12;
    for (UIView *v in views) height += v.bounds.size.height+12;
    UIGraphicsImageRendererFormat *format = [UIGraphicsImageRendererFormat preferredFormat];
    format.scale = MIN(2.,4096./height);
    format.opaque = YES;
    UIGraphicsImageRenderer *renderer = [[UIGraphicsImageRenderer alloc] initWithSize:CGSizeMake(width+24,height) format:format];
    NSData *png = [renderer PNGDataWithActions:^(UIGraphicsImageRendererContext *context) {
        [EPTheme.background setFill];
        [context fillRect:CGRectMake(0,0,width+24,height)];
        CGContextTranslateCTM(context.CGContext,12,12);
        for (UIView *view in views) {
            [view.layer renderInContext:context.CGContext];
            CGContextTranslateCTM(context.CGContext,0,view.bounds.size.height+12);
        }
    }];
    NSError *error = nil;
    NSURL *cache = [NSFileManager.defaultManager URLForDirectory:NSCachesDirectory inDomain:NSUserDomainMask appropriateForURL:nil create:YES error:&error];
    NSString *name = [_recording.url.URLByDeletingPathExtension.lastPathComponent stringByAppendingString:@"-charts.png"];
    NSURL *url = [cache URLByAppendingPathComponent:name];
    if (!url || ![png writeToURL:url options:NSDataWritingAtomic error:&error]) { alert(self,error.localizedDescription); return; }
    [self exportURL:url];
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

@interface EPLibrary : UIViewController <UITableViewDataSource,UITableViewDelegate,UIDocumentPickerDelegate>
@property(nonatomic,strong) EPClient *client;
- (void)updateRecording:(NSDictionary *)state;
- (void)open:(NSURL *)url importing:(BOOL)importing;
@end

static NSArray<UIAction *> *durationActions(NSInteger current, void (^select)(NSInteger)) {
    NSMutableArray *actions = [NSMutableArray array];
    for (NSNumber *minutes in @[@0,@1,@5,@10,@15,@30]) {
        NSString *title = minutes.integerValue ? [NSString stringWithFormat:@"%@ 分钟",minutes] : @"手动停止";
        UIAction *item = [UIAction actionWithTitle:title image:nil identifier:nil handler:^(UIAction *action) {
            (void)action;
            select(minutes.integerValue);
        }];
        if (minutes.integerValue == current) item.state = UIMenuElementStateOn;
        [actions addObject:item];
    }
    return actions;
}

static dispatch_queue_t libraryIO(void) {
    static dispatch_queue_t queue;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        queue = dispatch_queue_create("local.elish.library.files",dispatch_queue_attr_make_with_qos_class(
            DISPATCH_QUEUE_SERIAL,QOS_CLASS_UTILITY,0));
    });
    return queue;
}

static const unsigned long long libraryBatchBytes = 128ULL*1024*1024;

@implementation EPLibrary {
    UITableView *_table;
    NSArray<EPLibraryFile *> *_files, *_shown;
    NSArray<EPLibraryFile *> *_pendingFiles;
    NSArray<NSDictionary *> *_remote, *_catalog, *_unretrieved;
    NSMutableDictionary<NSNumber *,NSString *> *_serviceDates;
    NSMutableDictionary<NSString *,NSString *> *_appNames;
    NSMutableOrderedSet<NSString *> *_chosen;
    NSString *_filter, *_localError, *_remoteError;
    UIButton *_appButton, *_selectButton, *_moreButton, *_sortButton;
    UISearchTextField *_search;
    UIStackView *_tools, *_toolbar;
    NSLayoutConstraint *_searchWidth;
    UIBarButtonItem *_shareButton, *_importButton, *_compareButton, *_removeButton;
    UIBarButtonItem *_startRecording, *_stopRecording;
    NSString *_active, *_reviewID;
    BOOL _recordPending, _online;
    EPLibrarySort _sort;
    BOOL _ascending;
    NSUInteger _generation, _nextFile, _localGeneration;
    BOOL _busy, _selecting, _indexing, _refreshing, _reloadRequested;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"录制记录";
    self.view.backgroundColor = EPTheme.background;
    _table = [[UITableView alloc] initWithFrame:CGRectZero style:UITableViewStyleInsetGrouped];
    _table.translatesAutoresizingMaskIntoConstraints = NO;
    _table.backgroundColor = EPTheme.background;
    _table.keyboardDismissMode = UIScrollViewKeyboardDismissModeOnDrag;
    _table.dataSource = self;
    _table.delegate = self;
    _chosen = [NSMutableOrderedSet orderedSet];
    _search = [UISearchTextField new];
    _search.placeholder = @"搜索备注、应用或日期";
    _search.accessibilityLabel = @"搜索备注、应用或日期";
    _search.accessibilityTraits |= UIAccessibilityTraitSearchField;
    _search.accessibilityIdentifier = @"library.search";
    _search.clearButtonMode = UITextFieldViewModeAlways;
    _search.returnKeyType = UIReturnKeySearch;
    _search.autocorrectionType = UITextAutocorrectionTypeNo;
    _search.autocapitalizationType = UITextAutocapitalizationTypeNone;
    [_search.heightAnchor constraintEqualToConstant:46].active = YES;
    [_search addTarget:self action:@selector(searchChanged) forControlEvents:UIControlEventEditingChanged];
    [_search addTarget:self action:@selector(finishSearch) forControlEvents:UIControlEventEditingDidEndOnExit];
    _importButton = [[UIBarButtonItem alloc] initWithTitle:@"从文件导入" style:UIBarButtonItemStylePlain target:self action:@selector(pick)];
    _shareButton = [[UIBarButtonItem alloc] initWithTitle:@"分享" style:UIBarButtonItemStylePlain target:self action:@selector(shareSelected)];
    _shareButton.accessibilityIdentifier = @"library.share";
    _compareButton = [[UIBarButtonItem alloc] initWithTitle:@"对比" style:UIBarButtonItemStylePlain target:self action:@selector(compareSelected)];
    _compareButton.accessibilityIdentifier = @"library.compare";
    _compareButton.accessibilityLabel = @"对比两份录制";
    _compareButton.accessibilityHint = @"先选择当前录制，再选择对照录制";
    _removeButton = [[UIBarButtonItem alloc] initWithBarButtonSystemItem:UIBarButtonSystemItemTrash
            target:self action:@selector(removeSelected)];
    _removeButton.accessibilityLabel = @"移除本地记录";
    __weak EPLibrary *weak = self;
    UIMenu *record = [UIMenu menuWithTitle:@"开始录制" children:durationActions(-1, ^(NSInteger minutes) {
        [weak startRecording:minutes];
    })];
    _startRecording = [[UIBarButtonItem alloc] initWithImage:[UIImage systemImageNamed:@"record.circle"] menu:record];
    _startRecording.accessibilityLabel = @"新建录制";
    _stopRecording = [[UIBarButtonItem alloc] initWithTitle:@"停止并回看" style:UIBarButtonItemStylePlain
                                                    target:self action:@selector(stopRecording)];
    _stopRecording.tintColor = EPTheme.bad;
    _appButton = button(@"全部应用",@"line.3.horizontal.decrease.circle",nil,NULL,NO);
    _appButton.accessibilityIdentifier = @"library.apps";
    _appButton.showsMenuAsPrimaryAction = YES;
    _appButton.contentHorizontalAlignment = UIControlContentHorizontalAlignmentLeading;
    _appButton.titleLabel.lineBreakMode = NSLineBreakByTruncatingTail;
    UIDeferredMenuElement *apps = [UIDeferredMenuElement elementWithUncachedProvider:^(void (^completion)(NSArray<UIMenuElement *> *)) {
        completion([weak appActions] ?: @[]);
    }];
    _appButton.menu = [UIMenu menuWithChildren:@[apps]];
    _sortButton = button(@"录制时间 ↓",nil,nil,NULL,NO);
    _sortButton.accessibilityIdentifier = @"library.sort";
    _sortButton.accessibilityLabel = @"记录排序";
    _sortButton.showsMenuAsPrimaryAction = YES;
    [self updateSortMenu];
    _selectButton = button(@"多选",@"checkmark.circle",self,@selector(toggleSelection),NO);
    _selectButton.accessibilityIdentifier = @"library.select";
    _moreButton = button(@"继续读取摘要",@"doc.text.magnifyingglass",self,@selector(continueIndexing),NO);
    _moreButton.accessibilityIdentifier = @"library.more";
    [_selectButton setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [_selectButton setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [_appButton setContentCompressionResistancePriority:UILayoutPriorityDefaultLow forAxis:UILayoutConstraintAxisHorizontal];
    [_sortButton setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    UIStackView *actions = group(@[_appButton,_sortButton,_selectButton],YES);
    actions.distribution = UIStackViewDistributionFill;
    actions.spacing = 8;
    _toolbar = group(@[_search,actions],NO);
    _searchWidth = [_search.widthAnchor constraintEqualToAnchor:_toolbar.widthAnchor multiplier:.4];
    _tools = group(@[_toolbar],NO);
    _tools.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:_tools];
    [self.view addSubview:_table];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [_tools.topAnchor constraintEqualToAnchor:safe.topAnchor constant:8],
        [_tools.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:20],
        [_tools.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-20],
        [_table.topAnchor constraintEqualToAnchor:_tools.bottomAnchor constant:8],
        [_table.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [_table.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [_table.bottomAnchor constraintEqualToAnchor:self.view.keyboardLayoutGuide.topAnchor]]];
    _table.refreshControl = [UIRefreshControl new];
    [_table.refreshControl addTarget:self action:@selector(reload) forControlEvents:UIControlEventValueChanged];
    [_table registerClass:UITableViewCell.class forCellReuseIdentifier:@"file"];
    [self updateControls];
}
- (void)viewWillLayoutSubviews {
    [super viewWillLayoutSubviews];
    BOOL wide = self.view.safeAreaLayoutGuide.layoutFrame.size.width >= 750;
    if (wide != _searchWidth.active) {
        if (!wide) _searchWidth.active = NO;
        _toolbar.axis = wide ? UILayoutConstraintAxisHorizontal : UILayoutConstraintAxisVertical;
        if (wide) _searchWidth.active = YES;
    }
}
- (void)searchChanged {
    if (_search.markedTextRange) return;
    [self applyFilter];
}
- (void)finishSearch {
    [_search resignFirstResponder];
    [self applyFilter];
}
- (void)updateSortMenu {
    NSArray<NSString *> *names = @[@"录制时间",@"时长",@"文件大小"];
    NSArray<NSString *> *orders = @[@"最新在前",@"最长在前",@"最大在前",@"最早在前",@"最短在前",@"最小在前"];
    __weak EPLibrary *weak = self;
    NSMutableArray *sections = [NSMutableArray array];
    for (NSInteger index = 0; index < 3; index++) {
        NSMutableArray *options = [NSMutableArray array];
        for (NSInteger direction = 0; direction < 2; direction++) {
            UIAction *item = [UIAction actionWithTitle:orders[index+direction*3] image:nil identifier:nil handler:^(UIAction *action) {
                (void)action;
                EPLibrary *owner = weak;
                if (!owner || owner->_busy) return;
                owner->_sort = (EPLibrarySort)index;
                owner->_ascending = direction == 1;
                [owner updateSortMenu];
                [owner applyFilter];
            }];
            if (index == _sort && direction == _ascending) item.state = UIMenuElementStateOn;
            [options addObject:item];
        }
        [sections addObject:[UIMenu menuWithTitle:names[index] image:nil identifier:nil options:UIMenuOptionsDisplayInline children:options]];
    }
    _sortButton.menu = [UIMenu menuWithChildren:sections];
    setButtonTitle(_sortButton,[names[_sort] stringByAppendingString:_ascending ? @" ↑" : @" ↓"]);
    _sortButton.accessibilityValue = [NSString stringWithFormat:@"%@，%@",names[_sort],orders[_sort+(_ascending ? 3 : 0)]];
}
- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    [self.client setEnabled:YES];
    [self reload];
}
- (void)viewDidDisappear:(BOOL)animated {
    [super viewDidDisappear:animated];
    if (self.navigationController.topViewController != self.navigationController.viewControllers.firstObject)
        [self.client setEnabled:NO];
    ++_generation;
    _refreshing = _reloadRequested = NO;
}
- (void)startRecording:(NSInteger)minutes {
    if (_active.length || _recordPending || !_online || _busy) return;
    _recordPending = YES;
    [self updateControls];
    [self.client record:YES minutes:minutes];
}
- (void)stopRecording {
    if (!_active.length || _recordPending || _busy) return;
    _recordPending = YES;
    _reviewID = _active;
    [self updateControls];
    [self.client record:NO minutes:0];
}
- (void)updateRecording:(NSDictionary *)state {
    NSString *session = state[@"file"];
    BOOL online = [state[@"online"] boolValue];
    BOOL changed = ![session isEqual:_active];
    NSString *failure = state[@"error"];
    if (_recordPending && failure.length) {
        _reviewID = nil;
        _recordPending = NO;
        alert(self,failure);
        [self updateControls];
    }
    if (!changed && online == _online) return;
    BOOL finished = _active.length && [state[@"saved"] isEqual:_active];
    if (changed) {
        if (_recordPending && session.length && !_active.length) _reviewID = session;
        _recordPending = NO;
        _active = session.copy;
    }
    _online = online;
    if (!self.isViewLoaded) return;
    [self updateControls];
    if (finished) [self reload];
}
- (void)updateControls {
    _search.enabled = _sortButton.enabled = !_busy;
    _appButton.enabled = !_busy && !_selecting && (_appNames.count || _filter);
    _selectButton.enabled = !_busy && (_shown.count || _selecting);
    _moreButton.enabled = !_busy && _localGeneration == _generation;
    BOOL showMore = !_indexing && _nextFile < _pendingFiles.count && !_selecting;
    if (showMore) {
        unsigned long long bytes = _pendingFiles[_nextFile].bytes;
        NSString *title = bytes > libraryBatchBytes ? [NSString stringWithFormat:@"读取下一份摘要 · %@",EPBytes(bytes)] :
            [NSString stringWithFormat:@"继续读取摘要 · 剩余 %lu 份",(unsigned long)(_pendingFiles.count-_nextFile)];
        setButtonTitle(_moreButton,title);
    }
    if ((_moreButton.superview != nil) != showMore) {
        if (showMore) [_tools addArrangedSubview:_moreButton];
        else [_moreButton removeFromSuperview];
    }
    _importButton.enabled = !_busy;
    _removeButton.enabled = _shareButton.enabled = !_busy && _chosen.count;
    _shareButton.title = _chosen.count ? [NSString stringWithFormat:@"分享 (%lu)",(unsigned long)_chosen.count] : @"分享";
    _compareButton.enabled = !_busy && _chosen.count == 2;
    _startRecording.enabled = _online && !_busy && !_recordPending;
    _stopRecording.enabled = !_busy && !_recordPending;
    UIBarButtonItem *record = _active.length ? _stopRecording : _startRecording;
    NSArray *items = _selecting ? @[_shareButton,_compareButton,_removeButton] : @[_importButton,record];
    if (![self.navigationItem.rightBarButtonItems isEqualToArray:items]) self.navigationItem.rightBarButtonItems = items;
    _table.refreshControl.enabled = !_busy;
}
- (void)setBusyTitle:(NSString *)title {
    _busy = title != nil;
    self.title = title ?: @"录制记录";
    [self updateControls];
    if (!_busy && _reloadRequested && self.navigationController.topViewController == self) [self reload];
}
- (NSArray<UIMenuElement *> *)appActions {
    NSMutableArray *items = [NSMutableArray array];
    NSArray *keys = [_appNames.allKeys sortedArrayUsingSelector:@selector(localizedStandardCompare:)];
    __weak EPLibrary *weak = self;
    for (NSString *key in [@[@""] arrayByAddingObjectsFromArray:keys]) {
        NSString *title = key.length ? _appNames[key] : @"全部应用";
        UIAction *item = [UIAction actionWithTitle:title image:nil identifier:nil handler:^(UIAction *action) {
            (void)action;
            EPLibrary *owner = weak;
            if (!owner || owner->_busy || owner->_selecting) return;
            owner->_filter = key.length ? key : nil;
            [owner applyFilter];
        }];
        if ([key hasPrefix:@"bundle:"] && ![title isEqual:[key substringFromIndex:7]]) item.subtitle = [key substringFromIndex:7];
        if ([key isEqual:_filter ?: @""]) item.state = UIMenuElementStateOn;
        [items addObject:item];
    }
    return items;
}
- (void)applyFilter {
    if (_filter && _nextFile == _pendingFiles.count && !_appNames[_filter]) _filter = nil;
    NSString *query = [_search.text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    NSMutableArray *matches = [NSMutableArray array];
    for (EPLibraryFile *file in _files) {
        if (_filter && !file.summary.apps[_filter]) continue;
        if ([file matchesQuery:query]) [matches addObject:file];
    }
    EPLibrarySort sort = _sort;
    BOOL ascending = _ascending;
    _shown = [matches sortedArrayUsingComparator:^NSComparisonResult(EPLibraryFile *a,EPLibraryFile *b) {
        return [a compareFile:b by:sort ascending:ascending];
    }];
    NSMutableArray *service = [NSMutableArray array];
    if (!_filter && !_selecting) {
        for (NSDictionary *item in _unretrieved) {
            if (query.length) {
                NSNumber *stamp = item[@"date"];
                if (!_serviceDates[stamp]) _serviceDates[stamp] = EPLibraryDateSearchText([NSDate dateWithTimeIntervalSince1970:stamp.doubleValue]);
                if (![_serviceDates[stamp] localizedStandardContainsString:query]) continue;
            }
            [service addObject:item];
        }
    }
    NSString *serviceKey = sort == EPLibrarySortSize ? @"size" : @"date";
    _remote = [service sortedArrayUsingDescriptors:@[
        [NSSortDescriptor sortDescriptorWithKey:serviceKey ascending:sort != EPLibrarySortDuration && ascending],
        [NSSortDescriptor sortDescriptorWithKey:@"id" ascending:YES]]];
    setButtonTitle(_appButton,_filter ? (_appNames[_filter] ?: @"正在筛选") : @"全部应用");
    [self updateControls];
    NSString *message = nil;
    if (!_shown.count && !_remote.count) {
        if (_localError) message = _localError;
        else if (!_files || _indexing || !_catalog) message = @"正在读取记录";
        else if (_nextFile < _pendingFiles.count) message = @"继续读取摘要以查找更多记录";
        else if (query.length || _filter) message = @"没有符合条件的记录";
        else if (_selecting) message = @"没有可选择的本地记录";
        else if (_remoteError) message = _remoteError;
        else message = @"还没有已结束的记录\n停止录制后可在这里回看，或从“文件”导入。";
    }
    UILabel *empty = message ? label(message,16,EPTheme.subtext) : nil;
    empty.textAlignment = NSTextAlignmentCenter;
    _table.backgroundView = empty;
    self.navigationItem.prompt = _localError ?: (_remoteError ? @"服务目录暂时不可用，仍可打开已取回的记录" : nil);
    [_table reloadData];
}
- (void)updateCatalog {
    if (_localGeneration != _generation) return;
    if (_catalog) {
        _refreshing = NO;
        [_table.refreshControl endRefreshing];
        if (_reloadRequested && !_busy) { [self reload]; return; }
    }
    NSMutableSet *retrieved = [NSMutableSet set];
    for (EPLibraryFile *file in _files) if (file.serviceID) [retrieved addObject:file.serviceID];
    NSMutableArray *missing = [NSMutableArray array];
    for (NSDictionary *item in _catalog) {
        if (![retrieved containsObject:item[@"id"]] && ![item[@"id"] isEqual:_active]) [missing addObject:item];
    }
    _unretrieved = missing;
    _serviceDates = [NSMutableDictionary dictionary];
    [self applyFilter];
    if (_catalog && _reviewID.length && !_active.length && !_remoteError) {
        NSString *identifier = _reviewID;
        _reviewID = nil;
        if (_selecting || _busy || self.presentedViewController || _search.isFirstResponder ||
            self.navigationController.topViewController != self) return;
        for (NSDictionary *item in missing) {
            if ([item[@"id"] isEqual:identifier]) { [self retrieve:item]; break; }
        }
    }
}
- (void)continueIndexing {
    if (_busy || _localGeneration != _generation || _indexing || _nextFile >= _pendingFiles.count) return;
    _indexing = YES;
    [self applyFilter];
    [self indexToLimit:[self batchEndAllowingLargeFile:YES]];
}
- (NSUInteger)batchEndAllowingLargeFile:(BOOL)explicitRequest {
    unsigned long long remaining = libraryBatchBytes;
    NSUInteger end = _nextFile;
    while (end < _pendingFiles.count && end-_nextFile < 32) {
        unsigned long long bytes = _pendingFiles[end].bytes;
        if (bytes > remaining) break;
        remaining -= bytes;
        ++end;
    }
    if (explicitRequest && end == _nextFile && end < _pendingFiles.count) ++end;
    return end;
}
- (void)indexToLimit:(NSUInteger)limit {
    NSUInteger generation = _generation;
    NSUInteger start = _nextFile;
    NSArray<EPLibraryFile *> *pending = _pendingFiles;
    __weak EPLibrary *weak = self;
    dispatch_async(libraryIO(),^{
        NSMutableArray *results = [NSMutableArray array];
        uint64_t began = EPUptime();
        for (NSUInteger i = start; i < limit && results.count < 8; ++i) @autoreleasepool {
            [results addObject:[pending[i] readSummary]];
            if (EPUptime()-began >= 100000) break;
        }
        dispatch_async(dispatch_get_main_queue(),^{
            EPLibrary *owner = weak;
            if (!owner || generation != owner->_generation) return;
            NSUInteger next = start;
            for (EPLibrarySummary *summary in results) {
                pending[next++].summary = summary;
                if (summary.apps) [owner->_appNames addEntriesFromDictionary:summary.apps];
            }
            owner->_nextFile = next;
            owner->_indexing = next < limit;
            [owner applyFilter];
            if (owner->_indexing) [owner indexToLimit:limit];
        });
    });
}
- (void)reload {
    if (_busy || _refreshing) { _reloadRequested = YES; return; }
    _reloadRequested = NO;
    _refreshing = YES;
    NSUInteger generation = ++_generation;
    NSString *active = _active;
    _catalog = nil;
    _remoteError = nil;
    [self updateControls];
    NSArray<EPLibraryFile *> *previous = _files;
    __weak EPLibrary *weak = self;
    dispatch_async(libraryIO(),^{
        NSError *error = nil;
        NSArray *files = [EPLibraryFile filesExcept:active error:&error];
        NSMutableArray *pending = [NSMutableArray array];
        NSMutableArray *large = [NSMutableArray array];
        NSMutableDictionary *names = [NSMutableDictionary dictionary];
        NSMutableDictionary *known = [NSMutableDictionary dictionary];
        for (EPLibraryFile *file in previous) {
            if (file.summary && !file.summary.failure) known[file.revision] = file.summary;
        }
        NSMutableSet *revisions = [NSMutableSet set];
        for (EPLibraryFile *file in files) {
            [revisions addObject:file.revision];
            if (!file.summary) file.summary = known[file.revision];
            if (file.summary.apps) [names addEntriesFromDictionary:file.summary.apps];
            else if (file.bytes > libraryBatchBytes) [large addObject:file];
            else [pending addObject:file];
        }
        [pending addObjectsFromArray:large];
        dispatch_async(dispatch_get_main_queue(),^{
            EPLibrary *owner = weak;
            if (!owner || generation != owner->_generation) return;
            owner->_localGeneration = generation;
            owner->_files = files ?: @[];
            owner->_localError = error.localizedDescription;
            owner->_appNames = names;
            [owner->_chosen intersectSet:revisions];
            owner->_pendingFiles = pending;
            owner->_nextFile = 0;
            NSUInteger limit = [owner batchEndAllowingLargeFile:NO];
            owner->_indexing = limit > 0;
            [owner updateCatalog];
            if (limit && generation == owner->_generation) [owner indexToLimit:limit];
        });
    });
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        NSError *failure = nil;
        NSArray *catalog = [EPClient catalog:&failure];
        dispatch_async(dispatch_get_main_queue(),^{
            EPLibrary *owner = weak;
            if (!owner || generation != owner->_generation) return;
            owner->_catalog = catalog ?: @[];
            owner->_remoteError = failure.localizedDescription;
            [owner updateCatalog];
        });
    });
}
- (NSInteger)numberOfSectionsInTableView:(UITableView *)table {
    (void)table;
    return 2;
}
- (NSString *)tableView:(UITableView *)table titleForHeaderInSection:(NSInteger)section {
    (void)table;
    if (section == 0) {
        if (!_remote.count) return nil;
        return _sort == EPLibrarySortSize ? @"本机服务   /   按大小排列，点击取回并校验" : @"本机服务   /   按更新时间排列，点击取回并校验";
    }
    if (_selecting) return @"本地记录   /   先选当前录制，再选对照录制";
    if (_indexing) return @"本地记录   /   正在读取应用与设备信息";
    if (_nextFile < _pendingFiles.count) return @"本地记录   /   继续读取摘要以完善检索和排序";
    return _shown.count ? [NSString stringWithFormat:@"本地记录   /   %lu 份",(unsigned long)_shown.count] : nil;
}
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    (void)table;
    if (section == 0) return _filter || _selecting ? 0 : _remote.count;
    return _shown.count;
}
- (void)editNote:(EPLibraryFile *)file {
    if (_busy || _selecting || self.presentedViewController) return;
    editRecordingNote(self,file.noteKey,^{ [self applyFilter]; });
}
- (void)toggleSelection {
    [_search resignFirstResponder];
    _selecting = !_selecting;
    [_chosen removeAllObjects];
    setButtonTitle(_selectButton,_selecting ? @"取消" : @"多选");
    [self applyFilter];
}
- (void)compareSelected {
    if (_busy || !_selecting || _chosen.count != 2 || self.presentedViewController) return;
    [_search resignFirstResponder];
    EPLibraryFile *first = nil, *second = nil;
    for (EPLibraryFile *file in _files) {
        if ([file.revision isEqual:_chosen.firstObject]) first = file;
        if ([file.revision isEqual:_chosen.lastObject]) second = file;
    }
    if (!first || !second) { alert(self,@"记录列表已变化，请重新选择"); return; }
    for (EPLibraryFile *file in @[first,second]) {
        if (file.summary.failure) { alert(self,file.summary.failure); return; }
        if (file.summary && ![file.summary.noteKey hasPrefix:@"recording.note."]) {
            alert(self,@"请选择两份已完整结束的录制");
            return;
        }
    }
    if (first.summary && second.summary && [first.summary.noteKey isEqual:second.summary.noteKey]) {
        alert(self,@"请选择两份不同的录制");
        return;
    }
    EPComparison *comparison = [[EPComparison alloc] initWithCurrentFile:first comparisonFile:second];
    [self.navigationController pushViewController:comparison animated:YES];
}
- (NSArray<EPLibraryFile *> *)selectedFiles {
    NSMutableArray<EPLibraryFile *> *selection = [NSMutableArray array];
    for (EPLibraryFile *file in _files) if ([_chosen containsObject:file.revision]) [selection addObject:file];
    return selection.count == _chosen.count ? selection.copy : nil;
}
- (void)removeSelected {
    NSArray *files = self.selectedFiles;
    if (!files.count) { alert(self,@"记录列表已变化，请重新选择"); return; }
    [self confirmRemoval:files];
}
- (void)confirmRemoval:(NSArray<EPLibraryFile *> *)files {
    if (_busy || self.presentedViewController || !files.count) return;
    [_search resignFirstResponder];
    unsigned long long bytes = 0;
    for (EPLibraryFile *file in files) bytes += file.bytes;
    NSString *message = [NSString stringWithFormat:@"共 %lu 份，%@。移除后只能从原文件或本机服务中仍有的记录重新取回。",
                         (unsigned long)files.count,EPBytes(bytes)];
    UIAlertController *confirm = [UIAlertController alertControllerWithTitle:@"移除本地记录？" message:message
                                                              preferredStyle:UIAlertControllerStyleAlert];
    [confirm addAction:[UIAlertAction actionWithTitle:@"取消" style:UIAlertActionStyleCancel handler:nil]];
    [confirm addAction:[UIAlertAction actionWithTitle:@"移除" style:UIAlertActionStyleDestructive handler:^(UIAlertAction *action) {
        (void)action;
        [self removeLocalFiles:files];
    }]];
    [self presentViewController:confirm animated:YES completion:nil];
}
- (void)removeLocalFiles:(NSArray<EPLibraryFile *> *)files {
    [self setBusyTitle:@"正在移除本地记录"];
    dispatch_async(libraryIO(),^{
        NSFileCoordinator *coordinator = [[NSFileCoordinator alloc] initWithFilePresenter:nil];
        __block NSUInteger removed = 0;
        __block NSString *issue = nil;
        for (EPLibraryFile *file in files) {
            NSError *coordination = nil;
            [coordinator coordinateWritingItemAtURL:file.url options:NSFileCoordinatorWritingForDeleting error:&coordination
                byAccessor:^(NSURL *url) {
                    EPLibraryFile *current = [[EPLibraryFile alloc] initWithURL:url];
                    if (![current.revision isEqual:file.revision] || ![url isEqual:file.url]) {
                        issue = @"记录已变化，请重新选择";
                        return;
                    }
                    NSError *error = nil;
                    if (![NSFileManager.defaultManager removeItemAtURL:url error:&error]) issue = error.localizedDescription;
                    else removed++;
                }];
            if (coordination) issue = coordination.localizedDescription;
            if (issue) break;
        }
        dispatch_async(dispatch_get_main_queue(),^{
            [self setBusyTitle:nil];
            if (self->_selecting && !issue) [self toggleSelection];
            [self reload];
            if (issue) alert(self,[NSString stringWithFormat:@"已移除 %lu 份。%@",(unsigned long)removed,issue]);
        });
    });
}
- (UISwipeActionsConfiguration *)tableView:(UITableView *)table trailingSwipeActionsConfigurationForRowAtIndexPath:(NSIndexPath *)path {
    (void)table;
    if (_busy || _selecting || path.section != 1) return nil;
    EPLibraryFile *file = _shown[path.row];
    UIContextualAction *remove = [UIContextualAction contextualActionWithStyle:UIContextualActionStyleDestructive
        title:@"移除" handler:^(UIContextualAction *action, UIView *source, void (^complete)(BOOL)) {
            (void)action; (void)source;
            complete(NO);
            [self confirmRemoval:@[file]];
        }];
    UISwipeActionsConfiguration *options = [UISwipeActionsConfiguration configurationWithActions:@[remove]];
    options.performsFirstActionWithFullSwipe = NO;
    return options;
}
- (void)shareSelected {
    if (_busy || !_chosen.count || self.presentedViewController) return;
    [_search resignFirstResponder];
    NSArray<EPLibraryFile *> *selection = self.selectedFiles;
    if (selection.count != _chosen.count) { alert(self,@"记录列表已变化，请重新选择"); return; }
    [self setBusyTitle:@"正在检查所选文件"];
    dispatch_async(libraryIO(),^{
        NSMutableArray *urls = [NSMutableArray array];
        for (EPLibraryFile *file in selection) {
            if (!file.isCurrent) break;
            [urls addObject:file.url];
        }
        dispatch_async(dispatch_get_main_queue(),^{
            [self setBusyTitle:nil];
            if (self.navigationController.topViewController != self) return;
            if (urls.count != selection.count) {
                [self reload];
                alert(self,@"所选文件已变化，请重新选择");
                return;
            }
            UIActivityViewController *sheet = [[UIActivityViewController alloc] initWithActivityItems:urls.copy applicationActivities:nil];
            sheet.popoverPresentationController.barButtonItem = self->_shareButton;
            __weak EPLibrary *weak = self;
            sheet.completionWithItemsHandler = ^(UIActivityType type, BOOL completed, NSArray *items, NSError *error) {
                (void)type; (void)items;
                dispatch_async(dispatch_get_main_queue(),^{
                    EPLibrary *owner = weak;
                    if (!owner || owner.navigationController.topViewController != owner) return;
                    if (error) alert(owner,error.localizedDescription);
                    else if (completed && owner->_selecting) [owner toggleSelection];
                });
            };
            [self presentViewController:sheet animated:YES completion:nil];
        });
    });
}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    UITableViewCell *cell = [table dequeueReusableCellWithIdentifier:@"file" forIndexPath:path];
    UIListContentConfiguration *c = [UIListContentConfiguration subtitleCellConfiguration];
    BOOL remote = path.section == 0;
    NSString *source, *identifier;
    NSNumber *bytes = nil;
    NSMutableArray *lines = [NSMutableArray array];
    cell.accessoryView = nil;
    cell.accessoryType = UITableViewCellAccessoryDisclosureIndicator;
    cell.accessibilityCustomActions = nil;
    cell.accessibilityTraits = UIAccessibilityTraitButton;
    if (remote) {
        NSDictionary *item = _remote[path.row];
        source = @"本机服务";
        identifier = item[@"id"];
        bytes = item[@"size"];
        c.image = [UIImage systemImageNamed:@"internaldrive"];
        NSDate *date = [NSDate dateWithTimeIntervalSince1970:[item[@"date"] doubleValue]];
        c.text = [@"更新于 " stringByAppendingString:localDate(date)];
    } else {
        EPLibraryFile *file = _shown[path.row];
        EPLibrarySummary *summary = file.summary;
        NSURL *url = file.url;
        NSString *name = url.URLByDeletingPathExtension.lastPathComponent;
        NSString *suffix = name.length > 37 ? [name substringFromIndex:name.length-36] : nil;
        BOOL generated = ([name hasPrefix:@"Performance-"] || [name hasPrefix:@"导入-"]) &&
            suffix && [name characterAtIndex:name.length-37] == '-' && [[NSUUID alloc] initWithUUIDString:suffix];
        identifier = generated ? suffix : name;
        BOOL retrieved = file.serviceID && downloadedRecordingStart([name substringToIndex:name.length-37]);
        source = retrieved ? @"已取回的录制" : @"本地录制";
        bytes = @(file.bytes);
        NSUInteger position = [_chosen indexOfObject:file.revision];
        BOOL selected = position != NSNotFound;
        c.image = [UIImage systemImageNamed:_selecting ? (selected ? @"checkmark.circle.fill" : @"circle") : @"waveform.path.ecg.rectangle"];
        if (selected) cell.accessibilityTraits |= UIAccessibilityTraitSelected;
        if (_selecting) cell.accessoryType = UITableViewCellAccessoryNone;
        c.text = [@"文件更新于 " stringByAppendingString:localDate(file.modified)];
        if (!summary) [lines addObject:_indexing ? @"等待读取摘要" : @"摘要未读取"];
        else if (summary.failure) [lines addObject:summary.failure];
        else {
            NSString *appKey = _filter ?: summary.appKey;
            if (!_filter && _search.text.length) {
                NSString *query = [_search.text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
                for (NSString *key in summary.apps) {
                    if ([summary.apps[key] localizedStandardContainsString:query] || [key localizedStandardContainsString:query]) {
                        appKey = key;
                        break;
                    }
                }
            }
            NSString *app = appKey ? summary.apps[appKey] : @"无前台样本";
            if (!_selecting && [appKey hasPrefix:@"bundle:"]) {
                c.image = EPProcessIcon(@{@"bundle":[appKey substringFromIndex:7]});
                c.imageProperties.maximumSize = CGSizeMake(38,38);
            }
            if (summary.apps.count > 1) app = [NSString stringWithFormat:@"%@ 等 %lu 项",app,(unsigned long)summary.apps.count];
            c.text = [NSString stringWithFormat:@"%@    ·    %@",app,summary.duration];
            if (summary.readings.length) [lines addObject:summary.readings];
            [lines addObject:localDate(summary.started)];
            if (summary.device.length) [lines addObject:summary.device];
            NSString *note = [NSUserDefaults.standardUserDefaults stringForKey:file.noteKey];
            if (note.length) [lines insertObject:note atIndex:0];
            if (!_selecting) {
                __weak EPLibrary *weak = self;
                UIAction *edit = [UIAction actionWithHandler:^(UIAction *action) {
                    (void)action;
                    [weak editNote:file];
                }];
                UIButton *pencil = [UIButton buttonWithType:UIButtonTypeSystem primaryAction:edit];
                [pencil setImage:[UIImage systemImageNamed:@"square.and.pencil"] forState:UIControlStateNormal];
                pencil.frame = CGRectMake(0,0,44,44);
                pencil.accessibilityLabel = @"编辑备注";
                pencil.accessibilityIdentifier = [@"library.note." stringByAppendingString:identifier];
                cell.accessoryView = pencil;
                cell.accessibilityCustomActions = @[[[UIAccessibilityCustomAction alloc] initWithName:@"编辑备注" actionHandler:^BOOL(UIAccessibilityCustomAction *action) {
                    (void)action;
                    [weak editNote:file];
                    return YES;
                }]];
            }
        }
        if (selected) {
            NSString *role = _chosen.count > 2 ? [NSString stringWithFormat:@"已选 %lu",(unsigned long)position+1] :
                (position == 0 ? @"当前录制" : @"对照录制");
            c.text = [NSString stringWithFormat:@"%@    ·    %@",role,c.text];
            c.textProperties.color = position == 0 ? EPTheme.accent : EPTheme.good;
        }
    }
    NSString *size = bytes ? EPBytes(bytes.unsignedLongLongValue) : @"大小不可用";
    NSString *caption = [[NSUUID alloc] initWithUUIDString:identifier] ? [identifier substringToIndex:8] : identifier;
    [lines addObject:[NSString stringWithFormat:@"%@    %@",size,caption]];
    c.textProperties.numberOfLines = 0;
    c.secondaryText = [lines componentsJoinedByString:@"\n"];
    c.secondaryTextProperties.numberOfLines = 0;
    c.secondaryTextProperties.color = EPTheme.subtext;
    cell.contentConfiguration = c;
    cell.backgroundColor = EPTheme.card;
    cell.isAccessibilityElement = YES;
    cell.contentView.accessibilityElementsHidden = YES;
    cell.accessibilityIdentifier = [NSString stringWithFormat:@"recording.%@.%@",remote ? @"service" : @"local",identifier];
    cell.accessibilityLabel = [NSString stringWithFormat:@"%@，%@，%@",source,c.text,c.secondaryText];
    cell.accessibilityValue = identifier;
    cell.accessibilityHint = _selecting ? @"切换选择，可分享或对比" : remote ? @"取回并校验后打开回看" : @"打开录制回看";
    return cell;
}
- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)path {
    [table deselectRowAtIndexPath:path animated:YES];
    if (_busy) return;
    [_search resignFirstResponder];
    if (_selecting) {
        if (path.section != 1) return;
        NSString *key = _shown[path.row].revision;
        if ([_chosen containsObject:key]) [_chosen removeObject:key];
        else [_chosen addObject:key];
        [self updateControls];
        [table reloadData];
        return;
    }
    if (path.section == 0) {
        [self retrieve:_remote[path.row]];
        return;
    }
    EPLibraryFile *file = _shown[path.row];
    [self open:file.url importing:NO expectedRevision:file.revision];
}
- (void)retrieve:(NSDictionary *)item {
    [self setBusyTitle:@"正在取回并校验"];
    dispatch_async(libraryIO(),^{
        NSError *error = nil;
        NSURL *url = [EPClient retrieve:item error:&error];
        dispatch_async(dispatch_get_main_queue(),^{
            [self setBusyTitle:nil];
            if (self.navigationController.topViewController != self) return;
            if (!url) { alert(self,error.localizedDescription); return; }
            [self open:url importing:NO];
        });
    });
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
    [self open:url importing:importing expectedRevision:nil];
}
- (void)open:(NSURL *)url importing:(BOOL)importing expectedRevision:(NSString *)revision {
    if (_busy) return;
    if (!url.isFileURL || ![url.pathExtension.lowercaseString isEqual:EPRecordFileExtension] ||
        [url.lastPathComponent isEqual:_active] || [url.lastPathComponent.stringByDeletingPathExtension isEqual:_active]) {
        alert(self,@"请选择已结束的 .elishperf 文件"); return;
    }
    [self setBusyTitle:@"正在校验记录"];
    dispatch_async(libraryIO(),^{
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
            EPLibraryFile *file = [[EPLibraryFile alloc] initWithURL:source];
            if (!file || (revision && ![revision isEqual:file.revision])) { failure = @"记录已变化，请刷新后重试"; return; }
            result = [[EPRecording alloc] initWithURL:source];
            if (result.failure) return;
            if (!file.isCurrent) { failure = @"记录已变化，请重新打开"; return; }
            if (!importing) {
                [EPLibraryFile cacheRecording:result forFile:file];
                return;
            }
            NSString *name = [NSString stringWithFormat:@"导入-%@.elishperf",NSUUID.UUID.UUIDString];
            NSURL *dest = [EPDirectory() URLByAppendingPathComponent:name];
            NSFileManager *fm = NSFileManager.defaultManager;
            if (![fm createDirectoryAtURL:EPDirectory() withIntermediateDirectories:YES attributes:nil error:&error] ||
                ![fm copyItemAtURL:source toURL:dest error:&error]) { failure = error.localizedDescription; return; }
            file = [[EPLibraryFile alloc] initWithURL:dest];
            result = [[EPRecording alloc] initWithURL:dest];
            if (!file.isCurrent) { failure = @"导入的记录已变化"; return; }
            [EPLibraryFile cacheRecording:result forFile:file];
        }];
        if (scoped) [url stopAccessingSecurityScopedResource];
        dispatch_async(dispatch_get_main_queue(),^{
            [self setBusyTitle:nil];
            if (self.navigationController.topViewController != self) return;
            NSString *message = coordError.localizedDescription ?: failure ?: result.failure;
            if (message || !result) { [self reload]; alert(self,message ?: @"无法读取记录"); return; }
            EPReplay *replay = [EPReplay new];
            replay.recording = result;
            [self.navigationController pushViewController:replay animated:YES];
        });
    });
}
@end

static NSDictionary *homeActions(void) {
    return @{@"processes":@[@"进程",@"list.bullet.rectangle"],@"records":@[@"录制记录",@"clock.arrow.circlepath"],
             @"touch":@[@"触控测试",@"hand.tap"],@"hud":@[@"悬浮窗设置",@"pip"],@"power":@[@"电池统计",@"battery.75percent"],
             @"hardware":@[@"硬件监测",@"cpu"],@"trends":@[@"实时趋势",@"chart.xyaxis.line"]};
}

@interface EPDashboard : EPPage <UIScrollViewDelegate,UIGestureRecognizerDelegate>
@property(nonatomic,strong) EPClient *client;
@property(nonatomic) BOOL foreground;
- (void)openURL:(NSURL *)url;
- (BOOL)openAction:(NSString *)key;
@end

@implementation EPDashboard {
    UILabel *_target,*_status,*_progress,*_caption,*_battery,*_system,*_touch;
    EPStatTile *_fps,*_slow,*_appCPU,*_intervalTile;
    EPOverview *_overview;
    EPSectionPicker *_picker;
    EPGlass *_dock;
    UIStackView *_summary,*_overviewPage,*_trends,*_footer,*_titleRow,*_graphs;
    EPProcessList *_processPage;
    EPPowerController *_power;
    EPResources *_resources;
    EPHUDSettings *_hudSettings;
    EPLineChart *_cpuChart,*_gpuChart;
    CAGradientLayer *_sky;
    UIButton *_record,*_floating,*_resume;
    NSDictionary *_state,*_deferred;
    BOOL _pending, _desired, _scrolling;
    NSInteger _interval, _minutes;
    NSArray<NSString *> *_shortcuts;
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
    _power = [EPPowerController new];
    _resources = [EPResources new];
    _hudSettings = [[EPHUDSettings alloc] initWithClient:_client];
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
    _appCPU = [[EPStatTile alloc] initWithCaption:@"前台 CPU 占用"];
    _intervalTile = [[EPStatTile alloc] initWithCaption:@"最长帧间隔"];
    _summary = group(@[group(@[_fps,_slow],YES),group(@[_intervalTile,_appCPU],YES)],YES);
    [self.body addArrangedSubview:_summary];
    _overview = [EPOverview new];
    _overview.showMetric = ^(NSString *key) { [weak showResources:key]; };
    _overview.showProcesses = ^(NSDictionary *row){
        EPDashboard *owner = weak;
        if (!owner) return;
        [owner showPage:2];
        if (row) [owner->_processPage focusProcess:row];
    };
    EPCard *battery = card(@"电池   ·   净功率",@[_battery]);
    EPCard *device = card(@"设备",@[_system]);
    [battery addGestureRecognizer:[[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(showPower)]];
    [device addGestureRecognizer:[[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(diagnostics)]];
    _footer = group(@[battery,device],YES);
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
    for (EPLineChart *chart in @[self.chart,_cpuChart,_gpuChart]) {
        chart.inspect = ^(NSUInteger index){ [weak inspectPoint:index]; };
    }
    _resume = button(@"返回实时",@"play.fill",self,@selector(resumeTrends),NO);
    _resume.hidden = YES;
    _graphs = group(@[card(@"CPU 负载",@[_cpuChart]),card(@"GPU 负载",@[_gpuChart])],YES);
    _trends = group(@[card(@"最近一分钟",@[group(@[self.metric,_resume],YES),self.chart,_caption]),_graphs,
                      card(@"触摸与帧间隔",@[_touch,label(EPRule,14,EPTheme.subtext)])],NO);
    _processPage = [[EPProcessList alloc] initWithFrame:self.view.bounds];
    _processPage.presentDetail = ^(UIViewController *detail){ [weak presentViewController:detail animated:YES completion:nil]; };
    _processPage.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    _processPage.hidden = YES;
    [self.view insertSubview:_processPage belowSubview:_dock];
    [self.body addArrangedSubview:_overviewPage];
    for (NSNumber *direction in @[@(UISwipeGestureRecognizerDirectionLeft),@(UISwipeGestureRecognizerDirectionRight)]) {
        UISwipeGestureRecognizer *swipe = [[UISwipeGestureRecognizer alloc] initWithTarget:self action:@selector(pageSwipe:)];
        swipe.direction = direction.unsignedIntegerValue;
        swipe.delegate = self;
        [self.scroll addGestureRecognizer:swipe];
    }
    UIPanGestureRecognizer *listSwipe = [[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(leaveProcessList:)];
    listSwipe.delegate = self;
    [_processPage.table addGestureRecognizer:listSwipe];
    NSInteger selection = [NSUserDefaults.standardUserDefaults objectForKey:@"poll"] ?
        [NSUserDefaults.standardUserDefaults integerForKey:@"poll"] : 1;
    _interval = MIN(3,MAX(0,selection));
    _shortcuts = [NSUserDefaults.standardUserDefaults stringArrayForKey:@"shortcuts"] ?: @[@"processes",@"records",@"touch",@"hud"];
    [self publishShortcuts];
    [self interval];
    _client.update = ^(NSDictionary *state){ [weak receive:state]; };
}
- (void)receive:(NSDictionary *)state {
    for (NSDictionary *sample in state[@"batch"]) {
        [_power updateSample:sample];
        [_resources updateSample:sample];
    }
    if (self.navigationController.topViewController == _hudSettings) [_hudSettings updateState:state];
    [self refresh:state];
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
- (BOOL)gestureRecognizerShouldBegin:(UIGestureRecognizer *)gesture {
    if (gesture.view != _processPage.table || ![gesture isKindOfClass:UIPanGestureRecognizer.class]) return YES;
    CGPoint speed = [(UIPanGestureRecognizer *)gesture velocityInView:gesture.view];
    return speed.x > fabs(speed.y)*1.4;
}
- (void)leaveProcessList:(UIPanGestureRecognizer *)gesture {
    if (gesture.state != UIGestureRecognizerStateEnded) return;
    CGFloat dx = [gesture translationInView:gesture.view].x;
    CGFloat velocity = [gesture velocityInView:gesture.view].x;
    if (dx > 64 || (dx > 20 && velocity > 450)) [self showPage:1];
}
- (BOOL)gestureRecognizer:(UIGestureRecognizer *)gesture shouldReceiveTouch:(UITouch *)touch {
    (void)gesture;
    for (UIView *view = touch.view;view;view = view.superview) if ([view isKindOfClass:EPLineChart.class]) return NO;
    return YES;
}
- (void)showResources:(NSString *)key {
    [_resources selectMetric:key];
    [self.navigationController pushViewController:_resources animated:YES];
}
- (void)showPower {
    [self.navigationController pushViewController:_power animated:YES];
}
- (void)showHUDSettings {
    [_hudSettings updateState:_state];
    [self.navigationController pushViewController:_hudSettings animated:YES];
}
- (void)showPage:(NSInteger)index {
    NSInteger prior = _picker.selected;
    if (index==prior) return;
    NSArray *pages = @[_overviewPage,_trends,_processPage];
    if (prior != 2) [pages[prior] removeFromSuperview];
    UIView *content = pages[index];
    self.scroll.hidden = index == 2;
    if (prior == 2) [_processPage endEditing:YES];
    _processPage.hidden = index != 2;
    _dock.hidden = index == 2;
    if (index != 2) [self.body addArrangedSubview:content];
    _picker.selected = index;
    _picker.fixedBackground = index == 2;
    [_client setProcessesVisible:index != 1];
    _target.text = @[@"性能概览",@"实时趋势",@"进程"][index];
    [self setScrolling:NO];
    [self refresh:_deferred ?: _state];
    [self.view layoutIfNeeded];
    UIScrollView *container = index == 2 ? _processPage.table : self.scroll;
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
    [_client setProcessesVisible:_picker.selected != 1];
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
    [self applyDeferred];
}
- (void)applyDeferred {
    if (_deferred) [self refresh:_deferred];
}
- (BOOL)liveViewVisible {
    UIViewController *visible = self.navigationController.topViewController;
    return visible == self || visible == _power || visible == _resources || visible == _hudSettings || visible == _library;
}
- (void)viewDidDisappear:(BOOL)animated {
    [super viewDidDisappear:animated];
    [self setScrolling:NO];
    _deferred = nil;
    [_client setProcessesVisible:NO];
    [_client setEnabled:_foreground && [self liveViewVisible]];
}
- (void)setForeground:(BOOL)foreground {
    _foreground = foreground;
    [_client setEnabled:foreground && [self liveViewVisible]];
}
- (void)publishShortcuts {
    NSMutableArray *actions = [NSMutableArray array];
    NSDictionary *available = homeActions();
    for (NSString *key in _shortcuts) {
        NSArray *entry = available[key];
        if (!entry) continue;
        UIApplicationShortcutIcon *icon = [UIApplicationShortcutIcon iconWithSystemImageName:entry[1]];
        [actions addObject:[[UIApplicationShortcutItem alloc] initWithType:key localizedTitle:entry[0]
            localizedSubtitle:nil icon:icon userInfo:nil]];
    }
    UIApplication.sharedApplication.shortcutItems = actions;
}
- (BOOL)openAction:(NSString *)key {
    if (!homeActions()[key] || self.navigationController.presentedViewController) return NO;
    [self.navigationController popToRootViewControllerAnimated:NO];
    if ([key isEqual:@"processes"]) [self showPage:2];
    if ([key isEqual:@"trends"]) [self showPage:1];
    if ([key isEqual:@"records"]) [self history];
    if ([key isEqual:@"hud"]) [self showHUDSettings];
    if ([key isEqual:@"hardware"]) [self showResources:@"cpu_pct"];
    if ([key isEqual:@"power"]) [self showPower];
    if ([key isEqual:@"touch"]) [self.navigationController pushViewController:[EPInputBench new] animated:NO];
    return YES;
}
- (UIMenu *)shortcutMenu {
    NSMutableArray *items = [NSMutableArray array];
    NSDictionary *available = homeActions();
    __weak EPDashboard *weak = self;
    for (NSString *key in [available.allKeys sortedArrayUsingSelector:@selector(compare:)]) {
        NSArray *entry = available[key];
        BOOL selected = [_shortcuts containsObject:key];
        UIAction *item = [UIAction actionWithTitle:entry[0] image:[UIImage systemImageNamed:entry[1]] identifier:nil handler:^(UIAction *action) {
            (void)action;
            EPDashboard *owner = weak;
            if (!owner) return;
            NSMutableArray *chosen = owner->_shortcuts.mutableCopy;
            if (selected) [chosen removeObject:key];
            else if (chosen.count < 4) [chosen addObject:key];
            owner->_shortcuts = chosen.copy;
            [NSUserDefaults.standardUserDefaults setObject:chosen forKey:@"shortcuts"];
            [owner publishShortcuts];
            [owner interval];
        }];
        if (selected) item.state = UIMenuElementStateOn;
        else if (_shortcuts.count >= 4) item.attributes = UIMenuElementAttributesDisabled;
        [items addObject:item];
    }
    return [UIMenu menuWithTitle:[NSString stringWithFormat:@"桌面快捷操作  %lu/4",(unsigned long)_shortcuts.count]
        image:[UIImage systemImageNamed:@"square.grid.2x2"] identifier:nil options:0 children:items];
}
- (void)updateHUDMenu:(UIAction *)settings {
    NSMutableArray *items = [NSMutableArray array];
    NSDictionary *options = _state[@"hud"][@"options"];
    __weak EPDashboard *weak = self;
    for (NSArray *mode in @[@[@"fps",@"精简帧率",@"speedometer"],@[@"dashboard",@"完整仪表",@"gauge.with.dots.needle.50percent"],
                            @[@"threads",@"前台线程",@"list.bullet.rectangle"],@[@"thermal",@"温度监测",@"thermometer.medium"],
                            @[@"processes",@"进程排行",@"list.number"]]) {
        UIAction *item = [UIAction actionWithTitle:mode[1] image:[UIImage systemImageNamed:mode[2]] identifier:nil handler:^(UIAction *action) {
            (void)action;
            EPDashboard *owner = weak;
            if (!owner) return;
            NSMutableDictionary *next = [owner->_state[@"hud"][@"options"] mutableCopy];
            if (!next) return;
            next[@"mode"] = mode[0];
            [owner.client configureHUD:next];
        }];
        if ([options[@"mode"] isEqual:mode[0]]) item.state = UIMenuElementStateOn;
        [items addObject:item];
    }
    [items addObject:settings];
    _floating.menu = [UIMenu menuWithChildren:items];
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
    UIAction *display = [UIAction actionWithTitle:@"显示与触控测试" image:[UIImage systemImageNamed:@"display"] identifier:nil handler:^(UIAction *action) {
        (void)action;
        [weak diagnostics];
    }];
    UIAction *install = [UIAction actionWithTitle:@"安装 IPA" image:[UIImage systemImageNamed:@"square.and.arrow.down"] identifier:nil handler:^(UIAction *action) {
        (void)action;
        [weak.navigationController pushViewController:[EPApplicationInstallController new] animated:YES];
    }];
    UIAction *details = [UIAction actionWithTitle:@"采样详情" image:[UIImage systemImageNamed:@"doc.text.magnifyingglass"] identifier:nil handler:^(UIAction *action) {
        (void)action;
        [weak sampleDetails];
    }];
    UIAction *power = [UIAction actionWithTitle:@"电池统计" image:[UIImage systemImageNamed:@"battery.75percent"] identifier:nil handler:^(UIAction *action) {
        (void)action;
        [weak showPower];
    }];
    UIAction *resources = [UIAction actionWithTitle:@"硬件监测" image:[UIImage systemImageNamed:@"cpu"] identifier:nil handler:^(UIAction *action) {
        (void)action;
        [weak showResources:@"cpu_pct"];
    }];
    UIAction *hud = [UIAction actionWithTitle:@"悬浮窗设置" image:[UIImage systemImageNamed:@"pip"] identifier:nil handler:^(UIAction *action) {
        (void)action;
        [weak showHUDSettings];
    }];
    [self updateHUDMenu:hud];
    NSArray *timers = durationActions(_minutes, ^(NSInteger minutes) {
        EPDashboard *owner = weak;
        if (!owner) return;
        owner->_minutes = minutes;
        [owner interval];
        [owner refresh:owner->_state];
    });
    UIMenu *duration = [UIMenu menuWithTitle:@"录制时长" image:[UIImage systemImageNamed:@"timer"] identifier:nil options:0 children:timers];
    _record.menu = [_state[@"recording"] boolValue] ? nil : [UIMenu menuWithChildren:timers];
    UIMenu *menu = [UIMenu menuWithTitle:@"界面刷新间隔" image:[UIImage systemImageNamed:@"clock"] identifier:nil options:0 children:options];
    self.navigationItem.leftBarButtonItem.menu = [UIMenu menuWithChildren:@[hud,duration,menu,resources,power,display,details,install,[self shortcutMenu]]];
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
    NSMutableString *report = [EPLiveDetails(_state[@"sample"]) mutableCopy];
    NSArray *series = _state[@"series"];
    if (series.count) [report appendString:@"\n最近一分钟的前台记录    按开机时间显示\n"];
    NSDictionary *previous = nil;
    for (NSDictionary *point in series) {
        NSString *change = EPForegroundChange(previous,point);
        if (change) [report appendFormat:@"%@    %@    %@    PID %@    %@ / %@\n",when(point),change,point[@"target"],
                     point[@"pid"] ?: @"—",point[@"foreground_source"] ?: @"—",point[@"pid_source"] ?: @"—"];
        previous = point;
    }
    text.text = report;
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
    [_client record:_desired minutes:_minutes];
}
- (void)history { [self openURL:nil]; }
- (void)openURL:(NSURL *)url {
    [self.navigationController popToRootViewControllerAnimated:NO];
    EPLibrary *vc = [EPLibrary new];
    _library = vc;
    vc.client = _client;
    [vc updateRecording:_state];
    [self.navigationController pushViewController:vc animated:url == nil];
    if (url) [vc open:url importing:YES];
}
- (void)refresh:(NSDictionary *)state {
    if (!state) return;
    BOOL rec = [state[@"recording"] boolValue], online = [state[@"online"] boolValue];
    if (self.navigationController.topViewController == _library) [_library updateRecording:state];
    if (!_foreground || self.navigationController.topViewController != self) return;
    BOOL recordChanged = ![state[@"recording"] isEqual:_state[@"recording"]];
    NSDictionary *hud = state[@"hud"];
    BOOL enabled = [hud[@"enabled"] boolValue];
    BOOL hudChanged = enabled != [_state[@"hud"][@"enabled"] boolValue];
    BOOL modeChanged = hud[@"options"] && ![hud[@"options"] isEqual:_state[@"hud"][@"options"]];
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
    if (recordChanged || modeChanged) [self interval];
    if (recordChanged) {
        UIButtonConfiguration *config = _record.configuration;
        config.title = rec ? @"停止录制" : @"开始录制";
        config.image = [UIImage systemImageNamed:rec ? @"stop.circle" : @"record.circle"];
        config.baseBackgroundColor = rec ? [UIColor colorWithRed:.76 green:.17 blue:.23 alpha:1] : [UIColor colorWithRed:.06 green:.38 blue:.84 alpha:1];
        _record.configuration = config;
    }
    if (_picker.selected == 2) {
        [_processPage updateProcesses:state[@"processes"] error:state[@"processError"]];
        return;
    }
    NSDictionary *s = state[@"sample"], *p = online ? [state[@"series"] lastObject] : nil;
    BOOL idle = online && [p[@"idle"] boolValue];
    NSString *process = [s[@"bundle"] isEqual:@"local.elish.Performance"] ? @"帧率监测" : EPForeground(s);
    _status.text = online ? [NSString stringWithFormat:@"%@    ·    %@",process,EPMetric(s,@"hz",0,@" Hz")] : state[@"message"];
    _status.textColor = online ? EPTheme.subtext : EPTheme.orange;
    _progress.textColor = [state[@"error"] length] || hudError.length ? EPTheme.bad : EPTheme.text;
    if ([state[@"error"] length]) _progress.text = state[@"error"];
    else if (hudError.length) _progress.text = hudError;
    else if (rec) {
        uint64_t end = [state[@"stop_us"] unsignedLongLongValue], now = EPUptime();
        NSString *timer = end ? [@"剩余  " stringByAppendingString:EPDuration((end-MIN(end,now))/1e6)] :
            [@"录制中  " stringByAppendingString:EPDuration([state[@"elapsed"] doubleValue])];
        _progress.text = [NSString stringWithFormat:@"%@   %@\n%@ 个样本   丢失 %@",timer,
            EPBytes([state[@"bytes"] unsignedLongLongValue]),state[@"count"],state[@"lost"]];
    }
    else if (enabled && ([hud[@"pending"] boolValue] || [hud[@"hidden"] boolValue])) _progress.text = _floating.accessibilityValue;
    else if (_minutes && online) _progress.text = [NSString stringWithFormat:@"录制时长  %ld 分钟",(long)_minutes];
    else _progress.text = [state[@"saved"] length] ? @"已保存到录制记录" : state[@"message"];
    [_fps setValue:p[@"fps"] ? EPMetric(p,@"fps",1,@"") : @"—" detail:idle ? @"画面静止" : EPSource(s) tint:EPTheme.good];
    [_slow setValue:p[@"jank"] ? EPMetricInt(p,@"jank",@"") : @"—"
             detail:p[@"missed"] ? [@"错过刷新  " stringByAppendingString:EPMetricInt(p,@"missed",@"")] : @"等待连续帧" tint:EPTheme.orange];
    NSString *period = [s[@"hz"] integerValue] ? [NSString stringWithFormat:@"刷新周期  %.2f ms",1000./[s[@"hz"] doubleValue]] : @"等待采样";
    [_intervalTile setValue:p[@"frame_ms"] ? EPMetric(p,@"frame_ms",2,@" ms") : @"—" detail:period tint:EPTheme.text];
    [_appCPU setValue:s[@"app_cpu_pct"] ? EPMetric(s,@"app_cpu_pct",1,@"%") : @"—" detail:online ? @"单核 100%" : @"等待采样" tint:EPTheme.text];
    if (_picker.selected == 0) {
        [_overview updateSample:s series:online ? state[@"series"] : @[] history:state[@"coreHistory"] processes:state[@"leaders"]];
        _system.text = [NSString stringWithFormat:@"iPadOS %@    ·    运行 %@",UIDevice.currentDevice.systemVersion,EPDuration(NSProcessInfo.processInfo.systemUptime)];
        if (s[@"battery_pct"]) {
            _battery.text = [NSString stringWithFormat:@"%@   ·   %.2f V   ·   %.1f °C   ·   %+.2f W",EPMetric(s,@"battery_pct",0,@"%"),
                [s[@"battery_voltage_mv"] doubleValue]/1000,[s[@"battery_temp_c"] doubleValue],[s[@"battery_power_mw"] doubleValue]/1000];
        } else _battery.text = @"等待电池读数";
    } else if (_resume.hidden) {
        self.chart.points = online ? state[@"series"] : @[];
        _cpuChart.points = _gpuChart.points = self.chart.points;
        [self metricChanged];
        _touch.text = [NSString stringWithFormat:@"触摸中断 %@ 次    触点上报失败 %@ 次",EPMetricInt(s[@"touch"],@"irq",@""),EPMetricInt(s[@"touch"],@"hid_errors",@"")];
    }
}
- (void)inspectPoint:(NSUInteger)index {
    if (index >= self.chart.points.count) return;
    _resume.hidden = NO;
    self.chart.cursor = _cpuChart.cursor = _gpuChart.cursor = index;
    [self metricChanged];
}
- (void)resumeTrends {
    _resume.hidden = YES;
    self.chart.cursor = _cpuChart.cursor = _gpuChart.cursor = -1;
    [self refresh:_state];
}
- (void)metricChanged {
    if (self.chart.cursor >= 0 && self.chart.cursor < (NSInteger)self.chart.points.count) {
        NSDictionary *p = self.chart.points[self.chart.cursor];
        _caption.text = [NSString stringWithFormat:@"%@    ·    %@    ·    %@    ·    %@\nCPU %@    GPU %@    芯片 %@    放电功率 %@",
            when(p),p[@"target"],p[@"source"],EPReading(p,self.chart.metric,[@" " stringByAppendingString:self.chart.unit]),
            EPReading(p,@"cpu_pct",@"%"),EPReading(p,@"gpu_pct",@"%"),EPReading(p,@"temp_c",@" °C"),EPReading(p,@"power_mw",@" mW")];
        return;
    }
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
    else if (options.shortcutItem) [_dashboard openAction:options.shortcutItem.type];
}
- (void)windowScene:(UIWindowScene *)scene performActionForShortcutItem:(UIApplicationShortcutItem *)shortcutItem
    completionHandler:(void (^)(BOOL))completionHandler {
    (void)scene;
    completionHandler([_dashboard openAction:shortcutItem.type]);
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
