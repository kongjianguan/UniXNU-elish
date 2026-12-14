#import "EP.h"
#import <math.h>

@implementation EPRingGauge
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        self.backgroundColor = UIColor.clearColor;
        self.opaque = NO;
        _tint = EPTheme.accent;
        self.contentMode = UIViewContentModeRedraw;
    }
    return self;
}
- (void)setValue:(double)value { _value = isfinite(value) ? MAX(0.0, MIN(1.0, value)) : NAN; [self setNeedsDisplay]; }
- (void)setCenterText:(NSString *)text { _centerText = [text copy]; [self setNeedsDisplay]; }
- (void)setCaption:(NSString *)caption { _caption = [caption copy]; [self setNeedsDisplay]; }
- (void)setTint:(UIColor *)tint { _tint = tint; [self setNeedsDisplay]; }
- (void)drawRect:(CGRect)rect {
    CGContextRef ctx = UIGraphicsGetCurrentContext();
    CGFloat side = MIN(CGRectGetWidth(rect), CGRectGetHeight(rect)) * .88;
    CGRect circle = CGRectMake((CGRectGetWidth(rect) - side) / 2, (CGRectGetHeight(rect) - side) / 2, side, side);
    CGFloat lineWidth = MAX(7.0, side * 0.09);
    CGContextSetLineWidth(ctx, lineWidth);
    CGContextSetStrokeColorWithColor(ctx, [EPTheme.cardAlt CGColor]);
    CGContextStrokeEllipseInRect(ctx, circle);
    if (self.value > 0.001) {
        CGContextSetStrokeColorWithColor(ctx, self.tint.CGColor);
        CGContextSetLineCap(ctx, kCGLineCapRound);
        CGFloat start = -M_PI_2;
        CGFloat end = start + (CGFloat)(M_PI * 2.0 * self.value);
        CGContextAddArc(ctx, CGRectGetMidX(circle), CGRectGetMidY(circle), side / 2, start, end, 0);
        CGContextStrokePath(ctx);
    }
    CGFloat centerSize = MAX(14.0, side * 0.20);
    NSDictionary *centerAttrs = @{NSFontAttributeName: [EPTheme mono:centerSize weight:UIFontWeightSemibold],
                                  NSForegroundColorAttributeName: EPTheme.text};
    NSString *center = self.centerText ?: @"";
    CGSize centerSizeValue = [center sizeWithAttributes:centerAttrs];
    CGFloat captionSize = MAX(10.0, side * 0.13);
    NSDictionary *captionAttrs = @{NSFontAttributeName: [EPTheme font:captionSize weight:UIFontWeightMedium],
                                   NSForegroundColorAttributeName: EPTheme.subtext};
    NSString *caption = self.caption ?: @"";
    CGSize captionSizeValue = [caption sizeWithAttributes:captionAttrs];
    CGFloat total = centerSizeValue.height + 2 + captionSizeValue.height;
    CGFloat top = CGRectGetMidY(circle) - total / 2;
    [center drawAtPoint:CGPointMake(CGRectGetMidX(circle) - centerSizeValue.width / 2, top) withAttributes:centerAttrs];
    [caption drawAtPoint:CGPointMake(CGRectGetMidX(circle) - captionSizeValue.width / 2,
                                    top + centerSizeValue.height + 2) withAttributes:captionAttrs];
}
@end

