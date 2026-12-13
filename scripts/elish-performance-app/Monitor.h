#import "EPStore.h"
#import <sys/socket.h>

#define EP_SOCKET "/private/var/run/elish-performance.sock"
#define EP_DAEMON "/private/var/ngpu/bin/elish-performanced"
#define EP_DIRECTORY "/private/var/db/elish-performance"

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
