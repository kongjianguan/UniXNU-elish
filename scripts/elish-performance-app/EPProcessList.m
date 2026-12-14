#import "EPGlass.h"
#import <mach/thread_info.h>
#import <math.h>

@interface UIImage (EPApplicationIcon)
+ (UIImage *)_applicationIconImageForBundleIdentifier:(NSString *)identifier format:(NSInteger)format scale:(CGFloat)scale;
@end

UIImage *EPProcessIcon(NSDictionary *row) {
    static NSCache *cache;
    if (!cache) {
        cache = [NSCache new];
        cache.countLimit = 128;
    }
    NSString *bundle = row[@"bundle"];
    NSString *symbol = bundle ? @"app.dashed" : [row[@"uid"] intValue] ? @"gearshape" : @"cpu";
    NSString *key = bundle ?: symbol;
    UIImage *image = [cache objectForKey:key];
    if (image) return image;
    if (bundle && [UIImage respondsToSelector:@selector(_applicationIconImageForBundleIdentifier:format:scale:)]) {
        image = [UIImage _applicationIconImageForBundleIdentifier:bundle format:0 scale:UIScreen.mainScreen.scale];
    }
    if (!image) image = [UIImage systemImageNamed:symbol];
    [cache setObject:image forKey:key];
    return image;
}

static UILabel *field(UIView *view, CGFloat size, UIColor *color, BOOL numeric) {
    UILabel *label = [UILabel new];
    UIFont *font = [EPTheme mono:size weight:UIFontWeightMedium];
    label.font = [UIFontMetrics.defaultMetrics scaledFontForFont:font maximumPointSize:size*1.2];
    label.adjustsFontForContentSizeCategory = YES;
    label.adjustsFontSizeToFitWidth = numeric;
    label.minimumScaleFactor = .7;
    label.textColor = color;
    label.textAlignment = numeric ? NSTextAlignmentRight : NSTextAlignmentLeft;
    label.lineBreakMode = NSLineBreakByTruncatingMiddle;
    [view addSubview:label];
    return label;
}

static NSString *cpu(NSDictionary *row) {
    return row[@"pct"] ? EPMetric(row,@"pct",2,@"%") : @"—";
}

typedef struct {
    CGRect title, identifier, icon, pid, memory, load;
} EPProcessColumns;

static EPProcessColumns columns(CGSize size, BOOL header, BOOL hasBundle) {
    CGFloat width = size.width, height = size.height;
    BOOL compact = width < 530;
    CGFloat inset = compact ? 12 : 18, icon = compact ? 32 : 38;
    CGFloat x = inset + icon + 12, right = width-inset;
    CGFloat column = compact ? MAX(4,(right-x)/3) : MIN(157,width*.19);
    CGFloat top = compact && !header ? height-29 : (height-22)*.5;
    CGFloat first = right-3*column;
    CGFloat end = compact ? right : first+MAX(0,column-82);
    CGFloat titleTop = compact ? 6 : (height-(hasBundle ? 43 : 24))*.5;
    return (EPProcessColumns){
        .title = header ? CGRectMake(inset+36,top,MAX(0,first+column*.5-inset-36),22) :
                          CGRectMake(x,titleTop,MAX(0,end-x),24),
        .identifier = CGRectMake(x,titleTop+24,MAX(0,end-x),18),
        .icon = CGRectMake(inset,(height-icon)/2,icon,icon),
        .pid = CGRectMake(first,top,column-4,22),
        .memory = CGRectMake(first+column,top,column-3,22),
        .load = CGRectMake(first+2*column,top,column,22)
    };
}

@interface EPProcessHeader : UIView
@property(nonatomic,readonly) UILabel *title;
@end

@implementation EPProcessHeader {
    UILabel *_pid, *_memory, *_load;
}
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        self.userInteractionEnabled = NO;
        _title = field(self,14,EPTheme.subtext,NO);
        _pid = field(self,14,EPTheme.subtext,YES);
        _memory = field(self,14,EPTheme.subtext,YES);
        _load = field(self,14,EPTheme.subtext,YES);
        _pid.text = @"PID";
        _memory.text = @"RES";
        _memory.accessibilityLabel = @"常驻内存";
        _load.text = @"CPU";
        _load.accessibilityLabel = @"CPU 占用，单核为百分之百";
    }
    return self;
}
- (void)layoutSubviews {
    [super layoutSubviews];
    EPProcessColumns c = columns(self.bounds.size,YES,NO);
    _title.frame = c.title;
    _pid.frame = c.pid;
    _memory.frame = c.memory;
    _load.frame = c.load;
}
@end

static NSString *processValue(NSDictionary *row) {
    return [NSString stringWithFormat:@"PID %@，常驻内存 %@，CPU %@",row[@"pid"],
            EPBytes([row[@"resident"] unsignedLongLongValue]),cpu(row)];
}

