#import "EPGlass.h"

@implementation EPGlass {
    UIVisualEffectView *_material;
    CAGradientLayer *_reflection, *_edge;
    CAShapeLayer *_rim;
    BOOL _scrolling;
}
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        _material = [[UIVisualEffectView alloc] initWithEffect:nil];
        _material.userInteractionEnabled = NO;
        _material.clipsToBounds = YES;
        [self addSubview:_material];
        _reflection = [CAGradientLayer layer];
        _reflection.startPoint = CGPointMake(.08,0);
        _reflection.endPoint = CGPointMake(.77,1);
        _reflection.colors = @[(id)[UIColor colorWithRed:.55 green:.77 blue:1 alpha:.21].CGColor,
                               (id)[UIColor colorWithWhite:1 alpha:.035].CGColor,
                               (id)[UIColor colorWithRed:.30 green:.51 blue:.97 alpha:.13].CGColor];
        [self.layer addSublayer:_reflection];
        _edge = [CAGradientLayer layer];
        _edge.startPoint = CGPointMake(.07,0);
        _edge.endPoint = CGPointMake(.92,1);
        _edge.colors = @[(id)[UIColor colorWithWhite:1 alpha:.54].CGColor,
                         (id)[UIColor colorWithWhite:1 alpha:.09].CGColor,
                         (id)[UIColor colorWithWhite:1 alpha:.29].CGColor];
        _rim = [CAShapeLayer layer];
        _rim.lineWidth = 1;
        _rim.fillColor = nil;
        _rim.strokeColor = UIColor.whiteColor.CGColor;
        _edge.mask = _rim;
        [self.layer addSublayer:_edge];
        NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
        [center addObserver:self selector:@selector(adapt:) name:UIAccessibilityReduceTransparencyStatusDidChangeNotification object:nil];
        [center addObserver:self selector:@selector(adapt:) name:UIAccessibilityDarkerSystemColorsStatusDidChangeNotification object:nil];
        [self adapt:nil];
    }
    return self;
}
- (void)adapt:(NSNotification *)notification {
    (void)notification;
    BOOL solid = UIAccessibilityIsReduceTransparencyEnabled() || UIAccessibilityDarkerSystemColorsEnabled();
    _edge.hidden = _fixedBackground;
    self.layer.borderWidth = _fixedBackground ? .75 : 0;
    self.layer.borderColor = [UIColor colorWithWhite:1 alpha:solid ? .55 : .21].CGColor;
    _material.hidden = _fixedBackground;
    self.backgroundColor = _fixedBackground ? EPTheme.cardAlt : UIColor.clearColor;
    if (_fixedBackground) {
        _material.effect = nil;
        _reflection.hidden = solid;
        return;
    }
    if (_scrolling) {
        _material.effect = nil;
        _material.backgroundColor = [UIColor colorWithRed:.135 green:.185 blue:.255 alpha:1];
        _reflection.hidden = solid;
        return;
    }
    _material.effect = solid ? nil : [UIBlurEffect effectWithStyle:UIBlurEffectStyleSystemThinMaterialDark];
    _material.backgroundColor = solid ? EPTheme.cardAlt : [EPTheme.cardAlt colorWithAlphaComponent:.27];
    _reflection.hidden = solid;
}
- (void)setFixedBackground:(BOOL)fixed {
    if (_fixedBackground == fixed) return;
    _fixedBackground = fixed;
    [self adapt:nil];
}
- (void)setScrolling:(BOOL)scrolling {
    if (_scrolling == scrolling) return;
    _scrolling = scrolling;
    [self adapt:nil];
}
- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat radius = self.bounds.size.height / 2;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _material.frame = _reflection.frame = _edge.frame = _rim.frame = self.bounds;
    self.layer.cornerRadius = _material.layer.cornerRadius = _reflection.cornerRadius = radius;
    _rim.path = [UIBezierPath bezierPathWithRoundedRect:CGRectInset(self.bounds,.5,.5) cornerRadius:radius-.5].CGPath;
    [CATransaction commit];
}
@end

