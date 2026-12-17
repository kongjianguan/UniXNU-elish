// SPDX-License-Identifier: MIT
#import <Foundation/Foundation.h>
#include <CommonCrypto/CommonCryptor.h>
#include <CommonCrypto/CommonDigest.h>
#include <CommonCrypto/CommonHMAC.h>
#include <IOKit/IOKitLib.h>
#include <algorithm>
#include <arpa/inet.h>
#include <atomic>
#include <charconv>
#include <dirent.h>
#include <dispatch/dispatch.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <mach-o/getsect.h>
#include <mach-o/ldsyms.h>
#include <mutex>
#include <net/if.h>
#include <objc/message.h>
#include <poll.h>
#include <shared_mutex>
#include <signal.h>
#include <stdlib.h>
#include <string>
#include <string_view>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/param.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <vector>
#include <zlib.h>

extern "C" int proc_listpids(uint32_t type, uint32_t typeinfo, void *buffer, int buffersize);
extern "C" int proc_pidpath(int pid, void *buffer, uint32_t buffersize);
extern "C" int reboot(int flags);

@interface NSObject (ElishLogStreams)
- (instancetype)initWithSource:(id)source;
- (instancetype)initWithLiveSource:(id)source;
@end

namespace {

constexpr char kDebugNode[] = "/dev/elish_dbg";
[[gnu::used]] constexpr char kDebugBootArgument[] = "elish-debug=1";
[[gnu::used]] constexpr char kWindowStart[] = "window-start";
[[gnu::used]] constexpr char kWindowEnd[] = "window-end";
constexpr char kDataDirectory[] = "/private/var/ngpu";
constexpr char kFrameStart = '\x1e', kFrameEnd = '\x1f';
constexpr std::string_view kMagic = "EDBG ";
constexpr char kBinaryMagic[] = "EDBB";
constexpr size_t kMaxBinaryChunk = 128 * 1024;
constexpr uint8_t kTcpMagic[4] = {'E', 'D', 'B', '2'};
constexpr size_t kMaxRequest = 65536, kResponseChunk = 65536, kMaxTcpRecord = 262144;
constexpr unsigned kMaxRead = 65536, kMaxPlist = 1024 * 1024;
constexpr size_t kCompressChunk = 64 * 1024;
constexpr uint16_t kPort = 4822;
constexpr uint32_t kTouchWidth = 1600, kTouchHeight = 2560;
constexpr uint32_t kAllPids = 1;

struct ScreenshotReq {
    uint64_t user_buf;
    uint32_t buf_size;
    uint32_t x;
    uint32_t y;
    uint32_t width;
    uint32_t height;
    uint32_t scale;
    uint32_t out_width;
    uint32_t out_height;
    uint32_t out_bytes;
    uint32_t reserved;
};

struct TouchReq {
    uint32_t down;
    uint32_t x;
    uint32_t y;
    uint32_t lifetime;
};

struct MetricsWindowReq {
    uint32_t start;
    char name[49];
};

constexpr unsigned long kEpoch = _IOR('E', 1, uint32_t);
constexpr unsigned long kBindEpoch = _IOW('E', 2, uint32_t);
constexpr unsigned long kScreenshot = _IOWR('E', 3, ScreenshotReq);
constexpr unsigned long kTouch = _IOW('E', 4, TouchReq);
constexpr unsigned long kKey = _IOW('E', 5, uint32_t);
constexpr unsigned long kMetricsWindow = _IOW('E', 6, MetricsWindowReq);

std::mutex markerLock;
std::mutex inputLock;
std::shared_mutex debugFdLock;
int gDebugFd = -1;
std::atomic<unsigned> nextTemporary;
std::atomic<uint32_t> nextTouchLifetime{1};

class Descriptor {
public:
    explicit Descriptor(int fd = -1) : fd_(fd) {}
    ~Descriptor() { if (fd_ >= 0) close(fd_); }
    Descriptor(const Descriptor &) = delete;
    Descriptor &operator=(const Descriptor &) = delete;
    int get() const { return fd_; }
    explicit operator bool() const { return fd_ >= 0; }
private:
    int fd_;
};

struct Result {
    int error = 0;
    std::string body;
    bool restart = false;
};

int debugIoctl(unsigned long command, void *argument)
{
    std::shared_lock<std::shared_mutex> lock(debugFdLock);
    if (gDebugFd < 0) return EAGAIN;
    return ioctl(gDebugFd, command, argument) == 0 ? 0 : errno;
}

std::string utf8(NSString *value)
{
    const char *text = value.UTF8String;
    return text ? text : "";
}

Result failure(int error, const char *operation)
{
    return {error, std::string(operation) + ": " + strerror(error)};
}

template <typename T, typename... Args>
T message(id receiver, const char *selector, Args... args)
{
    return reinterpret_cast<T (*)(id, SEL, Args...)>(objc_msgSend)(receiver, sel_registerName(selector), args...);
}

void putBe16(uint8_t *out, uint16_t value)
{
    out[0] = static_cast<uint8_t>(value >> 8);
    out[1] = static_cast<uint8_t>(value);
}

void putBe32(uint8_t *out, uint32_t value)
{
    out[0] = static_cast<uint8_t>(value >> 24);
    out[1] = static_cast<uint8_t>(value >> 16);
    out[2] = static_cast<uint8_t>(value >> 8);
    out[3] = static_cast<uint8_t>(value);
}

void putBe64(uint8_t *out, uint64_t value)
{
    putBe32(out, static_cast<uint32_t>(value >> 32));
    putBe32(out + 4, static_cast<uint32_t>(value));
}

uint32_t getBe32(const uint8_t *in)
{
    return (static_cast<uint32_t>(in[0]) << 24) |
           (static_cast<uint32_t>(in[1]) << 16) |
           (static_cast<uint32_t>(in[2]) << 8) |
           static_cast<uint32_t>(in[3]);
}

bool enabled()
{
    char args[1024] = {};
    size_t size = sizeof(args);
    if (getuid() != 0 || sysctlbyname("kern.bootargs", args, &size, nullptr, 0) != 0 ||
        !size || size > sizeof(args) || args[size - 1] != '\0') return false;
    char *next = nullptr;
    for (const char *word = strtok_r(args, " \t", &next); word; word = strtok_r(nullptr, " \t", &next)) {
        if (!strcmp(word, kDebugBootArgument)) return true;
    }
    return false;
}

std::string addresses(bool wifiOnly)
{
    struct ifaddrs *interfaces = nullptr;
    if (getifaddrs(&interfaces) != 0) return wifiOnly ? "none" : "";
    std::string result;
    for (auto *entry = interfaces; entry; entry = entry->ifa_next) {
        if (!entry->ifa_addr || entry->ifa_addr->sa_family != AF_INET ||
            !(entry->ifa_flags & IFF_UP) || (wifiOnly && strcmp(entry->ifa_name, "en0"))) continue;
        const auto *address = reinterpret_cast<const sockaddr_in *>(entry->ifa_addr);
        char text[INET_ADDRSTRLEN];
        if (!inet_ntop(AF_INET, &address->sin_addr, text, sizeof(text))) continue;
        if (wifiOnly) {
            result = text;
            break;
        }
        result += std::string(entry->ifa_name) + " " + text + "\n";
    }
    freeifaddrs(interfaces);
    return result.empty() && wifiOnly ? "none" : result;
}

template <typename Value>
bool number(std::string_view text, Value &value)
{
    if (text.empty()) return false;
    const auto result = std::from_chars(text.data(), text.data() + text.size(), value);
    return result.ec == std::errc{} && result.ptr == text.data() + text.size();
}

void hmacLabel(const uint8_t key[CC_SHA256_DIGEST_LENGTH], std::string_view label,
               const uint8_t clientNonce[16], const uint8_t serverNonce[16],
               uint8_t out[CC_SHA256_DIGEST_LENGTH])
{
    CCHmacContext ctx;
    CCHmacInit(&ctx, kCCHmacAlgSHA256, key, CC_SHA256_DIGEST_LENGTH);
    CCHmacUpdate(&ctx, label.data(), label.size());
    CCHmacUpdate(&ctx, clientNonce, 16);
    CCHmacUpdate(&ctx, serverNonce, 16);
    CCHmacFinal(&ctx, out);
}

bool aes256Ctr(const uint8_t key[kCCKeySizeAES256], uint64_t seq,
               const uint8_t *input, uint8_t *output, size_t length)
{
    uint8_t iv[kCCBlockSizeAES128] = {};
    putBe64(iv, seq);
    CCCryptorRef cryptor = nullptr;
    CCCryptorStatus status = CCCryptorCreateWithMode(
        kCCEncrypt, kCCModeCTR, kCCAlgorithmAES, ccNoPadding,
        iv, key, kCCKeySizeAES256, nullptr, 0, 0, kCCModeOptionCTR_BE, &cryptor);
    if (status != kCCSuccess || !cryptor) return false;
    size_t moved = 0;
    status = CCCryptorUpdate(cryptor, input, length, output, length, &moved);
    CCCryptorRelease(cryptor);
    return status == kCCSuccess && moved == length;
}

void recordMac(const uint8_t macKey[CC_SHA256_DIGEST_LENGTH], uint64_t seq,
               const uint8_t *ciphertext, uint32_t length,
               uint8_t out[CC_SHA256_DIGEST_LENGTH])
{
    uint8_t header[12];
    putBe64(header, seq);
    putBe32(header + 8, length);
    CCHmacContext ctx;
    CCHmacInit(&ctx, kCCHmacAlgSHA256, macKey, CC_SHA256_DIGEST_LENGTH);
    CCHmacUpdate(&ctx, header, sizeof(header));
    CCHmacUpdate(&ctx, ciphertext, length);
    CCHmacFinal(&ctx, out);
}

bool readExact(int fd, uint8_t *out, size_t length, unsigned milliseconds)
{
    const uint64_t end = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + static_cast<uint64_t>(milliseconds) * NSEC_PER_MSEC;
    size_t received = 0;
    while (received < length) {
        const uint64_t now = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
        if (now >= end) return false;
        const int waitMs = static_cast<int>(std::min<uint64_t>((end - now) / NSEC_PER_MSEC + 1, 100));
        pollfd event{fd, POLLIN, 0};
        const int ready = poll(&event, 1, waitMs);
        if (ready < 0 && errno != EINTR) return false;
        if (ready <= 0) continue;
        const ssize_t count = read(fd, out + received, length - received);
        if (count < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        if (count <= 0) return false;
        received += static_cast<size_t>(count);
    }
    return true;
}

bool writeExact(int fd, const uint8_t *data, size_t length, unsigned milliseconds)
{
    const uint64_t end = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + static_cast<uint64_t>(milliseconds) * NSEC_PER_MSEC;
    size_t sent = 0;
    while (sent < length) {
        const uint64_t now = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
        if (now >= end) return false;
        const ssize_t count = write(fd, data + sent, length - sent);
        if (count > 0) {
            sent += static_cast<size_t>(count);
            continue;
        }
        if (count < 0 && (errno == EINTR || errno == EAGAIN)) {
            pollfd event{fd, POLLOUT, 0};
            (void)poll(&event, 1, 50);
            continue;
        }
        return false;
    }
    return true;
}

struct TcpSession {
    int fd = -1;
    uint8_t c2sEnc[kCCKeySizeAES256] = {};
    uint8_t c2sMac[CC_SHA256_DIGEST_LENGTH] = {};
    uint8_t s2cEnc[kCCKeySizeAES256] = {};
    uint8_t s2cMac[CC_SHA256_DIGEST_LENGTH] = {};
    uint64_t rxSeq = 0;
    uint64_t txSeq = 0;

    bool handshake(int clientFd) {
        fd = clientFd;
        unsigned long size = 0;
        const uint8_t *authKey = getsectiondata(&_mh_execute_header, "__TEXT", "__elish_auth", &size);
        if (!authKey || size != CC_SHA256_DIGEST_LENGTH) return false;

        uint8_t clientHello[20];
        if (!readExact(fd, clientHello, sizeof(clientHello), 2000)) return false;
        if (memcmp(clientHello, kTcpMagic, sizeof(kTcpMagic)) != 0) return false;
        const uint8_t *clientNonce = clientHello + 4;

        uint8_t serverHello[52];
        memcpy(serverHello, kTcpMagic, sizeof(kTcpMagic));
        uint8_t *serverNonce = serverHello + 4;
        arc4random_buf(serverNonce, 16);
        hmacLabel(authKey, "srv", clientNonce, serverNonce, serverHello + 20);
        if (!writeExact(fd, serverHello, sizeof(serverHello), 2000)) return false;

        uint8_t clientProof[CC_SHA256_DIGEST_LENGTH];
        if (!readExact(fd, clientProof, sizeof(clientProof), 2000)) return false;
        uint8_t expectedProof[CC_SHA256_DIGEST_LENGTH];
        hmacLabel(authKey, "cli", clientNonce, serverNonce, expectedProof);
        if (timingsafe_bcmp(clientProof, expectedProof, sizeof(expectedProof)) != 0) return false;

        hmacLabel(authKey, "c2s-enc", clientNonce, serverNonce, c2sEnc);
        hmacLabel(authKey, "c2s-mac", clientNonce, serverNonce, c2sMac);
        hmacLabel(authKey, "s2c-enc", clientNonce, serverNonce, s2cEnc);
        hmacLabel(authKey, "s2c-mac", clientNonce, serverNonce, s2cMac);
        rxSeq = 0;
        txSeq = 0;
        return true;
    }

    bool recvRecord(std::string &plaintext, unsigned milliseconds) {
        if (rxSeq == UINT64_MAX) return false;
        uint8_t lenBytes[4];
        if (!readExact(fd, lenBytes, sizeof(lenBytes), milliseconds)) return false;
        const uint32_t length = getBe32(lenBytes);
        if (!length || length > kMaxRequest) return false;
        std::vector<uint8_t> ciphertext(length);
        uint8_t tag[CC_SHA256_DIGEST_LENGTH];
        if (!readExact(fd, ciphertext.data(), length, 2000)) return false;
        if (!readExact(fd, tag, sizeof(tag), 2000)) return false;

        uint8_t expected[CC_SHA256_DIGEST_LENGTH];
        recordMac(c2sMac, rxSeq, ciphertext.data(), length, expected);
        if (timingsafe_bcmp(tag, expected, sizeof(expected)) != 0) return false;

        plaintext.resize(length);
        if (!aes256Ctr(c2sEnc, rxSeq, ciphertext.data(),
                       reinterpret_cast<uint8_t *>(plaintext.data()), length)) return false;
        ++rxSeq;
        return true;
    }

    bool sendRecord(std::string_view plaintext) {
        if (txSeq == UINT64_MAX || plaintext.empty() || plaintext.size() > kMaxTcpRecord) return false;
        const uint32_t length = static_cast<uint32_t>(plaintext.size());
        std::vector<uint8_t> packet(4 + length + CC_SHA256_DIGEST_LENGTH);
        putBe32(packet.data(), length);
        if (!aes256Ctr(s2cEnc, txSeq, reinterpret_cast<const uint8_t *>(plaintext.data()),
                       packet.data() + 4, length)) return false;
        recordMac(s2cMac, txSeq, packet.data() + 4, length, packet.data() + 4 + length);
        ++txSeq;
        return writeExact(fd, packet.data(), packet.size(), 3000);
    }
};

Result fileBytes(const char *path, uint64_t offset, unsigned limit, bool whole)
{
    if (offset > INT64_MAX) return failure(EINVAL, "offset");
    struct stat info = {};
    if (lstat(path, &info) != 0) return failure(errno, path);
    if (!S_ISREG(info.st_mode)) return failure(EINVAL, path);
    Descriptor file(open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW_ANY));
    if (!file) return failure(errno, path);
    if (fstat(file.get(), &info) != 0) return failure(errno, path);
    if (!S_ISREG(info.st_mode)) return failure(EINVAL, path);
    if (whole && (info.st_size < 0 || static_cast<uint64_t>(info.st_size) > limit)) return failure(EFBIG, path);
    std::string bytes(limit, '\0');
    size_t used = 0;
    while (used < limit && offset <= static_cast<uint64_t>(INT64_MAX) - used) {
        const ssize_t count = pread(file.get(), bytes.data() + used, limit - used, static_cast<off_t>(offset + used));
        if (count < 0 && errno == EINTR) continue;
        if (count < 0) return failure(errno, path);
        if (!count) break;
        used += static_cast<size_t>(count);
    }
    if (whole && used == limit) {
        char extra;
        const ssize_t count = pread(file.get(), &extra, 1, static_cast<off_t>(limit));
        if (count < 0) return failure(errno, path);
        if (count) return failure(EFBIG, path);
    }
    bytes.resize(used);
    return {0, std::move(bytes)};
}

Result kernelLog(unsigned limit)
{
    std::string bytes(limit, '\0');
    if (syscall(SYS_proc_info, 4, 0, 0, 0ULL, bytes.data(), limit) < 0)
        return failure(errno, "/dev/klog");
    bytes.resize(strnlen(bytes.data(), limit));
    return {0, std::move(bytes)};
}

Result directoryList(const char *path)
{
    Descriptor directory(open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW_ANY));
    if (!directory) return failure(errno, path);
    const int fd = dup(directory.get());
    if (fd < 0) return failure(errno, path);
    DIR *entries = fdopendir(fd);
    if (!entries) {
        const int error = errno;
        close(fd);
        return failure(error, path);
    }
    std::string output;
    int error = 0;
    for (;;) {
        errno = 0;
        const auto *entry = readdir(entries);
        if (!entry) {
            error = errno;
            break;
        }
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..")) continue;
        if (output.size() + entry->d_namlen + 1 > kMaxRead) {
            error = EOVERFLOW;
            break;
        }
        output.append(entry->d_name, entry->d_namlen);
        output += '\n';
    }
    closedir(entries);
    return error ? failure(error, path) : Result{0, std::move(output)};
}