static void drawField(NSString *text, CGRect box, UIFont *font, UIColor *color, BOOL numeric, NSString *query) {
    if (!text.length || box.size.width <= 0) return;
    static NSParagraphStyle *labelStyle, *numberStyle;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        NSMutableParagraphStyle *style = [NSMutableParagraphStyle new];
        style.lineBreakMode = NSLineBreakByTruncatingMiddle;
        style.alignment = NSTextAlignmentLeft;
        labelStyle = style.copy;
        style.alignment = NSTextAlignmentRight;
        numberStyle = style.copy;
    });
    if (numeric) {
        CGFloat width = [text sizeWithAttributes:@{NSFontAttributeName:font}].width;
        if (width > box.size.width) font = [font fontWithSize:font.pointSize * MAX(.7,box.size.width/width)];
    }
    box.origin.y = round(CGRectGetMidY(box)-font.lineHeight/2);
    box.size.height = ceil(font.lineHeight);
    NSDictionary *attributes = @{NSFontAttributeName:font,NSForegroundColorAttributeName:color,
                                 NSParagraphStyleAttributeName:numeric ? numberStyle : labelStyle};
    if (query.length) {
        NSRange match = [text rangeOfString:query options:NSCaseInsensitiveSearch];
        if (match.location != NSNotFound) {
            NSMutableAttributedString *marked = [[NSMutableAttributedString alloc] initWithString:text attributes:attributes];
            [marked addAttribute:NSForegroundColorAttributeName value:EPTheme.accent range:match];
            [marked drawInRect:box];
            return;
        }
    }
    [text drawInRect:box withAttributes:attributes];
}

@interface EPProcessRow : UIView
@property(nonatomic,readonly) NSDictionary *row;
@property(nonatomic) BOOL emphasized;
- (void)show:(NSDictionary *)row search:(NSString *)search;
@end

@implementation EPProcessRow {
    NSString *_query, *_memory, *_load;
    UIImage *_icon;
    UIFont *_nameFont, *_bundleFont, *_pidFont, *_valueFont;
}
- (UIFont *)font:(CGFloat)size {
    return [UIFontMetrics.defaultMetrics scaledFontForFont:[EPTheme mono:size weight:UIFontWeightMedium]
                                         maximumPointSize:size*1.2 compatibleWithTraitCollection:self.traitCollection];
}
- (void)traitCollectionDidChange:(UITraitCollection *)previous {
    [super traitCollectionDidChange:previous];
    if (![previous.preferredContentSizeCategory isEqual:self.traitCollection.preferredContentSizeCategory]) {
        _nameFont = nil;
        [self setNeedsDisplay];
    }
}
- (void)setEmphasized:(BOOL)emphasized {
    if (_emphasized == emphasized) return;
    _emphasized = emphasized;
    [self setNeedsDisplay];
}
- (void)show:(NSDictionary *)row search:(NSString *)search {
    if (_row == row && [_query isEqual:search]) return;
    BOOL same = [_row[@"id"] isEqual:row[@"id"]] && [_row[@"name"] isEqual:row[@"name"]] &&
                [_row[@"uid"] isEqual:row[@"uid"]] &&
                (_row[@"bundle"] == row[@"bundle"] || [_row[@"bundle"] isEqual:row[@"bundle"]]);
    if (!same) {
        _icon = EPProcessIcon(row);
        if (_icon.isSymbolImage || _icon.renderingMode == UIImageRenderingModeAlwaysTemplate)
            _icon = [_icon imageWithTintColor:EPTheme.subtext renderingMode:UIImageRenderingModeAlwaysOriginal];
    }
    NSString *memory = EPBytes([row[@"resident"] unsignedLongLongValue]);
    NSString *load = cpu(row);
    BOOL changed = !same || ![_query isEqual:search] || ![_memory isEqual:memory] || ![_load isEqual:load] ||
                   ([_row[@"pct"] doubleValue] >= 100) != ([row[@"pct"] doubleValue] >= 100);
    _row = row;
    _query = search;
    _memory = memory;
    _load = load;
    if (changed) [self setNeedsDisplay];
}
- (void)drawRect:(CGRect)rect {
    [(_emphasized ? EPTheme.cardAlt : EPTheme.card) setFill];
    UIRectFill(rect);
    if (!_row) return;
    if (!_nameFont) {
        _nameFont = [self font:17];
        _bundleFont = [self font:13];
        _pidFont = [self font:15];
        _valueFont = [self font:16];
    }
    EPProcessColumns c = columns(self.bounds.size,NO,[_row[@"bundle"] length] > 0);
    CGSize size = _icon.size;
    if (size.width > 0 && size.height > 0) {
        CGFloat scale = c.icon.size.width / MAX(size.width,size.height);
        [_icon drawInRect:CGRectInset(c.icon,(c.icon.size.width-size.width*scale)/2,(c.icon.size.height-size.height*scale)/2)];
    }
    drawField(_row[@"name"],c.title,_nameFont,EPTheme.text,NO,_query);
    drawField(_row[@"bundle"],c.identifier,_bundleFont,EPTheme.subtext,NO,_query);
    drawField([_row[@"pid"] stringValue],c.pid,_pidFont,EPTheme.subtext,YES,nil);
    drawField(_memory,c.memory,_valueFont,EPTheme.text,YES,nil);
    drawField(_load,c.load,_valueFont,[_row[@"pct"] doubleValue] >= 100 ? EPTheme.orange : EPTheme.accent,YES,nil);
    CGFloat line = 1/self.contentScaleFactor;
    [EPTheme.divider setFill];
    UIRectFill(CGRectMake(66,self.bounds.size.height-line,MAX(0,self.bounds.size.width-82),line));
}
@end

