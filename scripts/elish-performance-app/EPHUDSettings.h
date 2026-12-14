#import <Foundation/Foundation.h>
#import <QuartzCore/QuartzCore.h>
#import <math.h>

#ifdef EP_DAEMON
#import <CoreText/CoreText.h>
#else
#import <UIKit/UIKit.h>

@class EPClient;
@interface EPHUDSettings : UIViewController
- (instancetype)initWithClient:(EPClient *)client;
- (void)updateState:(NSDictionary *)state;
@end
#endif

NS_INLINE NSArray<NSString *> *EPHUDMetrics(void) {
    return @[@"timing",@"cpu",@"gpu",@"temperature",@"slow",@"power",@"memory"];
}

NS_INLINE NSArray<NSString *> *EPHUDPositions(void) {
    return @[@"top_left",@"top_right",@"bottom_left",@"bottom_right"];
}

NS_INLINE NSArray<NSNumber *> *EPHUDIntervals(void) {
    return @[@250,@500,@1000,@2000];
}

NS_INLINE NSDictionary *EPHUDDefaults(void) {
    return @{@"mode":@"dashboard",@"position":@"top_right",@"opacity":@100,
             @"interval_ms":@500,@"metrics":EPHUDMetrics()};
}

NS_INLINE BOOL EPHUDInteger(id value) {
    return [value isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)value) == CFNumberGetTypeID() &&
           !CFNumberIsFloatType((__bridge CFNumberRef)value);
}

NS_INLINE BOOL EPHUDValid(NSDictionary *options) {
    if (![options isKindOfClass:NSDictionary.class] || options.count != 5) return NO;
    NSString *mode = options[@"mode"], *position = options[@"position"];
    NSNumber *opacity = options[@"opacity"], *interval = options[@"interval_ms"];
    NSArray *metrics = options[@"metrics"];
    if (![mode isKindOfClass:NSString.class] || (![mode isEqual:@"fps"] && ![mode isEqual:@"dashboard"])) return NO;
    if (![position isKindOfClass:NSString.class] || ![EPHUDPositions() containsObject:position]) return NO;
    if (!EPHUDInteger(opacity) || opacity.integerValue < 40 || opacity.integerValue > 100) return NO;
    if (!EPHUDInteger(interval) || ![EPHUDIntervals() containsObject:interval]) return NO;
    NSArray *allowed = EPHUDMetrics();
    if (![metrics isKindOfClass:NSArray.class] || metrics.count > allowed.count) return NO;
    for (id key in metrics)
        if (![key isKindOfClass:NSString.class] || ![allowed containsObject:key]) return NO;
    return [NSSet setWithArray:metrics].count == metrics.count;
}

enum { EPHUDHistoryCount = 16 };
typedef struct {
    uint64_t count, duration, peak, slow;
} EPHUDWindow;

// 服务与应用分开链接，共用同一组图层和排版。
typedef struct {
    CAGradientLayer *root;
    CATextLayer *source, *fps, *title, *detail, *rate;
    CALayer *divider, *cpuBar, *gpuBar;
    CAShapeLayer *normalBars, *slowBars;
    NSDictionary<NSString *,CATextLayer *> *fields;
} EPHUDPanel;

NS_INLINE CATextLayer *EPHUDLabel(CALayer *parent, CGFloat size, CGColorRef color) {
    CATextLayer *label = [CATextLayer layer];
#ifdef EP_DAEMON
    CTFontRef font = CTFontCreateUIFontForLanguage(kCTFontUIFontEmphasizedSystem,size,NULL);
    if (font) {
        label.font = font;
        CFRelease(font);
    }
#else
    label.font = (__bridge CFTypeRef)[UIFont boldSystemFontOfSize:size];
#endif
    label.fontSize = size;
    label.contentsScale = parent.contentsScale;
    label.foregroundColor = color;
    label.truncationMode = kCATruncationEnd;
    [parent addSublayer:label];
    return label;
}

NS_INLINE CALayer *EPHUDLoadBar(CALayer *panel, CGColorRef edge, CGColorRef color) {
    CALayer *track = [CALayer layer];
    track.cornerRadius = 1;
    track.backgroundColor = edge;
    [panel addSublayer:track];
    CALayer *bar = [CALayer layer];
    bar.cornerRadius = 1;
    bar.backgroundColor = color;
    [track addSublayer:bar];
    return bar;
}

