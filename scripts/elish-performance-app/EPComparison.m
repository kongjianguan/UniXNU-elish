#import "EPComparison.h"
#import "EP.h"
#import "EPLibraryIndex.h"
#import <math.h>

static NSString *relativeTime(uint64_t us) {
    return [NSString stringWithFormat:@"%@.%06u",EPDuration(us/1000000),(unsigned)(us%1000000)];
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

@interface EPUsage : NSObject
@property(nonatomic,copy) NSString *name, *bundle;
@property(nonatomic,strong) NSNumber *identifier;
@property(nonatomic) double cpu;
@property(nonatomic) uint64_t cycles;
@property(nonatomic) NSUInteger samples, valid, times, counters, lastSample;
@property(nonatomic,strong) NSMutableDictionary<NSNumber *,EPUsage *> *threads;
@end

@implementation EPUsage
- (void)addTime:(double)cpu cycles:(uint64_t)cycles timed:(BOOL)timed counted:(BOOL)counted {
    self.samples++;
    self.valid += timed || counted;
    if (timed) { self.cpu += cpu; self.times++; }
    if (counted) { self.cycles += cycles; self.counters++; }
}
- (NSString *)details {
    NSString *time = _times ? [NSString stringWithFormat:@"%.3f ms",_cpu/1000] : @"—";
    NSString *cycles = _counters ? @(_cycles).stringValue : @"—";
    return [NSString stringWithFormat:@"用时 %@（%@/%@）    周期 %@（%@/%@）",time,@(_times),@(_samples),cycles,@(_counters),@(_samples)];
}
@end

@interface EPComparisonReport : NSObject
@property(nonatomic,strong) NSMutableDictionary<NSArray *,EPUsage *> *processes;
@property(nonatomic,strong) EPUsage *total;
@property(nonatomic,copy) NSDictionary *summary;
@property(nonatomic,copy) NSString *date, *failure;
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
- (void)consume:(NSDictionary *)sample relative:(uint64_t)time {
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
- (void)scan:(EPRecording *)recording task:(NSOperation *)task {
    _summary = recording.summary;
    _date = recording.header[@"session"][@"started_utc"];
    uint64_t origin = [recording.header[@"session"][@"started_us"] unsignedLongLongValue];
    for (NSUInteger i = 0; i < recording.pages; i++) @autoreleasepool {
        if (task.cancelled) return;
        EPRecording *page = recording.page == i ? recording : [recording readPage:i];
        if (page.failure) { self.failure = page.failure; return; }
        for (NSDictionary *point in page.points) @autoreleasepool {
            if (task.cancelled) return;
            NSDictionary *sample = [page sampleAt:point];
            if (!sample) { self.failure = @"读取线程样本失败，请重新打开录制"; return; }
            [self consume:sample relative:[sample[@"t_us"] unsignedLongLongValue]-origin];
            if (_failure) return;
        }
    }
    if (_total.samples != [_summary[@"selected_samples"] unsignedIntegerValue]) self.failure = @"样本覆盖不完整，请重新打开录制";
}
- (NSString *)coverage {
    if (!_total.samples) return [NSString stringWithFormat:@"%@\n当前条件下没有样本，整次录制 %@ 个样本",_date,_summary[@"samples"]];
    return [NSString stringWithFormat:@"%@\n实际 %@ 至 %@ · %@ 段\n样本 %@/%@ · 线程数据有效 %@ · %@ 个进程 · %@ 个线程\n%@",
        _date,relativeTime(_first),relativeTime(_last),_summary[@"segments"],@(_total.samples),_summary[@"samples"],@(_total.valid),
        @(_processes.count),@(_threadCount),_total.details];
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
@end

static NSString *number(NSNumber *value, int precision) {
    if (!value) return @"—";
    return precision ? [NSString stringWithFormat:@"%.*f",precision,value.doubleValue] : value.stringValue;
}

static NSArray *comparisonRow(NSString *name, NSNumber *a, NSNumber *b, int precision) {
    NSString *delta = @"—";
    if (a && b) {
        if (precision) delta = [NSString stringWithFormat:@"%+.*f",precision,b.doubleValue-a.doubleValue];
        else if (b.unsignedLongLongValue >= a.unsignedLongLongValue)
            delta = [@"+" stringByAppendingString:@(b.unsignedLongLongValue-a.unsignedLongLongValue).stringValue];
        else delta = [@"−" stringByAppendingString:@(a.unsignedLongLongValue-b.unsignedLongLongValue).stringValue];
    }
    return @[name,[NSString stringWithFormat:@"当前 %@    对照 %@    差值 %@",number(a,precision),number(b,precision),delta]];
}

static NSNumber *slowPercent(NSDictionary *frame) {
    double count = [frame[@"rated_intervals"] doubleValue];
    return count > 0 && frame[@"slow_frames"] ? @([frame[@"slow_frames"] doubleValue]*100/count) : nil;
}

static NSArray *comparisonGroups(EPComparisonReport *current, EPComparisonReport *other) {
    EPUsage *a = current.total, *b = other.total;
    NSMutableArray *groups = [NSMutableArray arrayWithObject:@[@"已采集线程 · 对照减当前",
        comparisonRow(@"用时有效样本",@(a.times),@(b.times),0),
        comparisonRow(@"累计用时（ms）",a.times ? @(a.cpu/1000) : nil,b.times ? @(b.cpu/1000) : nil,3),
        comparisonRow(@"周期有效样本",@(a.counters),@(b.counters),0),
        comparisonRow(@"累计周期",a.counters ? @(a.cycles) : nil,b.counters ? @(b.cycles) : nil,0)]];
    for (NSString *source in @[@"app",@"screen",@"compositor"]) {
        NSDictionary *x = current.summary[@"frames"][source], *y = other.summary[@"frames"][source];
        if (!x && !y) continue;
        NSMutableArray *rows = [NSMutableArray arrayWithArray:@[EPSource(@{@"fps_source":source}),
            comparisonRow(@"平均帧率（FPS）",x[@"fps"],y[@"fps"],3),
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

@interface EPComparisonPicker : UITableViewController
@property(nonatomic,copy) NSArray<EPLibraryFile *> *files;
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
    if (summary.apps.count) {
        NSString *apps = [[summary.apps.allValues sortedArrayUsingSelector:@selector(compare:)] componentsJoinedByString:@" · "];
        content.secondaryText = [NSString stringWithFormat:@"%@\n%@",apps,file.url.lastPathComponent];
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

static EPComparisonReport *analyze(EPRecording *base, EPLibraryFile *other, NSOperation *task) {
    EPComparisonReport *report = [EPComparisonReport new];
    EPLibraryFile *file = other ?: [[EPLibraryFile alloc] initWithURL:base.url];
    if (!file.isCurrent) { report.failure = @"录制文件已变化，请重新选择"; return report; }
    NSFileCoordinator *coordinator = [[NSFileCoordinator alloc] initWithFilePresenter:nil];
    NSError *error = nil;
    [coordinator coordinateReadingItemAtURL:file.url options:0 error:&error byAccessor:^(NSURL *url) {
        if (task.cancelled) return;
        if (!file.isCurrent) { report.failure = @"录制文件已变化，请重新选择"; return; }
        EPRecording *recording = [[EPRecording alloc] initWithURL:url selection:base.selection];
        if (recording.failure) { report.failure = recording.failure; return; }
        if (other) {
            if (!recording.footer) { report.failure = @"对照录制缺少完整的校验信息"; return; }
            if ([recording.footer[@"sha256"] isEqual:base.footer[@"sha256"]] ||
                [recording.header[@"session"][@"id"] isEqual:base.header[@"session"][@"id"]]) {
                report.failure = @"请选择另一条录制";
                return;
            }
        } else if (![recording.header isEqual:base.header] || ![recording.summary isEqual:base.summary] ||
                   (recording.footer != base.footer && ![recording.footer isEqual:base.footer])) {
            report.failure = @"当前录制已变化，请重新打开";
            return;
        }
        [report scan:recording task:task];
        if (!file.isCurrent) report.failure = @"读取期间文件发生变化，请重新选择";
        if (!report.failure && !task.cancelled) [EPLibraryFile cacheRecording:recording forFile:file];
    }];
    if (error) report.failure = error.localizedDescription;
    return report;
}

@interface EPComparison () <UITableViewDataSource,UITableViewDelegate>
@end

@implementation EPComparison {
    EPRecording *_base;
    EPComparisonReport *_current, *_other;
    NSOperationQueue *_queue;
    UITableView *_table;
    UISegmentedControl *_mode, *_sort;
    UIBarButtonItem *_choose;
    UILabel *_status;
    NSArray<NSArray *> *_groups, *_comparison;
    NSUInteger _generation;
}

- (instancetype)initWithRecording:(EPRecording *)recording {
    if ((self = [super initWithNibName:nil bundle:nil])) {
        _base = recording;
        _queue = [NSOperationQueue new];
        _queue.maxConcurrentOperationCount = 1;
        _queue.qualityOfService = NSQualityOfServiceUserInitiated;
    }
    return self;
}
- (void)dealloc { [_queue cancelAllOperations]; }

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"线程统计与对比";
    self.view.backgroundColor = EPTheme.background;
    _choose = [[UIBarButtonItem alloc] initWithTitle:@"选择对照录制" style:UIBarButtonItemStylePlain target:self action:@selector(pick)];
    _choose.accessibilityIdentifier = @"comparison.choose";
    self.navigationItem.rightBarButtonItem = _choose;
    _mode = [[UISegmentedControl alloc] initWithItems:@[@"当前线程",@"录制对比",@"对照线程"]];
    _mode.selectedSegmentIndex = 0;
    _mode.hidden = YES;
    _mode.accessibilityIdentifier = @"comparison.mode";
    [_mode addTarget:self action:@selector(changeMode) forControlEvents:UIControlEventValueChanged];
    _sort = [[UISegmentedControl alloc] initWithItems:@[@"CPU 用时",@"周期",@"有效样本",@"编号"]];
    _sort.selectedSegmentIndex = 0;
    _sort.accessibilityIdentifier = @"comparison.sort";
    [_sort addTarget:self action:@selector(sortRows) forControlEvents:UIControlEventValueChanged];
    for (UISegmentedControl *control in @[_sort,_mode]) control.selectedSegmentTintColor = [EPTheme.accent colorWithAlphaComponent:.35];
    _status = [UILabel new];
    _status.font = [EPTheme font:14 weight:UIFontWeightMedium];
    _status.textColor = EPTheme.subtext;
    _status.numberOfLines = 0;
    _status.accessibilityIdentifier = @"comparison.status";
    _table = [[UITableView alloc] initWithFrame:CGRectZero style:UITableViewStyleInsetGrouped];
    _table.backgroundColor = UIColor.clearColor;
    _table.dataSource = self;
    _table.delegate = self;
    _table.allowsSelection = NO;
    _table.rowHeight = UITableViewAutomaticDimension;
    _table.estimatedRowHeight = 72;
    _table.accessibilityIdentifier = @"comparison.results";
    [_table registerClass:UITableViewCell.class forCellReuseIdentifier:@"row"];
    UIStackView *controls = [[UIStackView alloc] initWithArrangedSubviews:@[_mode,_sort,_status]];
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
    _choose.enabled = idle && _current && _base.footer;
    _mode.enabled = _sort.enabled = idle;
    _status.hidden = idle;
    _status.text = message;
    _status.textColor = EPTheme.subtext;
}

- (void)loadFile:(EPLibraryFile *)file {
    [self busy:file ? @"正在校验对照录制并统计线程…" : @"正在统计全部选中样本…"];
    EPRecording *base = _base;
    EPComparisonReport *current = _current;
    __weak EPComparison *weak = self;
    NSBlockOperation *operation = [NSBlockOperation new];
    __weak NSBlockOperation *weakTask = operation;
    [operation addExecutionBlock:^{
        NSOperation *task = weakTask;
        EPComparisonReport *report = analyze(base,file,task);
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
                owner->_other = report;
                owner->_comparison = comparison;
                owner->_mode.hidden = NO;
                owner->_mode.selectedSegmentIndex = 1;
                owner->_choose.title = @"更换对照录制";
                [owner changeMode];
            } else {
                owner->_current = report;
                owner->_groups = groups;
                [owner->_table reloadData];
            }
            [owner busy:nil];
        });
    }];
    [_queue addOperation:operation];
}

- (void)pick {
    [self busy:@"正在读取本地录制…"];
    NSString *name = _base.url.lastPathComponent;
    NSString *noteKey = [@"recording.note." stringByAppendingString:_base.footer[@"sha256"]];
    __weak EPComparison *weak = self;
    [_queue addOperationWithBlock:^{
        NSError *error = nil;
        NSArray *files = [EPLibraryFile filesExcept:name error:&error];
        NSMutableArray *choices = [NSMutableArray array];
        for (EPLibraryFile *file in files) {
            if (file.summary && (file.summary.failure || [file.summary.noteKey isEqual:noteKey] ||
                ![file.summary.noteKey hasPrefix:@"recording.note."])) continue;
            [choices addObject:file];
        }
        dispatch_async(dispatch_get_main_queue(),^{
            EPComparison *owner = weak;
            if (!owner) return;
            [owner busy:nil];
            if (!choices.count) {
                owner->_status.hidden = NO;
                owner->_status.text = error.localizedDescription ?: @"没有其他本地录制，请先从录制记录取回或导入";
                return;
            }
            if (!owner.view.window) return;
            EPComparisonPicker *picker = [[EPComparisonPicker alloc] initWithStyle:UITableViewStyleInsetGrouped];
            picker.files = choices;
            picker.choose = ^(EPLibraryFile *file) { [weak loadFile:file]; };
            UINavigationController *navigation = [[UINavigationController alloc] initWithRootViewController:picker];
            navigation.modalPresentationStyle = UIModalPresentationFormSheet;
            [owner presentViewController:navigation animated:YES completion:nil];
        });
    }];
}

- (void)changeMode {
    _generation++;
    _sort.hidden = _mode.selectedSegmentIndex == 1;
    _groups = nil;
    [_table reloadData];
    [_table setContentOffset:CGPointZero animated:NO];
    if (!_sort.hidden) [self sortRows];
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
    return comparing ? [_comparison[section-1] count]-1 : _groups[section-1].count;
}
- (NSString *)tableView:(UITableView *)table titleForHeaderInSection:(NSInteger)section {
    (void)table;
    if (!section) return @"筛选与覆盖";
    if (_mode.selectedSegmentIndex == 1) return _comparison[section-1][0];
    EPUsage *process = _groups[section-1][0];
    return [NSString stringWithFormat:@"%@ · PID %@ · %@ 个线程",process.name,process.identifier,@(process.threads.count)];
}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    UITableViewCell *cell = [table dequeueReusableCellWithIdentifier:@"row" forIndexPath:path];
    UIListContentConfiguration *content = [UIListContentConfiguration subtitleCellConfiguration];
    content.textProperties.color = EPTheme.text;
    content.textProperties.numberOfLines = 0;
    content.secondaryTextProperties.color = EPTheme.subtext;
    content.secondaryTextProperties.numberOfLines = 0;
    content.secondaryTextProperties.font = [EPTheme mono:14 weight:UIFontWeightMedium];
    content.textToSecondaryTextVerticalPadding = 5;
    cell.backgroundColor = EPTheme.card;
    cell.accessibilityIdentifier = nil;
    if (!path.section && !path.row) {
        content.text = scopeText(_base.selection);
        content.secondaryText = _base.footer ? @"SHA-256 校验通过 · 括号内为有效样本数 / 出现次数" : @"录制中断 · 仅统计完整样本";
        cell.accessibilityIdentifier = @"comparison.scope";
    } else if (!path.section) {
        BOOL other = _mode.selectedSegmentIndex == 2 || path.row == 2;
        EPComparisonReport *report = other ? _other : _current;
        content.text = other ? @"对照录制" : @"当前录制";
        content.textProperties.color = other ? EPTheme.good : EPTheme.accent;
        content.secondaryText = report.coverage;
        cell.accessibilityIdentifier = other ? @"comparison.other" : @"comparison.current";
    } else if (_mode.selectedSegmentIndex == 1) {
        NSArray *row = _comparison[path.section-1][path.row+1];
        content.text = row[0];
        content.secondaryText = row[1];
    } else {
        NSArray<EPUsage *> *group = _groups[path.section-1];
        EPUsage *usage = group[path.row];
        if (!path.row) {
            content.text = [NSString stringWithFormat:@"%@ · 已采集线程合计",usage.bundle.length ? usage.bundle : usage.name];
            content.textProperties.color = EPTheme.accent;
            cell.backgroundColor = EPTheme.cardAlt;
        } else {
            content.text = [NSString stringWithFormat:@"%@ · TID %@",usage.name ?: @"未命名线程",usage.identifier];
            cell.accessibilityIdentifier = [NSString stringWithFormat:@"comparison.thread.%@.%@",group.firstObject.identifier,usage.identifier];
        }
        content.secondaryText = [NSString stringWithFormat:@"%@\n有效样本 %@ / %@",usage.details,@(usage.valid),@(usage.samples)];
    }
    cell.contentConfiguration = content;
    return cell;
}
@end
