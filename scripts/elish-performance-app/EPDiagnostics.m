#import "EP.h"
#import "EPInputBench.h"
#import <Metal/Metal.h>
#import <AVFAudio/AVFAudio.h>
#import <float.h>
#import <math.h>

@interface EPScreenTest : UIViewController <UIGestureRecognizerDelegate>
@end

static UILabel *screenLabel(NSString *title, CGFloat size, UIColor *color) {
    UILabel *label = [UILabel new];
    label.text = title;
    label.textColor = color;
    label.font = [EPTheme mono:size weight:UIFontWeightMedium];
    label.numberOfLines = 0;
    return label;
}

@implementation EPScreenTest {
    UIView *_motion, *_ring;
    UIStackView *_dashboard, *_graphs;
    UILabel *_rate, *_range;
    CAGradientLayer *_gradient;
    EPLineChart *_intervalChart, *_rateChart;
    NSMutableArray<NSDictionary *> *_intervals, *_rates;
    CADisplayLink *_link;
    CFTimeInterval _origin, _last, _bucket, _lastUpdate;
    NSUInteger _count, _step;
    NSArray<UIColor *> *_colors;
    BOOL _visible;
}

- (BOOL)prefersStatusBarHidden { return YES; }
- (BOOL)prefersHomeIndicatorAutoHidden { return YES; }

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = EPTheme.background;
    _colors = @[[UIColor colorWithRed:1 green:0 blue:0 alpha:1],
                [UIColor colorWithRed:0 green:1 blue:0 alpha:1],
                [UIColor colorWithRed:0 green:0 blue:1 alpha:1],
                UIColor.whiteColor, UIColor.blackColor,
                [UIColor colorWithWhite:136.0/255 alpha:1], [UIColor colorWithWhite:40.0/255 alpha:1]];
    _gradient = [CAGradientLayer layer];
    _gradient.hidden = YES;
    _gradient.colors = @[(id)UIColor.whiteColor.CGColor, (id)UIColor.blackColor.CGColor];
    [self.view.layer addSublayer:_gradient];

    _rate = screenLabel(@"正在测量刷新回调", 24, EPTheme.text);
    _range = screenLabel(@"", 15, EPTheme.subtext);
    UIButton *done = [UIButton buttonWithType:UIButtonTypeSystem];
    UIButtonConfiguration *config = UIButtonConfiguration.tintedButtonConfiguration;
    config.title = @"完成";
    done.configuration = config;
    [done addTarget:self action:@selector(close) forControlEvents:UIControlEventTouchUpInside];
    [done.widthAnchor constraintEqualToConstant:82].active = YES;
    [done.heightAnchor constraintEqualToConstant:44].active = YES;
    UIStackView *top = [[UIStackView alloc] initWithArrangedSubviews:@[_rate, done]];
    top.alignment = UIStackViewAlignmentCenter;
    top.spacing = 10;
    _motion = [UIView new];
    _motion.clipsToBounds = YES;
    _ring = [[UIView alloc] initWithFrame:CGRectMake(0, 0, 54, 54)];
    _ring.layer.cornerRadius = 27;
    _ring.layer.borderWidth = 4;
    _ring.layer.borderColor = EPTheme.accent.CGColor;
    _ring.backgroundColor = [EPTheme.accent colorWithAlphaComponent:.15];
    [_motion addSubview:_ring];
    _intervals = [NSMutableArray array];
    _rates = [NSMutableArray array];
    _intervalChart = [EPLineChart new];
    _intervalChart.metric = @"interval";
    _intervalChart.unit = @"回调间隔 · 近 1 秒 · ms";
    _rateChart = [EPLineChart new];
    _rateChart.unit = @"每秒回调次数 · 近 120 秒";
    _rateChart.tint = EPTheme.good;
    _rateChart.emptyText = @"等待完整一秒";
    _graphs = [[UIStackView alloc] initWithArrangedSubviews:@[_intervalChart, _rateChart]];
    _graphs.distribution = UIStackViewDistributionFillEqually;
    _graphs.spacing = 20;
    _graphs.userInteractionEnabled = NO;
    UILabel *help = screenLabel(@"轻点切换纯色与灰阶渐变，向右滑动返回上一项，长按退出。", 15, EPTheme.subtext);
    _dashboard = [[UIStackView alloc] initWithArrangedSubviews:@[top, _range, _motion, _graphs, help]];
    _dashboard.axis = UILayoutConstraintAxisVertical;
    _dashboard.spacing = 12;
    _dashboard.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:_dashboard];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [_dashboard.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:22],
        [_dashboard.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-22],
        [_dashboard.topAnchor constraintEqualToAnchor:safe.topAnchor constant:16],
        [_dashboard.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor constant:-16],
        [_graphs.heightAnchor constraintEqualToAnchor:_dashboard.heightAnchor multiplier:.44]]];
    UITapGestureRecognizer *tap = [[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(nextPattern)];
    UISwipeGestureRecognizer *back = [[UISwipeGestureRecognizer alloc] initWithTarget:self action:@selector(previousPattern)];
    back.direction = UISwipeGestureRecognizerDirectionRight;
    UILongPressGestureRecognizer *hold = [[UILongPressGestureRecognizer alloc] initWithTarget:self action:@selector(hold:)];
    tap.delegate = back.delegate = hold.delegate = self;
    [self.view addGestureRecognizer:tap];
    [self.view addGestureRecognizer:back];
    [self.view addGestureRecognizer:hold];
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    [center addObserver:self selector:@selector(pause:) name:UISceneWillDeactivateNotification object:nil];
    [center addObserver:self selector:@selector(resume:) name:UISceneDidActivateNotification object:nil];
}

