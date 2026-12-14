#import "EP.h"
#import <math.h>

typedef struct {
    NSUInteger first, low, high, last;
} EPChartColumn;

// 每个连续区间单独分组，峰谷按采样顺序绘制。
static void EPChartAppendColumn(UIBezierPath *path, const CGPoint *points, EPChartColumn column, BOOL connected) {
    NSUInteger first = column.first;
    if (connected) [path addLineToPoint:points[first]];
    else [path moveToPoint:points[first]];
    NSUInteger a = MIN(column.low, column.high), b = MAX(column.low, column.high);
    if (a > first && a < column.last) [path addLineToPoint:points[a]];
    if (b > a && b < column.last) [path addLineToPoint:points[b]];
    if (!connected || first != column.last) [path addLineToPoint:points[column.last]];
}

static NSString *EPChartTick(double value) {
    double magnitude = fabs(value);
    if (magnitude >= 1e9) return [NSString stringWithFormat:@"%.3gG",value/1e9];
    if (magnitude >= 1e6) return [NSString stringWithFormat:@"%.3gM",value/1e6];
    if (magnitude >= 1e4) return [NSString stringWithFormat:@"%.3gk",value/1e3];
    return [NSString stringWithFormat:@"%.4g",value];
}

@implementation EPLineChart {
    NSMutableData *_coordinates;
    UIBezierPath *_curve, *_marks;
    CALayer *_guide, *_dot;
    CGRect _plot;
    CGFloat _scale;
    double _firstTime, _lastTime, _minimum, _maximum;
    BOOL _hasValues;
}

- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        self.backgroundColor = UIColor.clearColor;
        self.opaque = NO;
        self.contentMode = UIViewContentModeRedraw;
        _cursor = -1;
        _metric = @"fps";
        _eventKey = @"slow";
        _unit = @"FPS";
        _points = @[];
        _emptyText = @"暂无可用数据";
        _tint = EPTheme.accent;
        _coordinates = [NSMutableData data];
        _guide = [CALayer layer];
        _guide.backgroundColor = [EPTheme.text colorWithAlphaComponent:.72].CGColor;
        _dot = [CALayer layer];
        _dot.bounds = CGRectMake(0,0,9,9);
        _dot.cornerRadius = 4.5;
        _dot.borderWidth = 1.5;
        _dot.borderColor = EPTheme.text.CGColor;
        _guide.hidden = _dot.hidden = YES;
        [self.layer addSublayer:_guide];
        [self.layer addSublayer:_dot];
        UITapGestureRecognizer *tap = [[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(track:)];
        UIPanGestureRecognizer *pan = [[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(track:)];
        pan.maximumNumberOfTouches = 1;
        [self addGestureRecognizer:tap];
        [self addGestureRecognizer:pan];
    }
    return self;
}

- (void)invalidatePlot {
    _curve = nil;
    [self setNeedsDisplay];
}

- (void)setPoints:(NSArray<NSDictionary *> *)points {
    if (_points == points && ![points isKindOfClass:NSMutableArray.class]) return;
    _points = [points copy];
    if (_cursor >= (NSInteger)_points.count) _cursor = -1;
    [self invalidatePlot];
}
- (void)setMetric:(NSString *)metric {
    if ([_metric isEqualToString:metric]) return;
    _metric = [metric copy];
    [self invalidatePlot];
}
- (void)setEventKey:(NSString *)eventKey {
    if ([_eventKey isEqualToString:eventKey]) return;
    _eventKey = [eventKey copy];
    [self invalidatePlot];
}
- (void)setUnit:(NSString *)unit { _unit = [unit copy]; [self setNeedsDisplay]; }
- (void)setEmptyText:(NSString *)text { _emptyText = [text copy]; [self setNeedsDisplay]; }
- (void)setTint:(UIColor *)tint { _tint = tint; [self setNeedsDisplay]; }
- (void)setInspect:(void (^)(NSUInteger))inspect {
    _inspect = [inspect copy];
    [self setNeedsDisplay];
}

- (CGRect)plotRect {
    return CGRectMake(59,24,CGRectGetWidth(self.bounds)-69,CGRectGetHeight(self.bounds)-59);
}

- (void)updateCursor {
    if (!_curve) return;
    BOOL selected = _cursor >= 0 && (NSUInteger)_cursor < _points.count;
    BOOL live = !_inspect && _points.count && !selected;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _guide.hidden = !selected;
    _dot.hidden = YES;
    if (selected || live) {
        const CGPoint *positions = _coordinates.bytes;
        CGPoint point = positions[selected ? (NSUInteger)_cursor : _points.count-1];
        _guide.frame = CGRectMake(point.x-.5,CGRectGetMinY(_plot)-3,1,CGRectGetHeight(_plot)+6);
        if (isfinite(point.y)) {
            _dot.position = point;
            _dot.backgroundColor = _tint.CGColor;
            _dot.hidden = NO;
        }
    }
    [CATransaction commit];
}

