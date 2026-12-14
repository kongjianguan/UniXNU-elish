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
    UISegmentedControl *_mode, *_position, *_interval;
    UISlider *_opacity;
    UILabel *_amount, *_status;
    UIStackView *_controls, *_metrics;
    NSMutableArray<UIButton *> *_buttons;
    UIView *_canvas;
    CAGradientLayer *_backdrop;
    EPHUDPanel _panel;
    uint64_t _lastPreview, _lastStop, _lastRemaining;
    NSNumber *_lastSegment;
    BOOL _wasRecording;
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
- (UIStackView *)metricControls {
    _buttons = [NSMutableArray array];
    NSArray *titles = @[@"帧间隔",@"CPU 负载",@"GPU 负载",@"芯片温度",@"慢帧",@"放电功率",@"内存"];
    UIStackView *card = section(@[caption(@"显示指标")]);
    UIStackView *row = nil;
    for (NSUInteger i=0; i<titles.count; ++i) {
        if (i%2 == 0) {
            row = group(@[],UILayoutConstraintAxisHorizontal,8);
            row.distribution = UIStackViewDistributionFillEqually;
            [card addArrangedSubview:row];
        }
        UIButtonConfiguration *config = [UIButtonConfiguration tintedButtonConfiguration];
        config.title = titles[i];
        config.imagePadding = 7;
        config.contentInsets = NSDirectionalEdgeInsetsMake(6,10,6,8);
        config.preferredSymbolConfigurationForImage = [UIImageSymbolConfiguration configurationWithPointSize:15];
        UIButton *button = [UIButton buttonWithConfiguration:config primaryAction:nil];
        button.contentHorizontalAlignment = UIControlContentHorizontalAlignmentLeading;
        button.tag = (NSInteger)i;
        [button.heightAnchor constraintGreaterThanOrEqualToConstant:44].active = YES;
        [button addTarget:self action:@selector(toggleMetric:) forControlEvents:UIControlEventTouchUpInside];
        [row addArrangedSubview:button];
        [_buttons addObject:button];
    }
    if (titles.count%2) [row addArrangedSubview:[UIView new]];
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
    UIStackView *heading = group(@[previewTitle,_status],UILayoutConstraintAxisHorizontal,12);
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

    _mode = [self choices:@[@"精简帧率",@"完整仪表"] title:@"监视器"];
    _position = [self choices:@[@"左上",@"右上",@"左下",@"右下"] title:@"位置"];
    _interval = [self choices:@[@"0.25 秒",@"0.5 秒",@"1 秒",@"2 秒"] title:@"刷新间隔"];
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
    _metrics = [self metricControls];
    _controls = group(@[section(@[caption(@"监视器"),_mode,caption(@"位置"),_position]),
                        section(@[caption(@"刷新间隔"),_interval,opacityRow,_opacity]),_metrics],UILayoutConstraintAxisVertical,12);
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
    [NSLayoutConstraint activateConstraints:@[
        [preview.topAnchor constraintEqualToAnchor:safe.topAnchor constant:8],
        [preview.centerXAnchor constraintEqualToAnchor:safe.centerXAnchor],width,
        [preview.widthAnchor constraintLessThanOrEqualToConstant:680],
        [preview.widthAnchor constraintLessThanOrEqualToAnchor:safe.widthAnchor constant:-32],
        [_canvas.heightAnchor constraintEqualToConstant:132],
        [scroll.topAnchor constraintEqualToAnchor:preview.bottomAnchor constant:14],
        [scroll.leadingAnchor constraintEqualToAnchor:preview.leadingAnchor],
        [scroll.trailingAnchor constraintEqualToAnchor:preview.trailingAnchor],
        [scroll.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor],
        [_controls.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor],
        [_controls.leadingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.leadingAnchor],
        [_controls.trailingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.trailingAnchor],
        [_controls.topAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.topAnchor],
        [_controls.bottomAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.bottomAnchor constant:-20]
    ]];
    [self syncControls];
    [self updateState:_state];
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
    CGFloat scale = MIN(1,MAX(0,(bounds.size.width-24)/size.width));
    NSString *position = _options[@"position"];
    CGFloat x = 12 + size.width*scale/2, y = 12 + size.height*scale/2;
    if ([position hasSuffix:@"_right"]) x = bounds.size.width-x;
    if ([position hasPrefix:@"bottom_"]) y = bounds.size.height-y;
    _panel.root.affineTransform = CGAffineTransformMakeScale(scale,scale);
    _panel.root.position = CGPointMake(x,y);
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    [self positionPreview];
    [CATransaction commit];
}
- (void)syncControls {
    BOOL compact = [_options[@"mode"] isEqual:@"fps"];
    _mode.selectedSegmentIndex = compact ? 0 : 1;
    _position.selectedSegmentIndex = [EPHUDPositions() indexOfObject:_options[@"position"]];
    _interval.selectedSegmentIndex = [EPHUDIntervals() indexOfObject:_options[@"interval_ms"]];
    _opacity.value = [_options[@"opacity"] floatValue];
    _amount.text = [NSString stringWithFormat:@"%@%%",_options[@"opacity"]];
    if (compact) [_metrics removeFromSuperview];
    else if (!_metrics.superview) [_controls addArrangedSubview:_metrics];
    NSArray *keys = EPHUDMetrics();
    for (UIButton *button in _buttons) {
        BOOL selected = [_options[@"metrics"] containsObject:keys[button.tag]];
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
    if (control == _mode) next[@"mode"] = index == 0 ? @"fps" : @"dashboard";
    if (control == _position) next[@"position"] = EPHUDPositions()[index];
    if (control == _interval) next[@"interval_ms"] = EPHUDIntervals()[index];
    [self applyOptions:next];
}
- (void)toggleMetric:(UIButton *)button {
    NSArray *keys = EPHUDMetrics();
    NSString *key = keys[button.tag];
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
    NSNumber *segment = series.lastObject[@"segment"];
    BOOL layout = force || recording != _wasRecording;
    BOOL changed = segment != _lastSegment && ![segment isEqual:_lastSegment];
    BOOL refresh = layout || changed || stop != _lastStop || now < _lastPreview || now-_lastPreview+50000 >= interval;
    if (!refresh && remaining == _lastRemaining) return;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    if (layout) {
        EPHUDLayout(&_panel,_options,recording);
        if (_opacity.tracking) _panel.root.opacity = _opacity.value/100.f;
        [self positionPreview];
    }
    uint64_t elapsed = [_state[@"elapsed"] unsignedLongLongValue];
    if (refresh) {
        EPHUDWindow window = {0};
        double periods[EPHUDHistoryCount] = {0};
        for (NSUInteger i=0; now && i<series.count && i<EPHUDHistoryCount; ++i) {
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
        EPHUDRender(&_panel,sample,window,periods,recording,elapsed,stop);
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
    _controls.userInteractionEnabled = available;
    _controls.alpha = available ? 1 : .55;
    self.navigationItem.rightBarButtonItem.enabled = available;
    _status.textColor = error.length ? EPTheme.bad : EPTheme.subtext;
    if (error.length) _status.text = error;
    else if (!available || ![state[@"online"] boolValue]) _status.text = state[@"message"] ?: @"正在连接本机服务";
    else if (_pending) _status.text = @"正在保存";
    else if ([hud[@"pending"] boolValue]) _status.text = @"等待显示";
    else if ([hud[@"hidden"] boolValue]) _status.text = @"悬浮窗已隐藏";
    else _status.text = [hud[@"enabled"] boolValue] ? @"悬浮窗已开启" : @"悬浮窗已关闭";
}
@end