Result fileStat(const char *path)
{
    struct stat info = {};
    if (fstatat(AT_FDCWD, path, &info, AT_SYMLINK_NOFOLLOW_ANY) != 0) return failure(errno, path);
    char text[256];
    snprintf(text, sizeof(text), "mode=%07o uid=%u gid=%u size=%lld inode=%llu mtime=%lld\n",
        static_cast<unsigned>(info.st_mode), info.st_uid, info.st_gid, static_cast<long long>(info.st_size),
        static_cast<unsigned long long>(info.st_ino), static_cast<long long>(info.st_mtimespec.tv_sec));
    return {0, text};
}

Result plistDump(const char *path)
{
    auto file = fileBytes(path, 0, kMaxPlist, true);
    if (file.error) return file;
    NSData *bytes = [NSData dataWithBytes:file.body.data() length:file.body.size()];
    CFErrorRef error = nullptr;
    CFPropertyListRef plist = CFPropertyListCreateWithData(
        kCFAllocatorDefault, (__bridge CFDataRef)bytes, kCFPropertyListImmutable, nullptr, &error);
    if (!plist) return {EINVAL, utf8([CFBridgingRelease(error) description])};
    CFDataRef xml = CFPropertyListCreateData(kCFAllocatorDefault, plist, kCFPropertyListXMLFormat_v1_0, 0, &error);
    CFRelease(plist);
    if (!xml) return {EINVAL, utf8([CFBridgingRelease(error) description])};
    NSData *result = CFBridgingRelease(xml);
    if (result.length > 4 * kMaxPlist) return failure(EFBIG, path);
    return {0, std::string(static_cast<const char *>(result.bytes), result.length)};
}

