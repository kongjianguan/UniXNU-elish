#import "EP.h"
#import <mach/thread_info.h>

static UILabel *field(UIView *parent, CGFloat size, UIColor *color, BOOL right) {
    UILabel *label = [UILabel new];
    label.font = [UIFontMetrics.defaultMetrics scaledFontForFont:[EPTheme mono:size weight:UIFontWeightMedium]
                                               maximumPointSize:size*1.22];
    label.adjustsFontForContentSizeCategory = YES;
    label.adjustsFontSizeToFitWidth = YES;
    label.minimumScaleFactor = .78;
    label.textColor = color;
    label.textAlignment = right ? NSTextAlignmentRight : NSTextAlignmentLeft;
    [parent addSubview:label];
    return label;
}

static NSString *threadState(NSNumber *state) {
    switch (state.intValue) {
        case TH_STATE_RUNNING: return @"运行";
        case TH_STATE_STOPPED: return @"暂停";
        case TH_STATE_WAITING: return @"等待";
        case TH_STATE_UNINTERRUPTIBLE: return @"不可中断";
        case TH_STATE_HALTED: return @"已停止";
        default: return @"未知";
    }
}

@interface EPThreadCell : UITableViewCell
- (void)show:(NSDictionary *)thread;
@end

@implementation EPThreadCell {
    UILabel *_name, *_tid, *_cpu, *_cycles, *_time;
    UIView *_track, *_level;
    CGFloat _load;
}
- (instancetype)initWithStyle:(UITableViewCellStyle)style reuseIdentifier:(NSString *)identifier {
    if ((self = [super initWithStyle:style reuseIdentifier:identifier])) {
        self.selectionStyle = UITableViewCellSelectionStyleNone;
        self.backgroundColor = EPTheme.card;
        _name = field(self.contentView,16,EPTheme.text,NO);
        _name.lineBreakMode = NSLineBreakByTruncatingMiddle;
        _tid = field(self.contentView,13,EPTheme.subtext,NO);
        _cpu = field(self.contentView,18,EPTheme.accent,YES);
        _cycles = field(self.contentView,15,EPTheme.text,YES);
        _time = field(self.contentView,13,EPTheme.subtext,YES);
        _track = [UIView new];
        _level = [UIView new];
        _track.backgroundColor = EPTheme.cardAlt;
        _level.backgroundColor = EPTheme.accent;
        _track.layer.cornerRadius = _level.layer.cornerRadius = 2;
        [self.contentView addSubview:_track];
        [_track addSubview:_level];
        self.isAccessibilityElement = YES;
    }
    return self;
}
- (void)show:(NSDictionary *)thread {
    _name.text = thread[@"name"] ?: [NSString stringWithFormat:@"线程 %@",thread[@"tid"]];
    _tid.text = [NSString stringWithFormat:@"TID %@    ·    %@",thread[@"tid"],threadState(thread[@"state"])];
    _cpu.text = thread[@"pct"] ? EPMetric(thread,@"pct",1,@"%") : @"—";
    _cycles.text = thread[@"cycles"] ? EPMetricInt(thread,@"cycles",@" 周期") : @"周期不可用";
    _time.text = thread[@"cpu_us"] ? [NSString stringWithFormat:@"%.3f ms",[thread[@"cpu_us"] doubleValue]/1000] : @"—";
    _load = MIN(1,MAX(0,[thread[@"pct"] doubleValue]/100));
    self.accessibilityLabel = [NSString stringWithFormat:@"%@，%@，CPU %@，%@，%@",_name.text,_tid.text,_cpu.text,_cycles.text,_time.text];
    [self setNeedsLayout];
}
- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat w = self.contentView.bounds.size.width, pad = w < 500 ? 12 : 20;
    CGFloat right = w-pad, cpuWidth = w<500 ? 55 : MIN(176,w*.2);
    CGFloat metrics = w<500 ? 96 : MIN(190,w*.25);
    CGFloat x = right-metrics-cpuWidth-pad;
    _name.frame = CGRectMake(pad,12,MAX(0,x-2*pad),24);
    _tid.frame = CGRectMake(pad,39,MAX(0,x-2*pad),20);
    _cpu.frame = CGRectMake(x,12,cpuWidth,26);
    _track.frame = CGRectMake(x,46,cpuWidth,4);
    _level.frame = CGRectMake(0,0,cpuWidth*_load,4);
    _cycles.frame = CGRectMake(right-metrics,12,metrics,24);
    _time.frame = CGRectMake(right-metrics,39,metrics,20);
}
@end