- (void)setCursor:(NSInteger)cursor {
    if (_cursor == cursor) return;
    _cursor = cursor;
    [self updateCursor];
}

- (BOOL)gestureRecognizerShouldBegin:(UIGestureRecognizer *)gesture {
    if (!_inspect || !_points.count || CGRectIsEmpty(self.plotRect)) return NO;
    if (![gesture isKindOfClass:UIPanGestureRecognizer.class]) return YES;
    CGPoint velocity = [(UIPanGestureRecognizer *)gesture velocityInView:self];
    return fabs(velocity.x) > fabs(velocity.y);
}

- (void)track:(UIGestureRecognizer *)gesture {
    if (!_inspect || !_points.count || gesture.state == UIGestureRecognizerStateCancelled ||
        gesture.state == UIGestureRecognizerStateFailed) return;
    [self preparePlot];
    if (!_curve) return;
    CGFloat x = [gesture locationInView:self].x;
    const CGPoint *points = _coordinates.bytes;
    NSUInteger lo = 0, hi = _points.count;
    while (lo < hi) {
        NSUInteger mid = lo + (hi-lo)/2;
        if (points[mid].x < x) lo = mid + 1;
        else hi = mid;
    }
    if (lo && (lo == _points.count || x-points[lo-1].x <= points[lo].x-x)) lo--;
    if ((NSInteger)lo == _cursor && gesture.state != UIGestureRecognizerStateBegan &&
        [gesture isKindOfClass:UIPanGestureRecognizer.class]) return;
    self.cursor = (NSInteger)lo;
    _inspect(lo);
}

- (void)preparePlot {
    CGRect plot = self.plotRect;
    CGFloat scale = self.contentScaleFactor;
    if (_curve && CGRectEqualToRect(plot,_plot) && _scale == scale) return;
    if (CGRectIsEmpty(plot)) {
        _curve = nil;
        _dot.hidden = _guide.hidden = YES;
        return;
    }
    _plot = plot;
    _scale = scale;
    _curve = [UIBezierPath bezierPath];
    _curve.lineWidth = 1.8;
    _curve.lineJoinStyle = kCGLineJoinRound;
    _curve.lineCapStyle = kCGLineCapRound;
    _marks = [UIBezierPath bezierPath];
    _marks.lineWidth = 1.5;
    _coordinates.length = _points.count * sizeof(CGPoint);
    CGPoint *positions = _coordinates.mutableBytes;
    _firstTime = EPNumber(_points.firstObject,@"x",0);
    _lastTime = EPNumber(_points.lastObject,@"x",_firstTime);
    double span = _lastTime - _firstTime;
    _minimum = _maximum = 0;
    _hasValues = NO;
    BOOL includeReported = [_eventKey isEqualToString:@"slow"];
    NSInteger lastMark = -1;
    for (NSUInteger i = 0; i < _points.count; i++) {
        NSDictionary *point = _points[i];
        double time = EPNumber(point,@"x",_firstTime);
        double fraction = span > 0 ? (time-_firstTime)/span : .5;
        CGFloat x = CGRectGetMinX(plot) + fraction * CGRectGetWidth(plot);
        double value = EPNumber(point,_metric,NAN);
        positions[i] = CGPointMake(x,value);
        if (isfinite(value)) {
            _minimum = MIN(_minimum,value);
            _maximum = MAX(_maximum,value);
            _hasValues = YES;
        }
        NSInteger column = (NSInteger)floor(x*scale);
        if (lastMark != column && ([point[_eventKey] count] || (includeReported && EPNumber(point,@"reported",0) > 0))) {
            CGFloat markerX = (column+.5)/scale;
            [_marks moveToPoint:CGPointMake(markerX,CGRectGetMaxY(plot)+7)];
            [_marks addLineToPoint:CGPointMake(markerX,CGRectGetMaxY(plot)+13)];
            lastMark = column;
        }
    }
    if ([_metric isEqual:@"fps"]) {
        _maximum = MAX(_maximum,MAX(30,ceil((_maximum-.5)/30)*30));
        if (_maximum < EPNumber(_points.lastObject,@"hz",0)) _maximum = EPNumber(_points.lastObject,@"hz",0);
    } else if ([_unit isEqual:@"%"] && _maximum <= 100) {
        _maximum = 100;
    } else if (_minimum == _maximum) _maximum = 1;
    NSUInteger i = 0;
    while (i < _points.count) {
        if (!isfinite(positions[i].y)) { i++; continue; }
        NSNumber *segment = _points[i][@"segment"];
        BOOL connected = NO;
        do {
            NSInteger pixel = (NSInteger)floor(positions[i].x*scale);
            EPChartColumn column = {i,i,i,i};
            do {
                positions[i].y = CGRectGetMinY(plot) + CGRectGetHeight(plot)*
                    ((_maximum-positions[i].y)/(_maximum-_minimum));
                if (positions[i].y < positions[column.low].y) column.low = i;
                if (positions[i].y > positions[column.high].y) column.high = i;
                column.last = i++;
            } while (i < _points.count && isfinite(positions[i].y) &&
                     (NSInteger)floor(positions[i].x*scale) == pixel && [segment isEqual:_points[i][@"segment"]]);
            EPChartAppendColumn(_curve,positions,column,connected);
            connected = YES;
        } while (i < _points.count && isfinite(positions[i].y) && [segment isEqual:_points[i][@"segment"]]);
    }
}

