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

dispatch_block_t EPRequestRanking(void (^completion)(NSDictionary *ranking));

@interface EPOverlay : NSObject
@property (nonatomic, readonly) BOOL enabled;
@property (nonatomic, readonly) BOOL wantsRanking;
- (NSDictionary *)status;
- (BOOL)configure:(NSDictionary *)options;
- (void)open;
- (void)update:(NSDictionary *)sample recordingSince:(uint64_t)start ranking:(NSDictionary *)ranking;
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
