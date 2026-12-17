#pragma once

#import <Foundation/Foundation.h>
#import <objc/runtime.h>
#include <dispatch/dispatch.h>
#include <dlfcn.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <os/log.h>
#include <sys/attr.h>
#include <sys/stat.h>
#include <unistd.h>
#include <cerrno>
#include <climits>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

@protocol ElishStorageSizerResults <NSObject>
+ (instancetype)alloc;
- (void)setAppData:(NSDictionary *)appData;
- (void)setDiskUsed:(unsigned long long)used;
- (void)setDiskCapacity:(unsigned long long)capacity;
@end

@protocol ElishStorageAppSize <NSObject>
+ (instancetype)newWithFixedSize:(unsigned long long)fixedSize andDataSize:(unsigned long long)dataSize;
@end

@protocol ElishStorageDataManager <NSObject>
+ (NSArray *)applicationRecords;
@end

@protocol ElishStorageRecord <NSObject>
- (NSString *)bundleIdentifier;
- (BOOL)isPlaceholder;
- (NSURL *)bundleContainerURL;
- (NSURL *)dataContainerURL;
- (id)linkedParentApplication;
@end

@protocol ElishStorageGroupRecord <NSObject>
- (NSDictionary *)groupContainerURLs;
@end

typedef void (^ElishStorageUpdateHandler)(id, NSError *);

