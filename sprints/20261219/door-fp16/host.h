#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>

static inline char *host_strndup(const char *source, size_t limit)
{
   size_t length = strnlen(source, limit);
   char *copy = malloc(length + 1);
   if (copy) {
      memcpy(copy, source, length);
      copy[length] = 0;
   }
   return copy;
}

#define strndup host_strndup
#define getline(...) (abort(), -1)
#define build_id_find_nhdr_for_addr(...) (abort(), NULL)
#define build_id_length(...) (abort(), 0u)
#define build_id_data(...) (abort(), NULL)
#define open_memstream(...) (abort(), (FILE *)NULL)
#define fmemopen(...) (abort(), (FILE *)NULL)
