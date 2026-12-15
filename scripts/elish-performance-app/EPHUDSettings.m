#import "EPHUDSettings.h"
#import "EP.h"

static UILabel *caption(NSString *text) {
    UILabel *label = [UILabel new];
    label.text = text;
    label.font = [EPTheme font:15 weight:UIFontWeightSemibold];
    label.textColor = EPTheme.text;
    return label;
}

static UIStackView *group(NSArray<UIView *> *views, UILayoutConstraintAxis axis, CGFloat spacing) {
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:views];
    stack.axis = axis;
    stack.spacing = spacing;
    return stack;
}

static UIStackView *section(NSArray<UIView *> *views) {
    UIStackView *card = group(views,UILayoutConstraintAxisVertical,10);
    card.layoutMarginsRelativeArrangement = YES;
    card.directionalLayoutMargins = NSDirectionalEdgeInsetsMake(14,16,14,16);
    card.backgroundColor = EPTheme.card;
    card.layer.cornerCurve = kCACornerCurveContinuous;
    card.layer.cornerRadius = 18;
    return card;
}

@implementation EPHUDSettings {
    EPClient *_client;
    NSDictionary *_state, *_options, *_pending;
    UISegmentedControl *_mode, *_position, *_interval, *_scale, *_spacing;
    UISwitch *_enabled;
    UISlider *_opacity;
    UILabel *_amount, *_status;
    UIStackView *_controls, *_charts, *_readings, *_sensors, *_frequencies, *_io;
    NSLayoutConstraint *_previewTop, *_canvasHeight, *_scrollBottom;
    NSMutableArray<UIButton *> *_buttons;
    UIView *_canvas;
    CAGradientLayer *_backdrop;
    EPHUDPanel _panel;
    uint64_t _lastPreview, _lastStop, _lastRemaining, _lastRanking;
    NSNumber *_lastSegment;
    BOOL _wasRecording, _rankingEnabled;
}
- (instancetype)initWithClient:(EPClient *)client {
    if (!(self = [super initWithNibName:nil bundle:nil])) return nil;
    _client = client;
    _options = EPHUDDefaults();
    self.title = @"悬浮窗设置";
    return self;
}
- (UISegmentedControl *)choices:(NSArray<NSString *> *)names title:(NSString *)title {
    UISegmentedControl *control = [[UISegmentedControl alloc] initWithItems:names];
    control.accessibilityLabel = title;
    control.selectedSegmentTintColor = [EPTheme.accent colorWithAlphaComponent:.42];
    [control setTitleTextAttributes:@{NSForegroundColorAttributeName:EPTheme.text} forState:UIControlStateNormal];
    [control.heightAnchor constraintEqualToConstant:36].active = YES;
    [control addTarget:self action:@selector(changeChoice:) forControlEvents:UIControlEventValueChanged];
    return control;
}
- (UIStackView *)metricGroup:(NSString *)title keys:(NSArray<NSString *> *)keys {
    NSDictionary *titles = @{@"timing":@"帧间隔",@"cpu":@"CPU 负载",@"gpu":@"GPU 负载",@"slow":@"慢帧",
                             @"power":@"放电功率",@"memory":@"内存",@"temperature":@"芯片温度",
                             @"battery":@"电池电量",@"battery_temp":@"电池温度",
                             @"cpu_mhz":@"CPU 最高频率",@"gpu_mhz":@"GPU 频率",@"battery_voltage_mv":@"电池电压",
                             @"net_rx_bps":@"Wi-Fi 接收",@"net_tx_bps":@"Wi-Fi 发送",
                             @"app_disk_read_bps":@"前台磁盘读取",@"app_disk_write_bps":@"前台磁盘写入"};
    UIStackView *card = section(@[caption(title)]);
    UIStackView *row = nil;
    NSUInteger columns = keys.count == 4 ? 2 : 3;
    for (NSUInteger i=0; i<keys.count; ++i) {
        if (i%columns == 0) {
            row = group(@[],UILayoutConstraintAxisHorizontal,8);
            row.distribution = UIStackViewDistributionFillEqually;
            [card addArrangedSubview:row];
        }
        UIButtonConfiguration *config = [UIButtonConfiguration tintedButtonConfiguration];
        config.title = titles[keys[i]];
        config.imagePadding = 7;
        config.contentInsets = NSDirectionalEdgeInsetsMake(6,10,6,8);
        config.preferredSymbolConfigurationForImage = [UIImageSymbolConfiguration configurationWithPointSize:15];
        UIButton *button = [UIButton buttonWithConfiguration:config primaryAction:nil];
        button.contentHorizontalAlignment = UIControlContentHorizontalAlignmentLeading;
        button.accessibilityIdentifier = keys[i];
        button.titleLabel.adjustsFontSizeToFitWidth = YES;
        button.titleLabel.minimumScaleFactor = .75;
        [button.heightAnchor constraintGreaterThanOrEqualToConstant:44].active = YES;
        [button addTarget:self action:@selector(toggleMetric:) forControlEvents:UIControlEventTouchUpInside];
        [row addArrangedSubview:button];
        [_buttons addObject:button];
    }
    return card;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = EPTheme.background;
    self.navigationItem.largeTitleDisplayMode = UINavigationItemLargeTitleDisplayModeNever;
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"恢复默认" style:UIBarButtonItemStylePlain
                                                                           target:self action:@selector(resetOptions)];
    _status = caption(@"");
    _status.font = [EPTheme font:13 weight:UIFontWeightMedium];
    _status.textAlignment = NSTextAlignmentRight;
    _status.numberOfLines = 2;
    UILabel *previewTitle = caption(@"实时预览");
    [previewTitle setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    _enabled = [UISwitch new];
    _enabled.accessibilityLabel = @"跨应用悬浮窗";
    _enabled.onTintColor = EPTheme.accent;
    [_enabled addTarget:self action:@selector(toggleOverlay) forControlEvents:UIControlEventValueChanged];
    UIStackView *heading = group(@[previewTitle,_status,_enabled],UILayoutConstraintAxisHorizontal,12);
    heading.alignment = UIStackViewAlignmentCenter;
    _canvas = [UIView new];
    _canvas.clipsToBounds = YES;
    _canvas.layer.cornerCurve = kCACornerCurveContinuous;
    _canvas.layer.cornerRadius = 18;
    _backdrop = [CAGradientLayer layer];
    _backdrop.colors = @[(id)[UIColor colorWithRed:.13 green:.41 blue:.62 alpha:1].CGColor,
                         (id)[UIColor colorWithRed:.26 green:.29 blue:.54 alpha:1].CGColor,
                         (id)[UIColor colorWithRed:.63 green:.38 blue:.46 alpha:1].CGColor];
    _backdrop.startPoint = CGPointMake(0,0);
    _backdrop.endPoint = CGPointMake(1,.85);
    [_canvas.layer addSublayer:_backdrop];
    EPHUDCreate(&_panel,self.traitCollection.displayScale ?: 2);
    [_canvas.layer addSublayer:_panel.root];
    UIStackView *preview = group(@[heading,_canvas],UILayoutConstraintAxisVertical,8);
    preview.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:preview];

    _mode = [self choices:@[@"精简帧率",@"完整仪表",@"前台线程",@"温度监测",@"进程排行"] title:@"监视器"];
    _position = [self choices:@[@"左上",@"右上",@"左下",@"右下"] title:@"位置"];
    _interval = [self choices:@[@"0.25 秒",@"0.5 秒",@"1 秒",@"2 秒"] title:@"刷新间隔"];
    _scale = [self choices:@[@"80%",@"100%",@"120%",@"140%"] title:@"缩放"];
    _spacing = [self choices:@[@"0 pt",@"2 pt",@"4 pt",@"6 pt"] title:@"附加行距"];
    _opacity = [UISlider new];
    _opacity.minimumValue = 40;
    _opacity.maximumValue = 100;
    _opacity.tintColor = EPTheme.accent;
    _opacity.accessibilityLabel = @"不透明度";
    [_opacity addTarget:self action:@selector(slide) forControlEvents:UIControlEventValueChanged];
    [_opacity addTarget:self action:@selector(commitOpacity) forControlEvents:UIControlEventTouchUpInside | UIControlEventTouchUpOutside];
    [_opacity addTarget:self action:@selector(cancelOpacity) forControlEvents:UIControlEventTouchCancel];
    _amount = caption(@"");
    _amount.textColor = EPTheme.subtext;
    _amount.textAlignment = NSTextAlignmentRight;
    _amount.font = [EPTheme mono:15 weight:UIFontWeightMedium];
    UIStackView *opacityRow = group(@[caption(@"不透明度"),_amount],UILayoutConstraintAxisHorizontal,8);
    _buttons = [NSMutableArray array];
    _charts = [self metricGroup:@"图表" keys:@[@"timing",@"cpu",@"gpu"]];
    _readings = [self metricGroup:@"文字读数" keys:@[@"slow",@"power",@"memory"]];
    _sensors = [self metricGroup:@"温度与电池" keys:@[@"temperature",@"battery",@"battery_temp"]];
    NSArray<NSArray<NSString *> *> *extra = EPHUDExtraRows();
    _frequencies = [self metricGroup:@"频率与电压" keys:extra[0]];
    _io = [self metricGroup:@"网络与磁盘" keys:[extra[1] arrayByAddingObjectsFromArray:extra[2]]];
    _controls = group(@[section(@[caption(@"监视器"),_mode,caption(@"位置"),_position]),
                        section(@[caption(@"缩放"),_scale,caption(@"附加行距"),_spacing]),
                        section(@[caption(@"刷新间隔"),_interval,opacityRow,_opacity]),
                        _charts,_readings,_sensors,_frequencies,_io],UILayoutConstraintAxisVertical,12);
    UIScrollView *scroll = [UIScrollView new];
    scroll.translatesAutoresizingMaskIntoConstraints = NO;
    scroll.delaysContentTouches = NO;
    scroll.contentInsetAdjustmentBehavior = UIScrollViewContentInsetAdjustmentNever;
    [self.view addSubview:scroll];
    _controls.translatesAutoresizingMaskIntoConstraints = NO;
    [scroll addSubview:_controls];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    NSLayoutConstraint *width = [preview.widthAnchor constraintEqualToAnchor:safe.widthAnchor constant:-32];
    width.priority = UILayoutPriorityDefaultHigh;
    _previewTop = [preview.topAnchor constraintEqualToAnchor:safe.topAnchor constant:8];
    _canvasHeight = [_canvas.heightAnchor constraintEqualToConstant:132];
    _scrollBottom = [scroll.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor];
    [NSLayoutConstraint activateConstraints:@[
        _previewTop,_canvasHeight,_scrollBottom,
        [preview.centerXAnchor constraintEqualToAnchor:safe.centerXAnchor],width,
        [preview.widthAnchor constraintLessThanOrEqualToConstant:680],
        [preview.widthAnchor constraintLessThanOrEqualToAnchor:safe.widthAnchor constant:-32],
        [scroll.topAnchor constraintEqualToAnchor:preview.bottomAnchor constant:14],
        [scroll.leadingAnchor constraintEqualToAnchor:preview.leadingAnchor],
        [scroll.trailingAnchor constraintEqualToAnchor:preview.trailingAnchor],
        [_controls.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor],
        [_controls.leadingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.leadingAnchor],
        [_controls.trailingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.trailingAnchor],
        [_controls.topAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.topAnchor],
        [_controls.bottomAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.bottomAnchor constant:-20]
    ]];
    [self syncControls];
    [self updateState:_state];
}
- (void)toggleOverlay {
    _enabled.enabled = NO;
    [_client setOverlayEnabled:_enabled.on];
}
- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    [_client setInterval:.25];
}
- (void)viewDidDisappear:(BOOL)animated {
    [super viewDidDisappear:animated];
    NSNumber *preference = [NSUserDefaults.standardUserDefaults objectForKey:@"poll"] ?: @1;
    NSArray<NSNumber *> *intervals = EPHUDIntervals();
    NSInteger index = MIN((NSInteger)intervals.count-1,MAX(0,preference.integerValue));
    [_client setInterval:intervals[index].doubleValue/1000.];
    _state = nil;
    _pending = nil;
    _lastPreview = 0;
    _lastSegment = nil;
}
- (void)positionPreview {
    CGRect bounds = _canvas.bounds;
    if (CGRectIsEmpty(bounds)) return;
    _backdrop.frame = bounds;
    CGSize size = _panel.root.bounds.size;
    if (size.width <= 0) return;
    CGFloat scale = EPHUDFit(size,CGSizeMake(bounds.size.width-24,bounds.size.height-24),_options);
    NSString *position = _options[@"position"];
    CGFloat x = 12 + size.width*scale/2, y = 12 + size.height*scale/2;
    if ([position hasSuffix:@"_right"]) x = bounds.size.width-x;
    if ([position hasPrefix:@"bottom_"]) y = bounds.size.height-y;
    _panel.root.affineTransform = CGAffineTransformMakeScale(scale,scale);
    _panel.root.position = CGPointMake(x,y);
}
- (void)reserveOverlaySpace {
    NSDictionary *hud = _state[@"hud"];
    UIEdgeInsets safe = self.view.safeAreaInsets;
    CGFloat top = 0, bottom = 0;
    CGFloat panelHeight = ceil(_panel.root.bounds.size.height*EPHUDScale(_options));
    if ([hud[@"enabled"] boolValue]) {
        // 服务确认设置与下一次图层提交之间，两个位置都需要留出空间。
        top = [hud[@"top_inset_pt"] doubleValue];
        bottom = [hud[@"bottom_inset_pt"] doubleValue];
        if ([_options[@"position"] hasPrefix:@"bottom_"]) bottom = MAX(bottom,40+panelHeight);
        else {
            BOOL landscape = UIInterfaceOrientationIsLandscape(self.view.window.windowScene.interfaceOrientation);
            top = MAX(top,(landscape ? 24 : 72)+panelHeight);
        }
    }
    _previewTop.constant = 8+MAX(0,top-safe.top);
    _scrollBottom.constant = bottom ? -MAX(0,bottom+8-safe.bottom) : 0;
    _canvasHeight.constant = MAX(132,panelHeight+52);
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    [self reserveOverlaySpace];
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    [self positionPreview];
    [CATransaction commit];
}
- (void)syncControls {
    BOOL threads = [_options[@"mode"] isEqual:@"threads"];
    BOOL dashboard = [_options[@"mode"] isEqual:@"dashboard"];
    BOOL processes = [_options[@"mode"] isEqual:@"processes"];
    _interval.enabled = !processes;
    _mode.selectedSegmentIndex = [EPHUDModes() indexOfObject:_options[@"mode"]];
    _position.selectedSegmentIndex = [EPHUDPositions() indexOfObject:_options[@"position"]];
    _interval.selectedSegmentIndex = [EPHUDIntervals() indexOfObject:processes ? @1000 : _options[@"interval_ms"]];
    _scale.selectedSegmentIndex = [EPHUDScales() indexOfObject:_options[@"scale_pct"] ?: @100];
    _spacing.selectedSegmentIndex = [EPHUDSpacings() indexOfObject:_options[@"line_spacing"] ?: @0];
    _opacity.value = [_options[@"opacity"] floatValue];
    _amount.text = [NSString stringWithFormat:@"%@%%",_options[@"opacity"]];
    NSArray *cards = @[_charts,_readings,_sensors,_frequencies,_io];
    NSArray *sections = dashboard ? cards : threads ? @[_sensors] : @[];
    for (UIStackView *card in cards) {
        if (![sections containsObject:card]) [card removeFromSuperview];
    }
    for (NSUInteger i=0; i<sections.count; ++i) {
        UIStackView *card = sections[i];
        if (!card.superview) [_controls insertArrangedSubview:card atIndex:3+i];
    }
    for (UIButton *button in _buttons) {
        BOOL selected = [_options[@"metrics"] containsObject:button.accessibilityIdentifier];
        button.accessibilityTraits = UIAccessibilityTraitButton | (selected ? UIAccessibilityTraitSelected : 0);
        UIButtonConfiguration *config = button.configuration;
        config.image = [UIImage systemImageNamed:selected ? @"checkmark.circle.fill" : @"circle"];
        config.baseForegroundColor = selected ? EPTheme.accent : EPTheme.subtext;
        config.baseBackgroundColor = selected ? EPTheme.accent : EPTheme.cardAlt;
        button.configuration = config;
    }
    [self renderPreview:YES];
}
- (void)applyOptions:(NSDictionary *)options {
    if ([_options isEqual:options]) return;
    _options = options.copy;
    _pending = _options;
    [self syncControls];
    [_client configureHUD:_options];
}
- (void)resetOptions {
    [self applyOptions:EPHUDDefaults()];
}
- (void)changeChoice:(UISegmentedControl *)control {
    NSInteger index = control.selectedSegmentIndex;
    if (index == UISegmentedControlNoSegment) return;
    NSMutableDictionary *next = _options.mutableCopy;
    if (control == _mode) next[@"mode"] = EPHUDModes()[index];
    if (control == _scale) next[@"scale_pct"] = EPHUDScales()[index];
    if (control == _spacing) next[@"line_spacing"] = EPHUDSpacings()[index];
    if (control == _position) next[@"position"] = EPHUDPositions()[index];
    if (control == _interval) next[@"interval_ms"] = EPHUDIntervals()[index];
    [self applyOptions:next];
}
- (void)toggleMetric:(UIButton *)button {
    NSArray *keys = EPHUDMetrics();
    NSString *key = button.accessibilityIdentifier;
    NSArray *current = _options[@"metrics"];
    NSMutableArray *selected = [NSMutableArray array];
    for (NSString *metric in keys) {
        BOOL enabled = [current containsObject:metric];
        if ([key isEqual:metric]) enabled = !enabled;
        if (enabled) [selected addObject:metric];
    }
    NSMutableDictionary *next = _options.mutableCopy;
    next[@"metrics"] = selected.copy;
    [self applyOptions:next];
}
- (void)slide {
    NSInteger opacity = lroundf(_opacity.value);
    _amount.text = [NSString stringWithFormat:@"%ld%%",(long)opacity];
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _panel.root.opacity = opacity/100.f;
    [CATransaction commit];
    if (!_opacity.tracking) [self commitOpacity];
}
- (void)commitOpacity {
    NSMutableDictionary *next = _options.mutableCopy;
    next[@"opacity"] = @(lroundf(_opacity.value));
    [self applyOptions:next];
}
- (void)cancelOpacity {
    [self syncControls];
}
- (void)renderPreview:(BOOL)force {
    NSDictionary *sample = _state[@"sample"] ?: @{};
    NSArray<NSDictionary *> *series = _state[@"series"];
    uint64_t now = [sample[@"t_us"] unsignedLongLongValue];
    BOOL recording = [_state[@"recording"] boolValue] && now != 0;
    uint64_t stop = [_state[@"stop_us"] unsignedLongLongValue];
    uint64_t remaining = EPHUDRemaining(now,stop);
    uint64_t interval = [_options[@"interval_ms"] unsignedLongLongValue]*1000;
    BOOL processes = [_options[@"mode"] isEqual:@"processes"];
    NSDictionary *hud = _state[@"hud"];
    BOOL enabled = processes && [hud[@"enabled"] boolValue];
    NSDictionary *ranking = enabled && [_state[@"online"] boolValue] ? hud[@"ranking"] : nil;
    uint64_t ranked = [ranking[@"t_us"] unsignedLongLongValue];
    NSNumber *segment = series.lastObject[@"segment"];
    BOOL layout = force || recording != _wasRecording;
    BOOL changed = segment != _lastSegment && ![segment isEqual:_lastSegment];
    BOOL due = processes ? enabled != _rankingEnabled || ranked != _lastRanking || (recording && now-_lastPreview >= 1000000)
                         : now-_lastPreview+50000 >= interval;
    BOOL refresh = layout || changed || stop != _lastStop || now < _lastPreview || due;
    if (!refresh && remaining == _lastRemaining) return;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    if (layout) {
        EPHUDLayout(&_panel,_options,recording);
        [self reserveOverlaySpace];
        if (_opacity.tracking) _panel.root.opacity = _opacity.value/100.f;
        [self positionPreview];
    }
    uint64_t elapsed = [_state[@"elapsed"] unsignedLongLongValue];
    if (refresh) {
        EPHUDWindow window = {0};
        double periods[EPHUDHistoryCount] = {0};
        BOOL frames = now && EPHUDUsesFrames(_options);
        for (NSUInteger i=0; frames && i<series.count && i<EPHUDHistoryCount; ++i) {
            NSDictionary *point = series[series.count-1-i];
            if (![point[@"segment"] isEqual:segment]) break;
            uint64_t time = llround([point[@"x"] doubleValue]*1e6);
            uint64_t peak = llround([point[@"frame_ms"] doubleValue]*1000);
            periods[EPHUDHistoryCount-1-i] = peak*[point[@"hz"] doubleValue]/1e6;
            if (time > now || now-time+50000 >= interval) continue;
            window.count += [point[@"intervals"] unsignedLongLongValue];
            window.duration += [point[@"duration_us"] unsignedLongLongValue];
            window.slow += [point[@"jank"] unsignedLongLongValue];
            window.peak = MAX(window.peak,peak);
        }
        EPHUDRender(&_panel,sample,window,periods,recording,elapsed,stop,ranking);
        if (processes && !enabled) EPHUDSetText(_panel.names[0],@"开启悬浮窗后采样");
        _rankingEnabled = enabled;
        _lastRanking = ranked;
        _lastPreview = now;
        _lastSegment = segment;
    } else if (recording) EPHUDClock(&_panel,now,stop,elapsed);
    _wasRecording = recording;
    _lastStop = stop;
    _lastRemaining = remaining;
    [CATransaction commit];
}
- (void)updateState:(NSDictionary *)state {
    _state = state;
    if (!self.isViewLoaded) return;
    NSDictionary *hud = state[@"hud"], *saved = hud[@"options"];
    BOOL available = EPHUDValid(saved);
    NSString *error = [state[@"hud_error"] length] ? state[@"hud_error"] : hud[@"error"];
    if ([state[@"hud_error"] length] || [_pending isEqual:saved]) _pending = nil;
    if (available && !_pending && !_opacity.tracking && ![_options isEqual:saved]) {
        _options = saved.copy;
        [self syncControls];
    } else [self renderPreview:NO];
    _enabled.enabled = available && ([state[@"online"] boolValue] || [hud[@"enabled"] boolValue]);
    _enabled.on = [hud[@"enabled"] boolValue];
    [self reserveOverlaySpace];
    _controls.userInteractionEnabled = available;
    _controls.alpha = available ? 1 : .55;
    self.navigationItem.rightBarButtonItem.enabled = available;
    _status.textColor = error.length ? EPTheme.bad : EPTheme.subtext;
    if (error.length) _status.text = error;
    else if (!available || ![state[@"online"] boolValue]) _status.text = state[@"message"] ?: @"正在连接本机服务";
    else if (_pending) _status.text = @"正在保存";
    else if ([hud[@"pending"] boolValue]) _status.text = @"等待显示";
    else if ([hud[@"hidden"] boolValue]) _status.text = @"悬浮窗已隐藏";
    else if (_rankingEnabled) _status.text = @"全机 CPU 前三名 · 约每秒刷新";
    else _status.text = [hud[@"enabled"] boolValue] ? @"悬浮窗已开启" : @"悬浮窗已关闭";
}
@end