NS_INLINE void EPHUDCreate(EPHUDPanel *p, CGFloat scale) {
    CAGradientLayer *root = [CAGradientLayer layer];
    p->root = root;
    root.contentsScale = scale;
    root.cornerCurve = kCACornerCurveContinuous;
    root.cornerRadius = 14;
    root.borderWidth = 1/scale;
    root.startPoint = CGPointMake(0,0);
    root.endPoint = CGPointMake(.8,1);
    root.colors = @[CFBridgingRelease(CGColorCreateSRGB(.10,.19,.28,.86)),
                    CFBridgingRelease(CGColorCreateSRGB(.025,.04,.075,.83))];
    CGColorRef edge = CGColorCreateSRGB(1,1,1,.22);
    CGColorRef text = CGColorCreateSRGB(.98,.99,1,1);
    CGColorRef secondary = CGColorCreateSRGB(.81,.88,.95,1);
    CGColorRef blue = CGColorCreateSRGB(.42,.83,1,1);
    CGColorRef mint = CGColorCreateSRGB(.37,.94,.77,1);
    CGColorRef amber = CGColorCreateSRGB(1,.76,.35,1);
    root.borderColor = edge;
    p->divider = [CALayer layer];
    p->divider.backgroundColor = edge;
    [root addSublayer:p->divider];
    p->source = EPHUDLabel(root,10.5,secondary);
    p->fps = EPHUDLabel(root,20,blue);
    p->source.alignmentMode = p->fps.alignmentMode = kCAAlignmentCenter;
    p->normalBars = [CAShapeLayer layer];
    p->slowBars = [CAShapeLayer layer];
    p->normalBars.fillColor = blue;
    p->slowBars.fillColor = amber;
    for (CAShapeLayer *bars in @[p->normalBars,p->slowBars]) {
        bars.frame = CGRectMake(8,39,55,12);
        bars.contentsScale = scale;
        [root addSublayer:bars];
    }
    p->title = EPHUDLabel(root,11,text);
    p->detail = EPHUDLabel(root,10.5,secondary);
    p->rate = EPHUDLabel(root,10.5,secondary);
    p->rate.alignmentMode = kCAAlignmentRight;
    NSMutableDictionary *fields = [NSMutableDictionary dictionary];
    for (NSString *key in EPHUDMetrics()) {
        if ([key isEqual:@"timing"]) continue;
        CGFloat size = [key isEqual:@"power"] || [key isEqual:@"memory"] ? 10.5 : 11;
        fields[key] = EPHUDLabel(root,size,text);
    }
    p->fields = fields;
    p->cpuBar = EPHUDLoadBar(root,edge,blue);
    p->gpuBar = EPHUDLoadBar(root,edge,mint);
    CGColorRelease(edge);
    CGColorRelease(text);
    CGColorRelease(secondary);
    CGColorRelease(blue);
    CGColorRelease(mint);
    CGColorRelease(amber);
}

