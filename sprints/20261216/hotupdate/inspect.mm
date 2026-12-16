#import "PerformanceTrust.h"
#include <cstdio>

int main(int argc,char **argv) {
    if (argc!=5) return 64;
    @autoreleasepool {
        NSString *path = [NSString stringWithUTF8String:argv[1]];
        NSData *publicKey = [[NSData alloc] initWithBase64EncodedString:[NSString stringWithUTF8String:argv[2]] options:0];
        if (strcmp(argv[3],"-") && !eptrust::attach(path,[NSData dataWithContentsOfFile:[NSString stringWithUTF8String:argv[3]]])) return 65;
        NSData *raw = eptrust::receipt(path);
        NSDictionary *manifest = eptrust::manifest(raw,publicKey);
        if (!manifest) return 66;
        int32_t status;
        NSDictionary *info = eptrust::signing(path,true,status);
        if (status || !info || !([info[(__bridge id)kSecCodeInfoFlags] unsignedIntValue]&2)) return 67;
        NSDictionary *grants = [NSDictionary dictionaryWithContentsOfFile:[NSString stringWithUTF8String:argv[4]]];
        if (!grants || ![info[(__bridge id)kSecCodeInfoEntitlementsDict] isEqual:grants]) return 69;
        NSString *hash = eptrust::hex(info[(__bridge id)eptrust::kSecCodeInfoUnique]);
        NSDictionary *object = manifest[@"code_objects"][0];
        if (![object[@"identifier"] isEqual:info[(__bridge id)eptrust::kSecCodeInfoIdentifier]] ||
            ![object[@"cdhash"] isEqual:hash]) return 68;
        printf("%s %s\n",hash.UTF8String,eptrust::digest(raw).UTF8String);
    }
    return 0;
}
