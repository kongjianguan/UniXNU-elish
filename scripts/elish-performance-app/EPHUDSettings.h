#import <Foundation/Foundation.h>
#import <QuartzCore/QuartzCore.h>
#import <dispatch/dispatch.h>
#import <math.h>

#ifdef EP_DAEMON
#import <CoreText/CoreText.h>
dispatch_block_t EPHUDRequestRanking(void (^completion)(NSDictionary *ranking));
#else
#import <UIKit/UIKit.h>

@class EPClient;
@interface EPHUDSettings : UIViewController
- (instancetype)initWithClient:(EPClient *)client;
- (void)updateState:(NSDictionary *)state;
@end
#endif

NS_INLINE NSArray<NSArray<NSString *> *> *EPHUDExtraRows(void) {
    return @[@[@"cpu_mhz",@"gpu_mhz",@"battery_voltage_mv"],
             @[@"net_rx_bps",@"net_tx_bps"],@[@"app_disk_read_bps",@"app_disk_write_bps"]];
}

NS_INLINE NSArray<NSString *> *EPHUDMetrics(void) {
    static NSArray *keys;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        NSMutableArray *all = [@[@"timing",@"cpu",@"gpu",@"temperature",@"slow",@"power",@"battery",@"battery_temp",@"memory"] mutableCopy];
        for (NSArray *row in EPHUDExtraRows()) [all addObjectsFromArray:row];
        keys = all.copy;
    });
    return keys;
}

NS_INLINE NSArray<NSString *> *EPHUDModes(void) {
    return @[@"fps",@"dashboard",@"threads",@"thermal",@"processes"];
}

NS_INLINE BOOL EPHUDUsesFrames(NSDictionary *options) {
    NSString *mode = options[@"mode"];
    return [mode isEqual:@"fps"] || [mode isEqual:@"dashboard"];
}

NS_INLINE NSArray<NSNumber *> *EPHUDScales(void) {
    return @[@80,@100,@120,@140];
}

NS_INLINE NSArray<NSNumber *> *EPHUDSpacings(void) {
    return @[@0,@2,@4,@6];
}

NS_INLINE CGFloat EPHUDScale(NSDictionary *options) {
    NSNumber *percent = options[@"scale_pct"] ?: @100;
    return percent.doubleValue/100.;
}

NS_INLINE CGFloat EPHUDFit(CGSize size, CGSize available, NSDictionary *options) {
    CGFloat limit = MIN(available.width/size.width,available.height/size.height);
    return MIN(EPHUDScale(options),MAX(0,limit));
}

NS_INLINE NSArray<NSString *> *EPHUDPositions(void) {
    return @[@"top_left",@"top_right",@"bottom_left",@"bottom_right"];
}

NS_INLINE NSArray<NSNumber *> *EPHUDIntervals(void) {
    return @[@250,@500,@1000,@2000];
}

NS_INLINE NSDictionary *EPHUDDefaults(void) {
    return @{@"mode":@"dashboard",@"position":@"top_right",@"opacity":@100,
             @"interval_ms":@500,@"scale_pct":@100,@"line_spacing":@0,
             @"metrics":@[@"timing",@"cpu",@"gpu",@"temperature",@"slow",@"power",@"memory"]};
}

NS_INLINE BOOL EPHUDInteger(id value) {
    return [value isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)value) == CFNumberGetTypeID() &&
           !CFNumberIsFloatType((__bridge CFNumberRef)value);
}

