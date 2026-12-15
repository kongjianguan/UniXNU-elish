#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int kern_return_t;
typedef struct {
	uint8_t error;
} TCReturn_t;
typedef struct {
	int unused;
} TrustCacheQueryToken_t;
typedef struct {
	int unused;
} TrustCacheRuntime_t;
typedef struct {
	int unused;
} TrustCache_t;
typedef struct {
	uint8_t CDHash[20];
	uint8_t hashType;
	uint8_t flags;
	uint8_t constraintCategory;
	uint8_t reserved0;
} __attribute__((packed)) TrustCacheEntry2_t;
typedef struct {
	uint32_t version;
	uint8_t uuid[16];
	uint32_t numEntries;
	TrustCacheEntry2_t entries[0];
} __attribute__((packed)) TrustCacheModule2_t;

#define KERN_SUCCESS 0
#define KERN_FAILURE 5
#define KERN_INVALID_ARGUMENT 4
#define KERN_NOT_FOUND 49
#define KERN_NOT_SUPPORTED 45
#define KERN_RESOURCE_SHORTAGE 65
#define kTCReturnSuccess 0
#define kTCReturnNotFound 1
#define kTCReturnError 2
#define kTCQueryTypeAll 0
#define kTCTypeEngineering 2
#define CONFIG_SPTM 0
#define PMAP_CS_PPL_MONITOR 0
#define Z_WAITOK_ZERO 0

static TrustCacheRuntime_t runtime;
static TrustCacheRuntime_t *trust_cache_rt = &runtime;
static pthread_mutex_t trust_cache_rt_lock = PTHREAD_MUTEX_INITIALIZER;
static bool force_query_error;
static int force_load_error;
static unsigned allocations;

typedef struct {
	const uint8_t *bytes;
	TrustCache_t *cache;
	TrustCacheModule2_t *module;
	size_t size;
} LoadedModule;

static LoadedModule loaded[65536];
static size_t loaded_count;
static uint8_t slots[131072][20];
static bool occupied[131072];

static size_t slot_index(const uint8_t cdhash[20]) {
	uint64_t hash = 1469598103934665603ULL;
	for (size_t i = 0; i < 20; ++i) {
		hash = (hash ^ cdhash[i]) * 1099511628211ULL;
	}
	return (size_t)hash & (131072 - 1);
}

static bool contains(const uint8_t cdhash[20]) {
	size_t at = slot_index(cdhash);
	for (size_t i = 0; i < 131072; ++i) {
		size_t slot = (at + i) & (131072 - 1);
		if (!occupied[slot]) {
			return false;
		}
		if (memcmp(slots[slot], cdhash, 20) == 0) {
			return true;
		}
	}
	abort();
}

static TCReturn_t test_query(TrustCacheRuntime_t *cache, int type, const uint8_t *cdhash,
    TrustCacheQueryToken_t *token) {
	assert(cache == trust_cache_rt && type == kTCQueryTypeAll && cdhash && token);
	if (force_query_error) {
		return (TCReturn_t){.error = kTCReturnError};
	}
	return (TCReturn_t){.error = contains(cdhash) ? kTCReturnSuccess : kTCReturnNotFound};
}