Result debugMarker(bool turnip, std::string_view action, std::string_view value)
{
    std::lock_guard<std::mutex> lock(markerLock);
    Descriptor base(open(kDataDirectory, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW_ANY));
    if (!base) return failure(errno, kDataDirectory);
    const bool set = action == "tu-set" || action == "flush-disable";
    const bool clear = action == "tu-clear" || action == "flush-enable";
    if (!turnip && set && mkdirat(base.get(), "debug", 0755) != 0 && errno != EEXIST)
        return failure(errno, "debug directory");
    Descriptor debug(turnip ? -1 : openat(base.get(), "debug", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC));
    if (!turnip && !debug) return errno == ENOENT && !set ? Result{0, "enabled"} : failure(errno, "debug directory");
    const int directory = turnip ? base.get() : debug.get();
    const char *name = turnip ? "tu_debug" : "no-surface-flush";
    if (set) {
        if (turnip) {
            if (value.empty() || value.size() > 256 ||
                value.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_- ,") != std::string_view::npos)
                return failure(EINVAL, "Turnip flags");
        }
        char temporary[96];
        snprintf(temporary, sizeof(temporary), ".%s.%d.%u", name, getpid(), nextTemporary.fetch_add(1));
        Descriptor file(openat(directory, temporary, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0644));
        if (!file) return failure(errno, "create marker");
        const std::string payload = turnip ? std::string(value) + "\n" : "1\n";
        const ssize_t written = write(file.get(), payload.data(), payload.size());
        int error = written == static_cast<ssize_t>(payload.size()) ? 0 : (written < 0 ? errno : EIO);
        if (!error && (fsync(file.get()) || renameat(directory, temporary, directory, name))) error = errno;
        if (error) {
            unlinkat(directory, temporary, 0);
            return failure(error, name);
        }
    }
    if (clear && unlinkat(directory, name, 0) != 0 && errno != ENOENT) return failure(errno, name);
    Descriptor file(openat(directory, name, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC));
    if (!file) {
        if (errno == ENOENT && !set) return {0, turnip ? "" : "enabled"};
        return failure(errno, name);
    }
    if (clear) return failure(EIO, "marker remains after unlink");
    struct stat info = {};
    if (fstat(file.get(), &info) != 0) return failure(errno, name);
    if (!S_ISREG(info.st_mode)) return failure(EINVAL, name);
    if (!turnip) return {0, "disabled"};
    char bytes[258];
    const ssize_t count = read(file.get(), bytes, sizeof(bytes));
    if (count < 0) return failure(errno, name);
    if (count == sizeof(bytes)) return failure(EOVERFLOW, name);
    std::string readback(bytes, static_cast<size_t>(count));
    if (set && readback != std::string(value) + "\n") return failure(EIO, "Turnip marker readback");
    return {0, std::move(readback)};
}

std::string processPath(pid_t pid)
{
    char path[4 * MAXPATHLEN] = {};
    return proc_pidpath(pid, path, sizeof(path)) > 0 ? path : "";
}

Result processes(std::string_view target, int sig)
{
    int numericPid = 0;
    const bool byPid = number(target, numericPid);
    if (byPid && numericPid <= 1) return failure(EPERM, "PID");
    if (target == "1") return failure(EPERM, "PID");
    std::vector<pid_t> pids(4096);
    const int bytes = proc_listpids(kAllPids, 0, pids.data(), static_cast<int>(pids.size() * sizeof(pid_t)));
    if (bytes <= 0) return failure(errno ? errno : EIO, "proc_listpids");
    if (static_cast<size_t>(bytes) >= pids.size() * sizeof(pid_t)) return failure(EOVERFLOW, "proc_listpids");
    pids.resize(static_cast<size_t>(bytes) / sizeof(pid_t));
    std::string output, matchedPath;
    pid_t matched = 0;
    for (const auto pid : pids) {
        if (pid <= 0 || (byPid && pid != numericPid)) continue;
        std::string path = processPath(pid);
        if (path.empty()) continue;
        if (target.empty()) {
            output += std::to_string(pid) + " " + path + "\n";
            if (output.size() > kMaxRead) return failure(EOVERFLOW, "process output");
            continue;
        }
        const std::string_view name = std::string_view(path).substr(path.find_last_of('/') + 1);
        if (!byPid && name != target) continue;
        if (matched) return failure(EEXIST, "multiple exact process matches");
        matched = pid;
        matchedPath = std::move(path);
    }
    if (target.empty()) return {0, std::move(output)};
    if (!matched || processPath(matched) != matchedPath) return failure(ESRCH, "process identity");
    if (matched <= 1) return failure(EPERM, "PID");
    if (kill(matched, sig) != 0) return failure(errno, matchedPath.c_str());
    return {0, "pid=" + std::to_string(matched) + " path=" + matchedPath};
}

void registryEntry(io_registry_entry_t entry, std::string &output)
{
    io_name_t name = {};
    uint64_t identity = 0;
    IORegistryEntryGetName(entry, name);
    IORegistryEntryGetRegistryEntryID(entry, &identity);
    CFTypeRef property = IORegistryEntryCreateCFProperty(entry, CFSTR("NativeTurnipDebug"), kCFAllocatorDefault, 0);
    id value = CFBridgingRelease(property);
    char line[256];
    snprintf(line, sizeof(line), "name=%s registry_id=0x%llx NativeTurnipDebug=", name,
        static_cast<unsigned long long>(identity));
    output += line;
    output += value ? utf8([value description]) : "none";
    output += '\n';
}

Result registry(const std::string &filter)
{
    std::string output;
    if (filter.find(":/") != std::string::npos) {
        const auto entry = IORegistryEntryFromPath(kIOMainPortDefault, filter.c_str());
        if (!entry) return failure(ENOENT, filter.c_str());
        registryEntry(entry, output);
        IOObjectRelease(entry);
    } else {
        io_iterator_t iterator = IO_OBJECT_NULL;
        const kern_return_t error = IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching(filter.c_str()), &iterator);
        if (error) return {EIO, "IOServiceGetMatchingServices=" + std::to_string(error)};
        for (io_object_t entry = IOIteratorNext(iterator); entry; entry = IOIteratorNext(iterator)) {
            registryEntry(entry, output);
            IOObjectRelease(entry);
            if (output.size() > kMaxRead) {
                IOObjectRelease(iterator);
                return failure(EOVERFLOW, "IORegistry output");
            }
        }
        IOObjectRelease(iterator);
    }
    return output.empty() ? failure(ENOENT, filter.c_str()) : Result{0, std::move(output)};
}

id property(id object, const char *selector)
{
    return [object respondsToSelector:sel_registerName(selector)] ? message<id>(object, selector) : nil;
}

Result plugins(NSString *extension)
{
    static void *const services = dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices", RTLD_LAZY | RTLD_LOCAL);
    if (!services) return failure(ENOSYS, "LaunchServices");
    id workspace = property(NSClassFromString(@"LSApplicationWorkspace"), "defaultWorkspace");
    NSArray *installed = property(workspace, "installedPlugins");
    if (![installed isKindOfClass:NSArray.class]) return failure(ENOSYS, "installedPlugins");
    NSMutableArray *matches = [NSMutableArray array];
    for (id plugin in installed) {
        if (![property(plugin, "pluginIdentifier") isKindOfClass:NSString.class] &&
            ![property(plugin, "bundleIdentifier") isKindOfClass:NSString.class]) continue;
        id point = property(plugin, "protocol");
        if (![point isEqual:extension]) continue;
        id owner = property(plugin, "containingBundle");
        id identity = property(plugin, "pluginIdentifier") ?: property(plugin, "bundleIdentifier");
        id path = [property(plugin, "bundleURL") path];
        [matches addObject:@{@"extension": identity, @"path": path ?: @"",
                             @"app": property(owner, "bundleIdentifier") ?: @"",
                             @"app_path": [property(owner, "bundleURL") path] ?: @""}];
    }
    NSError *error = nil;
    NSData *json = [NSJSONSerialization dataWithJSONObject:matches options:NSJSONWritingPrettyPrinted error:&error];
    if (!json) return {EIO, utf8(error.description)};
    if (json.length > kMaxRead) return failure(EOVERFLOW, "PlugInKit output");
    return {0, std::string(static_cast<const char *>(json.bytes), json.length)};
}

Result captureScreen(uint32_t scale, uint32_t x, uint32_t y, uint32_t width, uint32_t height)
{
    uint32_t maxBytes = 0;
    if (scale == 1) {
        if (!width || !height || width > 512 || height > 512) return failure(EINVAL, "screenshot crop bounds");
        maxBytes = width * height * 3U;
    } else if (scale == 2 || scale == 4) {
        maxBytes = (kTouchWidth / scale) * (kTouchHeight / scale) * 3U;
    } else {
        return failure(EINVAL, "screenshot scale");
    }
    std::vector<uint8_t> raw(maxBytes);
    ScreenshotReq req = {};
    req.user_buf = reinterpret_cast<uint64_t>(raw.data());
    req.buf_size = maxBytes;
    req.x = x;
    req.y = y;
    req.width = width;
    req.height = height;
    req.scale = scale;
    const int error = debugIoctl(kScreenshot, &req);
    if (error != 0) return failure(error, "screenshot");
    if (!req.out_width || !req.out_height || !req.out_bytes || req.out_bytes > raw.size())
        return failure(EIO, "screenshot geometry");

    std::string payload(16, '\0');
    payload.reserve(16 + kCompressChunk);
    std::vector<uint8_t> compressed(kCompressChunk);
    z_stream stream = {};
    if (deflateInit(&stream, Z_BEST_SPEED) != Z_OK)
        return failure(EIO, "screenshot compress init");
    stream.next_in = raw.data();
    stream.avail_in = req.out_bytes;
    int zrc = Z_OK;
    while (zrc != Z_STREAM_END) {
        stream.next_out = compressed.data();
        stream.avail_out = static_cast<uInt>(compressed.size());
        zrc = deflate(&stream, Z_FINISH);
        if (zrc != Z_OK && zrc != Z_STREAM_END) {
            deflateEnd(&stream);
            return failure(EIO, "screenshot compress");
        }
        payload.append(reinterpret_cast<const char *>(compressed.data()),
                       compressed.size() - stream.avail_out);
    }
    deflateEnd(&stream);
    std::vector<uint8_t>().swap(raw);
    std::vector<uint8_t>().swap(compressed);
    uint8_t *hdr = reinterpret_cast<uint8_t *>(payload.data());
    memcpy(hdr, "ESCR", 4);
    putBe16(hdr + 4, static_cast<uint16_t>(req.out_width));
    putBe16(hdr + 6, static_cast<uint16_t>(req.out_height));
    hdr[8] = 1; // RGB24
    hdr[9] = static_cast<uint8_t>(scale);
    putBe16(hdr + 10, 0);
    putBe32(hdr + 12, req.out_bytes);
    return {0, std::move(payload)};
}

