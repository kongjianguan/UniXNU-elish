static NSDictionary *volumeInfo(NSString *path)
{
    struct statfs fs{};
    if (statfs(path.fileSystemRepresentation, &fs) != 0) return @{@"error":@(errno)};
    NSMutableDictionary *item = [@{
        @"filesystem":@(fs.f_fstypename), @"mount":@(fs.f_mntonname), @"device":@(fs.f_mntfromname),
        @"block_size":@(fs.f_bsize), @"blocks":@(fs.f_blocks), @"free_blocks":@(fs.f_bfree),
        @"available_blocks":@(fs.f_bavail), @"readonly":@((fs.f_flags & MNT_RDONLY) != 0)
    } mutableCopy];
    struct attrlist query{};
    query.bitmapcount = ATTR_BIT_MAP_COUNT;
    query.volattr = ATTR_VOL_INFO | ATTR_VOL_SIZE | ATTR_VOL_SPACEAVAIL;
    struct __attribute__((packed)) {
        uint32_t length;
        off_t size;
        off_t available;
    } attrs{};
    if (getattrlist(path.fileSystemRepresentation, &query, &attrs, sizeof(attrs), 0)) {
        item[@"volume_error"] = @(errno);
    } else if (attrs.length == sizeof(attrs)) {
        item[@"volume_size"] = @(attrs.size);
        item[@"volume_available"] = @(attrs.available);
    } else {
        item[@"volume_error"] = @(EOVERFLOW);
    }
    NSError *error = nil;
    NSDictionary *attributes = [NSFileManager.defaultManager attributesOfFileSystemForPath:path error:&error];
    if (attributes) {
        item[@"size"] = attributes[NSFileSystemSize];
        item[@"free"] = attributes[NSFileSystemFreeSize];
    } else {
        item[@"attributes_error"] = @(error.code);
    }
    NSURL *url = [NSURL fileURLWithPath:path isDirectory:YES];
    for (NSURLResourceKey key in @[NSURLVolumeTotalCapacityKey, NSURLVolumeAvailableCapacityKey,
                                   NSURLVolumeAvailableCapacityForImportantUsageKey,
                                   NSURLVolumeAvailableCapacityForOpportunisticUsageKey]) {
        NSNumber *value = nil;
        if ([url getResourceValue:&value forKey:key error:&error] && value) item[key] = value;
        else item[key] = NSNull.null;
    }
    return item;
}

static Result storageInfo()
{
    NSMutableDictionary *volumes = [NSMutableDictionary dictionary];
    for (NSString *path in @[@"/", @"/private/var", @"/private/var/mobile", @"/private/var/mobile/Media",
                             @"/private/var/containers", @"/private/var/db", @"/System/Volumes/Data",
                             @"/private/preboot", @"/System", @"/mnt4"]) {
        volumes[path] = volumeInfo(path);
    }
    NSMutableArray *media = [NSMutableArray array];
    io_iterator_t iterator = IO_OBJECT_NULL;
    const kern_return_t status = IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching("IOMedia"), &iterator);
    if (status == KERN_SUCCESS) {
        while (io_object_t service = IOIteratorNext(iterator)) {
            NSMutableDictionary *device = [NSMutableDictionary dictionary];
            for (NSString *key in @[@"BSD Name", @"Size", @"Preferred Block Size", @"Whole", @"Writable", @"Leaf"]) {
                id value = CFBridgingRelease(IORegistryEntryCreateCFProperty(service, (__bridge CFStringRef)key,
                                                                            kCFAllocatorDefault, 0));
                if ([value isKindOfClass:NSString.class] || [value isKindOfClass:NSNumber.class]) device[key] = value;
            }
            [media addObject:device];
            IOObjectRelease(service);
        }
        IOObjectRelease(iterator);
    }
    NSDictionary *policy = [NSDictionary dictionaryWithContentsOfFile:@"/private/var/db/com.apple.xpc.launchd/disabled.plist"];
    NSMutableDictionary *jobs = [NSMutableDictionary dictionary];
    for (NSString *name in @[@"storagedatad", @"storagekitd"]) {
        NSString *path = [@"/usr/libexec" stringByAppendingPathComponent:name];
        NSString *label = [@"com.apple." stringByAppendingString:name];
        int error = access(path.fileSystemRepresentation, X_OK) ? errno : 0;
        jobs[name] = @{@"executable_error":@(error), @"disabled":policy[label] ?: NSNull.null};
    }
    NSDictionary *info = @{@"volumes":volumes, @"media":media, @"media_status":@(status),
                            @"service_policy_read":@(policy != nil), @"services":jobs,
                            @"uptime_us":@(clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1000)};
    NSData *json = [NSJSONSerialization dataWithJSONObject:info options:NSJSONWritingSortedKeys error:nullptr];
    if (!json) return failure(EIO, "storage information");
    return {0, std::string(static_cast<const char *>(json.bytes), json.length)};
}

