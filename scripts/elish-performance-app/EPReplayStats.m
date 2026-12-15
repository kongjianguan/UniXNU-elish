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
    UILabel *_heading, *_gpuHeading;
    UIStackView *_rates, *_extras, *_gpuRows;
    UISegmentedControl *_scope, *_source;
    NSArray<NSString *> *_sources;
    NSDictionary *_overall, *_pageStats;
    NSUInteger _page, _pages;
    EPStatTile *_tiles[8];
    UIButton *_buttons[10];
    NSDictionary *_locations[10];
}

- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        _scope = [[UISegmentedControl alloc] initWithItems:@[@"整段录制",@"当前页"]];
        _scope.selectedSegmentIndex = 0;
        _scope.accessibilityLabel = @"统计范围";
        _scope.accessibilityIdentifier = @"replay.stats.scope";
        _source = [[UISegmentedControl alloc] initWithItems:@[]];
        _source.accessibilityLabel = @"摘要帧来源";
        _source.accessibilityIdentifier = @"replay.stats.source";
        for (UISegmentedControl *control in @[_scope,_source]) {
            control.selectedSegmentTintColor = [EPTheme.accent colorWithAlphaComponent:.35];
            [control addTarget:self action:@selector(render) forControlEvents:UIControlEventValueChanged];
        }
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
        _gpuHeading = [UILabel new];
        _gpuHeading.numberOfLines = 0;
        _gpuHeading.font = [EPTheme font:13 weight:UIFontWeightMedium];
        _gpuHeading.textColor = EPTheme.subtext;
        _gpuHeading.accessibilityIdentifier = @"replay.gpu.coverage";
        for (NSUInteger i = 8; i < 10; i++) {
            UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem];
            button.tag = i;
            button.contentHorizontalAlignment = UIControlContentHorizontalAlignmentLeading;
            button.accessibilityIdentifier = i == 8 ? @"replay.gpu.96" : @"replay.gpu.98";
            [button addTarget:self action:@selector(openMetric:) forControlEvents:UIControlEventTouchUpInside];
            _buttons[i] = button;
        }
        _gpuRows = row(@[_buttons[8],_buttons[9]]);
        UIStackView *content = [[UIStackView alloc] initWithArrangedSubviews:@[_scope,_source,_heading,_rates,_extras,_gpuHeading,_gpuRows]];
        content.axis = UILayoutConstraintAxisVertical;
        content.spacing = 8;
        fill(content,self);
    }
    return self;
}

- (void)layoutSubviews {
    [super layoutSubviews];
    UILayoutConstraintAxis axis = self.bounds.size.width < 530 ? UILayoutConstraintAxisVertical : UILayoutConstraintAxisHorizontal;
    if (_rates.axis != axis) _rates.axis = _extras.axis = _gpuRows.axis = axis;
}

- (void)openMetric:(UIButton *)sender {
    NSString *key = @[@"fps",@"fps",@"fps",@"fps",@"fps",@"frame_ms",@"temp_c",@"power_mw",@"gpu_pct",@"gpu_pct"][sender.tag];
    NSDictionary *point = _locations[sender.tag];
    NSUInteger page = [point[@"page"] unsignedIntegerValue];
    NSUInteger index = point ? [point[@"index"] unsignedIntegerValue] : NSNotFound;
    if (point && page != _page) {
        if (self.locatePage) self.locatePage(key,page,index);
        return;
    }
    if (self.locate) self.locate(key,index);
}

- (void)tile:(NSUInteger)i value:(double)value unit:(NSString *)unit detail:(NSString *)detail
       point:(NSDictionary *)point color:(UIColor *)color {
    BOOL valid = isfinite(value);
    NSString *text = valid ? [NSString stringWithFormat:@"%.*f %@",i == 5 ? 3 : 2,value,unit] : @"不可用";
    if (point) detail = [NSString stringWithFormat:@"%@ · 第 %@ 页",EPDuration([point[@"x"] doubleValue]),@([point[@"page"] unsignedIntegerValue]+1)];
    if (!valid) detail = @"缺少有效读数";
    [_tiles[i] setValue:text detail:detail tint:valid ? color : EPTheme.subtext];
    _locations[i] = point;
    _buttons[i].enabled = valid && (!point || [point[@"page"] unsignedIntegerValue] == _page || self.locatePage);
    _buttons[i].accessibilityValue = [NSString stringWithFormat:@"%@，%@",text,detail];
    _buttons[i].accessibilityHint = _buttons[i].enabled ? (point ? @"定位到样本" : @"查看当前页曲线") : nil;
}

- (void)updateRecording:(EPRecording *)recording {
    _page = recording.page;
    _pages = recording.pages;
    _overall = recording.summary[@"stability"];
    _pageStats = _pages > 1 ? EPReplayPageStatistics(recording) : _overall;
    BOOL filtered = recording.selection[@"from_us"] || recording.selection[@"through_us"] ||
                    recording.selection[@"bundle"] || recording.selection[@"pid"];
    [_scope setTitle:filtered ? @"整个选区" : @"整段录制" forSegmentAtIndex:0];
    [_scope setTitle:_pages ? [NSString stringWithFormat:@"当前页（%@ / %@）",@(_page+1),@(_pages)] : @"当前页" forSegmentAtIndex:1];
    NSString *selected = _source.selectedSegmentIndex >= 0 ? _sources[_source.selectedSegmentIndex] : nil;
    BOOL preserve = selected && _overall[selected];
    [_source removeAllSegments];
    NSMutableArray *sources = [NSMutableArray array];
    NSUInteger most = 0;
    for (NSString *key in @[@"app",@"screen",@"compositor",@"unknown"]) {
        if (!_overall[key]) continue;
        [_source insertSegmentWithTitle:EPSource(@{@"fps_source":key}) atIndex:sources.count animated:NO];
        [sources addObject:key];
        if ([_overall[key][@"fps_samples"] unsignedIntegerValue] > most) {
            most = [_overall[key][@"fps_samples"] unsignedIntegerValue];
            if (!preserve) selected = key;
        }
    }
    _sources = sources;
    _source.hidden = sources.count < 2;
    if (sources.count) _source.selectedSegmentIndex = selected && [sources containsObject:selected] ? [sources indexOfObject:selected] : 0;
    [self render];
}