static TCReturn_t test_load(TrustCacheRuntime_t *cache, int type, TrustCache_t *entry,
    uintptr_t address, size_t size) {
	assert(cache == trust_cache_rt && type == kTCTypeEngineering && entry && address && size);
	if (force_load_error) {
		return (TCReturn_t){.error = (uint8_t)force_load_error};
	}
	TrustCacheModule2_t *module = (TrustCacheModule2_t *)(uintptr_t)address;
	assert(size == sizeof(*module) + sizeof(module->entries[0]));
	assert(module->version == 2 && module->numEntries == 1);
	assert(size > 0 && loaded_count < 65536);
	assert(contains(module->entries[0].CDHash) == false);
	assert(module->entries[0].flags == 0 && module->entries[0].constraintCategory == 0 &&
	    module->entries[0].reserved0 == 0);
	assert(module->uuid[0] == (uint8_t)(module->entries[0].CDHash[0] ^ 0xa5));
	assert(module->uuid[15] == (uint8_t)(module->entries[0].CDHash[15] ^
	    module->entries[0].hashType));
	size_t slot = slot_index(module->entries[0].CDHash);
	while (occupied[slot]) {
		slot = (slot + 1) & (131072 - 1);
	}
	occupied[slot] = true;
	memcpy(slots[slot], module->entries[0].CDHash, 20);
	loaded[loaded_count++] = (LoadedModule){
		.bytes = (const uint8_t *)(uintptr_t)address,
		.cache = entry,
		.module = module,
		.size = size,
	};
	return (TCReturn_t){.error = kTCReturnSuccess};
}

typedef struct {
	struct {
		TCReturn_t (*query)(TrustCacheRuntime_t *, int, const uint8_t *, TrustCacheQueryToken_t *);
		TCReturn_t (*loadModule)(TrustCacheRuntime_t *, int, TrustCache_t *, uintptr_t, size_t);
	} TrustCache;
} AMFI;

static AMFI amfi_storage = {{test_query, test_load}};
static AMFI *amfi = &amfi_storage;

static kern_return_t xnu_query_trust_cache(int type, const uint8_t *cdhash,
    TrustCacheQueryToken_t *token) {
	pthread_mutex_lock(&trust_cache_rt_lock);
	TCReturn_t result = amfi->TrustCache.query(trust_cache_rt, type, cdhash, token);
	pthread_mutex_unlock(&trust_cache_rt_lock);
	return result.error == kTCReturnSuccess ? KERN_SUCCESS : KERN_NOT_FOUND;
}

#define lck_rw_lock_exclusive(lock) pthread_mutex_lock(lock)
#define lck_rw_unlock_exclusive(lock) pthread_mutex_unlock(lock)
#define kalloc_type(type, flags) (allocations++, (type *)calloc(1, sizeof(type)))
#define kfree_type(type, pointer) (free(pointer))
#define kalloc_data(size, flags) (allocations++, calloc(1, size))
#define kfree_data(pointer, size) (free(pointer))

#include "elish_appsync_trust.inc"

static void hash_for(uint32_t index, uint8_t out[20]) {
	out[0] = (uint8_t)index;
	out[1] = (uint8_t)(index >> 8);
	out[2] = (uint8_t)(index >> 16);
	out[3] = (uint8_t)(index >> 24);
	for (size_t i = 4; i < 20; ++i) {
		out[i] = (uint8_t)(index * 37u + i * 97u + 3u);
	}
}

static struct {
	const char *path;
	bool expected;
} paths[] = {
	{"/private/var/containers/Bundle/Application/UUID/Demo.app/Demo", true},
	{"/var/containers/Bundle/Application/UUID/Demo.app/Frameworks/Kit.framework/Kit", true},
	{"/private/var/installd/Library/Caches/staging/Demo.app/PlugIns/W.appex/W", true},
	{"/private/var/mobile/Media/PublicStaging/Demo.app/Extensions/C.appex/C", true},
	{"/System/Library/CoreServices/SpringBoard.app/SpringBoard", false},
	{"/private/var/staged_system_apps/Weather.app/Weather", false},
	{"/var/staged_system_apps/Weather.app/Weather", false},
	{"/private/var-other/Fake.app/Fake", false},
	{"/private/var/Fake.appx/Fake", false},
	{"/private/var/Fake.app", false},
	{"/private/var/containers/Bundle/Application/.app/Fake", false},
	{"/private/var/containers/Bundle/Application/Fake.app.bak/Fake", false},
	{"/private/var/../System/Fake.app/Fake", false},
	{"/private/var/./Fake.app/Fake", false},
};

