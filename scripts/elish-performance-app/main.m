#import "EP.h"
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
    config.image = [UIImage systemImageNamed:icon];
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
    double t = [p[@"x"] doubleValue];
    return [NSString stringWithFormat:@"%@.%03ld",EPDuration(floor(t)),(long)floor(fmod(t,1)*1000)];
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
             @[@"进程 CPU",@"app_cpu_pct",@"%"],@[@"CPU cycles",@"cycles",@"cycles"],
             @[@"最高核心频率",@"core_mhz",@"MHz"],@[@"最高线程负载",@"thread_pct",@"%"],
             @[@"GPU 负载",@"gpu_pct",@"%"],@[@"GPU 频率",@"gpu_mhz",@"MHz"],@[@"常驻内存",@"rss_mb",@"MB"],
             @[@"芯片温度",@"temp_c",@"°C"],@[@"功耗",@"power_mw",@"mW"]];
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

@implementation EPReplay {
    UILabel *_summary,*_readout,*_detail,*_range,*_slow;
    UIButton *_back,*_next;
    UIButton *_previousEvents,*_nextEvents,*_eventPageButton;
    UIStackView *_eventPager,*_eventBody;
    NSRange _eventRange;
    UITableView *_table;
    NSUInteger _requested;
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
    _back = button(@"上一段",@"chevron.left",self,@selector(change:),NO);
    _next = button(@"下一段",@"chevron.right",self,@selector(change:),NO);
    _previousEvents = button(@"上一页",@"chevron.left",self,@selector(changeEvents:),NO);
    _nextEvents = button(@"下一页",@"chevron.right",self,@selector(changeEvents:),NO);
    _eventPageButton = button(@"",@"number",self,@selector(jumpToEvents),NO);
    _previousEvents.accessibilityLabel = @"卡顿帧上一页";
    _nextEvents.accessibilityLabel = @"卡顿帧下一页";
    _eventPageButton.accessibilityLabel = @"跳转到卡顿帧页码";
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
    _eventBody = group(@[_slow,_table,label(EPRule,13,EPTheme.subtext)],NO);
    self.columns = group(@[group(@[
        card(@"时间轴   /   拖动曲线查看样本",@[self.metric,self.chart,_readout,group(@[_back,_range,_next],YES)]),
        card(@"卡顿帧   /   点击定位",@[_eventBody])],NO),
        card(@"所选样本   /   核心与线程",@[_detail])],NO);
    UIButton *report = button(@"分享分析报告",@"doc.text",self,@selector(report:),NO);
    [self.body addArrangedSubview:card(@"录制报告",@[_summary,report])];
    [self.body addArrangedSubview:self.columns];
    [self refresh];
}
- (void)refresh {
    NSDictionary *s = _recording.summary;
    NSMutableArray *averages = [NSMutableArray array];
    for (NSString *source in s[@"mean_fps"]) [averages addObject:[NSString stringWithFormat:@"%@  %.1f FPS",source,
        [s[@"mean_fps"][source] doubleValue]]];
    NSString *start = recordingTime(_recording.header[@"session"][@"started_utc"]);
    NSString *end = _recording.footer ? [@"    结束 " stringByAppendingString:recordingTime(_recording.footer[@"ended_utc"])] : @"";
    _summary.text = [NSString stringWithFormat:@"开始 %@%@    时长 %@    %@\n%@ 个样本    %@ 个分段    丢失 %@    慢帧 %@    有效区间 %@\n%@",
        start,end,EPDuration([s[@"duration_us"] doubleValue]/1e6),
        _recording.footer ? @"SHA-256 校验通过" : @"录制中断 · 仅显示完整行",
        s[@"samples"],s[@"segments"],s[@"lost"],EPMetricInt(s,@"slow",@""),s[@"measured"],
        averages.count ? [@"平均帧率    " stringByAppendingString:[averages componentsJoinedByString:@"    "]] : @"平均帧率不可用"];
    if ([s[@"gaps"] unsignedIntegerValue]) _summary.text = [_summary.text stringByAppendingFormat:@"\n采样中断 %@ 次",s[@"gaps"]];
    if ([s[@"end_reason"] length]) _summary.text = [_summary.text stringByAppendingFormat:@"\n服务结束原因    %@",s[@"end_reason"]];
    _range.text = _recording.pages ? [NSString stringWithFormat:@"%lu / %lu",(unsigned long)_recording.page+1,(unsigned long)_recording.pages] : @"无样本";
    _back.enabled = _recording.page > 0;
    _next.enabled = _recording.page+1 < _recording.pages;
    self.chart.points = _recording.points;
    [self showEventPage:0];
    if (_recording.points.count) [self inspect:0];
    else _detail.text = @"没有完整样本";
}
- (NSUInteger)eventPageCount {
    return (_recording.events.count + eventsPerPage - 1) / eventsPerPage;
}
- (void)showEventPage:(NSUInteger)page {
    NSUInteger count = _recording.events.count;
    NSUInteger pages = self.eventPageCount;
    if (page && page >= pages) return;
    NSUInteger first = page * eventsPerPage;
    _eventRange = NSMakeRange(first,MIN(eventsPerPage,count-first));
    _table.hidden = count == 0;
    _previousEvents.enabled = page > 0;
    _nextEvents.enabled = page+1 < pages;
    _slow.text = count ? [NSString stringWithFormat:@"本段第 %lu–%lu 条，共 %lu 条。时间从录制开始计算。",
                          (unsigned long)first+1,(unsigned long)NSMaxRange(_eventRange),(unsigned long)count] :
                          @"本段没有可定位的慢帧";
    if (pages > 1) {
        if (!_eventPager.superview) [_eventBody insertArrangedSubview:_eventPager atIndex:1];
        UIButtonConfiguration *config = _eventPageButton.configuration;
        config.title = [NSString stringWithFormat:@"%lu / %lu",(unsigned long)page+1,(unsigned long)pages];
        _eventPageButton.configuration = config;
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
    UIAlertController *picker = [UIAlertController alertControllerWithTitle:@"跳转到卡顿帧" message:range
                                                            preferredStyle:UIAlertControllerStyleAlert];
    [picker addTextFieldWithConfigurationHandler:^(UITextField *field) {
        field.keyboardType = UIKeyboardTypeNumberPad;
        field.accessibilityLabel = @"卡顿帧页码";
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
    EPRecording *before = _recording;
    _back.enabled = _next.enabled = _eventPageButton.enabled = NO;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        EPRecording *r = [before readPage:page];
        dispatch_async(dispatch_get_main_queue(),^{
            self->_eventPageButton.enabled = YES;
            if (r.failure) {
                self->_back.enabled = before.page > 0;
                self->_next.enabled = before.page+1 < before.pages;
                alert(self,r.failure);
                return;
            }
            self.recording = r;
            [self refresh];
        });
    });
}
- (void)metricChanged {
    if (self.chart.cursor >= 0) [self inspect:self.chart.cursor];
}
- (void)inspect:(NSUInteger)i {
    NSDictionary *p = _recording.points[i];
    self.chart.cursor = i;
    id value = p[self.chart.metric];
    _readout.text = [NSString stringWithFormat:@"%@    %@%@\n%@    %@    分段 %@",
                     when(p), value ?: @"不可用",value ? [@" " stringByAppendingString:self.chart.unit] : @"",
                     p[@"target"],p[@"source"],p[@"segment"]];
    NSUInteger ticket = ++_requested;
    EPRecording *r = _recording;
    _detail.text = @"正在读取样本";
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,40*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
        if (ticket != self->_requested) return;
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
            NSDictionary *sample = [r sampleAt:p];
            NSMutableString *text = [NSMutableString stringWithFormat:@"序号 %@    %@\n%@",p[@"seq"],when(p),EPDetails(sample)];
            if ([sample[@"frames"] count]) {
                [text appendString:@"\n逐帧完成时间  /  间隔（µs）\n"];
                for (NSArray *f in sample[@"frames"]) [text appendFormat:@"%@  /  %@\n",f[0],f[1]];
            }
            dispatch_async(dispatch_get_main_queue(),^{
                if (ticket != self->_requested) return;
                self->_detail.text = text;
                self->_detail.textColor = EPTheme.text;
            });
        });
    });
}
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    (void)table; (void)section;
    return _eventRange.length;
}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    UITableViewCell *cell = [table dequeueReusableCellWithIdentifier:@"event" forIndexPath:path];
    NSUInteger index = _eventRange.location + path.row;
    NSDictionary *event = _recording.events[index], *p = event[@"point"], *f = event[@"frame"];
    UIListContentConfiguration *c = [UIListContentConfiguration subtitleCellConfiguration];
    c.text = f ? [NSString stringWithFormat:@"%@    %.2f ms    错过 %@ 次",when(f),[f[@"dt"] doubleValue]/1000,f[@"missed"]] :
                 [NSString stringWithFormat:@"%@    服务报告 %@ 个慢帧",when(p),p[@"reported"]];
    c.textProperties.color = EPTheme.orange;
    c.secondaryText = [NSString stringWithFormat:@"%@    %@    %@",p[@"target"],p[@"source"],EPMetric(p,@"hz",0,@" Hz")];
    c.secondaryTextProperties.color = EPTheme.subtext;
    cell.contentConfiguration = c;
    cell.backgroundColor = UIColor.clearColor;
    cell.isAccessibilityElement = YES;
    cell.contentView.accessibilityElementsHidden = YES;
    cell.accessibilityTraits |= UIAccessibilityTraitButton;
    cell.accessibilityLabel = [NSString stringWithFormat:@"卡顿记录 %lu，%@，%@",(unsigned long)index+1,c.text,c.secondaryText];
    cell.accessibilityHint = [NSString stringWithFormat:@"定位到样本 %@",p[@"seq"]];
    return cell;
}
- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)path {
    [table deselectRowAtIndexPath:path animated:YES];
    NSDictionary *event = _recording.events[_eventRange.location + path.row], *f = event[@"frame"];
    [self inspect:[event[@"point"][@"index"] unsignedIntegerValue]];
    if (f) _readout.text = [NSString stringWithFormat:@"%@\n慢帧 %@  ·  %@ µs  ·  错过 %@ 次",_readout.text,when(f),f[@"dt"],f[@"missed"]];
    [self.view layoutIfNeeded];
    [self.scroll scrollRectToVisible:[self.chart convertRect:self.chart.bounds toView:self.scroll] animated:YES];
    UIAccessibilityPostNotification(UIAccessibilityLayoutChangedNotification,_readout);
}
- (void)report:(UIButton *)sender {
    NSDictionary *report = @{@"format":@"elish.performance.report",@"format_version":@1,
        @"header":_recording.header,@"footer":_recording.footer ?: NSNull.null,@"summary":_recording.summary};
    NSError *error = nil;
    NSData *json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted|NSJSONWritingSortedKeys error:&error];
    if (!json) { alert(self,error.localizedDescription); return; }
    NSItemProvider *item = [NSItemProvider new];
    item.suggestedName = [_recording.url.URLByDeletingPathExtension.lastPathComponent stringByAppendingString:@"-report.json"];
    [item registerDataRepresentationForTypeIdentifier:UTTypeJSON.identifier visibility:NSItemProviderRepresentationVisibilityAll
        loadHandler:^NSProgress *(void (^complete)(NSData *,NSError *)) {
            complete(json,nil);
            return nil;
        }];
    UIActivityItemsConfiguration *items = [[UIActivityItemsConfiguration alloc] initWithItemProviders:@[item]];
    UIActivityViewController *a = [[UIActivityViewController alloc] initWithActivityItemsConfiguration:items];
    a.popoverPresentationController.sourceView = sender;
    a.popoverPresentationController.sourceRect = sender.bounds;
    [self presentViewController:a animated:YES completion:nil];
}
- (void)share:(UIBarButtonItem *)sender {
    UIActivityViewController *a = [[UIActivityViewController alloc] initWithActivityItems:@[_recording.url] applicationActivities:nil];
    a.popoverPresentationController.barButtonItem = sender;
    [self presentViewController:a animated:YES completion:nil];
}
- (void)exportFile {
    [self presentViewController:[[UIDocumentPickerViewController alloc] initForExportingURLs:@[_recording.url] asCopy:YES]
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

@interface EPDashboard : EPPage <UIScrollViewDelegate>
@property(nonatomic,strong) EPClient *client;
@property(nonatomic) BOOL foreground;
- (void)openURL:(NSURL *)url;
@end

@implementation EPDashboard {
    UILabel *_target,*_status,*_progress,*_overlayStatus,*_detail,*_caption;
    EPStatTile *_fps,*_slow,*_cycles,*_freq;
    EPRingGauge *_cpu,*_gpu;
    EPCoreGrid *_cores;
    UIButton *_record,*_floating;
    UISegmentedControl *_interval;
    NSDictionary *_state;
    BOOL _pending, _desired;
    uint64_t _detailsUpdated;
    __weak EPLibrary *_library;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"帧率监测";
    self.scroll.delegate = self;
    self.navigationItem.leftBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"显示诊断" style:UIBarButtonItemStylePlain
                                                                           target:self action:@selector(diagnostics)];
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"录制记录" style:UIBarButtonItemStylePlain
                                                                            target:self action:@selector(history)];
    _client = [EPClient new];
    _target = label(@"等待前台样本",22,EPTheme.text);
    _status = label(@"正在连接本机服务",14,EPTheme.subtext);
    _caption = label(@"",13,EPTheme.subtext);
    _progress = label(@"尚未开始录制",14,EPTheme.subtext);
    _detail = label(@"采样数据不可用",15,EPTheme.text);
    _overlayStatus = label(@"",13,EPTheme.subtext);
    _record = button(@"开始录制",@"record.circle",self,@selector(toggleRecord),YES);
    _floating = button(@"开启悬浮窗",@"pip.enter",self,@selector(toggleHUD),NO);
    _record.enabled = _floating.enabled = NO;
    _fps = [[EPStatTile alloc] initWithCaption:@"帧率  /  FPS"];
    _slow = [[EPStatTile alloc] initWithCaption:@"区间慢帧"];
    _cycles = [[EPStatTile alloc] initWithCaption:@"进程 CPU cycles"];
    _freq = [[EPStatTile alloc] initWithCaption:@"GPU 频率"];
    _cpu = [EPRingGauge new]; _cpu.caption = @"全机 CPU";
    _gpu = [EPRingGauge new]; _gpu.caption = @"GPU";
    _gpu.tint = EPTheme.good;
    _cores = [EPCoreGrid new];
    UIStackView *rings = group(@[_cpu,_gpu],YES);
    [rings.heightAnchor constraintEqualToConstant:134].active = YES;
    _interval = [[UISegmentedControl alloc] initWithItems:@[@"0.25 秒",@"0.5 秒",@"1 秒",@"2 秒"]];
    NSInteger selection = [NSUserDefaults.standardUserDefaults objectForKey:@"poll"] ?
        [NSUserDefaults.standardUserDefaults integerForKey:@"poll"] : 1;
    _interval.selectedSegmentIndex = MIN(3,MAX(0,selection));
    [_interval addTarget:self action:@selector(interval) forControlEvents:UIControlEventValueChanged];
    [self interval];
    UILabel *tip = label(@"橙线表示慢帧。进程 CPU 以单个核心 100% 为基准。",13,EPTheme.subtext);
    UIStackView *controls = group(@[_record,_floating],YES);
    self.columns = group(@[group(@[
        group(@[_fps,_slow],YES),group(@[_cycles,_freq],YES),
        card(@"最近一分钟",@[self.metric,self.chart,_caption,tip]),
        card(@"本机服务请求间隔",@[_interval,label(EPRule,13,EPTheme.subtext)])],NO),
        group(@[card(@"处理器负载",@[rings,_cores]),card(@"当前采样   /   进程与线程",@[_detail])],NO)],NO);
    [self.body addArrangedSubview:card(nil,@[_target,_status,controls,_overlayStatus,_progress])];
    [self.body addArrangedSubview:self.columns];
    __weak EPDashboard *weak = self;
    _client.update = ^(NSDictionary *state){ [weak refresh:state]; };
}
- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    [_client setEnabled:_foreground];
}
- (void)scrollViewDidScroll:(UIScrollView *)scrollView {
    if (!_state || !_foreground || ![self detailsVisible]) return;
    if (EPUptime()-_detailsUpdated < 1000000) return;
    _detailsUpdated = EPUptime();
    _detail.text = EPLiveDetails(_state[@"sample"]);
}
- (BOOL)detailsVisible {
    CGRect rect = [_detail convertRect:_detail.bounds toView:self.scroll];
    return CGRectIntersectsRect(self.scroll.bounds,rect);
}
- (void)viewDidDisappear:(BOOL)animated {
    [super viewDidDisappear:animated];
    [_client setEnabled:NO];
}
- (void)setForeground:(BOOL)foreground {
    _foreground = foreground;
    [_client setEnabled:foreground && self.navigationController.topViewController == self];
}
- (void)interval {
    [NSUserDefaults.standardUserDefaults setInteger:_interval.selectedSegmentIndex forKey:@"poll"];
    [_client setInterval:[@[@.25,@.5,@1,@2][_interval.selectedSegmentIndex] doubleValue]];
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
    _overlayStatus.textColor = hudError.length ? EPTheme.orange : EPTheme.subtext;
    if (hudError.length) _overlayStatus.text = hudError;
    else if (!online) _overlayStatus.text = @"等待本机服务确认悬浮窗状态";
    else if (!hud[@"enabled"]) _overlayStatus.text = @"本机服务未提供悬浮窗接口";
    else if (!enabled) _overlayStatus.text = @"悬浮窗由本机服务显示，关闭后仍可录制。";
    else if ([hud[@"pending"] boolValue]) _overlayStatus.text = [hud[@"stage"] isEqual:@"wait_commit"] ? @"等待系统提交悬浮图层" :
        [NSString stringWithFormat:@"等待主屏绑定，目标 %@，当前 %@",hud[@"target_display_id"],hud[@"display_id"]];
    else if ([hud[@"hidden"] boolValue]) _overlayStatus.text = @"悬浮窗暂时隐藏";
    else _overlayStatus.text = [NSString stringWithFormat:@"悬浮图层已提交，主屏 %@，上下文 %@",hud[@"display_id"],hud[@"context_id"]];
    if (recordChanged) {
        UIButtonConfiguration *config = _record.configuration;
        config.title = rec ? @"停止录制" : @"开始录制";
        config.image = [UIImage systemImageNamed:rec ? @"stop.circle" : @"record.circle"];
        config.baseBackgroundColor = rec ? EPTheme.bad : EPTheme.accent;
        _record.configuration = config;
    }
    NSDictionary *s = state[@"sample"], *p = [state[@"series"] lastObject];
    BOOL idle = online && [p[@"idle"] boolValue];
    _target.text = online ? EPForeground(s) : @"等待前台样本";
    _status.text = [NSString stringWithFormat:@"%@    %@    %@",state[@"message"],EPSource(s),EPMetric(s,@"hz",0,@" Hz")];
    _status.textColor = online ? EPTheme.good : EPTheme.orange;
    _progress.textColor = [state[@"error"] length] ? EPTheme.bad : EPTheme.subtext;
    if ([state[@"error"] length]) _progress.text = state[@"error"];
    else if (rec) _progress.text = [NSString stringWithFormat:@"本机录制中    %@    %@ 个样本    %@    丢失 %@",
        EPDuration([state[@"elapsed"] doubleValue]),state[@"count"],EPBytes([state[@"bytes"] unsignedLongLongValue]),state[@"lost"]];
    else _progress.text = [state[@"saved"] length] ? @"已保存在本机服务，可在“录制记录”中取回和导出" : @"可直接切换到游戏，无需开启悬浮窗";
    [_fps setValue:idle ? @"无持续刷新" : EPMetric(s,@"fps",1,@"") detail:EPSource(s) tint:EPTheme.text];
    [_slow setValue:online ? EPMetricInt(p,@"jank",@"") : @"不可用"
             detail:[@"错过刷新  " stringByAppendingString:online ? EPMetricInt(p,@"missed",@"") : @"不可用"] tint:EPTheme.orange];
    [_cycles setValue:EPMetricInt(s,@"cycles",@"") detail:[@"指令  " stringByAppendingString:EPMetricInt(s,@"instructions",@"")] tint:EPTheme.text];
    [_freq setValue:EPMetric(s,@"gpu_mhz",0,@" MHz") detail:[@"执行  " stringByAppendingString:EPMetric(s,@"gpu_us",0,@" µs")] tint:EPTheme.good];
    _cpu.centerText = EPMetric(s,@"cpu_pct",0,@"%");
    _gpu.centerText = EPMetric(s,@"gpu_pct",0,@"%");
    _cpu.value = EPNumber(s,@"cpu_pct",NAN)/100;
    _gpu.value = EPNumber(s,@"gpu_pct",NAN)/100;
    [_cores setCores:s[@"cores"] ?: @[]];
    uint64_t now = EPUptime();
    if ((targetChanged || now-_detailsUpdated >= 1000000) && [self detailsVisible]) {
        _detailsUpdated = now;
        _detail.text = EPLiveDetails(s);
    }
    self.chart.points = online ? state[@"series"] : @[];
    _caption.text = idle ? @"未检测到持续刷新" : EPSource(s);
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