@implementation EPLineChart
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        self.backgroundColor = UIColor.clearColor;
        self.contentMode = UIViewContentModeRedraw;
        _cursor = -1;
        _metric = @"fps";
        _eventKey = @"slow";
        _unit = @"FPS";
        _points = @[];
        _emptyText = @"暂无可用数据";
        _tint = [UIColor colorWithRed:.36 green:.67 blue:1 alpha:1];
        [self addGestureRecognizer:[[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(track:)]];
        [self addGestureRecognizer:[[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(track:)]];
    }
    return self;
}
- (void)setPoints:(NSArray *)points { _points = points; [self setNeedsDisplay]; }
- (void)setCursor:(NSInteger)cursor { _cursor = cursor; [self setNeedsDisplay]; }
- (BOOL)gestureRecognizerShouldBegin:(UIGestureRecognizer *)g {
    if (!_inspect) return NO;
    if (![g isKindOfClass:UIPanGestureRecognizer.class]) return YES;
    CGPoint v = [(UIPanGestureRecognizer *)g velocityInView:self];
    return fabs(v.x) >= fabs(v.y);
}
- (CGFloat)x:(NSDictionary *)p {
    double first = [_points.firstObject[@"x"] doubleValue];
    double span = [_points.lastObject[@"x"] doubleValue]-first;
    return 56+(self.bounds.size.width-65)*(span > 0 ? ([p[@"x"] doubleValue]-first)/span : .5);
}
- (void)track:(UIGestureRecognizer *)g {
    CGFloat x = [g locationInView:self].x;
    NSInteger nearest = -1;
    CGFloat best = CGFLOAT_MAX;
    for (NSUInteger i=0; i<_points.count; i++) {
        CGFloat distance = fabs([self x:_points[i]]-x);
        if (distance < best) { nearest = i; best = distance; }
    }
    if (nearest >= 0 && _inspect) { self.cursor = nearest; _inspect(nearest); }
}
- (void)drawRect:(CGRect)rect {
    (void)rect;
    CGFloat w = self.bounds.size.width, h = self.bounds.size.height-41;
    if (w < 95 || h <= 0) return;
    NSDictionary *attrs = @{NSFontAttributeName:[EPTheme mono:11 weight:UIFontWeightMedium],
                            NSForegroundColorAttributeName:EPTheme.subtext};
    double top = 0, bottom = 0;
    BOOL any = NO;
    for (NSDictionary *p in _points) {
        if (!p[_metric]) continue;
        any = YES;
        top = MAX(top,[p[_metric] doubleValue]);
        bottom = MIN(bottom,[p[_metric] doubleValue]);
    }
    if (top == bottom) top = 1;
    for (int i=0;i<5;i++) {
        CGFloat y = 14+h*i/4.;
        [EPTheme.divider setFill];
        UIRectFill(CGRectMake(56,y,w-65,1));
        NSString *tick = [NSString stringWithFormat:@"%.3g",top-(top-bottom)*i/4];
        [tick drawAtPoint:CGPointMake(49-[tick sizeWithAttributes:attrs].width,y-7) withAttributes:attrs];
    }
    UIBezierPath *line = [UIBezierPath bezierPath];
    NSNumber *prior = nil;
    for (NSDictionary *p in _points) {
        CGFloat x = [self x:p];
        if ([p[_eventKey] count] || ([_eventKey isEqual:@"slow"] && [p[@"reported"] integerValue] > 0)) {
            [[EPTheme.orange colorWithAlphaComponent:.55] setFill];
            UIRectFill(CGRectMake(x-1,14,2,h));
        }
        if (!p[_metric]) { prior = nil; continue; }
        CGPoint pos = CGPointMake(x,14+h*(top-[p[_metric] doubleValue])/(top-bottom));
        if ([prior isEqual:p[@"segment"]]) [line addLineToPoint:pos];
        else {
            [line moveToPoint:pos];
            [_tint setFill];
            [[UIBezierPath bezierPathWithOvalInRect:CGRectMake(x-2,pos.y-2,4,4)] fill];
        }
        prior = p[@"segment"];
    }
    [_tint setStroke];
    line.lineWidth = 2;
    line.lineJoinStyle = kCGLineJoinRound;
    [line stroke];
    if (!any) [_emptyText drawAtPoint:CGPointMake(65,20+h*.4) withAttributes:attrs];
    [_unit drawAtPoint:CGPointMake(56,0) withAttributes:attrs];
    if (!_points.count) return;
    double first = [_points.firstObject[@"x"] doubleValue], last = [_points.lastObject[@"x"] doubleValue];
    BOOL live = !_inspect;
    NSString *end = live ? @"最新" : EPDuration(last);
    [(live ? [NSString stringWithFormat:@"%.1f 秒前",last-first] : EPDuration(first))
        drawAtPoint:CGPointMake(56,h+20) withAttributes:attrs];
    [end drawAtPoint:CGPointMake(w-9-[end sizeWithAttributes:attrs].width,h+20) withAttributes:attrs];
    if (_cursor >= 0 && (NSUInteger)_cursor < _points.count) {
        CGFloat x = [self x:_points[_cursor]];
        [EPTheme.text setFill];
        UIRectFill(CGRectMake(x-.75,10,1.5,h+8));
    }
}
@end

@implementation EPCard
- (instancetype)initWithTitle:(NSString *)title {
    if ((self = [super initWithFrame:CGRectZero])) {
        self.translatesAutoresizingMaskIntoConstraints = NO;
        self.backgroundColor = EPTheme.card;
        self.layer.cornerRadius = 18;
        self.layer.cornerCurve = kCACornerCurveContinuous;
        UIStackView *stack = [[UIStackView alloc] init];
        stack.translatesAutoresizingMaskIntoConstraints = NO;
        stack.axis = UILayoutConstraintAxisVertical;
        stack.spacing = 12;
        [self addSubview:stack];
        [NSLayoutConstraint activateConstraints:@[
            [stack.topAnchor constraintEqualToAnchor:self.topAnchor constant:16],
            [stack.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:16],
            [stack.trailingAnchor constraintEqualToAnchor:self.trailingAnchor constant:-16],
            [stack.bottomAnchor constraintEqualToAnchor:self.bottomAnchor constant:-16],
        ]];
        if (title.length) {
            _titleLabel = [[UILabel alloc] init];
            _titleLabel.text = title;
            _titleLabel.font = [EPTheme font:14 weight:UIFontWeightSemibold];
            _titleLabel.textColor = EPTheme.subtext;
            [stack addArrangedSubview:_titleLabel];
        }
        _contentView = [[UIView alloc] init];
        _contentView.translatesAutoresizingMaskIntoConstraints = NO;
        [stack addArrangedSubview:_contentView];
    }
    return self;
}
@end

