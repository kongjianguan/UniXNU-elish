#import "Forecast.h"
#include <notify.h>
#include <objc/runtime.h>
#include <os/log.h>

@protocol ELWidget <NSObject>
- (NSString *)extensionBundleIdentifier;
- (NSString *)kind;
@end

@protocol ELWidgetContainer <NSObject>
- (id<ELWidget>)_avocadoWidget;
- (NSInteger)userVisibilityStatus;
@end

@protocol ELWidgetSurface <NSObject>
- (UIView *)widgetView;
- (BOOL)isBlockedForScreenTimeExpiration;
@end

@protocol ELHomeIcon <NSObject>
- (BOOL)isEditing;
- (BOOL)isDragging;
@end

static os_log_t activity;
static char forecastKey;
static BOOL unlocked(void);

@interface ELWeatherView : UIView <UIGestureRecognizerDelegate>
@property(nonatomic) BOOL settled;
- (void)display:(ELForecast *)forecast;
@end

@implementation ELWeatherView {
    UILabel *_city;
    UILabel *_temperature;
    UILabel *_conditions;
    UILabel *_range;
    UILabel *_time;
    NSArray<UILabel *> *_days;
    NSArray<UILabel *> *_summaries;
    CAGradientLayer *_light;
    UITapGestureRecognizer *_tap;
}

- (UILabel *)label:(CGFloat)size weight:(UIFontWeight)weight {
    UILabel *label = [UILabel new];
    label.font = [UIFont systemFontOfSize:size weight:weight];
    label.textColor = UIColor.whiteColor;
    label.adjustsFontSizeToFitWidth = YES;
    label.minimumScaleFactor = .75;
    [self addSubview:label];
    return label;
}

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (!self) return nil;
    self.userInteractionEnabled = NO;
    self.clipsToBounds = YES;
    self.layer.cornerCurve = kCACornerCurveContinuous;
    self.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    self.isAccessibilityElement = YES;
    self.accessibilityIdentifier = @"elish.weather.widget";
    self.accessibilityTraits = UIAccessibilityTraitButton;
    _tap = [[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(openWeather)];
    _tap.cancelsTouchesInView = NO;
    _tap.delegate = self;
    _light = [CAGradientLayer layer];
    _light.colors = @[(id)[UIColor colorWithWhite:1 alpha:.13].CGColor, (id)UIColor.clearColor.CGColor,
                      (id)[UIColor colorWithWhite:0 alpha:.18].CGColor];
    [self.layer addSublayer:_light];
    _city = [self label:17 weight:UIFontWeightSemibold];
    _temperature = [self label:40 weight:UIFontWeightLight];
    _conditions = [self label:15 weight:UIFontWeightMedium];
    _range = [self label:13 weight:UIFontWeightRegular];
    _time = [self label:11 weight:UIFontWeightRegular];
    NSMutableArray *days = [NSMutableArray array], *descriptions = [NSMutableArray array];
    for (int i = 0; i < 4; i++) {
        [days addObject:[self label:13 weight:UIFontWeightRegular]];
        UILabel *summary = [self label:13 weight:UIFontWeightMedium];
        summary.textAlignment = NSTextAlignmentRight;
        [descriptions addObject:summary];
    }
    _days = days;
    _summaries = descriptions;
    return self;
}

- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat w = CGRectGetWidth(self.bounds), h = CGRectGetHeight(self.bounds);
    self.layer.cornerRadius = MIN(22, MIN(w, h) * .15);
    CGFloat pad = w < 180 ? 10 : 16;
    CGFloat inner = MAX(0, w - 2 * pad);
    _light.frame = self.bounds;
    _city.frame = CGRectMake(pad, pad - 2, inner, 21);
    _temperature.frame = CGRectMake(pad, pad + 18, inner, 45);
    _conditions.frame = CGRectMake(pad, pad + 63, inner, 18);
    _range.frame = CGRectMake(pad, pad + 81, inner, 16);
    _time.frame = CGRectMake(pad, h - pad - 12, inner, 15);
    _range.hidden = h < 2 * pad + 110;
    _conditions.hidden = h < 2 * pad + 95;
    CGFloat top = pad + 106;
    CGFloat row = (h - top - pad - 20) / 4;
    for (NSUInteger index = 0; index < _days.count; index++) {
        _days[index].hidden = _summaries[index].hidden = row < 17 || inner < 174;
        if (_days[index].hidden) continue;
        _days[index].frame = CGRectMake(pad, top + index * row, inner * .41, row);
        _summaries[index].frame = CGRectMake(pad + inner * .41, top + index * row, inner * .59, row);
    }
}

