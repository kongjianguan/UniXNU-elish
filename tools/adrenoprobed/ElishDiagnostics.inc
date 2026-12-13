Result applicationDetails(NSString *identifier)
{
    if (!getLSWorkspace()) return failure(ENOENT, "LSApplicationWorkspace");
    Class cls = NSClassFromString(@"LSApplicationProxy");
    id app = message<id>(cls, "applicationProxyForIdentifier:", identifier);
    NSURL *url = message<NSURL *>(app, "bundleURL");
    if (!url.path.length) return failure(ENOENT, "application");
    NSURL *data = message<NSURL *>(app, "dataContainerURL");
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
[[gnu::used]] constexpr char kMonitorDigest[] = ELISH_MONITOR_SHA;

Result monitorCheck()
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
    char option[] = "--self-check";
    char *args[] = {path, option, nullptr};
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
