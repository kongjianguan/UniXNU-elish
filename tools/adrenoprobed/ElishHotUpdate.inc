#include <set>
#include <map>
#include <notify.h>
#include <sys/clonefile.h>
#include <sys/stdio.h>
#include <tuple>
#include <vector>
#include "ElishHotUpdatePolicy.inc"
#include "PerformanceTrust.h"

namespace hotupdate {

struct archive;
struct archive_entry;

extern "C" {
extern char **environ;
struct archive *archive_read_new(void);
int archive_read_support_filter_gzip(struct archive *);
int archive_read_support_format_tar(struct archive *);
int archive_read_open_filename(struct archive *, const char *, size_t);
int archive_read_next_header(struct archive *, struct archive_entry **);
ssize_t archive_read_data(struct archive *, void *, size_t);
int archive_read_close(struct archive *);
int archive_read_free(struct archive *);
const char *archive_error_string(struct archive *);
const char *archive_entry_pathname(struct archive_entry *);
mode_t archive_entry_filetype(struct archive_entry *);
mode_t archive_entry_perm(struct archive_entry *);
int64_t archive_entry_size(struct archive_entry *);
}

constexpr char kRoot[] = "/private/var/ngpu/hotupdate";
constexpr char kStatePath[] = "/private/var/ngpu/hotupdate/state.json";
constexpr char kDebugLockPath[] = "/private/var/tmp/elish-debug.lock";
constexpr char kDebugServicePath[] = "/private/var/ngpu/bin/adrenoprobed";
constexpr const char *kRefreshNotification = "com.apple.springboard.finishedstartup";
constexpr size_t kMaxManifest = 1024 * 1024;
constexpr size_t kMaxArchive = 256ULL * 1024 * 1024;
constexpr size_t kMaxFiles = 64;
constexpr uint64_t kPendingCommitSeconds = 45;
#ifndef ELISH_HOTUPDATE_BUILD_ID
#define ELISH_HOTUPDATE_BUILD_ID "0000"
#endif
[[gnu::used]] constexpr char kHotUpdateBuildMarker[] = "elish-hotupdate-marker:" ELISH_HOTUPDATE_BUILD_ID;
[[gnu::used]] constexpr char kHotUpdateCommandInventory[] =
    "hotupdate-status hotupdate-begin hotupdate-prepare hotupdate-activate "
    "hotupdate-commit hotupdate-rollback hotupdate-clean";

struct CodeInfo {
    bool ok = false;
    std::string identifier;
    std::string cdhash;
    std::string error;
};

std::string toHex(const unsigned char *bytes, size_t length)
{
    static const char digits[] = "0123456789abcdef";
    std::string out(length * 2, '0');
    for (size_t i = 0; i < length; ++i) {
        out[2 * i] = digits[bytes[i] >> 4];
        out[2 * i + 1] = digits[bytes[i] & 0x0f];
    }
    return out;
}

std::string sha256(NSData *data)
{
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.bytes, static_cast<CC_LONG>(data.length), digest);
    return toHex(digest, sizeof(digest));
}

bool isHex(std::string_view value, size_t length)
{
    if (value.size() != length) return false;
    for (char ch : value) {
        if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) return false;
    }
    return true;
}

Result jsonResponse(id value)
{
    if (!value || ![NSJSONSerialization isValidJSONObject:value]) return failure(EINVAL, "JSON value");
    NSData *data = [NSJSONSerialization dataWithJSONObject:value options:NSJSONWritingSortedKeys error:nil];
    if (!data) return failure(EIO, "JSON encode");
    return {0, std::string(static_cast<const char *>(data.bytes), data.length)};
}

bool fileExists(const std::string &path)
{
    struct stat st = {};
    return lstat(path.c_str(), &st) == 0;
}