static Result storageCheck(std::string_view action)
{
    static std::mutex lock;
    static int held = -1;
    static uint64_t generation = 0;
    std::lock_guard<std::mutex> guard(lock);
    if (action == "release") {
        if (held < 0) return failure(ENOENT, "storage check");
        int fd = held;
        held = -1;
        if (close(fd)) return failure(errno, "storage release");
        return {0, "released"};
    }
    if (action != "allocate") return failure(EINVAL, "storage-check allocate|release");
    if (held >= 0) return failure(EBUSY, "storage check");
    struct statfs volume{};
    if (statfs("/private/var/db", &volume)) return failure(errno, "storage free space");
    if (uint64_t(volume.f_bavail) * volume.f_bsize < (2ULL << 30)) return failure(ENOSPC, "storage check");
    // 文件立即解除目录关联，最后一个描述符关闭时自动回收。
    char name[] = "/private/var/db/elish-storage-XXXXXX";
    Descriptor file(mkstemp(name));
    if (!file) return failure(errno, "storage create");
    if (unlink(name)) return failure(errno, "storage unlink");
    constexpr size_t bytes = 256ULL << 20;
    std::vector<unsigned char> buffer(1 << 20);
    for (size_t written = 0; written < bytes; written += buffer.size()) {
        arc4random_buf(buffer.data(), buffer.size());
        size_t offset = 0;
        while (offset < buffer.size()) {
            const ssize_t n = write(file.get(), buffer.data() + offset, buffer.size() - offset);
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) return failure(n ? errno : EIO, "storage write");
            offset += static_cast<size_t>(n);
        }
    }
    struct stat info{};
    if (fsync(file.get()) || fstat(file.get(), &info)) return failure(errno, "storage sync");
    if (info.st_size != static_cast<off_t>(bytes)) return failure(EIO, "storage file size");
    held = fcntl(file.get(), F_DUPFD_CLOEXEC, 0);
    if (held < 0) return failure(errno, "storage hold");
    const uint64_t serial = ++generation;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 180 * NSEC_PER_SEC), dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        std::lock_guard<std::mutex> cleanup(lock);
        if (generation == serial && held >= 0) {
            close(held);
            held = -1;
        }
    });
    return {0, "bytes=" + std::to_string(info.st_size) + " allocated=" + std::to_string(info.st_blocks * 512LL)};
}