@implementation EPSectionPicker {
    UIButton *_sections[3];
    UIView *_lens;
}
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        _lens = [UIView new];
        _lens.backgroundColor = [UIColor colorWithRed:.28 green:.52 blue:.83 alpha:.35];
        _lens.layer.borderColor = [UIColor colorWithWhite:1 alpha:.21].CGColor;
        _lens.layer.borderWidth = .75;
        _lens.userInteractionEnabled = NO;
        [self addSubview:_lens];
        NSArray *names = @[@"概览",@"趋势",@"进程"];
        NSArray *images = @[@"square.grid.2x2.fill",@"chart.xyaxis.line",@"list.bullet.rectangle"];
        for (NSInteger i=0;i<3;i++) {
            UIButton *item = [UIButton buttonWithType:UIButtonTypeSystem];
            item.tag = i;
            item.accessibilityLabel = names[i];
            [item setTitle:names[i] forState:UIControlStateNormal];
            item.titleLabel.font = [EPTheme font:15 weight:UIFontWeightSemibold];
            item.accessibilityIdentifier = images[i];
            [item addTarget:self action:@selector(selectSection:) forControlEvents:UIControlEventTouchUpInside];
            [item addTarget:self action:@selector(press:) forControlEvents:UIControlEventTouchDown];
            [item addTarget:self action:@selector(releasePress:) forControlEvents:UIControlEventTouchCancel | UIControlEventTouchUpOutside | UIControlEventTouchUpInside];
            [self addSubview:item];
            _sections[i] = item;
        }
        [self addGestureRecognizer:[[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(drag:)]];
        self.selected = 0;
    }
    return self;
}
- (void)press:(UIButton *)sender {
    if (UIAccessibilityIsReduceMotionEnabled()) return;
    [UIView animateWithDuration:.09 delay:0 options:UIViewAnimationOptionAllowUserInteraction | UIViewAnimationOptionBeginFromCurrentState animations:^{
        sender.transform = CGAffineTransformMakeScale(1.055,1.055);
    } completion:nil];
}
- (void)releasePress:(UIButton *)sender {
    [UIView animateWithDuration:UIAccessibilityIsReduceMotionEnabled() ? 0 : .18 animations:^{ sender.transform = CGAffineTransformIdentity; }];
}
- (void)selectSection:(UIButton *)item { self.changed(item.tag); }
- (void)drag:(UIPanGestureRecognizer *)pan {
    CGPoint point = [pan locationInView:self];
    CGFloat x = MAX(_sections[0].center.x, MIN(_sections[2].center.x,point.x));
    CGFloat step = _sections[1].center.x-_sections[0].center.x;
    if (step <= 0) return;
    if (pan.state == UIGestureRecognizerStateChanged || pan.state == UIGestureRecognizerStateBegan) {
        _lens.center = CGPointMake(x,_sections[0].center.y);
        if (!UIAccessibilityIsReduceMotionEnabled()) {
            CGFloat speed = MIN(1,fabs([pan velocityInView:self].x)/900);
            _lens.transform = CGAffineTransformMakeScale(1+.11*speed,1-.05*speed);
        }
        return;
    }
    _lens.transform = CGAffineTransformIdentity;
    NSInteger next = pan.state == UIGestureRecognizerStateEnded ? lround((x-_sections[0].center.x)/step) : _selected;
    if (next == _selected) self.selected = next;
    else self.changed(next);
}
- (void)setSelected:(NSInteger)selected {
    _selected = selected;
    for (NSInteger i=0;i<3;i++) {
        UIButton *button = _sections[i];
        button.tintColor = i == selected ? UIColor.whiteColor : EPTheme.subtext;
        button.accessibilityTraits = UIAccessibilityTraitButton | (i==selected ? UIAccessibilityTraitSelected : 0);
    }
    if (!self.window || UIAccessibilityIsReduceMotionEnabled()) {
        [self setNeedsLayout];
        return;
    }
    [UIView animateWithDuration:.34 delay:0 usingSpringWithDamping:.82 initialSpringVelocity:.35
                        options:UIViewAnimationOptionBeginFromCurrentState | UIViewAnimationOptionAllowUserInteraction animations:^{
        self->_lens.center = self->_sections[selected].center;
    } completion:nil];
}
- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat width = MAX(0,self.bounds.size.width-8)/3, height = self.bounds.size.height;
    for (NSUInteger i=0;i<3;i++) {
        UIButton *item = _sections[i];
        item.bounds = CGRectMake(0,0,width,height);
        item.center = CGPointMake(4 + (i+.5)*width,height*.5);
        if (width>=94 && !item.currentImage) {
            UIImageSymbolConfiguration *config = [UIImageSymbolConfiguration configurationWithPointSize:14 weight:UIImageSymbolWeightSemibold];
            [item setImage:[UIImage systemImageNamed:item.accessibilityIdentifier withConfiguration:config] forState:UIControlStateNormal];
            [item setTitle:[@"  " stringByAppendingString:item.accessibilityLabel] forState:UIControlStateNormal];
        } else if (width<94 && item.currentImage) {
            [item setImage:nil forState:UIControlStateNormal];
            [item setTitle:item.accessibilityLabel forState:UIControlStateNormal];
        }
    }
    _lens.bounds = CGRectMake(0,0,width,MAX(0,height-8));
    _lens.center = _sections[_selected].center;
    _lens.layer.cornerRadius = _lens.bounds.size.height*.5;
}
@end