Result injectTap(uint32_t x, uint32_t y, uint32_t holdMs)
{
    if (x >= kTouchWidth || y >= kTouchHeight || holdMs < 10 || holdMs > 5000)
        return failure(EINVAL, "tap arguments");
    std::lock_guard<std::mutex> lock(inputLock);
    const uint32_t life = nextTouchLifetime.fetch_add(1);
    TouchReq down{1, x, y, life};
    TouchReq up{0, x, y, life};
    int error = debugIoctl(kTouch, &down);
    if (error != 0) return failure(error, "tap down");
    usleep(holdMs * 1000U);
    error = debugIoctl(kTouch, &up);
    if (error != 0) return failure(error, "tap up");
    return {0, "tap ok x=" + std::to_string(x) + " y=" + std::to_string(y) +
               " hold_ms=" + std::to_string(holdMs) + "\n"};
}

Result injectSwipe(uint32_t x1, uint32_t y1, uint32_t x2, uint32_t y2, uint32_t durMs)
{
    if (x1 >= kTouchWidth || y1 >= kTouchHeight || x2 >= kTouchWidth || y2 >= kTouchHeight ||
        durMs < 50 || durMs > 5000) return failure(EINVAL, "swipe arguments");
    std::lock_guard<std::mutex> lock(inputLock);
    const uint32_t life = nextTouchLifetime.fetch_add(1);
    const uint32_t steps = std::clamp(durMs / 16U, 10U, 25U);
    const useconds_t stepUs = static_cast<useconds_t>((static_cast<uint64_t>(durMs) * 1000ULL) / steps);
    TouchReq req{1, x1, y1, life};
    int error = debugIoctl(kTouch, &req);
    if (error != 0) return failure(error, "swipe down");
    for (uint32_t i = 1; i <= steps; ++i) {
        usleep(stepUs);
        const int32_t cx = static_cast<int32_t>(x1) +
            static_cast<int32_t>((static_cast<int64_t>(x2) - static_cast<int64_t>(x1)) * i / steps);
        const int32_t cy = static_cast<int32_t>(y1) +
            static_cast<int32_t>((static_cast<int64_t>(y2) - static_cast<int64_t>(y1)) * i / steps);
        req = {1, static_cast<uint32_t>(cx), static_cast<uint32_t>(cy), life};
        error = debugIoctl(kTouch, &req);
        if (error != 0) {
            TouchReq lift{0, static_cast<uint32_t>(cx), static_cast<uint32_t>(cy), life};
            (void)debugIoctl(kTouch, &lift);
            return failure(error, "swipe move");
        }
    }
    usleep(16000);
    TouchReq lift{0, x2, y2, life};
    error = debugIoctl(kTouch, &lift);
    if (error != 0) return failure(error, "swipe up");
    return {0, "swipe ok (" + std::to_string(x1) + "," + std::to_string(y1) + ")->(" +
               std::to_string(x2) + "," + std::to_string(y2) + ") dur_ms=" + std::to_string(durMs) +
               " steps=" + std::to_string(steps) + "\n"};
}

Result injectKey(std::string_view keyName, uint32_t holdMs)
{
    uint32_t mask = 0;
    if (keyName == "home") mask = 0x01;
    else if (keyName == "power") mask = 0x02;
    else if (keyName == "volup") mask = 0x04;
    else if (keyName == "voldown") mask = 0x08;
    else return failure(EINVAL, "key name");
    if (holdMs < 20 || holdMs > 5000) return failure(EINVAL, "key hold_ms");
    std::lock_guard<std::mutex> lock(inputLock);
    int error = debugIoctl(kKey, &mask);
    if (error != 0) return failure(error, "key down");
    usleep(holdMs * 1000U);
    uint32_t release = 0;
    error = debugIoctl(kKey, &release);
    if (error != 0) return failure(error, "key up");
    return {0, "key ok " + std::string(keyName) + " hold_ms=" + std::to_string(holdMs) + "\n"};
}

struct Connection {
    int fd;
    bool usb;
    uint32_t epoch;
    TcpSession *tcp = nullptr;
    mutable std::atomic<bool> binary{false};

    void setBinary(bool value) const {
        binary = value;
    }

    bool isBinary() const {
        return binary.load();
    }

    bool alive() const {
        if (!usb) {
            pollfd event{fd, 0, 0};
            return poll(&event, 1, 0) >= 0 && !(event.revents & (POLLERR | POLLHUP | POLLNVAL));
        }
        uint32_t current = 0;
        return ioctl(fd, kEpoch, &current) == 0 && current == epoch;
    }

    bool send(const std::string &line) const {
        if (!usb) {
            return tcp && tcp->sendRecord(line);
        }
        uint32_t expected = epoch;
        if (ioctl(fd, kBindEpoch, &expected) != 0) return false;
        const std::string frame = kFrameStart + std::string(kMagic) + line + kFrameEnd;
        size_t sent = 0;
        const uint64_t end = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + 3000ULL * NSEC_PER_MSEC;
        while (sent < frame.size() && clock_gettime_nsec_np(CLOCK_UPTIME_RAW) < end) {
            if (!alive()) return false;
            const ssize_t count = write(fd, frame.data() + sent, frame.size() - sent);
            if (count > 0) {
                sent += static_cast<size_t>(count);
            } else if (count < 0 && errno != EAGAIN && errno != EINTR) {
                return false;
            } else {
                usleep(200);
            }
        }
        return sent == frame.size();
    }

    bool sendFrame(const std::string &frame) const {
        size_t sent = 0;
        const uint64_t end = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + 3000ULL * NSEC_PER_MSEC;
        while (sent < frame.size() && clock_gettime_nsec_np(CLOCK_UPTIME_RAW) < end) {
            if (!alive()) return false;
            const ssize_t count = write(fd, frame.data() + sent, frame.size() - sent);
            if (count > 0) {
                sent += static_cast<size_t>(count);
            } else if (count < 0 && errno != EAGAIN && errno != EINTR) {
                return false;
            } else {
                usleep(200);
            }
        }
        return sent == frame.size();
    }

    bool respondBinary(uint32_t sequence, const char *status, std::string_view body) const {
        const char kind = status[0] == 'O' ? 1 : status[0] == 'E' ? 2 : 0;
        size_t offset = 0;
        do {
            const size_t chunk = std::min(body.size() - offset, kMaxBinaryChunk);
            std::string frame;
            frame += static_cast<char>(0x1e);
            frame += kBinaryMagic;
            auto append = [&frame](uint32_t value) {
                frame += static_cast<char>((value >> 24) & 0xff);
                frame += static_cast<char>((value >> 16) & 0xff);
                frame += static_cast<char>((value >> 8) & 0xff);
                frame += static_cast<char>(value & 0xff);
            };
            append(sequence);
            append(static_cast<uint32_t>(kind));
            append(static_cast<uint32_t>(chunk));
            const uint32_t crc = crc32(0, reinterpret_cast<const Bytef *>(body.data() + offset), chunk);
            append(crc);
            frame.append(body.data() + offset, chunk);
            frame += static_cast<char>(0x1f);
            if (!sendFrame(frame)) return false;
            offset += chunk;
        } while (offset < body.size());
        return true;
    }

    bool respond(uint32_t sequence, const char *status, std::string_view body) const {
        if (binary) {
            return respondBinary(sequence, status, body);
        }
        do {
            const size_t bytes = std::min(body.size(), kResponseChunk);
            const char *kind = bytes < body.size() ? "DATA" : status;
            std::string line;
            @autoreleasepool {
                NSData *data = [[NSData alloc] initWithBytesNoCopy:const_cast<char *>(body.data())
                                                          length:bytes freeWhenDone:NO];
                line = "RSP " + std::to_string(sequence) + " " + kind + " " +
                    utf8([data base64EncodedStringWithOptions:0]);
            }
            if (!send(line)) return false;
            body.remove_prefix(bytes);
        } while (!body.empty());
        return true;
    }
};

struct LogFilter {
    enum class Field { Any, Process, Subsystem, Category, Message };
    Field field = Field::Any;
    NSString *needle = nil;
};

LogFilter parseLogFilter(NSString *filter)
{
    if (!filter || !filter.length) return {};
    struct PrefixMap {
        NSString *prefix;
        LogFilter::Field field;
    };
    const PrefixMap prefixes[] = {
        {@"process=", LogFilter::Field::Process},
        {@"subsystem=", LogFilter::Field::Subsystem},
        {@"category=", LogFilter::Field::Category},
        {@"composedMessage=", LogFilter::Field::Message},
        {@"msg=", LogFilter::Field::Message},
    };
    for (const auto &entry : prefixes) {
        if ([filter hasPrefix:entry.prefix]) {
            return {entry.field, [filter substringFromIndex:entry.prefix.length]};
        }
    }
    return {LogFilter::Field::Any, filter};
}

bool containsInsensitive(NSString *haystack, NSString *needle)
{
    return [haystack isKindOfClass:NSString.class] && needle.length &&
           [haystack rangeOfString:needle options:NSCaseInsensitiveSearch].location != NSNotFound;
}

