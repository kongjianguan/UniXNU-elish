#import <Foundation/Foundation.h>
#import <dlfcn.h>
#import <assert.h>
#define MICodeSigningVerifier ASFixtureVerifier
#define FBSSignatureValidationService ASFixtureSignatureService

@interface ASBundle : NSObject
@property NSURL *bundleURL;
@end
@implementation ASBundle
@end

@interface MICodeSigningVerifier : NSObject
@property ASBundle *bundle;
@property BOOL allowAdhocSigning;
#ifndef AS_REDUCED_OPTIONS
@property BOOL verifyTrustCachePresence;
@property BOOL performOnlineAuthorization;
@property BOOL skipProfileIDValidation;
#endif
@property BOOL trusted;
@property BOOL raiseException;
@property NSUInteger calls;
- (BOOL)performValidationWithError:(NSError **)error;
@end

@implementation MICodeSigningVerifier
- (BOOL)performValidationWithError:(NSError **)error {
    ++self.calls;
    if (self.raiseException) [NSException raise:@"fixture" format:@"validation interrupted"];
    BOOL accepted = self.trusted && self.allowAdhocSigning;
#ifndef AS_REDUCED_OPTIONS
    accepted = accepted && !self.verifyTrustCachePresence && !self.performOnlineAuthorization &&
        self.skipProfileIDValidation;
#endif
    if (!accepted && error) *error = [NSError errorWithDomain:@"fixture" code:17 userInfo:nil];
    return accepted;
}
@end

@interface FBSSignatureValidationService : NSObject
- (NSUInteger)trustStateForApplication:(id)application;
@end

@implementation FBSSignatureValidationService
- (NSUInteger)trustStateForApplication:(id)application {
    (void)application;
    return 4;
}
@end

static MICodeSigningVerifier *activeVerifier;
static BOOL repairAllowed;

BOOL ASValidateUserBundle(NSURL *url, BOOL (^validate)(NSError **), NSError **error) {
    (void)url;
    if (validate(error)) return YES;
    if (!repairAllowed) return NO;
    activeVerifier.trusted = YES;
    BOOL result = validate(error);
    if (result && error) *error = nil;
    return result;
}

static void checkRestored(MICodeSigningVerifier *verifier) {
    assert(!verifier.allowAdhocSigning);
#ifndef AS_REDUCED_OPTIONS
    assert(verifier.verifyTrustCachePresence);
    assert(verifier.performOnlineAuthorization);
    assert(!verifier.skipProfileIDValidation);
#endif
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        assert(argc == 4);
        assert(dlopen(argv[1], RTLD_NOW | RTLD_LOCAL));
        ASBundle *bundle = [ASBundle new];
        bundle.bundleURL = [NSURL fileURLWithPath:@(argv[2])];
        BOOL expected = [@(argv[3]) isEqual:@"user"];
        if ([NSProcessInfo.processInfo.processName isEqual:@"SpringBoard"]) {
            FBSSignatureValidationService *service = [FBSSignatureValidationService new];
            assert([service trustStateForApplication:bundle] == (expected ? 8 : 4));
            assert([service trustStateForApplication:nil] == 4);
            ASBundle *nonFile = [ASBundle new];
            nonFile.bundleURL = [NSURL URLWithString:@"https://example.invalid/Demo.app"];
            assert([service trustStateForApplication:nonFile] == 4);
        } else {
            MICodeSigningVerifier *verifier = [MICodeSigningVerifier new];
            activeVerifier = verifier;
            verifier.bundle = bundle;
            verifier.trusted = YES;
#ifndef AS_REDUCED_OPTIONS
            verifier.verifyTrustCachePresence = YES;
            verifier.performOnlineAuthorization = YES;
#endif
            NSError *error = nil;
            assert([verifier performValidationWithError:&error] == expected);
            assert(verifier.calls == 1);
            checkRestored(verifier);
            verifier.trusted = NO;
            assert(![verifier performValidationWithError:&error]);
            assert(error.code == 17);
            assert(![verifier performValidationWithError:NULL]);
            repairAllowed = YES;
            NSUInteger before = verifier.calls;
            assert([verifier performValidationWithError:&error] == expected);
            assert(verifier.calls == before + (expected ? 2 : 1));
            if (expected) assert(error == nil);
            checkRestored(verifier);
            verifier.raiseException = YES;
            BOOL caught = NO;
            @try {
                [verifier performValidationWithError:NULL];
            } @catch (NSException *exception) {
                (void)exception;
                caught = YES;
            }
            assert(caught);
            checkRestored(verifier);
        }
    }
    return 0;
}
