#import "Monitor.h"
#import <QuartzCore/QuartzCore.h>
#import <CoreText/CoreText.h>
#import <dlfcn.h>
#import <notify.h>
#import <objc/runtime.h>

extern "C" struct __SecTask *SecTaskCreateFromSelf(CFAllocatorRef);
extern "C" CFTypeRef SecTaskCopyValueForEntitlement(struct __SecTask *, CFStringRef, CFErrorRef *);

@protocol EPMainDisplay <NSObject>
+ (instancetype)mainDisplay;
- (unsigned int)displayId;
- (NSString *)name;
- (CGRect)bounds;
- (unsigned long long)pointScale;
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

static id displayGrant() {
    auto task = SecTaskCreateFromSelf(NULL);
    if (!task) return @"SecTaskCreateFromSelf=nil";
    CFErrorRef error = NULL;
    id value = CFBridgingRelease(SecTaskCopyValueForEntitlement(task,CFSTR("com.apple.QuartzCore.displayable-context"),&error));
    CFRelease(task);
    if (error) {
        NSError *failure = CFBridgingRelease(error);
        return [NSString stringWithFormat:@"%@ %ld",failure.domain,(long)failure.code];
    }
    return [value isKindOfClass:NSNumber.class] ? value : @"missing";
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

struct ContextState {
    unsigned int mainID, displayID, contextID, commitID;
    uint64_t elapsedMS;
    BOOL valid, attached, hidden;
    float level;
};

static constexpr uint64_t connectionTimeoutMS = 2000;

@implementation EPOverlay {
    id<EPMainDisplay> _display;
    id<EPDisplayContext> _context;
    CALayer *_panel;
    CATextLayer *_title, *_frames, *_loads;
    NSMutableDictionary *_diagnostics;
    ContextState _current;
    CGSize _screen;
    CGFloat _scale;
    unsigned int _targetID, _initialCommit;
    NSInteger _orientation;
    uint64_t _opened, _lastUpdate;
    int _lockToken;
    BOOL _observingLock, _ready;
}
- (BOOL)enabled { return _context != nil; }
- (NSDictionary *)status {
    NSMutableDictionary *state = [@{@"enabled":@(self.enabled),@"active":@(_ready),@"pending":@(self.enabled && !_ready),
        @"stage":@"off",@"error":@"",@"context_id":@(_current.contextID),@"display_id":@(_current.displayID),
        @"commit_id":@(_current.commitID),@"hidden":@(_current.hidden),@"orientation":@(_orientation)} mutableCopy];
    if (_diagnostics) [state addEntriesFromDictionary:_diagnostics];
    if ([_diagnostics[@"created"] boolValue]) {
        state[@"valid"] = @(_current.valid);
        state[@"layer_attached"] = @(_current.attached);
        if (isfinite(_current.level)) state[@"level"] = @(_current.level);
        state[@"main_display_id"] = @(_current.mainID);
        state[@"elapsed_ms"] = @(_current.elapsedMS);
    }
    return state;
}
- (void)readContext {
    _current.valid = _context.valid;
    _current.mainID = _display.displayId;
    _current.displayID = _context.displayId;
    _current.contextID = _context.contextId;
    _current.commitID = _context.commitId;
    _current.level = _context.level;
    _current.hidden = _panel.hidden;
    CALayer *root = _panel.superlayer;
    _current.attached = root && _context.layer == root;
    _current.elapsedMS = (EPUptime()-_opened)/1000;
}
- (void)disconnect {
    if (_observingLock) notify_cancel(_lockToken);
    _observingLock = NO;
    [_context invalidate];
    _context = nil;
    _panel = nil;
    _title = _frames = _loads = nil;
    _display = nil;
    _ready = NO;
    _lastUpdate = 0;
}
- (void)close {
    [self disconnect];
    _current = {};
    _orientation = 0;
    _diagnostics = nil;
}
- (void)dealloc { [self close]; }
- (void)fail:(NSString *)stage message:(NSString *)message {
    _diagnostics[@"stage"] = stage;
    _diagnostics[@"error"] = message;
    [self disconnect];
}
- (void)open {
    if (self.enabled) return;
    [self close];
    _diagnostics = [NSMutableDictionary dictionary];
    _diagnostics[@"displayable_entitlement"] = displayGrant();
    Class<EPMainDisplay> displayClass = NSClassFromString(@"CADisplay");
    Class<EPDisplayContext> contextClass = NSClassFromString(@"CAContext");
    if (!class_getClassMethod(displayClass,@selector(mainDisplay))) {
        [self fail:@"display_api" message:@"QuartzCore 缺少 CADisplay.mainDisplay"];
        return;
    }
    if (!class_getClassMethod(contextClass,@selector(remoteContextWithOptions:))) {
        [self fail:@"context_api" message:@"QuartzCore 缺少 CAContext.remoteContextWithOptions:"];
        return;
    }
    _display = [displayClass mainDisplay];
    if (!_display) {
        [self fail:@"main_display" message:@"CADisplay.mainDisplay 返回空值"];
        return;
    }
    CGRect bounds = _display.bounds;
    _screen = bounds.size;
    _scale = _display.pointScale;
    _targetID = _display.displayId;
    NSString *name = _display.name;
    _diagnostics[@"target_display_id"] = @(_targetID);
    _diagnostics[@"display_name"] = name ?: @"";
    _diagnostics[@"point_scale"] = @(_scale);
    if (CGRectIsEmpty(bounds) || CGRectIsInfinite(bounds) || !isfinite(bounds.origin.x) ||
        !isfinite(bounds.origin.y) || !isfinite(_screen.width) ||
        !isfinite(_screen.height) || !_scale) {
        [self fail:@"geometry" message:[NSString stringWithFormat:@"主屏 %u 尺寸 %g × %g，pointScale=%g",
                                        _targetID,_screen.width,_screen.height,_scale]];
        return;
    }
    _diagnostics[@"bounds"] = @[@(bounds.origin.x),@(bounds.origin.y),@(_screen.width),@(_screen.height)];
    const char *targetKey = _targetID ? "kCAContextDisplayId" : "kCAContextDisplayName";
    NSString *displayKey = contextOption(targetKey);
    NSString *displayable = contextOption("kCAContextDisplayable");
    NSString *ignoreTouches = contextOption("kCAContextIgnoresHitTest");
    if (!displayKey || !displayable || !ignoreTouches) {
        const char *missing = !displayKey ? targetKey : !displayable ? "kCAContextDisplayable" : "kCAContextIgnoresHitTest";
        [self fail:@"option" message:[NSString stringWithFormat:@"QuartzCore 未导出 %s",missing]];
        return;
    }
    if (!_targetID && !name.length) {
        [self fail:@"display_target" message:@"主屏 displayId=0 且 displayName 为空"];
        return;
    }
    id target = _targetID ? (id)@(_targetID) : name;
    NSDictionary *options = @{displayKey:target,displayable:@YES,ignoreTouches:@YES};
    _diagnostics[@"options"] = options;
    _opened = EPUptime();
    _context = [contextClass remoteContextWithOptions:options];
    _diagnostics[@"created"] = @(_context != nil);
    if (!_context) {
        [self fail:@"create" message:[NSString stringWithFormat:@"创建 CAContext 返回空值，%@=%@，显示授权 %@",
                                      displayKey,target,_diagnostics[@"displayable_entitlement"]]];
        return;
    }
    [self readContext];
    _diagnostics[@"initial_display_id"] = @(_current.displayID);
    _initialCommit = _current.commitID;
    _diagnostics[@"initial_commit_id"] = @(_initialCommit);
    if (!_current.valid || !_current.contextID) {
        [self fail:@"context" message:[NSString stringWithFormat:@"CAContext 初始化异常，valid=%d，contextId=%u，displayId=%u",
                                       _current.valid,_current.contextID,_current.displayID]];
        return;
    }
    uint32_t lockResult = notify_register_check("com.apple.springboard.lockstate",&_lockToken);
    _diagnostics[@"lock_register"] = @(lockResult);
    _observingLock = lockResult == NOTIFY_STATUS_OK;
    if (!_observingLock) {
        [self fail:@"lock_register" message:[NSString stringWithFormat:@"无法监听锁屏状态，错误码 %u",lockResult]];
        return;
    }
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _context.level = 1001.0f;
    CALayer *root = [CALayer layer];
    root.frame = bounds;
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
    _title = textLayer(_panel,CGRectMake(11,6,204,17),12,_scale,text);
    _frames = textLayer(_panel,CGRectMake(10,22,206,28),20,_scale,accent);
    _loads = textLayer(_panel,CGRectMake(11,51,204,20),13,_scale,text);
    CGColorRelease(background);
    CGColorRelease(text);
    CGColorRelease(accent);
    CGColorSpaceRelease(rgb);
    _context.layer = root;
    [CATransaction commit];
    [CATransaction flush];
    [self readContext];
    _diagnostics[@"post_flush_display_id"] = @(_current.displayID);
    _diagnostics[@"post_flush_commit_id"] = @(_current.commitID);
    _diagnostics[@"stage"] = @"wait_display";
}
- (void)position:(NSInteger)orientation {
    CGSize screen = _screen;
    CGFloat scale = _scale;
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
- (BOOL)checkBinding {
    [self readContext];
    if (!_current.valid || !_current.attached) {
        [self fail:@"layer" message:[NSString stringWithFormat:@"图层连接失效，contextId=%u，valid=%d，layer=%d",
                                     _current.contextID,_current.valid,_current.attached]];
        return NO;
    }
    // 21H461 的 SetContextDisplayId 消息在远程上下文创建后异步送达。
    if (_current.mainID == _targetID && _current.displayID == _targetID) return YES;
    if (!_ready && _current.mainID == _targetID && !_current.displayID && _current.elapsedMS < connectionTimeoutMS) {
        _diagnostics[@"stage"] = @"wait_display";
        return NO;
    }
    [self fail:@"display_binding" message:[NSString stringWithFormat:
        @"主屏绑定异常，目标 %u，主屏 %u，回读 %u，contextId=%u，commitId=%u，%llu ms，显示授权 %@",
        _targetID,_current.mainID,_current.displayID,_current.contextID,_current.commitID,_current.elapsedMS,
        _diagnostics[@"displayable_entitlement"]]];
    return NO;
}
- (void)update:(NSDictionary *)sample recordingSince:(uint64_t)start {
    if (!self.enabled || ![self checkBinding]) return;
    uint64_t now = [sample[@"t_us"] unsignedLongLongValue];
    NSInteger orientation = [sample[@"orientation"] integerValue];
    if (!orientation) orientation = _orientation ?: 1;
    uint64_t locked = 0;
    uint32_t lockResult = notify_get_state(_lockToken,&locked);
    _diagnostics[@"lock_read"] = @(lockResult);
    if (lockResult != NOTIFY_STATUS_OK) {
        [self fail:@"lock_read" message:[NSString stringWithFormat:@"无法读取锁屏状态，错误码 %u",lockResult]];
        return;
    }
    BOOL hidden = locked != 0;
    if (_ready && hidden == _panel.hidden && _orientation == orientation && now-_lastUpdate < 450000) return;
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
    if (![self checkBinding] || _ready) return;
    if (_current.commitID == _initialCommit) {
        _diagnostics[@"stage"] = @"wait_commit";
        if (_current.elapsedMS >= connectionTimeoutMS) [self fail:@"commit" message:[NSString stringWithFormat:
            @"图层提交超时，contextId=%u，displayId=%u，commitId=%u，%llu ms",
            _current.contextID,_current.displayID,_initialCommit,_current.elapsedMS]];
        return;
    }
    _ready = YES;
    _diagnostics[@"ready_ms"] = @(_current.elapsedMS);
    _diagnostics[@"stage"] = @"submitted";
}
@end