bool matchesLogFilter(const LogFilter &filter, NSString *process, NSString *subsystem,
                    NSString *category, NSString *message)
{
    if (!filter.needle) return true;
    switch (filter.field) {
    case LogFilter::Field::Process: return containsInsensitive(process, filter.needle);
    case LogFilter::Field::Subsystem: return containsInsensitive(subsystem, filter.needle);
    case LogFilter::Field::Category: return containsInsensitive(category, filter.needle);
    case LogFilter::Field::Message: return containsInsensitive(message, filter.needle);
    case LogFilter::Field::Any:
        return containsInsensitive(process, filter.needle) ||
               containsInsensitive(subsystem, filter.needle) ||
               containsInsensitive(category, filter.needle) ||
               containsInsensitive(message, filter.needle);
    }
}

NSString *entryString(id entry, const char *selector)
{
    id value = property(entry, selector);
    return [value isKindOfClass:NSString.class] ? value : nil;
}

Result systemLog(const Connection &connection, uint32_t sequence, bool live,
                 unsigned seconds, NSString *filterText)
{
    static void *const logging = dlopen(
        "/System/Library/PrivateFrameworks/LoggingSupport.framework/LoggingSupport",
        RTLD_LAZY | RTLD_LOCAL);
    if (!logging) return failure(ENOSYS, "LoggingSupport");
    Class storeClass = NSClassFromString(live ? @"OSLogEventLiveStore" : @"OSLogEventStore");
    id store = property(storeClass, live ? "liveLocalStore" : "localStore");
    if (![store respondsToSelector:sel_registerName("prepareWithCompletionHandler:")]) {
        return failure(ENOTSUP, "LoggingSupport source");
    }

    __block id source = nil;
    __block NSError *sourceError = nil;
    dispatch_semaphore_t prepared = dispatch_semaphore_create(0);
    message<void>(store, "prepareWithCompletionHandler:", ^(id result, NSError *error) {
        source = result;
        sourceError = error;
        dispatch_semaphore_signal(prepared);
    });
    if (dispatch_semaphore_wait(prepared, dispatch_time(DISPATCH_TIME_NOW, 3 * NSEC_PER_SEC))) {
        return failure(ETIMEDOUT, "LoggingSupport source");
    }
    if (!source) {
        return sourceError ? Result{EIO, utf8(sourceError.description)}
                           : failure(ENODATA, "LoggingSupport source");
    }

    Class streamClass = NSClassFromString(live ? @"OSLogEventLiveStream" : @"OSLogEventStream");
    id stream = live ? [[streamClass alloc] initWithLiveSource:source]
                     : [[streamClass alloc] initWithSource:source];
    if (!stream) return failure(ENOTSUP, "LoggingSupport stream");

    const LogFilter filter = parseLogFilter(filterText);
    constexpr unsigned kMaxLines = 2000;
    constexpr size_t kMaxOutputBytes = 256U * 1024U;
    NSMutableData *pending = [NSMutableData data];
    __block unsigned matchedLines = 0;
    __block size_t totalBytes = 0;
    __block bool truncated = false;
    dispatch_semaphore_t finished = dispatch_semaphore_create(0);

    message<void>(stream, "setEventHandler:", ^(id entry) {
        @autoreleasepool {
            id rawDate = property(entry, "date");
            if (![rawDate isKindOfClass:NSDate.class]) return;
            NSDate *date = rawDate;
            NSString *process = entryString(entry, "process");
            NSString *subsystem = entryString(entry, "subsystem");
            NSString *category = entryString(entry, "category");
            NSString *text = entryString(entry, "composedMessage");
            if (!text || !matchesLogFilter(filter, process, subsystem, category, text)) return;
            const pid_t pid = message<pid_t>(entry, "processIdentifier");
            NSString *row = [NSString stringWithFormat:@"%.6f %d %@ %@:%@ %@\n",
                date.timeIntervalSince1970, pid,
                process ?: @"?", subsystem ?: @"", category ?: @"", text];
            NSData *bytes = [row dataUsingEncoding:NSUTF8StringEncoding];
            @synchronized (pending) {
                if (truncated) return;
                if (matchedLines == kMaxLines || bytes.length > kMaxOutputBytes - totalBytes) {
                    truncated = true;
                    return;
                }
                [pending appendData:bytes];
                totalBytes += bytes.length;
                ++matchedLines;
            }
        }
    });
    message<void>(stream, "setInvalidationHandler:", ^{ dispatch_semaphore_signal(finished); });
    const uint64_t deadline = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) +
        static_cast<uint64_t>(live ? seconds : 8) * NSEC_PER_SEC;
    if (live) {
        message<void>(stream, "activate");
    } else {
        NSDate *end = [NSDate date];
        NSDate *begin = [end dateByAddingTimeInterval:-static_cast<double>(seconds)];
        message<void>(stream, "activateStreamFromDate:toDate:", begin, end);
    }

    Result result;
    for (;;) {
        @autoreleasepool {
            const bool done = dispatch_semaphore_wait(finished,
                dispatch_time(DISPATCH_TIME_NOW, 250 * NSEC_PER_MSEC)) == 0;
            const bool expired = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) >= deadline;
            NSData *rows = nil;
            bool full;
            @synchronized (pending) {
                full = truncated;
                if (pending.length && (live || done || expired || full || pending.length >= 4096)) {
                    rows = [pending copy];
                    [pending setLength:0];
                }
            }
            if (!connection.alive() || (rows && !connection.respond(sequence, "DATA",
                std::string_view(static_cast<const char *>(rows.bytes), rows.length)))) {
                result = failure(ECONNRESET, "system log");
                break;
            }
            if (full) {
                result.body = "# truncated (max 2000 entries or 256 KiB)\n";
                break;
            }
            if (done || expired) {
                if (expired && !live) result.body = "# truncated (query deadline 8 s)\n";
                break;
            }
        }
    }
    message<void>(stream, "invalidate");
    return result;
}

Result runUsbBench(const Connection &connection, uint32_t sequence, unsigned mib)
{
    constexpr size_t kChunk = kMaxBinaryChunk;
    const size_t total = static_cast<size_t>(mib) * 1024U * 1024U;
    std::vector<uint8_t> buffer(kChunk);
    size_t offset = 0;
    while (offset < total) {
        const size_t remaining = total - offset;
        const size_t chunk = remaining < kChunk ? remaining : kChunk;
        for (size_t index = 0; index < chunk; ++index)
            buffer[index] = static_cast<uint8_t>(((offset + index) % 127U) + 1U);
        if (!connection.respond(sequence, "DATA",
                std::string_view(reinterpret_cast<const char *>(buffer.data()), chunk)))
            return failure(ECONNRESET, "usb-bench");
        offset += chunk;
    }
    return {0, ""};
}


bool ensureDirectories(const std::string &dirPath, mode_t mode)
{
    if (dirPath.empty() || dirPath == "/") return true;
    size_t pos = 1;
    while (pos <= dirPath.size()) {
        const size_t slash = dirPath.find('/', pos);
        const std::string sub = slash == std::string::npos ? dirPath : dirPath.substr(0, slash);
        if (!sub.empty() && mkdir(sub.c_str(), mode) != 0 && errno != EEXIST) return false;
        if (slash == std::string::npos) break;
        pos = slash + 1;
    }
    return true;
}

Result putChunk(const std::string &path, uint64_t offset, NSString *base64Text, bool truncateFile)
{
    if (path.empty() || path[0] != '/') return failure(EINVAL, "absolute path required");
    const size_t slash = path.rfind('/');
    if (slash != std::string::npos && slash > 0 && !ensureDirectories(path.substr(0, slash), 0755))
        return failure(errno, "mkdir parents");
    NSData *decoded = [[NSData alloc] initWithBase64EncodedString:base64Text options:0];
    if (!decoded) return failure(EINVAL, "invalid base64");
    int flags = O_WRONLY | O_CREAT | O_CLOEXEC;
    if (truncateFile) flags |= O_TRUNC;
    Descriptor fd(open(path.c_str(), flags, 0644));
    if (!fd) return failure(errno, "open for put-chunk");
    const uint8_t *ptr = static_cast<const uint8_t *>(decoded.bytes);
    size_t remaining = decoded.length;
    uint64_t cur = offset;
    while (remaining > 0) {
        const ssize_t n = pwrite(fd.get(), ptr, remaining, static_cast<off_t>(cur));
        if (n < 0) {
            if (errno == EINTR) continue;
            return failure(errno, "pwrite");
        }
        ptr += n;
        remaining -= static_cast<size_t>(n);
        cur += static_cast<uint64_t>(n);
    }
    return {0, "wrote=" + std::to_string(decoded.length) + " offset=" + std::to_string(offset)};
}

uint64_t parseOctal(const char *field, size_t len)
{
    uint64_t val = 0;
    for (size_t i = 0; i < len && field[i] != '\0'; ++i) {
        if (field[i] == ' ') continue;
        if (field[i] < '0' || field[i] > '7') break;
        val = (val << 3) | static_cast<uint64_t>(field[i] - '0');
    }
    return val;
}

bool gzReadExact(gzFile gz, void *buf, size_t len)
{
    uint8_t *out = static_cast<uint8_t *>(buf);
    size_t done = 0;
    while (done < len) {
        const int n = gzread(gz, out + done, static_cast<unsigned>(std::min<size_t>(len - done, 65536)));
        if (n <= 0) return false;
        done += static_cast<size_t>(n);
    }
    return true;
}