namespace StorageUsage {

static os_log_t log;
static char monitorKey;

struct VolumeSpace {
    uint64_t total = 0;
    uint64_t rawAvailable = 0;
    uint64_t available = 0;
};

struct AppEntry {
    std::vector<std::string> ids;
    uint64_t fixedSize = 0;
    uint64_t dataSize = 0;
};

struct Snapshot {
    uint64_t total = 0;
    uint64_t available = 0;
    uint64_t used = 0;
    uint64_t appTotal = 0;
    uint64_t system = 0;
    uint64_t systemData = 0;
    size_t recordCount = 0;
    size_t groupCount = 0;
    size_t pathCount = 0;
    std::vector<AppEntry> apps;
};

struct Group {
    std::vector<std::string> ids;
    std::vector<std::pair<std::string, bool>> paths;
};

using SizeOfPathFn = NSNumber *(*)(NSString *);
using SizeOfPathOptionsFn = NSNumber *(*)(NSString *, BOOL);

static bool readVolumeSpace(VolumeSpace &space) {
    struct attrlist list{};
    list.bitmapcount = ATTR_BIT_MAP_COUNT;
    list.volattr = ATTR_VOL_INFO | ATTR_VOL_SIZE | ATTR_VOL_SPACEAVAIL;
    uint8_t buffer[20]{};
    if (getattrlist("/private/var", &list, buffer, sizeof(buffer), 0) != 0) return false;
    uint32_t length = 0;
    std::memcpy(&length, buffer, sizeof(length));
    if (length != sizeof(buffer)) {
        errno = EIO;
        return false;
    }
    std::memcpy(&space.total, buffer + 4, sizeof(space.total));
    std::memcpy(&space.rawAvailable, buffer + 12, sizeof(space.rawAvailable));
    if (!(space.total > 0 && space.rawAvailable <= space.total)) {
        errno = EIO;
        return false;
    }
    NSURL *dataURL = [NSURL fileURLWithPath:@"/private/var" isDirectory:YES];
    NSNumber *important = nil;
    NSError *error = nil;
    if (![dataURL getResourceValue:&important
                            forKey:NSURLVolumeAvailableCapacityForImportantUsageKey
                             error:&error] ||
        ![important isKindOfClass:NSNumber.class]) {
        errno = EIO;
        return false;
    }
    space.available = important.unsignedLongLongValue;
    if (space.available > space.total) {
        errno = EIO;
        return false;
    }
    return true;
}

static bool readSystemUsed(uint64_t &used) {
    struct attrlist list{};
    list.bitmapcount = ATTR_BIT_MAP_COUNT;
    list.volattr = ATTR_VOL_INFO | ATTR_VOL_SPACEUSED;
    uint8_t buffer[20]{};
    if (getattrlist("/", &list, buffer, sizeof(buffer), 0) == 0) {
        uint32_t length = 0;
        std::memcpy(&length, buffer, sizeof(length));
        if (length >= sizeof(length) + sizeof(used)) {
            std::memcpy(&used, buffer + 4, sizeof(used));
            if (used > 0) return true;
        }
    }
    list.volattr = ATTR_VOL_INFO | ATTR_VOL_SIZE | ATTR_VOL_SPACEAVAIL;
    uint8_t root[20]{};
    if (getattrlist("/", &list, root, sizeof(root), 0) != 0) return false;
    uint32_t length = 0;
    std::memcpy(&length, root, sizeof(length));
    if (length != sizeof(root)) {
        errno = EIO;
        return false;
    }
    uint64_t total = 0;
    uint64_t available = 0;
    std::memcpy(&total, root + 4, sizeof(total));
    std::memcpy(&available, root + 12, sizeof(available));
    if (!(total > 0 && available <= total)) {
        errno = EIO;
        return false;
    }
    used = total - available;
    return true;
}

static bool canonicalDataPath(NSString *path, dev_t dataDevice, std::string &canonical) {
    if (!path.length) return false;
    const char *raw = path.fileSystemRepresentation;
    if (!raw) return false;
    char resolved[PATH_MAX]{};
    if (!realpath(raw, resolved)) return false;
    static constexpr char kPrefix[] = "/private/var/";
    if (std::strncmp(resolved, kPrefix, sizeof(kPrefix) - 1) != 0) return false;
    struct stat st{};
    if (stat(resolved, &st) != 0 || !S_ISDIR(st.st_mode) || st.st_dev != dataDevice) return false;
    canonical.assign(resolved);
    return true;
}

static void appendUnique(std::vector<std::string> &items, const std::string &value) {
    for (const std::string &item : items)
        if (item == value) return;
    items.push_back(value);
}

static Group &groupForKey(std::vector<Group> &groups, std::unordered_map<std::string, size_t> &index,
                          const std::string &key) {
    const auto found = index.find(key);
    if (found != index.end()) return groups[found->second];
    index.emplace(key, groups.size());
    groups.push_back(Group{});
    return groups.back();
}

static void addContainer(Group &group, NSURL *url, bool isBundle, dev_t dataDevice,
                         std::unordered_set<std::string> &seen) {
    std::string resolved;
    if (!canonicalDataPath(url.path, dataDevice, resolved)) return;
    if (!seen.insert(resolved).second) return;
    group.paths.emplace_back(std::move(resolved), isBundle);
}

static bool hasMeasuredAncestor(const std::string &path, const std::unordered_set<std::string> &allPaths) {
    size_t slash = path.size();
    while (slash > 1) {
        slash = path.rfind('/', slash - 1);
        if (slash == std::string::npos || slash == 0) break;
        if (allPaths.find(path.substr(0, slash)) != allPaths.end()) return true;
    }
    return false;
}

static void collectRecordGroups(NSArray *records, dev_t dataDevice, std::vector<Group> &groups) {
    std::unordered_map<std::string, size_t> index;
    std::unordered_map<std::string, size_t> owners;
    std::vector<std::pair<std::string, std::string>> sharedClaims;
    std::unordered_set<std::string> seen;
    for (id object in records) {
        if (![object respondsToSelector:@selector(bundleIdentifier)] ||
            ![object respondsToSelector:@selector(isPlaceholder)] ||
            ![object respondsToSelector:@selector(bundleContainerURL)] ||
            ![object respondsToSelector:@selector(dataContainerURL)]) continue;
        id<ElishStorageRecord> record = (id<ElishStorageRecord>)object;
        if (record.isPlaceholder) continue;
        NSString *bundle = record.bundleIdentifier;
        const char *bundleBytes = bundle.UTF8String;
        if (!bundleBytes || !*bundleBytes) continue;

        id parent = nil;
        if ([object respondsToSelector:@selector(linkedParentApplication)])
            parent = record.linkedParentApplication;
        NSString *parentBundle = nil;
        if (parent && [parent respondsToSelector:@selector(bundleIdentifier)])
            parentBundle = ((id<ElishStorageRecord>)parent).bundleIdentifier;
        NSString *primary = parentBundle.length ? parentBundle : bundle;
        const char *primaryBytes = primary.UTF8String;
        if (!primaryBytes || !*primaryBytes) continue;

        Group &group = groupForKey(groups, index, primaryBytes);
        const size_t groupIndex = index.find(primaryBytes)->second;
        owners[primaryBytes] = groupIndex;
        owners[bundleBytes] = groupIndex;
        appendUnique(group.ids, primaryBytes);
        appendUnique(group.ids, bundleBytes);
        if (parentBundle.length) appendUnique(group.ids, parentBundle.UTF8String);
        addContainer(group, record.bundleContainerURL, true, dataDevice, seen);
        addContainer(group, record.dataContainerURL, false, dataDevice, seen);

        if ([object respondsToSelector:@selector(groupContainerURLs)]) {
            NSDictionary *groupURLs = [(id<ElishStorageGroupRecord>)object groupContainerURLs];
            for (NSString *groupID in groupURLs) {
                if ([groupID isEqualToString:@"group.com.apple.FileProvider.LocalStorage"]) continue;
                id value = groupURLs[groupID];
                if (![value isKindOfClass:NSURL.class]) continue;
                std::string resolved;
                if (!canonicalDataPath(((NSURL *)value).path, dataDevice, resolved)) continue;
                sharedClaims.emplace_back(std::move(resolved), std::string(bundleBytes));
            }
        }

        if (parent && [parent respondsToSelector:@selector(isPlaceholder)] &&
            !((id<ElishStorageRecord>)parent).isPlaceholder) {
            if ([parent respondsToSelector:@selector(bundleContainerURL)])
                addContainer(group, ((id<ElishStorageRecord>)parent).bundleContainerURL, true, dataDevice, seen);
            if ([parent respondsToSelector:@selector(dataContainerURL)])
                addContainer(group, ((id<ElishStorageRecord>)parent).dataContainerURL, false, dataDevice, seen);
        }
    }
    std::unordered_map<std::string, std::vector<size_t>> targets;
    for (const auto &claim : sharedClaims) {
        const auto owner = owners.find(claim.second);
        if (owner == owners.end()) continue;
        std::vector<size_t> &groupTargets = targets[claim.first];
        bool present = false;
        for (size_t target : groupTargets) present = present || target == owner->second;
        if (!present) groupTargets.push_back(owner->second);
    }
    for (const auto &item : targets) {
        if (item.second.size() != 1) continue;
        Group &group = groups[item.second.front()];
        if (!seen.insert(item.first).second) continue;
        group.paths.emplace_back(item.first, false);
    }
}

static bool buildSnapshot(Snapshot &snapshot, int &errorCode) {
    errorCode = 0;
    struct stat dataStat{};
    if (stat("/private/var", &dataStat) != 0) {
        errorCode = errno ? errno : EIO;
        return false;
    }
    VolumeSpace space;
    if (!readVolumeSpace(space)) {
        errorCode = errno ? errno : EIO;
        return false;
    }
    snapshot.total = space.total;
    snapshot.available = space.available;
    snapshot.used = space.total - space.available;
    if (!readSystemUsed(snapshot.system)) {
        errorCode = errno ? errno : EIO;
        return false;
    }

    SizeOfPathFn sizeOfPath = reinterpret_cast<SizeOfPathFn>(dlsym(RTLD_DEFAULT, "STSizeOfPath"));
    SizeOfPathOptionsFn sizeOfPathOptions =
        reinterpret_cast<SizeOfPathOptionsFn>(dlsym(RTLD_DEFAULT, "STSizeOfPathWithOptions"));
    if (!sizeOfPath && !sizeOfPathOptions) {
        errorCode = ENOSYS;
        return false;
    }

    NSArray *records = nil;
    Class managerClass = objc_lookUpClass("STStorageDataManager");
    if (managerClass && class_getClassMethod(managerClass, sel_registerName("applicationRecords")))
        records = [(Class<ElishStorageDataManager>)managerClass applicationRecords];

    std::vector<Group> groups;
    collectRecordGroups(records, dataStat.st_dev, groups);
    snapshot.recordCount = records.count;
    snapshot.groupCount = groups.size();
    std::unordered_set<std::string> allPaths;
    for (const Group &group : groups)
        for (const auto &item : group.paths) allPaths.insert(item.first);

    for (const Group &group : groups) {
        if (group.ids.empty() || group.paths.empty()) continue;
        AppEntry entry;
        if (group.ids.size() > 1)
            entry.ids.assign(group.ids.begin() + 1, group.ids.end());
        else
            entry.ids = group.ids;
        uint64_t measured = 0;
        for (const auto &item : group.paths) {
            if (hasMeasuredAncestor(item.first, allPaths)) continue;
            NSString *path = [NSString stringWithUTF8String:item.first.c_str()];
            if (!path.length) continue;
            NSNumber *number = sizeOfPath ? sizeOfPath(path) : sizeOfPathOptions(path, NO);
            if (!number || ![number isKindOfClass:NSNumber.class]) {
                os_log_error(log, "storage usage: size unavailable for %{public}s", item.first.c_str());
                continue;
            }
            ++snapshot.pathCount;
            const uint64_t bytes = number.unsignedLongLongValue;
            if (item.second) entry.fixedSize += bytes;
            else entry.dataSize += bytes;
            if (bytes > UINT64_MAX - measured) {
                errorCode = EOVERFLOW;
                return false;
            }
            measured += bytes;
        }
        if (!measured) continue;
        if (measured > UINT64_MAX - snapshot.appTotal) {
            errorCode = EOVERFLOW;
            return false;
        }
        snapshot.appTotal += measured;
        snapshot.apps.push_back(std::move(entry));
    }
    if (snapshot.appTotal > snapshot.used)
        os_log_error(log, "storage usage: app bytes %{public}llu exceed data used %{public}llu",
                     (unsigned long long)snapshot.appTotal, (unsigned long long)snapshot.used);
    if (snapshot.appTotal > snapshot.used || snapshot.system > snapshot.used - snapshot.appTotal) {
        os_log_error(log, "storage usage: categories %{public}llu exceed data used %{public}llu",
                     (unsigned long long)(snapshot.appTotal + snapshot.system),
                     (unsigned long long)snapshot.used);
        snapshot.systemData = 0;
    } else {
        snapshot.systemData = snapshot.used - snapshot.appTotal - snapshot.system;
    }
    return true;
}

static id makeResults(const Snapshot &snapshot) {
    Class<ElishStorageSizerResults> resultsClass =
        (Class<ElishStorageSizerResults>)objc_lookUpClass("SAAppSizerResults");
    Class<ElishStorageAppSize> sizeClass = (Class<ElishStorageAppSize>)objc_lookUpClass("SAAppSize");
    if (!resultsClass || !sizeClass) return nil;
    id<ElishStorageSizerResults> results = [[resultsClass alloc] init];
    if (!results) return nil;
    NSMutableDictionary *appData = [NSMutableDictionary dictionaryWithCapacity:snapshot.apps.size() + 2];
    for (const AppEntry &entry : snapshot.apps) {
        NSMutableArray<NSString *> *ids = [NSMutableArray arrayWithCapacity:entry.ids.size()];
        for (const std::string &identifier : entry.ids) {
            NSString *value = [NSString stringWithUTF8String:identifier.c_str()];
            if (value.length) [ids addObject:value];
        }
        if (!ids.count) continue;
        id<ElishStorageAppSize> size = [sizeClass newWithFixedSize:entry.fixedSize andDataSize:entry.dataSize];
        if (size) [appData setObject:size forKey:[NSSet setWithArray:ids]];
    }
    id<ElishStorageAppSize> system = [sizeClass newWithFixedSize:0 andDataSize:snapshot.system];
    if (!system) return nil;
    [appData setObject:system forKey:[NSSet setWithObject:@"com.apple.fakeapp.System"]];
    id<ElishStorageAppSize> systemData = [sizeClass newWithFixedSize:0 andDataSize:snapshot.systemData];
    if (!systemData) return nil;
    [appData setObject:systemData forKey:[NSSet setWithObject:@"com.apple.fakeapp.SystemData"]];
    [results setAppData:appData];
    [results setDiskUsed:snapshot.used];
    [results setDiskCapacity:snapshot.total];
    return results;
}

static uint64_t snapshotFingerprint(const Snapshot &snapshot) {
    uint64_t hash = 1469598103934665603ULL;
    auto mix = [&hash](uint64_t value) {
        for (unsigned index = 0; index < sizeof(value); ++index) {
            hash ^= (value >> (index * 8)) & 0xff;
            hash *= 1099511628211ULL;
        }
    };
    mix(snapshot.total);
    mix(snapshot.available);
    mix(snapshot.used);
    mix(snapshot.appTotal);
    mix(snapshot.system);
    mix(snapshot.systemData);
    mix(snapshot.recordCount);
    mix(snapshot.groupCount);
    mix(snapshot.pathCount);
    for (const AppEntry &entry : snapshot.apps) {
        mix(entry.fixedSize);
        mix(entry.dataSize);
    }
    return hash;
}

static NSString *exportedNotificationName(const char *symbol) {
    void *address = dlsym(RTLD_DEFAULT, symbol);
    if (!address) return nil;
    NSString *__unsafe_unretained *slot = reinterpret_cast<NSString *__unsafe_unretained *>(address);
    return slot ? *slot : nil;
}

static const char *const kNotificationSymbols[] = {
    "STNotifyAppSizesChanged",
    "STStoragePurgeableChangedNotification",
    "STStorageUsageChangedNotification",
    "STStorageAppsUpdatedNotification",
};

}

