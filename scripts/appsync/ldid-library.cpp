// SPDX-License-Identifier: AGPL-3.0-or-later
// Procursus ldid as a process-local library for installd.

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <sstream>
#include <streambuf>
#include <string>
#include <vector>

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <regex.h>
#include <stdbool.h>
#include <stdint.h>
#include <unistd.h>

#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/types.h>

#include <openssl/opensslv.h>
#if OPENSSL_VERSION_MAJOR >= 3
#include <openssl/provider.h>
#endif
#include <openssl/asn1t.h>
#include <openssl/err.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/pkcs12.h>
#include <openssl/pkcs7.h>
#include <openssl/ui.h>
#include <openssl/x509.h>

#include <plist/plist.h>

namespace unixnu_ldid {
struct Stop {
    int code;
};

[[noreturn]] static void stop(int code) {
    throw Stop{code};
}
}

// ldid 的失败出口改为展开到此处，避免结束 installd。
#define exit(code) unixnu_ldid::stop(code)
#define main unixnu_ldid_main
#include "ldid.cpp"
#undef main
#undef exit

extern "C" __attribute__((visibility("default")))
int unixnu_ldid_sign_bundle(const char *path, char *message, size_t size) {
    static std::mutex lock;
    std::lock_guard<std::mutex> guard(lock);
    auto report = [&](const std::string &text) {
        if (message && size) snprintf(message, size, "%s", text.c_str());
    };
    report("");
    if (!path || !*path) {
        report("no path to sign");
        return 1;
    }
    flag_w = false;
    flag_U = false;
    password.clear();
    flag_H = false;
    flag_t = NULL;
    do_sha1 = true;
    do_sha256 = true;
    cleanup.clear();

    std::string target(path);
    char program[] = "ldid", hash[] = "-Hsha256", merge[] = "-M", adhoc[] = "-S";
    char *arguments[] = {program, hash, merge, adhoc, &target[0], NULL};
    int status;
    try {
        status = unixnu_ldid_main(5, arguments);
        if (status)
            report("ldid returned " + std::to_string(status));
    } catch (const unixnu_ldid::Stop &stop) {
        status = stop.code;
        if (status)
            report("ldid stopped with status " + std::to_string(status));
    } catch (const char *problem) {
        status = 1;
        report(problem);
    } catch (const std::exception &problem) {
        status = 1;
        report(problem.what());
    } catch (...) {
        status = 1;
        report("ldid raised an unknown exception");
    }
    cleanupfunc();
    cleanup.clear();
    return status;
}