bool safeName(NSString *value)
{
    if (![value isKindOfClass:NSString.class] || value.length < 1 || value.length > 64) return false;
    for (NSUInteger i = 0; i < value.length; ++i) {
        unichar ch = [value characterAtIndex:i];
        if (!((ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') ||
              (ch >= '0' && ch <= '9') || ch == '.' || ch == '_' || ch == '-')) return false;
    }
    return ![value isEqual:@"."] && ![value isEqual:@".."];
}

bool safeRelativePath(NSString *value)
{
    if (![value isKindOfClass:NSString.class] || value.length < 1 || value.length > 512) return false;
    const char *text = value.UTF8String;
    if (!text || text[0] == '/') return false;
    for (size_t i = 0; text[i]; ++i) {
        unsigned char ch = static_cast<unsigned char>(text[i]);
        if (ch < 0x21 || ch > 0x7e) return false;
    }
    for (NSString *part in [value componentsSeparatedByString:@"/"]) {
        if (!part.length || [part isEqual:@"."] || [part isEqual:@".."]) return false;
    }
    return true;
}

Result ensureDirectory(const std::string &path, mode_t mode, bool create)
{
    struct stat st = {};
    if (lstat(path.c_str(), &st) == 0) {
        if (!S_ISDIR(st.st_mode) || st.st_uid != 0 || (st.st_mode & 07777) != mode)
            return failure(EPERM, "directory identity");
        return {0, {}};
    }
    if (errno != ENOENT || !create) return failure(errno, "directory lookup");
    if (mkdir(path.c_str(), mode) != 0) return failure(errno, "mkdir");
    if (chmod(path.c_str(), mode) != 0) return failure(errno, "chmod");
    if (lstat(path.c_str(), &st) != 0 || !S_ISDIR(st.st_mode) || st.st_uid != 0 ||
        (st.st_mode & 07777) != mode) return failure(EPERM, "directory readback");
    return {0, {}};
}

Result ensureRoot()
{
    struct stat parent = {};
    if (lstat("/private/var/ngpu", &parent) || !S_ISDIR(parent.st_mode) || parent.st_uid != 0 ||
        (parent.st_mode & 0022)) return failure(EPERM, "ngpu root");
    Result result = ensureDirectory(kRoot, 0700, true);
    if (result.error) return result;
    for (const char *name : {"incoming", "backups", "journal", "committed", "watchdog"}) {
        result = ensureDirectory(std::string(kRoot) + "/" + name, 0700, true);
        if (result.error) return result;
    }
    return {0, {}};
}

void syncDirectory(const std::string &path)
{
    int fd = open(path.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (fd >= 0) {
        (void)fsync(fd);
        close(fd);
    }
}

Result writeAtomic(const std::string &path, NSData *data, mode_t mode)
{
    std::string parent = path.substr(0, path.find_last_of('/'));
    static std::atomic<unsigned> serial{0};
    std::string temp = path + ".tmp." + std::to_string(getpid()) + "." + std::to_string(serial.fetch_add(1));
    int fd = open(temp.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (fd < 0) return failure(errno, "atomic temp open");
    size_t done = 0;
    const unsigned char *bytes = static_cast<const unsigned char *>(data.bytes);
    while (done < data.length) {
        ssize_t count = write(fd, bytes + done, data.length - done);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) {
            int error = count ? errno : EIO;
            close(fd);
            unlink(temp.c_str());
            return failure(error, "atomic write");
        }
        done += static_cast<size_t>(count);
    }
    if (fchmod(fd, mode) || fsync(fd)) {
        int error = errno;
        close(fd);
        unlink(temp.c_str());
        return failure(error, "atomic sync");
    }
    close(fd);
    if (rename(temp.c_str(), path.c_str()) != 0) {
        int error = errno;
        unlink(temp.c_str());
        return failure(error, "atomic rename");
    }
    syncDirectory(parent);
    return {0, {}};
}

Result readBounded(const std::string &path, size_t maximum, NSData **output, mode_t *modeOut = nullptr)
{
    int fd = open(path.c_str(), O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return failure(errno, "file open");
    struct stat st = {};
    if (fstat(fd, &st)) {
        int error = errno;
        close(fd);
        return failure(error, "file stat");
    }
    if (!S_ISREG(st.st_mode) || st.st_uid != 0 || st.st_nlink != 1 || (st.st_mode & 0022) || st.st_size < 0 ||
        static_cast<uint64_t>(st.st_size) > maximum) {
        close(fd);
        return failure(EPERM, "file identity or size");
    }
    NSMutableData *data = [NSMutableData dataWithLength:static_cast<NSUInteger>(st.st_size)];
    unsigned char *bytes = static_cast<unsigned char *>(data.mutableBytes);
    size_t done = 0;
    while (done < data.length) {
        ssize_t count = read(fd, bytes + done, data.length - done);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) {
            int error = count ? errno : EIO;
            close(fd);
            return failure(error, "file read");
        }
        done += static_cast<size_t>(count);
    }
    close(fd);
    if (modeOut) *modeOut = st.st_mode & 07777;
    *output = data;
    return {0, {}};
}

bool withinRoot(const std::string &path)
{
    const size_t length = strlen(kRoot);
    return path.compare(0, length, kRoot) == 0 && (path.size() == length || path[length] == '/');
}

Result removeTree(const std::string &path)
{
    if (!withinRoot(path) || path == kRoot) return failure(EPERM, "remove outside root");
    NSError *error = nil;
    if (![NSFileManager.defaultManager removeItemAtPath:[NSString stringWithUTF8String:path.c_str()] error:&error]) {
        if (error && error.code == NSFileReadNoSuchFileError) return {0, {}};
        return failure(error ? static_cast<int>(error.code) : EIO, "remove tree");
    }
    return {0, {}};
}

NSDictionary *policyDocument()
{
    static dispatch_once_t once;
    static NSDictionary *document;
    dispatch_once(&once, ^{
        NSData *data = [NSData dataWithBytes:kHotUpdatePolicyJson length:strlen(kHotUpdatePolicyJson)];
        id parsed = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if ([parsed isKindOfClass:NSDictionary.class]) document = parsed;
    });
    return document;
}

NSDictionary *componentPolicy(NSString *identifier)
{
    NSDictionary *document = policyDocument();
    for (NSDictionary *entry in document[@"components"]) {
        if ([entry[@"id"] isEqual:identifier]) return entry;
    }
    return nil;
}

NSDictionary *ownerKey()
{
    return policyDocument()[@"owner_key"];
}

NSData *publicKey()
{
    NSDictionary *key = ownerKey();
    if (![key[@"algorithm"] isEqual:@"ed25519"] || ![key[@"public_key"] isKindOfClass:NSString.class]) return nil;
    NSData *raw = [[NSData alloc] initWithBase64EncodedString:key[@"public_key"] options:0];
    return raw.length==32 && [eptrust::digest(raw) isEqual:key[@"key_id"]] ? raw : nil;
}

CodeInfo inspectCode(NSString *component,const std::string &path,bool directory)
{
    @autoreleasepool {
        NSString *file = [NSString stringWithUTF8String:path.c_str()];
        int32_t status;
        NSDictionary *info = eptrust::signing(file,directory,status);
        if (!info) return {false,{},{},"signature validity status="+std::to_string(status)};
        NSString *identifier = info[(__bridge id)eptrust::kSecCodeInfoIdentifier];
        NSData *cd = info[(__bridge id)eptrust::kSecCodeInfoUnique];
        if (![identifier isKindOfClass:NSString.class] || !identifier.length ||
            ![cd isKindOfClass:NSData.class] || cd.length!=20) return {false,{},{},"missing code identity"};
#ifdef ELISH_MONITOR_SHA
        if ([component isEqual:@"elish-performance-app"]) {
            NSDictionary *record = eptrust::manifest(eptrust::receipt(file),publicKey());
            if (!eptrust::grants() || !eptrust::validate(file,record,info,eptrust::grants()))
                return {false,{},{},"application owner receipt or signed files"};
        } else if ([component isEqual:@"elish-performanced"] && path=="/private/var/ngpu/bin/elish-performanced") {
            if (fileDigest(path.c_str()).body!=kMonitorDigest) return {false,{},{},"monitor identity"};
        } else
#else
        (void)component;
#endif
        if (status) return {false,{},{},"signature validity status="+std::to_string(status)};
        return {true,identifier.UTF8String,eptrust::hex(cd).UTF8String,{}};
    }
}

Result incomingDirectory(NSString *transaction, std::string &path)
{
    if (!safeName(transaction)) return failure(EINVAL, "transaction name");
    path = std::string(kRoot) + "/incoming/" + transaction.UTF8String;
    return ensureDirectory(path, 0700, false);
}

class LockGuard {
public:
    explicit LockGuard(int fd = -1) : fd_(fd) {}
    ~LockGuard() { if (fd_ >= 0) close(fd_); }
    LockGuard(const LockGuard &) = delete;
    LockGuard &operator=(const LockGuard &) = delete;
    int release() { int fd = fd_; fd_ = -1; return fd; }
private:
    int fd_;
};

Result acquireLock(int *fdOut)
{
    int fd = open(eptrust::lockPath,O_RDWR|O_CREAT|O_CLOEXEC|O_NOFOLLOW,0600);
    if (fd < 0) return failure(errno, "lock open");
    struct stat st = {};
    if (fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_uid || st.st_nlink!=1 || (st.st_mode&07777)!=0600) {
        close(fd);
        return failure(EPERM, "lock identity");
    }
    while (flock(fd, LOCK_EX) != 0) {
        if (errno == EINTR) continue;
        int error = errno;
        close(fd);
        return failure(error, "lock acquire");
    }
    *fdOut = fd;
    return {0, {}};
}

Result loadJSONFile(const std::string &path, size_t maximum, NSDictionary **out)
{
    NSData *data = nil;
    Result read = readBounded(path, maximum, &data);
    if (read.error) return read;
    id value = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
    if (![value isKindOfClass:NSDictionary.class]) return failure(EPROTO, "JSON object");
    *out = value;
    return {0, {}};
}

NSMutableDictionary *freshState()
{
    return [@{@"format": @"elish-hotupdate-state/1",
              @"components": [NSMutableDictionary dictionary]} mutableCopy];
}

Result loadState(NSMutableDictionary **out)
{
    if (!fileExists(kStatePath)) {
        *out = freshState();
        return {0, {}};
    }
    NSDictionary *document = nil;
    Result result = loadJSONFile(kStatePath, 1024 * 1024, &document);
    if (result.error) return result;
    if (![document[@"format"] isEqual:@"elish-hotupdate-state/1"] ||
        ![document[@"components"] isKindOfClass:NSDictionary.class]) return failure(EPROTO, "state format");
    *out = [document mutableCopy];
    (*out)[@"components"] = [document[@"components"] mutableCopy];
    return {0, {}};
}

Result saveState(NSDictionary *state)
{
    NSData *data = [NSJSONSerialization dataWithJSONObject:state options:NSJSONWritingSortedKeys error:nil];
    if (!data) return failure(EIO, "state encode");
    NSMutableData *bytes = [data mutableCopy];
    [bytes appendBytes:"\n" length:1];
    return writeAtomic(kStatePath, bytes, 0600);
}

std::string journalPath(NSString *component)
{
    return std::string(kRoot) + "/journal/" + component.UTF8String + ".json";
}

Result loadJournal(NSString *component, NSDictionary **out)
{
    std::string path = journalPath(component);
    if (!fileExists(path)) {
        *out = nil;
        return {0, {}};
    }
    return loadJSONFile(path, 2 * 1024 * 1024, out);
}

Result requireIdleComponent(NSString *component)
{
    NSDictionary *journal = nil;
    Result loaded = loadJournal(component, &journal);
    if (loaded.error) return loaded;
    if (journal && ![journal[@"state"] isEqual:@"committed"] && ![journal[@"state"] isEqual:@"rolled_back"])
        return failure(EBUSY, "pending transaction for component");
    return {0, {}};
}

Result manifestFiles(NSString *component, NSDictionary *manifest, std::map<std::string, NSDictionary *> &out)
{
    NSDictionary *policy = componentPolicy(component);
    if (!policy) return failure(ENOENT, "component policy");
    NSArray *expected = policy[@"files"];
    NSArray *actual = manifest[@"files"];
    if (![expected isKindOfClass:NSArray.class] || ![actual isKindOfClass:NSArray.class] ||
        expected.count != actual.count || expected.count > kMaxFiles) return failure(EINVAL, "manifest file inventory");
    std::map<std::string, NSNumber *> modes;
    for (NSDictionary *row in expected) {
        NSString *path = row[@"path"];
        if (!safeRelativePath(path) || modes.count(path.UTF8String)) return failure(EINVAL, "policy file path");
        modes[path.UTF8String] = row[@"mode"];
    }
    uint64_t total = 0;
    for (NSDictionary *row in actual) {
        if (![row isKindOfClass:NSDictionary.class]) return failure(EINVAL, "manifest file entry");
        NSString *path = row[@"path"];
        NSString *digest = row[@"sha256"];
        NSNumber *bytes = row[@"bytes"];
        NSNumber *mode = row[@"mode"];
        if (!safeRelativePath(path) || !modes.count(path.UTF8String)) return failure(EINVAL, "manifest file path");
        if (![digest isKindOfClass:NSString.class] || !isHex(digest.UTF8String, 64) ||
            ![bytes isKindOfClass:NSNumber.class] || ![mode isKindOfClass:NSNumber.class] ||
            bytes.longLongValue < 0 || mode.unsignedIntValue != modes[path.UTF8String].unsignedIntValue ||
            out.count(path.UTF8String)) return failure(EINVAL, "manifest file metadata");
        if (bytes.unsignedLongLongValue > kMaxArchive - total) return failure(EOVERFLOW, "manifest payload bytes");
        total += bytes.unsignedLongLongValue;
        out[path.UTF8String] = row;
    }
    if (out.size() != modes.size()) return failure(EINVAL, "manifest file count");
    return {0, {}};
}

bool artifactCodePath(NSDictionary *policy, NSString *path, const std::string &artifact, std::string &full)
{
    NSString *artifactRoot = policy[@"artifact_root"];
    bool directory = [policy[@"files"][0][@"path"] rangeOfString:@"/"].location != NSNotFound;
    if (!directory) {
        if (![path isEqual:artifactRoot]) return false;
        full = artifact;
        return true;
    }
    std::string root = artifactRoot.UTF8String;
    if ([path isEqual:artifactRoot]) {
        full = artifact;
        return true;
    }
    if (![path hasPrefix:[artifactRoot stringByAppendingString:@"/"]]) return false;
    std::string relative = path.UTF8String;
    full = artifact + "/" + relative.substr(root.size() + 1);
    return true;
}

bool canonicalCodeIdentity(NSArray *rows, std::string &identity)
{
    if (![rows isKindOfClass:NSArray.class] || !rows.count) return false;
    std::vector<std::tuple<std::string, std::string, std::string, std::string>> items;
    std::set<std::string> paths;
    for (id value in rows) {
        if (![value isKindOfClass:NSDictionary.class]) return false;
        NSDictionary *row = value;
        NSString *path = row[@"path"];
        NSString *kind = row[@"kind"];
        NSString *identifier = row[@"identifier"];
        NSString *cdhash = row[@"cdhash"];
        if (!safeRelativePath(path) || !paths.insert(path.UTF8String).second) return false;
        if (![kind isKindOfClass:NSString.class] || (![kind isEqual:@"file"] && ![kind isEqual:@"bundle"]))
            return false;
        if (![identifier isKindOfClass:NSString.class] || !identifier.length || identifier.length > 128 ||
            [identifier rangeOfCharacterFromSet:[NSCharacterSet controlCharacterSet]].location != NSNotFound)
            return false;
        if (![cdhash isKindOfClass:NSString.class] || !isHex(cdhash.UTF8String, 40)) return false;
        items.emplace_back(path.UTF8String, kind.UTF8String, identifier.UTF8String, cdhash.UTF8String);
    }
    std::sort(items.begin(), items.end(), [](const auto &left, const auto &right) {
        return std::get<0>(left) < std::get<0>(right);
    });
    CC_SHA256_CTX context;
    CC_SHA256_Init(&context);
    for (const auto &item : items) {
        for (const std::string *field : {&std::get<0>(item), &std::get<1>(item), &std::get<2>(item), &std::get<3>(item)}) {
            CC_SHA256_Update(&context, field->data(), static_cast<CC_LONG>(field->size()));
            const unsigned char separator = 0;
            CC_SHA256_Update(&context, &separator, 1);
        }
    }
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(digest, &context);
    identity = toHex(digest, sizeof(digest));
    return true;
}

Result verifyArtifactCodeObjects(NSString *component, const std::string &artifact, NSArray *actual)
{
    NSDictionary *policy = componentPolicy(component);
    NSArray *expected = policy[@"code_objects"];
    if (!policy || ![expected isKindOfClass:NSArray.class] || ![actual isKindOfClass:NSArray.class] ||
        expected.count != actual.count) return failure(EINVAL, "code object inventory");
    for (NSDictionary *policyObject in expected) {
        NSString *path = policyObject[@"path"];
        NSString *identifier = policyObject[@"identifier"];
        NSString *kind = policyObject[@"kind"];
        NSDictionary *match = nil;
        for (NSDictionary *entry in actual) {
            if (![entry isKindOfClass:NSDictionary.class]) return failure(EINVAL, "code object entry");
            if ([entry[@"path"] isEqual:path] && [entry[@"identifier"] isEqual:identifier] &&
                [entry[@"kind"] isEqual:kind]) {
                match = entry;
                break;
            }
        }
        if (!match || !safeRelativePath(path)) return failure(EINVAL, "code object binding");
        NSString *cdhash = match[@"cdhash"];
        if (![cdhash isKindOfClass:NSString.class] || !isHex(cdhash.UTF8String, 40))
            return failure(EINVAL, "code object digest");
        std::string full;
        if (!artifactCodePath(policy, path, artifact, full)) return failure(EINVAL, "code object path");
        CodeInfo info = inspectCode(component,full,[kind isEqual:@"bundle"]);
        if (!info.ok) return failure(EAUTH, info.error.c_str());
        if (info.identifier != identifier.UTF8String || info.cdhash != cdhash.UTF8String)
            return failure(EAUTH, "code object signature mismatch");
    }
    return {0, {}};
}

Result captureArtifactCodeObjects(NSString *component, const std::string &artifact, NSArray **out)
{
    NSDictionary *policy = componentPolicy(component);
    if (!policy) return failure(ENOENT, "component policy");
    NSMutableArray *rows = [NSMutableArray array];
    for (NSDictionary *entry in policy[@"code_objects"]) {
        NSString *path = entry[@"path"];
        NSString *identifier = entry[@"identifier"];
        NSString *kind = entry[@"kind"];
        std::string full;
        if (!artifactCodePath(policy, path, artifact, full)) return failure(EINVAL, "code object path");
        CodeInfo info = inspectCode(component,full,[kind isEqual:@"bundle"]);
        if (!info.ok) return failure(EAUTH, info.error.c_str());
        if (info.identifier != identifier.UTF8String) return failure(EAUTH, "code object identifier");
        [rows addObject:@{@"path": path, @"kind": kind, @"identifier": identifier,
                          @"cdhash": [NSString stringWithUTF8String:info.cdhash.c_str()]}];
    }
    *out = rows;
    return {0, {}};
}

Result scanPayload(const std::string &payload, const std::string &prefix,
                   const std::map<std::string, NSDictionary *> &expected,
                   const std::set<std::string> &allowedDirs, std::set<std::string> &seen)
{
    std::string directory = prefix.empty() ? payload : payload + "/" + prefix;
    struct stat root = {};
    if (lstat(directory.c_str(), &root) || !S_ISDIR(root.st_mode) || root.st_uid != 0 ||
        (root.st_mode & 0022)) return failure(EPERM, "payload root");
    DIR *dir = opendir(directory.c_str());
    if (!dir) return failure(errno, "payload scan");
    struct dirent *entry;
    while ((entry = readdir(dir))) {
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..")) continue;
        std::string rel = prefix.empty() ? entry->d_name : prefix + "/" + entry->d_name;
        std::string full = payload + "/" + rel;
        struct stat st = {};
        if (lstat(full.c_str(), &st) != 0) {
            int error = errno;
            closedir(dir);
            return failure(error, "payload entry");
        }
        if (S_ISLNK(st.st_mode) || (!S_ISREG(st.st_mode) && !S_ISDIR(st.st_mode))) {
            closedir(dir);
            return failure(EPERM, "payload special entry");
        }
        if (st.st_uid != 0) {
            closedir(dir);
            return failure(EPERM, "payload owner");
        }
        if (S_ISDIR(st.st_mode)) {
            if ((st.st_mode & 0022) || !allowedDirs.count(rel)) {
                closedir(dir);
                return failure(EPERM, "unexpected payload directory");
            }
            Result nested = scanPayload(payload, rel, expected, allowedDirs, seen);
            if (nested.error) {
                closedir(dir);
                return nested;
            }
        } else {
            auto found = expected.find(rel);
            NSNumber *expectedMode = found == expected.end() ? nil : (NSNumber *)found->second[@"mode"];
            if (found == expected.end() || st.st_nlink != 1 ||
                (st.st_mode & 07777) != expectedMode.unsignedIntValue) {
                closedir(dir);
                return failure(EPERM, "unexpected payload file or mode");
            }
            seen.insert(rel);
        }
    }
    closedir(dir);
    return {0, {}};
}

Result verifyFileDigest(const std::string &path, NSDictionary *entry)
{
    struct stat st = {};
    if (lstat(path.c_str(), &st) || !S_ISREG(st.st_mode) || st.st_uid != 0 || st.st_nlink != 1)
        return failure(EPERM, "file identity");
    NSNumber *expectedMode = (NSNumber *)entry[@"mode"];
    if (![expectedMode isKindOfClass:NSNumber.class] ||
        (st.st_mode & 07777) != expectedMode.unsignedIntValue)
        return failure(EPERM, "file mode");
    Result digest = fileDigest(path.c_str());
    if (digest.error) return digest;
    NSNumber *expectedBytes = (NSNumber *)entry[@"bytes"];
    if (digest.body != [entry[@"sha256"] UTF8String] ||
        static_cast<uint64_t>(st.st_size) != expectedBytes.unsignedLongLongValue)
        return failure(EAUTH, "file digest mismatch");
    return {0, {}};
}

Result verifyPayload(const std::string &payload, NSString *component, NSDictionary *manifest)
{
    std::map<std::string, NSDictionary *> files;
    Result result = manifestFiles(component, manifest, files);
    if (result.error) return result;
    std::set<std::string> allowedDirs, seen;
    for (const auto &item : files) {
        std::string current = item.first;
        while (current.find('/') != std::string::npos) {
            current = current.substr(0, current.find_last_of('/'));
            allowedDirs.insert(current);
        }
    }
    result = scanPayload(payload, "", files, allowedDirs, seen);
    if (result.error) return result;
    if (seen.size() != files.size()) return failure(EINVAL, "payload file count");
    for (const auto &item : files) {
        result = verifyFileDigest(payload + "/" + item.first, item.second);
        if (result.error) return result;
    }
    NSString *artifactRoot = componentPolicy(component)[@"artifact_root"];
    result = verifyArtifactCodeObjects(component, payload + "/" + artifactRoot.UTF8String, manifest[@"code_objects"]);
    if (result.error) return result;
    std::string identity;
    if (!canonicalCodeIdentity(manifest[@"code_objects"], identity) ||
        ![manifest[@"identity_sha256"] isKindOfClass:NSString.class] ||
        identity != [manifest[@"identity_sha256"] UTF8String])
        return failure(EAUTH, "identity digest");
    return {0, {}};
}

Result verifyArchiveAndManifest(NSString *component, NSString *transaction, std::string &incoming,
                                NSDictionary **manifestOut)
{
    Result result = incomingDirectory(transaction, incoming);
    if (result.error) return result;
    NSData *manifestData = nil;
    NSData *signature = nil;
    result = readBounded(incoming + "/manifest.json", kMaxManifest, &manifestData);
    if (result.error) return result;
    result = readBounded(incoming + "/manifest.sig", 64, &signature);
    if (result.error) return result;
    if (!eptrust::signature(publicKey(),manifestData,signature)) return failure(EAUTH,"manifest signature rejected");
    id parsed = [NSJSONSerialization JSONObjectWithData:manifestData options:0 error:nil];
    if (![parsed isKindOfClass:NSDictionary.class]) return failure(EPROTO, "manifest JSON");
    NSDictionary *manifest = parsed;
    if (![manifest[@"format"] isEqual:@"elish-hotupdate/1"] ||
        ![manifest[@"component"] isEqual:component] || ![manifest[@"transaction"] isEqual:transaction] ||
        ![manifest[@"key_id"] isEqual:ownerKey()[@"key_id"]])
        return failure(EAUTH, "manifest identity");
    NSDictionary *archive = manifest[@"archive"];
    if (![archive isKindOfClass:NSDictionary.class] || ![archive[@"file"] isEqual:@"payload.tar.gz"] ||
        ![archive[@"sha256"] isKindOfClass:NSString.class] || !isHex([archive[@"sha256"] UTF8String], 64) ||
        ![archive[@"bytes"] isKindOfClass:NSNumber.class])
        return failure(EINVAL, "archive metadata");
    struct stat st = {};
    std::string archivePath = incoming + "/payload.tar.gz";
    NSNumber *archiveBytes = (NSNumber *)archive[@"bytes"];
    if (lstat(archivePath.c_str(), &st) || !S_ISREG(st.st_mode) || st.st_uid != 0 || st.st_nlink != 1 ||
        (st.st_mode & 0022) ||
        archiveBytes.longLongValue < 0 || static_cast<uint64_t>(st.st_size) != archiveBytes.unsignedLongLongValue ||
        static_cast<uint64_t>(st.st_size) > kMaxArchive) return failure(EPERM, "archive file");
    Result digest = fileDigest(archivePath.c_str());
    if (digest.error) return digest;
    if (digest.body != [archive[@"sha256"] UTF8String]) return failure(EAUTH, "archive digest mismatch");
    *manifestOut = manifest;
    return {0, {}};
}

Result extractArchive(const std::string &archivePath, const std::string &destination,
                      NSString *component, NSDictionary *manifest)
{
    std::map<std::string, NSDictionary *> files;
    Result result = manifestFiles(component, manifest, files);
    if (result.error) return result;
    std::set<std::string> allowedDirs;
    for (const auto &item : files) {
        std::string current = item.first;
        while (current.find('/') != std::string::npos) {
            current = current.substr(0, current.find_last_of('/'));
            allowedDirs.insert(current);
        }
    }
    result = ensureDirectory(destination, 0755, true);
    if (result.error) return result;
    std::vector<std::string> directories(allowedDirs.begin(), allowedDirs.end());
    std::sort(directories.begin(), directories.end(), [](const std::string &left, const std::string &right) {
        auto depth = [](const std::string &value) {
            return std::count(value.begin(), value.end(), '/');
        };
        return depth(left) != depth(right) ? depth(left) < depth(right) : left < right;
    });
    for (const std::string &relative : directories) {
        result = ensureDirectory(destination + "/" + relative, 0755, true);
        if (result.error) return result;
    }
    struct ArchiveHandle {
        struct archive *value = archive_read_new();
        ~ArchiveHandle() { if (value) archive_read_free(value); }
    } handle;
    if (!handle.value) return failure(ENOMEM, "archive create");
    if (archive_read_support_filter_gzip(handle.value) != 0 ||
        archive_read_support_format_tar(handle.value) != 0 ||
        archive_read_open_filename(handle.value, archivePath.c_str(), 65536) != 0) {
        const char *detail = archive_error_string(handle.value);
        return failure(EIO, detail ? detail : "archive open");
    }
    std::set<std::string> seen;
    uint64_t total = 0;
    std::vector<unsigned char> buffer(65536);
    for (;;) {
        struct archive_entry *entry = nullptr;
        int status = archive_read_next_header(handle.value, &entry);
        if (status == 1) break;
        if (status != 0) {
            const char *detail = archive_error_string(handle.value);
            return failure(EIO, detail ? detail : "archive header");
        }
        const char *rawPath = archive_entry_pathname(entry);
        NSString *relativeValue = rawPath ? [NSString stringWithUTF8String:rawPath] : nil;
        if (!safeRelativePath(relativeValue)) return failure(EPERM, "unsafe archive path");
        std::string relative = relativeValue.UTF8String;
        mode_t type = archive_entry_filetype(entry);
        mode_t perm = archive_entry_perm(entry) & 07777;
        if (type == S_IFDIR) {
            if (!allowedDirs.count(relative) || perm != 0755)
                return failure(EPERM, "unexpected archive directory");
            continue;
        }
        if (type != S_IFREG) return failure(EPERM, "unexpected archive member");
        auto found = files.find(relative);
        if (found == files.end() || !seen.insert(relative).second)
            return failure(EPERM, "unexpected duplicate archive file");
        NSNumber *expectedBytes = (NSNumber *)found->second[@"bytes"];
        NSNumber *expectedMode = (NSNumber *)found->second[@"mode"];
        int64_t bytes = archive_entry_size(entry);
        if (perm != expectedMode.unsignedIntValue || bytes < 0 ||
            static_cast<uint64_t>(bytes) != expectedBytes.unsignedLongLongValue ||
            static_cast<uint64_t>(bytes) > kMaxArchive - total)
            return failure(EPERM, "archive file metadata");
        std::string full = destination + "/" + relative;
        {
            Descriptor output(open(full.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600));
            if (!output) return failure(errno, "archive file open");
            uint64_t writtenTotal = 0;
            for (;;) {
                ssize_t count = archive_read_data(handle.value, buffer.data(), buffer.size());
                if (count < 0) {
                    const char *detail = archive_error_string(handle.value);
                    return failure(EIO, detail ? detail : "archive data");
                }
                if (count == 0) break;
                if (static_cast<uint64_t>(count) > expectedBytes.unsignedLongLongValue - writtenTotal)
                    return failure(EPERM, "archive file overflow");
                size_t offset = 0;
                while (offset < static_cast<size_t>(count)) {
                    ssize_t written = write(output.get(), buffer.data() + offset, static_cast<size_t>(count) - offset);
                    if (written < 0 && errno == EINTR) continue;
                    if (written <= 0) return failure(written ? errno : EIO, "archive write");
                    offset += static_cast<size_t>(written);
                }
                writtenTotal += static_cast<uint64_t>(count);
            }
            if (writtenTotal != expectedBytes.unsignedLongLongValue)
                return failure(EIO, "archive file length");
            if (fchown(output.get(), 0, 0) || fchmod(output.get(), expectedMode.unsignedIntValue) || fsync(output.get()))
                return failure(errno, "archive file attributes");
        }
        total += static_cast<uint64_t>(bytes);
        struct stat st = {};
        if (lstat(full.c_str(), &st) || !S_ISREG(st.st_mode) || st.st_uid != 0 || st.st_nlink != 1 ||
            static_cast<uint64_t>(st.st_size) != expectedBytes.unsignedLongLongValue)
            return failure(EPERM, "archive file identity");
    }
    if (archive_read_close(handle.value) != 0) {
        const char *detail = archive_error_string(handle.value);
        return failure(EIO, detail ? detail : "archive close");
    }
    if (seen.size() != files.size()) return failure(EINVAL, "archive file count");
    return {0, {}};
}

bool parseVersion(NSString *text, std::vector<uint64_t> &parts)
{
    if (![text isKindOfClass:NSString.class] || !text.length || text.length > 64) return false;
    NSArray *fields = [text componentsSeparatedByString:@"."];
    if (fields.count < 1 || fields.count > 4) return false;
    parts.clear();
    for (NSString *field in fields) {
        const char *value = field.UTF8String;
        if (!value || !*value || strlen(value) > 9) return false;
        uint64_t number = 0;
        for (const char *p = value; *p; ++p) {
            if (*p < '0' || *p > '9') return false;
            number = number * 10 + static_cast<unsigned>(*p - '0');
        }
        parts.push_back(number);
    }
    return true;
}

bool compareVersion(NSString *left, NSString *right, int &order)
{
    std::vector<uint64_t> a, b;
    if (!parseVersion(left, a) || !parseVersion(right, b)) return false;
    const size_t count = std::max(a.size(), b.size());
    for (size_t i = 0; i < count; ++i) {
        uint64_t x = i < a.size() ? a[i] : 0;
        uint64_t y = i < b.size() ? b[i] : 0;
        if (x != y) {
            order = x < y ? -1 : 1;
            return true;
        }
    }
    order = 0;
    return true;
}

Result installPath(NSString *component, std::string &target, NSDictionary **appInfo = nullptr)
{
    NSDictionary *policy = componentPolicy(component);
    if (!policy) return failure(ENOENT, "component policy");
    NSString *wanted = policy[@"target"];
    if ([wanted isEqual:@"live_application"]) {
        NSString *identifier = policy[@"identifier"];
        Result details = applicationDetails(identifier);
        if (details.error) return details;
        NSData *data = [NSData dataWithBytes:details.body.data() length:details.body.size()];
        NSDictionary *info = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if (![info isKindOfClass:NSDictionary.class] || ![info[@"path"] isKindOfClass:NSString.class] ||
            ![info[@"identifier"] isEqual:identifier]) return failure(ENOENT, "application identity");
        target = [info[@"path"] UTF8String];
        const std::string prefix = "/private/var/containers/Bundle/Application/";
        const std::string suffix = "/ElishPerformance.app";
        if (target.compare(0, prefix.size(), prefix) != 0 ||
            target.size() <= prefix.size() + suffix.size() ||
            target.compare(target.size() - suffix.size(), suffix.size(), suffix) != 0)
            return failure(EPERM, "application container path");
        std::string middle = target.substr(prefix.size(), target.size() - prefix.size() - suffix.size());
        NSString *uuid = [NSString stringWithUTF8String:middle.c_str()];
        if (middle.size()!=36 || ![[[NSUUID alloc] initWithUUIDString:uuid].UUIDString isEqual:uuid.uppercaseString] ||
            ![info[@"executable"] isEqual:@"ElishPerformance"])
            return failure(EPERM, "application container identifier");
        char resolved[PATH_MAX];
        if (!realpath(target.c_str(), resolved) || target != resolved)
            return failure(EPERM, "application real path");
        if (appInfo) *appInfo = info;
    } else {
        target = wanted.UTF8String;
    }
    if (!fileExists(target)) return failure(ENOENT, "installed component");
    return {0, {}};
}

Result installedIdentity(NSString *component, std::string &identity, NSString *__strong *versionOut,
                         std::string &target, NSArray **codeObjectsOut = nullptr)
{
    NSDictionary *policy = componentPolicy(component);
    if (!policy) return failure(ENOENT, "component policy");
    NSDictionary *appInfo = nil;
    Result result = installPath(component, target, &appInfo);
    if (result.error) return result;
    bool directory = [policy[@"files"][0][@"path"] rangeOfString:@"/"].location != NSNotFound;
    struct stat st = {};
    if (lstat(target.c_str(), &st) || S_ISLNK(st.st_mode) ||
        directory != S_ISDIR(st.st_mode) || (!S_ISDIR(st.st_mode) && !S_ISREG(st.st_mode)) ||
        (st.st_uid != 0 && st.st_uid != 33) || (st.st_mode & 0022) ||
        (!S_ISDIR(st.st_mode) && st.st_nlink != 1))
        return failure(EPERM, "installed artifact identity");
    NSArray *codeObjects = nil;
    Result captured = captureArtifactCodeObjects(component, target, &codeObjects);
    if (captured.error) return captured;
    if (!canonicalCodeIdentity(codeObjects, identity)) return failure(EAUTH, "installed code identity");
    if (codeObjectsOut) *codeObjectsOut = codeObjects;
    NSString *version = appInfo && [appInfo[@"version"] isKindOfClass:NSString.class] ? appInfo[@"version"] : nil;
    if (!version) {
        NSDictionary *info = [NSDictionary dictionaryWithContentsOfFile:
            [NSString stringWithUTF8String:(target + "/Info.plist").c_str()]];
        if ([info isKindOfClass:NSDictionary.class] && [info[@"CFBundleShortVersionString"] isKindOfClass:NSString.class])
            version = info[@"CFBundleShortVersionString"];
    }
    *versionOut = version ?: @"0.0.0";
    return {0, {}};
}

Result recordedVersion(NSDictionary *state, NSString *component, const std::string &identity,
                       NSString *__strong *versionOut)
{
    id entry = state[@"components"][component];
    if (![entry isKindOfClass:NSDictionary.class]) {
        *versionOut = nil;
        return {0, {}};
    }
    NSDictionary *current = entry[@"current"];
    if (![current isKindOfClass:NSDictionary.class] ||
        ![current[@"identity_sha256"] isKindOfClass:NSString.class] ||
        identity != [current[@"identity_sha256"] UTF8String])
        return failure(ESTALE, "installed component state mismatch");
    NSString *version = current[@"version"];
    std::vector<uint64_t> parts;
    if (!parseVersion(version, parts)) return failure(EPROTO, "recorded version");
    *versionOut = version;
    return {0, {}};
}

Result checkDependencies(NSString *component, NSDictionary *manifest, NSDictionary *state)
{
    NSDictionary *policy = componentPolicy(component);
    for (NSString *required in policy[@"requires_installed"]) {
        if (!componentPolicy(required)) return failure(EINVAL, "unknown required component");
        Result idle = requireIdleComponent(required);
        if (idle.error) return idle;
        std::string identity, target;
        NSString *version = nil;
        Result installed = installedIdentity(required, identity, &version, target);
        if (installed.error) return failure(ENOENT, "required component unavailable");
        NSDictionary *current = state[@"components"][required][@"current"];
        if ([current isKindOfClass:NSDictionary.class] && [current[@"identity_sha256"] isKindOfClass:NSString.class] &&
            identity != [current[@"identity_sha256"] UTF8String])
            return failure(ESTALE, "required component state mismatch");
        NSString *recorded = nil;
        Result versionResult = recordedVersion(state, required, identity, &recorded);
        if (versionResult.error) return versionResult;
        if (recorded) version = recorded;
    }
    id rawDependencies = manifest[@"dependencies"];
    if (!rawDependencies) return {0, {}};
    NSArray *dependencies = rawDependencies;
    if (![dependencies isKindOfClass:NSArray.class]) return failure(EINVAL, "dependency list");
    NSMutableSet<NSString *> *seen = [NSMutableSet set];
    for (id item in dependencies) {
        if (![item isKindOfClass:NSDictionary.class]) return failure(EINVAL, "dependency entry");
        NSDictionary *entry = item;
        NSString *name = entry[@"component"];
        if (![name isKindOfClass:NSString.class] || !componentPolicy(name) || [name isEqual:component] ||
            [seen containsObject:name])
            return failure(EINVAL, "unknown dependency");
        [seen addObject:name];
        Result idle = requireIdleComponent(name);
        if (idle.error) return idle;
        NSString *sha = entry[@"sha256"];
        NSString *minimum = entry[@"version"];
        if (sha && (![sha isKindOfClass:NSString.class] || !isHex(sha.UTF8String, 64)))
            return failure(EINVAL, "dependency digest metadata");
        std::vector<uint64_t> parts;
        if (minimum && !parseVersion(minimum, parts)) return failure(EINVAL, "dependency version metadata");
        if (!sha && !minimum) return failure(EINVAL, "empty dependency constraint");
        std::string identity, target;
        NSString *version = nil;
        Result installed = installedIdentity(name, identity, &version, target);
        if (installed.error) return failure(ENOENT, "dependency unavailable");
        NSDictionary *current = state[@"components"][name][@"current"];
        if ([current isKindOfClass:NSDictionary.class] && [current[@"identity_sha256"] isKindOfClass:NSString.class] &&
            identity != [current[@"identity_sha256"] UTF8String])
            return failure(ESTALE, "dependency state mismatch");
        NSString *recorded = nil;
        Result versionResult = recordedVersion(state, name, identity, &recorded);
        if (versionResult.error) return versionResult;
        if (recorded) version = recorded;
        if (sha && identity != sha.UTF8String) return failure(EAUTH, "dependency digest");
        if (minimum) {
            int order = 0;
            if (!compareVersion(version, minimum, order)) return failure(EPROTO, "dependency version invalid");
            if (order < 0) return failure(ENOTSUP, "dependency version");
        }
    }
    return {0, {}};
}

Result loadManifestForActivation(NSString *component, NSString *transaction, NSDictionary **manifestOut,
                                 std::string &incoming)
{
    NSDictionary *policy = componentPolicy(component);
    if (!policy) return failure(ENOENT, "component policy");
    NSDictionary *manifest = nil;
    Result result = verifyArchiveAndManifest(component, transaction, incoming, &manifest);
    if (result.error) return result;
    if (![manifest[@"version"] isKindOfClass:NSString.class] ||
        ![manifest[@"artifact_root"] isKindOfClass:NSString.class] ||
        ![manifest[@"artifact_root"] isEqual:policy[@"artifact_root"]] ||
        ![manifest[@"identity_sha256"] isKindOfClass:NSString.class] ||
        !isHex([manifest[@"identity_sha256"] UTF8String], 64))
        return failure(EINVAL, "manifest component fields");
    std::vector<uint64_t> versionParts;
    if (!parseVersion(manifest[@"version"], versionParts)) return failure(EINVAL, "manifest version");
    if (manifest[@"build"] && ![manifest[@"build"] isKindOfClass:NSString.class])
        return failure(EINVAL, "manifest build");
    if (manifest[@"dependencies"] && ![manifest[@"dependencies"] isKindOfClass:NSArray.class])
        return failure(EINVAL, "manifest dependencies");
    std::map<std::string, NSDictionary *> fileList;
    result = manifestFiles(component, manifest, fileList);
    if (result.error) return result;
    std::string identity;
    if (!canonicalCodeIdentity(manifest[@"code_objects"], identity) ||
        identity != [manifest[@"identity_sha256"] UTF8String])
        return failure(EAUTH, "manifest identity digest");
    *manifestOut = manifest;
    return {0, {}};
}

Result prepareInternal(NSString *component, NSString *transaction, bool extract, NSDictionary **manifestOut,
                       std::string &payloadOut)
{
    std::string incoming;
    NSDictionary *manifest = nil;
    Result result = loadManifestForActivation(component, transaction, &manifest, incoming);
    if (result.error) return result;
    payloadOut = incoming + "/payload";
    if (!fileExists(payloadOut)) {
        if (!extract) return failure(ENOENT, "payload not prepared");
        std::string archive = incoming + "/payload.tar.gz";
        Result unpack = extractArchive(archive, payloadOut, component, manifest);
        if (unpack.error) {
            if (fileExists(payloadOut)) (void)removeTree(payloadOut);
            return unpack;
        }
    }
    result = ensureDirectory(payloadOut, 0755, false);
    if (result.error) return result;
    if ([component isEqual:@"elish-performance-app"]) {
        NSData *data = nil,*sig = nil;
        result = readBounded(incoming+"/manifest.json",eptrust::limit,&data);
        if (!result.error) result = readBounded(incoming+"/manifest.sig",64,&sig);
        if (result.error) return result;
        NSData *record = [NSPropertyListSerialization dataWithPropertyList:@{@"manifest":data,@"signature":sig}
                              format:NSPropertyListBinaryFormat_v1_0 options:0 error:nil];
        NSString *bundle = [NSString stringWithUTF8String:(payloadOut+"/ElishPerformance.app").c_str()];
        if (![eptrust::manifest(record,publicKey()) isEqual:manifest] || !eptrust::attach(bundle,record))
            return failure(EAUTH,"application authorization");
    }
    result = verifyPayload(payloadOut, component, manifest);
    if (result.error) return result;
    *manifestOut = manifest;
    return {0, {}};
}

Result prepare(NSString *component, NSString *transaction)
{
    Result root = ensureRoot();
    if (root.error) return root;
    int fd = -1;
    Result lock = acquireLock(&fd);
    if (lock.error) return lock;
    LockGuard guard(fd);
    NSDictionary *manifest = nil;
    std::string payload;
    Result result = prepareInternal(component, transaction, true, &manifest, payload);
    if (result.error) return result;
    NSDictionary *policy = componentPolicy(component);
    return jsonResponse(@{
        @"component": component, @"transaction": transaction, @"version": manifest[@"version"],
        @"identity_sha256": manifest[@"identity_sha256"], @"target": policy[@"target"],
        @"state": @"verified"
    });
}

Result begin(NSString *component, NSString *transaction)
{
    Result root = ensureRoot();
    if (root.error) return root;
    if (!safeName(component) || !safeName(transaction) || !componentPolicy(component))
        return failure(EINVAL, "component or transaction");
    int fd = -1;
    Result lock = acquireLock(&fd);
    if (lock.error) return lock;
    LockGuard guard(fd);
    std::string path = std::string(kRoot) + "/incoming/" + transaction.UTF8String;
    NSString *marker = [NSString stringWithFormat:@"%@/committed/%@",
                        [NSString stringWithUTF8String:kRoot], transaction];
    Result idle = requireIdleComponent(component);
    if (idle.error) return idle;
    if (fileExists(path) || fileExists(marker.UTF8String))
        return failure(EEXIST, "transaction already exists");
    Result created = ensureDirectory(path, 0700, true);
    if (created.error) return created;
    return jsonResponse(@{@"component": component, @"transaction": transaction,
                          @"incoming": [NSString stringWithUTF8String:path.c_str()], @"state": @"begun"});
}

std::vector<pid_t> pidsForPath(const std::string &path)
{
    std::vector<pid_t> result;
    std::vector<pid_t> pids(4096);
    int bytes = proc_listpids(kAllPids, 0, pids.data(), static_cast<int>(pids.size() * sizeof(pid_t)));
    if (bytes <= 0) return result;
    pids.resize(static_cast<size_t>(bytes) / sizeof(pid_t));
    for (pid_t pid : pids) {
        if (pid <= 1) continue;
        if (processPath(pid) == path) result.push_back(pid);
    }
    return result;
}

bool waitForNoProcess(const std::string &path, unsigned milliseconds)
{
    const uint64_t deadline = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + milliseconds * NSEC_PER_MSEC;
    while (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) < deadline) {
        if (pidsForPath(path).empty()) return true;
        usleep(100000);
    }
    return pidsForPath(path).empty();
}

void terminatePath(const std::string &path)
{
    for (pid_t pid : pidsForPath(path)) kill(pid, SIGTERM);
    if (!waitForNoProcess(path, 2000)) {
        for (pid_t pid : pidsForPath(path)) kill(pid, SIGKILL);
        (void)waitForNoProcess(path, 1000);
    }
}

Result resolveApplication(NSString *identifier, std::string &appPath, std::string &executable)
{
    Result details = applicationDetails(identifier);
    if (details.error) return details;
    NSData *data = [NSData dataWithBytes:details.body.data() length:details.body.size()];
    NSDictionary *info = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
    if (![info isKindOfClass:NSDictionary.class] ||
        ![info[@"identifier"] isEqual:identifier] ||
        ![info[@"path"] isKindOfClass:NSString.class] ||
        ![info[@"executable"] isKindOfClass:NSString.class]) return failure(ENOENT, "application info");
    appPath = [info[@"path"] UTF8String];
    executable = [info[@"executable"] UTF8String];
    return {0, {}};
}

Result restartApplication(NSString *identifier, bool mustSucceed)
{
    std::string app, executable;
    Result resolved = resolveApplication(identifier, app, executable);
    if (resolved.error) return mustSucceed ? resolved : Result{0, {}};
    std::string full = app + "/" + executable;
    std::vector<pid_t> previous = pidsForPath(full);
    terminatePath(full);
    usleep(300000);
    Result opened;
    for (int attempt = 0; attempt < 3; ++attempt) {
        opened = openApp(identifier);
        if (!opened.error) break;
        usleep(500000);
    }
    if (opened.error) return mustSucceed ? opened : Result{0, {}};
    const uint64_t deadline = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + 10 * NSEC_PER_SEC;
    std::vector<pid_t> launched;
    while (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) < deadline) {
        launched.clear();
        for (pid_t pid : pidsForPath(full)) {
            if (std::find(previous.begin(), previous.end(), pid) == previous.end()) launched.push_back(pid);
        }
        if (!launched.empty()) {
            break;
        }
        usleep(150000);
    }
    if (launched.empty()) return failure(ETIMEDOUT, "application did not start");
    usleep(1200000);
    std::vector<pid_t> after = pidsForPath(full);
    bool alive = false;
    for (pid_t pid : launched) {
        if (std::find(after.begin(), after.end(), pid) != after.end()) alive = true;
    }
    if (!alive) return failure(EIO, "application exited during health check");
    return {0, {}};
}

