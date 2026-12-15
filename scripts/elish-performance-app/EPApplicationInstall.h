#import <UIKit/UIKit.h>
#import "EP.h"

NS_ASSUME_NONNULL_BEGIN

@interface EPApplicationInstallResult : NSObject
@property (nonatomic, readonly, getter=isSuccessful) BOOL successful;
@property (nonatomic, readonly) BOOL installed;
@property (nonatomic, readonly) BOOL launched;
@property (nonatomic, copy, readonly) NSString *title;
@property (nonatomic, copy, readonly) NSString *reason;
@property (nonatomic, copy, readonly) NSString *detail;
@property (nonatomic, copy, readonly) NSString *codeSummary;
@property (nonatomic, copy, readonly) NSString *bundleIdentifier;
@property (nonatomic, copy, readonly) NSString *installedPath;
- (instancetype)initWithSuccessful:(BOOL)successful
                         installed:(BOOL)installed
                          launched:(BOOL)launched
                             title:(NSString *)title
                            reason:(NSString *)reason
                            detail:(NSString *)detail
                       codeSummary:(NSString *)codeSummary
                 bundleIdentifier:(nullable NSString *)bundleIdentifier
                     installedPath:(nullable NSString *)installedPath;
@end

@protocol EPApplicationInstallBackend <NSObject>
- (void)installPackageAtURL:(NSURL *)url
                    options:(NSDictionary<NSString *, id> *)options
                   progress:(void (^)(NSString *phase, double fraction))progress
                 completion:(void (^)(EPApplicationInstallResult *result))completion;
- (void)launchBundleIdentifier:(NSString *)identifier
                    completion:(void (^)(BOOL launched, NSError * _Nullable error))completion;
@end

@interface EPApplicationInstaller : NSObject <EPApplicationInstallBackend>
+ (instancetype)sharedInstaller;
+ (BOOL)processHasInstallEntitlement;
+ (BOOL)processHasLaunchEntitlement;
+ (nullable NSDictionary<NSString *, NSString *> *)installedApplicationInfoForBundleIdentifier:(NSString *)identifier;
+ (EPApplicationInstallResult *)successResultWithBundleIdentifier:(nullable NSString *)bundleIdentifier
                                                  installedPath:(nullable NSString *)installedPath
                                                       launched:(BOOL)launched
                                                    launchError:(nullable NSError *)launchError;
+ (EPApplicationInstallResult *)failureResultForError:(nullable NSError *)error fileName:(nullable NSString *)fileName;
+ (NSString *)localizedReasonForError:(nullable NSError *)error fileName:(nullable NSString *)fileName;
+ (NSString *)errorDetailForError:(nullable NSError *)error;
@end

@interface EPApplicationInstallController : UIViewController
@property (nonatomic, strong, nullable) id<EPApplicationInstallBackend> backend;
@property (nonatomic) BOOL autoLaunchAfterInstall;
@property (nonatomic, readonly, nullable) NSURL *selectedURL;
@property (nonatomic, readonly, nullable) EPApplicationInstallResult *result;
- (instancetype)init;
- (instancetype)initWithBackend:(nullable id<EPApplicationInstallBackend>)backend;
- (void)resumeWithResult:(EPApplicationInstallResult *)result;
@end

NS_ASSUME_NONNULL_END
