#import "EPApplicationInstall.h"
#import "EPInstallCatalog.h"
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import <dlfcn.h>
#import <errno.h>

@protocol EPInstallWorkspace <NSObject>
- (BOOL)installApplication:(NSURL *)url withOptions:(NSDictionary *)options error:(NSError **)error;
- (BOOL)openApplicationWithBundleID:(NSString *)bundleID;
@end

@protocol EPInstallWorkspaceClass <NSObject>
+ (id<EPInstallWorkspace>)defaultWorkspace;
@end

@protocol EPInstallApplicationProxy <NSObject>
@property (nonatomic, readonly, nullable) NSString *applicationIdentifier;
@property (nonatomic, readonly, nullable) NSString *bundleIdentifier;
@property (nonatomic, readonly, nullable) NSURL *bundleURL;
@end

@protocol EPInstallApplicationProxyClass <NSObject>
+ (nullable id<EPInstallApplicationProxy>)applicationProxyForIdentifier:(NSString *)identifier;
@end

typedef struct {
    BOOL localFailure;
    BOOL installer13;
    BOOL verificationFailed;
    BOOL hasMISErrorNumber;
    BOOL misSignatureInvalid;
    BOOL missingInstallSPI;
    BOOL fileAccessDenied;
    BOOL outOfSpace;
    BOOL accountRestricted;
    int32_t misErrorNumber;
    NSString * _Nullable legacyErrorString;
    NSString * _Nullable domain;
    NSInteger code;
} EPInstallErrorTraits;

typedef struct __SecTask *EPInstallSecurityTask;

static id _Nullable EPInstallEntitlement(NSString *key) {
    static dispatch_once_t once;
    static void *security;
    dispatch_once(&once,^{
        security = dlopen("/System/Library/Frameworks/Security.framework/Security",RTLD_LAZY);
    });
    if (!security) return nil;
    typedef EPInstallSecurityTask (*CreateFunction)(CFAllocatorRef);
    typedef CFTypeRef (*CopyFunction)(EPInstallSecurityTask,CFStringRef,CFErrorRef *);
    CreateFunction create = (CreateFunction)dlsym(security,"SecTaskCreateFromSelf");
    CopyFunction copy = (CopyFunction)dlsym(security,"SecTaskCopyValueForEntitlement");
    if (!create || !copy) return nil;
    EPInstallSecurityTask task = create(kCFAllocatorDefault);
    if (!task) return nil;
    CFTypeRef value = copy(task,(__bridge CFStringRef)key,NULL);
    CFRelease((CFTypeRef)task);
    return CFBridgingRelease(value);
}

static BOOL EPInstallBooleanEntitlement(NSString *key) {
    id value = EPInstallEntitlement(key);
    return [value isKindOfClass:NSNumber.class] && [value boolValue];
}

static NSString *EPInstallErrorSummary(EPInstallErrorTraits traits) {
    NSMutableArray<NSString *> *codes = [NSMutableArray array];
    if (traits.localFailure) [codes addObject:@"本地安装准备未完成"];
    if (traits.installer13) [codes addObject:@"MIInstallerErrorDomain 13"];
    if (traits.legacyErrorString.length)
        [codes addObject:[NSString stringWithFormat:@"LegacyErrorString=%@",traits.legacyErrorString]];
    if (traits.hasMISErrorNumber) {
        uint32_t raw = (uint32_t)traits.misErrorNumber;
        [codes addObject:[NSString stringWithFormat:@"LibMISErrorNumber=%d (0x%08x)",traits.misErrorNumber,raw]];
    }
    if (!codes.count && traits.domain.length)
        [codes addObject:[NSString stringWithFormat:@"%@ %ld",traits.domain,(long)traits.code]];
    return codes.count ? [codes componentsJoinedByString:@" · "] : @"系统未返回 NSError";
}

static EPInstallErrorTraits EPInstallAnalyzeError(NSError * _Nullable error) {
    EPInstallErrorTraits traits = {};
    NSError *current = error;
    for (NSUInteger depth = 0; current && depth < 8; depth++) {
        if (!traits.domain.length && current.domain.length) traits.domain = current.domain;
        if (!traits.code) traits.code = current.code;
        if ([current.domain isEqualToString:@"local.elish.install"]) traits.localFailure = YES;
        if ([current.domain isEqualToString:@"MIInstallerErrorDomain"] && current.code == 13) traits.installer13 = YES;
        id legacy = current.userInfo[@"LegacyErrorString"];
        if ([legacy isKindOfClass:NSString.class] && [legacy length]) {
            if (!traits.legacyErrorString.length || [legacy isEqualToString:@"ApplicationVerificationFailed"])
                traits.legacyErrorString = legacy;
            if ([legacy isEqualToString:@"ApplicationVerificationFailed"]) traits.verificationFailed = YES;
        }
        id number = current.userInfo[@"LibMISErrorNumber"];
        if ([number isKindOfClass:NSNumber.class]) {
            uint32_t raw = (uint32_t)[(NSNumber *)number longLongValue];
            if (!traits.hasMISErrorNumber || raw == 0xe8008019U) {
                traits.hasMISErrorNumber = YES;
                traits.misErrorNumber = (int32_t)raw;
            }
            if (raw == 0xe8008019U) traits.misSignatureInvalid = YES;
        }
        if ([current.domain isEqualToString:NSCocoaErrorDomain]) {
            if (current.code == NSFileReadNoPermissionError) traits.fileAccessDenied = YES;
            if (current.code == NSFileWriteOutOfSpaceError) traits.outOfSpace = YES;
        }
        if ([current.domain isEqualToString:NSPOSIXErrorDomain]) {
            if (current.code == EACCES || current.code == EPERM) traits.fileAccessDenied = YES;
            if (current.code == ENOSPC) traits.outOfSpace = YES;
        }
        NSString *text = current.localizedDescription;
        if (current.localizedFailureReason.length)
            text = [text stringByAppendingFormat:@"\n%@",current.localizedFailureReason];
        if ([text localizedCaseInsensitiveContainsString:@"0xe8008019"] ||
            [text localizedCaseInsensitiveContainsString:@"-402620391"] ||
            [text localizedCaseInsensitiveContainsString:@"does not have a valid signature"] ||
            [text localizedCaseInsensitiveContainsString:@"invalid signature"])
            traits.misSignatureInvalid = YES;
        if ([text localizedCaseInsensitiveContainsString:@"ApplicationVerificationFailed"])
            traits.verificationFailed = YES;
        BOOL installEntitlement = [text localizedCaseInsensitiveContainsString:@"allowedSPI"] ||
                                  [text localizedCaseInsensitiveContainsString:@"InstallForLaunchServices"];
        if (installEntitlement || ([text localizedCaseInsensitiveContainsString:@"not entitled"] &&
                                   [text localizedCaseInsensitiveContainsString:@"install"]))
            traits.missingInstallSPI = YES;
        if ([text localizedCaseInsensitiveContainsString:@"sandbox"] ||
            [text localizedCaseInsensitiveContainsString:@"Operation not permitted"] ||
            [text localizedCaseInsensitiveContainsString:@"Permission denied"])
            traits.fileAccessDenied = YES;
        if ([text localizedCaseInsensitiveContainsString:@"No space left on device"] ||
            [text localizedCaseInsensitiveContainsString:@"insufficient storage"])
            traits.outOfSpace = YES;
        if ([text localizedCaseInsensitiveContainsString:@"FairPlay"] ||
            [text localizedCaseInsensitiveContainsString:@"Apple ID"] ||
            [text localizedCaseInsensitiveContainsString:@"App Store account"] ||
            [text localizedCaseInsensitiveContainsString:@"DRM"])
            traits.accountRestricted = YES;
        id underlying = current.userInfo[NSUnderlyingErrorKey];
        current = [underlying isKindOfClass:NSError.class] ? underlying : nil;
    }
    if (traits.verificationFailed) traits.missingInstallSPI = NO;
    return traits;
}

