#import "Monitor.h"
#import <QuartzCore/QuartzCore.h>
#import <CoreText/CoreText.h>
#import <dlfcn.h>
#import <notify.h>
#import <objc/runtime.h>

@protocol EPMainDisplay <NSObject>
+ (instancetype)mainDisplay;
- (unsigned int)displayId;
- (CGRect)bounds;
- (NSUInteger)pointScale;
@end

@protocol EPDisplayContext <NSObject>
+ (instancetype)remoteContextWithOptions:(NSDictionary *)options;
@property(nonatomic, strong) CALayer *layer;
@property(nonatomic) float level;
- (BOOL)valid;
- (unsigned int)contextId;
- (unsigned int)displayId;
- (unsigned int)commitId;
- (void)invalidate;
@end

static NSString *contextOption(const char *name) {
    auto key = static_cast<CFStringRef const *>(dlsym(RTLD_DEFAULT,name));
    return key ? (__bridge NSString *)*key : nil;
}

static CATextLayer *textLayer(CALayer *parent, CGRect frame, CGFloat size, CGFloat scale, CGColorRef color) {
    CATextLayer *text = [CATextLayer layer];
    CTFontRef font = CTFontCreateUIFontForLanguage(kCTFontUIFontEmphasizedSystem,size,NULL);
    if (font) {
        text.font = font;
        CFRelease(font);
    }
    text.fontSize = size;
    text.contentsScale = scale;
    text.foregroundColor = color;
    text.frame = frame;
    text.truncationMode = kCATruncationEnd;
    [parent addSublayer:text];
    return text;
}

static NSString *metric(NSDictionary *sample, NSString *key, NSString *suffix) {
    NSNumber *value = sample[key];
    return value ? [NSString stringWithFormat:@"%.0f%@",value.doubleValue,suffix] : @"--";
}