Result runPerformanceSelfCheck()
{
    const char *executable = "/private/var/ngpu/bin/elish-performanced";
    int ends[2] = {-1, -1};
    if (pipe(ends)) return failure(errno, "performance pipe");
    Descriptor input(ends[0]), output(ends[1]);
    posix_spawn_file_actions_t actions;
    int error = posix_spawn_file_actions_init(&actions);
    if (error) return failure(error, "performance actions");
    error = posix_spawn_file_actions_adddup2(&actions, output.get(), STDOUT_FILENO);
    if (!error) error = posix_spawn_file_actions_adddup2(&actions, output.get(), STDERR_FILENO);
    if (!error) error = posix_spawn_file_actions_addclose(&actions, input.get());
    if (!error) error = posix_spawn_file_actions_addclose(&actions, output.get());
    char selfCheck[] = "--self-check";
    char *args[] = {const_cast<char *>(executable), selfCheck, nullptr};
    char *environment[] = {nullptr};
    pid_t child = -1;
    if (!error) error = posix_spawn(&child, executable, &actions, nullptr, args, environment);
    posix_spawn_file_actions_destroy(&actions);
    if (error) return failure(error, "performance spawn");
    int status = 0;
    bool exited = false;
    const uint64_t deadline = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + 20 * NSEC_PER_SEC;
    while (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) < deadline) {
        pid_t result = waitpid(child, &status, WNOHANG);
        if (result == child) {
            exited = true;
            break;
        }
        if (result < 0 && errno != EINTR) return failure(errno, "performance wait");
        usleep(50000);
    }
    if (!exited) {
        kill(child, SIGKILL);
        while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
        return failure(ETIMEDOUT, "performance self-check timeout");
    }
    char buffer[8192];
    std::string outputText;
    for (;;) {
        ssize_t count = read(input.get(), buffer, sizeof(buffer));
        if (count > 0) {
            outputText.append(buffer, static_cast<size_t>(count));
            continue;
        }
        if (count < 0 && errno == EINTR) continue;
        break;
    }
    int exitCode = WIFEXITED(status) ? WEXITSTATUS(status) : -1;
    if (exitCode == 0 || exitCode == 4) {
        size_t lineEnd = outputText.size();
        while (lineEnd && (outputText[lineEnd - 1] == '\n' || outputText[lineEnd - 1] == '\r')) --lineEnd;
        size_t lineStart = lineEnd ? outputText.rfind('\n', lineEnd - 1) : std::string::npos;
        lineStart = lineStart == std::string::npos ? 0 : lineStart + 1;
        NSData *data = [NSData dataWithBytes:outputText.data() + lineStart length:lineEnd - lineStart];
        id parsed = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if ([parsed isKindOfClass:NSDictionary.class] &&
            [parsed[@"images"] isKindOfClass:NSNumber.class] && [parsed[@"images"] boolValue] &&
            [parsed[@"installation"] isKindOfClass:NSNumber.class] && [parsed[@"installation"] boolValue] &&
            [parsed[@"progress"] isKindOfClass:NSNumber.class] && [parsed[@"progress"] boolValue] &&
            (exitCode == 4 || ([parsed[@"ok"] isKindOfClass:NSNumber.class] && [parsed[@"ok"] boolValue])))
            return {0, outputText};
    }
    return failure(EIO, "performance self-check rejected");
}

