#import "Monitor.h"
#import <objc/runtime.h>
#import <CommonCrypto/CommonDigest.h>
#include <dlfcn.h>
#include <sys/stat.h>
#include <sys/stdio.h>
#include <unistd.h>

@protocol EPDataStorage
+ (id)containerWithIdentifier:(NSString *)identifier createIfNecessary:(BOOL)create
                      existed:(BOOL *)existed error:(NSError **)error;
- (NSURL *)url;
@end

@protocol EPWorkspace
+ (id)defaultWorkspace;
- (BOOL)registerApplicationDictionary:(NSDictionary *)info;
@end

static NSString *const name = @"ElishPerformance";
static NSString *const source = @"/private/var/ngpu/apps/ElishPerformance.app";

static bool trustedFile(NSString *path, bool folder, mode_t mode) {
    struct stat st = {};
    return lstat(path.fileSystemRepresentation,&st) == 0 && st.st_uid == 0 && (st.st_mode & 07777) == mode &&
        (folder ? S_ISDIR(st.st_mode) : S_ISREG(st.st_mode) && st.st_nlink == 1);
}

static int stageBundle(NSString *stage, NSDictionary<NSString *,NSData *> *payload) {
    if (!trustedFile(stage,true,0700)) return EPERM;
    NSString *signatures = [stage stringByAppendingPathComponent:@"_CodeSignature"];
    if (mkdir(signatures.fileSystemRepresentation,0755) || chmod(signatures.fileSystemRepresentation,0755)) return errno;
    for (NSString *item in payload) {
        NSString *path = [stage stringByAppendingPathComponent:item];
        if (![payload[item] writeToFile:path options:NSDataWritingWithoutOverwriting error:nil]) return EIO;
        mode_t mode = [item isEqual:name] ? 0755 : 0644;
        if (chmod(path.fileSystemRepresentation,mode)) return errno;
        if (!trustedFile(path,false,mode) || ![[NSData dataWithContentsOfFile:path] isEqual:payload[item]]) return EIO;
    }
    return chmod(stage.fileSystemRepresentation,0755) ? errno : 0;
}

static int installBundle(NSString *destination) {
    NSString *base = destination.stringByDeletingLastPathComponent;
    if (!trustedFile(source,true,0755) || !trustedFile([source stringByAppendingPathComponent:@"_CodeSignature"],true,0755)) return EPERM;
    struct stat st = {};
    bool exists = !lstat(destination.fileSystemRepresentation,&st);
    if (!exists && errno != ENOENT) return errno;
    if (exists && !trustedFile(destination,true,0755)) return EPERM;
    NSArray *files = @[name,@"Info.plist",@"_CodeSignature/CodeResources",
                       @"Icon-76@2x~ipad.png",@"Icon-83.5@2x~ipad.png"];
    NSMutableDictionary *payload = [NSMutableDictionary dictionary];
    bool same = exists && trustedFile([destination stringByAppendingPathComponent:@"_CodeSignature"],true,0755);
    for (NSString *item in files) {
        NSString *path = [source stringByAppendingPathComponent:item];
        mode_t mode = [item isEqual:name] ? 0755 : 0644;
        if (!trustedFile(path,false,mode)) return EPERM;
        NSData *data = [NSData dataWithContentsOfFile:path];
        if (!data.length || data.length > 4*1024*1024) return EINVAL;
        payload[item] = data;
        NSString *current = [destination stringByAppendingPathComponent:item];
        if (same) same = trustedFile(current,false,mode) && [[NSData dataWithContentsOfFile:current] isEqual:data];
    }
    NSDictionary *info = [NSPropertyListSerialization propertyListWithData:payload[@"Info.plist"] options:NSPropertyListImmutable
                                                                   format:nil error:nil];
    if (![info isKindOfClass:NSDictionary.class] || ![info[@"CFBundleIdentifier"] isEqual:EPBundleIdentifier] ||
        ![info[@"CFBundleExecutable"] isEqual:name]) return EAUTH;
    uint8_t digest[CC_SHA256_DIGEST_LENGTH];
    static const uint8_t pinned[] = {EP_IMAGE_HASH};
    static_assert(sizeof(pinned) == sizeof(digest));
    NSData *binary = payload[name];
    CC_SHA256(binary.bytes,(CC_LONG)binary.length,digest);
    if (memcmp(pinned,digest,sizeof(digest))) return EAUTH;
    if (same) return 0;
    if (exists) {
        NSString *plist = [destination stringByAppendingPathComponent:@"Info.plist"];
        if (!trustedFile(plist,false,0644) ||
            ![[NSDictionary dictionaryWithContentsOfFile:plist][@"CFBundleIdentifier"] isEqual:EPBundleIdentifier]) return EEXIST;
    }
    char path[PATH_MAX];
    if (snprintf(path,sizeof(path),"%s/.install.XXXXXXXX",base.fileSystemRepresentation) >= (int)sizeof(path)) return ENAMETOOLONG;
    if (!mkdtemp(path)) return errno;
    NSString *stage = [NSString stringWithUTF8String:path];
    int result = stageBundle(stage,payload);
    NSString *current = nil;
    if (!result) result = EPResolveApplication(NO,&current);
    if (!result && ![destination isEqual:current]) result = ESTALE;
    if (!result && renamex_np(path,destination.fileSystemRepresentation,exists ? RENAME_SWAP : RENAME_EXCL))
        result = errno;
    if ((result || exists) && ![NSFileManager.defaultManager removeItemAtPath:stage error:nil]) return EIO;
    return result;
}