static Class EPInstallLoadWorkspaceClass(void) {
    static Class workspaceClass;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices",RTLD_LAZY);
        dlopen("/System/Library/Frameworks/MobileCoreServices.framework/MobileCoreServices",RTLD_LAZY);
        workspaceClass = NSClassFromString(@"LSApplicationWorkspace");
    });
    return workspaceClass;
}

static NSString * _Nullable EPInstallIdentifierFromObject(id item) {
    if ([item isKindOfClass:NSString.class]) return item;
    if ([item respondsToSelector:@selector(applicationIdentifier)]) {
        NSString *identifier = [(id<EPInstallApplicationProxy>)item applicationIdentifier];
        if (identifier.length) return identifier;
    }
    if ([item respondsToSelector:@selector(bundleIdentifier)]) {
        NSString *identifier = [(id<EPInstallApplicationProxy>)item bundleIdentifier];
        if (identifier.length) return identifier;
    }
    return nil;
}

@implementation EPApplicationInstallResult
- (instancetype)initWithSuccessful:(BOOL)successful
                         installed:(BOOL)installed
                          launched:(BOOL)launched
                             title:(NSString *)title
                            reason:(NSString *)reason
                            detail:(NSString *)detail
                       codeSummary:(NSString *)codeSummary
                 bundleIdentifier:(NSString *)bundleIdentifier
                     installedPath:(NSString *)installedPath {
    if ((self = [super init])) {
        _successful = successful;
        _installed = installed;
        _launched = launched;
        _title = [title copy] ?: @"";
        _reason = [reason copy] ?: @"";
        _detail = [detail copy] ?: @"";
        _codeSummary = [codeSummary copy] ?: @"";
        _bundleIdentifier = [bundleIdentifier copy] ?: @"";
        _installedPath = [installedPath copy] ?: @"";
    }
    return self;
}
@end

static NSError *EPInstallLocalError(NSInteger code, NSString *description, NSError * _Nullable underlying) {
    NSMutableDictionary *userInfo = [NSMutableDictionary dictionary];
    userInfo[NSLocalizedDescriptionKey] = description;
    if (underlying) userInfo[NSUnderlyingErrorKey] = underlying;
    return [NSError errorWithDomain:@"local.elish.install" code:code userInfo:userInfo];
}

static void EPInstallComplete(NSURL *url, BOOL scoped, void (^completion)(EPApplicationInstallResult *),
                              EPApplicationInstallResult *result) {
    if (scoped) [url stopAccessingSecurityScopedResource];
    if (completion) completion(result);
}