@implementation EPStatTile
- (instancetype)initWithCaption:(NSString *)caption {
    if ((self = [super initWithFrame:CGRectZero])) {
        self.translatesAutoresizingMaskIntoConstraints = NO;
        self.backgroundColor = EPTheme.card;
        self.layer.cornerRadius = 15;
        self.layer.cornerCurve = kCACornerCurveContinuous;
        _captionLabel = [[UILabel alloc] init];
        _captionLabel.translatesAutoresizingMaskIntoConstraints = NO;
        _captionLabel.text = caption;
        _captionLabel.font = [EPTheme font:11.5 weight:UIFontWeightMedium];
        _captionLabel.textColor = EPTheme.subtext;
        _valueLabel = [[UILabel alloc] init];
        _valueLabel.translatesAutoresizingMaskIntoConstraints = NO;
        _valueLabel.font = [EPTheme mono:24 weight:UIFontWeightSemibold];
        _valueLabel.textColor = EPTheme.text;
        _valueLabel.text = @"不可用";
        _valueLabel.adjustsFontSizeToFitWidth = YES;
        _valueLabel.minimumScaleFactor = 0.6;
        _detailLabel = [[UILabel alloc] init];
        _detailLabel.translatesAutoresizingMaskIntoConstraints = NO;
        _detailLabel.font = [EPTheme font:11 weight:UIFontWeightRegular];
        _detailLabel.textColor = EPTheme.subtext;
        _detailLabel.adjustsFontSizeToFitWidth = YES;
        [self addSubview:_captionLabel];
        [self addSubview:_valueLabel];
        [self addSubview:_detailLabel];
        [NSLayoutConstraint activateConstraints:@[
            [_captionLabel.topAnchor constraintEqualToAnchor:self.topAnchor constant:11],
            [_captionLabel.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:12],
            [_captionLabel.trailingAnchor constraintEqualToAnchor:self.trailingAnchor constant:-12],
            [_valueLabel.topAnchor constraintEqualToAnchor:_captionLabel.bottomAnchor constant:3],
            [_valueLabel.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:12],
            [_valueLabel.trailingAnchor constraintEqualToAnchor:self.trailingAnchor constant:-12],
            [_detailLabel.topAnchor constraintEqualToAnchor:_valueLabel.bottomAnchor constant:2],
            [_detailLabel.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:12],
            [_detailLabel.trailingAnchor constraintEqualToAnchor:self.trailingAnchor constant:-12],
            [_detailLabel.bottomAnchor constraintEqualToAnchor:self.bottomAnchor constant:-11],
        ]];
    }
    return self;
}
- (void)setValue:(NSString *)value detail:(NSString *)detail tint:(UIColor *)tint {
    if (![self.valueLabel.text isEqual:value]) self.valueLabel.text = value;
    if (![self.valueLabel.textColor isEqual:tint]) self.valueLabel.textColor = tint ?: EPTheme.text;
    if (![self.detailLabel.text isEqual:detail]) self.detailLabel.text = detail ?: @"";
}
@end


@implementation EPCoreGrid {
    NSArray *_cores;
}
- (void)setCores:(NSArray *)cores {
    if (!_cores) {
        self.contentMode = UIViewContentModeRedraw;
        self.backgroundColor = UIColor.clearColor;
    }
    BOOL sizeChanged = _cores.count != cores.count;
    _cores = cores;
    if (sizeChanged) [self invalidateIntrinsicContentSize];
    [self setNeedsDisplay];
}
- (CGSize)intrinsicContentSize {
    return CGSizeMake(UIViewNoIntrinsicMetric, _cores.count ? ((_cores.count+3)/4)*99 : 28);
}
- (void)drawRect:(CGRect)rect {
    (void)rect;
    CGFloat w = self.bounds.size.width/4.;
    NSDictionary *attrs = @{NSFontAttributeName:[EPTheme mono:12 weight:UIFontWeightMedium],NSForegroundColorAttributeName:EPTheme.subtext};
    if (!_cores.count) [@"核心数据不可用" drawAtPoint:CGPointZero withAttributes:attrs];
    for (NSUInteger i=0;i<_cores.count;i++) {
        NSDictionary *c = _cores[i];
        CGFloat x = i%4*w, y = i/4*99;
        NSString *name = c[@"id"] ? [@"CPU " stringByAppendingString:[c[@"id"] stringValue]] : @"编号不可用";
        NSArray *labels = @[name,EPMetric(c,@"pct",0,@"%"),EPMetric(c,@"mhz",0,@" MHz")];
        for (NSUInteger j=0;j<3;j++) {
            NSString *v = labels[j];
            [v drawAtPoint:CGPointMake(x+(w-[v sizeWithAttributes:attrs].width)/2,y+(j==0?0:j==1?53:72)) withAttributes:attrs];
        }
        [EPTheme.cardAlt setFill];
        UIRectFill(CGRectMake(x+w*.4,y+19,w*.2,30));
        if (c[@"pct"]) {
            double fraction = MIN(1,MAX(0,[c[@"pct"] doubleValue]/100));
            [(fraction > .8 ? EPTheme.orange : EPTheme.accent) setFill];
            UIRectFill(CGRectMake(x+w*.4,y+49-30*fraction,w*.2,30*fraction));
        }
    }
}
@end
