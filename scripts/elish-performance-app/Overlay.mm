#import "Monitor.h"
#import "EPHUDSettings.h"
#import <dlfcn.h>
#import <notify.h>
#import <objc/runtime.h>
#import <string.h>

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

struct ContextState {
    unsigned int mainID, displayID, contextID, commitID;
    uint64_t elapsedMS;
    BOOL valid, attached, hidden;
    float level;
};

static constexpr uint64_t connectionTimeoutMS = 2000;

static NSURL *settingsURL() {
    return [[NSURL fileURLWithPath:@EP_DIRECTORY isDirectory:YES] URLByAppendingPathComponent:@"hud.plist"];
}

@implementation EPOverlay {
    id<EPMainDisplay> _display;
    id<EPDisplayContext> _context;
    EPHUDPanel _panel;
    NSDictionary *_options;
    BOOL _needsLayout;
    dispatch_block_t _rankingWork;
    NSDictionary *_ranking;
    uint64_t _rankingRequested, _rankingGeneration;
    BOOL _rankingChanged;
    NSDictionary *_previous;
    EPHUDWindow _window;
    double _periods[EPHUDHistoryCount];
    uint64_t _boundary, _recordingStart;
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
- (instancetype)init {
    if (!(self = [super init])) return nil;
    NSDictionary *saved = [NSDictionary dictionaryWithContentsOfURL:settingsURL() error:NULL];
    _options = EPHUDValid(saved) ? saved : EPHUDDefaults();
    return self;
}
- (void)resetRanking {
    ++_rankingGeneration;
    if (_rankingWork) dispatch_block_cancel(_rankingWork);
    _rankingWork = nil;
    _ranking = nil;
    _rankingRequested = 0;
    _rankingChanged = NO;
}
- (void)updateRanking:(uint64_t)now {
    if (_ranking && now - [_ranking[@"t_us"] unsignedLongLongValue] > 2500000) {
        _ranking = nil;
        _rankingChanged = YES;
    }
    if (_rankingWork || (_rankingRequested && now-_rankingRequested < 950000)) return;
    _rankingRequested = now;
    uint64_t generation = _rankingGeneration;
    __weak EPOverlay *weak = self;
    _rankingWork = EPHUDRequestRanking(^(NSDictionary *ranking) {
        EPOverlay *owner = weak;
        if (!owner || owner->_rankingGeneration != generation) return;
        owner->_rankingWork = nil;
        owner->_ranking = ranking;
        owner->_rankingChanged = YES;
    });
}
- (BOOL)configure:(NSDictionary *)options {
    if (!EPHUDValid(options)) return NO;
    if ([_options isEqual:options]) return YES;
    NSDictionary *settings = [[NSDictionary alloc] initWithDictionary:options copyItems:YES];
    NSData *data = [NSPropertyListSerialization dataWithPropertyList:settings format:NSPropertyListBinaryFormat_v1_0
                                                            options:0 error:NULL];
    if (![data writeToURL:settingsURL() options:NSDataWritingAtomic error:NULL]) return NO;
    if (![_options[@"mode"] isEqual:settings[@"mode"]]) {
        _previous = nil;
        [self resetRanking];
    }
    _options = settings;
    _needsLayout = YES;
    return YES;
}
- (BOOL)enabled { return _context != nil; }
- (NSDictionary *)status {
    NSMutableDictionary *state = [@{@"enabled":@(self.enabled),@"active":@(_ready),@"pending":@(self.enabled && !_ready),
        @"options":_options,
        @"stage":@"off",@"error":@"",@"context_id":@(_current.contextID),@"display_id":@(_current.displayID),
        @"commit_id":@(_current.commitID),@"hidden":@(_current.hidden),@"orientation":@(_orientation)} mutableCopy];
    if (_diagnostics) [state addEntriesFromDictionary:_diagnostics];
    if (_ranking && _ready && !_current.hidden) state[@"ranking"] = _ranking;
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
    _current.hidden = _panel.root.hidden;
    CALayer *root = _panel.root.superlayer;
    _current.attached = root && _context.layer == root;
    _current.elapsedMS = (EPUptime()-_opened)/1000;
}
- (void)disconnect {
    [self resetRanking];
    if (_observingLock) notify_cancel(_lockToken);
    _observingLock = NO;
    [_context invalidate];
    _context = nil;
    _panel = {};
    _previous = nil;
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
    _diagnostics[@"context_options"] = options;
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
    EPHUDCreate(&_panel,_scale);
    _panel.root.hidden = YES;
    _needsLayout = YES;
    [root addSublayer:_panel.root];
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
    BOOL landscape = orientation == 3 || orientation == 4;
    NSString *position = _options[@"position"];
    BOOL bottom = [position hasPrefix:@"bottom_"];
    CGFloat width = (landscape ? screen.height : screen.width)/_scale;
    CGFloat height = (landscape ? screen.width : screen.height)/_scale;
    CGFloat marginX = MIN(landscape ? 112. : 12.,width/4);
    CGFloat marginY = MIN(bottom ? 40. : landscape ? 24. : 72.,height/4);
    CGSize size = _panel.root.bounds.size;
    CGFloat zoom = EPHUDFit(size,CGSizeMake(width-2*marginX,height-2*marginY),_options);
    CGFloat dx = marginX+size.width*zoom/2;
    CGFloat dy = marginY+size.height*zoom/2;
    if ([position hasSuffix:@"_left"]) dx = width-dx;
    if (bottom) dy = height-dy;
    _diagnostics[@"top_inset_pt"] = @(bottom ? 0 : ceil(marginY+size.height*zoom));
    _diagnostics[@"bottom_inset_pt"] = @(bottom ? ceil(marginY+size.height*zoom) : 0);
    dx *= _scale;
    dy *= _scale;
    CGPoint center = CGPointMake(screen.width-dx,dy);
    CGFloat angle = 0;
    switch (orientation) {
        case 2: angle = M_PI; center = CGPointMake(dx,screen.height-dy); break;
        case 3: angle = M_PI_2; center = CGPointMake(screen.width-dy,screen.height-dx); break;
        case 4: angle = -M_PI_2; center = CGPointMake(dy,dx); break;
    }
    _panel.root.position = center;
    CGFloat scale = _scale*zoom;
    _panel.root.affineTransform = CGAffineTransformScale(CGAffineTransformMakeRotation(angle),scale,scale);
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
- (BOOL)collectFrames:(NSDictionary *)sample recordingSince:(uint64_t)start {
    uint64_t now = [sample[@"t_us"] unsignedLongLongValue];
    BOOL reset = EPSplit(_previous,sample) || start != _recordingStart;
    if (reset) {
        uint64_t span = [sample[@"span_us"] unsignedLongLongValue];
        uint64_t last = [_previous[@"t_us"] unsignedLongLongValue];
        _boundary = MAX(start,MAX(last,now-MIN(now,span)));
        _recordingStart = start;
        _window = {};
        memset(_periods,0,sizeof(_periods));
    }
    _previous = sample;
    if (!EPHUDUsesFrames(_options)) return reset;
    double hz = [sample[@"hz"] doubleValue];
    uint64_t peak = 0;
    for (NSArray *pair in EPFramePairs(sample,sample[@"fps_source"])) {
        if (!EPValidInterval(pair,_boundary,now)) continue;
        uint64_t dt = [pair[1] unsignedLongLongValue];
        ++_window.count;
        _window.duration += dt;
        if (dt*hz/1e6 > 1.5) ++_window.slow;
        peak = MAX(peak,dt);
    }
    _window.peak = MAX(_window.peak,peak);
    memmove(_periods,_periods+1,sizeof(_periods)-sizeof(_periods[0]));
    _periods[EPHUDHistoryCount-1] = peak*hz/1e6;
    return reset;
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
    BOOL recording = start && now >= start;
    uint64_t stop = [sample[@"stop_us"] unsignedLongLongValue];
    uint64_t elapsed = recording ? (now-start)/1000000 : 0;
    BOOL clockOnly = NO;
    if (hidden) {
        _previous = nil;
        if (_ready && _panel.root.hidden) return;
        [self resetRanking];
    } else {
        uint64_t previous = [_previous[@"t_us"] unsignedLongLongValue];
        if (!_previous || start != _recordingStart) _needsLayout = YES;
        BOOL reset = [self collectFrames:sample recordingSince:start];
        BOOL processes = [_options[@"mode"] isEqual:@"processes"];
        if (processes && _ready && !_panel.root.hidden) [self updateRanking:now];
        uint64_t interval = [_options[@"interval_ms"] unsignedLongLongValue]*1000;
        BOOL refresh = processes ? _rankingChanged || (recording && now-_lastUpdate >= 1000000) : now-_lastUpdate+50000 >= interval;
        if (_ready && !_needsLayout && !reset && _orientation == orientation && !refresh) {
            if (!recording || !stop || EPHUDRemaining(previous,stop) == EPHUDRemaining(now,stop)) return;
            clockOnly = YES;
        }
    }
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _panel.root.hidden = hidden;
    if (_needsLayout) EPHUDLayout(&_panel,_options,recording);
    if (_needsLayout || orientation != _orientation) [self position:orientation];
    _needsLayout = NO;
    if (clockOnly) {
        EPHUDClock(&_panel,now,stop,elapsed);
    } else if (!hidden) {
        EPHUDRender(&_panel,sample,_window,_periods,recording,elapsed,stop,_ranking);
        _rankingChanged = NO;
        _window = {};
    }
    [CATransaction commit];
    [CATransaction flush];
    if (!clockOnly) _lastUpdate = now;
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
