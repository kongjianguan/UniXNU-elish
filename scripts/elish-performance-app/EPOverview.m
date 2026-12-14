#import "EP.h"
#import <math.h>

static UILabel *reading(UIView *parent, NSString *text, CGFloat size, UIFontWeight weight, UIColor *color) {
    UILabel *view = [UILabel new];
    view.font = [UIFontMetrics.defaultMetrics scaledFontForFont:[EPTheme mono:size weight:weight]
                                              maximumPointSize:size * 1.22];
    view.adjustsFontForContentSizeCategory = YES;
    view.adjustsFontSizeToFitWidth = YES;
    view.minimumScaleFactor = .72;
    view.textColor = color;
    view.text = text;
    [parent addSubview:view];
    return view;
}

static void update(UILabel *label, NSString *text) {
    if (![label.text isEqualToString:text]) label.text = text;
}

static NSString *value(NSDictionary *data, NSString *key, int digits, NSString *unit) {
    return EPHas(data,key) ? EPMetric(data,key,digits,unit) : @"—";
}

static UIColor *violet(void) {
    return [UIColor colorWithRed:.69 green:.59 blue:1 alpha:1];
}

@interface EPInstrument : UIControl
@property(nonatomic,readonly) UILabel *heading, *number, *note, *secondary;
- (instancetype)initWithName:(NSString *)name color:(UIColor *)color;
- (void)setFraction:(CGFloat)fraction;
- (void)showHistory:(NSArray *)series key:(NSString *)key;
@end