NS_INLINE BOOL EPHUDValid(NSDictionary *options) {
    if (![options isKindOfClass:NSDictionary.class]) return NO;
    NSNumber *scale = options[@"scale_pct"], *spacing = options[@"line_spacing"];
    NSUInteger expected = 5 + (scale != nil) + (spacing != nil);
    if (options.count != expected) return NO;
    if (scale && (!EPHUDInteger(scale) || ![EPHUDScales() containsObject:scale])) return NO;
    if (spacing && (!EPHUDInteger(spacing) || ![EPHUDSpacings() containsObject:spacing])) return NO;
    NSString *mode = options[@"mode"], *position = options[@"position"];
    NSNumber *opacity = options[@"opacity"], *interval = options[@"interval_ms"];
    NSArray *metrics = options[@"metrics"];
    if (![mode isKindOfClass:NSString.class] || ![EPHUDModes() containsObject:mode]) return NO;
    if (![position isKindOfClass:NSString.class] || ![EPHUDPositions() containsObject:position]) return NO;
    if (!EPHUDInteger(opacity) || opacity.integerValue < 40 || opacity.integerValue > 100) return NO;
    if (!EPHUDInteger(interval) || ![EPHUDIntervals() containsObject:interval]) return NO;
    NSArray *allowed = EPHUDMetrics();
    if (![metrics isKindOfClass:NSArray.class] || metrics.count > allowed.count) return NO;
    for (id key in metrics)
        if (![key isKindOfClass:NSString.class] || ![allowed containsObject:key]) return NO;
    return [NSSet setWithArray:metrics].count == metrics.count;
}

enum { EPHUDHistoryCount = 16, EPHUDRankCount = 3 };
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
    CALayer *rankTable;
    BOOL processes;
    CATextLayer *rankHeadings[3];
    CATextLayer *names[EPHUDRankCount], *loads[EPHUDRankCount], *values[EPHUDRankCount];
    CALayer *thermalPanel;
    CATextLayer *temperatures[3];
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
        CGFloat size = [key isEqual:@"power"] || [key isEqual:@"memory"] || [key hasPrefix:@"battery"] ? 10.5 : 11;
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

NS_INLINE void EPHUDRankLayout(EPHUDPanel *p, CGFloat spacing) {
    if (!p->rankTable) {
        p->rankTable = [CALayer layer];
        p->rankTable.contentsScale = p->root.contentsScale;
        [p->root addSublayer:p->rankTable];
        const CGRect columns[] = {CGRectMake(0,0,146,14),CGRectMake(150,0,52,14),CGRectMake(206,0,78,14)};
        for (NSUInteger i=0; i<3; ++i) {
            CATextLayer *heading = EPHUDLabel(p->rankTable,10.5,p->source.foregroundColor);
            p->rankHeadings[i] = heading;
            heading.alignmentMode = i ? kCAAlignmentRight : kCAAlignmentLeft;
            heading.frame = columns[i];
        }
        for (unsigned i=0; i<EPHUDRankCount; ++i) {
            p->names[i] = EPHUDLabel(p->rankTable,11.5,p->title.foregroundColor);
            p->names[i].truncationMode = kCATruncationMiddle;
            p->loads[i] = EPHUDLabel(p->rankTable,11.5,p->fps.foregroundColor);
            p->values[i] = EPHUDLabel(p->rankTable,11,p->title.foregroundColor);
            p->loads[i].alignmentMode = p->values[i].alignmentMode = kCAAlignmentRight;
        }
    }
    p->rankHeadings[0].string = p->processes ? @"进程名称 · PID" : @"前台线程";
    p->rankHeadings[1].string = @"CPU";
    p->rankHeadings[2].string = p->processes ? @"常驻内存" : @"区间周期";
    p->rankTable.hidden = NO;
    p->rankTable.frame = CGRectMake(10,23+spacing,284,16+EPHUDRankCount*(18+spacing));
    for (unsigned i=0; i<EPHUDRankCount; ++i) {
        CGFloat y = 16+spacing+i*(18+spacing);
        p->names[i].frame = CGRectMake(0,y,146,16);
        p->loads[i].frame = CGRectMake(150,y,52,16);
        p->values[i].frame = CGRectMake(206,y,78,16);
    }
}