@interface ElishStorageUsageMonitor : NSObject {
    ElishStorageUpdateHandler _updateHandler;
    dispatch_queue_t _queue;
    dispatch_source_t _timer;
    uint64_t _generation;
    uint64_t _lastFingerprint;
    BOOL _monitoring;
    BOOL _running;
    BOOL _pending;
    BOOL _hasLoggedSnapshot;
}
- (void)startWithHandler:(ElishStorageUpdateHandler)handler;
- (void)stop;
- (void)refresh;
- (void)startRefreshTimer;
@end

@implementation ElishStorageUsageMonitor

- (instancetype)init {
    if ((self = [super init])) _queue = dispatch_queue_create("local.elish.storage.usage", DISPATCH_QUEUE_SERIAL);
    return self;
}

- (void)dealloc {
    @synchronized (self) {
        if (_timer) {
            dispatch_source_cancel(_timer);
            _timer = nil;
        }
    }
    [[NSNotificationCenter defaultCenter] removeObserver:self];
}

- (void)registerNotifications {
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    [center removeObserver:self];
    for (const char *symbol : StorageUsage::kNotificationSymbols) {
        NSString *name = StorageUsage::exportedNotificationName(symbol);
        if (name.length) [center addObserver:self selector:@selector(notificationReceived:) name:name object:nil];
    }
}