- (BOOL)gestureRecognizer:(UIGestureRecognizer *)gesture shouldReceiveTouch:(UITouch *)touch {
    (void)gesture;
    for (UIView *view = touch.view; view; view = view.superview) {
        if ([view isKindOfClass:UIControl.class]) return NO;
    }
    return YES;
}

- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _gradient.frame = self.view.bounds;
    [CATransaction commit];
    _graphs.axis = CGRectGetHeight(self.view.bounds) < 740 || CGRectGetWidth(self.view.bounds) > CGRectGetHeight(self.view.bounds)
        ? UILayoutConstraintAxisHorizontal : UILayoutConstraintAxisVertical;
}

- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    _visible = YES;
    [self startDisplayLink];
}

- (void)viewWillDisappear:(BOOL)animated {
    [super viewWillDisappear:animated];
    _visible = NO;
    [self stopDisplayLink];
}

- (void)pause:(NSNotification *)note {
    if (note.object == self.view.window.windowScene) [self stopDisplayLink];
}

- (void)resume:(NSNotification *)note {
    if (note.object == self.view.window.windowScene) [self startDisplayLink];
}

- (void)stopDisplayLink {
    [_link invalidate];
    _link = nil;
}

- (void)startDisplayLink {
    if (!_visible || _step || _link || self.view.window.windowScene.activationState != UISceneActivationStateForegroundActive) return;
    [_rates removeAllObjects];
    [_intervals removeAllObjects];
    _intervalChart.points = @[];
    _rateChart.points = @[];
    _last = _lastUpdate = 0;
    _count = 0;
    _rate.text = @"正在测量刷新回调";
    _range.text = @"";
    _link = [CADisplayLink displayLinkWithTarget:self selector:@selector(frame:)];
    float maximum = (float)self.view.window.screen.maximumFramesPerSecond;
    if (maximum > 0) _link.preferredFrameRateRange = CAFrameRateRangeMake(maximum, maximum, maximum);
    [_link addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
}

- (void)frame:(CADisplayLink *)link {
    CFTimeInterval now = link.timestamp;
    if (now <= _last) return;
    if (!_last) {
        _origin = _last = _bucket = now;
        return;
    }
    double elapsed = now - _origin;
    CGFloat w = MAX(0, CGRectGetWidth(_motion.bounds)-54);
    CGFloat h = MAX(0, CGRectGetHeight(_motion.bounds)-54);
    _ring.center = CGPointMake(27 + w*fabs(fmod(elapsed*.57, 2)-1), 27 + h*fabs(fmod(elapsed*.91, 2)-1));
    [_intervals addObject:@{@"x":@(now), @"interval":@((now-_last)*1000), @"segment":@0}];
    _last = now;
    while ([_intervals.firstObject[@"x"] doubleValue] < now-1) [_intervals removeObjectAtIndex:0];
    _count++;
    if (now-_bucket >= 1) {
        [_rates addObject:@{@"x":@(now), @"fps":@(_count/(now-_bucket)), @"segment":@0}];
        while ([_rates.firstObject[@"x"] doubleValue] < now-120) [_rates removeObjectAtIndex:0];
        _rateChart.points = _rates;
        _bucket = now;
        _count = 0;
    }
    if (now-_lastUpdate < .25) return;
    _lastUpdate = now;
    _intervalChart.points = _intervals;
    double low = DBL_MAX, high = 0, sum = 0;
    for (NSDictionary *point in _intervals) {
        double ms = [point[@"interval"] doubleValue];
        low = MIN(low, ms);
        high = MAX(high, ms);
        sum += ms;
    }
    _rate.text = [NSString stringWithFormat:@"刷新回调 %.2f Hz", 1000.0*_intervals.count/sum];
    _range.text = [NSString stringWithFormat:@"系统上限 %ld Hz    近一秒平均 %.2f ms    最短 %.2f ms    最长 %.2f ms",
                  (long)self.view.window.screen.maximumFramesPerSecond, sum/_intervals.count, low, high];
}

- (void)showPattern:(NSUInteger)step {
    _step = step;
    _dashboard.hidden = step != 0;
    [self stopDisplayLink];
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _gradient.hidden = step <= _colors.count;
    self.view.backgroundColor = step && step <= _colors.count ? _colors[step-1] : EPTheme.background;
    if (!_gradient.hidden) {
        NSUInteger index = step-_colors.count-1;
        CGPoint a = CGPointMake(0, 0), b = index < 2 ? CGPointMake(0, 1) : CGPointMake(1, 0);
        _gradient.startPoint = index % 2 ? b : a;
        _gradient.endPoint = index % 2 ? a : b;
    }
    [CATransaction commit];
    if (!step) [self startDisplayLink];
}

- (void)nextPattern { [self showPattern:(_step+1)%(_colors.count+5)]; }
- (void)previousPattern { [self showPattern:_step ? _step-1 : _colors.count+4]; }
- (void)hold:(UILongPressGestureRecognizer *)sender {
    if (sender.state == UIGestureRecognizerStateBegan) [self close];
}
- (BOOL)accessibilityPerformEscape { [self close]; return YES; }
- (void)close { [self dismissViewControllerAnimated:YES completion:nil]; }
@end

extern NSDictionary *elishTextureResidency(void);

@implementation EPDiagnostics {
    CAMetalLayer *_surface;
    UIStackView *_tests;
    UITextView *_values;
    CGSize _lastSize;
    NSString *_measured;
    BOOL _sampling;
    UILabel *_textureResult;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"显示与音频诊断";
    self.view.backgroundColor = EPTheme.background;
    _surface = [CAMetalLayer layer];
    _surface.device = MTLCreateSystemDefaultDevice();
    _surface.pixelFormat = MTLPixelFormatBGRA8Unorm;
    _surface.allowsNextDrawableTimeout = YES;
    [self.view.layer addSublayer:_surface];
    _tests = [UIStackView new];
    _tests.distribution = UIStackViewDistributionFillEqually;
    _tests.spacing = 12;
    _tests.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:_tests];
    [self addTest:@"屏幕测试" action:@selector(screenTest)];
    [self addTest:@"触控测试" action:@selector(inputTest)];
    [self addTest:@"纹理测试" action:@selector(textureTest:)];
    _textureResult = [UILabel new];
    _textureResult.translatesAutoresizingMaskIntoConstraints = NO;
    _textureResult.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
    _textureResult.textColor = EPTheme.text;
    _textureResult.numberOfLines = 0;
    _textureResult.accessibilityIdentifier = @"ep.textures.result";
    _textureResult.text = @"纹理测试将同时保留 36 张 RGBA 纹理，逐张检查颜色和透明度。";
    [self.view addSubview:_textureResult];
    _values = [UITextView new];
    _values.translatesAutoresizingMaskIntoConstraints = NO;
    _values.contentInsetAdjustmentBehavior = UIScrollViewContentInsetAdjustmentNever;
    _values.editable = NO;
    _values.backgroundColor = EPTheme.background;
    _values.textColor = EPTheme.text;
    _values.font = [UIFont monospacedSystemFontOfSize:15 weight:UIFontWeightRegular];
    _values.textContainerInset = UIEdgeInsetsMake(20,16,26,16);
    [self.view addSubview:_values];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [_tests.topAnchor constraintEqualToAnchor:safe.topAnchor constant:14],
        [_tests.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:16],
        [_tests.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-16],
        [_tests.heightAnchor constraintGreaterThanOrEqualToConstant:50],
        [_textureResult.topAnchor constraintEqualToAnchor:_tests.bottomAnchor constant:14],
        [_textureResult.leadingAnchor constraintEqualToAnchor:_tests.leadingAnchor],
        [_textureResult.trailingAnchor constraintEqualToAnchor:_tests.trailingAnchor],
        [_values.topAnchor constraintEqualToAnchor:_textureResult.bottomAnchor constant:4],
        [_values.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor],
        [_values.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [_values.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor]]];
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"重新读取" style:UIBarButtonItemStylePlain
                                                                           target:self action:@selector(measure)];
}
- (void)addTest:(NSString *)title action:(SEL)action {
    UIButtonConfiguration *config = UIButtonConfiguration.tintedButtonConfiguration;
    config.title = title;
    config.baseBackgroundColor = EPTheme.accent;
    config.baseForegroundColor = EPTheme.accent;
    config.cornerStyle = UIButtonConfigurationCornerStyleLarge;
    UIButton *button = [UIButton buttonWithConfiguration:config primaryAction:nil];
    [button addTarget:self action:action forControlEvents:UIControlEventTouchUpInside];
    [_tests addArrangedSubview:button];
}
- (void)screenTest {
    EPScreenTest *test = [EPScreenTest new];
    test.modalPresentationStyle = UIModalPresentationFullScreen;
    [self presentViewController:test animated:YES completion:nil];
}
- (void)inputTest {
    [self.navigationController pushViewController:[EPInputBench new] animated:YES];
}
- (void)textureTest:(UIButton *)sender {
    sender.enabled = NO;
    _textureResult.text = @"正在写入并读回 576 MiB 纹理";
    _textureResult.accessibilityValue = nil;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        NSDictionary *result;
        @autoreleasepool { result = elishTextureResidency(); }
        dispatch_async(dispatch_get_main_queue(),^{
            sender.enabled = YES;
            UILabel *label = self->_textureResult;
            if (result[@"error"]) {
                NSString *step = @{@"pressure":@"内存不足",@"busy":@"测试正在运行",@"initialization":@"Metal 初始化失败",
                                   @"allocation":@"纹理分配失败",@"upload":@"纹理上传失败",@"readback":@"纹理读回失败",
                                   @"pixels":@"纹理像素不匹配"}[result[@"error"]];
                label.text = result[@"index"] ? [NSString stringWithFormat:@"第 %ld 张纹理 · %@",(long)[result[@"index"] integerValue]+1,step] : step;
            } else {
                label.text = [NSString stringWithFormat:@"%@ 张纹理像素全部一致 · %lu MiB · %.2f 秒",result[@"textures"],
                              (unsigned long)([result[@"checked_bytes"] unsignedLongLongValue] >> 20),[result[@"elapsed_us"] doubleValue]/1e6];
            }
            NSArray *durations = [result[@"alloc_us"] sortedArrayUsingSelector:@selector(compare:)];
            if (durations.count) label.accessibilityValue = [NSString stringWithFormat:@"分配耗时中位数 %@ 微秒，最长 %@ 微秒",
                                                              durations[durations.count/2],durations.lastObject];
        });
    });
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    UIWindow *window = self.view.window;
    if (!window.windowScene || CGRectIsEmpty(window.bounds)) return;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _surface.frame = [self.view convertRect:window.bounds fromView:window];
    _surface.contentsScale = window.screen.scale;
    [CATransaction commit];
    if (!CGSizeEqualToSize(_surface.drawableSize,_lastSize) || !_measured) [self measure];
    else [self update];
}
- (void)measure {
    if (_sampling) return;
    _sampling = YES;
    _lastSize = _surface.drawableSize;
    _measured = @"读取中";
    [self update];
    CAMetalLayer *surface = _surface;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        @autoreleasepool {
            id<CAMetalDrawable> d = surface.device ? [surface nextDrawable] : nil;
            NSString *pixels = d.texture ? [NSString stringWithFormat:@"%lu × %lu px",
                                            (unsigned long)d.texture.width,(unsigned long)d.texture.height] : @"不可用";
            dispatch_async(dispatch_get_main_queue(),^{
                self->_sampling = NO;
                self->_measured = pixels;
                if (!CGSizeEqualToSize(self->_lastSize,surface.drawableSize)) [self measure];
                else [self update];
            });
        }
    });
}
- (void)update {
    UIWindow *window = self.view.window;
    UIWindowScene *scene = window.windowScene;
    if (!scene) return;
    UIScreen *screen = scene.screen;
    NSDictionary *plist = NSBundle.mainBundle.infoDictionary;
    AVAudioSession *audio = AVAudioSession.sharedInstance;
    NSString *orientation = @{@1:@"竖屏",@2:@"倒置竖屏",@3:@"横屏左",@4:@"横屏右"}[@(scene.interfaceOrientation)] ?: @"未知";
    NSString *text = [NSString stringWithFormat:
        @"%@    %ld Hz 上限\nEDR 余量    当前 %.2f 倍    潜在 %.2f 倍\n\nUIScreen.bounds   %@ pt\nnativeBounds      %@ px\nscale             %.4f\nnativeScale       %.4f\n"
         "\nUIWindowScene.coordinateSpace.bounds\n%@ pt\nwindow.bounds     %@ pt\nview.bounds       %@ pt\n"
         "safeAreaInsets    %@\nwindow.layer.contentsScale   %.4f\n"
         "\n窗口大小的诊断图层\nCAMetalLayer.bounds   %@ pt\ndrawableSize          %@ px\n实际 drawable.texture  %@\n"
         "Metal 设备   %@\n只读取诊断图层的纹理尺寸，不提交显示帧。\n"
         "\n多场景声明    %@\n已连接场景    %lu\n当前场景窗口  %lu\n启动屏        %@\n全屏限制      %@\n支持方向\n%@\n"
         "\n音频类别    %@\n允许混音    %@\n降低其他音量  %@\n其他音频正在播放  %@",
        orientation,(long)screen.maximumFramesPerSecond,screen.currentEDRHeadroom,screen.potentialEDRHeadroom,
        NSStringFromCGRect(screen.bounds),NSStringFromCGRect(screen.nativeBounds),
        screen.scale,screen.nativeScale,NSStringFromCGRect(scene.coordinateSpace.bounds),NSStringFromCGRect(window.bounds),
        NSStringFromCGRect(self.view.bounds),NSStringFromUIEdgeInsets(window.safeAreaInsets),window.layer.contentsScale,
        NSStringFromCGRect(_surface.bounds),NSStringFromCGSize(_surface.drawableSize),_measured ?: @"不可用",
        _surface.device.name ?: @"不可用",
        [plist[@"UIApplicationSceneManifest"][@"UIApplicationSupportsMultipleScenes"] boolValue] ? @"开启" : @"关闭",
        (unsigned long)UIApplication.sharedApplication.connectedScenes.count,(unsigned long)scene.windows.count,
        plist[@"UILaunchScreen"] ? @"UILaunchScreen" : @"未声明",
        [plist[@"UIRequiresFullScreen"] boolValue] ? @"开启" : @"关闭",
        [plist[@"UISupportedInterfaceOrientations"] componentsJoinedByString:@"\n"],audio.category,
        audio.categoryOptions & AVAudioSessionCategoryOptionMixWithOthers ? @"是" : @"否",
        audio.categoryOptions & AVAudioSessionCategoryOptionDuckOthers ? @"是" : @"否",audio.otherAudioPlaying ? @"是" : @"否"];
    if (![_values.text isEqual:text]) _values.text = text;
}
@end
