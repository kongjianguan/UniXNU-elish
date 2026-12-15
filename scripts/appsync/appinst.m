// SPDX-License-Identifier: GPL-3.0-or-later
// UniXNU AppSync installer using LSApplicationWorkspace on iPadOS 17.7.11.
#import <Foundation/Foundation.h>
#import <objc/runtime.h>
#import <dlfcn.h>
#import <fcntl.h>
#import <sys/stat.h>
#import <unistd.h>
#import "ipa_archive.h"

@interface NSObject (UniXNUInstall)
+ (id)defaultWorkspace;
- (BOOL)installApplication:(NSURL *)url withOptions:(NSDictionary *)options error:(NSError **)error;
@end

static NSString *bundleIdentifier(NSString *ipa) {
    uint8_t *bytes = NULL;
    size_t length = 0;
    int result = unixnu_ipa_info_plist(ipa.fileSystemRepresentation, &bytes, &length);
    if (result || !bytes) {
        return nil;
    }
    NSData *data = [NSData dataWithBytesNoCopy:bytes length:length freeWhenDone:YES];
    id plist = [NSPropertyListSerialization propertyListWithData:data options:NSPropertyListImmutable
        format:NULL error:nil];
    if (![plist isKindOfClass:[NSDictionary class]]) {
        return nil;
    }
    id identifier = plist[@"CFBundleIdentifier"];
    return [identifier isKindOfClass:[NSString class]] && [(NSString *)identifier length] > 0 ? identifier : nil;
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc != 2 && argc != 3) {
            fprintf(stderr, "usage: unixnu-appinst [BUNDLE_ID] FILE.ipa\n");
            return 2;
        }
        NSString *path = @(argv[argc - 1]);
        struct stat status;
        if (stat(path.fileSystemRepresentation, &status) || !S_ISREG(status.st_mode)) {
            fprintf(stderr, "IPA is not a regular file: %s\n", path.UTF8String);
            return 2;
        }
        NSString *identifier = argc == 3 ? @(argv[1]) : bundleIdentifier(path);
        if (!identifier.length) {
            fprintf(stderr, "Cannot read Payload/<App>.app/Info.plist CFBundleIdentifier\n");
            return 3;
        }
        dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices", RTLD_NOW);
        Class workspaceClass = objc_getClass("LSApplicationWorkspace");
        if (!workspaceClass || ![workspaceClass respondsToSelector:@selector(defaultWorkspace)]) {
            return 3;
        }
        id workspace = [workspaceClass defaultWorkspace];
        if (![workspace respondsToSelector:@selector(installApplication:withOptions:error:)]) {
            return 3;
        }
        NSString *directory = [NSTemporaryDirectory() stringByAppendingPathComponent:
            [@"unixnu-appinst-" stringByAppendingString:NSUUID.UUID.UUIDString]];
        NSError *error = nil;
        NSFileManager *files = NSFileManager.defaultManager;
        if (![files createDirectoryAtPath:directory withIntermediateDirectories:NO
            attributes:@{NSFilePosixPermissions: @0700} error:&error]) {
            fprintf(stderr, "Cannot create install directory: %s\n", error.localizedDescription.UTF8String);
            return 4;
        }
        NSString *copy = [directory stringByAppendingPathComponent:@"install.ipa"];
        BOOL installed = NO;
        if (![files copyItemAtPath:path toPath:copy error:&error]) {
            fprintf(stderr, "Cannot stage IPA: %s\n", error.localizedDescription.UTF8String);
        } else {
            installed = [workspace installApplication:[NSURL fileURLWithPath:copy]
                withOptions:@{@"CFBundleIdentifier": identifier, @"ApplicationType": @"User"}
                error:&error];
            if (!installed) {
                fprintf(stderr, "Install failed (%s): %s\n", identifier.UTF8String,
                    error ? error.localizedDescription.UTF8String : "unknown error");
            }
        }
        [files removeItemAtPath:directory error:NULL];
        return installed ? 0 : 1;
    }
}