NS_INLINE void EPHUDThermalLayout(EPHUDPanel *p, CGFloat spacing, BOOL recording) {
    if (!p->thermalPanel) {
        p->thermalPanel = [CALayer layer];
        p->thermalPanel.contentsScale = p->root.contentsScale;
        [p->root addSublayer:p->thermalPanel];
        NSArray *names = @[@"TSENS 0",@"TSENS 1",@"电池"];
        for (NSUInteger i=0; i<names.count; ++i) {
            CATextLayer *name = EPHUDLabel(p->thermalPanel,10.5,p->source.foregroundColor);
            name.string = names[i];
            name.frame = CGRectMake(i*74,0,74,14);
            name.alignmentMode = kCAAlignmentCenter;
            p->temperatures[i] = EPHUDLabel(p->thermalPanel,15,p->title.foregroundColor);
            p->temperatures[i].alignmentMode = kCAAlignmentCenter;
        }
    }
    CGFloat top = recording ? 22+spacing : 5;
    p->root.bounds = CGRectMake(0,0,232,top+40+spacing);
    p->thermalPanel.hidden = NO;
    p->thermalPanel.frame = CGRectMake(5,top,222,35+spacing);
    for (unsigned i=0; i<3; ++i) p->temperatures[i].frame = CGRectMake(i*74,15+spacing,74,20);
    p->title.hidden = !recording;
    p->title.frame = CGRectMake(12,5,110,15);
    p->title.string = @"温度监测";
    p->detail.frame = CGRectMake(128,5,92,15);
    p->detail.alignmentMode = kCAAlignmentRight;
}