extern "C" int ElishRegisterPerformanceApp(void) {
    NSString *destination = nil;
    int status = EPResolveApplication(YES,&destination);
    if (status) return status;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        dlopen("/System/Library/Frameworks/MobileCoreServices.framework/MobileCoreServices",RTLD_LAZY);
    });
    Class<EPWorkspace> workspaceClass = NSClassFromString(@"LSApplicationWorkspace");
    Class<EPDataStorage> storage = NSClassFromString(@"MCMAppDataContainer");
    if (!class_getClassMethod(workspaceClass,@selector(defaultWorkspace)) ||
        !class_getClassMethod(storage,@selector(containerWithIdentifier:createIfNecessary:existed:error:))) return ENOSYS;
    id<EPWorkspace> workspace = [workspaceClass defaultWorkspace];
    if (!workspace) return EAGAIN;
    status = installBundle(destination);
    if (status) return status;
    NSError *error = nil;
    BOOL existed = NO;
    id<EPDataStorage> storageItem = [storage containerWithIdentifier:EPBundleIdentifier createIfNecessary:YES
                                                           existed:&existed error:&error];
    NSString *data = storageItem.url.path;
    if (!data.length) return error ? (int)error.code : EAGAIN;
    static const uint8_t signedGrants[] = {EP_SIGNED_GRANTS};
    NSData *encoded = [NSData dataWithBytes:signedGrants length:sizeof(signedGrants)];
    NSDictionary *grants = [NSPropertyListSerialization propertyListWithData:encoded options:NSPropertyListImmutable
                                                                      format:nil error:&error];
    if (![grants isKindOfClass:NSDictionary.class]) return EINVAL;
    NSDictionary *info = @{
        @"ApplicationType":@"User", @"CFBundleIdentifier":EPBundleIdentifier, @"CodeInfoIdentifier":EPBundleIdentifier,
        @"Entitlements":grants, @"IsContainerized":@YES,
        @"CompatibilityState":@0, @"IsDeletable":@NO, @"Path":destination, @"Container":data,
        @"BundleContainer":destination.stringByDeletingLastPathComponent, @"SequenceNumber":@0, @"IsDemotedPlaceholder":@NO,
        @"LSInstallType":@1, @"_LSBundlePath":destination
    };
    if (![workspace registerApplicationDictionary:info]) return EIO;
    NSString *current = nil;
    status = EPResolveApplication(NO,&current);
    if (status) return status;
    if (![current isEqual:destination] || !EPApplicationRegistered(current)) return ESTALE;
    return trustedFile([current stringByAppendingPathComponent:name],false,0755) ? 0 : EAUTH;
}