@implementation EPOverlay {
    id<EPMainDisplay> _display;
    id<EPDisplayContext> _context;
    CALayer *_panel;
    CATextLayer *_title, *_frames, *_loads;
    NSString *_error;
    NSInteger _orientation;
    uint64_t _lastUpdate;
    int _lockToken;
    BOOL _observingLock;
}
- (BOOL)active { return _context != nil; }
- (NSDictionary *)status {
    return @{@"active":@(self.active),@"error":_error ?: @"",@"context_id":@(_context.contextId),
             @"display_id":@(_context.displayId),@"commit_id":@(_context.commitId),
             @"orientation":@(_orientation),@"hidden":@(_panel.hidden)};
}
- (void)close {
    if (_observingLock) notify_cancel(_lockToken);
    _observingLock = NO;
    [_context invalidate];
    _context = nil;
    _panel = nil;
    _title = _frames = _loads = nil;
    _display = nil;
    _lastUpdate = 0;
    _orientation = 0;
    _error = nil;
}
- (void)dealloc { [self close]; }
- (void)fail:(NSString *)message {
    [self close];
    _error = message;
}
- (void)open {
    if (self.active) return;
    _error = nil;
    Class<EPMainDisplay> displayClass = NSClassFromString(@"CADisplay");
    Class<EPDisplayContext> contextClass = NSClassFromString(@"CAContext");
    NSString *displayKey = contextOption("kCAContextDisplayId");
    NSString *displayable = contextOption("kCAContextDisplayable");
    NSString *ignoreTouches = contextOption("kCAContextIgnoresHitTest");
    if (!class_getClassMethod(displayClass,@selector(mainDisplay)) ||
        !class_getClassMethod(contextClass,@selector(remoteContextWithOptions:)) ||
        !displayKey || !displayable || !ignoreTouches) {
        [self fail:@"当前系统缺少跨应用显示接口"];
        return;
    }
    _display = [displayClass mainDisplay];
    if (!_display || CGRectIsEmpty(_display.bounds) || !_display.pointScale) {
        [self fail:@"无法读取主屏尺寸或缩放比例"];
        return;
    }
    _context = [contextClass remoteContextWithOptions:@{displayKey:@(_display.displayId),displayable:@YES,ignoreTouches:@YES}];
    if (!_context.valid || !_context.contextId || _context.displayId != _display.displayId) {
        [self fail:@"系统未提供有效的主屏显示上下文"];
        return;
    }
    _observingLock = notify_register_check("com.apple.springboard.lockstate",&_lockToken) == NOTIFY_STATUS_OK;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _context.level = 1001.0f;
    CALayer *root = [CALayer layer];
    root.frame = _display.bounds;
    _panel = [CALayer layer];
    _panel.hidden = YES;
    _panel.bounds = CGRectMake(0,0,226,74);
    _panel.cornerRadius = 12;
    _panel.masksToBounds = YES;
    [root addSublayer:_panel];
    CGColorSpaceRef rgb = CGColorSpaceCreateDeviceRGB();
    const CGFloat base[] = {.035,.055,.09,.90}, white[] = {.96,.97,1,1}, blue[] = {.4,.8,1,1};
    CGColorRef background = CGColorCreate(rgb,base), text = CGColorCreate(rgb,white), accent = CGColorCreate(rgb,blue);
    _panel.backgroundColor = background;
    const CGFloat scale = _display.pointScale;
    _title = textLayer(_panel,CGRectMake(11,6,204,17),12,scale,text);
    _frames = textLayer(_panel,CGRectMake(10,22,206,28),20,scale,accent);
    _loads = textLayer(_panel,CGRectMake(11,51,204,20),13,scale,text);
    CGColorRelease(background);
    CGColorRelease(text);
    CGColorRelease(accent);
    CGColorSpaceRelease(rgb);
    _context.layer = root;
    [CATransaction commit];
    [CATransaction flush];
}
- (void)position:(NSInteger)orientation {
    CGSize screen = _display.bounds.size;
    CGFloat scale = _display.pointScale;
    CGFloat dx = (_panel.bounds.size.width/2 + 12) * scale;
    CGFloat dy = (_panel.bounds.size.height/2 + 72) * scale;
    CGPoint center = CGPointMake(screen.width-dx,dy);
    CGFloat angle = 0;
    switch (orientation) {
        case 2: angle = M_PI; center = CGPointMake(dx,screen.height-dy); break;
        case 3: angle = M_PI_2; center = CGPointMake(screen.width-dy,screen.height-dx); break;
        case 4: angle = -M_PI_2; center = CGPointMake(dy,dx); break;
    }
    _panel.position = center;
    _panel.affineTransform = CGAffineTransformScale(CGAffineTransformMakeRotation(angle),scale,scale);
    _orientation = orientation;
}
- (void)update:(NSDictionary *)sample recordingSince:(uint64_t)start {
    if (!self.active) return;
    if (!_context.valid || _context.displayId != _display.displayId) {
        [self fail:@"主屏显示连接已失效"];
        return;
    }
    uint64_t now = [sample[@"t_us"] unsignedLongLongValue];
    NSInteger orientation = [sample[@"orientation"] integerValue];
    if (!orientation) orientation = _orientation ?: 1;
    uint64_t locked = 0;
    BOOL hidden = _observingLock && notify_get_state(_lockToken,&locked) == NOTIFY_STATUS_OK && locked;
    if (hidden == _panel.hidden && _orientation == orientation && now-_lastUpdate < 450000) return;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _panel.hidden = hidden;
    if (orientation != _orientation) [self position:orientation];
    if (!hidden) {
        NSString *target = sample[@"process"] ?: sample[@"bundle"] ?: @"前台不可用";
        if (start && now >= start) {
            unsigned seconds = unsigned((now-start)/1000000);
            _title.string = [NSString stringWithFormat:@"录制 %02u:%02u   %@",seconds/60,seconds%60,target];
        } else _title.string = target;
        NSString *source = [sample[@"fps_source"] isEqual:@"app"] ? @"应用" : @"屏幕";
        _frames.string = [NSString stringWithFormat:@"%@ FPS   %@  %@",metric(sample,@"fps",@""),source,metric(sample,@"hz",@"Hz")];
        _loads.string = [NSString stringWithFormat:@"CPU %@   GPU %@   %@",metric(sample,@"cpu_pct",@"%"),
                         metric(sample,@"gpu_pct",@"%"),metric(sample,@"temp_c",@"°C")];
    }
    [CATransaction commit];
    [CATransaction flush];
    _lastUpdate = now;
}
@end