- (void)notificationReceived:(NSNotification *)notification {
    (void)notification;
    [self refresh];
}

- (void)startWithHandler:(ElishStorageUpdateHandler)handler {
    @synchronized (self) {
        _updateHandler = handler;
        _monitoring = YES;
        _pending = NO;
        _hasLoggedSnapshot = NO;
        ++_generation;
    }
    [self registerNotifications];
    [self startRefreshTimer];
    [self refresh];
}

- (void)startRefreshTimer {
    @synchronized (self) {
        if (!_monitoring || _timer) return;
        dispatch_source_t timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, _queue);
        if (!timer) return;
        __weak ElishStorageUsageMonitor *weak = self;
        dispatch_source_set_timer(timer, dispatch_time(DISPATCH_TIME_NOW, 4 * NSEC_PER_SEC),
                                  4 * NSEC_PER_SEC, 500 * NSEC_PER_MSEC);
        dispatch_source_set_event_handler(timer, ^{ [weak refresh]; });
        _timer = timer;
        dispatch_resume(timer);
    }
}

- (void)stop {
    @synchronized (self) {
        _monitoring = NO;
        _pending = NO;
        ++_generation;
        _updateHandler = nil;
        if (_timer) {
            dispatch_source_cancel(_timer);
            _timer = nil;
        }
    }
    [[NSNotificationCenter defaultCenter] removeObserver:self];
}