@implementation EPInstrument {
    CAShapeLayer *_track, *_fill;
    UILabel *_ratio;
    UIImageView *_arrow;
    CAShapeLayer *_trend;
    UILabel *_time;
    NSArray *_series;
    NSString *_key;
}
- (instancetype)initWithName:(NSString *)name color:(UIColor *)color {
    if ((self = [super initWithFrame:CGRectZero])) {
        self.backgroundColor = EPTheme.card;
        self.layer.cornerRadius = 24;
        self.layer.cornerCurve = kCACornerCurveContinuous;
        self.isAccessibilityElement = YES;
        self.accessibilityLabel = name;
        self.accessibilityTraits = UIAccessibilityTraitButton;
        _track = [CAShapeLayer layer];
        _fill = [CAShapeLayer layer];
        for (CAShapeLayer *ring in @[_track, _fill]) {
            ring.lineCap = kCALineCapRound;
            ring.fillColor = nil;
            ring.strokeColor = (ring == _track ? EPTheme.cardAlt : color).CGColor;
            [self.layer addSublayer:ring];
        }
        _fill.strokeEnd = 0;
        _ratio = reading(self,@"—",21,UIFontWeightSemibold,color);
        _ratio.textAlignment = NSTextAlignmentCenter;
        _heading = reading(self,name,15,UIFontWeightMedium,EPTheme.subtext);
        _number = reading(self,@"—",28,UIFontWeightSemibold,EPTheme.text);
        _note = reading(self,@"",14,UIFontWeightMedium,EPTheme.text);
        _secondary = reading(self,@"",13,UIFontWeightRegular,EPTheme.subtext);
        _arrow = [[UIImageView alloc] initWithImage:[UIImage systemImageNamed:@"chevron.right"]];
        _arrow.tintColor = EPTheme.subtext;
        _arrow.contentMode = UIViewContentModeScaleAspectFit;
        [self addSubview:_arrow];
        _trend = [CAShapeLayer layer];
        _trend.strokeColor = color.CGColor;
        _trend.fillColor = nil;
        _trend.lineWidth = 1.8;
        _trend.lineJoin = kCALineJoinRound;
        _trend.lineCap = kCALineCapRound;
        [self.layer addSublayer:_trend];
        _time = reading(self,@"",12,UIFontWeightMedium,EPTheme.subtext);
        _time.textAlignment = NSTextAlignmentRight;
    }
    return self;
}
- (void)setHighlighted:(BOOL)highlighted {
    [super setHighlighted:highlighted];
    self.backgroundColor = highlighted ? EPTheme.cardAlt : EPTheme.card;
}
- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat width = self.bounds.size.width, height = self.bounds.size.height;
    CGFloat diameter = MIN(height - 42, MIN(108, width * .27));
    CGFloat left = width < 350 ? 14 : 23;
    CGPoint center = CGPointMake(left + diameter / 2, height / 2);
    UIBezierPath *path = [UIBezierPath bezierPathWithArcCenter:center radius:diameter * .444
                                                   startAngle:-M_PI_2 endAngle:M_PI*1.5 clockwise:YES];
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    for (CAShapeLayer *ring in @[_track,_fill]) {
        ring.frame = self.bounds;
        ring.path = path.CGPath;
        ring.lineWidth = diameter * .108;
    }
    [CATransaction commit];
    _ratio.frame = CGRectMake(left + .14*diameter,center.y-18,.72*diameter,36);
    CGFloat x = diameter + 2*left, y = (height - 112) / 2;
    BOOL compact = width < 535;
    CGFloat historyWidth = compact ? 0 : MIN(width*.37,width-x-260);
    CGFloat length = MAX(1,width-x-16-historyWidth);
    _heading.frame = CGRectMake(x,y,length-24,22);
    _arrow.frame = CGRectMake(width-31,y+3,11,16);
    _number.frame = CGRectMake(x,y+24,length,37);
    _note.frame = CGRectMake(x,y+66,length,22);
    _secondary.frame = CGRectMake(x,y+90,length,22);
    _time.hidden = _trend.hidden = compact;
    if (!compact) {
        _time.frame = CGRectMake(width-historyWidth-26,y+91,historyWidth,20);
        [CATransaction begin];
        [CATransaction setDisableActions:YES];
        _trend.frame = CGRectMake(width-historyWidth-26,y+18,historyWidth,64);
        [self drawHistory];
        [CATransaction commit];
    }
}
- (void)showHistory:(NSArray *)series key:(NSString *)key {
    _series = series;
    _key = key;
    [self setNeedsLayout];
}
- (void)drawHistory {
    UIBezierPath *line = [UIBezierPath bezierPath];
    double start = [_series.firstObject[@"x"] doubleValue];
    double span = [_series.lastObject[@"x"] doubleValue]-start;
    NSNumber *prior = nil;
    for (NSDictionary *point in _series) {
        double fraction = EPNumber(point,_key,NAN)/100;
        if (!isfinite(fraction) || span <= 0) { prior = nil; continue; }
        CGFloat x = _trend.bounds.size.width * ([point[@"x"] doubleValue]-start)/span;
        CGFloat y = _trend.bounds.size.height * (1-MIN(1,MAX(0,fraction)));
        if ([prior isEqual:point[@"segment"]]) [line addLineToPoint:CGPointMake(x,y)];
        else [line moveToPoint:CGPointMake(x,y)];
        prior = point[@"segment"];
    }
    _trend.path = line.CGPath;
    update(_time,line.empty ? @"" : [NSString stringWithFormat:@"最近 %.0f 秒",ceil(span)]);
}
- (void)setFraction:(CGFloat)fraction {
    CGFloat amount = isfinite(fraction) ? MAX(0, MIN(1, fraction)) : 0;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _fill.strokeEnd = amount;
    [CATransaction commit];
    update(_ratio,isfinite(fraction) ? [NSString stringWithFormat:@"%.0f%%",amount*100] : @"—");
    self.accessibilityValue = [@[_ratio.text,_number.text,_note.text,_secondary.text] componentsJoinedByString:@"，"];
}
@end

@interface EPCoreReadout : UIView
- (instancetype)initWithIndex:(NSUInteger)index;
- (void)showCore:(NSDictionary *)core history:(NSArray *)history;
@end