Result restartPerformanceService()
{
    const std::string executable = "/private/var/ngpu/bin/elish-performanced";
    terminatePath(executable);
    usleep(300000);
    Result check = runPerformanceSelfCheck();
    if (check.error) return check;
    const uint64_t deadline = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + 10 * NSEC_PER_SEC;
    bool alive = false;
    while (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) < deadline) {
        if (!pidsForPath(executable).empty()) {
            alive = true;
            break;
        }
        usleep(150000);
    }
    if (!alive) return failure(ETIMEDOUT, "performance service did not restart");
    usleep(1200000);
    if (pidsForPath(executable).empty()) return failure(EIO, "performance service exited during health check");
    return {0, {}};
}

Result checkApplicationCapture()
{
#ifdef ELISH_MONITOR_SHA
    std::string path;
    Result resolved = installPath(@"elish-performance-app",path);
    if (resolved.error) return resolved;
    NSString *bundle = [NSString stringWithUTF8String:path.c_str()];
    NSDictionary *manifest = eptrust::manifest(eptrust::receipt(bundle),publicKey());
    if (!manifest) return failure(EAUTH,"monitor authorization");
    NSString *cd = manifest[@"code_objects"][0][@"cdhash"];
    std::string detail;
    for (int i=0;i<4;++i) {
        Result check = monitorCheck(false);
        detail = check.body.substr(0,512);
        if (check.error) continue;
        NSString *response = [[NSString alloc] initWithBytes:check.body.data() length:check.body.size()
                                                   encoding:NSUTF8StringEncoding];
        if (![response hasPrefix:@"exit=0\n"]) continue;
        NSData *data = [[response substringFromIndex:7] dataUsingEncoding:NSUTF8StringEncoding];
        NSDictionary *report = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if (![report isKindOfClass:NSDictionary.class] || ![report[@"ok"] isEqual:@YES] ||
            ![report[@"authority"] isEqual:@"elish-owner-receipt/1"] || ![report[@"bundle_path"] isEqual:bundle] ||
            ![report[@"capture"] isEqual:@YES] || ![report[@"acknowledged"] unsignedLongLongValue]) continue;
        NSDictionary *client = report[@"client"];
        pid_t pid = [client[@"pid"] intValue];
        if (pid>1 && [client[@"cdhash"] isEqual:cd] && [client[@"version"] isEqual:manifest[@"version"]] &&
            [client[@"build"] isEqual:manifest[@"build"]] && processPath(pid)==path+"/ElishPerformance")
            return {0,{}};
    }
    return failure(EIO,("no acknowledged samples from updated application: "+detail).c_str());
#else
    return failure(ENOTSUP,"monitor service unavailable");
#endif
}

