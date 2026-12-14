#import "EPReplayStats.h"
#import <math.h>

static UIStackView *row(NSArray<UIView *> *views) {
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:views];
    stack.spacing = 8;
    stack.distribution = UIStackViewDistributionFillEqually;
    return stack;
}

static void fill(UIView *child, UIView *parent) {
    child.translatesAutoresizingMaskIntoConstraints = NO;
    [parent addSubview:child];
    [NSLayoutConstraint activateConstraints:@[
        [child.topAnchor constraintEqualToAnchor:parent.topAnchor],
        [child.bottomAnchor constraintEqualToAnchor:parent.bottomAnchor],
        [child.leadingAnchor constraintEqualToAnchor:parent.leadingAnchor],
        [child.trailingAnchor constraintEqualToAnchor:parent.trailingAnchor]]];
}

@implementation EPReplayStats {
    UILabel *_heading;
    UIStackView *_rates, *_extras;
    EPStatTile *_tiles[8];
    UIButton *_buttons[8];
    NSUInteger _indices[8];
}

- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        _heading = [UILabel new];
        _heading.font = [EPTheme mono:13 weight:UIFontWeightMedium];
        _heading.textColor = EPTheme.subtext;
        _heading.numberOfLines = 0;
        _heading.accessibilityIdentifier = @"replay.page";
        NSArray *captions = @[@"平均帧率",@"最高帧率",@"最低帧率",@"帧率波动",
                              @"最低 5% 均值",@"最长帧间隔",@"平均芯片温度",@"平均放电功率"];
        for (NSUInteger i = 0; i < captions.count; i++) {
            EPStatTile *tile = [[EPStatTile alloc] initWithCaption:captions[i]];
            tile.userInteractionEnabled = NO;
            tile.backgroundColor = [EPTheme.cardAlt colorWithAlphaComponent:.55];
            tile.layer.borderColor = [UIColor colorWithWhite:1 alpha:.09].CGColor;
            tile.layer.borderWidth = .75;
            tile.captionLabel.adjustsFontSizeToFitWidth = YES;
            tile.valueLabel.font = [EPTheme mono:23 weight:UIFontWeightSemibold];
            UIButton *button = [UIButton buttonWithType:UIButtonTypeCustom];
            button.tag = i;
            button.accessibilityLabel = captions[i];
            button.accessibilityIdentifier = [@"replay.stat." stringByAppendingString:
                @[@"mean",@"max",@"min",@"deviation",@"low5",@"interval",@"temperature",@"power"][i]];
            [button addTarget:self action:@selector(openMetric:) forControlEvents:UIControlEventTouchUpInside];
            fill(tile,button);
            _buttons[i] = button;
            _tiles[i] = tile;
        }
        _rates = row(@[row(@[_buttons[0],_buttons[1]]),row(@[_buttons[2],_buttons[3]])]);
        _extras = row(@[row(@[_buttons[4],_buttons[5]]),row(@[_buttons[6],_buttons[7]])]);
        UIStackView *content = [[UIStackView alloc] initWithArrangedSubviews:@[_heading,_rates,_extras]];
        content.axis = UILayoutConstraintAxisVertical;
        content.spacing = 8;
        fill(content,self);
    }
    return self;
}

- (void)layoutSubviews {
    [super layoutSubviews];
    UILayoutConstraintAxis axis = self.bounds.size.width < 530 ? UILayoutConstraintAxisVertical : UILayoutConstraintAxisHorizontal;
    if (_rates.axis != axis) _rates.axis = _extras.axis = axis;
}

- (void)openMetric:(UIButton *)sender {
    NSString *key = @[@"fps",@"fps",@"fps",@"fps",@"fps",@"frame_ms",@"temp_c",@"power_mw"][sender.tag];
    if (self.locate) self.locate(key,_indices[sender.tag]);
}

- (void)tile:(NSUInteger)i value:(double)value unit:(NSString *)unit detail:(NSString *)detail
       point:(NSDictionary *)point color:(UIColor *)color {
    BOOL valid = isfinite(value);
    NSString *text = valid ? [NSString stringWithFormat:@"%.*f %@",i == 5 ? 3 : 2,value,unit] : @"不可用";
    if (point) detail = [NSString stringWithFormat:@"%@ · 样本 %@",EPDuration([point[@"x"] doubleValue]),point[@"seq"]];
    if (!valid) detail = @"缺少有效读数";
    [_tiles[i] setValue:text detail:detail tint:valid ? color : EPTheme.subtext];
    _indices[i] = point ? [point[@"index"] unsignedIntegerValue] : NSNotFound;
    _buttons[i].enabled = valid;
    _buttons[i].accessibilityValue = [NSString stringWithFormat:@"%@，%@",text,detail];
    _buttons[i].accessibilityHint = valid ? (point ? @"定位到样本" : @"查看曲线") : nil;
}