@implementation EPApplicationInstaller {
    dispatch_queue_t _queue;
}
+ (instancetype)sharedInstaller {
    static EPApplicationInstaller *installer;
    static dispatch_once_t once;
    dispatch_once(&once,^{ installer = [EPApplicationInstaller new]; });
    return installer;
}
- (instancetype)init {
    if ((self = [super init])) _queue = dispatch_queue_create("local.elish.installation",DISPATCH_QUEUE_SERIAL);
    return self;
}
+ (BOOL)processHasInstallEntitlement {
    id value = EPInstallEntitlement(@"com.apple.private.mobileinstall.allowedSPI");
    if (![value isKindOfClass:NSArray.class]) return NO;
    return [value containsObject:@"InstallForLaunchServices"] || [value containsObject:@"InstallForInstallCoordination"] ||
           [value containsObject:@"Install"];
}
+ (BOOL)processHasLaunchEntitlement {
    return EPInstallBooleanEntitlement(@"com.apple.springboard.launchapplications") ||
           EPInstallBooleanEntitlement(@"com.apple.frontboard.launchapplications") ||
           EPInstallBooleanEntitlement(@"com.apple.private.coreservices.canopenactivity");
}
+ (NSDictionary<NSString *, NSString *> *)installedApplicationInfoForBundleIdentifier:(NSString *)identifier {
    EPInstallLoadWorkspaceClass();
    Class proxyClass = NSClassFromString(@"LSApplicationProxy");
    if (!identifier.length || ![proxyClass respondsToSelector:@selector(applicationProxyForIdentifier:)]) return nil;
    id<EPInstallApplicationProxyClass> accessor = (id<EPInstallApplicationProxyClass>)proxyClass;
    id<EPInstallApplicationProxy> proxy = [accessor applicationProxyForIdentifier:identifier];
    if (!proxy) return nil;
    NSURL *url = [proxy respondsToSelector:@selector(bundleURL)] ? proxy.bundleURL : nil;
    if (!url.path.length) return nil;
    NSDictionary *plist = [NSDictionary dictionaryWithContentsOfURL:[url URLByAppendingPathComponent:@"Info.plist"]];
    if (![plist[@"CFBundleIdentifier"] isEqual:identifier]) return nil;
    NSMutableDictionary<NSString *, NSString *> *info = [NSMutableDictionary dictionary];
    NSString *resolved = EPInstallIdentifierFromObject(proxy);
    if (resolved.length && ![resolved isEqual:identifier]) return nil;
    info[@"bundleIdentifier"] = plist[@"CFBundleIdentifier"];
    info[@"bundlePath"] = url.path;
    if ([plist[@"CFBundleShortVersionString"] isKindOfClass:NSString.class])
        info[@"shortVersion"] = plist[@"CFBundleShortVersionString"];
    if ([plist[@"CFBundleVersion"] isKindOfClass:NSString.class]) info[@"bundleVersion"] = plist[@"CFBundleVersion"];
    return info;
}
+ (NSString *)errorDetailForError:(NSError *)error {
    if (!error) return @"";
    NSMutableArray<NSString *> *lines = [NSMutableArray array];
    NSError *current = error;
    for (NSUInteger depth = 0; current && depth < 8; depth++) {
        if (depth) [lines addObject:@"UnderlyingError:"];
        [lines addObject:current.description ?: @""];
        NSArray<NSString *> *keys = [current.userInfo.allKeys sortedArrayUsingSelector:@selector(compare:)];
        for (NSString *key in keys) {
            if ([key isEqualToString:NSUnderlyingErrorKey]) continue;
            id value = current.userInfo[key];
            NSString *text = nil;
            if ([value isKindOfClass:NSString.class]) text = value;
            else if ([value isKindOfClass:NSNumber.class]) text = [value stringValue];
            else if ([value isKindOfClass:NSArray.class] || [value isKindOfClass:NSDictionary.class]) {
                NSData *data = [NSJSONSerialization isValidJSONObject:value]
                    ? [NSJSONSerialization dataWithJSONObject:value options:0 error:nil] : nil;
                text = data ? [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] : [value description];
            } else if (value) text = [value description];
            if (![text isKindOfClass:NSString.class]) continue;
            [lines addObject:[NSString stringWithFormat:@"%@=%@",key,text]];
        }
        id underlying = current.userInfo[NSUnderlyingErrorKey];
        current = [underlying isKindOfClass:NSError.class] ? underlying : nil;
    }
    NSString *detail = [lines componentsJoinedByString:@"\n"];
    return detail.length > 6000 ? [[detail substringToIndex:6000] stringByAppendingString:@"\n…"] : detail;
}
+ (NSString *)localizedReasonForError:(NSError *)error fileName:(NSString *)fileName {
    (void)fileName;
    EPInstallErrorTraits traits = EPInstallAnalyzeError(error);
    if (!error)
        return @"系统安装接口没有返回成功标记或错误对象。请重新提交安装请求，并检查 installd 的系统记录。";
    if (traits.localFailure && error.localizedDescription.length) return error.localizedDescription;
    if (traits.missingInstallSPI)
        return @"当前应用缺少 com.apple.private.mobileinstall.allowedSPI 安装授权，系统拒绝直接发起安装。请通过具备该授权的系统宿主服务提交安装。";
    if (traits.misSignatureInvalid)
        return @"iPadOS 无法验证这个安装包的代码签名。请选择签名有效的安装包，或从 App Store 获取应用。";
    if (traits.fileAccessDenied)
        return @"系统无法读取所选 IPA，可能是文件选择器的沙盒读取权限失效或文件位置已变化。请重新选择本地 IPA 后再试。";
    if (traits.outOfSpace)
        return @"设备可用空间不足，iPadOS 无法解压或写入应用容器。请释放空间后重新提交安装。";
    if (traits.accountRestricted)
        return @"请使用有权下载这款应用的账号在 App Store 获取应用。";
    if (traits.installer13 || traits.verificationFailed)
        return @"iPadOS 未通过应用验证。请根据系统错误码检查代码签名、描述文件、系统版本与设备授权。";
    return @"系统安装服务没有完成本次安装。下方保留了原始错误码与系统返回信息，可据此确认签名、授权、文件或系统服务问题。";
}
+ (EPApplicationInstallResult *)failureResultForError:(NSError *)error fileName:(NSString *)fileName {
    EPInstallErrorTraits traits = EPInstallAnalyzeError(error);
    NSString *title = @"系统安装服务拒绝安装";
    if (!error) title = @"系统安装服务未返回结果";
    else if (traits.localFailure) title = error.code == EACCES ? @"无法读取安装包" :
                                         error.code == EINVAL ? @"安装包信息无效" : @"安装未确认";
    else if (traits.missingInstallSPI) title = @"当前应用缺少系统安装授权";
    else if (traits.misSignatureInvalid) title = @"IPA 代码签名无效";
    else if (traits.fileAccessDenied) title = @"无法读取所选 IPA";
    else if (traits.outOfSpace) title = @"设备空间不足，系统未安装";
    else if (traits.accountRestricted) title = @"系统拒绝账号或内容授权";
    else if (traits.installer13 || traits.verificationFailed) title = @"系统未通过应用验证";
    NSString *reason = [self localizedReasonForError:error fileName:fileName];
    NSMutableArray<NSString *> *detailLines = [NSMutableArray array];
    if (fileName.length) [detailLines addObject:[NSString stringWithFormat:@"File=%@",fileName]];
    NSString *rawDetail = [self errorDetailForError:error];
    if (rawDetail.length) [detailLines addObject:rawDetail];
    NSString *detail = [detailLines componentsJoinedByString:@"\n"];
    NSString *codes = EPInstallErrorSummary(traits);
    return [[EPApplicationInstallResult alloc] initWithSuccessful:NO installed:NO launched:NO title:title reason:reason
                                                          detail:detail codeSummary:codes bundleIdentifier:nil installedPath:nil];
}
+ (EPApplicationInstallResult *)successResultWithBundleIdentifier:(NSString *)bundleIdentifier
                                                   installedPath:(NSString *)installedPath
                                                        launched:(BOOL)launched
                                                     launchError:(NSError *)launchError {
    NSMutableArray<NSString *> *detail = [NSMutableArray array];
    if (bundleIdentifier.length) [detail addObject:[NSString stringWithFormat:@"BundleIdentifier=%@",bundleIdentifier]];
    if (installedPath.length) [detail addObject:[NSString stringWithFormat:@"BundlePath=%@",installedPath]];
    if (launchError) [detail addObject:[self errorDetailForError:launchError]];
    NSString *title = @"安装完成";
    NSString *reason = @"系统已返回安装成功，可以启动应用。";
    NSString *codes = bundleIdentifier.length ? [NSString stringWithFormat:@"已安装 %@",bundleIdentifier] : @"系统返回 installed=1";
    if (launchError) {
        title = @"安装完成，自动启动失败";
        reason = [self processHasLaunchEntitlement]
            ? @"应用已由系统完成安装，但系统启动服务没有接受启动请求。请从主屏幕打开应用，或根据下方错误码检查启动状态。"
            : @"应用已由系统完成安装，但当前应用缺少启动其他应用的系统授权，系统没有接受启动请求。请从主屏幕打开应用。";
        codes = EPInstallErrorSummary(EPInstallAnalyzeError(launchError));
    } else if (launched) {
        title = @"安装完成并启动";
        reason = @"系统已完成校验和安装，并接受启动请求。";
    } else if (!bundleIdentifier.length) {
        reason = @"系统已返回安装成功，但没有收到应用标识。可返回主屏幕打开刚安装的应用。";
    }
    return [[EPApplicationInstallResult alloc] initWithSuccessful:YES installed:YES launched:launched title:title reason:reason
                                                          detail:[detail componentsJoinedByString:@"\n"] codeSummary:codes
                                                bundleIdentifier:bundleIdentifier installedPath:installedPath];
}
- (void)installPackageAtURL:(NSURL *)url
                    options:(NSDictionary<NSString *, id> *)options
                   progress:(void (^)(NSString *, double))progress
                 completion:(void (^)(EPApplicationInstallResult *))completion {
    NSMutableDictionary *installOptions = [options mutableCopy] ?: [NSMutableDictionary dictionary];
    if (!installOptions[@"PackageType"]) installOptions[@"PackageType"] = @"Developer";
    dispatch_async(_queue,^{
        @autoreleasepool {
            void (^report)(NSString *, double) = ^(NSString *phase, double fraction) {
                if (progress) progress(phase, fraction);
            };
            report(@"正在检查 IPA 文件",.05);
            if (!url.isFileURL || ![url.pathExtension.lowercaseString isEqualToString:@"ipa"]) {
                NSError *failure = EPInstallLocalError(EINVAL,@"请选择本机“文件”中的 .ipa 安装包",nil);
                EPInstallComplete(url,NO,completion,[EPApplicationInstaller failureResultForError:failure
                                                                                   fileName:url.lastPathComponent]);
                return;
            }
            BOOL scoped = [url startAccessingSecurityScopedResource];
            NSError *attributeError = nil;
            NSNumber *regular = nil, *size = nil;
            BOOL read = [url getResourceValue:&regular forKey:NSURLIsRegularFileKey error:&attributeError] &&
                        [url getResourceValue:&size forKey:NSURLFileSizeKey error:&attributeError];
            if (!read) {
                NSError *failure = EPInstallLocalError(EACCES,@"无法读取所选 IPA。文件可能已移动，或系统没有提供沙盒读取权限。",
                                                       attributeError);
                EPInstallComplete(url,scoped,completion,[EPApplicationInstaller failureResultForError:failure
                                                                                        fileName:url.lastPathComponent]);
                return;
            }
            if (!regular.boolValue) {
                NSError *failure = EPInstallLocalError(EINVAL,@"所选路径不是普通 IPA 文件",nil);
                EPInstallComplete(url,scoped,completion,[EPApplicationInstaller failureResultForError:failure
                                                                                        fileName:url.lastPathComponent]);
                return;
            }
            if (size.unsignedLongLongValue == 0) {
                NSError *failure = EPInstallLocalError(EINVAL,@"所选 IPA 是空文件，无法安装",nil);
                EPInstallComplete(url,scoped,completion,[EPApplicationInstaller failureResultForError:failure
                                                                                        fileName:url.lastPathComponent]);
                return;
            }
            if (![NSFileManager.defaultManager isReadableFileAtPath:url.path]) {
                NSError *underlying = [NSError errorWithDomain:NSCocoaErrorDomain code:NSFileReadNoPermissionError userInfo:@{
                    NSLocalizedDescriptionKey:@"系统文件访问检查返回不可读取",
                    NSFilePathErrorKey:url.path}];
                NSError *failure = EPInstallLocalError(EACCES,@"系统没有授予读取所选 IPA 的权限，请重新选择文件。",underlying);
                EPInstallComplete(url,scoped,completion,[EPApplicationInstaller failureResultForError:failure
                                                                                        fileName:url.lastPathComponent]);
                return;
            }
            NSDictionary *package = EPInstallPackageInfo(url);
            NSString *identifier = package[@"CFBundleIdentifier"];
            if (!identifier.length || (installOptions[@"CFBundleIdentifier"] && ![installOptions[@"CFBundleIdentifier"] isEqual:identifier])) {
                NSError *error = EPInstallLocalError(EINVAL,@"安装包缺少有效的主应用信息，或应用标识不匹配。",nil);
                EPInstallComplete(url,scoped,completion,[EPApplicationInstaller failureResultForError:error fileName:url.lastPathComponent]);
                return;
            }
            installOptions[@"CFBundleIdentifier"] = identifier;
            report([NSString stringWithFormat:@"%@ · %@",identifier,EPBytes(size.unsignedLongLongValue)],.16);
            Class workspaceClass = EPInstallLoadWorkspaceClass();
            id<EPInstallWorkspace> workspace = workspaceClass &&
                [workspaceClass respondsToSelector:@selector(defaultWorkspace)]
                ? [(id<EPInstallWorkspaceClass>)workspaceClass defaultWorkspace] : nil;
            if (!workspace || ![workspace respondsToSelector:@selector(installApplication:withOptions:error:)]) {
                NSError *failure = EPInstallLocalError(ENOENT,@"当前系统的 LSApplicationWorkspace 不支持安装接口",nil);
                EPInstallComplete(url,scoped,completion,[EPApplicationInstaller failureResultForError:failure
                                                                                        fileName:url.lastPathComponent]);
                return;
            }
            report(@"正在等待系统安装服务完成校验与安装",.5);
            NSError *installError = nil;
            BOOL installed = [workspace installApplication:url withOptions:installOptions.copy error:&installError];
            if (!installed) {
                NSError *failure = installError ?: EPInstallLocalError(EIO,@"系统安装接口返回失败，且没有提供 NSError",nil);
                EPInstallComplete(url,scoped,completion,[EPApplicationInstaller failureResultForError:failure
                                                                                        fileName:url.lastPathComponent]);
                return;
            }
            report(@"正在核对已安装的应用与版本",.9);
            for (NSUInteger attempt=0;attempt<20;attempt++) {
                NSDictionary *info = [EPApplicationInstaller installedApplicationInfoForBundleIdentifier:identifier];
                NSString *version = package[@"CFBundleShortVersionString"];
                if ([info[@"bundleIdentifier"] isEqual:identifier] && [info[@"bundleVersion"] isEqual:package[@"CFBundleVersion"]] &&
                    (!version || [info[@"shortVersion"] isEqual:version])) {
                    EPInstallComplete(url,scoped,completion,[EPApplicationInstaller successResultWithBundleIdentifier:identifier
                                                   installedPath:info[@"bundlePath"] launched:NO launchError:nil]);
                    return;
                }
                [NSThread sleepForTimeInterval:.25];
            }
            NSError *pending = EPInstallLocalError(EAGAIN,@"系统已接受安装，尚未查到对应版本。请在主屏幕核对应用。",nil);
            EPInstallComplete(url,scoped,completion,[EPApplicationInstaller failureResultForError:pending fileName:url.lastPathComponent]);
        }
    });
}
- (void)launchBundleIdentifier:(NSString *)identifier completion:(void (^)(BOOL, NSError *))completion {
    dispatch_async(_queue,^{
        @autoreleasepool {
            Class workspaceClass = EPInstallLoadWorkspaceClass();
            id<EPInstallWorkspace> workspace = workspaceClass &&
                [workspaceClass respondsToSelector:@selector(defaultWorkspace)]
                ? [(id<EPInstallWorkspaceClass>)workspaceClass defaultWorkspace] : nil;
            NSError *error = nil;
            BOOL launched = NO;
            if (!workspace || ![workspace respondsToSelector:@selector(openApplicationWithBundleID:)]) {
                error = EPInstallLocalError(ENOENT,@"当前系统的 LSApplicationWorkspace 不支持启动接口",nil);
            } else if (!identifier.length) {
                error = EPInstallLocalError(EINVAL,@"安装结果没有提供应用标识，无法请求系统启动应用",nil);
            } else {
                launched = [workspace openApplicationWithBundleID:identifier];
                if (!launched) {
                    NSString *reason = [EPApplicationInstaller processHasLaunchEntitlement]
                        ? @"LSApplicationWorkspace openApplicationWithBundleID: 返回 NO"
                        : @"当前应用缺少启动其他应用的系统授权";
                    error = [NSError errorWithDomain:@"local.elish.install" code:EIO userInfo:@{
                        NSLocalizedDescriptionKey:@"系统启动服务没有接受启动请求",
                        NSLocalizedFailureReasonErrorKey:reason}];
                }
            }
            if (completion) completion(launched,error);
        }
    });
}
@end

