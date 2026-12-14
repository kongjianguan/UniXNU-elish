#import "Monitor.h"
#import <CoreGraphics/CoreGraphics.h>
#import <dlfcn.h>
#import <objc/runtime.h>
#include <vector>

extern "C" int proc_listallpids(void *,int);
extern "C" int proc_pidpath(int,void *,uint32_t);

@protocol EPLayoutElement <NSObject>
- (BOOL)isUIApplicationElement;
- (BOOL)sb_isStashedPIP;
- (BOOL)hasKeyboardFocus;
- (BOOL)fillsDisplayBounds;
- (NSString *)identifier;
- (NSString *)bundleIdentifier;
- (CGRect)frame;
- (NSInteger)level;
@end

@protocol EPLayout <NSObject>
- (NSArray<id<EPLayoutElement>> *)elements;
- (NSInteger)interfaceOrientation;
- (CGRect)bounds;
@end

@protocol EPLayoutConfiguration <NSObject>
+ (instancetype)configurationForDefaultMainDisplayMonitor;
@end

@protocol EPLayoutMonitor <NSObject>
+ (instancetype)monitorWithConfiguration:(id<EPLayoutConfiguration>)configuration;
- (id<EPLayout>)currentLayout;
- (void)invalidate;
@end

@protocol EPSystemService <NSObject>
+ (instancetype)sharedService;
- (pid_t)pidForApplication:(NSString *)identifier;
@end

@protocol EPApplicationProxy <NSObject>
+ (instancetype)applicationProxyForIdentifier:(NSString *)identifier;
- (NSString *)canonicalExecutablePath;
@end

static NSString *primaryApplication(id<EPLayout> layout) {
    if (!layout) return nil;
    id<EPLayoutElement> best = nil;
    CGFloat bestArea = 0;
    CGRect bounds = layout.bounds;
    for (id<EPLayoutElement> item in layout.elements) {
        if (!item.isUIApplicationElement || !item.bundleIdentifier.length ||
            [item.bundleIdentifier isEqual:@"com.apple.springboard"] ||
            ([item respondsToSelector:@selector(sb_isStashedPIP)] && item.sb_isStashedPIP)) continue;
        CGRect frame = item.fillsDisplayBounds ? bounds : item.frame;
        if (!CGRectIsEmpty(bounds)) frame = CGRectIntersection(bounds,frame);
        if (CGRectIsEmpty(frame) && !item.fillsDisplayBounds && !item.hasKeyboardFocus) continue;
        CGFloat area = CGRectIsEmpty(frame) ? 0 : frame.size.width * frame.size.height;
        if (best && best.hasKeyboardFocus != item.hasKeyboardFocus) {
            if (!item.hasKeyboardFocus) continue;
        } else if (best && (area < bestArea || (area == bestArea && item.level <= best.level))) continue;
        best = item;
        bestArea = area;
    }
    return best.bundleIdentifier;
}

static bool executableMatches(pid_t pid, NSString *executable) {
    char path[4096] = {};
    return pid > 1 && proc_pidpath(pid,path,sizeof(path)) > 0 && !strcmp(path,executable.fileSystemRepresentation);
}

static NSString *applicationPath(NSString *bundle) {
    if ([bundle isEqual:@"com.apple.springboard"])
        return @"/System/Library/CoreServices/SpringBoard.app/SpringBoard";
    Class<EPApplicationProxy> proxy = NSClassFromString(@"LSApplicationProxy");
    if (!class_getClassMethod(proxy,@selector(applicationProxyForIdentifier:))) return nil;
    id<EPApplicationProxy> app = [proxy applicationProxyForIdentifier:bundle];
    if (![app respondsToSelector:@selector(canonicalExecutablePath)]) return nil;
    return app.canonicalExecutablePath.stringByResolvingSymlinksInPath;
}