@implementation EPCoreReadout {
    NSUInteger _index;
    UILabel *_name, *_frequency, *_percent;
    CALayer *_bars[5];
    CGFloat _loads[5];
}
- (instancetype)initWithIndex:(NSUInteger)index {
    if ((self = [super initWithFrame:CGRectZero])) {
        _index = index;
        NSString *name = [NSString stringWithFormat:@"CPU %lu",(unsigned long)index];
        _name = reading(self,name,12,UIFontWeightMedium,EPTheme.subtext);
        _frequency = reading(self,@"—",17,UIFontWeightSemibold,EPTheme.text);
        _percent = reading(self,@"—",13,UIFontWeightSemibold,EPTheme.text);
        _percent.textAlignment = NSTextAlignmentRight;
        self.isAccessibilityElement = YES;
        self.accessibilityLabel = name;
        for (NSUInteger j=0;j<5;j++) {
            _bars[j] = [CALayer layer];
            _bars[j].cornerRadius = 3;
            _bars[j].maskedCorners = kCALayerMinXMinYCorner | kCALayerMaxXMinYCorner;
            [self.layer addSublayer:_bars[j]];
            _loads[j] = NAN;
        }
    }
    return self;
}
- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat width = self.bounds.size.width, h = self.bounds.size.height;
    _name.frame = CGRectMake(0,0,width*.53,19);
    _percent.frame = CGRectMake(width*.53,0,width*.47,19);
    _frequency.frame = CGRectMake(0,h-25,width,24);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    CGFloat stride = (width+4)/5;
    for (NSUInteger j=0;j<5;j++) {
        CGFloat load = _loads[j];
        CGFloat height = isfinite(load) ? MAX(2,MIN(1,load/100)*(h-56)) : 2;
        CALayer *bar = _bars[j];
        bar.frame = CGRectMake(j*stride,h-30-height,stride-4,height);
        UIColor *color = !isfinite(load) ? EPTheme.cardAlt : load > 85 ? EPTheme.bad : load > 65 ? EPTheme.orange : EPTheme.accent;
        bar.backgroundColor = color.CGColor;
        bar.opacity = .42 + j*.145;
    }
    [CATransaction commit];
}
- (void)showCore:(NSDictionary *)core history:(NSArray *)history {
    update(_frequency,value(core,@"mhz",0,@" MHz"));
    update(_percent,value(core,@"pct",0,@"%"));
    self.accessibilityValue = [NSString stringWithFormat:@"%@，%@",_frequency.text,_percent.text];
    for (NSInteger i=0;i<5;i++) {
        NSInteger at = (NSInteger)history.count - 5 + i;
        NSArray *cores = at >= 0 ? history[at] : nil;
        NSDictionary *item = _index < cores.count ? cores[_index] : nil;
        _loads[i] = [item[@"id"] unsignedIntegerValue] == _index ? EPNumber(item,@"pct",NAN) : NAN;
    }
    [self setNeedsLayout];
}
@end