Result applicationDetails(NSString *identifier)
{
    if (!getLSWorkspace()) return failure(ENOENT, "LSApplicationWorkspace");
    Class cls = NSClassFromString(@"LSApplicationProxy");
    id app = message<id>(cls, "applicationProxyForIdentifier:", identifier);
    NSURL *url = message<NSURL *>(app, "bundleURL");
    if (!url.path.length) return failure(ENOENT, "application");
    NSURL *data = message<NSURL *>(app, "dataContainerURL");
    if (!data && [identifier isEqual:@"com.bilibili.star"]) {
        static void *mcm = dlopen("/System/Library/PrivateFrameworks/MobileContainerManager.framework/MobileContainerManager",RTLD_LAZY);
        Class storage = mcm ? NSClassFromString(@"MCMAppDataContainer") : Nil;
        if ([storage respondsToSelector:@selector(containerWithIdentifier:createIfNecessary:existed:error:)]) {
            BOOL existed = NO;
            id<ElishContainer> item = [(Class<ElishContainer>)storage containerWithIdentifier:identifier
                createIfNecessary:NO existed:&existed error:nil];
            data = item.url;
        }
    }
    NSDictionary *plist = [NSDictionary dictionaryWithContentsOfURL:[url URLByAppendingPathComponent:@"Info.plist"]];
    if (![plist[@"CFBundleIdentifier"] isEqual:identifier]) return failure(EINVAL, "bundle identifier");
    NSString *classic = @"com.apple.springboard.disablecompatibilitymode.forever";
    NSNumber *flag = message<NSNumber *>(app, "entitlementValueForKey:ofClass:", classic, NSNumber.class);
    NSDictionary *fields = @{
        @"identifier":identifier, @"path":url.path, @"container":data.path ?: NSNull.null,
        @"sdk":[message<id>(app, "sdkVersion") description] ?: NSNull.null,
        @"family":[message<id>(app, "deviceFamily") description] ?: NSNull.null,
        @"disablesClassicMode":flag ?: NSNull.null, @"version":plist[@"CFBundleShortVersionString"] ?: NSNull.null,
        @"build":plist[@"CFBundleVersion"] ?: NSNull.null, @"executable":plist[@"CFBundleExecutable"] ?: NSNull.null
    };
    NSData *json = [NSJSONSerialization dataWithJSONObject:fields options:NSJSONWritingSortedKeys error:nullptr];
    if (!json) return failure(EIO, "application metadata");
    return {0, std::string(static_cast<const char *>(json.bytes), json.length)};
}

Result fileDigest(const char *path)
{
    Descriptor fd(open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC));
    if (!fd) return failure(errno, "digest open");
    struct stat before = {}, after = {};
    if (fstat(fd.get(), &before)) return failure(errno, "digest stat");
    const std::string_view name(path);
    constexpr std::string_view prefix = "/private/var/ngpu/install-";
    const bool package = name.size() == prefix.size() + 68 && name.substr(0, prefix.size()) == prefix &&
        name.substr(name.size() - 4) == ".ipa" && name.substr(prefix.size(), 64).find_first_not_of("0123456789abcdef") == std::string_view::npos &&
        before.st_uid == 0 && !(before.st_mode & 0022) && before.st_nlink == 1;
    if (!S_ISREG(before.st_mode) || before.st_size > (package ? 8LL : 1LL) * 1024 * 1024 * 1024)
        return failure(EINVAL, "digest file");
    CC_SHA256_CTX ctx;
    CC_SHA256_Init(&ctx);
    std::vector<unsigned char> bytes(65536);
    off_t total = 0;
    while (total < before.st_size) {
        ssize_t n = read(fd.get(), bytes.data(), bytes.size());
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return failure(n ? errno : EIO, "digest read");
        total += n;
        CC_SHA256_Update(&ctx, bytes.data(), static_cast<CC_LONG>(n));
    }
    if (fstat(fd.get(), &after) || total != before.st_size || after.st_size != total ||
        before.st_ctimespec.tv_sec != after.st_ctimespec.tv_sec || before.st_ctimespec.tv_nsec != after.st_ctimespec.tv_nsec)
        return failure(ESTALE, "digest changed");
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(hash, &ctx);
    char hex[2 * sizeof(hash) + 1];
    for (size_t i = 0; i < sizeof(hash); ++i) snprintf(hex + 2 * i, 3, "%02x", hash[i]);
    return {0, hex};
}

