#include "ipa_archive.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned char *read_file(const char *path, size_t *size) {
    FILE *file = fopen(path, "rb");
    if (!file || fseek(file, 0, SEEK_END) || (*size = (size_t)ftell(file), fseek(file, 0, SEEK_SET))) {
        return NULL;
    }
    unsigned char *data = malloc(*size ? *size : 1);
    if (!data || fread(data, 1, *size, file) != *size) {
        free(data);
        data = NULL;
    }
    fclose(file);
    return data;
}

int main(int argc, char **argv) {
    if (argc != 3) {
        return 2;
    }
    unsigned char *actual = NULL;
    size_t size = 0;
    int result = unixnu_ipa_info_plist(argv[1], &actual, &size);
    if (result) {
        printf("rejected %s with %d\n", argv[1], result);
        return 1;
    }
    size_t expected_size = 0;
    unsigned char *expected = read_file(argv[2], &expected_size);
    int same = expected && expected_size == size && memcmp(expected, actual, size) == 0;
    free(expected);
    free(actual);
    if (!same) {
        printf("content mismatch for %s\n", argv[1]);
        return 1;
    }
    return 0;
}