- (void)willMoveToWindow:(UIWindow *)newWindow {
    [_tap.view removeGestureRecognizer:_tap];
    [super willMoveToWindow:newWindow];
}

- (void)didMoveToWindow {
    [super didMoveToWindow];
    if (!self.window) return;
    Class icon = objc_lookUpClass("SBIconView");
    UIView *host = self.superview;
    while (host && ![host isKindOfClass:icon]) host = host.superview;
    if ([host respondsToSelector:@selector(isEditing)] && [host respondsToSelector:@selector(isDragging)])
        [host addGestureRecognizer:_tap];
    os_log(activity, "Forecast icon attached=%{public}d", _tap.view != nil);
}

- (BOOL)canOpen {
    UIView<ELHomeIcon> *icon = (UIView<ELHomeIcon> *)_tap.view;
    UIView<ELWidgetSurface> *container = (UIView<ELWidgetSurface> *)self.superview;
    if (!self.settled || !self.window || !icon || !unlocked() || icon.isEditing || icon.isDragging ||
        ![container respondsToSelector:@selector(isBlockedForScreenTimeExpiration)] || container.isBlockedForScreenTimeExpiration)
        return NO;
    for (UIView *view = self; view; view = view.superview) {
        if (view.hidden || view.alpha < .01) return NO;
        if (view == icon) return YES;
    }
    return NO;
}

- (BOOL)gestureRecognizer:(UIGestureRecognizer *)recognizer shouldReceiveTouch:(UITouch *)touch {
    return CGRectContainsPoint(self.bounds, [touch locationInView:self]) && [self canOpen];
}

- (BOOL)gestureRecognizer:(UIGestureRecognizer *)recognizer shouldRecognizeSimultaneouslyWithGestureRecognizer:(UIGestureRecognizer *)other {
    return [other isKindOfClass:UITapGestureRecognizer.class];
}

- (void)openWeather {
    if (![self canOpen]) return;
    [UIApplication.sharedApplication openURL:[NSURL URLWithString:@"weather://"] options:@{} completionHandler:^(BOOL opened) {
        os_log(activity, "Opened forecast=%{public}d", opened);
    }];
}

- (BOOL)accessibilityActivate {
    if (![self canOpen]) return NO;
    [self openWeather];
    return YES;
}

- (void)display:(ELForecast *)forecast {
    self.hidden = !forecast;
    if (!forecast) {
        self.accessibilityLabel = nil;
        for (UILabel *label in self.subviews) label.text = nil;
        return;
    }
    self.backgroundColor = forecast.sky;
    _city.text = forecast.title;
    _temperature.text = forecast.temperature;
    _conditions.text = forecast.conditions;
    _range.text = forecast.range;
    NSString *flag = forecast.age > 3600 || forecast.age < -300 ? @"上次预报 " : @"";
    _time.text = [NSString stringWithFormat:@"Open-Meteo  %@%@", flag, forecast.localTime];
    self.accessibilityLabel = [NSString stringWithFormat:@"%@，%@，%@，%@，%@", forecast.title,
        forecast.temperature, forecast.conditions, forecast.range, _time.text];
    for (NSUInteger index = 0; index < _days.count; index++) {
        _days[index].text = [forecast day:index + 1];
        _summaries[index].text = [forecast descriptionForDay:index + 1];
    }
}
@end

static NSHashTable<ELWeatherView *> *views;
static ELForecast *active;
static NSURLSessionDataTask *pending;
static int lockToken;
static NSUInteger revision;

static BOOL unlocked(void) {
    uint64_t locked = 1;
    return notify_get_state(lockToken, &locked) == NOTIFY_STATUS_OK && !locked;
}

static void refresh(void) {
    if (!active || pending || active.age < 900 || !unlocked()) return;
    BOOL onScreen = NO;
    for (ELWeatherView *view in views) {
        if (view.settled && view.window && !view.window.hidden) onScreen = YES;
    }
    if (!onScreen) return;
    NSUInteger token = revision;
    pending = [ELForecast fetch:active.city completion:^(ELForecast *result, NSString *issue) {
        if (token != revision) return;
        pending = nil;
        if (!unlocked()) return;
        if (!issue) active = result;
        for (ELWeatherView *view in views) [view display:active];
    }];
}