- (void)refresh {
    BOOL schedule = NO;
    @synchronized (self) {
        if (!_monitoring) return;
        _pending = YES;
        if (!_running) {
            _running = YES;
            schedule = YES;
        }
    }
    if (schedule) dispatch_async(_queue, ^{ [self drain]; });
}

- (void)drain {
    while (YES) {
        uint64_t ticket = 0;
        @synchronized (self) {
            if (!_monitoring || !_pending) {
                _running = NO;
                return;
            }
            _pending = NO;
            ticket = _generation;
        }
        StorageUsage::Snapshot snapshot;
        int errorCode = 0;
        id results = nil;
        @autoreleasepool {
            if (StorageUsage::buildSnapshot(snapshot, errorCode)) {
                results = StorageUsage::makeResults(snapshot);
                if (!results && !errorCode) errorCode = EIO;
            }
        }
        if (!results) {
            os_log_error(StorageUsage::log, "storage usage snapshot failed error=%{public}d", errorCode);
        } else {
            const uint64_t fingerprint = StorageUsage::snapshotFingerprint(snapshot);
            BOOL shouldLog = NO;
            @synchronized (self) {
                if (_monitoring && _generation == ticket && (!_hasLoggedSnapshot || _lastFingerprint != fingerprint)) {
                    _hasLoggedSnapshot = YES;
                    _lastFingerprint = fingerprint;
                    shouldLog = YES;
                }
            }
            if (shouldLog) {
                os_log(StorageUsage::log,
                       "storage usage snapshot total=%{public}llu available=%{public}llu used=%{public}llu "
                       "system=%{public}llu apps=%{public}llu systemData=%{public}llu appCount=%{public}llu "
                       "records=%{public}llu groups=%{public}llu paths=%{public}llu",
                       (unsigned long long)snapshot.total, (unsigned long long)snapshot.available,
                       (unsigned long long)snapshot.used, (unsigned long long)snapshot.system,
                       (unsigned long long)snapshot.appTotal, (unsigned long long)snapshot.systemData,
                       (unsigned long long)snapshot.apps.size(), (unsigned long long)snapshot.recordCount,
                       (unsigned long long)snapshot.groupCount, (unsigned long long)snapshot.pathCount);
            }
        }
        dispatch_async(dispatch_get_main_queue(), ^{
            ElishStorageUpdateHandler handler = nil;
            @synchronized (self) {
                if (_monitoring && _generation == ticket) handler = _updateHandler;
            }
            if (!handler) return;
            if (results) handler(results, nil);
            else handler(nil, [NSError errorWithDomain:NSPOSIXErrorDomain code:errorCode userInfo:nil]);
        });
    }
}

