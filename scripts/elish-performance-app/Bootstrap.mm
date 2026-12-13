#import <Foundation/Foundation.h>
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
- (NSArray *)allInstalledApplications;
@end

@protocol EPApplication
- (NSString *)bundleIdentifier;
- (NSURL *)bundleURL;
@end

static NSString *const name = @"ElishPerformance";
static NSString *const bundleID = @"local.elish.Performance";
static NSString *const source = @"/private/var/ngpu/apps/ElishPerformance.app";
static NSString *const base = @"/private/var/containers/Bundle/Application/DA9B0422-7531-4F3D-8D44-81A03E709D63";

static bool trustedFile(NSString *path, bool folder) {
    struct stat st = {};
    return lstat(path.fileSystemRepresentation,&st) == 0 && st.st_uid == 0 && !(st.st_mode & 0022) &&
        (folder ? S_ISDIR(st.st_mode) : S_ISREG(st.st_mode));
}

static int stageBundle(NSString *stage, NSDictionary<NSString *,NSData *> *payload) {
    if (chmod(stage.fileSystemRepresentation,0755)) return errno;
    NSString *signatures = [stage stringByAppendingPathComponent:@"_CodeSignature"];
    if (mkdir(signatures.fileSystemRepresentation,0755) || chmod(signatures.fileSystemRepresentation,0755)) return errno;
    for (NSString *item in payload) {
        NSString *path = [stage stringByAppendingPathComponent:item];
        if (![payload[item] writeToFile:path options:NSDataWritingWithoutOverwriting error:nil]) return EIO;
        if (chmod(path.fileSystemRepresentation,[item isEqual:name] ? 0755 : 0644)) return errno;
        if (!trustedFile(path,false) || ![[NSData dataWithContentsOfFile:path] isEqual:payload[item]]) return EIO;
    }
    return 0;
}

static int installBundle(NSString *destination) {
    if (!trustedFile(source,true)) return ENOENT;
    if (mkdir(base.fileSystemRepresentation,0755) && errno != EEXIST) return errno;
    if (!trustedFile(base,true)) return EPERM;
    if (chmod(base.fileSystemRepresentation,0755)) return errno;
    struct stat st = {};
    bool exists = !lstat(destination.fileSystemRepresentation,&st);
    if (!exists && errno != ENOENT) return errno;
    if (exists && !trustedFile(destination,true)) return EPERM;
    NSArray *files = @[name,@"Info.plist",@"_CodeSignature/CodeResources",
                       @"Icon-76@2x~ipad.png",@"Icon-83.5@2x~ipad.png"];
    NSMutableDictionary *payload = [NSMutableDictionary dictionary];
    bool same = exists;
    for (NSString *item in files) {
        NSString *path = [source stringByAppendingPathComponent:item];
        if (!trustedFile(path,false)) return EPERM;
        NSData *data = [NSData dataWithContentsOfFile:path];
        if (!data.length || data.length > 4*1024*1024) return EINVAL;
        payload[item] = data;
        NSString *current = [destination stringByAppendingPathComponent:item];
        if (same) same = trustedFile(current,false) && [[NSData dataWithContentsOfFile:current] isEqual:data];
    }
    uint8_t digest[CC_SHA256_DIGEST_LENGTH];
    static const uint8_t pinned[] = {EP_IMAGE_HASH};
    static_assert(sizeof(pinned) == sizeof(digest));
    NSData *binary = payload[name];
    CC_SHA256(binary.bytes,(CC_LONG)binary.length,digest);
    if (memcmp(pinned,digest,sizeof(digest))) return EAUTH;
    if (same) return 0;
    if (exists) {
        NSString *plist = [destination stringByAppendingPathComponent:@"Info.plist"];
        if (!trustedFile(plist,false) ||
            ![[NSDictionary dictionaryWithContentsOfFile:plist][@"CFBundleIdentifier"] isEqual:bundleID]) return EEXIST;
    }
    char path[PATH_MAX];
    if (snprintf(path,sizeof(path),"%s/.install.XXXXXXXX",base.fileSystemRepresentation) >= (int)sizeof(path)) return ENAMETOOLONG;
    if (!mkdtemp(path)) return errno;
    NSString *stage = [NSString stringWithUTF8String:path];
    int result = stageBundle(stage,payload);
    if (!result && renamex_np(path,destination.fileSystemRepresentation,exists ? RENAME_SWAP : RENAME_EXCL))
        result = errno;
    if ((result || exists) && ![NSFileManager.defaultManager removeItemAtPath:stage error:nil]) return EIO;
    return result;
}

extern "C" int ElishRegisterPerformanceApp(void) {
    static dispatch_once_t once;
    dispatch_once(&once,^{
        dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices",RTLD_LAZY);
        dlopen("/System/Library/Frameworks/MobileCoreServices.framework/MobileCoreServices",RTLD_LAZY);
        dlopen("/System/Library/PrivateFrameworks/MobileContainerManager.framework/MobileContainerManager",RTLD_LAZY);
    });
    Class<EPWorkspace> workspaceClass = NSClassFromString(@"LSApplicationWorkspace");
    Class<EPDataStorage> storage = NSClassFromString(@"MCMAppDataContainer");
    if (!class_getClassMethod(workspaceClass,@selector(defaultWorkspace)) ||
        !class_getClassMethod(storage,@selector(containerWithIdentifier:createIfNecessary:existed:error:))) return ENOSYS;
    id<EPWorkspace> workspace = [workspaceClass defaultWorkspace];
    if (!workspace) return EAGAIN;
    NSString *destination = [base stringByAppendingPathComponent:@"ElishPerformance.app"];
    int status = installBundle(destination);
    if (status) return status;
    NSError *error = nil;
    BOOL existed = NO;
    id<EPDataStorage> storageItem = [storage containerWithIdentifier:bundleID createIfNecessary:YES
                                                           existed:&existed error:&error];
    NSString *data = storageItem.url.path;
    if (!data.length) return error ? (int)error.code : EAGAIN;
    static const uint8_t signedGrants[] = {EP_SIGNED_GRANTS};
    NSData *encoded = [NSData dataWithBytes:signedGrants length:sizeof(signedGrants)];
    NSDictionary *grants = [NSPropertyListSerialization propertyListWithData:encoded options:NSPropertyListImmutable
                                                                      format:nil error:&error];
    if (![grants isKindOfClass:NSDictionary.class]) return EINVAL;
    NSDictionary *info = @{
        @"ApplicationType":@"User", @"CFBundleIdentifier":bundleID, @"CodeInfoIdentifier":bundleID,
        @"Entitlements":grants, @"IsContainerized":@YES,
        @"CompatibilityState":@0, @"IsDeletable":@NO, @"Path":destination, @"Container":data,
        @"BundleContainer":base, @"SequenceNumber":@0, @"IsDemotedPlaceholder":@NO,
        @"LSInstallType":@1, @"_LSBundlePath":destination
    };
    if (![workspace registerApplicationDictionary:info]) return EIO;
    for (id<EPApplication> app in [workspace allInstalledApplications]) {
        if ([app.bundleIdentifier isEqual:bundleID] &&
            [app.bundleURL.path.stringByStandardizingPath isEqual:destination.stringByStandardizingPath]) return 0;
    }
    return ENOENT;
}