NS_INLINE void EPHUDLayout(EPHUDPanel *p, NSDictionary *options, BOOL recording) {
    BOOL compact = [options[@"mode"] isEqual:@"fps"];
    BOOL threads = [options[@"mode"] isEqual:@"threads"];
    BOOL thermal = [options[@"mode"] isEqual:@"thermal"];
    p->processes = [options[@"mode"] isEqual:@"processes"];
    CGFloat spacing = [options[@"line_spacing"] doubleValue];
    NSArray *metrics = compact || thermal || p->processes ? @[] : options[@"metrics"];
    BOOL timing = !threads && [metrics containsObject:@"timing"];
    NSMutableArray<NSString *> *shown = [NSMutableArray array];
    for (NSString *key in EPHUDMetrics()) {
        CATextLayer *label = p->fields[key];
        if (!label) continue;
        BOOL sensor = [key isEqual:@"temperature"] || [key isEqual:@"battery"] || [key isEqual:@"battery_temp"];
        label.hidden = ![metrics containsObject:key] || (threads && !sensor);
        if (!label.hidden) [shown addObject:key];
    }
    NSMutableArray<NSArray *> *extraRows = [NSMutableArray array];
    if ([options[@"mode"] isEqual:@"dashboard"]) {
        for (NSArray *keys in EPHUDExtraRows()) {
            NSMutableArray *row = [NSMutableArray array];
            for (NSString *key in keys) if (!p->fields[key].hidden) [row addObject:key];
            if (row.count) [extraRows addObject:row];
            [shown removeObjectsInArray:keys];
        }
    }
    NSUInteger rows = (shown.count+2)/3;
    BOOL tall = timing || rows > 1 || (compact && recording);
    CGFloat height = tall ? 56+2*spacing : 42+spacing;
    if (rows > 2) height += 19+spacing;
    CGFloat width = compact ? (recording ? 84 : 70) : 304;
    p->root.bounds = CGRectMake(0,0,width,height+extraRows.count*(18+spacing));
    p->root.opacity = [options[@"opacity"] floatValue]/100.f;
    p->divider.hidden = p->title.hidden = p->rate.hidden = compact || thermal;
    p->detail.hidden = !recording && !timing;
    p->divider.frame = CGRectMake(70,8,1/p->root.contentsScale,height-16);
    p->normalBars.hidden = p->slowBars.hidden = !timing;
    p->source.hidden = p->fps.hidden = threads || thermal || p->processes;
    p->rankTable.hidden = !threads && !p->processes;
    p->thermalPanel.hidden = !thermal;
    p->cpuBar.superlayer.hidden = p->fields[@"cpu"].hidden;
    p->gpuBar.superlayer.hidden = p->fields[@"gpu"].hidden;
    if (thermal) {
        EPHUDThermalLayout(p,spacing,recording);
        return;
    }
    if (threads || p->processes) {
        EPHUDRankLayout(p,spacing);
        CGFloat y = CGRectGetMaxY(p->rankTable.frame)+spacing;
        p->root.bounds = CGRectMake(0,0,width,y+(shown.count ? 22 : 5));
        p->divider.hidden = p->rate.hidden = YES;
        p->title.frame = CGRectMake(10,5,recording ? 202 : 284,16);
        p->detail.frame = CGRectMake(216,5,78,16);
        p->detail.alignmentMode = kCAAlignmentRight;
        for (NSUInteger i=0; i<shown.count; ++i) {
            CATextLayer *field = p->fields[shown[i]];
            CGFloat step = 284./shown.count;
            field.frame = CGRectMake(10+i*step,y+2,step,15);
            field.alignmentMode = i == 0 ? kCAAlignmentLeft : i+1 == shown.count ? kCAAlignmentRight : kCAAlignmentCenter;
        }
        return;
    }
    CGFloat offset = (height-42-spacing)/2;
    CGFloat header = shown.count ? 4 : (height-15)/2;
    p->title.frame = CGRectMake(79,header,p->detail.hidden ? 170 : 98,15);
    p->detail.frame = compact ? CGRectMake(4,39+2*spacing,76,14) : CGRectMake(181,header,72,15);
    p->detail.alignmentMode = compact ? kCAAlignmentCenter : kCAAlignmentLeft;
    p->rate.frame = CGRectMake(254,header,41,15);
    CGFloat top = timing ? (height-56-2*spacing)/2 : compact ? 0 : offset;
    CGFloat left = compact ? (width-62)/2 : 4;
    p->source.frame = CGRectMake(left,2+top,62,13);
    p->fps.frame = CGRectMake(left,15+top+spacing,62,24);
    p->normalBars.frame = p->slowBars.frame = CGRectMake(8,39+top+2*spacing,55,12);
    // 内存读数最长，三列时为末列留出 80 pt。
    for (NSUInteger i=0; i<shown.count; ++i) {
        NSUInteger row = i/3, column = i%3;
        NSUInteger count = MIN((NSUInteger)3,shown.count-row*3);
        CGFloat step = count == 3 ? 68 : 108;
        CGFloat x = 79+column*step;
        CGFloat y = shown.count <= 3 ? 20+offset+spacing : 19+spacing+row*(19+spacing);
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
    CGFloat y = height+spacing-1;
    for (NSArray *row in extraRows) {
        CGFloat x = 9;
        const CGFloat frequencyWidths[] = {116,94,76};
        for (NSUInteger i=0; i<row.count; ++i) {
            CGFloat step = row.count == 3 ? frequencyWidths[i] : (width-18)/row.count;
            CATextLayer *label = p->fields[row[i]];
            label.frame = CGRectMake(x,y,step,15);
            label.alignmentMode = i==0 ? kCAAlignmentLeft : i+1==row.count ? kCAAlignmentRight : kCAAlignmentCenter;
            x += step;
        }
        y += 18+spacing;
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

NS_INLINE void EPHUDThreads(EPHUDPanel *p, NSArray<NSDictionary *> *threads) {
    NSDictionary *top[EPHUDRankCount] = {nil};
    double loads[EPHUDRankCount] = {0};
    BOOL measured = NO;
    for (NSDictionary *thread in threads) {
        if (!thread[@"pct"]) continue;
        measured = YES;
        double load = [thread[@"pct"] doubleValue];
        if (load <= loads[EPHUDRankCount-1]) continue;
        unsigned index = EPHUDRankCount-1;
        while (index && load > loads[index-1]) {
            top[index] = top[index-1];
            loads[index] = loads[index-1];
            --index;
        }
        top[index] = thread;
        loads[index] = load;
    }
    for (unsigned i=0; i<EPHUDRankCount; ++i) {
        NSDictionary *thread = top[i];
        NSString *name = thread[@"name"];
        if (!thread) {
            NSString *message = measured ? @"暂无活跃线程" : @"等待线程采样";
            name = i == 0 ? message : @"";
        } else if (!name.length) name = [NSString stringWithFormat:@"TID %@",thread[@"tid"]];
        NSString *cpu = @"";
        if (thread) cpu = loads[i] < .1 ? @"<0.1%" : [NSString stringWithFormat:@"%.1f%%",loads[i]];
        EPHUDSetText(p->names[i],name);
        EPHUDSetText(p->loads[i],cpu);
        NSString *cycles = [thread[@"cycles"] stringValue] ?: @"—";
        EPHUDSetText(p->values[i],thread ? cycles : @"");
    }
}

NS_INLINE BOOL EPHUDNumber(id value) {
    return [value isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)value)!=CFBooleanGetTypeID() &&
           isfinite([value doubleValue]);
}

NS_INLINE NSString *EPHUDTemperature(id value) {
    if (!EPHUDNumber(value)) return @"缺测";
    return [NSString stringWithFormat:@"%.1f °C",[value doubleValue]];
}

NS_INLINE void EPHUDProcesses(EPHUDPanel *p, NSDictionary *ranking) {
    EPHUDSetText(p->title,@"全机进程排行 · 单核 100%");
    NSArray *rows = ranking[@"rows"];
    NSString *message = ranking && ![ranking[@"available"] boolValue] ? @"进程统计缺测" : @"等待进程采样";
    for (NSUInteger i=0; i<EPHUDRankCount; ++i) {
        NSDictionary *row = i < rows.count ? rows[i] : nil;
        NSString *name = i == 0 ? message : @"";
        NSString *cpu = @"", *memory = @"";
        if (row) {
            name = [NSString stringWithFormat:@"%@ · %@",row[@"name"],row[@"pid"]];
            double load = [row[@"pct"] doubleValue];
            cpu = load > 0 && load < .1 ? @"<0.1%" : [NSString stringWithFormat:@"%.1f%%",load];
            NSNumber *resident = row[@"resident"];
            memory = resident ? [NSString stringWithFormat:@"%.1f MiB",resident.doubleValue/1048576.] : @"—";
        }
        EPHUDSetText(p->names[i],name);
        EPHUDSetText(p->loads[i],cpu);
        EPHUDSetText(p->values[i],memory);
    }
}

NS_INLINE void EPHUDSpeed(CATextLayer *field, NSString *name, NSNumber *bytes) {
    if (field.hidden) return;
    if (!EPHUDNumber(bytes) || bytes.doubleValue < 0) {
        EPHUDSetText(field,[name stringByAppendingString:@" —"]);
        return;
    }
    double value = bytes.doubleValue;
    NSString *unit = @"B/s";
    if (value >= 1073741824.) { value /= 1073741824.; unit = @"GiB/s"; }
    else if (value >= 1048576.) { value /= 1048576.; unit = @"MiB/s"; }
    else if (value >= 1024.) { value /= 1024.; unit = @"KiB/s"; }
    NSString *rate = value > 0 && value < .1 ? @"<0.1" : [NSString stringWithFormat:@"%.*f",value > 0 && value < 100 ? 1 : 0,value];
    EPHUDSetText(field,[NSString stringWithFormat:@"%@ %@ %@",name,rate,unit]);
}

NS_INLINE void EPHUDExtraReadings(NSDictionary<NSString *,CATextLayer *> *fields, NSDictionary *sample) {
    if (!fields[@"cpu_mhz"].hidden) {
        NSNumber *highest = nil;
        for (NSDictionary *core in sample[@"cores"]) {
            NSNumber *mhz = core[@"mhz"];
            if (EPHUDNumber(mhz) && mhz.doubleValue > highest.doubleValue) highest = mhz;
        }
        EPHUDSetText(fields[@"cpu_mhz"],EPHUDMetric(@"CPU 最高",highest,@" MHz"));
    }
    if (!fields[@"gpu_mhz"].hidden) {
        NSNumber *mhz = sample[@"gpu_mhz"];
        EPHUDSetText(fields[@"gpu_mhz"],EPHUDMetric(@"GPU",EPHUDNumber(mhz) && mhz.doubleValue > 0 ? mhz : nil,@" MHz"));
    }
    if (!fields[@"battery_voltage_mv"].hidden) {
        NSNumber *mv = sample[@"battery_voltage_mv"];
        NSString *text = EPHUDNumber(mv) && mv.doubleValue > 0 ? [NSString stringWithFormat:@"电压 %.3f V",mv.doubleValue/1000.] : @"电压 —";
        EPHUDSetText(fields[@"battery_voltage_mv"],text);
    }
    EPHUDSpeed(fields[@"net_rx_bps"],@"Wi-Fi 接收",sample[@"net_rx_bps"]);
    EPHUDSpeed(fields[@"net_tx_bps"],@"Wi-Fi 发送",sample[@"net_tx_bps"]);
    EPHUDSpeed(fields[@"app_disk_read_bps"],@"前台磁盘读取",sample[@"app_disk_read_bps"]);
    EPHUDSpeed(fields[@"app_disk_write_bps"],@"前台磁盘写入",sample[@"app_disk_write_bps"]);
}

NS_INLINE void EPHUDRender(EPHUDPanel *p, NSDictionary *sample, EPHUDWindow window,
                           const double *history, BOOL recording, uint64_t elapsed, uint64_t stop, NSDictionary *ranking) {
    if (recording) EPHUDClock(p,[sample[@"t_us"] unsignedLongLongValue],stop,elapsed);
    if (p->processes) {
        EPHUDProcesses(p,ranking);
        return;
    }
    if (p->thermalPanel && !p->thermalPanel.hidden) {
        NSArray *sensors = sample[@"thermal_c"];
        if (![sensors isKindOfClass:NSArray.class]) sensors = nil;
        for (NSUInteger i=0; i<2; ++i) {
            id value = i<sensors.count ? sensors[i] : nil;
            EPHUDSetText(p->temperatures[i],EPHUDTemperature(value));
        }
        EPHUDSetText(p->temperatures[2],EPHUDTemperature(sample[@"battery_temp_c"]));
        return;
    }
    NSDictionary<NSString *,CATextLayer *> *fields = p->fields;
    if (!p->title.hidden) EPHUDSetText(p->title,sample[@"process"] ?: sample[@"bundle"] ?: @"前台不可用");
    if (!fields[@"temperature"].hidden)
        EPHUDSetText(fields[@"temperature"],EPHUDMetric(@"芯片",sample[@"temp_c"],@"°C"));
    if (!fields[@"battery"].hidden)
        EPHUDSetText(fields[@"battery"],EPHUDMetric(@"电量",sample[@"battery_pct"],@"%"));
    if (!fields[@"battery_temp"].hidden)
        EPHUDSetText(fields[@"battery_temp"],EPHUDMetric(@"电池",sample[@"battery_temp_c"],@"°C"));
    if (p->rankTable && !p->rankTable.hidden) {
        EPHUDThreads(p,sample[@"threads"]);
        return;
    }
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
    if (p->title.hidden) return;
    if (!p->normalBars.hidden) EPHUDDrawTiming(p,history);
    if (!recording && !p->detail.hidden) {
        EPHUDSetText(p->detail,EPHUDPeak(window.peak));
        p->detail.foregroundColor = p->rate.foregroundColor;
    }
    NSNumber *hz = sample[@"hz"];
    EPHUDSetText(p->rate,hz ? [NSString stringWithFormat:@"%@ Hz",hz] : @"— Hz");
    if (!fields[@"cpu"].hidden) {
        EPHUDSetText(fields[@"cpu"],EPHUDMetric(@"CPU",sample[@"cpu_pct"],@"%"));
        EPHUDSetLoad(p->cpuBar,sample[@"cpu_pct"]);
    }
    if (!fields[@"gpu"].hidden) {
        EPHUDSetText(fields[@"gpu"],EPHUDMetric(@"GPU",sample[@"gpu_pct"],@"%"));
        EPHUDSetLoad(p->gpuBar,sample[@"gpu_pct"]);
    }
    if (!fields[@"slow"].hidden) {
        NSNumber *slow = window.count && hz.doubleValue > 0 ? @(window.slow) : nil;
        EPHUDSetText(fields[@"slow"],EPHUDMetric(@"慢帧",slow,@""));
        fields[@"slow"].foregroundColor = window.slow ? p->slowBars.fillColor : p->title.foregroundColor;
    }
    if (!fields[@"power"].hidden) EPHUDSetText(fields[@"power"],EPHUDPower(sample));
    if (!fields[@"memory"].hidden) EPHUDSetText(fields[@"memory"],EPHUDMemory(sample));
    EPHUDExtraReadings(fields,sample);
}
