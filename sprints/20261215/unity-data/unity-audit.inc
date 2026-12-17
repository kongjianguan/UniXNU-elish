constexpr uint32_t kUnityAuditFormat = 0x80011978U;
constexpr uint64_t kUnityAuditMaxScannedEntries = 500000;
constexpr uint64_t kUnityAuditMaxRelevantEntries = 100000;
constexpr uint64_t kUnityAuditMaxResourceFiles = 20000;
constexpr uint64_t kUnityAuditMaxResourceBytes = 2ULL << 30;
constexpr uint64_t kUnityAuditMaxSingleFile = 1ULL << 30;
constexpr unsigned kUnityAuditMaxDirectoryDepth = 4;

static NSString *const kUnityAuditBundle = @"com.bilibili.star";
static NSString *const kUnityAuditVersion = @"10.1.3";
static NSString *const kUnityAuditBuild = @"32";
static NSString *const kUnityAuditExecutable = @"BanGDream";
static NSString *const kUnityAuditExecutableUUID = @"473CEBD2-D493-3B8C-9A85-BEEA247CAE6C";
static NSString *const kUnityAuditUnityUUID = @"CF2BBD8D-BFF4-38CA-A3ED-57CF11641CA1";
static constexpr const char *kUnityAuditOriginalExecutableDigest =
    "08380d4b44b72698fd9a5b1be6f634128ec0296ce0b6e58377cf6a74f7fa531d";
static constexpr const char *kUnityAuditNativeExecutableDigest =
    "15ae80b30d445102e019b3c42d1601fcbc0ee13c8a7934984291889743df4e2c";
static constexpr const char *kUnityAuditUnityFrameworkDigest =
    "5a0968798f48037e497db9a7cd5e4ddde7524ef8059f130fb563ef8374106af3";

std::string unityAuditHex(const unsigned char *bytes, size_t count)
{
    static constexpr char digits[] = "0123456789abcdef";
    std::string out(count * 2, '0');
    for (size_t i = 0; i < count; ++i) {
        out[2 * i] = digits[bytes[i] >> 4];
        out[2 * i + 1] = digits[bytes[i] & 0x0f];
    }
    return out;
}

std::string unityAuditSha256(std::string_view input)
{
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(reinterpret_cast<const unsigned char *>(input.data()), static_cast<CC_LONG>(input.size()), hash);
    return unityAuditHex(hash, sizeof(hash));
}

void unityAuditHashAdd(CC_SHA256_CTX &context, std::string_view input)
{
    if (!input.empty())
        CC_SHA256_Update(&context, input.data(), static_cast<CC_LONG>(input.size()));
}

std::string unityAuditNormalizePath(NSString *path)
{
    if (![path isKindOfClass:NSString.class]) return {};
    const char *raw = path.UTF8String;
    if (!raw) return {};
    std::string text(raw);
    if (text.rfind("/private/var/", 0) == 0) text.erase(0, 8);
    return text;
}

bool unityAuditUUIDText(std::string_view value)
{
    if (value.size() != 36) return false;
    for (size_t i = 0; i < value.size(); ++i) {
        const char c = value[i];
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (c != '-') return false;
        } else if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))) {
            return false;
        }
    }
    return true;
}

bool unityAuditBundlePath(std::string_view path)
{
    constexpr std::string_view prefix = "/var/containers/Bundle/Application/";
    if (path.rfind(prefix, 0) != 0) return false;
    const std::string_view rest = path.substr(prefix.size());
    const size_t slash = rest.find('/');
    return slash != std::string_view::npos && unityAuditUUIDText(rest.substr(0, slash)) &&
           rest.substr(slash) == "/BanGDream.app";
}

bool unityAuditContainerPath(std::string_view path)
{
    constexpr std::string_view prefix = "/var/mobile/Containers/Data/Application/";
    return path.rfind(prefix, 0) == 0 && unityAuditUUIDText(path.substr(prefix.size()));
}

bool unityAuditEqual(NSDictionary *dictionary, NSString *key, NSString *expected)
{
    id value = dictionary[key];
    return [value isKindOfClass:NSString.class] && [value isEqual:expected];
}