NS_INLINE void EPHUDLayout(EPHUDPanel *p, NSDictionary *options, BOOL recording) {
    BOOL compact = [options[@"mode"] isEqual:@"fps"];
    NSArray *metrics = compact ? @[] : options[@"metrics"];
    BOOL timing = [metrics containsObject:@"timing"];
    NSMutableArray<NSString *> *shown = [NSMutableArray array];
    for (NSString *key in EPHUDMetrics()) {
        CATextLayer *label = p->fields[key];
        if (!label) continue;
        label.hidden = ![metrics containsObject:key];
        if (!label.hidden) [shown addObject:key];
    }
    CGFloat height = timing || shown.count > 3 || (compact && recording) ? 56 : 42;
    CGFloat width = compact ? (recording ? 84 : 70) : 304;
    p->root.bounds = CGRectMake(0,0,width,height);
    p->root.opacity = [options[@"opacity"] floatValue]/100.f;
    p->divider.hidden = p->title.hidden = p->rate.hidden = compact;
    p->detail.hidden = !recording && !timing;
    p->divider.frame = CGRectMake(70,8,1/p->root.contentsScale,height-16);
    p->normalBars.hidden = p->slowBars.hidden = !timing;
    CGFloat offset = (height-42)/2;
    CGFloat header = shown.count ? 4 : (height-15)/2;
    p->title.frame = CGRectMake(79,header,p->detail.hidden ? 170 : 98,15);
    p->detail.frame = compact ? CGRectMake(4,39,76,14) : CGRectMake(181,header,72,15);
    p->detail.alignmentMode = compact ? kCAAlignmentCenter : kCAAlignmentLeft;
    p->rate.frame = CGRectMake(254,header,41,15);
    CGFloat top = timing || compact ? 0 : offset;
    CGFloat left = compact ? (width-62)/2 : 4;
    p->source.frame = CGRectMake(left,2+top,62,13);
    p->fps.frame = CGRectMake(left,15+top,62,24);
    // 内存读数最长，三列时为末列留出 80 pt。
    for (NSUInteger i=0; i<shown.count; ++i) {
        NSUInteger row = i/3, column = i%3;
        NSUInteger count = MIN((NSUInteger)3,shown.count-row*3);
        CGFloat step = count == 3 ? 68 : 108;
        CGFloat x = 79+column*step;
        CGFloat y = shown.count <= 3 ? 20+offset : 19+row*19;
        CATextLayer *field = p->fields[shown[i]];
        BOOL right = column+1 == count && column != 0;
        field.frame = CGRectMake(x,y,right ? 295-x : step-3,15);
        field.alignmentMode = right ? kCAAlignmentRight : kCAAlignmentLeft;
    }
    for (NSString *key in @[@"cpu",@"gpu"]) {
        CALayer *track = [key isEqual:@"cpu"] ? p->cpuBar.superlayer : p->gpuBar.superlayer;
        CATextLayer *label = p->fields[key];
        track.hidden = label.hidden;
        CGFloat x = [label.alignmentMode isEqual:kCAAlignmentRight] ? CGRectGetMaxX(label.frame)-56 : label.frame.origin.x;
        track.frame = CGRectMake(x,CGRectGetMaxY(label.frame),56,2);
    }
}

NS_INLINE void EPHUDSetText(CATextLayer *layer, NSString *text) {
    if (![layer.string isEqual:text]) layer.string = text;
}

NS_INLINE void EPHUDSetLoad(CALayer *bar, NSNumber *load) {
    CALayer *track = bar.superlayer;
    track.hidden = !load;
    if (!load) return;
    CGRect fill = track.bounds;
    fill.size.width *= MIN(100.,MAX(0.,load.doubleValue))/100.;
    if (!CGRectEqualToRect(bar.frame,fill)) bar.frame = fill;
}

NS_INLINE NSString *EPHUDMetric(NSString *name, NSNumber *value, NSString *unit) {
    if (!value) return [name stringByAppendingString:@" —"];
    return [NSString stringWithFormat:@"%@ %.0f%@",name,value.doubleValue,unit];
}

NS_INLINE NSString *EPHUDPeak(uint64_t microseconds) {
    if (!microseconds) return @"最长 —";
    double ms = microseconds/1000.;
    if (ms >= 999.5) return [NSString stringWithFormat:@"最长 %.1f s",ms/1000.];
    if (ms >= 99.95) return [NSString stringWithFormat:@"最长 %.0f ms",ms];
    return [NSString stringWithFormat:@"最长 %.1f ms",ms];
}

NS_INLINE NSString *EPHUDPower(NSDictionary *sample) {
    if ([sample[@"battery_external"] boolValue])
        return [sample[@"battery_charging"] boolValue] ? @"正在充电" : @"外接供电";
    NSNumber *power = sample[@"power_mw"];
    if (!power) return @"放电 —";
    return [NSString stringWithFormat:@"放电 %.1f W",power.doubleValue/1000.];
}

NS_INLINE NSString *EPHUDMemory(NSDictionary *sample) {
    NSNumber *footprint = sample[@"footprint_bytes"];
    NSNumber *bytes = footprint ?: sample[@"free_bytes"];
    if (!bytes) return @"内存 —";
    return [NSString stringWithFormat:@"%@ %.0f MiB",footprint ? @"前台" : @"空闲",bytes.doubleValue/1048576.];
}