Result restartTarget(NSString *mode, NSString *component, bool mustSucceed)
{
    Result result;
    if ([mode isEqual:@"app"]) {
        result = restartApplication(componentPolicy(component)[@"identifier"], mustSucceed);
        if (!result.error && mustSucceed && [component isEqual:@"elish-performance-app"])
            result = checkApplicationCapture();
    } else if ([mode isEqual:@"service"]) {
        result = restartPerformanceService();
    } else if ([mode isEqual:@"preferences"]) {
        result = restartApplication(@"com.apple.Preferences", mustSucceed);
    } else if ([mode isEqual:@"weather"]) {
        result = restartApplication(@"com.apple.weather", mustSucceed);
    } else if ([mode isEqual:@"game"]) {
        result = restartApplication(@"com.bilibili.star", mustSucceed);
    } else if ([mode isEqual:@"none"]) {
        return {0, {}};
    } else {
        return failure(EINVAL, "restart mode");
    }
    return mustSucceed ? result : Result{0, {}};
}

Result copyArtifact(const std::string &source, const std::string &destination, bool directory)
{
    if (fileExists(destination)) return failure(EEXIST, "backup exists");
    struct stat st = {};
    if (lstat(source.c_str(), &st) || S_ISDIR(st.st_mode) != directory) return failure(EINVAL, "backup source");
    if (clonefile(source.c_str(), destination.c_str(), 0) == 0) return {0, {}};
    (void)removeTree(destination);
    NSError *error = nil;
    if (![NSFileManager.defaultManager copyItemAtPath:[NSString stringWithUTF8String:source.c_str()]
                                               toPath:[NSString stringWithUTF8String:destination.c_str()]
                                                error:&error])
        return failure(error ? static_cast<int>(error.code) : EIO, "copy artifact backup");
    return {0, {}};
}

Result verifyLive(const std::string &target, NSString *component, NSDictionary *manifest)
{
    NSDictionary *policy = componentPolicy(component);
    NSString *artifact = policy[@"artifact_root"];
    struct stat root = {};
    if (lstat(target.c_str(), &root) || S_ISLNK(root.st_mode) ||
        (root.st_uid != 0 && root.st_uid != 33) || (root.st_mode & 0022))
        return failure(EPERM, "live artifact identity");
    NSString *firstPath = policy[@"files"][0][@"path"];
    std::string first = firstPath.UTF8String;
    bool directory = first.find('/') != std::string::npos;
    if (directory != S_ISDIR(root.st_mode)) return failure(EINVAL, "live artifact type");
    std::string base = target.substr(0, target.find_last_of('/'));
    std::map<std::string, NSDictionary *> files;
    Result result = manifestFiles(component, manifest, files);
    if (result.error) return result;
    std::string artifactText = artifact.UTF8String;
    for (const auto &item : files) {
        if (item.first != artifactText &&
            item.first.compare(0, artifactText.size() + 1, artifactText + "/") != 0)
            return failure(EINVAL, "artifact path");
        Result checked = verifyFileDigest(base + "/" + item.first, item.second);
        if (checked.error) return checked;
    }
    return verifyArtifactCodeObjects(component, target, manifest[@"code_objects"]);
}

Result writeJournalDictionary(NSDictionary *journal)
{
    NSData *data = [NSJSONSerialization dataWithJSONObject:journal options:NSJSONWritingSortedKeys error:nil];
    if (!data) return failure(EIO, "journal encode");
    NSMutableData *bytes = [data mutableCopy];
    [bytes appendBytes:"\n" length:1];
    return writeAtomic(journalPath(journal[@"component"]), bytes, 0600);
}

Result swapPaths(const std::string &left, const std::string &right)
{
    if (renamex_np(left.c_str(), right.c_str(), RENAME_SWAP) != 0) return failure(errno, "atomic swap");
    syncDirectory(left.substr(0, left.find_last_of('/')));
    std::string other = right.substr(0, right.find_last_of('/'));
    if (other != left.substr(0, left.find_last_of('/'))) syncDirectory(other);
    for (const auto &path : {left,right}) {
        if (path.rfind(std::string(kRoot)+"/",0)==0 && path.size()>21 &&
            path.compare(path.size()-21,21,"/ElishPerformance.app")==0)
            terminatePath(path+"/ElishPerformance");
    }
    return {0, {}};
}

Result artifactIdentity(NSString *component, const std::string &artifact, std::string &identity)
{
    NSArray *objects = nil;
    Result captured = captureArtifactCodeObjects(component, artifact, &objects);
    if (captured.error) return captured;
    if (!canonicalCodeIdentity(objects, identity)) return failure(EAUTH, "artifact code identity");
    return {0, {}};
}

Result verifyArtifactForRecord(NSString *component, const std::string &artifact, NSString *identity)
{
    NSDictionary *policy = componentPolicy(component);
    if (!policy || ![identity isKindOfClass:NSString.class] || !isHex(identity.UTF8String, 64))
        return failure(EINVAL, "artifact record");
    NSString *firstPath = policy[@"files"][0][@"path"];
    bool directory = [firstPath rangeOfString:@"/"].location != NSNotFound;
    struct stat root = {};
    if (lstat(artifact.c_str(), &root) || S_ISLNK(root.st_mode) ||
        (root.st_uid != 0 && root.st_uid != 33) || (root.st_mode & 0022) ||
        directory != S_ISDIR(root.st_mode) ||
        (!S_ISDIR(root.st_mode) && !S_ISREG(root.st_mode)) ||
        (!S_ISDIR(root.st_mode) && root.st_nlink != 1))
        return failure(EPERM, "artifact identity");
    std::string live;
    Result captured = artifactIdentity(component, artifact, live);
    if (captured.error) return captured;
    if (live != identity.UTF8String) return failure(EAUTH, "artifact code digest");
    return {0, {}};
}

std::string backupParentPath(const std::string &backup)
{
    const size_t slash = backup.find_last_of('/');
    return slash == std::string::npos ? "" : backup.substr(0, slash);
}

bool validBackupPath(NSString *component, const std::string &backup)
{
    const std::string backupRoot = std::string(kRoot) + "/backups/";
    const std::string prefix = backupRoot + component.UTF8String + "/";
    if (backup.compare(0, prefix.size(), prefix) != 0 || backup.size() <= prefix.size() + 1) return false;
    std::string parent = backupParentPath(backup);
    if (parent.compare(0, backupRoot.size(), backupRoot) != 0) return false;
    std::string rest = parent.substr(backupRoot.size());
    return std::count(rest.begin(), rest.end(), '/') == 1;
}

void cleanupBackup(const std::string &backup)
{
    const std::string backupRoot = std::string(kRoot) + "/backups/";
    std::string parent = backupParentPath(backup);
    if (parent.empty() || parent.compare(0, backupRoot.size(), backupRoot) != 0) return;
    std::string rest = parent.substr(backupRoot.size());
    if (std::count(rest.begin(), rest.end(), '/') != 1) return;
    (void)removeTree(parent);
}

void cleanupIncoming(NSString *transaction)
{
    if (!safeName(transaction)) return;
    std::string incoming = std::string(kRoot) + "/incoming/" + transaction.UTF8String;
    if (fileExists(incoming)) (void)removeTree(incoming);
}

Result saveJournalRecord(NSDictionary *manifest, NSString *component, NSString *transaction,
                         NSString *oldVersion, NSString *newVersion, const std::string &oldIdentity,
                         const std::string &newIdentity, const std::string &backup,
                         const std::string &target, NSString *restart, NSString *state,
                         NSArray *oldCodeObjects, NSArray *newCodeObjects, NSDictionary *extra,
                         NSDictionary **out)
{
    NSString *manifestPath = [NSString stringWithFormat:@"%@/incoming/%@/manifest.json",
                              [NSString stringWithUTF8String:kRoot], transaction];
    NSData *manifestData = [NSData dataWithContentsOfFile:manifestPath];
    if (!manifestData) return failure(ENOENT, "manifest journal read");
    std::string manifestHash = sha256(manifestData);
    NSDictionary *journal = @{
        @"component": component, @"transaction": transaction, @"state": state,
        @"old_version": oldVersion ?: @"0.0.0", @"new_version": newVersion,
        @"old_identity_sha256": [NSString stringWithUTF8String:oldIdentity.c_str()],
        @"new_identity_sha256": [NSString stringWithUTF8String:newIdentity.c_str()],
        @"backup": [NSString stringWithUTF8String:backup.c_str()],
        @"target": [NSString stringWithUTF8String:target.c_str()], @"restart": restart,
        @"old_code_objects": oldCodeObjects ?: @[], @"new_code_objects": newCodeObjects,
        @"created_unix": @([[NSDate date] timeIntervalSince1970]),
        @"manifest_sha256": [NSString stringWithUTF8String:manifestHash.c_str()],
        @"archive_sha256": manifest[@"archive"][@"sha256"]
    };
    if (extra) {
        if (![extra isKindOfClass:NSDictionary.class]) return failure(EINVAL, "journal extra");
        NSMutableDictionary *merged = [journal mutableCopy];
        [merged addEntriesFromDictionary:extra];
        journal = merged;
    }
    Result saved = writeJournalDictionary(journal);
    if (saved.error) return saved;
    if (out) *out = journal;
    return {0, {}};
}

Result restoreBackup(NSString *component, NSDictionary *journal, bool restartOld, bool keepBackup)
{
    NSString *targetText = journal[@"target"];
    NSString *backupText = journal[@"backup"];
    NSString *oldIdentity = journal[@"old_identity_sha256"];
    NSString *newIdentity = journal[@"new_identity_sha256"];
    if (![targetText isKindOfClass:NSString.class] || ![backupText isKindOfClass:NSString.class] ||
        !isHex([oldIdentity UTF8String], 64) || !isHex([newIdentity UTF8String], 64))
        return failure(EINVAL, "journal restore fields");
    std::string target = targetText.UTF8String;
    std::string backup = backupText.UTF8String;
    if (!validBackupPath(component, backup)) return failure(EPERM, "journal backup path");
    Result backupCheck = verifyArtifactForRecord(component, backup, oldIdentity);
    if (backupCheck.error) return failure(EAUTH, "rollback backup verification");
    Result oldLive = verifyArtifactForRecord(component, target, oldIdentity);
    if (oldLive.error) {
        Result newLive = verifyArtifactForRecord(component, target, newIdentity);
        if (newLive.error) return failure(EAUTH, "rollback target verification");
        Result swapped = swapPaths(target, backup);
        if (swapped.error) return swapped;
        Result readback = verifyArtifactForRecord(component, target, oldIdentity);
        if (readback.error) {
            (void)swapPaths(target, backup);
            return failure(EAUTH, "rollback readback verification");
        }
    }
    if (restartOld) {
        Result health = restartTarget(journal[@"restart"] ?: @"none", component, true);
        if (health.error) return health;
    }
    if (!keepBackup) cleanupBackup(backup);
    return {0, {}};
}

Result rollbackPendingRecord(NSString *component, NSDictionary *journal, NSString *reason,
                             bool restartOld, bool removeIncoming)
{
    Result restored = restoreBackup(component, journal, restartOld, false);
    NSMutableDictionary *updated = [journal mutableCopy];
    if (restored.error) {
        updated[@"state"] = @"rollback_failed";
        updated[@"error"] = [NSString stringWithFormat:@"%@ rollback=%@", reason,
                             [NSString stringWithUTF8String:restored.body.c_str()]];
        (void)writeJournalDictionary(updated);
        return restored;
    }
    if (removeIncoming) cleanupIncoming(journal[@"transaction"]);
    updated[@"state"] = @"rolled_back";
    updated[@"reason"] = reason;
    Result saved = writeJournalDictionary(updated);
    return saved.error ? saved : Result{0, {}};
}