Result untarGz(const std::string &archivePath, const std::string &destDir, int uid, int gid)
{
    if (archivePath.empty() || archivePath[0] != '/' || destDir.empty() || destDir[0] != '/')
        return failure(EINVAL, "absolute paths required");
    if (!ensureDirectories(destDir, 0755)) return failure(errno, "mkdir dest");
    if (uid >= 0 && gid >= 0) (void)chown(destDir.c_str(), static_cast<uid_t>(uid), static_cast<gid_t>(gid));
    gzFile gz = gzopen(archivePath.c_str(), "rb");
    if (!gz) return failure(errno ? errno : EIO, "gzopen");
    unsigned files = 0, dirs = 0;
    uint64_t totalBytes = 0;
    std::vector<uint8_t> copyBuf(65536);
    for (;;) {
        char hdr[512];
        if (!gzReadExact(gz, hdr, sizeof(hdr))) break;
        bool allZero = true;
        for (size_t i = 0; i < sizeof(hdr); ++i) {
            if (hdr[i] != 0) { allZero = false; break; }
        }
        if (allZero) break;
        std::string name(hdr, strnlen(hdr, 100));
        std::string prefix(hdr + 345, strnlen(hdr + 345, 155));
        if (!prefix.empty()) name = prefix + "/" + name;
        while (!name.empty() && (name[0] == '/' || (name.size() >= 2 && name[0] == '.' && name[1] == '/'))) {
            name.erase(0, name[0] == '/' ? 1 : 2);
        }
        if (name.find("..") != std::string::npos) {
            gzclose(gz);
            return failure(EINVAL, "unsafe tar path");
        }
        const mode_t mode = static_cast<mode_t>(parseOctal(hdr + 100, 8) & 07777);
        const uint64_t size = parseOctal(hdr + 124, 12);
        const char type = hdr[156];
        const std::string full = name.empty() ? destDir : (destDir + "/" + name);
        if (type == '5') {
            if (!ensureDirectories(full, mode ? mode : 0755)) {
                const int err = errno;
                gzclose(gz);
                return failure(err, "tar mkdir");
            }
            if (mode) (void)chmod(full.c_str(), mode);
            if (uid >= 0 && gid >= 0) (void)lchown(full.c_str(), static_cast<uid_t>(uid), static_cast<gid_t>(gid));
            ++dirs;
        } else if (type == '2') {
            std::string target(hdr + 157, strnlen(hdr + 157, 100));
            const size_t slash = full.rfind('/');
            if (slash != std::string::npos && slash > 0) (void)ensureDirectories(full.substr(0, slash), 0755);
            (void)unlink(full.c_str());
            if (symlink(target.c_str(), full.c_str()) != 0) {
                const int err = errno;
                gzclose(gz);
                return failure(err, "tar symlink");
            }
            if (uid >= 0 && gid >= 0) (void)lchown(full.c_str(), static_cast<uid_t>(uid), static_cast<gid_t>(gid));
        } else if (type == '0' || type == '\0') {
            const size_t slash = full.rfind('/');
            if (slash != std::string::npos && slash > 0 && !ensureDirectories(full.substr(0, slash), 0755)) {
                const int err = errno;
                gzclose(gz);
                return failure(err, "tar file parent mkdir");
            }
            (void)unlink(full.c_str());
            Descriptor out(open(full.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, mode ? mode : 0644));
            if (!out) {
                const int err = errno;
                gzclose(gz);
                return failure(err, "tar open file");
            }
            uint64_t left = size;
            while (left > 0) {
                const size_t chunk = static_cast<size_t>(std::min<uint64_t>(left, copyBuf.size()));
                if (!gzReadExact(gz, copyBuf.data(), chunk)) {
                    gzclose(gz);
                    return failure(EIO, "tar gzread body");
                }
                size_t written = 0;
                while (written < chunk) {
                    const ssize_t w = write(out.get(), copyBuf.data() + written, chunk - written);
                    if (w < 0) {
                        if (errno == EINTR) continue;
                        const int err = errno;
                        gzclose(gz);
                        return failure(err, "tar write");
                    }
                    written += static_cast<size_t>(w);
                }
                left -= chunk;
            }
            if (mode) (void)fchmod(out.get(), mode);
            if (uid >= 0 && gid >= 0) (void)fchown(out.get(), static_cast<uid_t>(uid), static_cast<gid_t>(gid));
            totalBytes += size;
            ++files;
        } else {
            uint64_t skip = size;
            while (skip > 0) {
                const size_t chunk = static_cast<size_t>(std::min<uint64_t>(skip, copyBuf.size()));
                if (!gzReadExact(gz, copyBuf.data(), chunk)) break;
                skip -= chunk;
            }
        }
        const size_t pad = (512 - (size % 512)) % 512;
        if (pad > 0) {
            char discard[512];
            if (!gzReadExact(gz, discard, pad)) break;
        }
    }
    gzclose(gz);
    return {0, "files=" + std::to_string(files) + " dirs=" + std::to_string(dirs) + " bytes=" + std::to_string(totalBytes)};
}

Result rmTree(const std::string &path)
{
    if (path.size() < 5 || path[0] != '/') return failure(EINVAL, "refusing short path");
    NSError *err = nil;
    NSString *nsPath = [NSString stringWithUTF8String:path.c_str()];
    if (![[NSFileManager defaultManager] removeItemAtPath:nsPath error:&err]) {
        return failure(errno ? errno : EIO, utf8(err.localizedDescription ?: @"removeItemAtPath").c_str());
    }
    return {0, "removed " + path};
}

Result chownTree(const std::string &path, uid_t uid, gid_t gid)
{
    if (path.empty() || path[0] != '/') return failure(EINVAL, "absolute path required");
    (void)lchown(path.c_str(), uid, gid);
    NSString *base = [NSString stringWithUTF8String:path.c_str()];
    NSDirectoryEnumerator<NSString *> *en = [[NSFileManager defaultManager] enumeratorAtPath:base];
    unsigned count = 1;
    for (NSString *rel in en) {
        NSString *full = [base stringByAppendingPathComponent:rel];
        (void)lchown(full.fileSystemRepresentation, uid, gid);
        ++count;
    }
    return {0, "chowned=" + std::to_string(count)};
}

id getLSWorkspace()
{
    dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices", RTLD_LAZY);
    dlopen("/System/Library/Frameworks/MobileCoreServices.framework/MobileCoreServices", RTLD_LAZY);
    Class cls = NSClassFromString(@"LSApplicationWorkspace");
    if (!cls) return nil;
    return message<id>(cls, "defaultWorkspace");
}

Result lsApps()
{
    id ws = getLSWorkspace();
    if (!ws) return failure(ENOENT, "LSApplicationWorkspace");
    NSArray *apps = message<NSArray *>(ws, "allInstalledApplications");
    std::string out;
    for (id app in apps) {
        NSString *bid = message<NSString *>(app, "bundleIdentifier");
        NSURL *url = message<NSURL *>(app, "bundleURL");
        std::string line = utf8(bid) + "\t" + utf8(url.path ?: @"") + "\n";
        if (out.size() + line.size() > kMaxRead) break;
        out += line;
    }
    return {0, out};
}

Result lsRebuildApps()
{
    id ws = getLSWorkspace();
    if (!ws) return failure(ENOENT, "LSApplicationWorkspace");
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    __block BOOL ok = NO;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        @autoreleasepool {
            @try {
                ok = message<BOOL>(ws, "_LSPrivateRebuildApplicationDatabasesForSystemApps:internal:user:", YES, YES, YES);
            } @catch (NSException *) {
                ok = NO;
            }
        }
        dispatch_semaphore_signal(done);
    });
    const long timedOut = dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 20LL * NSEC_PER_SEC));
    if (timedOut != 0) return {0, "rebuild=async_in_progress"};
    return {ok ? 0 : EIO, std::string("rebuild=") + (ok ? "1" : "0")};
}

Result registerApp(NSString *bundlePath)
{
    id ws = getLSWorkspace();
    if (!ws) return failure(ENOENT, "LSApplicationWorkspace");
    NSURL *url = [NSURL fileURLWithPath:bundlePath isDirectory:YES];
    BOOL ok = message<BOOL>(ws, "registerApplication:", url);
    return {ok ? 0 : EIO, std::string("registerApplication=") + (ok ? "1" : "0") + " path=" + utf8(bundlePath)};
}

Result lsRebuildUid(uint32_t targetUid)
{
    id ws = getLSWorkspace();
    if (!ws) return failure(ENOENT, "LSApplicationWorkspace");
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    __block BOOL ok = NO;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        @autoreleasepool {
            @try {
                uid_t u = static_cast<uid_t>(targetUid);
                ok = message<BOOL>(ws, "_LSPrivateRebuildApplicationDatabasesForSystemApps:internal:user:uid:", YES, YES, YES, &u);
            } @catch (NSException *) {
                ok = NO;
            }
        }
        dispatch_semaphore_signal(done);
    });
    const long timedOut = dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 20LL * NSEC_PER_SEC));
    if (timedOut != 0) return {0, "rebuild_uid=async_in_progress"};
    return {ok ? 0 : EIO, "rebuild_uid=" + std::to_string(ok ? 1 : 0)};
}

Result registerDict(NSString *bundleId, NSString *appPath, NSString *containerPath, NSString *appType)
{
    id ws = getLSWorkspace();
    if (!ws) return failure(ENOENT, "LSApplicationWorkspace");
    NSDictionary *dict = @{
        @"ApplicationType": appType,
        @"CFBundleIdentifier": bundleId,
        @"CodeInfoIdentifier": bundleId,
        @"CompatibilityState": @0,
        @"IsDeletable": @YES,
        @"Path": appPath,
        @"Container": containerPath,
        @"BundleContainer": containerPath,
        @"SequenceNumber": @0,
        @"IsDemotedPlaceholder": @NO,
        @"LSInstallType": @1,
        @"_LSBundlePath": appPath,
    };
    BOOL ok = message<BOOL>(ws, "registerApplicationDictionary:", dict);
    return {ok ? 0 : EIO, std::string("registerApplicationDictionary=") + (ok ? "1" : "0") + " id=" + utf8(bundleId)};
}

Result lsInstall(NSString *path, NSString *pkgType)
{
    id ws = getLSWorkspace();
    if (!ws) return failure(ENOENT, "LSApplicationWorkspace");
    NSURL *url = [NSURL fileURLWithPath:path];
    NSDictionary *opts = @{@"PackageType": pkgType};
    NSError *err = nil;
    BOOL ok = message<BOOL>(ws, "installApplication:withOptions:error:", url, opts, &err);
    std::string detail = ok ? "installed=1" : ("installed=0 err=" + utf8(err.description ?: @"nil"));
    return {ok ? 0 : EIO, detail};
}