@implementation EPOverview {
    EPInstrument *_memory, *_gpu;
    UIControl *_cpu, *_processes;
    UILabel *_chip, *_cpuLoad, *_cpuMetrics, *_temperature, *_processTitle;
    UIImageView *_icons[4];
    NSArray *_leaders;
    NSDictionary *_pressed;
    UILabel *_names[4], *_loads[4];
    EPCoreReadout *_cores[8];
    UIView *_separator;
    BOOL _wide, _narrow;
}
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        _memory = [[EPInstrument alloc] initWithName:@"系统管理内存  ·  含缓存" color:violet()];
        _gpu = [[EPInstrument alloc] initWithName:@"GPU" color:EPTheme.good];
        [_memory addTarget:self action:@selector(openMemory) forControlEvents:UIControlEventTouchUpInside];
        [_gpu addTarget:self action:@selector(openGPU) forControlEvents:UIControlEventTouchUpInside];
        [self addSubview:_memory];
        [self addSubview:_gpu];
        _cpu = [UIControl new];
        _cpu.backgroundColor = EPTheme.card;
        _cpu.layer.cornerRadius = 24;
        _cpu.layer.cornerCurve = kCACornerCurveContinuous;
        [self addSubview:_cpu];
        _chip = reading(_cpu,@"CPU   ·   Snapdragon 870",16,UIFontWeightSemibold,EPTheme.text);
        _cpuLoad = reading(_cpu,@"—",34,UIFontWeightMedium,EPTheme.accent);
        _temperature = reading(_cpu,@"—",16,UIFontWeightMedium,EPTheme.orange);
        _cpuMetrics = reading(_cpu,@"",13,UIFontWeightMedium,EPTheme.subtext);
        _processes = [UIControl new];
        [_processes addTarget:self action:@selector(pickProcess:event:) forControlEvents:UIControlEventTouchDown];
        [_processes addTarget:self action:@selector(openProcesses) forControlEvents:UIControlEventTouchUpInside];
        [_cpu addSubview:_processes];
        _processTitle = reading(_processes,@"CPU 占用排行",14,UIFontWeightSemibold,EPTheme.subtext);
        for (NSUInteger j=0;j<4;j++) {
            _icons[j] = [UIImageView new];
            _icons[j].contentMode = UIViewContentModeScaleAspectFit;
            _icons[j].tintColor = EPTheme.subtext;
            [_processes addSubview:_icons[j]];
            _names[j] = reading(_processes,@"",14,UIFontWeightMedium,EPTheme.text);
            _loads[j] = reading(_processes,@"",14,UIFontWeightMedium,EPTheme.accent);
            _loads[j].textAlignment = NSTextAlignmentRight;
        }
        _separator = [UIView new];
        _separator.backgroundColor = EPTheme.divider;
        [_cpu addSubview:_separator];
        for (NSUInteger i=0;i<8;i++) {
            _cores[i] = [[EPCoreReadout alloc] initWithIndex:i];
            _cores[i].userInteractionEnabled = NO;
            [_cpu addSubview:_cores[i]];
        }
        [_cpu addTarget:self action:@selector(openCPU) forControlEvents:UIControlEventTouchUpInside];
    }
    return self;
}
- (void)openMemory { self.showMetric(@"memory_pct"); }
- (void)openGPU { self.showMetric(@"gpu_pct"); }
- (void)openCPU { self.showMetric(@"cpu_pct"); }
- (void)pickProcess:(UIControl *)sender event:(UIEvent *)event {
    CGFloat y = [event.allTouches.anyObject locationInView:sender].y;
    NSInteger index = floor((y-24)/23);
    _pressed = index >= 0 && index < MIN(4,(NSInteger)_leaders.count) ? _leaders[index] : nil;
}
- (void)openProcesses { self.showProcesses(_pressed); _pressed = nil; }
- (CGSize)intrinsicContentSize {
    return CGSizeMake(UIViewNoIntrinsicMetric,_wide ? 427 : _narrow ? 1106 : 766);
}
- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat w = self.bounds.size.width;
    BOOL wide = w >= 870, narrow = w < 520;
    if (_wide != wide || _narrow != narrow) {
        _wide = wide;
        _narrow = narrow;
        [self invalidateIntrinsicContentSize];
    }
    CGFloat instrumentWidth = wide ? (w-14)/2 : w;
    _memory.frame = CGRectMake(0,0,instrumentWidth,wide ? 139 : 150);
    _gpu.frame = CGRectMake(wide ? instrumentWidth+14 : 0,wide ? 0 : 164,instrumentWidth,wide ? 139 : 150);
    CGFloat top = wide ? 151 : 328;
    _cpu.frame = CGRectMake(0,top,w,self.intrinsicContentSize.height-top);
    CGFloat pad = narrow ? 16 : 24, split = narrow ? w : floor(w * .48);
    _chip.frame = CGRectMake(pad,22,split-2*pad,24);
    _cpuLoad.frame = CGRectMake(pad,52,split*.48-pad,44);
    _temperature.frame = CGRectMake(split*.50,60,split*.50-pad,28);
    _cpuMetrics.frame = CGRectMake(pad,101,split-2*pad,21);
    CGFloat x = narrow ? pad : split + pad;
    _processes.frame = CGRectMake(x,narrow ? 135 : 14,MAX(1,w-x-pad),121);
    CGFloat right = _processes.bounds.size.width;
    _processTitle.frame = CGRectMake(0,0,right,22);
    for (NSUInteger j=0;j<4;j++) {
        _icons[j].frame = CGRectMake(0,27+j*23,17,17);
        _names[j].frame = CGRectMake(24,25+j*23,MAX(1,right-94),21);
        _loads[j].frame = CGRectMake(right-68,25+j*23,68,21);
    }
    CGFloat dividerY = narrow ? 270 : wide ? 139 : 146;
    _separator.frame = CGRectMake(pad,dividerY,MAX(1,w-2*pad),1);
    int columns = wide ? 8 : narrow ? 2 : 4;
    CGFloat gap = wide ? 24 : 32;
    CGFloat cellWidth = (w-2*pad-(columns-1)*gap)/columns;
    for (int i=0;i<8;i++) {
        _cores[i].frame = CGRectMake(pad+(i%columns)*(cellWidth+gap),dividerY+16+(i/columns)*(narrow ? 122 : 135),
                                     MAX(cellWidth,1),wide ? 103 : narrow ? 108 : 117);
    }
}
- (void)updateSample:(NSDictionary *)s series:(NSArray *)series history:(NSArray *)history processes:(NSArray *)processes {
    NSDictionary *p = series.lastObject;
    uint64_t total = [s[@"physical_bytes"] unsignedLongLongValue], available = [s[@"free_bytes"] unsignedLongLongValue];
    BOOL valid = total && s[@"free_bytes"] && available <= total;
    update(_memory.number,valid ? [NSString stringWithFormat:@"%@ / %@",EPBytes(total-available),EPBytes(total)] : @"—");
    update(_memory.note,valid ? [NSString stringWithFormat:@"压力%@    空闲 %@",EPMemoryPressure(s),EPBytes(available)] : @"等待系统内存统计");
    _memory.note.textColor = [s[@"memory_pressure"] isEqual:@"critical"] ? EPTheme.bad :
        [s[@"memory_pressure"] isEqual:@"warning"] ? EPTheme.orange : EPTheme.text;
    update(_memory.secondary,s[@"file_backed_bytes"] && s[@"compressor_bytes"] ? [NSString stringWithFormat:@"文件页 %@    压缩 %@",
        EPBytes([s[@"file_backed_bytes"] unsignedLongLongValue]),EPBytes([s[@"compressor_bytes"] unsignedLongLongValue])] : @"");
    [_memory setFraction:valid ? (double)(total-available)/total : NAN];
    [_memory showHistory:series key:@"memory_pct"];
    update(_gpu.number,value(s,@"gpu_mhz",0,@" MHz"));
    update(_gpu.note,@"Qualcomm Adreno 650");
    update(_gpu.secondary,s[@"gpu_us"] ? [NSString stringWithFormat:@"应用绘制   %.2f ms",[s[@"gpu_us"] doubleValue]/1000] : @"Metal   ·   Turnip");
    [_gpu setFraction:EPNumber(p,@"gpu_pct",NAN)/100];
    [_gpu showHistory:series key:@"gpu_pct"];
    update(_cpuLoad,value(s,@"cpu_pct",1,@"%"));
    update(_temperature,value(s,@"temp_c",1,@" °C"));
    update(_cpuMetrics,[@"最高频率   " stringByAppendingString:value(p,@"core_mhz",0,@" MHz")]);
    update(_processTitle,[NSString stringWithFormat:@"CPU 占用排行   ·   %lu 个进程",(unsigned long)processes.count]);
    _leaders = processes;
    NSUInteger index = 0;
    for (NSDictionary *row in processes) {
        if (!row[@"pct"]) continue;
        _icons[index].image = EPProcessIcon(row);
        update(_names[index],row[@"name"]);
        update(_loads[index],value(row,@"pct",1,@"%"));
        if (++index == 4) break;
    }
    for (;index<4;index++) {
        _icons[index].image = nil;
        update(_names[index],index==0 ? @"等待连续采样" : @"");
        update(_loads[index],@"");
    }
    NSArray *cores = s[@"cores"];
    for (NSUInteger i=0;i<8;i++) {
        NSDictionary *core = i < cores.count ? cores[i] : nil;
        [_cores[i] showCore:[core[@"id"] unsignedIntegerValue] == i ? core : nil history:history];
    }
}
@end
