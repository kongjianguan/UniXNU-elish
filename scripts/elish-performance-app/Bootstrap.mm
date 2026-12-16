#import "Monitor.h"
#import <objc/runtime.h>
#import "PerformanceTrust.h"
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
    NSString *root = @"/private/var/ngpu/hotupdate";
    struct stat parent = {};
    if (lstat("/private/var/ngpu",&parent) || !S_ISDIR(parent.st_mode) || parent.st_uid || (parent.st_mode&0022)) return EPERM;
    if (mkdir(root.fileSystemRepresentation,0700) && errno!=EEXIST) return errno;
    if (!trustedFile(root,true,0700)) return EPERM;
    int fd = open(eptrust::lockPath,O_RDWR|O_CREAT|O_CLOEXEC|O_NOFOLLOW,0600);
    if (fd<0) return errno;
    __attribute__((objc_precise_lifetime)) NSFileHandle *lock = [[NSFileHandle alloc] initWithFileDescriptor:fd closeOnDealloc:YES];
    struct stat guard = {};
    if (fstat(lock.fileDescriptor,&guard) || !S_ISREG(guard.st_mode) || guard.st_uid || guard.st_nlink!=1 ||
        (guard.st_mode&07777)!=0600) return EPERM;
    if (flock(fd,LOCK_EX|LOCK_NB)) return errno;
    NSString *base = destination.stringByDeletingLastPathComponent;
    if (!trustedFile(source,true,0755) || !trustedFile([source stringByAppendingPathComponent:@"_CodeSignature"],true,0755)) return EPERM;
    struct stat st = {};
    bool exists = !lstat(destination.fileSystemRepresentation,&st);
    if (!exists && errno != ENOENT) return errno;
    if (exists && !trustedFile(destination,true,0755)) return EPERM;
    NSData *factory = eptrust::read(@"/private/var/ngpu/apps/ElishPerformance.receipt",0644,eptrust::limit);
    NSDictionary *baseRecord = eptrust::verify(source,factory);
    if (![baseRecord[@"format"] isEqual:@"elish-factory/1"]) return EAUTH;
    if (exists) {
        NSData *current = eptrust::receipt(destination);
        if (!current && errno!=ENOATTR) return EAUTH;
        if (current) {
            NSDictionary *live = eptrust::verify(destination,current);
            if (!live) return EAUTH;
            if ([live[@"format"] isEqual:@"elish-hotupdate/1"] || [current isEqual:factory]) return 0;
        }
    }
    NSArray *files = @[name,@"Info.plist",@"_CodeSignature/CodeResources",
                       @"Icon-76@2x~ipad.png",@"Icon-83.5@2x~ipad.png"];
    NSMutableDictionary *payload = [NSMutableDictionary dictionary];
    for (NSString *item in files) {
        NSString *path = [source stringByAppendingPathComponent:item];
        mode_t mode = [item isEqual:name] ? 0755 : 0644;
        if (!trustedFile(path,false,mode)) return EPERM;
        NSData *data = [NSData dataWithContentsOfFile:path];
        if (!data.length || data.length > 4*1024*1024) return EINVAL;
        payload[item] = data;
    }
    if (exists) {
        NSString *plist = [destination stringByAppendingPathComponent:@"Info.plist"];
        if (!trustedFile(plist,false,0644) ||
            ![[NSDictionary dictionaryWithContentsOfFile:plist][@"CFBundleIdentifier"] isEqual:EPBundleIdentifier]) return EEXIST;
    }
    char path[PATH_MAX];
    if (snprintf(path,sizeof(path),"%s/.install.XXXXXXXX",base.fileSystemRepresentation) >= (int)sizeof(path)) return ENAMETOOLONG;
    if (!mkdtemp(path)) return errno;
    NSString *folder = [NSString stringWithUTF8String:path];
    NSString *stage = [folder stringByAppendingPathComponent:@"ElishPerformance.app"];
    int result = mkdir(stage.fileSystemRepresentation,0700) ? errno : stageBundle(stage,payload);
    if (!result && (!eptrust::attach(stage,factory) || !eptrust::verify(stage,factory))) result = EAUTH;
    NSString *current = nil;
    if (!result) result = EPResolveApplication(NO,&current);
    if (!result && ![destination isEqual:current]) result = ESTALE;
    if (!result && renamex_np(stage.fileSystemRepresentation,destination.fileSystemRepresentation,exists ? RENAME_SWAP : RENAME_EXCL))
        result = errno;
    if (![NSFileManager.defaultManager removeItemAtPath:folder error:nil]) return EIO;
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
    NSDictionary *grants = eptrust::grants();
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