static void test_paths(void) {
	assert(!elish_appsync_user_code_path(NULL));
	for (size_t i = 0; i < sizeof(paths) / sizeof(paths[0]); ++i) {
		assert(elish_appsync_user_code_path(paths[i].path) == paths[i].expected);
	}
}

static void test_readiness_and_failures(void) {
	uint8_t first[20];
	hash_for(1, first);
	assert(elish_appsync_trust_user_code(paths[0].path, first, 2) == KERN_SUCCESS);
	assert(loaded_count == 0 && allocations == 0);
	elish_appsync_runtime_mark_ready();
	assert(elish_appsync_runtime_is_ready());
	assert(elish_appsync_trust_user_code(paths[0].path, first, 2) == KERN_SUCCESS);
	assert(loaded_count == 1);
	unsigned before = allocations;
	assert(elish_appsync_trust_user_code(paths[0].path, first, 2) == KERN_SUCCESS);
	assert(allocations == before && loaded_count == 1);
	assert(elish_appsync_trust_user_code("/System/Library/CoreServices/SpringBoard.app/SpringBoard",
	    first, 2) == KERN_SUCCESS && loaded_count == 1);
	assert(elish_appsync_trust_user_code("/private/var/staged_system_apps/Weather.app/Weather",
	    first, 2) == KERN_SUCCESS && loaded_count == 1);
	assert(elish_appsync_trust_user_code(paths[0].path, first, 0) == KERN_INVALID_ARGUMENT);
	assert(elish_appsync_trust_user_code(paths[0].path, NULL, 2) == KERN_INVALID_ARGUMENT);
	uint8_t failure[20];
	hash_for(2, failure);
	force_load_error = kTCReturnError;
	assert(elish_appsync_trust_user_code(paths[0].path, failure, 2) == KERN_FAILURE);
	assert(loaded_count == 1);
	force_load_error = 0;
	assert(elish_appsync_trust_user_code(paths[0].path, failure, 2) == KERN_SUCCESS);
	assert(loaded_count == 2);
}

static uint8_t concurrent_hash[20];
static _Atomic unsigned concurrent_failed;

static void *concurrent_register(void *argument) {
	(void)argument;
	for (int i = 0; i < 100; ++i) {
		if (elish_appsync_trust_user_code(paths[1].path, concurrent_hash, 2) != KERN_SUCCESS) {
			atomic_fetch_add(&concurrent_failed, 1);
		}
	}
	return NULL;
}

static void test_concurrency(void) {
	hash_for(3, concurrent_hash);
	pthread_t threads[8];
	for (size_t i = 0; i < 8; ++i) {
		assert(pthread_create(&threads[i], NULL, concurrent_register, NULL) == 0);
	}
	for (size_t i = 0; i < 8; ++i) {
		assert(pthread_join(threads[i], NULL) == 0);
	}
	assert(atomic_load(&concurrent_failed) == 0 && loaded_count == 3);
}

static void test_limit(void) {
	uint8_t hash[20];
	uint32_t index = 1000;
	while (loaded_count < 65536) {
		hash_for(index++, hash);
		if (elish_appsync_trust_user_code(paths[0].path, hash, 2) != KERN_SUCCESS) {
			assert(loaded_count == 65536);
			break;
		}
	}
	assert(loaded_count == 65536);
	hash_for(index++, hash);
	assert(elish_appsync_trust_user_code(paths[0].path, hash, 2) == KERN_RESOURCE_SHORTAGE);
	assert(loaded_count == 65536);
}

int main(void) {
	test_paths();
	test_readiness_and_failures();
	test_concurrency();
	test_limit();
	for (size_t i = 0; i < loaded_count; ++i) {
		free((void *)loaded[i].bytes);
		free(loaded[i].cache);
	}
	printf("PASS: path scope, readiness, failures, concurrency, dedupe, limit=%zu\n", loaded_count);
	return 0;
}