@interface EPProcessCell : UITableViewCell
@property(nonatomic,readonly) NSDictionary *row;
- (void)show:(NSDictionary *)row search:(NSString *)search;
@end

@implementation EPProcessCell {
    EPProcessRow *_content;
}
- (instancetype)initWithStyle:(UITableViewCellStyle)style reuseIdentifier:(NSString *)identifier {
    if ((self = [super initWithStyle:style reuseIdentifier:identifier])) {
        self.backgroundColor = UIColor.clearColor;
        _content = [[EPProcessRow alloc] initWithFrame:self.contentView.bounds];
        _content.opaque = YES;
        _content.clearsContextBeforeDrawing = NO;
        _content.userInteractionEnabled = NO;
        _content.contentMode = UIViewContentModeRedraw;
        _content.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        [self.contentView addSubview:_content];
        self.isAccessibilityElement = YES;
        self.accessibilityTraits = UIAccessibilityTraitButton;
    }
    return self;
}
- (NSDictionary *)row { return _content.row; }
- (NSString *)accessibilityLabel { return self.row[@"name"]; }
- (NSString *)accessibilityValue { return processValue(self.row); }
- (void)setHighlighted:(BOOL)highlighted animated:(BOOL)animated {
    [super setHighlighted:highlighted animated:animated];
    _content.emphasized = highlighted || self.selected;
}
- (void)setSelected:(BOOL)selected animated:(BOOL)animated {
    [super setSelected:selected animated:animated];
    _content.emphasized = selected || self.highlighted;
}
- (void)show:(NSDictionary *)row search:(NSString *)search {
    if (![self.row[@"id"] isEqual:row[@"id"]])
        self.accessibilityIdentifier = [@"process." stringByAppendingString:[row[@"pid"] stringValue]];
    [_content show:row search:search];
}
@end

static NSString *stateName(NSNumber *state) {
    switch (state.intValue) {
        case TH_STATE_RUNNING: return @"运行";
        case TH_STATE_STOPPED: return @"暂停";
        case TH_STATE_WAITING: return @"等待";
        case TH_STATE_UNINTERRUPTIBLE: return @"不可中断";
        case TH_STATE_HALTED: return @"已停止";
        default: return @"未知";
    }
}

@interface EPProcessDetails : UITableViewController
- (instancetype)initWithRow:(NSDictionary *)row;
@end