bool unityAuditUUIDMatches(id value, NSString *expected)
{
    return [value isKindOfClass:NSUUID.class] &&
           [[[static_cast<NSUUID *>(value) UUIDString] uppercaseString] isEqualToString:expected];
}

bool unityAuditSafeComponent(std::string_view name)
{
    if (name.empty() || name.size() > 128 || name.front() == '.') return false;
    for (char c : name) {
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
              c == '_' || c == '-' || c == '.')) return false;
    }
    return true;
}

std::string unityAuditLower(std::string_view value)
{
    std::string out(value);
    for (char &c : out)
        if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    return out;
}

bool unityAuditMasterSegment(std::string_view name)
{
    if (!unityAuditSafeComponent(name)) return false;
    const std::string lower = unityAuditLower(name);
    if (lower.rfind("master", 0) != 0) return false;
    size_t pos = 6;
    if (lower.compare(pos, 4, "data") == 0) pos += 4;
    return pos == lower.size() || lower[pos] == '_' || lower[pos] == '-' || lower[pos] == '.';
}

bool unityAuditSensitivePath(std::string_view relative)
{
    static constexpr const char *words[] = {
        "account", "auth", "login", "session", "token", "cookie", "profile", "player", "user",
        "password", "passwd", "credential", "secret", "keychain", "oauth", "bearer", "jwt"
    };
    const std::string lower = unityAuditLower(relative);
    for (const char *word : words)
        if (lower.find(word) != std::string::npos) return true;
    return false;
}

struct UnityAuditResourceItem {
    std::string relative;
    std::string digest;
    uint64_t bytes = 0;
};

struct UnityAuditResourceState {
    std::vector<UnityAuditResourceItem> files;
    uint64_t totalBytes = 0;
};

int unityAuditListDirectory(int fd, std::vector<std::string> &names)
{
    const int copy = dup(fd);
    if (copy < 0) return errno;
    DIR *directory = fdopendir(copy);
    if (!directory) {
        const int error = errno;
        close(copy);
        return error;
    }
    names.clear();
    for (;;) {
        errno = 0;
        const dirent *entry = readdir(directory);
        if (!entry) {
            const int error = errno;
            closedir(directory);
            return error;
        }
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..")) continue;
        names.emplace_back(entry->d_name);
    }
}

int unityAuditHashRegular(int parentFd, const std::string &name, const std::string &relative,
                          dev_t rootDevice, UnityAuditResourceState &state)
{
    if (state.files.size() >= kUnityAuditMaxResourceFiles) return EOVERFLOW;
    const int fd = openat(parentFd, name.c_str(), O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return errno;
    struct stat before = {}, after = {};
    if (fstat(fd, &before)) {
        const int error = errno;
        close(fd);
        return error;
    }
    if (!S_ISREG(before.st_mode) || before.st_dev != rootDevice) {
        close(fd);
        return EINVAL;
    }
    if (before.st_size < 0 || static_cast<uint64_t>(before.st_size) > kUnityAuditMaxSingleFile) {
        close(fd);
        return EFBIG;
    }
    const uint64_t size = static_cast<uint64_t>(before.st_size);
    if (state.totalBytes > kUnityAuditMaxResourceBytes - size) {
        close(fd);
        return EOVERFLOW;
    }
    CC_SHA256_CTX context;
    CC_SHA256_Init(&context);
    std::vector<unsigned char> buffer(65536);
    uint64_t total = 0;
    while (total < size) {
        const ssize_t count = read(fd, buffer.data(), buffer.size());
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) {
            const int error = count ? errno : EIO;
            close(fd);
            return error;
        }
        total += static_cast<uint64_t>(count);
        CC_SHA256_Update(&context, buffer.data(), static_cast<CC_LONG>(count));
    }
    if (fstat(fd, &after) || total != size || after.st_dev != before.st_dev || after.st_ino != before.st_ino ||
        after.st_size != before.st_size || after.st_mtimespec.tv_sec != before.st_mtimespec.tv_sec ||
        after.st_mtimespec.tv_nsec != before.st_mtimespec.tv_nsec ||
        after.st_ctimespec.tv_sec != before.st_ctimespec.tv_sec ||
        after.st_ctimespec.tv_nsec != before.st_ctimespec.tv_nsec) {
        close(fd);
        return ESTALE;
    }
    close(fd);
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(hash, &context);
    state.files.push_back({relative, unityAuditHex(hash, sizeof(hash)), size});
    state.totalBytes += size;
    return 0;
}

