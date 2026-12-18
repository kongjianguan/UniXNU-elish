#include <cassert>
#include <cstdarg>
#include <cstdio>
#include <string>
#include <sys/stat.h>
#include <unistd.h>

static int sandboxed, denied, mode, accessResult, created, checked;
static std::string key, value;

static int probe(pid_t pid, const char *operation, int type, ...) {
    assert(pid == getpid());
    if (!operation) return sandboxed;
    assert(std::string(operation) == "file-write-create" && type == (1 | 0x40000000));
    va_list args;
    va_start(args, type);
    assert(std::string(va_arg(args, const char *)) == "test/ir3");
    va_end(args);
    ++checked;
    return denied;
}

static int create(const char *path, int permissions) {
    assert(std::string(path) == "test/ir3" && permissions == 0700);
    ++created;
    return -1;
}

static int inspect(const char *path, struct stat *info) {
    assert(std::string(path) == "test/ir3" && created == 1);
    info->st_mode = mode;
    return mode ? 0 : -1;
}

static int permission(const char *path, int mask) {
    assert(std::string(path) == "test/ir3" && mask == (W_OK | X_OK) && mode == S_IFDIR);
    return accessResult;
}

static int environment(const char *name, const char *argument, int overwrite) {
    assert(key.empty() && overwrite == 0);
    key = name;
    value = argument;
    return 0;
}

#define sandbox_check probe
#define mkdir create
#define stat(...) inspect(__VA_ARGS__)
#define access permission
#define setenv environment
#include "cache-method.h"

int main() {
    int allowed = 0, disabled = 0;
    for (bool empty : {false, true}) for (int sandbox : {0, 1}) for (int refuse : {0, 1})
    for (int kind : {0, S_IFDIR, S_IFREG}) for (int result : {-1, 0}) {
        key.clear();
        sandboxed = sandbox;
        denied = refuse;
        mode = kind;
        accessResult = result;
        created = checked = 0;
        configureShaderDiskCache(empty ? "" : "test");
        const bool permitted = !empty && (!sandbox || !refuse);
        assert(created == int(permitted) && checked == int(!empty && sandbox));
        if (permitted && kind == S_IFDIR && result == 0) {
            assert(key == "MESA_SHADER_CACHE_DIR" && value == "test/ir3");
            ++allowed;
        } else {
            assert(key == "MESA_SHADER_CACHE_DISABLE" && value == "true");
            ++disabled;
        }
    }
    assert(allowed == 3 && disabled == 45);
    std::printf("cache allowed=%d disabled=%d\n", allowed, disabled);
}
