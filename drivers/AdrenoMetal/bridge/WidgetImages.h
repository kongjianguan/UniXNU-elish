#pragma once

#import <UIKit/UIImage.h>
#include <notify.h>

namespace WidgetImages {

using ReadSnapshot = UIImage *(*)(id, SEL, NSURL *);
static NSCache<NSArray *, UIImage *> *cache;
static uint64_t epoch;
static int lockToken;
static os_log_t hits, reads, prepared;

static bool unlocked() {
    uint64_t locked = 1;
    return notify_get_state(lockToken, &locked) == NOTIFY_STATUS_OK && !locked;
}

static void clearImages() {
    ++epoch;
    [cache removeAllObjects];
}

static NSArray *imageKey(NSURL *url) {
    if (![url isKindOfClass:NSURL.class] || !url.isFileURL) return nil;
    const char *path = url.fileSystemRepresentation;
    if (!path) return nil;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0) return nil;
    struct stat info{};
    bool valid = fstat(fd, &info) == 0 && S_ISREG(info.st_mode) && info.st_size > 0;
    close(fd);
    if (!valid) return nil;
    return @[url.path, @(info.st_dev), @(info.st_ino), @(info.st_size),
             @(info.st_mtimespec.tv_sec), @(info.st_mtimespec.tv_nsec),
             @(info.st_ctimespec.tv_sec), @(info.st_ctimespec.tv_nsec)];
}

static void install() {
    Class host = objc_lookUpClass("CHUISWidgetHostViewController");
    SEL selector = sel_registerName("_snapshotImageFromURL:");
    Method method = class_getInstanceMethod(host, selector);
    if (!method || method_getNumberOfArguments(method) != 3) return;
    char result[16]{}, argument[16]{};
    method_getReturnType(method, result, sizeof(result));
    method_getArgumentType(method, 2, argument, sizeof(argument));
    if (result[0] != '@' || argument[0] != '@') return;
    if (notify_register_dispatch("com.apple.springboard.lockstate", &lockToken, dispatch_get_main_queue(),
                                 ^(int) { clearImages(); }) != NOTIFY_STATUS_OK) return;

    hits = os_log_create("local.elish.display", "widget-image-hit");
    reads = os_log_create("local.elish.display", "widget-image-read");
    prepared = os_log_create("local.elish.display", "widget-image-ready");
    cache = [NSCache new];
    cache.countLimit = 16;
    cache.totalCostLimit = 16 * 1024 * 1024;
    [NSNotificationCenter.defaultCenter addObserverForName:@"UIApplicationDidReceiveMemoryWarningNotification"
        object:nil queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *) { clearImages(); }];

    ReadSnapshot read = reinterpret_cast<ReadSnapshot>(method_getImplementation(method));
    IMP cachedRead = imp_implementationWithBlock(^UIImage *(id owner, NSURL *url) {
        if (!pthread_main_np() || !unlocked()) return read(owner, selector, url);
        NSArray *key = imageKey(url);
        if (!key) return read(owner, selector, url);
        UIImage *ready = [cache objectForKey:key];
        if (ready) {
            os_log(hits, "Widget snapshot");
            return ready;
        }
        const uint64_t generation = epoch;
        const uint64_t start = nowUs();
        UIImage *image = read(owner, selector, url);
        os_log(reads, "Widget image read %{public}llu us", (unsigned long long)(nowUs() - start));
        if (!image || ![image respondsToSelector:@selector(prepareForDisplayWithCompletionHandler:)])
            return image;
        [image prepareForDisplayWithCompletionHandler:^(UIImage *decoded) {
            if (!decoded.CGImage) return;
            dispatch_async(dispatch_get_main_queue(), ^{
                if (generation != epoch || !unlocked() || ![key isEqual:imageKey(url)]) return;
                size_t bytes = CGImageGetBytesPerRow(decoded.CGImage) * CGImageGetHeight(decoded.CGImage);
                if (bytes && bytes <= cache.totalCostLimit) {
                    [cache setObject:decoded forKey:key cost:bytes];
                    os_log(prepared, "Widget image ready");
                }
            });
        }];
        return image;
    });
    class_replaceMethod(host, selector, cachedRead, method_getTypeEncoding(method));
}

static void configure() {
    if (![NSBundle.mainBundle.bundleIdentifier isEqualToString:@"com.apple.springboard"]) return;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        dispatch_async(dispatch_get_main_queue(), ^{ install(); });
    });
}

}