@implementation EPProcessDetails {
    NSDictionary *_row;
    NSArray *_fields, *_threads;
    NSString *_message;
    BOOL _expanded;
}
- (instancetype)initWithRow:(NSDictionary *)row {
    if ((self = [super initWithStyle:UITableViewStyleInsetGrouped])) _row = row;
    return self;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = _row[@"name"];
    self.tableView.backgroundColor = EPTheme.background;
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"完成" style:UIBarButtonItemStyleDone
                                                                          target:self action:@selector(close)];
    _message = @"读取进程详情";
    NSDictionary *row = _row;
    __weak EPProcessDetails *weak = self;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        NSError *error = nil;
        NSDictionary *detail = [EPClient processDetail:row error:&error];
        dispatch_async(dispatch_get_main_queue(),^{ [weak display:detail error:error]; });
    });
}
- (void)close { [self dismissViewControllerAnimated:YES completion:nil]; }
- (void)display:(NSDictionary *)detail error:(NSError *)error {
    _message = error.localizedDescription;
    if (!detail) { [self.tableView reloadData]; return; }
    _threads = detail[@"items"];
    NSMutableArray *fields = [@[@[@"PID",_row[@"pid"]],@[@"父进程 PID",detail[@"ppid"]],
        @[@"用户 UID",_row[@"uid"]],@[@"用户组 GID",detail[@"gid"]],@[@"CPU 占用（单核 100%）",cpu(_row)],
        @[@"常驻内存",EPBytes([_row[@"resident"] unsignedLongLongValue])]] mutableCopy];
    if (detail[@"footprint"]) [fields addObject:@[@"物理内存足迹",EPBytes([detail[@"footprint"] unsignedLongLongValue])]];
    NSDictionary *states = @{@1:@"创建中",@2:@"可运行",@3:@"休眠",@4:@"已暂停",@5:@"已退出"};
    [fields addObject:@[@"进程状态",states[detail[@"status"]] ?: detail[@"status"]]];
    if (_row[@"bundle"]) [fields addObject:@[@"应用标识",_row[@"bundle"]]];
    if (_row[@"path"]) [fields addObject:@[@"可执行文件",_row[@"path"]]];
    NSDate *start = [NSDate dateWithTimeIntervalSince1970:[detail[@"start"] doubleValue]];
    [fields addObject:@[@"启动时间",[NSDateFormatter localizedStringFromDate:start dateStyle:NSDateFormatterMediumStyle timeStyle:NSDateFormatterMediumStyle]]];
    for (NSArray *item in @[@[@"优先级",@"priority"],@[@"文件描述符",@"files"],@[@"上下文切换",@"switches"],
                             @[@"缺页次数",@"faults"],@[@"页面读入",@"pageins"],@[@"运行中的线程",@"running"],@[@"全部线程",@"threads"]])
        [fields addObject:@[item[0],detail[item[1]]]];
    _fields = fields;
    [self.tableView reloadData];
}
- (NSInteger)numberOfSectionsInTableView:(UITableView *)tableView {
    (void)tableView;
    return _expanded ? 2 : 1;
}
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    (void)table;
    return section ? _threads.count : _fields.count;
}
- (NSString *)tableView:(UITableView *)table titleForHeaderInSection:(NSInteger)section {
    (void)table;
    return section ? [NSString stringWithFormat:@"已读取 %lu 个线程 · 按累计 CPU 用时排序",(unsigned long)_threads.count] : _message ?: @"进程快照";
}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    UITableViewCell *cell = [table dequeueReusableCellWithIdentifier:@"field"] ?: [[UITableViewCell alloc] initWithStyle:UITableViewCellStyleDefault reuseIdentifier:@"field"];
    UIListContentConfiguration *config;
    BOOL toggle = path.section == 0 && path.row == (NSInteger)_fields.count-1 && _threads.count;
    if (path.section == 0) {
        NSArray *item = _fields[path.row];
        config = UIListContentConfiguration.valueCellConfiguration;
        config.text = item[0];
        config.secondaryText = [item[1] description];
        config.secondaryTextProperties.numberOfLines = 0;
        config.secondaryTextProperties.lineBreakMode = NSLineBreakByCharWrapping;
        if (toggle) {
            config.textProperties.color = EPTheme.accent;
            config.image = [UIImage systemImageNamed:_expanded ? @"chevron.up" : @"chevron.down"];
        }
    } else {
        NSDictionary *thread = _threads[path.row];
        config = UIListContentConfiguration.subtitleCellConfiguration;
        config.text = [thread[@"name"] length] ? thread[@"name"] : [NSString stringWithFormat:@"TID %@",thread[@"tid"]];
        config.secondaryText = [NSString stringWithFormat:@"%@    %@    优先级 %@    %.2f ms",thread[@"tid"],stateName(thread[@"state"]),thread[@"priority"],[thread[@"time"] doubleValue]/1e6];
    }
    cell.contentConfiguration = config;
    cell.selectionStyle = toggle ? UITableViewCellSelectionStyleDefault : UITableViewCellSelectionStyleNone;
    cell.backgroundColor = EPTheme.card;
    return cell;
}
- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)path {
    [table deselectRowAtIndexPath:path animated:NO];
    if (path.section || path.row != (NSInteger)_fields.count-1 || !_threads.count) return;
    _expanded = !_expanded;
    [table reloadData];
    if (_expanded) [table scrollToRowAtIndexPath:[NSIndexPath indexPathForRow:0 inSection:1] atScrollPosition:UITableViewScrollPositionMiddle animated:!UIAccessibilityIsReduceMotionEnabled()];
}
@end

@interface EPProcessList () <UITableViewDataSource,UITableViewDelegate,UITextFieldDelegate>
- (NSArray *)processElements;
- (void)present:(NSDictionary *)row;
@end

// UITableView 的虚拟行按位置取值。一次 AX 遍历可以跨过多次重新排序。
@interface EPProcessTable : UITableView
@end