#ifdef ELISH_MONITOR_SHA
Result nativeGameDisplay(NSString *name)
{
    if (![name isEqual:name.lastPathComponent] || ![name.pathExtension isEqual:@"app"])
        return failure(EINVAL, "game name");
    NSString *container = @"/private/var/containers/Bundle/Application/FE2A8098-4129-57FD-A19C-7096C2991C8F";
    NSString *path = [container stringByAppendingPathComponent:name];
    NSString *identifier = @"com.bilibili.star";
    NSString *exe = name.stringByDeletingPathExtension;
    NSDictionary *info = [NSDictionary dictionaryWithContentsOfFile:[path stringByAppendingPathComponent:@"Info.plist"]];
    if (![info[@"CFBundleIdentifier"] isEqual:identifier] || ![info[@"CFBundleExecutable"] isEqual:exe] ||
        ![info[@"CFBundleVersion"] isEqual:@"32"] || ![info[@"CFBundleShortVersionString"] isEqual:@"10.1.3"])
        return failure(EINVAL, "game release");
    if (!getLSWorkspace()) return failure(ENOENT, "LSApplicationWorkspace");
    NSString *live = [path stringByAppendingPathComponent:exe];
    const char *staged = "/private/var/ngpu/updates/native-display";
    const char *native = "15ae80b30d445102e019b3c42d1601fcbc0ee13c8a7934984291889743df4e2c";
    auto current = fileDigest(live.fileSystemRepresentation);
    bool changed = current.body != native;
    if (changed && (current.body != "08380d4b44b72698fd9a5b1be6f634128ec0296ce0b6e58377cf6a74f7fa531d" ||
                    fileDigest(staged).body != native)) return failure(EAUTH, "game display signature");
    static void *mcm = dlopen("/System/Library/PrivateFrameworks/MobileContainerManager.framework/MobileContainerManager", RTLD_LAZY);
    Class<ElishContainer> storage = mcm ? NSClassFromString(@"MCMAppDataContainer") : Nil;
    BOOL existed = NO;
    id<ElishContainer> data = [storage containerWithIdentifier:identifier createIfNecessary:NO existed:&existed error:nil];
    if (!data.url.path.length) return failure(ENOENT, "game data");
    if (changed && renamex_np(live.fileSystemRepresentation, staged, RENAME_SWAP)) return failure(errno, "display update");
    NSDictionary *grants = @{@"application-identifier":identifier, @"com.apple.security.ts.opengl-or-metal":@YES,
                             @"com.apple.springboard.disablecompatibilitymode.forever":@YES};
    NSDictionary *registration = @{@"ApplicationType":@"User", @"CFBundleIdentifier":identifier,
        @"CodeInfoIdentifier":identifier, @"CompatibilityState":@0, @"IsDeletable":@YES, @"Path":path,
        @"Container":data.url.path, @"BundleContainer":container, @"Entitlements":grants, @"IsContainerized":@YES,
        @"SequenceNumber":@0, @"IsDemotedPlaceholder":@NO, @"LSInstallType":@1, @"_LSBundlePath":path};
    if (fileDigest(live.fileSystemRepresentation).body != native ||
        !message<BOOL>(getLSWorkspace(), "registerApplicationDictionary:", registration)) {
        if (changed && renamex_np(live.fileSystemRepresentation, staged, RENAME_SWAP))
            return failure(errno, "restore game executable");
        return failure(EIO, "register native display");
    }
    return {0, "registered native display"};
}