NS_INLINE void EPHUDDrawTiming(EPHUDPanel *p, const double *history) {
    CGMutablePathRef normal = CGPathCreateMutable();
    CGMutablePathRef slow = CGPathCreateMutable();
    for (unsigned i=0; i<EPHUDHistoryCount; ++i) {
        double periods = history[i];
        if (periods <= 0) continue;
        CGFloat height = MIN(12.,MAX(1.,round(periods*3)));
        CGPathAddRect(periods > 1.5 ? slow : normal,NULL,CGRectMake(i*3.5,12-height,2.5,height));
    }
    if (!p->normalBars.path || !CGPathEqualToPath(p->normalBars.path,normal)) p->normalBars.path = normal;
    if (!p->slowBars.path || !CGPathEqualToPath(p->slowBars.path,slow)) p->slowBars.path = slow;
    CGPathRelease(normal);
    CGPathRelease(slow);
}

NS_INLINE uint64_t EPHUDRemaining(uint64_t now, uint64_t stop) {
    return now < stop ? (stop-now-1)/1000000+1 : 0;
}

NS_INLINE void EPHUDClock(EPHUDPanel *p, uint64_t now, uint64_t stop, uint64_t elapsed) {
    uint64_t seconds = stop ? EPHUDRemaining(now,stop) : elapsed;
    EPHUDSetText(p->detail,[NSString stringWithFormat:@"%@ %02llu:%02llu",stop ? @"剩余" : @"录制",
                            (unsigned long long)(seconds/60),(unsigned long long)(seconds%60)]);
    p->detail.foregroundColor = p->gpuBar.backgroundColor;
}

NS_INLINE void EPHUDRender(EPHUDPanel *p, NSDictionary *sample, EPHUDWindow window,
                           const double *history, BOOL recording, uint64_t elapsed, uint64_t stop) {
    NSString *source = sample[@"fps_source"];
    NSString *caption = @"来源未知";
    if ([source isEqual:@"app"]) caption = @"应用 FPS";
    else if ([source isEqual:@"screen"]) caption = @"屏幕 FPS";
    else if ([source isEqual:@"compositor"]) caption = @"合成 FPS";
    EPHUDSetText(p->source,caption);
    NSString *fps = @"—";
    if (window.duration) {
        double rate = window.count*1e6/window.duration;
        if (rate < .1) fps = @"<0.1";
        else if (rate >= 99.95) fps = [NSString stringWithFormat:@"%.0f",rate];
        else fps = [NSString stringWithFormat:@"%.1f",rate];
    }
    EPHUDSetText(p->fps,fps);
    if (recording) EPHUDClock(p,[sample[@"t_us"] unsignedLongLongValue],stop,elapsed);
    if (p->title.hidden) return;
    if (!p->normalBars.hidden) EPHUDDrawTiming(p,history);
    EPHUDSetText(p->title,sample[@"process"] ?: sample[@"bundle"] ?: @"前台不可用");
    if (!recording && !p->detail.hidden) {
        EPHUDSetText(p->detail,EPHUDPeak(window.peak));
        p->detail.foregroundColor = p->rate.foregroundColor;
    }
    NSNumber *hz = sample[@"hz"];
    EPHUDSetText(p->rate,hz ? [NSString stringWithFormat:@"%@ Hz",hz] : @"— Hz");
    NSDictionary<NSString *,CATextLayer *> *fields = p->fields;
    if (!fields[@"cpu"].hidden) {
        EPHUDSetText(fields[@"cpu"],EPHUDMetric(@"CPU",sample[@"cpu_pct"],@"%"));
        EPHUDSetLoad(p->cpuBar,sample[@"cpu_pct"]);
    }
    if (!fields[@"gpu"].hidden) {
        EPHUDSetText(fields[@"gpu"],EPHUDMetric(@"GPU",sample[@"gpu_pct"],@"%"));
        EPHUDSetLoad(p->gpuBar,sample[@"gpu_pct"]);
    }
    if (!fields[@"temperature"].hidden)
        EPHUDSetText(fields[@"temperature"],EPHUDMetric(@"芯片",sample[@"temp_c"],@"°C"));
    if (!fields[@"slow"].hidden) {
        NSNumber *slow = window.count && hz.doubleValue > 0 ? @(window.slow) : nil;
        EPHUDSetText(fields[@"slow"],EPHUDMetric(@"慢帧",slow,@""));
        fields[@"slow"].foregroundColor = window.slow ? p->slowBars.fillColor : p->title.foregroundColor;
    }
    if (!fields[@"power"].hidden) EPHUDSetText(fields[@"power"],EPHUDPower(sample));
    if (!fields[@"memory"].hidden) EPHUDSetText(fields[@"memory"],EPHUDMemory(sample));
}