static void reload(void) {
    BOOL open = unlocked();
    ELForecast *saved = open ? ELForecast.saved : nil;
    if ([active.city[@"id"] isEqual:saved.city[@"id"]] && active.age <= saved.age) {
        refresh();
        return;
    }
    ++revision;
    [pending cancel];
    pending = nil;
    active = saved;
    os_log(activity, "Forecast changed unlocked=%{public}d data=%{public}d views=%{public}lu", open, active != nil, (unsigned long)views.count);
    for (ELWeatherView *view in views) [view display:active];
    refresh();
}

static void position(UIView<ELWidgetSurface> *container, ELWeatherView *view) {
    UIView *content = container.widgetView;
    if (content.superview != container) {
        [view removeFromSuperview];
        return;
    }
    if (view.superview != container) [container insertSubview:view aboveSubview:content];
    if (!CGRectEqualToRect(view.frame, container.bounds)) view.frame = container.bounds;
}

static void updateView(UIViewController<ELWidgetContainer> *owner) {
    UIView<ELWidgetSurface> *container = (UIView<ELWidgetSurface> *)owner.viewIfLoaded;
    if (![container respondsToSelector:@selector(widgetView)]) return;
    ELWeatherView *view = objc_getAssociatedObject(container, &forecastKey);
    id<ELWidget> widget = [owner _avocadoWidget];
    if (![widget respondsToSelector:@selector(extensionBundleIdentifier)] ||
        ![widget respondsToSelector:@selector(kind)] ||
        ![widget.extensionBundleIdentifier isEqualToString:@"com.apple.weather.widget"] ||
        ![widget.kind isEqualToString:@"com.apple.weather"]) {
        if (view) {
            [view removeFromSuperview];
            objc_setAssociatedObject(container, &forecastKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        }
        return;
    }
    if (!view) {
        view = [[ELWeatherView alloc] initWithFrame:container.bounds];
        objc_setAssociatedObject(container, &forecastKey, view, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        [views addObject:view];
        [view display:active];
        os_log(activity, "Attached forecast data=%{public}d", active != nil);
    }
    position(container, view);
    BOOL settled = owner.userVisibilityStatus == 3;
    if (settled && !view.settled) dispatch_async(dispatch_get_main_queue(), ^{ reload(); });
    view.settled = settled;
}

void ELInstallWeatherWidget(void) {
    activity = os_log_create("local.elish.weather", "widget");
    Class host = objc_lookUpClass("SBHWidgetContainerViewController");
    Class surface = objc_lookUpClass("SBHWidgetContainerView");
    SEL layout = @selector(layoutSubviews);
    Method layoutMethod = class_getInstanceMethod(surface, layout);
    SEL visibility = sel_registerName("_updateWidgetVisibility");
    Method method = class_getInstanceMethod(host, visibility);
    if (!method || strcmp(method_getTypeEncoding(method), "v16@0:8") || !layoutMethod ||
        strcmp(method_getTypeEncoding(layoutMethod), "v16@0:8") || !class_getInstanceMethod(surface, @selector(widgetView)) ||
        !class_getInstanceMethod(host, @selector(_avocadoWidget)) ||
        !class_getInstanceMethod(host, @selector(userVisibilityStatus)) ||
        ![host isSubclassOfClass:UIViewController.class]) {
        os_log_error(activity, "Missing widget container methods");
        return;
    }
    static int changed;
    if (notify_register_dispatch("com.apple.springboard.lockstate", &lockToken, dispatch_get_main_queue(),
            ^(int token) { reload(); }) != NOTIFY_STATUS_OK) return;
    if (notify_register_dispatch(ELForecastChanged, &changed, dispatch_get_main_queue(),
            ^(int token) { reload(); }) != NOTIFY_STATUS_OK) {
        notify_cancel(lockToken);
        return;
    }
    views = NSHashTable.weakObjectsHashTable;
    reload();
    void (*originalLayout)(id, SEL) = (void (*)(id, SEL))method_getImplementation(layoutMethod);
    IMP resize = imp_implementationWithBlock(^(UIView<ELWidgetSurface> *container) {
        originalLayout(container, layout);
        ELWeatherView *view = objc_getAssociatedObject(container, &forecastKey);
        if (view) position(container, view);
    });
    class_replaceMethod(surface, layout, resize, method_getTypeEncoding(layoutMethod));
    void (*original)(id, SEL) = (void (*)(id, SEL))method_getImplementation(method);
    IMP update = imp_implementationWithBlock(^(UIViewController<ELWidgetContainer> *owner) {
        original(owner, visibility);
        updateView(owner);
    });
    class_replaceMethod(host, visibility, update, method_getTypeEncoding(method));
    [NSTimer scheduledTimerWithTimeInterval:300 repeats:YES block:^(NSTimer *timer) { refresh(); }];
}