- (void)drawRect:(CGRect)rect {
    (void)rect;
    [self preparePlot];
    if (!_curve) return;
    [self updateCursor];
    NSDictionary *attrs = @{NSFontAttributeName:[EPTheme mono:12 weight:UIFontWeightMedium],
                            NSForegroundColorAttributeName:EPTheme.subtext};
    CGFloat left = CGRectGetMinX(_plot), right = CGRectGetMaxX(_plot);
    CGFloat bottom = CGRectGetMaxY(_plot);
    [_unit drawAtPoint:CGPointMake(left,0) withAttributes:attrs];
    if (_hasValues) {
        NSUInteger steps = CGRectGetHeight(_plot) >= 110 ? 4 : 2;
        for (NSUInteger i = 0; i <= steps; i++) {
            CGFloat fraction = (CGFloat)i/steps;
            CGFloat y = CGRectGetMinY(_plot) + CGRectGetHeight(_plot)*fraction;
            [EPTheme.divider setFill];
            UIRectFill(CGRectMake(left,round(y),CGRectGetWidth(_plot),1));
            NSString *tick = EPChartTick(_maximum-(_maximum-_minimum)*fraction);
            CGSize size = [tick sizeWithAttributes:attrs];
            [tick drawAtPoint:CGPointMake(left-8-size.width,y-size.height/2) withAttributes:attrs];
        }
        [_tint setStroke];
        [_curve stroke];
    } else {
        CGSize size = [_emptyText sizeWithAttributes:attrs];
        [_emptyText drawAtPoint:CGPointMake(MAX(0,CGRectGetMidX(self.bounds)-size.width/2),
                                            CGRectGetMidY(_plot)-size.height/2) withAttributes:attrs];
    }
    [EPTheme.orange setStroke];
    [_marks stroke];
    if (!_points.count) return;
    NSString *start = _inspect ? EPDuration(_firstTime) : [NSString stringWithFormat:@"%.1f 秒前",_lastTime-_firstTime];
    NSString *end = _inspect ? EPDuration(_lastTime) : @"最新";
    CGFloat endX = right - [end sizeWithAttributes:attrs].width;
    if (left + [start sizeWithAttributes:attrs].width + 10 <= endX && _lastTime > _firstTime)
        [start drawAtPoint:CGPointMake(left,bottom+17) withAttributes:attrs];
    [end drawAtPoint:CGPointMake(endX,bottom+17) withAttributes:attrs];
}
@end

@implementation EPCard
- (instancetype)initWithTitle:(NSString *)title {
    if ((self = [super initWithFrame:CGRectZero])) {
        self.translatesAutoresizingMaskIntoConstraints = NO;
        self.backgroundColor = EPTheme.card;
        self.layer.cornerRadius = 24;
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
        self.layer.cornerRadius = 19;
        self.layer.cornerCurve = kCACornerCurveContinuous;
        _captionLabel = [[UILabel alloc] init];
        _captionLabel.translatesAutoresizingMaskIntoConstraints = NO;
        _captionLabel.text = caption;
        _captionLabel.font = [EPTheme font:13 weight:UIFontWeightMedium];
        _captionLabel.textColor = EPTheme.subtext;
        _valueLabel = [[UILabel alloc] init];
        _valueLabel.translatesAutoresizingMaskIntoConstraints = NO;
        _valueLabel.font = [EPTheme mono:25 weight:UIFontWeightSemibold];
        _valueLabel.textColor = EPTheme.text;
        _valueLabel.text = @"不可用";
        _valueLabel.adjustsFontSizeToFitWidth = YES;
        _valueLabel.minimumScaleFactor = 0.6;
        _detailLabel = [[UILabel alloc] init];
        _detailLabel.translatesAutoresizingMaskIntoConstraints = NO;
        _detailLabel.font = [EPTheme font:12 weight:UIFontWeightRegular];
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
