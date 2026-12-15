// SPDX-License-Identifier: GPL-3.0-or-later
#include "ipa_archive.h"
#include "unzip.h"
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

enum {
    IPA_ARCHIVE_LIMIT = 16 * 1024 * 1024,
    IPA_NAME_LIMIT = 4096,
};

static bool main_info_plist(const char *name, size_t length) {
    static const char prefix[] = "Payload/";
    static const char suffix[] = ".app/Info.plist";
    const size_t pre = sizeof(prefix) - 1;
    const size_t suf = sizeof(suffix) - 1;
    if (length > 0 && name[0] == '/') {
        ++name;
        --length;
    }
    if (length <= pre + suf || memcmp(name, prefix, pre) != 0 ||
        memcmp(name + length - suf, suffix, suf) != 0) {
        return false;
    }
    for (size_t i = pre; i < length - suf; ++i) {
        if (name[i] == '/') {
            return false;
        }
    }
    return true;
}

int unixnu_ipa_info_plist(const char *path, uint8_t **data, size_t *size) {
    if (!path || !data || !size) {
        return -1;
    }
    *data = NULL;
    *size = 0;
    unzFile archive = unzOpen64(path);
    if (!archive) {
        return -2;
    }
    int found = -3;
    do {
        unz_file_info64 info;
        if (unzGetCurrentFileInfo64(archive, &info, NULL, 0, NULL, 0, NULL, 0) != UNZ_OK) {
            found = -4;
            break;
        }
        if (info.size_filename > IPA_NAME_LIMIT) {
            continue;
        }
        char *name = malloc(info.size_filename + 1);
        if (!name) {
            found = -5;
            break;
        }
        if (unzGetCurrentFileInfo64(archive, &info, name, info.size_filename + 1, NULL, 0, NULL, 0) != UNZ_OK) {
            free(name);
            found = -4;
            break;
        }
        bool match = main_info_plist(name, info.size_filename);
        free(name);
        if (!match) {
            continue;
        }
        if (info.flag & 1) {
            found = -6;
            break;
        }
        if (info.uncompressed_size == 0 || info.uncompressed_size > IPA_ARCHIVE_LIMIT ||
            info.compressed_size > IPA_ARCHIVE_LIMIT) {
            found = -7;
            break;
        }
        size_t length = (size_t)info.uncompressed_size;
        uint8_t *buffer = malloc(length);
        if (!buffer) {
            found = -5;
            break;
        }
        if (unzOpenCurrentFile(archive) != UNZ_OK) {
            free(buffer);
            found = -8;
            break;
        }
        size_t done = 0;
        while (done < length) {
            unsigned chunk = (unsigned)(length - done > 1024 * 1024 ? 1024 * 1024 : length - done);
            int count = unzReadCurrentFile(archive, buffer + done, chunk);
            if (count <= 0) {
                break;
            }
            done += (size_t)count;
        }
        uint8_t extra;
        int trailing = unzReadCurrentFile(archive, &extra, 1);
        int closed = unzCloseCurrentFile(archive);
        if (done != length || trailing != 0 || closed != UNZ_OK) {
            free(buffer);
            found = -8;
            break;
        }
        *data = buffer;
        *size = length;
        found = 0;
        break;
    } while (unzGoToNextFile(archive) == UNZ_OK);
    unzClose(archive);
    return found;
}