@implementation EPForegroundMonitor {
    id<EPLayoutMonitor> _monitor;
    id<EPSystemService> _system;
    CFStringRef (*_front)(void);
    NSString *_source, *_pidSource, *_lastBundle, *_executable;
    NSString *_homeIdentifier;
    pid_t _lastPID;
    uint64_t _lastLookup;
    NSUInteger _elements;
    BOOL _hasLayout, _homeVisible, _homeCovered;
}
- (instancetype)init {
    if (!(self = [super init])) return nil;
    static dispatch_once_t once;
    static void *sbs;
    dispatch_once(&once,^{
        sbs = dlopen("/System/Library/PrivateFrameworks/SpringBoardServices.framework/SpringBoardServices",RTLD_LAZY|RTLD_LOCAL);
        dlopen("/System/Library/PrivateFrameworks/FrontBoardServices.framework/FrontBoardServices",RTLD_LAZY|RTLD_LOCAL);
        dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices",RTLD_LAZY|RTLD_LOCAL);
    });
    if (sbs) {
        _front = reinterpret_cast<CFStringRef (*)(void)>(dlsym(sbs,"SBSCopyFrontmostApplicationDisplayIdentifier"));
        auto home = static_cast<NSString *__unsafe_unretained *>(dlsym(sbs,"SBSDisplayLayoutElementHomeScreenIdentifier"));
        if (home) _homeIdentifier = *home;
    }
    Class<EPLayoutConfiguration> configuration = NSClassFromString(@"FBSDisplayLayoutMonitorConfiguration");
    Class<EPLayoutMonitor> monitor = NSClassFromString(@"FBSDisplayLayoutMonitor");
    if (class_getClassMethod(configuration,@selector(configurationForDefaultMainDisplayMonitor)) &&
        class_getClassMethod(monitor,@selector(monitorWithConfiguration:)) &&
        class_getInstanceMethod(monitor,@selector(currentLayout)) && class_getInstanceMethod(monitor,@selector(invalidate))) {
        id<EPLayoutConfiguration> config = [configuration configurationForDefaultMainDisplayMonitor];
        if (config) _monitor = [monitor monitorWithConfiguration:config];
    }
    Class<EPSystemService> system = NSClassFromString(@"FBSSystemService");
    if (class_getClassMethod(system,@selector(sharedService)) && class_getInstanceMethod(system,@selector(pidForApplication:)))
        _system = [system sharedService];
    return self;
}
- (void)dealloc { [_monitor invalidate]; }
- (void)readHomeScreen:(id<EPLayout>)layout {
    _homeVisible = _homeCovered = NO;
    if (!_homeIdentifier.length || CGRectIsEmpty(layout.bounds)) return;
    for (id<EPLayoutElement> item in layout.elements) {
        if ([item respondsToSelector:@selector(identifier)] && [item.identifier isEqual:_homeIdentifier]) {
            _homeVisible |= item.fillsDisplayBounds || CGRectIntersectsRect(item.frame,layout.bounds);
        } else if (item.fillsDisplayBounds || item.hasKeyboardFocus) {
            _homeCovered = YES;
        }
    }
}
- (pid_t)applicationPID:(NSString *)bundle {
    pid_t pid = [bundle isEqual:@"com.apple.springboard"] ? 0 : [_system pidForApplication:bundle];
    if (pid > 1) {
        _pidSource = @"frontboard";
        return pid;
    }
    BOOL same = [_lastBundle isEqual:bundle];
    if (same && _executable.length && executableMatches(_lastPID,_executable)) {
        _pidSource = @"executable";
        return _lastPID;
    }
    uint64_t now = EPUptime();
    if (same && now-_lastLookup < 1000000) return 0;
    _lastLookup = now;
    _lastBundle = [bundle copy];
    _lastPID = 0;
    _executable = applicationPath(bundle);
    if (!_executable.isAbsolutePath) return 0;
    int count = proc_listallpids(nullptr,0);
    if (count <= 0) return 0;
    std::vector<pid_t> pids(count+32);
    int actual = proc_listallpids(pids.data(),int(pids.size()*sizeof(pid_t)));
    if (actual <= 0 || actual >= int(pids.size())) return 0;
    pid_t found = 0;
    for (int i=0; i<actual; ++i) {
        if (!executableMatches(pids[i],_executable)) continue;
        if (found) return 0;
        found = pids[i];
    }
    if (found) _pidSource = @"executable";
    _lastPID = found;
    return found;
}
- (pid_t)identify:(NSMutableDictionary *)sample {
    id<EPLayout> layout = _monitor.currentLayout;
    _hasLayout = layout != nil;
    _elements = layout.elements.count;
    NSInteger orientation = layout.interfaceOrientation;
    if (orientation >= 1 && orientation <= 4) sample[@"orientation"] = @(orientation);
    NSString *bundle = primaryApplication(layout);
    _source = bundle.length ? @"layout" : @"none";
    if (!bundle.length && _front) {
        bundle = CFBridgingRelease(_front());
        if (bundle.length) _source = @"sbs";
    }
    [self readHomeScreen:layout];
    if (!bundle.length && _homeVisible && !_homeCovered) {
        bundle = @"com.apple.springboard";
        _source = @"home_screen";
    }
    sample[@"foreground_source"] = _source;
    _pidSource = @"none";
    if (!bundle.length) return 0;
    sample[@"bundle"] = bundle;
    pid_t pid = [self applicationPID:bundle];
    sample[@"pid_source"] = _pidSource;
    return pid;
}
- (NSDictionary *)health {
    return @{@"monitor":@(_monitor != nil),@"layout":@(_hasLayout),@"layout_elements":@(_elements),
             @"home_identifier":@(_homeIdentifier.length > 0),@"home_visible":@(_homeVisible),@"home_covered":@(_homeCovered),
             @"pid_service":@(_system != nil),@"pid_source":_pidSource ?: @"none",@"foreground_source":_source ?: @"none",
             @"sbs":@([_source isEqual:@"sbs"])};
}
@end