Result openApp(NSString *bundleId)
{
    void *fbs = dlopen("/System/Library/PrivateFrameworks/FrontBoardServices.framework/FrontBoardServices", RTLD_LAZY);
    Class fbsCls = NSClassFromString(@"FBSSystemService");
    if (fbs && fbsCls) {
        id svc = message<id>(fbsCls, "sharedService");
        if (svc) {
            NSMutableDictionary *opts = [NSMutableDictionary dictionary];
            auto *unlockSym = reinterpret_cast<__unsafe_unretained NSString **>(dlsym(fbs, "FBSOpenApplicationOptionKeyUnlockDevice"));
            auto *promptSym = reinterpret_cast<__unsafe_unretained NSString **>(dlsym(fbs, "FBSOpenApplicationOptionKeyPromptUnlockDevice"));
            if (unlockSym && *unlockSym) opts[*unlockSym] = @YES;
            if (promptSym && *promptSym) opts[*promptSym] = @YES;
            dispatch_semaphore_t sem = dispatch_semaphore_create(0);
            __block std::string fbsRes = "fbs_ok";
            __block int fbsErr = 0;
            void (^cb)(NSError *) = ^(NSError *error) {
                if (error) {
                    fbsErr = EIO;
                    fbsRes = "fbs_err=" + utf8(error.description ?: @"err");
                }
                dispatch_semaphore_signal(sem);
            };
            message<void>(svc, "openApplication:options:withResult:", bundleId, opts, cb);
            if (dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 15LL * NSEC_PER_SEC)) == 0 && fbsErr == 0) {
                return {0, "opened via FBSSystemService(unlock): " + utf8(bundleId)};
            }
            if (fbsErr != 0) return {fbsErr, fbsRes};
        }
    }
    id ws = getLSWorkspace();
    if (ws) {
        BOOL ok = message<BOOL>(ws, "openApplicationWithBundleID:", bundleId);
        if (ok) return {0, "opened via LSApplicationWorkspace: " + utf8(bundleId)};
    }
    void *sbs = dlopen("/System/Library/PrivateFrameworks/SpringBoardServices.framework/SpringBoardServices", RTLD_LAZY);
    if (sbs) {
        using LaunchFn = int (*)(CFStringRef, Boolean);
        auto fn = reinterpret_cast<LaunchFn>(dlsym(sbs, "SBSLaunchApplicationWithIdentifier"));
        if (fn) {
            const int rc = fn((__bridge CFStringRef)bundleId, FALSE);
            return {rc == 0 ? 0 : EIO, "SBSLaunchApplicationWithIdentifier rc=" + std::to_string(rc)};
        }
    }
    return failure(EIO, "open-app failed");
}

Result displayInfo()
{
    dlopen("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", RTLD_LAZY);
    Class cls = NSClassFromString(@"CADisplay");
    if (!cls) return failure(ENOENT, "CADisplay");
    id mainDisplay = message<id>(cls, "mainDisplay");
    if (!mainDisplay) return failure(ENOENT, "mainDisplay");
    double refreshRate = message<double>(mainDisplay, "refreshRate");
    NSString *name = message<NSString *>(mainDisplay, "name");
    id curMode = message<id>(mainDisplay, "currentMode");
    NSString *desc = curMode ? message<NSString *>(curMode, "description") : @"nil";
    NSArray *modes = message<NSArray *>(mainDisplay, "availableModes");
    std::string out = "name=" + utf8(name) + " refreshRate=" + std::to_string(refreshRate) +
                      " hz=" + (refreshRate > 0 ? std::to_string(1.0 / refreshRate) : "0") +
                      " mode=" + utf8(desc) + " modes=" + std::to_string(modes.count);
    return {0, out};
}

Result execute(NSArray<NSString *> *args, const Connection &connection, uint32_t sequence)
{
    const std::string command = utf8(args[0]);
    const NSUInteger count = args.count;
    const std::string arg1 = count > 1 ? utf8(args[1]) : "";
    if (command == "binmode" && count == 2) {
        connection.setBinary(arg1 == "1");
        return {0, "binmode"};
    }
    if (command == "usb-bench" && count == 2) {
        unsigned mib = 0;
        if (!number(arg1, mib) || mib == 0 || mib > 64) return failure(EINVAL, "usb-bench MiB");
        if (!connection.isBinary()) return failure(EINVAL, "usb-bench requires binmode 1");
        return runUsbBench(connection, sequence, mib);
    }
    if (command == "ping" && count == 1) {
        const uint64_t uptime = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / NSEC_PER_MSEC;
        return {0, "pong pid=" + std::to_string(getpid()) + " uid=" + std::to_string(getuid()) +
            " uptime_ms=" + std::to_string(uptime) + " ip=" + addresses(true)};
    }
    if ((command == kWindowStart || command == kWindowEnd) && count == 2) {
        MetricsWindowReq window{};
        if (arg1.empty() || arg1.size() >= sizeof(window.name) ||
            arg1.size() != [args[1] lengthOfBytesUsingEncoding:NSUTF8StringEncoding]) {
            return failure(EINVAL, command.c_str());
        }
        window.start = command == kWindowStart;
        memcpy(window.name, arg1.data(), arg1.size());
        const int error = debugIoctl(kMetricsWindow, &window);
        if (error) return failure(error, command.c_str());
        return {0, command + " " + arg1};
    }
    if (command == "klog" && count <= 2) {
        unsigned limit = 65536;
        if (count == 2 && (!number(arg1, limit) || !limit || limit > kMaxRead))
            return failure(EINVAL, "klog byte limit");
        return kernelLog(limit);
    }
    if ((command == "ls" || command == "stat" || command == "cat" || command == "plist-dump") &&
        (arg1.empty() || arg1[0] != '/')) return failure(EINVAL, "absolute path required");
    if (command == "ls" && count == 2) return directoryList(arg1.c_str());
    if (command == "stat" && count == 2) return fileStat(arg1.c_str());
    if (command == "plist-dump" && count == 2) return plistDump(arg1.c_str());
    if (command == "cat" && count >= 2 && count <= 4) {
        uint64_t offset = 0;
        unsigned limit = 4096;
        if ((count >= 3 && !number(utf8(args[2]), offset)) ||
            (count == 4 && !number(utf8(args[3]), limit)) || limit > kMaxRead)
            return failure(EINVAL, "cat offset or byte limit");
        return fileBytes(arg1.c_str(), offset, limit, false);
    }
    if (command == "tu-set" && count == 2) return debugMarker(true, command, arg1);
    if ((command == "tu-get" || command == "tu-clear") && count == 1) return debugMarker(true, command, {});
    if ((command == "flush-get" || command == "flush-disable" || command == "flush-enable") && count == 1)
        return debugMarker(false, command, {});
    if (command == "ps" && count == 1) return processes({}, 0);
    if (command == "kill" && (count == 2 || count == 3)) {
        int sig = SIGTERM;
        if (arg1.empty() || (count == 3 && !number(utf8(args[2]), sig)) || sig <= 0 || sig >= NSIG)
            return failure(EINVAL, "kill target or signal");
        return processes(arg1, sig);
    }
    if (command == "ioreg" && count <= 2) return registry(count == 2 ? arg1 : "IOAcceleratorES");
    if (command == "pluginkit" && count == 2) return plugins(args[1]);
    if (command == "ls-rebuild" && count == 1) return fileStat("/private/var/ngpu/ls-store-rebuilt-1");
    if (command == "ifconfig" && count == 1) return {0, addresses(false)};
    if (command == "reboot" && count == 1) return {0, "orderly reboot", true};
    if ((command == "oslog-query" || command == "oslog-stream") && (count == 2 || count == 3)) {
        const bool stream = command == "oslog-stream";
        unsigned seconds = 0;
        if (!number(arg1, seconds) || !seconds || seconds > (stream ? 30U : 600U))
            return failure(EINVAL, "log interval");
        return systemLog(connection, sequence, stream, seconds, count == 3 ? args[2] : @"");
    }
    if (command == "screenshot" && (count == 1 || count == 2)) {
        uint32_t scale = 4;
        if (count == 2) {
            std::string_view sv = arg1;
            if (sv.substr(0, 6) == "scale=") sv.remove_prefix(6);
            if (!number(sv, scale) || (scale != 2 && scale != 4)) return failure(EINVAL, "screenshot scale");
        }
        return captureScreen(scale, 0, 0, 0, 0);
    }
    if (command == "screenshot-crop" && count == 5) {
        uint32_t x = 0, y = 0, w = 0, h = 0;
        if (!number(arg1, x) || !number(utf8(args[2]), y) ||
            !number(utf8(args[3]), w) || !number(utf8(args[4]), h))
            return failure(EINVAL, "screenshot-crop coordinates");
        return captureScreen(1, x, y, w, h);
    }
    if (command == "tap" && (count == 3 || count == 4)) {
        uint32_t x = 0, y = 0, holdMs = 60;
        if (!number(arg1, x) || !number(utf8(args[2]), y) ||
            (count == 4 && !number(utf8(args[3]), holdMs)))
            return failure(EINVAL, "tap arguments");
        return injectTap(x, y, holdMs);
    }
    if (command == "swipe" && (count == 5 || count == 6)) {
        uint32_t x1 = 0, y1 = 0, x2 = 0, y2 = 0, durMs = 300;
        if (!number(arg1, x1) || !number(utf8(args[2]), y1) ||
            !number(utf8(args[3]), x2) || !number(utf8(args[4]), y2) ||
            (count == 6 && !number(utf8(args[5]), durMs)))
            return failure(EINVAL, "swipe arguments");
        return injectSwipe(x1, y1, x2, y2, durMs);
    }
    if (command == "force-migration" && count == 2 && arg1 == "upgrade") {
        static dispatch_once_t dmOnce;
        static void *dm = nullptr;
        dispatch_once(&dmOnce, ^{
            dm = dlopen("/System/Library/PrivateFrameworks/DataMigration.framework/DataMigration", RTLD_NOW | RTLD_LOCAL);
        });
        if (!dm) return failure(ENOSYS, "DataMigration");
        using ForceFn = void (*)(uint32_t);
        ForceFn fn = reinterpret_cast<ForceFn>(dlsym(dm, "DMForceMigrationOnNextRebootWithUserDataDisposition"));
        if (!fn) return failure(ENOSYS, "DMForceMigrationOnNextRebootWithUserDataDisposition");
        fn(2U);
        return {0, "forced upgrade migration on next reboot"};
    }
    if (command == "clear-migration" && count == 1) {
        CFStringRef domain = CFSTR("com.apple.migration");
        CFStringRef user = CFSTR("mobile");
        CFPreferencesSetValue(CFSTR("LastSystemVersion"), CFSTR("21H461"), domain, user, kCFPreferencesCurrentHost);
        const Boolean ok = CFPreferencesSynchronize(domain, user, kCFPreferencesCurrentHost);
        static dispatch_once_t cfFlushOnce;
        using FlushFn = void (*)(CFStringRef, CFStringRef);
        static FlushFn flushFn = nullptr;
        dispatch_once(&cfFlushOnce, ^{
            flushFn = reinterpret_cast<FlushFn>(dlsym(RTLD_DEFAULT, "_CFPreferencesFlushCachesForIdentifier"));
        });
        if (flushFn) flushFn(domain, user);
        if (!ok) return failure(EIO, "CFPreferencesSynchronize");
        return {0, "cleared migration LastSystemVersion=21H461"};
    }
    if (command == "key" && (count == 2 || count == 3)) {
        uint32_t holdMs = 100;
        if (count == 3 && !number(utf8(args[2]), holdMs))
            return failure(EINVAL, "key hold_ms");
        return injectKey(arg1, holdMs);
    }
    if (command == "put-chunk" && (count == 4 || count == 5)) {
        uint64_t offset = 0;
        if (!number(utf8(args[2]), offset)) return failure(EINVAL, "put-chunk offset");
        const bool trunc = (count == 5 && utf8(args[4]) == "trunc");
        return putChunk(arg1, offset, args[3], trunc);
    }
    if (command == "untar-gz" && (count == 3 || count == 5)) {
        int uid = -1, gid = -1;
        if (count == 5 && (!number(utf8(args[3]), uid) || !number(utf8(args[4]), gid)))
            return failure(EINVAL, "untar-gz uid/gid");
        return untarGz(arg1, utf8(args[2]), uid, gid);
    }
    if (command == "rm-rf" && count == 2) return rmTree(arg1);
    if (command == "chown-r" && count == 4) {
        unsigned uid = 0, gid = 0;
        if (!number(utf8(args[2]), uid) || !number(utf8(args[3]), gid))
            return failure(EINVAL, "chown-r uid/gid");
        return chownTree(arg1, static_cast<uid_t>(uid), static_cast<gid_t>(gid));
    }
    if (command == "ls-apps" && count == 1) return lsApps();
    if (command == "ls-rebuild-apps" && count == 1) return lsRebuildApps();
    if (command == "ls-rebuild-uid" && count == 2) {
        unsigned uid = 501;
        if (!number(arg1, uid)) return failure(EINVAL, "ls-rebuild-uid");
        return lsRebuildUid(uid);
    }
    if (command == "register-app" && count == 2) return registerApp(args[1]);
    if (command == "register-dict" && (count == 4 || count == 5)) {
        return registerDict(args[1], args[2], args[3], count == 5 ? args[4] : @"User");
    }
    if (command == "ls-install" && (count == 2 || count == 3)) {
        return lsInstall(args[1], count == 3 ? args[2] : @"Developer");
    }
    if (command == "open-app" && count == 2) return openApp(args[1]);
    if (command == "display-info" && count == 1) return displayInfo();
    return failure(EINVAL, "command or arguments");
}

