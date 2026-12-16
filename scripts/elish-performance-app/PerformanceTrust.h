#pragma once
#import <Foundation/Foundation.h>
#include <CommonCrypto/CommonDigest.h>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/xattr.h>
#include <unistd.h>

namespace eptrust {
#if TARGET_OS_OSX
using StaticCode = SecStaticCodeRef;
using Key = SecKeyRef;
using ::kSecCodeInfoIdentifier;
using ::kSecCodeInfoUnique;
#else
using StaticCode = struct __SecStaticCode *;
using Key = struct __SecKey *;
extern "C" {
int32_t SecStaticCodeCreateWithPath(CFURLRef,uint32_t,StaticCode *);
int32_t SecStaticCodeCheckValidity(StaticCode,uint32_t,void *);
int32_t SecCodeCopySigningInformation(StaticCode,uint32_t,CFDictionaryRef *);
Key SecKeyCreateWithData(CFDataRef,CFDictionaryRef,CFErrorRef *);
Boolean SecKeyVerifySignature(Key,CFStringRef,CFDataRef,CFDataRef,CFErrorRef *);
extern const CFStringRef kSecAttrKeyType,kSecAttrKeyClass,kSecAttrKeyTypeEd25519,kSecAttrKeyClassPublic;
extern const CFStringRef kSecCodeInfoIdentifier,kSecCodeInfoUnique,kSecCodeInfoFlags,kSecCodeInfoEntitlementsDict;
}
#endif
extern "C" const CFStringRef kSecKeyAlgorithmEdDSASignatureMessageCurve25519SHA512,kSecAttrKeyTypeEd25519;
constexpr char attribute[] = "local.elish.performance.authorization";
constexpr char lockPath[] = "/private/var/ngpu/hotupdate/lock";
constexpr size_t limit = 65536;
constexpr int32_t signerUntrusted = -66996;
constexpr uint32_t strict = (1u<<0)|(1u<<3)|(1u<<4)|(1u<<7);

inline NSString *hex(NSData *data) {
    static const char digits[] = "0123456789abcdef";
    if (!data.length || data.length > 32) return nil;
    char out[64];
    auto bytes = static_cast<const uint8_t *>(data.bytes);
    for (NSUInteger i=0;i<data.length;++i) {
        out[2*i] = digits[bytes[i]>>4];
        out[2*i+1] = digits[bytes[i]&15];
    }
    return [[NSString alloc] initWithBytes:out length:2*data.length encoding:NSASCIIStringEncoding];
}

inline NSString *digest(NSData *data) {
    uint8_t hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.bytes,(CC_LONG)data.length,hash);
    return hex([NSData dataWithBytes:hash length:sizeof(hash)]);
}

inline bool signature(NSData *key,NSData *data,NSData *sig) {
    if (key.length!=32 || !data.length || sig.length!=64) return false;
    NSDictionary *attrs = @{(__bridge id)kSecAttrKeyType:(__bridge id)kSecAttrKeyTypeEd25519,
                            (__bridge id)kSecAttrKeyClass:(__bridge id)kSecAttrKeyClassPublic};
    Key pub = SecKeyCreateWithData((__bridge CFDataRef)key,(__bridge CFDictionaryRef)attrs,nullptr);
    if (!pub) return false;
    bool ok = SecKeyVerifySignature(pub,kSecKeyAlgorithmEdDSASignatureMessageCurve25519SHA512,
                                    (__bridge CFDataRef)data,(__bridge CFDataRef)sig,nullptr);
    CFRelease(pub);
    return ok;
}

inline NSData *receipt(NSString *path) {
    const char *p = path.fileSystemRepresentation;
    ssize_t size = getxattr(p,attribute,nullptr,0,0,XATTR_NOFOLLOW);
    if (size<0) return nil;
    if (!size || size>ssize_t(limit)) { errno = EINVAL; return nil; }
    NSMutableData *raw = [NSMutableData dataWithLength:size];
    if (getxattr(p,attribute,raw.mutableBytes,size,0,XATTR_NOFOLLOW)!=size) { errno = EIO; return nil; }
    return raw;
}