static UILabel *EPInstallLabel(NSString *text, CGFloat size, UIFontWeight weight, UIColor *color) {
    UILabel *label = [UILabel new];
    label.text = text;
    label.font = [EPTheme mono:size weight:weight];
    label.textColor = color;
    label.numberOfLines = 0;
    return label;
}

static UIStackView *EPInstallGroup(NSArray<UIView *> *views, UILayoutConstraintAxis axis) {
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:views];
    stack.axis = axis;
    stack.spacing = 10;
    return stack;
}

static EPCard *EPInstallCard(NSString *title, NSArray<UIView *> *views) {
    EPCard *card = [[EPCard alloc] initWithTitle:title];
    UIStackView *stack = EPInstallGroup(views,UILayoutConstraintAxisVertical);
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [card.contentView addSubview:stack];
    [NSLayoutConstraint activateConstraints:@[
        [stack.topAnchor constraintEqualToAnchor:card.contentView.topAnchor],
        [stack.leadingAnchor constraintEqualToAnchor:card.contentView.leadingAnchor],
        [stack.trailingAnchor constraintEqualToAnchor:card.contentView.trailingAnchor],
        [stack.bottomAnchor constraintEqualToAnchor:card.contentView.bottomAnchor],
    ]];
    return card;
}

static UIButton *EPInstallButton(NSString *title, NSString *symbol, BOOL filled, id target, SEL action) {
    UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem];
    UIButtonConfiguration *config = filled ? UIButtonConfiguration.filledButtonConfiguration
                                           : UIButtonConfiguration.tintedButtonConfiguration;
    config.title = title;
    if (symbol.length) config.image = [UIImage systemImageNamed:symbol];
    config.imagePadding = 7;
    config.cornerStyle = UIButtonConfigurationCornerStyleLarge;
    config.baseBackgroundColor = EPTheme.accent;
    config.baseForegroundColor = filled ? UIColor.whiteColor : [UIColor colorWithRed:.49 green:.73 blue:1 alpha:1];
    button.configuration = config;
    [button.heightAnchor constraintGreaterThanOrEqualToConstant:46].active = YES;
    if (target && action) [button addTarget:target action:action forControlEvents:UIControlEventTouchUpInside];
    return button;
}