- (void)gpuRow:(NSUInteger)i report:(NSDictionary *)report {
    UIButton *button = _buttons[i];
    NSDictionary *start = report[@"longest_start"];
    _locations[i] = start;
    NSString *slow = report[@"slow_frames"] ? [NSString stringWithFormat:@"重合慢帧 %@ · 有帧结束 %@ / %@ 个样本",
        report[@"slow_frames"],report[@"rated_samples"],report[@"samples"]] : @"慢帧重合缺测";
    UIButtonConfiguration *config = [UIButtonConfiguration tintedButtonConfiguration];
    config.baseForegroundColor = start ? EPTheme.orange : EPTheme.subtext;
    config.title = [NSString stringWithFormat:@"≥ %@%% · %.3f 秒 · %@ 段",i == 8 ? @96 : @98,
                    [report[@"duration_us"] doubleValue]/1e6,report[@"runs"]];
    config.subtitle = start ? [NSString stringWithFormat:@"最长 %.3f 秒 · 第 %@ 页\n%@",
        [report[@"longest_us"] doubleValue]/1e6,@([start[@"page"] unsignedIntegerValue]+1),slow] : @"有效区间内未达到阈值";
    config.titleAlignment = UIButtonConfigurationTitleAlignmentLeading;
    config.subtitleLineBreakMode = NSLineBreakByWordWrapping;
    button.configuration = config;
    button.enabled = start && ([start[@"page"] unsignedIntegerValue] == _page || self.locatePage);
    button.accessibilityHint = button.enabled ? @"定位最长连续区间的首个样本" : nil;
}

- (void)render {
    NSString *source = _source.selectedSegmentIndex >= 0 ? _sources[_source.selectedSegmentIndex] : @"unknown";
    NSDictionary *stats = (_scope.selectedSegmentIndex ? _pageStats : _overall)[source];
    NSString *name = EPSource(@{@"fps_source":source});
    _heading.text = stats ? [NSString stringWithFormat:@"%@ · %@ – %@ · %@ 段 · 帧率有效样本 %@ / %@",
        name,EPDuration([stats[@"first_s"] doubleValue]),EPDuration([stats[@"last_s"] doubleValue]),
        stats[@"segments"],stats[@"fps_samples"],stats[@"samples"]] : [NSString stringWithFormat:@"%@ · 当前范围没有样本",name];
    [self tile:0 value:EPNumber(stats,@"fps",NAN) unit:@"FPS" detail:@"按间隔总时长计算" point:nil color:EPTheme.accent];
    [self tile:1 value:EPNumber(stats,@"fps_max",NAN) unit:@"FPS" detail:@"" point:stats[@"max_location"] color:EPTheme.good];
    [self tile:2 value:EPNumber(stats,@"fps_min",NAN) unit:@"FPS" detail:@"" point:stats[@"min_location"] color:EPTheme.orange];
    NSString *variation = [NSString stringWithFormat:@"标准差 · 变异系数 %.1f%%",[stats[@"fps_cv_pct"] doubleValue]];
    [self tile:3 value:EPNumber(stats,@"fps_sd",NAN) unit:@"FPS" detail:variation point:nil color:EPTheme.text];
    [self tile:4 value:EPNumber(stats,@"fps_low5",NAN) unit:@"FPS" detail:[NSString stringWithFormat:@"最低的 %@ 个样本",stats[@"low5_samples"]]
          point:nil color:EPTheme.warn];
    [self tile:5 value:EPNumber(stats,@"frame_ms",NAN) unit:@"ms" detail:@"" point:stats[@"peak_location"] color:EPTheme.orange];
    [self tile:6 value:EPNumber(stats,@"temp_c",NAN) unit:@"°C" detail:[NSString stringWithFormat:@"%@ 个样本",stats[@"temperature_samples"]]
          point:nil color:EPTheme.text];
    [self tile:7 value:EPNumber(stats,@"power_w",NAN) unit:@"W" detail:[NSString stringWithFormat:@"%@ 个样本",stats[@"power_samples"]]
          point:nil color:EPTheme.text];
    _gpuRows.hidden = !stats[@"gpu_96"];
    _gpuHeading.text = _gpuRows.hidden ? @"全机 GPU · 缺少连续有效区间" : [NSString stringWithFormat:
        @"全机 GPU · 有效 %.3f 秒 · 平均 %.1f%% · 峰值 %.1f%%\n分段或缺测时中断。物理慢帧与高负载时段重合即计入，每档每帧计一次。点击定位最长区间。",
        [stats[@"gpu_duration_us"] doubleValue]/1e6,[stats[@"gpu_mean_pct"] doubleValue],[stats[@"gpu_peak_pct"] doubleValue]];
    if (!_gpuRows.hidden) {
        [self gpuRow:8 report:stats[@"gpu_96"]];
        [self gpuRow:9 report:stats[@"gpu_98"]];
    }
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