@implementation EPProcessTable
- (NSArray *)accessibilityElements {
    return [(EPProcessList *)self.dataSource processElements];
}
- (NSInteger)accessibilityElementCount { return self.accessibilityElements.count; }
- (id)accessibilityElementAtIndex:(NSInteger)index {
    NSArray *elements = self.accessibilityElements;
    return (NSUInteger)index < elements.count ? elements[index] : nil;
}
- (NSInteger)indexOfAccessibilityElement:(id)element {
    return [self.accessibilityElements indexOfObjectIdenticalTo:element];
}
@end

@interface EPProcessElement : UIAccessibilityElement
@property(nonatomic,strong) NSDictionary *row;
@property(nonatomic,strong) NSIndexPath *path;
@end

@implementation EPProcessElement
- (NSString *)accessibilityLabel { return _row[@"name"]; }
- (NSString *)accessibilityValue { return processValue(_row); }
- (CGRect)accessibilityFrame {
    UITableView *table = self.accessibilityContainer;
    if (!table || !_path) return CGRectZero;
    return UIAccessibilityConvertFrameToScreenCoordinates([table rectForRowAtIndexPath:_path],table);
}
- (void)accessibilityElementDidBecomeFocused {
    UITableView *table = self.accessibilityContainer;
    if (_path && !table.tracking && !table.decelerating && ![table.indexPathsForVisibleRows containsObject:_path])
        [table scrollToRowAtIndexPath:_path atScrollPosition:UITableViewScrollPositionNone animated:NO];
}
- (BOOL)accessibilityActivate {
    UITableView *table = self.accessibilityContainer;
    EPProcessList *list = (EPProcessList *)table.dataSource;
    if (!_path || !list.window || list.hidden) return NO;
    [list present:_row];
    return YES;
}
@end

static NSArray *processSections(NSArray *processes, NSString *query, NSUInteger scope, NSUInteger order, BOOL grouped) {
    NSMutableOrderedSet *pids = [NSMutableOrderedSet orderedSetWithCapacity:processes.count];
    NSMutableDictionary *latest = [NSMutableDictionary dictionaryWithCapacity:processes.count];
    for (NSDictionary *row in processes) {
        NSNumber *pid = row[@"pid"];
        [pids addObject:pid];
        latest[pid] = row;
    }
    NSMutableArray *rows = [NSMutableArray arrayWithCapacity:pids.count];
    for (NSNumber *pid in pids) {
        NSDictionary *row = latest[pid];
        if (scope < 2 && (scope == 0) != (row[@"bundle"] != nil)) continue;
        if (query.length && ![row[@"name"] localizedCaseInsensitiveContainsString:query] &&
            ![row[@"bundle"] localizedCaseInsensitiveContainsString:query] &&
            ![pid.stringValue containsString:query] &&
            ![[row[@"path"] lastPathComponent] localizedCaseInsensitiveContainsString:query]) continue;
        [rows addObject:row];
    }
    if (order < 4) {
        NSString *key = @[@"pct",@"resident",@"pid",@"uid"][order];
        [rows sortUsingDescriptors:@[[NSSortDescriptor sortDescriptorWithKey:key ascending:order >= 2],
                                     [NSSortDescriptor sortDescriptorWithKey:@"pid" ascending:YES]]];
    }
    if (!grouped) return @[rows];
    NSMutableDictionary *byUser = [NSMutableDictionary dictionary];
    for (NSDictionary *row in rows) {
        NSNumber *uid = row[@"uid"];
        if (!byUser[uid]) byUser[uid] = [NSMutableArray array];
        [byUser[uid] addObject:row];
    }
    NSArray *uids = [byUser.allKeys sortedArrayUsingSelector:@selector(compare:)];
    return [byUser objectsForKeys:uids notFoundMarker:NSNull.null];
}

