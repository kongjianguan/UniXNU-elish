#import "EPStore.h"
#import <TargetConditionals.h>

#define EP_DAEMON "/private/var/ngpu/bin/elish-performanced"
#define EP_DIRECTORY "/private/var/db/elish-performance"

#if TARGET_OS_IOS
extern NSString *const EPBundleIdentifier;
int EPResolveApplication(BOOL create, NSString **path);
BOOL EPApplicationRegistered(NSString *path);

@interface EPForegroundMonitor : NSObject
- (pid_t)identify:(NSMutableDictionary *)sample;
- (NSDictionary *)health;
@end

@interface EPProcessMonitor : NSObject
- (NSDictionary *)snapshot;
- (NSDictionary *)detail:(NSDictionary *)request;
@end

@interface EPOverlay : NSObject
@property (nonatomic, readonly) BOOL enabled;
- (NSDictionary *)status;
- (BOOL)configure:(NSDictionary *)options;
- (void)open;
- (void)update:(NSDictionary *)sample recordingSince:(uint64_t)start;
- (void)close;
@end
#endif

@interface EPCollector : NSObject
- (NSDictionary *)sample;
- (NSDictionary *)health;
@end

@interface EPSessions : NSObject
- (instancetype)initAt:(NSURL *)directory;
- (NSDictionary *)request:(NSDictionary *)request;
- (void)tick;
- (void)shutdown;
@end