bool stateCurrentMatches(NSDictionary *state, NSString *component, NSDictionary *journal)
{
    NSDictionary *current = state[@"components"][component][@"current"];
    return [current isKindOfClass:NSDictionary.class] &&
           [current[@"version"] isEqual:journal[@"new_version"]] &&
           [current[@"identity_sha256"] isEqual:journal[@"new_identity_sha256"]];
}

Result writeCommittedMarker(NSString *transaction, NSString *identity)
{
    NSString *marker = [NSString stringWithFormat:@"%@/committed/%@",
                        [NSString stringWithUTF8String:kRoot], transaction];
    NSData *data = [[NSString stringWithFormat:@"%@\n", identity] dataUsingEncoding:NSUTF8StringEncoding];
    return writeAtomic(marker.UTF8String, data, 0600);
}

Result completeCommittedFromState(NSString *component, NSDictionary *journal)
{
    NSString *transaction = journal[@"transaction"];
    if (!safeName(transaction)) return failure(EINVAL, "journal transaction");
    if ([component isEqual:@"adrenoprobed"]) {
        Result marker = writeCommittedMarker(transaction, journal[@"new_identity_sha256"]);
        if (marker.error) return marker;
    }
    NSMutableDictionary *done = [journal mutableCopy];
    done[@"state"] = @"committed";
    done[@"committed_unix"] = @([[NSDate date] timeIntervalSince1970]);
    Result saved = writeJournalDictionary(done);
    if (saved.error) return saved;
    cleanupIncoming(transaction);
    return {0, {}};
}

void expirePending(NSString *component, NSString *transaction)
{
    @autoreleasepool {
        if (ensureRoot().error) return;
        int fd = -1;
        if (acquireLock(&fd).error) return;
        LockGuard guard(fd);
        NSDictionary *journal = nil;
        if (loadJournal(component, &journal).error || !journal) return;
        if (![journal[@"transaction"] isEqual:transaction] ||
            ![journal[@"state"] isEqual:@"pending_commit"]) return;
        NSMutableDictionary *stateDoc = nil;
        Result stateResult = loadState(&stateDoc);
        if (!stateResult.error && stateCurrentMatches(stateDoc, component, journal)) {
            (void)completeCommittedFromState(component, journal);
            return;
        }
        (void)rollbackPendingRecord(component, journal, @"commit timeout", true, true);
    }
}

Result activate(NSString *component, NSString *transaction, NSString *requestedMode)
{
    Result root = ensureRoot();
    if (root.error) return root;
    if (!safeName(component) || !safeName(transaction) || !componentPolicy(component))
        return failure(EINVAL, "component or transaction");
    NSDictionary *policy = componentPolicy(component);
    if ([policy[@"kind"] isEqual:@"self"]) return failure(EINVAL, "self update requires activate");
    int fd = -1;
    Result lock = acquireLock(&fd);
    if (lock.error) return lock;
    LockGuard guard(fd);
    Result idle = requireIdleComponent(component);
    if (idle.error) return idle;
    NSDictionary *manifest = nil;
    std::string payload;
    Result prepared = prepareInternal(component, transaction, false, &manifest, payload);
    if (prepared.error) return prepared;
    NSMutableDictionary *stateDoc = nil;
    Result stateResult = loadState(&stateDoc);
    if (stateResult.error) return stateResult;
    Result dependencies = checkDependencies(component, manifest, stateDoc);
    if (dependencies.error) return dependencies;
    std::string target;
    Result targetResult = installPath(component, target, nullptr);
    if (targetResult.error) return targetResult;
    std::string oldIdentity;
    NSString *inferredVersion = nil;
    NSArray *oldCodes = nil;
    Result oldResult = installedIdentity(component, oldIdentity, &inferredVersion, target, &oldCodes);
    if (oldResult.error) return oldResult;
    NSString *recorded = nil;
    Result recordedResult = recordedVersion(stateDoc, component, oldIdentity, &recorded);
    if (recordedResult.error) return recordedResult;
    NSString *oldVersion = recorded ?: inferredVersion;
    NSString *newVersion = manifest[@"version"];
    std::string newIdentity = [manifest[@"identity_sha256"] UTF8String];
    int order = 0;
    if (!compareVersion(newVersion, oldVersion, order)) return failure(EPROTO, "installed version");
    if (order < 0) return failure(ENOTSUP, "downgrade requires hotupdate-rollback");
    if (order == 0) {
        if (oldIdentity == newIdentity)
            return jsonResponse(@{@"component": component, @"transaction": transaction,
                                  @"version": newVersion, @"state": @"already-installed"});
        return failure(EEXIST, "same version with different content");
    }
    NSString *mode = requestedMode.length ? requestedMode : policy[@"restart_modes"][0];
    if (![policy[@"restart_modes"] containsObject:mode]) return failure(EINVAL, "restart mode");
    NSString *artifactRoot = policy[@"artifact_root"];
    if (!safeName(artifactRoot)) return failure(EINVAL, "artifact root");
    std::string staged = payload + "/" + artifactRoot.UTF8String;
    if ([policy[@"kind"] isEqual:@"application"]) {
        NSString *plistPath = [NSString stringWithUTF8String:(staged + "/Info.plist").c_str()];
        NSDictionary *info = [NSDictionary dictionaryWithContentsOfFile:plistPath];
        if (![info isKindOfClass:NSDictionary.class] || ![info[@"CFBundleShortVersionString"] isEqual:newVersion] ||
            ![info[@"CFBundleIdentifier"] isEqual:policy[@"identifier"]])
            return failure(EINVAL, "application version");
        if (manifest[@"build"] && ![manifest[@"build"] isEqual:info[@"CFBundleVersion"]])
            return failure(EINVAL, "application build");
    }
    std::string backupParent = std::string(kRoot) + "/backups/" + component.UTF8String + "/" + transaction.UTF8String;
    std::string backup = backupParent + "/" + artifactRoot.UTF8String;
    struct stat liveStat = {}, stagedStat = {};
    if (lstat(target.c_str(), &liveStat) || lstat(staged.c_str(), &stagedStat))
        return failure(errno, "artifact stat");
    bool directory = S_ISDIR(stagedStat.st_mode);
    if (directory != S_ISDIR(liveStat.st_mode) || S_ISLNK(stagedStat.st_mode) || S_ISLNK(liveStat.st_mode))
        return failure(EINVAL, "artifact type");
    Result dirResult = ensureDirectory(std::string(kRoot) + "/backups/" + component.UTF8String, 0700, true);
    if (!dirResult.error) dirResult = ensureDirectory(backupParent, 0700, true);
    if (dirResult.error) return dirResult;
    Result copied = copyArtifact(target, backup, directory);
    if (copied.error) {
        cleanupBackup(backup);
        return copied;
    }
    Result backupCheck = verifyArtifactForRecord(component, backup, [NSString stringWithUTF8String:oldIdentity.c_str()]);
    if (backupCheck.error) {
        cleanupBackup(backup);
        return backupCheck;
    }
    NSDictionary *journal = nil;
    Result journalResult = saveJournalRecord(manifest, component, transaction, oldVersion, newVersion,
                                             oldIdentity, newIdentity, backup, target, mode,
                                             @"activating", oldCodes, manifest[@"code_objects"], nil, &journal);
    if (journalResult.error) {
        cleanupBackup(backup);
        return journalResult;
    }
    Result swapped = swapPaths(staged, target);
    if (swapped.error) {
        cleanupBackup(backup);
        NSMutableDictionary *failed = [journal mutableCopy];
        failed[@"state"] = @"rolled_back";
        failed[@"reason"] = @"atomic swap failed";
        (void)writeJournalDictionary(failed);
        return swapped;
    }
    Result liveCheck = verifyLive(target, component, manifest);
    Result health = liveCheck.error ? liveCheck : restartTarget(mode, component, true);
    if (health.error) {
        (void)rollbackPendingRecord(component, journal, @"activation health failed", true, false);
        return health;
    }
    NSMutableDictionary *pending = [journal mutableCopy];
    pending[@"state"] = @"pending_commit";
    Result saved = writeJournalDictionary(pending);
    if (saved.error) {
        (void)rollbackPendingRecord(component, journal, @"pending journal write failed", true, false);
        return saved;
    }
    NSString *transactionValue = transaction;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, static_cast<int64_t>(kPendingCommitSeconds) * NSEC_PER_SEC),
                   dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{ expirePending(component, transactionValue); });
    return jsonResponse(@{
        @"component": component, @"transaction": transaction, @"state": @"pending_commit",
        @"version": newVersion, @"previous_version": oldVersion,
        @"target": [NSString stringWithUTF8String:target.c_str()],
        @"restart": mode, @"backup": [NSString stringWithUTF8String:backup.c_str()]
    });
}

Result commit(NSString *component, NSString *transaction)
{
    Result root = ensureRoot();
    if (root.error) return root;
    if (!safeName(component) || !safeName(transaction)) return failure(EINVAL, "component or transaction");
    int fd = -1;
    Result lock = acquireLock(&fd);
    if (lock.error) return lock;
    LockGuard guard(fd);
    NSDictionary *policy = componentPolicy(component);
    if (!policy) return failure(ENOENT, "component policy");
    NSDictionary *journal = nil;
    Result loaded = loadJournal(component, &journal);
    if (loaded.error) return loaded;
    bool self = [component isEqual:@"adrenoprobed"];
    NSString *requiredState = self ? @"self_pending" : @"pending_commit";
    if (!journal || ![journal[@"transaction"] isEqual:transaction] ||
        ![journal[@"state"] isEqual:requiredState]) return failure(ESTALE, "pending transaction");
    NSDictionary *manifest = nil;
    std::string incoming;
    Result verified = loadManifestForActivation(component, transaction, &manifest, incoming);
    if (verified.error) return failure(EAUTH, "manifest unavailable for commit");
    if (![manifest[@"version"] isEqual:journal[@"new_version"]] ||
        ![manifest[@"identity_sha256"] isEqual:journal[@"new_identity_sha256"]])
        return failure(EAUTH, "manifest transaction mismatch");
    std::string target = [journal[@"target"] UTF8String];
    Result live = verifyLive(target, component, manifest);
    if (live.error) return failure(EAUTH, "installed files changed before commit");
    if ([component isEqual:@"elish-performance-app"]) {
        Result capture = checkApplicationCapture();
        if (capture.error) return capture;
    }
    NSString *manifestPath = [NSString stringWithFormat:@"%@/manifest.json",
                              [NSString stringWithUTF8String:incoming.c_str()]];
    Result manifestDigest = fileDigest(manifestPath.UTF8String);
    if (manifestDigest.error) return manifestDigest;
    NSMutableDictionary *stateDoc = nil;
    Result stateResult = loadState(&stateDoc);
    if (stateResult.error) return stateResult;
    Result dependencies = checkDependencies(component, manifest, stateDoc);
    if (dependencies.error) return dependencies;
    NSMutableDictionary *components = stateDoc[@"components"];
    NSDictionary *oldEntry = [components[component] isKindOfClass:NSDictionary.class] ? components[component] : @{};
    NSDictionary *currentNew = @{
        @"version": journal[@"new_version"], @"identity_sha256": journal[@"new_identity_sha256"],
        @"manifest_sha256": [NSString stringWithUTF8String:manifestDigest.body.c_str()],
        @"archive_sha256": journal[@"archive_sha256"],
        @"restart": journal[@"restart"], @"target": [NSString stringWithUTF8String:target.c_str()],
        @"code_objects": manifest[@"code_objects"]
    };
    NSDictionary *lastGood = @{
        @"version": journal[@"old_version"], @"identity_sha256": journal[@"old_identity_sha256"],
        @"backup": journal[@"backup"], @"restart": journal[@"restart"],
        @"target": [NSString stringWithUTF8String:target.c_str()]
    };
    NSString *oldBackup = oldEntry[@"last_good"][@"backup"];
    components[component] = @{@"current": currentNew, @"last_good": lastGood};
    Result saved = saveState(stateDoc);
    if (saved.error) return saved;
    Result completed = completeCommittedFromState(component, journal);
    if (completed.error) return completed;
    if ([oldBackup isKindOfClass:NSString.class] && ![oldBackup isEqual:journal[@"backup"]])
        cleanupBackup(oldBackup.UTF8String);
    return jsonResponse(@{@"component": component, @"transaction": transaction, @"state": @"committed",
                          @"version": journal[@"new_version"], @"previous_version": journal[@"old_version"]});
}