@end

namespace StorageUsage {

static ElishStorageUsageMonitor *monitorFor(id owner, BOOL create) {
    ElishStorageUsageMonitor *monitor = objc_getAssociatedObject(owner, &monitorKey);
    if (!monitor && create) {
        monitor = [[ElishStorageUsageMonitor alloc] init];
        objc_setAssociatedObject(owner, &monitorKey, monitor, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    return monitor;
}

static void startObserving(id owner, SEL, ElishStorageUpdateHandler handler) {
    if (!handler) return;
    [monitorFor(owner, YES) startWithHandler:handler];
}

static void stopObserving(id owner, SEL) {
    [monitorFor(owner, NO) stop];
}

static void refreshUpdate(id owner, SEL, id notification) {
    (void)notification;
    [monitorFor(owner, NO) refresh];
}

static bool voidMethod(Method method, unsigned argumentCount) {
    if (!method || method_getNumberOfArguments(method) != argumentCount) return false;
    char type[8]{};
    method_getReturnType(method, type, sizeof(type));
    return type[0] == 'v';
}

static void installIfReady() {
    Class sizer = objc_lookUpClass("SAAppSizer");
    Class wrapper = objc_lookUpClass("StorageDataAppsWrapper");
    if (!sizer || !wrapper || !objc_lookUpClass("SAAppSize") || !objc_lookUpClass("SAAppSizerResults")) return;
    SEL startSelector = sel_registerName("startObservingWithUpdateHandler:");
    SEL stopSelector = sel_registerName("stopObserving");
    SEL updateSelector = sel_registerName("updateApps:");
    Method sizerStart = class_getInstanceMethod(sizer, startSelector);
    Method sizerStop = class_getInstanceMethod(sizer, stopSelector);
    Method wrapperStart = class_getInstanceMethod(wrapper, startSelector);
    Method wrapperStop = class_getInstanceMethod(wrapper, stopSelector);
    if (!voidMethod(sizerStart, 3) || !voidMethod(sizerStop, 2) ||
        !voidMethod(wrapperStart, 3) || !voidMethod(wrapperStop, 2)) return;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        class_replaceMethod(sizer, startSelector, reinterpret_cast<IMP>(startObserving), method_getTypeEncoding(sizerStart));
        class_replaceMethod(sizer, stopSelector, reinterpret_cast<IMP>(stopObserving), method_getTypeEncoding(sizerStop));
        class_replaceMethod(wrapper, startSelector, reinterpret_cast<IMP>(startObserving), method_getTypeEncoding(wrapperStart));
        class_replaceMethod(wrapper, stopSelector, reinterpret_cast<IMP>(stopObserving), method_getTypeEncoding(wrapperStop));
        Method wrapperUpdate = class_getInstanceMethod(wrapper, updateSelector);
        if (voidMethod(wrapperUpdate, 3))
            class_replaceMethod(wrapper, updateSelector, reinterpret_cast<IMP>(refreshUpdate),
                                method_getTypeEncoding(wrapperUpdate));
        os_log(log, "storage usage hook installed pid=%{public}d", getpid());
    });
}

static void imageAdded(const mach_header *header, intptr_t) {
    Dl_info info{};
    if (!dladdr(reinterpret_cast<const void *>(header), &info) || !info.dli_fname) return;
    if (!std::strstr(info.dli_fname, "StorageSettingsUI.bundle") &&
        !std::strstr(info.dli_fname, "SpaceAttribution.framework") &&
        !std::strstr(info.dli_fname, "StorageData.framework")) return;
    installIfReady();
}

static void configure() {
    const char *process = getprogname();
    if (!process || std::strcmp(process, "Preferences") != 0) return;
    NSString *bundle = NSBundle.mainBundle.bundleIdentifier;
    if (![bundle isEqualToString:@"com.apple.Preferences"]) return;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        log = os_log_create("local.elish.storage", "usage");
        installIfReady();
        _dyld_register_func_for_add_image(imageAdded);
    });
}

}