- (void)updateRecording:(EPRecording *)recording {
    NSMutableArray<NSDictionary *> *rates = [NSMutableArray array];
    NSDictionary *peak = nil, *maximum = nil;
    double duration = 0, intervals = 0, mean = 0, varianceSum = 0, temperature = 0, power = 0;
    NSUInteger temperatures = 0, powers = 0;
    for (NSDictionary *point in recording.points) {
        if (point[@"temp_c"]) {
            temperature += [point[@"temp_c"] doubleValue];
            temperatures++;
        }
        if (point[@"power_mw"]) {
            power += [point[@"power_mw"] doubleValue];
            powers++;
        }
        if (!point[@"fps"]) continue;
        [rates addObject:point];
        duration += [point[@"duration_us"] doubleValue];
        intervals += [point[@"intervals"] doubleValue];
        double fps = [point[@"fps"] doubleValue];
        double delta = fps - mean;
        mean += delta / rates.count;
        varianceSum += delta * (fps - mean);
        if (!maximum || fps > [maximum[@"fps"] doubleValue]) maximum = point;
        if (!peak || [point[@"frame_ms"] compare:peak[@"frame_ms"]] == NSOrderedDescending) peak = point;
    }
    [rates sortWithOptions:NSSortStable usingComparator:^NSComparisonResult(NSDictionary *left, NSDictionary *right) {
        return [left[@"fps"] compare:right[@"fps"]];
    }];
    NSUInteger lowCount = (rates.count + 19) / 20;
    double lowSum = 0;
    for (NSUInteger i = 0; i < lowCount; i++) lowSum += [rates[i][@"fps"] doubleValue];
    _heading.text = recording.points.count ? [NSString stringWithFormat:@"第 %lu / %lu 页     %@ – %@     帧率有效样本 %lu / %lu",
        (unsigned long)recording.page+1,(unsigned long)recording.pages,
        EPDuration([recording.points.firstObject[@"x"] doubleValue]),EPDuration([recording.points.lastObject[@"x"] doubleValue]),
        (unsigned long)rates.count,(unsigned long)recording.points.count] : @"当前筛选没有样本";
    [self tile:0 value:duration ? intervals*1e6/duration : NAN unit:@"FPS" detail:@"按间隔总时长计算" point:nil color:EPTheme.accent];
    [self tile:1 value:EPNumber(maximum,@"fps",NAN) unit:@"FPS" detail:@"" point:maximum color:EPTheme.good];
    [self tile:2 value:EPNumber(rates.firstObject,@"fps",NAN) unit:@"FPS" detail:@"" point:rates.firstObject color:EPTheme.orange];
    double deviation = rates.count > 1 ? sqrt(varianceSum/rates.count) : NAN;
    NSString *variation = isfinite(deviation) && mean > 0 ?
        [NSString stringWithFormat:@"标准差 · 变异系数 %.1f%%",100*deviation/mean] : @"样本帧率标准差";
    [self tile:3 value:deviation unit:@"FPS" detail:variation point:nil color:EPTheme.text];
    [self tile:4 value:lowCount ? lowSum/lowCount : NAN unit:@"FPS" detail:[NSString stringWithFormat:@"最低的 %lu 个样本",(unsigned long)lowCount]
          point:nil color:EPTheme.warn];
    [self tile:5 value:EPNumber(peak,@"frame_ms",NAN) unit:@"ms" detail:@"" point:peak color:EPTheme.orange];
    [self tile:6 value:temperatures ? temperature/temperatures : NAN unit:@"°C" detail:[NSString stringWithFormat:@"%lu 个样本",(unsigned long)temperatures]
          point:nil color:EPTheme.text];
    [self tile:7 value:powers ? power/powers/1000 : NAN unit:@"W" detail:[NSString stringWithFormat:@"%lu 个样本",(unsigned long)powers]
          point:nil color:EPTheme.text];
}
@end

@implementation EPReplayDistribution {
    NSArray<NSDictionary *> *_events;
    NSMutableArray<NSDictionary *> *_ranges[4];
    NSUInteger _longest[4];
    UIButton *_buttons[4];
    UIProgressView *_bars[4];
    NSInteger _selected;
    UILabel *_caption;
}

- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        self.axis = UILayoutConstraintAxisVertical;
        self.spacing = 4;
        _caption = [UILabel new];
        _caption.font = [EPTheme font:13 weight:UIFontWeightMedium];
        _caption.numberOfLines = 0;
        _caption.textColor = EPTheme.subtext;
        [self addArrangedSubview:_caption];
        NSArray *names = @[@"≤ 33.333",@"(33.333, 50]",@"(50, 100]",@"> 100"];
        NSArray *limits = @[@"不超过 33.333",@"超过 33.333 至 50",@"超过 50 至 100",@"超过 100"];
        NSArray *colors = @[EPTheme.accent,EPTheme.warn,EPTheme.orange,EPTheme.bad];
        for (NSUInteger i = 0; i < names.count; i++) {
            UIButton *button = [UIButton buttonWithType:UIButtonTypeCustom];
            button.tag = i;
            button.layer.cornerRadius = 10;
            button.accessibilityLabel = [limits[i] stringByAppendingString:@" 毫秒"];
            button.accessibilityIdentifier = [NSString stringWithFormat:@"replay.range.%lu",(unsigned long)i];
            [button addTarget:self action:@selector(choose:) forControlEvents:UIControlEventTouchUpInside];
            UILabel *range = [UILabel new];
            range.text = names[i];
            range.font = [EPTheme mono:13 weight:UIFontWeightMedium];
            range.textColor = EPTheme.text;
            UIProgressView *bar = [[UIProgressView alloc] initWithProgressViewStyle:UIProgressViewStyleBar];
            bar.userInteractionEnabled = NO;
            bar.progressTintColor = colors[i];
            bar.trackTintColor = EPTheme.divider;
            [button addSubview:range];
            [button addSubview:bar];
            range.translatesAutoresizingMaskIntoConstraints = bar.translatesAutoresizingMaskIntoConstraints = NO;
            button.contentHorizontalAlignment = UIControlContentHorizontalAlignmentRight;
            button.titleLabel.font = [EPTheme mono:14 weight:UIFontWeightSemibold];
            button.contentEdgeInsets = UIEdgeInsetsMake(0,0,0,8);
            [button setTitleColor:colors[i] forState:UIControlStateNormal];
            [NSLayoutConstraint activateConstraints:@[
                [button.heightAnchor constraintEqualToConstant:44],
                [range.leadingAnchor constraintEqualToAnchor:button.leadingAnchor constant:8],
                [range.centerYAnchor constraintEqualToAnchor:button.centerYAnchor],
                [bar.leadingAnchor constraintEqualToAnchor:button.leadingAnchor constant:90],
                [bar.trailingAnchor constraintEqualToAnchor:button.trailingAnchor constant:-75],
                [bar.centerYAnchor constraintEqualToAnchor:button.centerYAnchor]]];
            [self addArrangedSubview:button];
            _buttons[i] = button;
            _bars[i] = bar;
        }
    }
    return self;
}

- (void)updateEvents:(NSArray<NSDictionary *> *)events {
    _events = events;
    _selected = UISegmentedControlNoSegment;
    NSUInteger timed = 0;
    for (NSUInteger i = 0; i < 4; i++) {
        _ranges[i] = [NSMutableArray array];
        _longest[i] = 0;
    }
    for (NSDictionary *event in events) {
        if (!event[@"frame"]) continue;
        uint64_t dt = [event[@"frame"][@"dt"] unsignedLongLongValue];
        NSUInteger i = (dt > 33333) + (dt > 50000) + (dt > 100000);
        NSMutableArray *range = _ranges[i];
        if (!range.count || dt > [range[_longest[i]][@"frame"][@"dt"] unsignedLongLongValue]) _longest[i] = range.count;
        [range addObject:event];
        timed++;
    }
    self.hidden = !timed;
    _caption.text = timed == events.count ? @"间隔分布（ms） · 点击筛选并定位最长间隔" :
        [NSString stringWithFormat:@"间隔分布（ms） · 仅统计有时长的 %lu 个间隔",(unsigned long)timed];
    for (NSUInteger i = 0; i < 4; i++) {
        NSUInteger count = _ranges[i].count;
        _bars[i].progress = timed ? (float)count/timed : 0;
        [_buttons[i] setTitle:[NSString stringWithFormat:@"%lu",(unsigned long)count] forState:UIControlStateNormal];
        _buttons[i].enabled = count > 0;
        _buttons[i].accessibilityValue = [NSString stringWithFormat:@"%lu 个间隔",(unsigned long)count];
    }
    [self updateSelection];
}

- (void)updateSelection {
    for (NSInteger i = 0; i < 4; i++) {
        BOOL selected = _selected == i;
        _buttons[i].selected = selected;
        _buttons[i].backgroundColor = selected ? [EPTheme.accent colorWithAlphaComponent:.18] : UIColor.clearColor;
        _buttons[i].accessibilityHint = selected ? @"取消筛选" : @"筛选并定位最长间隔";
    }
}

- (void)choose:(UIButton *)sender {
    _selected = _selected == sender.tag ? UISegmentedControlNoSegment : sender.tag;
    [self updateSelection];
    if (!self.selectRange) return;
    if (_selected == UISegmentedControlNoSegment) self.selectRange(_events,NSNotFound);
    else self.selectRange(_ranges[_selected],_longest[_selected]);
}
@end