int unityAuditScanDirectory(int directoryFd, const std::string &relative, int mode, unsigned depth,
                            dev_t rootDevice, UnityAuditResourceState &state)
{
    std::vector<std::string> names;
    const int listError = unityAuditListDirectory(directoryFd, names);
    if (listError) return listError;
    std::sort(names.begin(), names.end());
    for (const std::string &name : names) {
        const std::string lower = unityAuditLower(name);
        if (mode != 2) {
            if (mode == 0 && lower == "cachestorage") {
                struct stat info = {};
                if (fstatat(directoryFd, name.c_str(), &info, AT_SYMLINK_NOFOLLOW)) return errno;
                if (!S_ISDIR(info.st_mode)) continue;
                const int child = openat(directoryFd, name.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
                if (child < 0) return errno;
                const int error = unityAuditScanDirectory(child, relative + "/" + name, 1, depth, rootDevice, state);
                close(child);
                if (error) return error;
                continue;
            }
            if (!unityAuditMasterSegment(name)) continue;
        }
        if (name.front() == '.') continue;
        if (!unityAuditSafeComponent(name)) return EINVAL;
        const std::string path = relative + "/" + name;
        if (path.size() > 300 || unityAuditSensitivePath(path)) return EACCES;
        struct stat info = {};
        if (fstatat(directoryFd, name.c_str(), &info, AT_SYMLINK_NOFOLLOW)) return errno;
        if (S_ISLNK(info.st_mode)) return ELOOP;
        if (S_ISDIR(info.st_mode)) {
            if (mode == 0 && !unityAuditMasterSegment(name) && lower != "cachestorage") continue;
            if (mode == 1 && !unityAuditMasterSegment(name)) continue;
            if (depth >= kUnityAuditMaxDirectoryDepth) return ELOOP;
            const int child = openat(directoryFd, name.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
            if (child < 0) return errno;
            const int error = unityAuditScanDirectory(child, path, 2, depth + 1, rootDevice, state);
            close(child);
            if (error) return error;
        } else if (S_ISREG(info.st_mode)) {
            if (mode == 1 && !unityAuditMasterSegment(name)) continue;
            const int error = unityAuditHashRegular(directoryFd, name, path, rootDevice, state);
            if (error) return error;
        } else {
            return EINVAL;
        }
    }
    return 0;
}

int unityAuditResourceDigest(const std::string &container, bool &found, std::string &digest)
{
    found = false;
    digest.clear();
    const int rootFd = open(container.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (rootFd < 0) return errno;
    struct stat root = {};
    if (fstat(rootFd, &root)) {
        const int error = errno;
        close(rootFd);
        return error;
    }
    UnityAuditResourceState state;
    int error = 0;
    const int documents = openat(rootFd, "Documents", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (documents >= 0) {
        error = unityAuditScanDirectory(documents, "Documents", 0, 0, root.st_dev, state);
        close(documents);
    } else if (errno != ENOENT && errno != ENOTDIR) {
        error = errno;
    }
    if (!error) {
        const int library = openat(rootFd, "Library", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        if (library >= 0) {
            for (const char *name : {"Caches", "Application Support"}) {
                const int child = openat(library, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
                if (child >= 0) {
                    error = unityAuditScanDirectory(child, std::string("Library/") + name, 0, 0, root.st_dev, state);
                    close(child);
                } else if (errno != ENOENT && errno != ENOTDIR) {
                    error = errno;
                }
                if (error) break;
            }
            close(library);
        } else if (errno != ENOENT && errno != ENOTDIR) {
            error = errno;
        }
    }
    close(rootFd);
    if (error) return error;
    if (state.files.empty()) return 0;
    std::sort(state.files.begin(), state.files.end(),
              [](const UnityAuditResourceItem &left, const UnityAuditResourceItem &right) {
                  return left.relative < right.relative;
              });
    CC_SHA256_CTX context;
    CC_SHA256_Init(&context);
    unityAuditHashAdd(context, "elish-unity-resources-v1\n");
    unityAuditHashAdd(context, std::to_string(state.files.size()) + "\t" + std::to_string(state.totalBytes) + "\n");
    for (const auto &file : state.files) {
        unityAuditHashAdd(context, unityAuditSha256(file.relative));
        unityAuditHashAdd(context, "\t" + std::to_string(file.bytes) + "\t" + file.digest + "\n");
    }
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(hash, &context);
    digest = unityAuditHex(hash, sizeof(hash));
    found = true;
    return 0;
}

enum : uint32_t {
    kUnityAuditStart = 1U << 0,
    kUnityAuditHome = 1U << 1,
    kUnityAuditMasterError = 1U << 2,
    kUnityAuditWordingError = 1U << 3,
    kUnityAuditNullConfig = 1U << 4,
};

struct UnityAuditLogEvent {
    int64_t timeUs = 0;
    uint64_t sequence = 0;
    uint64_t thread = 0;
    uint64_t trace = 0;
    int32_t pid = 0;
    uint32_t flags = 0;
    std::string boot;
};

struct UnityAuditLogState {
    std::mutex lock;
    std::string expectedPath;
    uint64_t scanned = 0;
    uint64_t sequence = 0;
    int error = 0;
    std::vector<UnityAuditLogEvent> events;
};

struct UnityAuditLaunch {
    std::string startSha;
    bool complete = false;
    uint64_t masterErrors = 0;
    uint64_t wordingErrors = 0;
    uint64_t nullConfigs = 0;
};

void unityAuditHandleEvent(id entry, UnityAuditLogState &state, const std::string &expectedPath)
{
    if (state.error) return;
    if (++state.scanned > kUnityAuditMaxScannedEntries) {
        state.error = EOVERFLOW;
        return;
    }
    id traceValue = [entry valueForKey:@"traceIdentifier"];
    if (![traceValue isKindOfClass:NSNumber.class]) {
        state.error = EPROTO;
        return;
    }
    const uint64_t trace = [static_cast<NSNumber *>(traceValue) unsignedLongLongValue];
    if ((trace >> 32) != kUnityAuditFormat) return;
    id dateValue = [entry valueForKey:@"date"];
    id pidValue = [entry valueForKey:@"processIdentifier"];
    id threadValue = [entry valueForKey:@"threadIdentifier"];
    id pathValue = [entry valueForKey:@"processImagePath"];
    id processUUID = [entry valueForKey:@"processImageUUID"];
    id senderUUID = [entry valueForKey:@"senderImageUUID"];
    id bootValue = [entry valueForKey:@"bootUUID"];
    if (![dateValue isKindOfClass:NSDate.class] || ![pidValue isKindOfClass:NSNumber.class] ||
        ![threadValue isKindOfClass:NSNumber.class] || ![pathValue isKindOfClass:NSString.class] ||
        ![bootValue isKindOfClass:NSUUID.class]) {
        state.error = EPROTO;
        return;
    }
    if (!unityAuditUUIDMatches(processUUID, kUnityAuditExecutableUUID) ||
        !unityAuditUUIDMatches(senderUUID, kUnityAuditUnityUUID) ||
        unityAuditNormalizePath(static_cast<NSString *>(pathValue)) != expectedPath)
        return;
    const int64_t pidValueSigned = [static_cast<NSNumber *>(pidValue) longLongValue];
    if (pidValueSigned <= 0 || pidValueSigned > INT32_MAX) {
        state.error = EPROTO;
        return;
    }
    const double seconds = [static_cast<NSDate *>(dateValue) timeIntervalSince1970];
    if (!(seconds > 0 && seconds < 4102444800.0)) {
        state.error = EPROTO;
        return;
    }
    id messageValue = [entry valueForKey:@"composedMessage"];
    if (![messageValue isKindOfClass:NSString.class]) {
        state.error = EPROTO;
        return;
    }
    NSString *message = static_cast<NSString *>(messageValue);
    uint32_t flags = 0;
    if ([message containsString:@"TitleController:GameStart("]) flags |= kUnityAuditStart;
    if ([message containsString:@"ScreenLayerHome:OnInitComponent("]) flags |= kUnityAuditHome;
    const bool masterError = [message containsString:@"master data load error."];
    if (masterError) {
        flags |= kUnityAuditMasterError;
        if ([message containsString:@"CE.MasterDataManager:LoadMasterData("] &&
            [message containsString:@"CE.MasterDataManager:GetMasterWordingCollections("] &&
            [message containsString:@"CE.WordingManager:LoadWordData("])
            flags |= kUnityAuditWordingError;
    }
    if ([message containsString:@"commonConfigTypeがnullです"]) flags |= kUnityAuditNullConfig;
    if (!flags) return;
    unsigned char bootBytes[16];
    [static_cast<NSUUID *>(bootValue) getUUIDBytes:bootBytes];
    const std::string boot = unityAuditHex(bootBytes, sizeof(bootBytes));
    const int64_t timeUs = static_cast<int64_t>(seconds * 1000000.0 + 0.5);
    const uint64_t thread = [static_cast<NSNumber *>(threadValue) unsignedLongLongValue];
    if (state.events.size() >= kUnityAuditMaxRelevantEntries) {
        state.error = EOVERFLOW;
        return;
    }
    state.events.push_back({timeUs, state.sequence++, thread, trace, static_cast<int32_t>(pidValueSigned), flags, boot});
}

std::string unityAuditLaunchID(const UnityAuditLogEvent &event)
{
    return unityAuditSha256("elish-unity-launch-v1\n" + event.boot + "\t" + std::to_string(event.pid) + "\t" +
                            std::to_string(event.timeUs) + "\t" + std::to_string(event.thread) + "\t" +
                            std::to_string(event.trace) + "\n");
}

int unityAuditLogSummary(const std::string &expectedPath, std::vector<UnityAuditLaunch> &launches)
{
    launches.clear();
    static void *const logging = dlopen("/System/Library/PrivateFrameworks/LoggingSupport.framework/LoggingSupport",
                                        RTLD_LAZY | RTLD_LOCAL);
    if (!logging) return ENOSYS;
    id store = property(NSClassFromString(@"OSLogEventStore"), "localStore");
    if (![store respondsToSelector:sel_registerName("prepareWithCompletionHandler:")]) return ENOSYS;
    __block id source = nil;
    __block NSError *prepareError = nil;
    dispatch_semaphore_t prepared = dispatch_semaphore_create(0);
    message<void>(store, "prepareWithCompletionHandler:", ^(id result, NSError *error) {
        source = result;
        prepareError = error;
        dispatch_semaphore_signal(prepared);
    });
    if (dispatch_semaphore_wait(prepared, dispatch_time(DISPATCH_TIME_NOW, 2 * NSEC_PER_SEC)))
        return ETIMEDOUT;
    if (!source) return prepareError ? EACCES : EIO;
    Class streamClass = NSClassFromString(@"OSLogEventStream");
    if (!streamClass) return ENOSYS;
    id stream = message<id>([streamClass alloc], "initWithSource:", source);
    if (!stream) return ENOSYS;
    UnityAuditLogState *state = new UnityAuditLogState();
    state->expectedPath = expectedPath;
    dispatch_semaphore_t finished = dispatch_semaphore_create(0);
    message<void>(stream, "setFilterPredicate:",
                  [NSPredicate predicateWithFormat:@"process == %@", kUnityAuditExecutable]);
    message<void>(stream, "setEventHandler:", ^(id entry) {
        @autoreleasepool {
            std::lock_guard<std::mutex> guard(state->lock);
            unityAuditHandleEvent(entry, *state, state->expectedPath);
        }
    });
    message<void>(stream, "setInvalidationHandler:", ^{ dispatch_semaphore_signal(finished); });
    NSDate *begin = [NSDate dateWithTimeIntervalSinceNow:-3.0 * 24.0 * 60.0 * 60.0];
    NSDate *end = [NSDate dateWithTimeIntervalSinceNow:1.0];
    message<void>(stream, "activateStreamFromDate:toDate:", begin, end);
    const bool done = dispatch_semaphore_wait(finished, dispatch_time(DISPATCH_TIME_NOW, 10 * NSEC_PER_SEC)) == 0;
    message<void>(stream, "invalidate");
    if (!done) {
        if (dispatch_semaphore_wait(finished, dispatch_time(DISPATCH_TIME_NOW, 1 * NSEC_PER_SEC)) == 0) {
            stream = nil;
            delete state;
        }
        return ETIMEDOUT;
    }
    int error = 0;
    std::vector<UnityAuditLogEvent> events;
    {
        std::lock_guard<std::mutex> guard(state->lock);
        error = state->error;
        events = state->events;
    }
    stream = nil;
    delete state;
    if (error) return error;
    std::sort(events.begin(), events.end(), [](const UnityAuditLogEvent &left, const UnityAuditLogEvent &right) {
        return left.timeUs < right.timeUs || (left.timeUs == right.timeUs && left.sequence < right.sequence);
    });
    std::vector<size_t> starts;
    for (size_t i = 0; i < events.size(); ++i)
        if (events[i].flags & kUnityAuditStart) starts.push_back(i);
    if (starts.size() > 3) starts.erase(starts.begin(), starts.end() - 3);
    for (size_t startIndex : starts) {
        const UnityAuditLogEvent &start = events[startIndex];
        size_t processStarts = 0;
        for (const auto &event : events)
            if ((event.flags & kUnityAuditStart) && event.boot == start.boot && event.pid == start.pid) ++processStarts;
        size_t nextStart = events.size();
        for (size_t i = startIndex + 1; i < events.size(); ++i) {
            if ((events[i].flags & kUnityAuditStart) && events[i].boot == start.boot && events[i].pid == start.pid) {
                nextStart = i;
                break;
            }
        }
        size_t homeIndex = events.size();
        for (size_t i = startIndex + 1; i < nextStart; ++i) {
            if ((events[i].flags & kUnityAuditHome) && events[i].boot == start.boot && events[i].pid == start.pid) {
                homeIndex = i;
                break;
            }
        }
        UnityAuditLaunch launch;
        launch.startSha = unityAuditLaunchID(start);
        launch.complete = processStarts == 1 && homeIndex < events.size();
        for (size_t i = startIndex + 1; i < nextStart; ++i) {
            const UnityAuditLogEvent &event = events[i];
            if (event.boot != start.boot || event.pid != start.pid) continue;
            if (launch.complete && event.timeUs > events[homeIndex].timeUs) continue;
            if (event.flags & kUnityAuditMasterError) ++launch.masterErrors;
            if (event.flags & kUnityAuditWordingError) ++launch.wordingErrors;
            if (event.flags & kUnityAuditNullConfig) ++launch.nullConfigs;
        }
        launches.push_back(launch);
    }
    return 0;
}

Result unityAudit(std::string_view offsetText)
{
    uint64_t offset = 0;
    if (offsetText.empty() || !number(offsetText, offset) || offset != 0)
        return failure(EINVAL, "unity audit offset");
    Result detailsResult = applicationDetails(kUnityAuditBundle);
    if (detailsResult.error) return failure(EACCES, "unity audit application");
    NSData *detailsData = [NSData dataWithBytes:detailsResult.body.data() length:detailsResult.body.size()];
    id parsed = [NSJSONSerialization JSONObjectWithData:detailsData options:0 error:nullptr];
    if (![parsed isKindOfClass:NSDictionary.class]) return failure(EINVAL, "unity audit application");
    NSDictionary *details = static_cast<NSDictionary *>(parsed);
    if (!unityAuditEqual(details, @"identifier", kUnityAuditBundle) ||
        !unityAuditEqual(details, @"version", kUnityAuditVersion) ||
        !unityAuditEqual(details, @"build", kUnityAuditBuild) ||
        !unityAuditEqual(details, @"executable", kUnityAuditExecutable))
        return failure(EINVAL, "unity audit application");
    id pathValue = details[@"path"];
    id containerValue = details[@"container"];
    if (![pathValue isKindOfClass:NSString.class] || ![containerValue isKindOfClass:NSString.class])
        return failure(EINVAL, "unity audit application");
    char bundleResolved[PATH_MAX] = {};
    char containerResolved[PATH_MAX] = {};
    if (!realpath([static_cast<NSString *>(pathValue) fileSystemRepresentation], bundleResolved) ||
        !realpath([static_cast<NSString *>(containerValue) fileSystemRepresentation], containerResolved))
        return failure(EACCES, "unity audit application");
    const std::string bundleFs(bundleResolved);
    const std::string containerFs(containerResolved);
    const std::string bundle = unityAuditNormalizePath([NSString stringWithUTF8String:bundleResolved]);
    const std::string container = unityAuditNormalizePath([NSString stringWithUTF8String:containerResolved]);
    if (!unityAuditBundlePath(bundle) || !unityAuditContainerPath(container))
        return failure(EINVAL, "unity audit application");
    const std::string executable = bundle + "/" + kUnityAuditExecutable.UTF8String;
    const std::string executableFs = bundleFs + "/" + kUnityAuditExecutable.UTF8String;
    Result executableDigest = fileDigest(executableFs.c_str());
    if (executableDigest.error ||
        (executableDigest.body != kUnityAuditOriginalExecutableDigest &&
         executableDigest.body != kUnityAuditNativeExecutableDigest))
        return failure(EAUTH, "unity audit executable");
    Result unityDigest = fileDigest((bundleFs + "/Frameworks/UnityFramework.framework/UnityFramework").c_str());
    if (unityDigest.error || unityDigest.body != kUnityAuditUnityFrameworkDigest)
        return failure(EAUTH, "unity audit framework");

    std::vector<UnityAuditLaunch> launches;
    const int logError = unityAuditLogSummary(executable, launches);
    if (logError) return failure(logError, "unity audit logs");
    bool resourceFound = false;
    std::string resourceDigest;
    const int resourceError = unityAuditResourceDigest(containerFs, resourceFound, resourceDigest);
    if (resourceError) return failure(resourceError, "unity audit resources");

    std::string snapshotMaterial = "elish-unity-snapshot-v1\n";
    snapshotMaterial += "com.bilibili.star\t10.1.3\t32\n";
    snapshotMaterial += (resourceFound ? resourceDigest : "-") + "\n";
    for (const UnityAuditLaunch &launch : launches) {
        snapshotMaterial += launch.startSha + "\t" + (launch.complete ? "1" : "0") + "\t" +
                            std::to_string(launch.masterErrors) + "\t" + std::to_string(launch.wordingErrors) +
                            "\t" + std::to_string(launch.nullConfigs) + "\n";
    }
    const std::string snapshotDigest = unityAuditSha256(snapshotMaterial);
    NSMutableArray *launchArray = [NSMutableArray arrayWithCapacity:launches.size()];
    for (const UnityAuditLaunch &launch : launches) {
        [launchArray addObject:@{
            @"start_sha256": [NSString stringWithUTF8String:launch.startSha.c_str()],
            @"complete": @(launch.complete),
            @"master_errors": @(launch.masterErrors),
            @"wording_errors": @(launch.wordingErrors),
            @"null_configs": @(launch.nullConfigs)
        }];
    }
    id resourceValue = resourceFound ? static_cast<id>([NSString stringWithUTF8String:resourceDigest.c_str()])
                                     : static_cast<id>(NSNull.null);
    NSDictionary *reply = @{
        @"bundle": kUnityAuditBundle,
        @"version": kUnityAuditVersion,
        @"build": kUnityAuditBuild,
        @"resource_sha256": resourceValue,
        @"snapshot_sha256": [NSString stringWithUTF8String:snapshotDigest.c_str()],
        @"offset": @(offset),
        @"total": NSNull.null,
        @"files": @[],
        @"launches": launchArray
    };
    NSError *encodeError = nil;
    NSData *json = [NSJSONSerialization dataWithJSONObject:reply options:NSJSONWritingSortedKeys error:&encodeError];
    if (!json) return failure(EIO, "unity audit encode");
    return {0, std::string(static_cast<const char *>(json.bytes), json.length)};
}

