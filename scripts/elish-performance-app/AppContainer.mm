#import "Monitor.h"
#import <dlfcn.h>
#import <fcntl.h>
#import <objc/runtime.h>
#import <sys/stat.h>
#import <unistd.h>

NSString *const EPBundleIdentifier = @"local.elish.Performance";
static NSString *const applicationRoot = @"/private/var/containers/Bundle/Application";

@protocol EPBundleContainer <NSObject>
+ (instancetype)containerWithIdentifier:(NSString *)identifier createIfNecessary:(BOOL)create
                                 existed:(BOOL *)existed error:(NSError **)error;
- (NSURL *)url;
- (NSString *)identifier;
- (long long)containerClass;
- (BOOL)isTemporary;
@end

@protocol EPRegisteredApplication <NSObject>
+ (instancetype)applicationProxyForIdentifier:(NSString *)identifier;
- (NSString *)bundleIdentifier;
- (NSURL *)bundleURL;
@end

static BOOL trustedOwner(const struct stat &st) {
    return (st.st_uid == 0 || st.st_uid == 33) && !(st.st_mode & 0022);
}

static int validateContainer(NSString *base) {
    struct stat root = {}, directory = {};
    if (lstat(applicationRoot.fileSystemRepresentation,&root) || lstat(base.fileSystemRepresentation,&directory)) return errno;
    if (!S_ISDIR(root.st_mode) || !trustedOwner(root) || !S_ISDIR(directory.st_mode) ||
        !trustedOwner(directory) || (directory.st_mode & 07777) != 0755) return EPERM;
    NSString *file = [base stringByAppendingPathComponent:@".com.apple.mobile_container_manager.metadata.plist"];
    int fd = open(file.fileSystemRepresentation,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd < 0) return errno;
    struct stat metadata = {};
    NSFileHandle *handle = [[NSFileHandle alloc] initWithFileDescriptor:fd closeOnDealloc:YES];
    if (fstat(fd,&metadata)) return errno;
    if (!S_ISREG(metadata.st_mode) || !trustedOwner(metadata) || metadata.st_nlink != 1 ||
        metadata.st_size <= 0 || metadata.st_size > 1024*1024) return EPERM;
    NSData *data = [handle readDataUpToLength:metadata.st_size error:nil];
    if (data.length != NSUInteger(metadata.st_size)) return EIO;
    NSDictionary *info = [NSPropertyListSerialization propertyListWithData:data options:NSPropertyListImmutable
                                                                    format:nil error:nil];
    if (![info isKindOfClass:NSDictionary.class] || ![info[@"MCMMetadataIdentifier"] isEqual:EPBundleIdentifier] ||
        ![info[@"MCMMetadataContentClass"] isEqual:@1]) return EAUTH;
    return 0;
}

int EPResolveApplication(BOOL create, NSString **path) {
    *path = nil;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        dlopen("/System/Library/PrivateFrameworks/MobileContainerManager.framework/MobileContainerManager",RTLD_LAZY);
        dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices",RTLD_LAZY);
    });
    Class<EPBundleContainer> cls = NSClassFromString(@"MCMAppContainer");
    if (!class_getClassMethod(cls,@selector(containerWithIdentifier:createIfNecessary:existed:error:))) return ENOSYS;
    NSError *error = nil;
    BOOL existed = NO;
    id<EPBundleContainer> item = [cls containerWithIdentifier:EPBundleIdentifier createIfNecessary:create
                                                    existed:&existed error:&error];
    if (!item) return error.code ? int(error.code) : ENOENT;
    if (item.isTemporary || item.containerClass != 1 || ![item.identifier isEqual:EPBundleIdentifier]) return EAUTH;
    NSURL *url = item.url;
    if (!url.isFileURL) return EINVAL;
    NSString *component = url.lastPathComponent;
    NSUUID *uuid = [[NSUUID alloc] initWithUUIDString:component];
    if (!uuid || ![component.uppercaseString isEqual:uuid.UUIDString]) return EINVAL;
    NSString *base = [applicationRoot stringByAppendingPathComponent:component];
    if (![url.path isEqual:base] && ![url.path isEqual:[base substringFromIndex:@"/private".length]]) return EINVAL;
    char resolved[PATH_MAX];
    if (!realpath(url.fileSystemRepresentation,resolved)) return errno;
    if (strcmp(resolved,base.fileSystemRepresentation)) return EAUTH;
    int result = validateContainer(base);
    if (!result) *path = [base stringByAppendingPathComponent:@"ElishPerformance.app"];
    return result;
}

BOOL EPApplicationRegistered(NSString *path) {
    if (!path.length) return NO;
    Class<EPRegisteredApplication> proxy = NSClassFromString(@"LSApplicationProxy");
    if (!class_getClassMethod(proxy,@selector(applicationProxyForIdentifier:))) return NO;
    id<EPRegisteredApplication> app = [proxy applicationProxyForIdentifier:EPBundleIdentifier];
    NSURL *url = app.bundleURL;
    if (![app.bundleIdentifier isEqual:EPBundleIdentifier] || !url.isFileURL) return NO;
    return [url.path.stringByStandardizingPath isEqual:path.stringByStandardizingPath];
}