@interface EPThreadList () <UITableViewDataSource>
@end

@implementation EPThreadList {
    NSArray *_threads;
    UILabel *_process, *_status;
    UIButton *_order;
    NSDictionary *_sample;
    NSString *_key;
}
- (instancetype)initWithFrame:(CGRect)frame style:(UITableViewStyle)style {
    if ((self = [super initWithFrame:frame style:style])) {
        self.rowHeight = 72;
        self.estimatedRowHeight = 0;
        self.separatorColor = EPTheme.divider;
        self.backgroundColor = UIColor.clearColor;
        self.contentInset = UIEdgeInsetsMake(0,0,90,0);
        self.verticalScrollIndicatorInsets = self.contentInset;
        [self registerClass:EPThreadCell.class forCellReuseIdentifier:@"thread"];
        self.dataSource = self;
        UIView *header = [[UIView alloc] initWithFrame:CGRectMake(0,0,frame.size.width,112)];
        _process = field(header,24,EPTheme.text,NO);
        _status = field(header,14,EPTheme.subtext,NO);
        _order = [UIButton buttonWithType:UIButtonTypeSystem];
        _order.tintColor = EPTheme.accent;
        _order.showsMenuAsPrimaryAction = YES;
        _order.changesSelectionAsPrimaryAction = YES;
        [_order setImage:[UIImage systemImageNamed:@"arrow.up.arrow.down"] forState:UIControlStateNormal];
        [header addSubview:_order];
        NSMutableArray *sort = [NSMutableArray array];
        __weak EPThreadList *weak = self;
        for (NSArray *option in @[@[@"负载",@"pct"],@[@"周期",@"cycles"],@[@"用时",@"cpu_us"],@[@"编号",@"tid"]]) {
            UIAction *action = [UIAction actionWithTitle:option[0] image:nil identifier:nil handler:^(UIAction *selected) {
                (void)selected;
                EPThreadList *table = weak;
                if (!table) return;
                table->_key = option[1];
                [table updateSample:table->_sample];
            }];
            if (!sort.count) action.state = UIMenuElementStateOn;
            [sort addObject:action];
        }
        _key = @"pct";
        _order.menu = [UIMenu menuWithTitle:@"线程排序" children:sort];
        _order.accessibilityLabel = @"线程排序";
        self.tableHeaderView = header;
    }
    return self;
}
- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat w = self.bounds.size.width;
    _process.frame = CGRectMake(22,19,MAX(0,w-157),36);
    _status.frame = CGRectMake(22,59,MAX(0,w-44),34);
    _order.frame = CGRectMake(w-126,14,110,46);
}
- (void)updateSample:(NSDictionary *)sample {
    _sample = sample;
    NSArray *rows = sample[@"threads"];
    NSString *name = [sample[@"bundle"] isEqual:@"local.elish.Performance"] ? @"帧率监测" : EPForeground(sample);
    _process.text = sample[@"pid"] ? [NSString stringWithFormat:@"%@    ·    PID %@",name,sample[@"pid"]] : name;
    if (rows.count) {
        _status.text = [NSString stringWithFormat:@"%lu 个线程    ·    进程 CPU %@    ·    常驻 %@    ·    采样 %@%@",
            (unsigned long)rows.count,EPMetric(sample,@"app_cpu_pct",1,@"%"),EPMetric(sample,@"rss_mb",1,@" MiB"),
            EPMetricInt(sample,@"collector_us",@" µs"),[sample[@"threads_truncated"] boolValue] ? @"    ·    列表已截断" : @""];
    } else _status.text = sample[@"thread_list_errno"] ? @"读取线程列表失败" : @"等待线程数据";
    NSUInteger count = _threads.count;
    BOOL byID = [_key isEqual:@"tid"];
    NSArray *descriptors = @[[NSSortDescriptor sortDescriptorWithKey:_key ascending:byID],
                             [NSSortDescriptor sortDescriptorWithKey:@"tid" ascending:YES]];
    _threads = [rows sortedArrayUsingDescriptors:descriptors];
    if (_threads.count != count) {
        [self reloadData];
    } else {
        for (NSIndexPath *path in self.indexPathsForVisibleRows) {
            EPThreadCell *cell = (EPThreadCell *)[self cellForRowAtIndexPath:path];
            [cell show:_threads[path.row]];
        }
    }
}
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    (void)table; (void)section;
    return _threads.count;
}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    EPThreadCell *cell = [table dequeueReusableCellWithIdentifier:@"thread" forIndexPath:path];
    [cell show:_threads[path.row]];
    return cell;
}
@end