@implementation EPProcessList {
    EPGlass *_bar;
    EPProcessHeader *_header;
    UISearchTextField *_search;
    UIButton *_sort, *_filter, *_group;
    UILabel *_empty;
    NSArray *_processes, *_sections, *_elements;
    NSDictionary<NSString *,EPProcessElement *> *_elementsByID;
    NSString *_error, *_query, *_highlightedID;
    NSUInteger _order, _scope, _generation;
    BOOL _grouped, _showingGroups;
}
- (instancetype)initWithFrame:(CGRect)frame {
    if (!(self = [super initWithFrame:frame])) return nil;
    _table = [[EPProcessTable alloc] initWithFrame:CGRectZero style:UITableViewStylePlain];
    _table.dataSource = self;
    _table.delegate = self;
    _table.contentInsetAdjustmentBehavior = UIScrollViewContentInsetAdjustmentNever;
    _table.keyboardDismissMode = UIScrollViewKeyboardDismissModeOnDrag;
    _table.backgroundColor = EPTheme.card;
    _table.layer.cornerRadius = 20;
    _table.layer.cornerCurve = kCACornerCurveContinuous;
    _table.separatorStyle = UITableViewCellSeparatorStyleNone;
    _table.estimatedRowHeight = 0;
    _table.sectionHeaderTopPadding = 0;
    [_table registerClass:EPProcessCell.class forCellReuseIdentifier:@"process"];
    [self addSubview:_table];
    _empty = field(self,16,EPTheme.subtext,NO);
    _empty.textAlignment = NSTextAlignmentCenter;
    _header = [EPProcessHeader new];
    [self addSubview:_header];
    _group = [UIButton buttonWithType:UIButtonTypeSystem];
    _group.accessibilityLabel = @"按用户分组";
    [_group setImage:[UIImage systemImageNamed:@"person.2"] forState:UIControlStateNormal];
    [_group addTarget:self action:@selector(toggleGroup) forControlEvents:UIControlEventTouchUpInside];
    [self addSubview:_group];
    _bar = [EPGlass new];
    _bar.translatesAutoresizingMaskIntoConstraints = NO;
    [self addSubview:_bar];
    NSLayoutConstraint *width = [_bar.widthAnchor constraintEqualToAnchor:self.safeAreaLayoutGuide.widthAnchor constant:-28];
    width.priority = UILayoutPriorityDefaultHigh;
    [NSLayoutConstraint activateConstraints:@[width,[_bar.widthAnchor constraintLessThanOrEqualToConstant:730],
        [_bar.centerXAnchor constraintEqualToAnchor:self.safeAreaLayoutGuide.centerXAnchor],
        [_bar.heightAnchor constraintEqualToConstant:62],
        [_bar.bottomAnchor constraintEqualToAnchor:self.keyboardLayoutGuide.topAnchor constant:-10]]];
    _search = [UISearchTextField new];
    _search.placeholder = @"搜索进程名或 PID";
    _search.accessibilityLabel = _search.placeholder;
    _search.accessibilityTraits |= UIAccessibilityTraitSearchField;
    _search.accessibilityIdentifier = @"process.search";
    _search.autocapitalizationType = UITextAutocapitalizationTypeNone;
    _search.autocorrectionType = UITextAutocorrectionTypeNo;
    _search.returnKeyType = UIReturnKeySearch;
    _search.delegate = self;
    [_search addTarget:self action:@selector(changed) forControlEvents:UIControlEventEditingChanged];
    [_bar addSubview:_search];
    _sort = [UIButton buttonWithType:UIButtonTypeSystem];
    _filter = [UIButton buttonWithType:UIButtonTypeSystem];
    for (UIButton *button in @[_sort,_filter]) {
        button.showsMenuAsPrimaryAction = YES;
        button.titleLabel.font = [EPTheme font:15 weight:UIFontWeightMedium];
        button.titleLabel.adjustsFontSizeToFitWidth = YES;
        button.tintColor = EPTheme.text;
        [_bar addSubview:button];
    }
    NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
    _scope = [defaults objectForKey:@"process.filter"] ? MIN(2U,(NSUInteger)[defaults integerForKey:@"process.filter"]) : 2;
    _order = MIN(4U,(NSUInteger)[defaults integerForKey:@"process.order"]);
    _grouped = [defaults boolForKey:@"process.group"];
    [self menus];
    return self;
}
- (void)layoutSubviews {
    [super layoutSubviews];
    CGRect frame = self.safeAreaLayoutGuide.layoutFrame;
    CGFloat pad = frame.size.width < 530 ? 8 : 18;
    CGFloat width = MIN(1040,frame.size.width-2*pad), x = CGRectGetMidX(frame)-width/2;
    CGFloat y = CGRectGetMinY(frame);
    _header.frame = CGRectMake(x,y,width,46);
    _group.frame = CGRectMake(x+5,y,44,44);
    _table.frame = CGRectMake(x,y+46,width,MAX(0,CGRectGetMaxY(frame)-y-46));
    CGFloat rowHeight = width < 530 ? 80 : 65;
    if (_table.rowHeight != rowHeight) _table.rowHeight = rowHeight;
    CGFloat bottom = MAX(82,CGRectGetMaxY(frame)-CGRectGetMinY(_bar.frame)+10);
    UIEdgeInsets inset = UIEdgeInsetsMake(0,0,bottom,0);
    if (!UIEdgeInsetsEqualToEdgeInsets(_table.contentInset,inset)) {
        _table.contentInset = inset;
        _table.verticalScrollIndicatorInsets = inset;
    }
    _empty.frame = CGRectMake(x,y+104,width,40);
    CGFloat barWidth = _bar.bounds.size.width;
    CGFloat item = MIN(124,barWidth*.265);
    _search.frame = CGRectMake(14,11,MAX(0,barWidth-item*2-24),40);
    _sort.frame = CGRectMake(barWidth-2*item-8,6,item,50);
    _filter.frame = CGRectMake(barWidth-item-8,6,item,50);
}
- (void)menus {
    _group.tintColor = _grouped ? EPTheme.accent : EPTheme.subtext;
    _group.accessibilityValue = _grouped ? @"已开启" : @"已关闭";
    __weak EPProcessList *weak = self;
    for (UIButton *button in @[_sort,_filter]) {
        BOOL sort = button == _sort;
        NSArray *names = sort ? @[@"按 CPU",@"按内存",@"按 PID",@"按 UID",@"默认顺序"] : @[@"应用进程",@"其他进程",@"所有进程"];
        NSUInteger selected = sort ? _order : _scope;
        NSMutableArray *items = [NSMutableArray array];
        for (NSUInteger index = 0; index < names.count; ++index) {
            UIAction *action = [UIAction actionWithTitle:names[index] image:nil identifier:nil handler:^(UIAction *item) {
                (void)item;
                EPProcessList *list = weak;
                if (!list) return;
                if (sort) list->_order = index;
                else list->_scope = index;
                [NSUserDefaults.standardUserDefaults setInteger:index forKey:sort ? @"process.order" : @"process.filter"];
                [list menus];
                [list changed];
            }];
            if (index == selected) action.state = UIMenuElementStateOn;
            [items addObject:action];
        }
        button.menu = [UIMenu menuWithChildren:items];
        UIButtonConfiguration *style = UIButtonConfiguration.plainButtonConfiguration;
        style.title = names[selected];
        style.imagePlacement = NSDirectionalRectEdgeTrailing;
        style.image = [UIImage systemImageNamed:@"chevron.down" withConfiguration:[UIImageSymbolConfiguration configurationWithPointSize:10 weight:UIImageSymbolWeightSemibold]];
        style.imagePadding = 6;
        style.contentInsets = NSDirectionalEdgeInsetsMake(0,2,0,2);
        style.titleLineBreakMode = NSLineBreakByTruncatingTail;
        button.configuration = style;
        button.accessibilityLabel = sort ? @"进程排序" : @"进程筛选";
        button.accessibilityValue = names[selected];
    }
}
- (void)toggleGroup {
    _grouped = !_grouped;
    [NSUserDefaults.standardUserDefaults setBool:_grouped forKey:@"process.group"];
    [self menus];
    [self changed];
}
- (BOOL)textFieldShouldReturn:(UITextField *)textField {
    [textField resignFirstResponder];
    return YES;
}
- (void)changed {
    [self render];
    [_table setContentOffset:CGPointZero animated:NO];
}
- (void)focusProcess:(NSDictionary *)row {
    _search.text = [row[@"pid"] stringValue];
    _scope = 2;
    [self menus];
    [self changed];
    [self present:row];
}
- (void)updateProcesses:(NSArray *)rows error:(NSString *)error {
    if (_processes == rows && [_error isEqual:error]) return;
    _processes = rows;
    _error = error;
    [self render];
}
- (void)render {
    NSString *query = [_search.text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet] ?: @"";
    NSArray *processes = [_processes copy];
    NSUInteger order = _order, scope = _scope, generation = ++_generation;
    BOOL grouped = _grouped;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        NSArray *sections = processSections(processes,query,scope,order,grouped);
        dispatch_async(dispatch_get_main_queue(),^{
            if (generation == self->_generation) [self applySections:sections query:query];
        });
    });
}
- (void)applySections:(NSArray *)sections query:(NSString *)query {
    BOOL structureChanged = _showingGroups != _grouped || _sections.count != sections.count;
    NSUInteger count = 0;
    for (NSUInteger i = 0; i < sections.count; ++i) {
        NSArray *rows = sections[i];
        count += rows.count;
        if (structureChanged) continue;
        NSArray *old = _sections[i];
        structureChanged = old.count != rows.count ||
            (_grouped && ![old.firstObject[@"uid"] isEqual:rows.firstObject[@"uid"]]);
    }
    _sections = sections;
    _showingGroups = _grouped;
    _query = query;
    _header.title.text = [NSString stringWithFormat:@"%lu 个进程",(unsigned long)count];
    _empty.hidden = count != 0;
    _empty.text = _error.length ? _error : _processes.count ? @"没有匹配的进程" : @"等待系统进程列表";
    if (_elements) {
        _elements = nil;
        [self processElements];
    }
    if (structureChanged) {
        [_table reloadData];
    } else {
        for (NSIndexPath *path in _table.indexPathsForVisibleRows) {
            EPProcessCell *cell = (EPProcessCell *)[_table cellForRowAtIndexPath:path];
            [cell show:_sections[path.section][path.row] search:_query];
        }
    }
}
- (NSArray *)processElements {
    if (_elements) return _elements;
    NSMutableArray *ordered = [NSMutableArray array];
    NSMutableDictionary *current = [NSMutableDictionary dictionary];
    for (EPProcessElement *old in _elementsByID.allValues) old.path = nil;
    for (NSUInteger section = 0; section < _sections.count; ++section) {
        NSArray *rows = _sections[section];
        if (_showingGroups) {
            UIAccessibilityElement *heading = [[UIAccessibilityElement alloc] initWithAccessibilityContainer:_table];
            heading.accessibilityTraits = UIAccessibilityTraitHeader;
            heading.accessibilityLabel = [self tableView:_table titleForHeaderInSection:section];
            __weak UITableView *table = _table;
            heading.accessibilityFrameBlock = ^CGRect{
                UITableView *view = table;
                if (section >= (NSUInteger)view.numberOfSections) return CGRectZero;
                return UIAccessibilityConvertFrameToScreenCoordinates([view rectForHeaderInSection:section],view);
            };
            [ordered addObject:heading];
        }
        for (NSUInteger index = 0; index < rows.count; ++index) {
            NSDictionary *row = rows[index];
            NSString *key = row[@"id"];
            EPProcessElement *element = _elementsByID[key];
            if (!element) {
                element = [[EPProcessElement alloc] initWithAccessibilityContainer:_table];
                element.accessibilityTraits = UIAccessibilityTraitButton;
                element.accessibilityIdentifier = [@"process." stringByAppendingString:[row[@"pid"] stringValue]];
            }
            element.row = row;
            element.path = [NSIndexPath indexPathForRow:index inSection:section];
            current[key] = element;
            [ordered addObject:element];
        }
    }
    _elementsByID = current;
    _elements = ordered;
    return _elements;
}
- (NSInteger)numberOfSectionsInTableView:(UITableView *)table {
    (void)table;
    return _sections.count;
}
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {
    (void)table;
    return [_sections[section] count];
}
- (NSString *)tableView:(UITableView *)table titleForHeaderInSection:(NSInteger)section {
    (void)table;
    if (!_showingGroups) return nil;
    NSArray *rows = _sections[section];
    return [NSString stringWithFormat:@"UID %@    ·    %lu 个进程",rows.firstObject[@"uid"],(unsigned long)rows.count];
}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)path {
    EPProcessCell *cell = [table dequeueReusableCellWithIdentifier:@"process" forIndexPath:path];
    [cell show:_sections[path.section][path.row] search:_query];
    return cell;
}
- (void)tableView:(UITableView *)table willDisplayCell:(UITableViewCell *)cell forRowAtIndexPath:(NSIndexPath *)path {
    (void)table;
    // 预取后、进入屏幕前，排序和指标都可能已经变化。
    [(EPProcessCell *)cell show:_sections[path.section][path.row] search:_query];
}
- (void)tableView:(UITableView *)table didHighlightRowAtIndexPath:(NSIndexPath *)path {
    EPProcessCell *cell = [table cellForRowAtIndexPath:path];
    _highlightedID = cell.row[@"id"];
}
- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)path {
    EPProcessCell *cell = (EPProcessCell *)[table cellForRowAtIndexPath:path];
    [table deselectRowAtIndexPath:path animated:YES];
    NSString *pressed = _highlightedID;
    _highlightedID = nil;
    if (!cell.row || (pressed && ![pressed isEqual:cell.row[@"id"]])) return;
    [self present:cell.row];
}
- (void)present:(NSDictionary *)row {
    [_search resignFirstResponder];
    EPProcessDetails *details = [[EPProcessDetails alloc] initWithRow:row];
    UINavigationController *sheet = [[UINavigationController alloc] initWithRootViewController:details];
    sheet.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
    sheet.modalPresentationStyle = UIModalPresentationFormSheet;
    sheet.preferredContentSize = CGSizeMake(575,737);
    sheet.sheetPresentationController.prefersGrabberVisible = YES;
    sheet.sheetPresentationController.preferredCornerRadius = 30;
    self.presentDetail(sheet);
}
- (void)scrollViewWillBeginDragging:(UIScrollView *)scrollView {
    (void)scrollView;
    _highlightedID = nil;
    [_bar setScrolling:YES];
}
- (void)scrollViewDidEndDragging:(UIScrollView *)scrollView willDecelerate:(BOOL)decelerate {
    if (!decelerate) [self scrollViewDidEndDecelerating:scrollView];
}
- (void)scrollViewDidEndDecelerating:(UIScrollView *)scrollView {
    (void)scrollView;
    [_bar setScrolling:NO];
}
@end