Result rollback(NSString *component)
{
    Result root = ensureRoot();
    if (root.error) return root;
    NSDictionary *policy = componentPolicy(component);
    if (!policy) return failure(ENOENT, "component policy");
    if ([policy[@"kind"] isEqual:@"self"]) return failure(ENOTSUP, "self update rollback is automatic");
    int fd = -1;
    Result lock = acquireLock(&fd);
    if (lock.error) return lock;
    LockGuard guard(fd);
    Result idle = requireIdleComponent(component);
    if (idle.error) return idle;
    NSMutableDictionary *stateDoc = nil;
    Result stateResult = loadState(&stateDoc);
    if (stateResult.error) return stateResult;
    NSDictionary *entry = stateDoc[@"components"][component];
    NSDictionary *currentRecord = entry[@"current"];
    NSDictionary *restoreRecord = entry[@"last_good"];
    if (![entry isKindOfClass:NSDictionary.class] || ![currentRecord isKindOfClass:NSDictionary.class] ||
        ![restoreRecord isKindOfClass:NSDictionary.class] || ![restoreRecord[@"backup"] isKindOfClass:NSString.class])
        return failure(ENOENT, "no last-good version");
    std::string target;
    Result resolved = installPath(component, target, nullptr);
    if (resolved.error) return resolved;
    if (![currentRecord[@"target"] isEqual:[NSString stringWithUTF8String:target.c_str()]] ||
        ![restoreRecord[@"target"] isEqual:currentRecord[@"target"]]) return failure(ESTALE,"rollback target");
    std::string backup = [restoreRecord[@"backup"] UTF8String];
    if (!validBackupPath(component, backup)) return failure(EPERM, "rollback backup path");
    Result currentCheck = verifyArtifactForRecord(component, target, currentRecord[@"identity_sha256"]);
    if (currentCheck.error) return failure(EAUTH, "current component changed before rollback");
    Result restoreCheck = verifyArtifactForRecord(component, backup, restoreRecord[@"identity_sha256"]);
    if (restoreCheck.error) return failure(EAUTH, "last-good component verification");
    Result swapped = swapPaths(target, backup);
    if (swapped.error) return swapped;
    Result readback = verifyArtifactForRecord(component, target, restoreRecord[@"identity_sha256"]);
    if (readback.error) {
        (void)swapPaths(target, backup);
        return failure(EAUTH, "rollback readback");
    }
    NSString *restoreMode = restoreRecord[@"restart"] ?: @"none";
    Result health = restartTarget(restoreMode, component, true);
    if (health.error) {
        (void)swapPaths(target, backup);
        (void)restartTarget(currentRecord[@"restart"] ?: @"none", component, false);
        return health;
    }
    NSDictionary *nowCurrent = @{
        @"version": restoreRecord[@"version"], @"identity_sha256": restoreRecord[@"identity_sha256"],
        @"restart": restoreMode, @"target": [NSString stringWithUTF8String:target.c_str()]
    };
    NSDictionary *nowLastGood = @{
        @"version": currentRecord[@"version"], @"identity_sha256": currentRecord[@"identity_sha256"],
        @"backup": [NSString stringWithUTF8String:backup.c_str()],
        @"restart": currentRecord[@"restart"] ?: @"none",
        @"target": [NSString stringWithUTF8String:target.c_str()]
    };
    stateDoc[@"components"][component] = @{@"current": nowCurrent, @"last_good": nowLastGood};
    Result saved = saveState(stateDoc);
    if (saved.error) {
        (void)swapPaths(target, backup);
        (void)restartTarget(currentRecord[@"restart"] ?: @"none", component, false);
        return saved;
    }
    NSString *transaction = [NSString stringWithFormat:@"rollback-%llu",
                             clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / NSEC_PER_MSEC];
    NSDictionary *journal = @{
        @"component": component, @"transaction": transaction, @"state": @"rolled_back",
        @"old_version": currentRecord[@"version"], @"new_version": restoreRecord[@"version"],
        @"old_identity_sha256": currentRecord[@"identity_sha256"],
        @"new_identity_sha256": restoreRecord[@"identity_sha256"],
        @"backup": [NSString stringWithUTF8String:backup.c_str()],
        @"target": [NSString stringWithUTF8String:target.c_str()], @"restart": restoreMode,
        @"created_unix": @([[NSDate date] timeIntervalSince1970])
    };
    Result journalSaved = writeJournalDictionary(journal);
    if (journalSaved.error) return journalSaved;
    return jsonResponse(@{@"component": component, @"version": restoreRecord[@"version"],
                          @"replaced_version": currentRecord[@"version"], @"state": @"rolled_back"});
}

Result cleanup(NSString *transaction)
{
    if (!safeName(transaction)) return failure(EINVAL, "transaction");
    int fd = -1;
    Result lock = acquireLock(&fd);
    if (lock.error) return lock;
    LockGuard guard(fd);
    for (NSDictionary *policy in policyDocument()[@"components"]) {
        NSString *component = policy[@"id"];
        NSDictionary *journal = nil;
        Result loaded = loadJournal(component, &journal);
        if (!loaded.error && journal && [journal[@"transaction"] isEqual:transaction] &&
            ([journal[@"state"] isEqual:@"activating"] || [journal[@"state"] isEqual:@"pending_commit"] ||
             [journal[@"state"] isEqual:@"self_switching"] || [journal[@"state"] isEqual:@"self_pending"] ||
             [journal[@"state"] isEqual:@"rollback_failed"]))
            return failure(EBUSY, "transaction still active");
    }
    cleanupIncoming(transaction);
    return jsonResponse(@{@"transaction": transaction, @"state": @"cleaned"});
}

std::string bootArgumentsHasFlag(const char *name)
{
    char buffer[1024] = {};
    size_t size = sizeof(buffer);
    if (sysctlbyname("kern.bootargs", buffer, &size, nullptr, 0) != 0 || !size || size > sizeof(buffer))
        return "unknown";
    std::string args(buffer, strnlen(buffer, size));
    std::string needle = std::string(name) + "=";
    size_t pos = args.find(needle);
    if (pos == std::string::npos) return "absent";
    if (pos && args[pos - 1] != ' ' && args[pos - 1] != '\t') return "absent";
    size_t end = pos + needle.size();
    while (end < args.size() && args[end] != ' ' && args[end] != '\t') ++end;
    return args.substr(pos + needle.size(), end - pos - needle.size()) == "1" ? "enabled" : "disabled";
}

Result status()
{
    Result root = ensureRoot();
    if (root.error) return root;
    NSMutableDictionary *stateDoc = nil;
    Result stateResult = loadState(&stateDoc);
    if (stateResult.error) return stateResult;
    NSMutableDictionary *components = [NSMutableDictionary dictionary];
    for (NSDictionary *policy in policyDocument()[@"components"]) {
        NSString *component = policy[@"id"];
        std::string target, identity;
        NSString *liveVersion = nil;
        NSArray *codeObjects = nil;
        Result installed = installedIdentity(component, identity, &liveVersion, target, &codeObjects);
        NSDictionary *entry = stateDoc[@"components"][component];
        NSDictionary *current = [entry isKindOfClass:NSDictionary.class] ? entry[@"current"] : nil;
        bool hasState = [current isKindOfClass:NSDictionary.class];
        bool stateMatch = !installed.error && hasState &&
                          [current[@"identity_sha256"] isEqual:[NSString stringWithUTF8String:identity.c_str()]];
        NSMutableDictionary *row = [@{
            @"id": component, @"installed": @(!installed.error), @"managed": @(hasState),
            @"state_match": @(stateMatch),
            @"version": stateMatch ? current[@"version"] : (liveVersion ?: @"0.0.0"),
            @"live_version": liveVersion ?: @"0.0.0",
            @"identity_sha256": [NSString stringWithUTF8String:identity.c_str()] ?: @"",
            @"code_objects": codeObjects ?: @[],
            @"restart_modes": policy[@"restart_modes"], @"reload_scope": policy[@"reload_scope"]
        } mutableCopy];
        if (installed.error) row[@"error"] = [NSString stringWithUTF8String:installed.body.c_str()];
#ifdef ELISH_MONITOR_SHA
        if (!installed.error && [component isEqual:@"elish-performanced"]) {
            row[@"application_authority"] = @"elish-owner-receipt/1";
            row[@"binary_sha256"] = [NSString stringWithUTF8String:kMonitorDigest];
        }
#endif
        if (hasState) {
            row[@"state_version"] = current[@"version"];
            if (!stateMatch) row[@"state_identity_sha256"] = current[@"identity_sha256"];
        }
        NSDictionary *journal = nil;
        if (!loadJournal(component, &journal).error && journal) {
            row[@"journal_state"] = journal[@"state"];
            row[@"journal_transaction"] = journal[@"transaction"];
        }
        NSDictionary *lastGood = stateDoc[@"components"][component][@"last_good"];
        if ([lastGood isKindOfClass:NSDictionary.class]) {
            row[@"last_good_version"] = lastGood[@"version"];
            row[@"last_good_identity_sha256"] = lastGood[@"identity_sha256"];
        }
        components[component] = row;
    }
    char session[64] = {};
    size_t size = sizeof(session);
    if (sysctlbyname("kern.bootsessionuuid",session,&size,nullptr,0) || size>=sizeof(session)) session[0] = 0;
    return jsonResponse(@{
        @"format": @"elish-hotupdate-status/1",
        @"boot_session": [NSString stringWithUTF8String:session],
        @"uptime_ms": @(clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / NSEC_PER_MSEC),
        @"build_id": [NSString stringWithUTF8String:ELISH_HOTUPDATE_BUILD_ID],
        @"commands": [[NSString stringWithUTF8String:kHotUpdateCommandInventory] componentsSeparatedByString:@" "],
        @"owner_key_id": ownerKey()[@"key_id"],
        @"existing_amfi_allow_any_signature": [NSString stringWithUTF8String:
            bootArgumentsHasFlag("amfi_allow_any_signature").c_str()],
        @"components": components,
        @"analysis_only": policyDocument()[@"analysis_only"]
    });
}

Result rollbackSelfBinary(NSDictionary *journal, const char *reason);

Result activateSelf(NSString *transaction)
{
    Result root = ensureRoot();
    if (root.error) return root;
    if (!safeName(transaction)) return failure(EINVAL, "transaction");
    int fd = -1;
    Result lock = acquireLock(&fd);
    if (lock.error) return lock;
    LockGuard guard(fd);
    NSDictionary *policy = componentPolicy(@"adrenoprobed");
    Result idle = requireIdleComponent(@"adrenoprobed");
    if (idle.error) return idle;
    NSDictionary *manifest = nil;
    std::string payload;
    Result prepared = prepareInternal(@"adrenoprobed", transaction, false, &manifest, payload);
    if (prepared.error) return prepared;
    NSMutableDictionary *stateDoc = nil;
    Result stateResult = loadState(&stateDoc);
    if (stateResult.error) return stateResult;
    Result dependencies = checkDependencies(@"adrenoprobed", manifest, stateDoc);
    if (dependencies.error) return dependencies;
    std::string target = [policy[@"target"] UTF8String];
    std::string oldIdentity;
    NSString *inferred = nil;
    NSArray *oldCodes = nil;
    Result oldResult = installedIdentity(@"adrenoprobed", oldIdentity, &inferred, target, &oldCodes);
    if (oldResult.error) return oldResult;
    NSString *recorded = nil;
    Result recordedResult = recordedVersion(stateDoc, @"adrenoprobed", oldIdentity, &recorded);
    if (recordedResult.error) return recordedResult;
    NSString *oldVersion = recorded ?: inferred;
    NSString *newVersion = manifest[@"version"];
    std::string newIdentity = [manifest[@"identity_sha256"] UTF8String];
    int order = 0;
    if (!compareVersion(newVersion, oldVersion, order)) return failure(EPROTO, "installed version");
    if (order < 0) return failure(ENOTSUP, "downgrade rejected");
    if (order == 0 && oldIdentity == newIdentity)
        return jsonResponse(@{@"component": @"adrenoprobed", @"transaction": transaction,
                              @"version": newVersion, @"state": @"already-installed"});
    if (order == 0) return failure(EEXIST, "same version with different content");
    std::string staged = payload + "/adrenoprobed";
    Result newRaw = fileDigest(staged.c_str());
    Result oldRaw = fileDigest(target.c_str());
    if (newRaw.error) return newRaw;
    if (oldRaw.error) return oldRaw;
    std::string backupParent = std::string(kRoot) + "/backups/adrenoprobed/" + transaction.UTF8String;
    std::string backup = backupParent + "/adrenoprobed";
    Result dir = ensureDirectory(std::string(kRoot) + "/backups/adrenoprobed", 0700, true);
    if (!dir.error) dir = ensureDirectory(backupParent, 0700, true);
    if (dir.error) return dir;
    Result copied = copyArtifact(target, backup, false);
    if (copied.error) {
        cleanupBackup(backup);
        return copied;
    }
    Result backupCheck = verifyArtifactForRecord(@"adrenoprobed", backup,
                                                 [NSString stringWithUTF8String:oldIdentity.c_str()]);
    if (backupCheck.error) {
        cleanupBackup(backup);
        return backupCheck;
    }
    NSDictionary *extra = @{
        @"old_pid": @(getpid()),
        @"old_primary_sha256": [NSString stringWithUTF8String:oldRaw.body.c_str()],
        @"new_primary_sha256": [NSString stringWithUTF8String:newRaw.body.c_str()]
    };
    NSDictionary *journal = nil;
    Result saved = saveJournalRecord(manifest, @"adrenoprobed", transaction, oldVersion, newVersion,
                                     oldIdentity, newIdentity, backup, target, @"self",
                                     @"self_switching", oldCodes, manifest[@"code_objects"], extra, &journal);
    if (saved.error) {
        cleanupBackup(backup);
        return saved;
    }
    int ready[2] = {-1, -1};
    if (pipe(ready) != 0) {
        cleanupBackup(backup);
        NSMutableDictionary *failed = [journal mutableCopy];
        failed[@"state"] = @"rolled_back";
        failed[@"reason"] = @"watchdog pipe";
        (void)writeJournalDictionary(failed);
        return failure(errno, "watchdog pipe");
    }
    if (ready[0] == 3 || ready[1] == 3) {
        int readCopy = fcntl(ready[0], F_DUPFD_CLOEXEC, 10);
        int writeCopy = fcntl(ready[1], F_DUPFD_CLOEXEC, 10);
        close(ready[0]);
        close(ready[1]);
        if (readCopy < 0 || writeCopy < 0) {
            if (readCopy >= 0) close(readCopy);
            if (writeCopy >= 0) close(writeCopy);
            cleanupBackup(backup);
            NSMutableDictionary *failed = [journal mutableCopy];
            failed[@"state"] = @"rolled_back";
            failed[@"reason"] = @"watchdog pipe duplicate";
            (void)writeJournalDictionary(failed);
            return failure(EMFILE, "watchdog pipe duplicate");
        }
        ready[0] = readCopy;
        ready[1] = writeCopy;
    }
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_adddup2(&actions, ready[1], 3);
    posix_spawn_file_actions_addclose(&actions, ready[0]);
    posix_spawn_file_actions_addclose(&actions, ready[1]);
    posix_spawnattr_t attr;
    posix_spawnattr_init(&attr);
    posix_spawnattr_setflags(&attr, POSIX_SPAWN_CLOEXEC_DEFAULT);
    char *argv[] = {const_cast<char *>(target.c_str()), const_cast<char *>("--hotupdate-watch"),
                    const_cast<char *>(transaction.UTF8String), nullptr};
    pid_t watcher = 0;
    int spawnError = posix_spawn(&watcher, target.c_str(), &actions, &attr, argv, environ);
    posix_spawn_file_actions_destroy(&actions);
    posix_spawnattr_destroy(&attr);
    close(ready[1]);
    bool readyOK = false;
    if (!spawnError) {
        struct pollfd stream = {ready[0], POLLIN, 0};
        for (int attempt = 0; attempt < 25 && !readyOK; ++attempt) {
            int polled = poll(&stream, 1, 200);
            if (polled < 0 && errno == EINTR) continue;
            if (polled <= 0) continue;
            char byte = 0;
            ssize_t count = read(ready[0], &byte, 1);
            if (count == 1 && byte == 'R') readyOK = true;
            else break;
        }
    }
    close(ready[0]);
    if (spawnError || !readyOK) {
        if (watcher > 1) {
            kill(watcher, SIGKILL);
            while (waitpid(watcher, nullptr, 0) < 0 && errno == EINTR) {}
        }
        cleanupBackup(backup);
        NSMutableDictionary *failed = [journal mutableCopy];
        failed[@"state"] = @"rolled_back";
        failed[@"reason"] = readyOK ? @"watchdog spawn" : @"watchdog did not start";
        (void)writeJournalDictionary(failed);
        return failure(spawnError ? spawnError : ETIMEDOUT, "watchdog start");
    }
    if (rename(staged.c_str(), target.c_str()) != 0) {
        int error = errno;
        kill(watcher, SIGKILL);
        while (waitpid(watcher, nullptr, 0) < 0 && errno == EINTR) {}
        cleanupBackup(backup);
        NSMutableDictionary *failed = [journal mutableCopy];
        failed[@"state"] = @"rolled_back";
        failed[@"reason"] = @"self atomic replace failed";
        (void)writeJournalDictionary(failed);
        return failure(error, "self atomic replace");
    }
    syncDirectory(target.substr(0, target.find_last_of('/')));
    std::string liveIdentity;
    Result live = artifactIdentity(@"adrenoprobed", target, liveIdentity);
    if (live.error || liveIdentity != newIdentity) {
        kill(watcher, SIGKILL);
        while (waitpid(watcher, nullptr, 0) < 0 && errno == EINTR) {}
        (void)rollbackSelfBinary(journal, "self replace verification");
        return failure(EIO, "self replace verification");
    }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 450 * NSEC_PER_MSEC),
                   dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ _exit(1); });
    return jsonResponse(@{
        @"component": @"adrenoprobed", @"transaction": transaction, @"state": @"self_switching",
        @"version": newVersion, @"previous_version": oldVersion, @"watchdog_pid": @(watcher),
        @"reconnect_required": @YES
    });
}