bool request(const Connection &connection, std::string_view frame)
{
    if (frame.substr(0, 4) != "REQ ") return false;
    const size_t space = frame.find(' ', 4);
    uint32_t sequence = 0;
    if (space == std::string_view::npos || !number(frame.substr(4, space - 4), sequence)) return false;
    frame.remove_prefix(space + 1);
    Result result;
    @autoreleasepool {
        NSData *data = [[NSData alloc] initWithBytesNoCopy:const_cast<char *>(frame.data())
                                                  length:frame.size() freeWhenDone:NO];
        id args = [NSJSONSerialization JSONObjectWithData:data options:0 error:nullptr];
        if (![args isKindOfClass:NSArray.class] || ![args count] || [args count] > 8)
            return connection.respond(sequence, "ERR", "invalid command array");
        for (id arg in args) {
            if (![arg isKindOfClass:NSString.class] || [arg length] > kMaxRequest ||
                [arg rangeOfString:[NSString stringWithFormat:@"%C", unichar(0)]].location != NSNotFound)
                return connection.respond(sequence, "ERR", "invalid argument");
        }
        if (!connection.alive()) return false;
        @try {
            result = execute(args, connection, sequence);
        } @catch (NSException *ex) {
            const std::string reason = utf8(ex.reason ?: ex.name ?: @"NSException");
            result = failure(EFAULT, reason.c_str());
        }
    }
    const bool sent = connection.respond(sequence, result.error ? "ERR" : "OK", result.body);
    std::string().swap(result.body);
    if (sent && result.restart) {
        usleep(250000);
        (void)reboot(0);
    }
    return sent;
}

void usbServer()
{
    for (;;) {
        Descriptor fd(open(kDebugNode, O_RDWR | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW));
        if (!fd) {
            usleep(100000);
            continue;
        }
        {
            std::unique_lock<std::shared_mutex> lock(debugFdLock);
            gDebugFd = fd.get();
        }
        uint32_t epoch = 0;
        std::string frame;
        bool collecting = false;
        Connection connection{fd.get(), true, epoch, nullptr};
        for (;;) {
            uint32_t current = 0;
            if (ioctl(fd.get(), kEpoch, &current) != 0) break;
            if (current != epoch) {
                epoch = current;
                collecting = false;
                frame.clear();
                connection.epoch = current;
                connection.setBinary(false);
            }
            char data[4096];
            const ssize_t count = read(fd.get(), data, sizeof(data));
            if (count <= 0) {
                if (count < 0 && errno != EAGAIN && errno != EINTR) break;
                usleep(2000);
                continue;
            }
            if (!connection.alive()) continue;
            for (ssize_t index = 0; index < count; ++index) {
                const char byte = data[index];
                if (byte == kFrameStart) {
                    frame.clear();
                    collecting = true;
                } else if (byte == kFrameEnd && collecting) {
                    collecting = false;
                    if (std::string_view(frame).substr(0, kMagic.size()) == kMagic)
                        request(connection, std::string_view(frame).substr(kMagic.size()));
                    frame.clear();
                } else if (collecting && frame.size() < kMaxRequest) {
                    frame += byte;
                } else if (collecting) {
                    collecting = false;
                    frame.clear();
                }
            }
        }
        {
            std::unique_lock<std::shared_mutex> lock(debugFdLock);
            gDebugFd = -1;
        }
        usleep(100000);
    }
}

void tcpServer()
{
    constexpr int on = 1;
    for (;;) {
        const unsigned interface = if_nametoindex("en0");
        if (!interface) {
            usleep(250000);
            continue;
        }
        Descriptor listener(socket(AF_INET, SOCK_STREAM, 0));
        sockaddr_in address = {};
        address.sin_len = sizeof(address);
        address.sin_family = AF_INET;
        address.sin_port = htons(kPort);
        address.sin_addr.s_addr = htonl(INADDR_ANY);
        if (!listener || fcntl(listener.get(), F_SETFL, O_NONBLOCK) != 0 ||
            setsockopt(listener.get(), SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on)) != 0 ||
            setsockopt(listener.get(), IPPROTO_IP, IP_BOUND_IF, &interface, sizeof(interface)) != 0 ||
            bind(listener.get(), reinterpret_cast<sockaddr *>(&address), sizeof(address)) != 0 ||
            listen(listener.get(), 4) != 0) {
            usleep(250000);
            continue;
        }
        while (if_nametoindex("en0") == interface) {
            pollfd event{listener.get(), POLLIN, 0};
            const int ready = poll(&event, 1, 250);
            if (ready < 0 && errno == EINTR) continue;
            if (ready < 0 || (event.revents & (POLLERR | POLLHUP | POLLNVAL))) break;
            if (!(event.revents & POLLIN)) continue;
            Descriptor client(accept(listener.get(), nullptr, nullptr));
            if (!client) {
                if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR ||
                    errno == ECONNABORTED || errno == ECONNRESET) continue;
                break;
            }
            if (setsockopt(client.get(), SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof(on)) != 0 ||
                fcntl(client.get(), F_SETFL, O_NONBLOCK) != 0) continue;
            TcpSession session;
            if (!session.handshake(client.get())) continue;
            const Connection connection{client.get(), false, 0, &session};
            std::string line;
            while (session.recvRecord(line, 60000) && request(connection, line)) {}
        }
        usleep(250000);
    }
}

} // namespace

extern "C" bool nativeElishDebugStart()
{
    signal(SIGPIPE, SIG_IGN);
    if (!enabled()) return false;
    static int lockFd = -1;
    if (lockFd >= 0) return false;
    const int fd = open("/private/var/tmp/elish-debug.lock", O_CREAT | O_RDWR | O_CLOEXEC, 0600);
    if (fd < 0 || flock(fd, LOCK_EX | LOCK_NB) != 0) {
        if (fd >= 0) close(fd);
        return false;
    }
    lockFd = fd;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ usbServer(); });
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ tcpServer(); });
    return true;
}
