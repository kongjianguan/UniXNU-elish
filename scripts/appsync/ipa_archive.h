// SPDX-License-Identifier: GPL-3.0-or-later
#ifndef UNIXNU_IPA_ARCHIVE_H
#define UNIXNU_IPA_ARCHIVE_H

#include <stddef.h>
#include <stdint.h>

int unixnu_ipa_info_plist(const char *path, uint8_t **data, size_t *size);

#endif