inline bool attach(NSString *path,NSData *data) {
    return data.length && data.length<=limit &&
        !setxattr(path.fileSystemRepresentation,attribute,data.bytes,data.length,0,XATTR_NOFOLLOW) &&
        [receipt(path) isEqual:data];
}

inline NSDictionary *manifest(NSData *raw,NSData *key) {
    if (!raw.length || raw.length>limit) return nil;
    id record = [NSPropertyListSerialization propertyListWithData:raw options:0 format:nil error:nil];
    if (![record isKindOfClass:NSDictionary.class] || ![record[@"manifest"] isKindOfClass:NSData.class] ||
        ![record[@"signature"] isKindOfClass:NSData.class] || !signature(key,record[@"manifest"],record[@"signature"])) return nil;
    id m = [NSJSONSerialization JSONObjectWithData:record[@"manifest"] options:0 error:nil];
    if (![m isKindOfClass:NSDictionary.class] || ![m[@"key_id"] isEqual:digest(key)] ||
        (![m[@"format"] isEqual:@"elish-hotupdate/1"] && ![m[@"format"] isEqual:@"elish-factory/1"]) ||
        ![m[@"component"] isEqual:@"elish-performance-app"] || ![m[@"artifact_root"] isEqual:@"ElishPerformance.app"] ||
        ![m[@"version"] isKindOfClass:NSString.class] || ![m[@"version"] length] ||
        ![m[@"build"] isKindOfClass:NSString.class] || ![m[@"build"] length] ||
        ![m[@"files"] isKindOfClass:NSArray.class] || ![m[@"code_objects"] isKindOfClass:NSArray.class] ||
        [m[@"code_objects"] count]!=1) return nil;
    return m;
}

inline NSDictionary *signing(NSString *path,bool directory,int32_t &status) {
    NSURL *url = [NSURL fileURLWithPath:path isDirectory:directory];
    StaticCode code = nullptr;
    status = SecStaticCodeCreateWithPath((__bridge CFURLRef)url,0,&code);
    if (status || !code) return nil;
    status = SecStaticCodeCheckValidity(code,strict,nullptr);
    CFDictionaryRef info = nullptr;
    // iPadOS 在验证代码页和资源后单独报告签发者信任。此时必须另行验证所有者签名或服务摘要。
    if (!status || status==signerUntrusted) {
        int32_t rc = SecCodeCopySigningInformation(code,3,&info);
        if (rc) status = rc;
    }
    CFRelease(code);
    NSDictionary *result = CFBridgingRelease(info);
    if (status && (status!=signerUntrusted || !([result[(__bridge id)kSecCodeInfoFlags] unsignedIntValue]&2))) return nil;
    return result;
}