Result exchangeGame(NSString *name, NSString *expectedVersion)
{
    if (![name isEqual:name.lastPathComponent] || ![name.pathExtension isEqual:@"app"] ||
        (![expectedVersion isEqual:@"9.4.3"] && ![expectedVersion isEqual:@"10.1.3"]))
        return failure(EINVAL, "game build");
    NSString *live = @"/private/var/containers/Bundle/Application/FE2A8098-4129-57FD-A19C-7096C2991C8F";
    NSString *stage = @"/private/var/ngpu/updates/com.bilibili.star";
    NSString *metadata = [live stringByAppendingPathComponent:@".com.apple.mobile_container_manager.metadata.plist"];
    NSDictionary *container = [NSDictionary dictionaryWithContentsOfFile:metadata];
    if (![container[@"MCMMetadataIdentifier"] isEqual:@"com.bilibili.star"] ||
        ![container[@"MCMMetadataContentClass"] isEqual:@1]) return failure(EINVAL, "game container");
    NSString *original = [live stringByAppendingPathComponent:name];
    NSString *replacement = [stage stringByAppendingPathComponent:name];
    for (NSString *folder in @[live, stage, original, replacement]) {
        struct stat st = {};
        if (lstat(folder.fileSystemRepresentation, &st) || !S_ISDIR(st.st_mode) ||
            (st.st_uid != 33 && st.st_uid != 0) || (st.st_mode & 0002)) return failure(EPERM, "game directory");
    }
    for (NSString *folder in @[original, replacement]) {
        NSDictionary *info = [NSDictionary dictionaryWithContentsOfFile:[folder stringByAppendingPathComponent:@"Info.plist"]];
        NSString *executable = name.stringByDeletingPathExtension;
        if (![info[@"CFBundleExecutable"] isEqual:executable] || ![info[@"CFBundleIdentifier"] isEqual:@"com.bilibili.star"])
            return failure(EINVAL, "game identifier");
        bool old = [folder isEqual:original] == [expectedVersion isEqual:@"9.4.3"];
        NSString *file = [folder stringByAppendingPathComponent:executable];
        const char *sha = old ? "d1017c4f7a88dbf64a7f0915d27536141c9f3d9fb6fc232e8efde59bb65d6b0b"
                              : "08380d4b44b72698fd9a5b1be6f634128ec0296ce0b6e58377cf6a74f7fa531d";
        if (fileDigest(file.fileSystemRepresentation).body != sha) return failure(EAUTH, "game executable");
        if (!old) {
            NSString *unity = [folder stringByAppendingPathComponent:@"Frameworks/UnityFramework.framework/UnityFramework"];
            if (fileDigest(unity.fileSystemRepresentation).body != "5a0968798f48037e497db9a7cd5e4ddde7524ef8059f130fb563ef8374106af3")
                return failure(EAUTH, "UnityFramework");
        }
    }
    if (renamex_np(original.fileSystemRepresentation, replacement.fileSystemRepresentation, RENAME_SWAP))
        return failure(errno, "game exchange");
    return {0, "exchanged"};
}

[[gnu::used]] constexpr char kMonitorDigest[] = ELISH_MONITOR_SHA;

Result monitorCheck(bool memory)
{
    char path[] = "/private/var/ngpu/bin/elish-performanced";
    struct stat file = {};
    if (lstat(path, &file)) return failure(errno, "monitor stat");
    if (!S_ISREG(file.st_mode) || file.st_uid || (file.st_mode & 0022) || fileDigest(path).body != kMonitorDigest)
        return failure(EAUTH, "monitor identity");
    int ends[2];
    if (pipe(ends)) return failure(errno, "monitor pipe");
    Descriptor input(ends[0]), output(ends[1]);
    posix_spawn_file_actions_t actions;
    int error = posix_spawn_file_actions_init(&actions);
    if (error) return failure(error, "monitor actions");
    error = posix_spawn_file_actions_adddup2(&actions, output.get(), STDOUT_FILENO);
    if (!error) error = posix_spawn_file_actions_adddup2(&actions, output.get(), STDERR_FILENO);
    if (!error) error = posix_spawn_file_actions_addclose(&actions, input.get());
    if (!error) error = posix_spawn_file_actions_addclose(&actions, output.get());
    char selfCheck[] = "--self-check";
    char memoryCheck[] = "--memory-check";
    char *args[] = {path, memory ? memoryCheck : selfCheck, nullptr};
    char *environment[] = {nullptr};
    pid_t child = -1;
    if (!error) error = posix_spawn(&child, path, &actions, nullptr, args, environment);
    posix_spawn_file_actions_destroy(&actions);
    if (error) return failure(error, "monitor spawn");
    int status = 0;
    for (int attempt = 0; attempt < 120; ++attempt) {
        pid_t result = waitpid(child, &status, WNOHANG);
        if (result < 0 && errno != EINTR) return failure(errno, "monitor wait");
        if (result == child) {
            std::string body = WIFEXITED(status) ? "exit=" + std::to_string(WEXITSTATUS(status))
                                                : "signal=" + std::to_string(WTERMSIG(status));
            char data[4096];
            struct pollfd stream = {input.get(), POLLIN, 0};
            if (poll(&stream, 1, 0) > 0 && (stream.revents & POLLIN)) {
                ssize_t n = read(input.get(), data, sizeof(data));
                if (n > 0) body.append("\n").append(data, n);
            }
            return {status ? EIO : 0, body};
        }
        usleep(50000);
    }
    kill(child, SIGKILL);
    while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
    return failure(ETIMEDOUT, "monitor diagnostic");
}
#endif