Result rollbackSelfBinary(NSDictionary *journal, const char *reason)
{
    NSString *targetText = journal[@"target"];
    NSString *backupText = journal[@"backup"];
    NSString *oldIdentity = journal[@"old_identity_sha256"];
    if (![targetText isKindOfClass:NSString.class] || ![backupText isKindOfClass:NSString.class] ||
        !isHex([oldIdentity UTF8String], 64)) return failure(EINVAL, "self rollback journal");
    std::string target = targetText.UTF8String;
    std::string backup = backupText.UTF8String;
    if (!fileExists(backup)) return failure(ENOENT, "self rollback backup");
    if (!validBackupPath(@"adrenoprobed", backup)) return failure(EPERM, "self rollback path");
    Result backupIdentity = verifyArtifactForRecord(@"adrenoprobed", backup, oldIdentity);
    if (backupIdentity.error) return failure(EAUTH, "self rollback backup verification");
    NSString *oldRaw = journal[@"old_primary_sha256"];
    if ([oldRaw isKindOfClass:NSString.class] && isHex(oldRaw.UTF8String, 64)) {
        Result raw = fileDigest(backup.c_str());
        if (raw.error || raw.body != oldRaw.UTF8String) return failure(EAUTH, "self rollback raw digest");
    }
    static std::atomic<unsigned> serial{0};
    std::string temp = target + ".hotupdate." + std::to_string(getpid()) + "." + std::to_string(serial.fetch_add(1));
    (void)unlink(temp.c_str());
    if (clonefile(backup.c_str(), temp.c_str(), 0) != 0) {
        NSData *data = [NSData dataWithContentsOfFile:[NSString stringWithUTF8String:backup.c_str()]];
        if (!data) return failure(errno, "self backup read");
        Result written = writeAtomic(temp, data, 0755);
        if (written.error) return written;
    }
    if (chmod(temp.c_str(), 0755) || rename(temp.c_str(), target.c_str()) != 0) {
        int error = errno;
        unlink(temp.c_str());
        return failure(error, "self rollback replace");
    }
    syncDirectory(target.substr(0, target.find_last_of('/')));
    Result digest = fileDigest(target.c_str());
    if (digest.error) return digest;
    if ([oldRaw isKindOfClass:NSString.class] && isHex(oldRaw.UTF8String, 64) &&
        digest.body != oldRaw.UTF8String) return failure(EAUTH, "self rollback digest");
    Result restored = verifyArtifactForRecord(@"adrenoprobed", target, oldIdentity);
    if (restored.error) return restored;
    for (pid_t pid : pidsForPath(target)) {
        if (pid != getpid()) kill(pid, SIGTERM);
    }
    usleep(300000);
    for (pid_t pid : pidsForPath(target)) {
        if (pid != getpid()) kill(pid, SIGKILL);
    }
    NSMutableDictionary *failed = [journal mutableCopy];
    failed[@"state"] = @"rolled_back";
    failed[@"reason"] = [NSString stringWithUTF8String:reason];
    Result saved = writeJournalDictionary(failed);
    if (saved.error) return saved;
    cleanupIncoming(journal[@"transaction"]);
    cleanupBackup(backup);
    return {0, {}};
}

bool debugLockHeld()
{
    int fd = open(kDebugLockPath, O_RDWR | O_CLOEXEC);
    if (fd < 0) return false;
    bool held = flock(fd, LOCK_EX | LOCK_NB) != 0 && errno == EWOULDBLOCK;
    if (!held) (void)flock(fd, LOCK_UN);
    close(fd);
    return held;
}

int watchdogMain(const char *transactionText)
{
    @autoreleasepool {
        NSString *transaction = [NSString stringWithUTF8String:transactionText];
        NSDictionary *journal = nil;
        if (loadJournal(@"adrenoprobed", &journal).error || !journal ||
            ![journal[@"transaction"] isEqual:transaction]) return 2;
        char ready = 'R';
        ssize_t readyBytes = write(3, &ready, 1);
        close(3);
        if (readyBytes != 1) return 2;
        std::string target = [journal[@"target"] UTF8String];
        NSString *newRaw = journal[@"new_primary_sha256"];
        NSString *marker = [NSString stringWithFormat:@"%@/committed/%@",
                            [NSString stringWithUTF8String:kRoot], transaction];
        const uint64_t start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
        uint64_t readyAt = 0;
        uint64_t lostAt = 0;
        for (;;) {
            if (fileExists(marker.UTF8String)) return 0;
            NSDictionary *current = nil;
            if (loadJournal(@"adrenoprobed", &current).error || !current) {
                (void)rollbackSelfBinary(journal, "journal missing");
                return 3;
            }
            NSString *state = current[@"state"];
            if ([state isEqual:@"committed"] || [state isEqual:@"rolled_back"] ||
                [state isEqual:@"rollback_failed"]) return 0;
            bool changed = false;
            if ([newRaw isKindOfClass:NSString.class] && isHex(newRaw.UTF8String, 64)) {
                Result live = fileDigest(target.c_str());
                changed = live.error || live.body != newRaw.UTF8String;
            } else {
                std::string live;
                Result result = artifactIdentity(@"adrenoprobed", target, live);
                changed = result.error || live != [journal[@"new_identity_sha256"] UTF8String];
            }
            if (changed) {
                (void)rollbackSelfBinary(journal, "live digest changed");
                return 3;
            }
            NSNumber *oldPid = journal[@"old_pid"];
            if ([oldPid isKindOfClass:NSNumber.class] && oldPid.intValue > 1 &&
                processPath(oldPid.intValue) == target) {
                usleep(100000);
                continue;
            }
            const uint64_t now = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
            if (debugLockHeld()) {
                if (!readyAt) readyAt = now;
                lostAt = 0;
                if (now - readyAt > 22ULL * NSEC_PER_SEC) {
                    (void)rollbackSelfBinary(journal, "commit timeout");
                    return 4;
                }
            } else {
                readyAt = 0;
                if (!lostAt) lostAt = now;
                if (now - lostAt > 12ULL * NSEC_PER_SEC || now - start > 40ULL * NSEC_PER_SEC) {
                    (void)rollbackSelfBinary(journal, "service failed to start");
                    return 5;
                }
            }
            usleep(200000);
        }
    }
}

Result stopTargetProcesses(NSString *mode, NSString *component)
{
    std::string executable;
    if ([mode isEqual:@"none"]) return {0, {}};
    if ([mode isEqual:@"service"]) {
        executable = "/private/var/ngpu/bin/elish-performanced";
    } else if ([mode isEqual:@"app"]) {
        std::string app;
        Result resolved = resolveApplication(componentPolicy(component)[@"identifier"], app, executable);
        if (resolved.error) return {0, {}};
        executable = app + "/" + executable;
    } else if ([mode isEqual:@"preferences"]) {
        std::string app;
        Result resolved = resolveApplication(@"com.apple.Preferences", app, executable);
        if (resolved.error) return {0, {}};
        executable = app + "/" + executable;
    } else if ([mode isEqual:@"weather"]) {
        std::string app;
        Result resolved = resolveApplication(@"com.apple.weather", app, executable);
        if (resolved.error) return {0, {}};
        executable = app + "/" + executable;
    } else if ([mode isEqual:@"game"]) {
        std::string app;
        Result resolved = resolveApplication(@"com.bilibili.star", app, executable);
        if (resolved.error) return {0, {}};
        executable = app + "/" + executable;
    } else {
        return failure(EINVAL, "restart mode");
    }
    terminatePath(executable);
    return {0, {}};
}

void recover()
{
    @autoreleasepool {
        if (ensureRoot().error) return;
        DIR *dir = opendir((std::string(kRoot) + "/journal").c_str());
        if (!dir) return;
        bool exitAfter = false;
        struct dirent *entry;
        while ((entry = readdir(dir))) {
            std::string name = entry->d_name;
            if (name.size() <= 5 || name.substr(name.size() - 5) != ".json") continue;
            NSString *component = [NSString stringWithUTF8String:name.substr(0, name.size() - 5).c_str()];
            if (!safeName(component) || !componentPolicy(component)) continue;
            NSDictionary *journal = nil;
            if (loadJournal(component, &journal).error || !journal) continue;
            NSString *state = journal[@"state"];
            if ([component isEqual:@"adrenoprobed"]) {
                if ([state isEqual:@"self_switching"]) {
                    std::string target = [journal[@"target"] UTF8String];
                    std::string identity;
                    Result live = artifactIdentity(component, target, identity);
                    if (!live.error && identity == [journal[@"new_identity_sha256"] UTF8String]) {
                        NSMutableDictionary *pending = [journal mutableCopy];
                        pending[@"state"] = @"self_pending";
                        (void)writeJournalDictionary(pending);
                    } else {
                        Result rolled = rollbackSelfBinary(journal, "startup verification");
                        if (!rolled.error) exitAfter = true;
                    }
                } else if ([state isEqual:@"self_pending"]) {
                    NSString *transaction = journal[@"transaction"];
                    NSString *marker = [NSString stringWithFormat:@"%@/committed/%@",
                                        [NSString stringWithUTF8String:kRoot], transaction];
                    NSMutableDictionary *stateDoc = nil;
                    Result loaded = loadState(&stateDoc);
                    if (fileExists(marker.UTF8String) ||
                        (!loaded.error && stateCurrentMatches(stateDoc, component, journal))) {
                        (void)completeCommittedFromState(component, journal);
                    } else {
                        Result rolled = rollbackSelfBinary(journal, "uncommitted startup restart");
                        if (!rolled.error) exitAfter = true;
                    }
                }
                continue;
            }
            if (![state isEqual:@"activating"] && ![state isEqual:@"pending_commit"]) continue;
            NSMutableDictionary *stateDoc = nil;
            Result loaded = loadState(&stateDoc);
            if (!loaded.error && stateCurrentMatches(stateDoc, component, journal)) {
                (void)completeCommittedFromState(component, journal);
                continue;
            }
            Result restored = restoreBackup(component, journal, false, false);
            NSMutableDictionary *updated = [journal mutableCopy];
            if (restored.error) {
                updated[@"state"] = @"rollback_failed";
                updated[@"error"] = [NSString stringWithFormat:@"startup recovery=%@",
                                     [NSString stringWithUTF8String:restored.body.c_str()]];
                (void)writeJournalDictionary(updated);
                continue;
            }
            (void)stopTargetProcesses(journal[@"restart"], component);
            cleanupBackup([journal[@"backup"] UTF8String]);
            cleanupIncoming(journal[@"transaction"]);
            updated[@"state"] = @"rolled_back";
            updated[@"reason"] = @"startup recovery";
            (void)writeJournalDictionary(updated);
        }
        closedir(dir);
        if (exitAfter) _exit(1);
    }
}

Result executeRequest(NSArray<NSString *> *args)
{
    NSUInteger count = args.count;
    const std::string command = count ? utf8(args[0]) : "";
    if (command == "hotupdate-status" && count == 1) return status();
    if (command == "hotupdate-begin" && count == 3) return begin(args[1], args[2]);
    if (command == "hotupdate-prepare" && count == 3) return prepare(args[1], args[2]);
    if ((command == "hotupdate-activate" || command == "hotupdate-commit") && (count == 3 || count == 4)) {
        if (command == "hotupdate-commit" && count != 3) return failure(EINVAL, "commit arguments");
        NSString *component = args[1];
        if ([component isEqual:@"adrenoprobed"] && command == "hotupdate-activate")
            return activateSelf(args[2]);
        if ([component isEqual:@"adrenoprobed"]) return commit(component, args[2]);
        return command == "hotupdate-activate" ? activate(component, args[2], count == 4 ? args[3] : nil)
                                               : commit(component, args[2]);
    }
    if (command == "hotupdate-rollback" && count == 2) return rollback(args[1]);
    if (command == "hotupdate-clean" && count == 2) return cleanup(args[1]);
    return failure(EINVAL, "hotupdate command");
}

} // namespace hotupdate