inline NSData *read(NSString *path,mode_t mode,off_t maximum) {
    const char *p = path.fileSystemRepresentation;
    int fd = open(p,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    if (fd<0) return nil;
    NSFileHandle *handle = [[NSFileHandle alloc] initWithFileDescriptor:fd closeOnDealloc:YES];
    struct stat st = {},end = {};
    char resolved[PATH_MAX];
    if (fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_uid || st.st_nlink!=1 || (st.st_mode&07777)!=mode ||
        st.st_size<=0 || st.st_size>maximum || fcntl(fd,F_GETPATH,resolved) || strcmp(resolved,p)) return nil;
    NSData *data = [handle readDataUpToLength:st.st_size error:nil];
    if (data.length!=NSUInteger(st.st_size) || lstat(p,&end) || st.st_dev!=end.st_dev || st.st_ino!=end.st_ino ||
        st.st_size!=end.st_size || memcmp(&st.st_ctimespec,&end.st_ctimespec,sizeof(timespec)) ||
        memcmp(&st.st_mtimespec,&end.st_mtimespec,sizeof(timespec))) return nil;
    return data;
}

inline NSData *validate(NSString *path,NSDictionary *record,NSDictionary *info,NSDictionary *grants) {
    if (!record || !info || ![grants isKindOfClass:NSDictionary.class]) return nil;
    for (NSString *dir in @[path,[path stringByAppendingPathComponent:@"_CodeSignature"]]) {
        struct stat st = {};
        if (lstat(dir.fileSystemRepresentation,&st) || !S_ISDIR(st.st_mode) || st.st_uid || (st.st_mode&07777)!=0755) return nil;
    }
    NSData *cd = info[(__bridge id)kSecCodeInfoUnique];
    NSString *identifier = info[(__bridge id)kSecCodeInfoIdentifier];
    if (![identifier isEqual:@"local.elish.Performance"] || ![cd isKindOfClass:NSData.class] || cd.length!=20 ||
        ![info[(__bridge id)kSecCodeInfoEntitlementsDict] isEqual:grants]) return nil;
    NSDictionary *object = @{@"path":@"ElishPerformance.app",@"kind":@"bundle",@"identifier":identifier,@"cdhash":hex(cd)};
    if (![record[@"code_objects"] isEqual:@[object]]) return nil;
    NSDictionary *files = @{@"ElishPerformance":@0755,@"Info.plist":@0644,@"_CodeSignature/CodeResources":@0644,
                             @"Icon-76@2x~ipad.png":@0644,@"Icon-83.5@2x~ipad.png":@0644};
    NSMutableSet *remaining = [NSMutableSet setWithArray:files.allKeys];
    for (NSDictionary *row in record[@"files"]) {
        if (![row isKindOfClass:NSDictionary.class] || ![row[@"path"] isKindOfClass:NSString.class] ||
            ![row[@"path"] hasPrefix:@"ElishPerformance.app/"]) return nil;
        NSString *name = [row[@"path"] substringFromIndex:@"ElishPerformance.app/".length];
        if (![remaining containsObject:name] || ![files[name] isEqual:row[@"mode"]]) return nil;
        [remaining removeObject:name];
        NSData *bytes = read([path stringByAppendingPathComponent:name],[files[name] intValue],4*1024*1024);
        if (!bytes || ![row[@"sha256"] isEqual:digest(bytes)] || ![row[@"bytes"] isEqual:@(bytes.length)]) return nil;
        if ([name isEqual:@"Info.plist"]) {
            id plist = [NSPropertyListSerialization propertyListWithData:bytes options:0 format:nil error:nil];
            if (![plist isKindOfClass:NSDictionary.class] || ![plist[@"CFBundleIdentifier"] isEqual:identifier] ||
                ![plist[@"CFBundleExecutable"] isEqual:@"ElishPerformance"] || ![plist[@"CFBundleVersion"] isEqual:record[@"build"]] ||
                ![plist[@"CFBundleShortVersionString"] isEqual:record[@"version"]]) return nil;
        }
    }
    return remaining.count ? nil : cd;
}

#ifdef EP_SIGNED_GRANTS
inline NSDictionary *grants() {
    static const uint8_t data[] = {EP_SIGNED_GRANTS};
    static NSDictionary *value = [NSPropertyListSerialization propertyListWithData:
        [NSData dataWithBytes:data length:sizeof(data)] options:0 format:nil error:nil];
    return value;
}
#endif

#ifdef EP_OWNER_KEY
inline NSDictionary *verify(NSString *path,NSData *raw) {
    static const uint8_t owner[] = {EP_OWNER_KEY};
    NSDictionary *record = manifest(raw,[NSData dataWithBytes:owner length:sizeof(owner)]);
    if (!record) return nil;
    int32_t status;
    NSDictionary *info = signing(path,true,status);
    return validate(path,record,info,grants()) ? record : nil;
}
#endif
}