static void EPInstallSetButtonTitle(UIButton *button, NSString *title) {
    UIButtonConfiguration *config = button.configuration;
    config.title = title;
    button.configuration = config;
}

@interface EPApplicationInstallController () <UIDocumentPickerDelegate>
@end

@implementation EPApplicationInstallController {
    BOOL _busy, _scoped;
    UIScrollView *_scroll;
    UIStackView *_content;
    UILabel *_fileLabel, *_fileDetail, *_phaseStep, *_elapsed, *_phaseDetail, *_authorizationLabel;
    UILabel *_resultTitle, *_resultReason, *_resultDetail, *_errorTitle, *_errorReason, *_errorCodes, *_errorDetail;
    UIActivityIndicatorView *_activity;
    UIButton *_pickButton, *_installButton, *_launchButton, *_copyButton, *_storeButton;
    EPCard *_resultCard, *_errorCard;
    NSDate *_started;
    NSTimer *_timer;
    NSURL *_selectedURL;
    EPApplicationInstallResult *_result;
    UIBackgroundTaskIdentifier _backgroundTask;
}
- (instancetype)init {
    return [self initWithBackend:nil];
}
- (instancetype)initWithBackend:(id<EPApplicationInstallBackend>)backend {
    if ((self = [super initWithNibName:nil bundle:nil])) {
        _backend = backend ?: EPApplicationInstaller.sharedInstaller;
        _autoLaunchAfterInstall = YES;
        _backgroundTask = UIBackgroundTaskInvalid;
    }
    return self;
}
- (void)setBackend:(id<EPApplicationInstallBackend>)backend {
    _backend = backend ?: EPApplicationInstaller.sharedInstaller;
    if (self.viewIfLoaded.window) [self refreshAuthorization];
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"应用安装";
    self.navigationItem.largeTitleDisplayMode = UINavigationItemLargeTitleDisplayModeNever;
    self.view.backgroundColor = EPTheme.background;
    self.view.accessibilityIdentifier = @"ep.install.page";
    _scroll = [UIScrollView new];
    _scroll.translatesAutoresizingMaskIntoConstraints = NO;
    _scroll.alwaysBounceVertical = YES;
    _scroll.delaysContentTouches = NO;
    _scroll.contentInsetAdjustmentBehavior = UIScrollViewContentInsetAdjustmentNever;
    [self.view addSubview:_scroll];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [_scroll.topAnchor constraintEqualToAnchor:safe.topAnchor],
        [_scroll.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [_scroll.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [_scroll.bottomAnchor constraintEqualToAnchor:self.view.bottomAnchor],
    ]];
    _content = EPInstallGroup(@[],UILayoutConstraintAxisVertical);
    _content.spacing = 14;
    _content.translatesAutoresizingMaskIntoConstraints = NO;
    [_scroll addSubview:_content];
    UILayoutGuide *guide = _scroll.contentLayoutGuide;
    NSLayoutConstraint *width = [_content.widthAnchor constraintEqualToAnchor:_scroll.frameLayoutGuide.widthAnchor constant:-32];
    width.priority = UILayoutPriorityDefaultHigh;
    [NSLayoutConstraint activateConstraints:@[
        [_content.topAnchor constraintEqualToAnchor:guide.topAnchor constant:14],
        [_content.bottomAnchor constraintEqualToAnchor:guide.bottomAnchor constant:-28],
        [_content.centerXAnchor constraintEqualToAnchor:_scroll.frameLayoutGuide.centerXAnchor],
        [_content.leadingAnchor constraintGreaterThanOrEqualToAnchor:guide.leadingAnchor constant:16],
        [_content.trailingAnchor constraintLessThanOrEqualToAnchor:guide.trailingAnchor constant:-16],
        [_content.widthAnchor constraintLessThanOrEqualToConstant:760],
        width,
    ]];
    UILabel *heading = EPInstallLabel(@"安装应用",30,UIFontWeightBold,EPTheme.text);
    UILabel *subheading = EPInstallLabel(@"从系统文件 App 选择 IPA，交给 iPadOS 安装服务校验和安装。",15,
                                        UIFontWeightMedium,EPTheme.subtext);
    [_content addArrangedSubview:EPInstallGroup(@[heading,subheading],UILayoutConstraintAxisVertical)];
    _fileLabel = EPInstallLabel(@"尚未选择 IPA",17,UIFontWeightSemibold,EPTheme.text);
    _fileLabel.adjustsFontSizeToFitWidth = YES;
    _fileLabel.minimumScaleFactor = .65;
    _fileLabel.accessibilityIdentifier = @"ep.install.file";
    _fileDetail = EPInstallLabel(@"只读取本地 .ipa 文件，原始安装包保持不变。",14,UIFontWeightMedium,EPTheme.subtext);
    _pickButton = EPInstallButton(@"选择 IPA",@"doc.badge.plus",YES,self,@selector(pickIPA));
    _pickButton.accessibilityIdentifier = @"ep.install.pick";
    _installButton = EPInstallButton(@"开始安装",@"arrow.down.app",NO,self,@selector(startInstall));
    _installButton.accessibilityIdentifier = @"ep.install.start";
    _installButton.enabled = NO;
    UIStackView *fileButtons = EPInstallGroup(@[_pickButton,_installButton],UILayoutConstraintAxisHorizontal);
    fileButtons.distribution = UIStackViewDistributionFillEqually;
    _storeButton = EPInstallButton(@"在 App Store 中查看",@"arrow.up.right.square",NO,self,@selector(openStore));
    _storeButton.accessibilityIdentifier = @"ep.install.store";
    _storeButton.hidden = YES;
    [_content addArrangedSubview:EPInstallCard(@"安装包",@[_fileLabel,_fileDetail,fileButtons,_storeButton])];
    _activity = [[UIActivityIndicatorView alloc] initWithActivityIndicatorStyle:UIActivityIndicatorViewStyleMedium];
    _activity.color = EPTheme.accent;
    _activity.hidesWhenStopped = YES;
    _phaseStep = EPInstallLabel(@"步骤 1 / 4 · 选择 IPA",16,UIFontWeightSemibold,EPTheme.text);
    _phaseStep.accessibilityIdentifier = @"ep.install.phase";
    _elapsed = EPInstallLabel(@"0 秒",13,UIFontWeightMedium,EPTheme.subtext);
    _elapsed.textAlignment = NSTextAlignmentRight;
    [_phaseStep setContentCompressionResistancePriority:UILayoutPriorityDefaultLow forAxis:UILayoutConstraintAxisHorizontal];
    [_elapsed setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    UIStackView *phaseRow = EPInstallGroup(@[_activity,_phaseStep,_elapsed],UILayoutConstraintAxisHorizontal);
    phaseRow.alignment = UIStackViewAlignmentCenter;
    _activity.accessibilityIdentifier = @"ep.install.progress";
    _phaseDetail = EPInstallLabel(@"点击“开始安装”后，将由系统安装服务读取、校验并安装。",14,
                                  UIFontWeightRegular,EPTheme.subtext);
    _phaseDetail.accessibilityIdentifier = @"ep.install.detail";
    [_content addArrangedSubview:EPInstallCard(@"安装进度",@[phaseRow,_phaseDetail])];
    UILabel *interfaceLabel = EPInstallLabel(@"LSApplicationWorkspace → installd",15,UIFontWeightSemibold,EPTheme.text);
    _authorizationLabel = EPInstallLabel(@"",14,UIFontWeightMedium,EPTheme.subtext);
    _authorizationLabel.accessibilityIdentifier = @"ep.install.authorization";
    UILabel *flowLabel = EPInstallLabel(@"系统文件选择后，安装请求由系统服务解包、校验签名并写入容器。成功后直接请求启动应用。",
                                        13,UIFontWeightRegular,EPTheme.subtext);
    [_content addArrangedSubview:EPInstallCard(@"系统接口",@[interfaceLabel,_authorizationLabel,flowLabel])];
    _resultTitle = EPInstallLabel(@"",20,UIFontWeightSemibold,EPTheme.good);
    _resultTitle.accessibilityIdentifier = @"ep.install.result";
    _resultReason = EPInstallLabel(@"",15,UIFontWeightRegular,EPTheme.text);
    _resultReason.accessibilityIdentifier = @"ep.install.resultReason";
    _resultDetail = EPInstallLabel(@"",13,UIFontWeightRegular,EPTheme.subtext);
    _launchButton = EPInstallButton(@"启动应用",@"play.fill",NO,self,@selector(launchApplication));
    _launchButton.accessibilityIdentifier = @"ep.install.launch";
    _launchButton.enabled = NO;
    _resultCard = EPInstallCard(@"安装结果",@[_resultTitle,_resultReason,_resultDetail,_launchButton]);
    _resultCard.hidden = YES;
    [_content addArrangedSubview:_resultCard];
    _errorTitle = EPInstallLabel(@"",20,UIFontWeightSemibold,EPTheme.bad);
    _errorTitle.accessibilityIdentifier = @"ep.install.error";
    _errorReason = EPInstallLabel(@"",15,UIFontWeightRegular,EPTheme.text);
    _errorReason.accessibilityIdentifier = @"ep.install.errorReason";
    _errorCodes = EPInstallLabel(@"",14,UIFontWeightSemibold,EPTheme.orange);
    _errorCodes.accessibilityIdentifier = @"ep.install.errorCodes";
    _errorDetail = EPInstallLabel(@"",12,UIFontWeightRegular,EPTheme.subtext);
    _errorDetail.accessibilityIdentifier = @"ep.install.errorDetail";
    _copyButton = EPInstallButton(@"复制错误详情",@"doc.on.doc",NO,self,@selector(copyError));
    _copyButton.accessibilityIdentifier = @"ep.install.copy";
    _errorCard = EPInstallCard(@"系统错误",@[_errorTitle,_errorReason,_errorCodes,_errorDetail,_copyButton]);
    _errorCard.hidden = YES;
    [_content addArrangedSubview:_errorCard];
    [self refreshAuthorization];
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    UIEdgeInsets inset = self.view.safeAreaInsets;
    _scroll.scrollIndicatorInsets = UIEdgeInsetsMake(0,0,inset.bottom,0);
}
- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    [self refreshAuthorization];
}
- (void)refreshAuthorization {
    if (!_authorizationLabel) return;
    _installButton.enabled = !_busy && _selectedURL && [self canInstall];
    _storeButton.hidden = !_selectedURL || _result.installed;
    _storeButton.enabled = !_busy;
    if (_backend != EPApplicationInstaller.sharedInstaller) {
        _authorizationLabel.text = @"已接入宿主安装服务。";
        _authorizationLabel.textColor = EPTheme.good;
        return;
    }
    BOOL install = [EPApplicationInstaller processHasInstallEntitlement];
    BOOL launch = [EPApplicationInstaller processHasLaunchEntitlement];
    if (install && launch) {
        _authorizationLabel.text = @"当前应用具备系统安装与启动权限。";
        _authorizationLabel.textColor = EPTheme.good;
    } else if (install) {
        _authorizationLabel.text = @"当前应用具备安装权限。启动请求交由系统决定。";
        _authorizationLabel.textColor = EPTheme.subtext;
    } else {
        _authorizationLabel.text = @"当前应用没有直接安装权限。选择 IPA 后可在 App Store 查找对应应用。";
        _authorizationLabel.textColor = EPTheme.warn;
    }
}
- (BOOL)canInstall {
    return _backend && (_backend != EPApplicationInstaller.sharedInstaller || [EPApplicationInstaller processHasInstallEntitlement]);
}
- (void)openStore {
    if (_busy || !_selectedURL) return;
    _busy = YES;
    _pickButton.enabled = NO;
    [self refreshAuthorization];
    [_activity startAnimating];
    _phaseStep.text = @"查找 App Store 页面";
    _phaseDetail.text = @"正在读取安装包中的应用标识";
    NSURL *url = _selectedURL;
    __weak EPApplicationInstallController *weak = self;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        BOOL scoped = [url startAccessingSecurityScopedResource];
        NSString *identifier = EPInstallPackageInfo(url)[@"CFBundleIdentifier"];
        if (scoped) [url stopAccessingSecurityScopedResource];
        dispatch_async(dispatch_get_main_queue(),^{
            EPApplicationInstallController *owner = weak;
            if (!owner) return;
            if (!identifier.length || !owner.view.window) {
                [owner finishStoreLookup:nil reason:@"无法读取应用标识，请检查所选 IPA。"];
                return;
            }
            owner->_phaseDetail.text = identifier;
            EPFindStoreProduct(identifier,^(NSURL *product,NSString *reason) {
                dispatch_async(dispatch_get_main_queue(),^{[weak finishStoreLookup:product reason:reason];});
            });
        });
    });
}
- (void)finishStoreLookup:(NSURL *)product reason:(NSString *)reason {
    _busy = NO;
    _pickButton.enabled = YES;
    [_activity stopAnimating];
    [self refreshAuthorization];
    _phaseStep.text = @"App Store";
    _phaseDetail.text = reason;
    if (!product || !self.view.window) return;
    [UIApplication.sharedApplication openURL:product options:@{} completionHandler:^(BOOL opened) {
        if (!opened) self->_phaseDetail.text = @"系统无法打开该应用的 App Store 页面。";
    }];
}
- (void)pickIPA {
    if (_busy || self.presentedViewController) return;
    UTType *type = [UTType typeWithFilenameExtension:@"ipa"];
    if (!type) {
        [self showSelectionFailure:@"系统无法识别 .ipa 文件类型"];
        return;
    }
    UIDocumentPickerViewController *picker = [[UIDocumentPickerViewController alloc] initForOpeningContentTypes:@[type] asCopy:NO];
    picker.delegate = self;
    picker.allowsMultipleSelection = NO;
    picker.shouldShowFileExtensions = YES;
    [self presentViewController:picker animated:YES completion:nil];
}
- (void)documentPickerWasCancelled:(UIDocumentPickerViewController *)controller {
    (void)controller;
}
- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {
    (void)controller;
    NSURL *url = urls.firstObject;
    if (urls.count != 1 || !url || !url.isFileURL || ![url.pathExtension.lowercaseString isEqualToString:@"ipa"]) {
        [self releaseSelectionScope];
        _selectedURL = nil;
        _storeButton.hidden = YES;
        _installButton.enabled = NO;
        EPInstallSetButtonTitle(_installButton,@"开始安装");
        _launchButton.enabled = NO;
        _fileLabel.text = @"尚未选择 IPA";
        _fileDetail.text = @"只读取本地 .ipa 文件，原始安装包保持不变。";
        [self showSelectionFailure:@"请选择一个后缀为 .ipa 的本地安装包"];
        return;
    }
    [self releaseSelectionScope];
    _scoped = [url startAccessingSecurityScopedResource];
    _selectedURL = url;
    _result = nil;
    _fileLabel.text = url.lastPathComponent ?: @"已选择 IPA";
    _fileDetail.text = @"在 App Store 查看时，仅向 Apple 查询应用标识。";
    [self refreshAuthorization];
    EPInstallSetButtonTitle(_installButton,@"开始安装");
    _launchButton.enabled = NO;
    _resultCard.hidden = YES;
    _errorCard.hidden = YES;
    _phaseStep.text = @"步骤 1 / 4 · 已选择 IPA";
    _phaseDetail.text = [self canInstall] ? @"点击“开始安装”交给系统安装服务。" : @"可在 App Store 查看该应用。";
    _elapsed.text = @"0 秒";
}
- (void)showSelectionFailure:(NSString *)reason {
    EPApplicationInstallResult *failure = [[EPApplicationInstallResult alloc] initWithSuccessful:NO installed:NO launched:NO
        title:@"无法选择安装包" reason:reason detail:@"" codeSummary:@"文件选择未完成" bundleIdentifier:nil installedPath:nil];
    _result = failure;
    EPInstallSetButtonTitle(_copyButton,@"复制错误详情");
    _resultCard.hidden = YES;
    _phaseStep.text = @"步骤 1 / 4 · 选择 IPA";
    _phaseDetail.text = reason;
    _elapsed.text = @"0 秒";
    _errorTitle.text = failure.title;
    _errorReason.text = failure.reason;
    _errorCodes.text = failure.codeSummary;
    _errorDetail.text = @"";
    _errorCard.hidden = NO;
}
- (void)startInstall {
    if (_busy || !_selectedURL || ![self canInstall]) return;
    _busy = YES;
    _pickButton.enabled = NO;
    _installButton.enabled = NO;
    _launchButton.enabled = NO;
    _resultCard.hidden = YES;
    _errorCard.hidden = YES;
    _storeButton.enabled = NO;
    _phaseStep.text = @"步骤 2 / 4 · 检查安装包";
    _phaseDetail.text = @"正在检查所选 IPA 文件";
    _elapsed.text = @"已等待 00:00";
    [_activity startAnimating];
    [self startTimer];
    [self beginBackgroundTask];
    __weak EPApplicationInstallController *weak = self;
    [_backend installPackageAtURL:_selectedURL options:@{@"PackageType":@"Developer"}
                         progress:^(NSString *phase, double fraction) {
        dispatch_async(dispatch_get_main_queue(),^{
            EPApplicationInstallController *owner = weak;
            if (owner && owner->_busy) [owner updateProgress:phase fraction:fraction];
        });
    } completion:^(EPApplicationInstallResult *result) {
        dispatch_async(dispatch_get_main_queue(),^{
            EPApplicationInstallController *owner = weak;
            if (owner) [owner finishInstall:result];
        });
    }];
}
- (void)updateProgress:(NSString *)phase fraction:(double)fraction {
    double value = MAX(0,MIN(1,fraction));
    if (value < .1) _phaseStep.text = @"步骤 2 / 4 · 检查安装包";
    else if (value < .4) _phaseStep.text = @"步骤 2 / 4 · 交给系统安装服务";
    else if (value < .9) _phaseStep.text = @"步骤 3 / 4 · 系统校验与安装";
    else _phaseStep.text = @"步骤 4 / 4 · 确认安装结果";
    _phaseDetail.text = phase;
}
- (void)startTimer {
    [_timer invalidate];
    _started = [NSDate date];
    _elapsed.text = @"已等待 00:00";
    _timer = [NSTimer scheduledTimerWithTimeInterval:.5 target:self selector:@selector(updateElapsed) userInfo:nil repeats:YES];
}
- (void)updateElapsed {
    if (!_started) {
        _elapsed.text = @"0 秒";
        return;
    }
    NSInteger seconds = (NSInteger)MAX(0,[NSDate.date timeIntervalSinceDate:_started]);
    _elapsed.text = [NSString stringWithFormat:@"已等待 %02ld:%02ld",(long)(seconds/60),(long)(seconds%60)];
}
- (void)beginBackgroundTask {
    if (_backgroundTask != UIBackgroundTaskInvalid) return;
    __weak EPApplicationInstallController *weak = self;
    __block UIBackgroundTaskIdentifier task = UIBackgroundTaskInvalid;
    task = [UIApplication.sharedApplication beginBackgroundTaskWithName:@"系统安装 IPA" expirationHandler:^{
        dispatch_async(dispatch_get_main_queue(),^{
            EPApplicationInstallController *owner = weak;
            if (owner) {
                if (owner->_backgroundTask == task) owner->_backgroundTask = UIBackgroundTaskInvalid;
                [UIApplication.sharedApplication endBackgroundTask:task];
                if (owner->_busy) owner->_phaseDetail.text = @"后台运行时间已到，等待系统返回安装结果。";
            } else {
                [UIApplication.sharedApplication endBackgroundTask:task];
            }
        });
    }];
    _backgroundTask = task;
}
- (void)endBackgroundTask {
    if (_backgroundTask == UIBackgroundTaskInvalid) return;
    UIBackgroundTaskIdentifier task = _backgroundTask;
    _backgroundTask = UIBackgroundTaskInvalid;
    [UIApplication.sharedApplication endBackgroundTask:task];
}
- (void)releaseSelectionScope {
    if (_scoped && _selectedURL) [_selectedURL stopAccessingSecurityScopedResource];
    _scoped = NO;
}
- (void)finishInstall:(EPApplicationInstallResult *)result {
    if (!_busy) return;
    _result = result;
    if (!result.installed) {
        [self concludeWithResult:result];
        return;
    }
    if (_autoLaunchAfterInstall && result.bundleIdentifier.length && !result.launched) {
        [self launchResult:result];
        return;
    }
    [self concludeWithResult:result];
}
- (void)launchApplication {
    if (_busy || !_result.bundleIdentifier.length) return;
    _busy = YES;
    _pickButton.enabled = NO;
    _installButton.enabled = NO;
    _launchButton.enabled = NO;
    [_activity startAnimating];
    [self startTimer];
    [self beginBackgroundTask];
    [self launchResult:_result];
}
- (void)launchResult:(EPApplicationInstallResult *)base {
    _phaseStep.text = @"步骤 4 / 4 · 正在启动应用";
    _phaseDetail.text = [NSString stringWithFormat:@"正在请求系统打开 %@",base.bundleIdentifier];
    __weak EPApplicationInstallController *weak = self;
    [_backend launchBundleIdentifier:base.bundleIdentifier completion:^(BOOL launched, NSError *error) {
        dispatch_async(dispatch_get_main_queue(),^{
            EPApplicationInstallController *owner = weak;
            if (!owner) return;
            EPApplicationInstallResult *final = [EPApplicationInstaller successResultWithBundleIdentifier:base.bundleIdentifier
                installedPath:base.installedPath launched:launched launchError:error];
            [owner concludeWithResult:final];
        });
    }];
}
- (void)concludeWithResult:(EPApplicationInstallResult *)result {
    _busy = NO;
    [_timer invalidate];
    _timer = nil;
    [self updateElapsed];
    [_activity stopAnimating];
    [self endBackgroundTask];
    [self releaseSelectionScope];
    _result = result;
    _pickButton.enabled = YES;
    [self refreshAuthorization];
    EPInstallSetButtonTitle(_installButton,result.installed ? @"重新安装" : @"重试安装");
    _launchButton.enabled = result.installed && result.bundleIdentifier.length > 0 && !result.launched;
    if (result.installed) {
        BOOL launchFailed = result.title.length && [result.title containsString:@"启动失败"];
        _phaseStep.text = launchFailed ? @"步骤 4 / 4 · 安装完成，启动失败" : @"步骤 4 / 4 · 安装完成";
        _phaseDetail.text = result.reason;
        _resultCard.hidden = NO;
        _errorCard.hidden = YES;
        _resultTitle.text = result.title;
        _resultTitle.textColor = launchFailed ? EPTheme.orange : EPTheme.good;
        _resultReason.text = result.reason;
        _resultDetail.text = result.detail;
        _resultDetail.hidden = !result.detail.length;
    } else {
        _phaseStep.text = @"安装未完成";
        _phaseDetail.text = result.reason;
        _resultCard.hidden = YES;
        _errorCard.hidden = NO;
        EPInstallSetButtonTitle(_copyButton,@"复制错误详情");
        _errorTitle.text = result.title;
        _errorReason.text = result.reason;
        _errorCodes.text = result.codeSummary;
        _errorDetail.text = result.detail;
        _errorDetail.hidden = !result.detail.length;
    }
}
- (void)copyError {
    if (!_result) return;
    NSMutableArray<NSString *> *parts = [NSMutableArray array];
    if (_result.title.length) [parts addObject:_result.title];
    if (_result.reason.length) [parts addObject:_result.reason];
    if (_result.codeSummary.length) [parts addObject:_result.codeSummary];
    if (_result.detail.length) [parts addObject:_result.detail];
    UIPasteboard.generalPasteboard.string = [parts componentsJoinedByString:@"\n\n"];
    EPInstallSetButtonTitle(_copyButton,@"已复制错误详情");
    __weak EPApplicationInstallController *weak = self;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,1500*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
        EPApplicationInstallController *owner = weak;
        if (owner) EPInstallSetButtonTitle(owner->_copyButton,@"复制错误详情");
    });
}
- (void)resumeWithResult:(EPApplicationInstallResult *)result {
    __weak EPApplicationInstallController *weak = self;
    dispatch_async(dispatch_get_main_queue(),^{
        EPApplicationInstallController *owner = weak;
        if (!owner || owner->_busy) return;
        [owner loadViewIfNeeded];
        [owner concludeWithResult:result];
    });
}
- (void)dealloc {
    [_timer invalidate];
    if (_backgroundTask != UIBackgroundTaskInvalid)
        [UIApplication.sharedApplication endBackgroundTask:_backgroundTask];
    [self releaseSelectionScope];
}
@end
