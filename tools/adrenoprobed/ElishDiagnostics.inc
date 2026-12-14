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
    if (!S_ISREG(before.st_mode) || before.st_size > 1024LL * 1024 * 1024) return failure(EINVAL, "digest file");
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
