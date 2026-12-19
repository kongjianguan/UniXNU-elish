#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef int thread_t;
typedef int proc_t;
typedef int kern_return_t;
typedef struct {
    unsigned num_clusters, num_cpus;
    struct { unsigned cluster_type, num_cpus, cpu_mask; } clusters[3];
} ml_topology_info_t;

enum { THREAD_BIND_SOFT = 2, THREAD_BIND_ELIGIBLE_ONLY = 4, THREAD_QOS_USER_INTERACTIVE = 6, CLUSTER_TYPE_P = 2 };
#define THREAD_BOUND_CLUSTER_NONE UINT32_MAX
static ml_topology_info_t topology;
static int scenario;
static unsigned calls;
static int PE_parse_boot_argn(const char *key, uint32_t *value, size_t bytes) {
    assert(!strcmp(key, "elish-encode-prime") && bytes == sizeof(*value));
    *value = scenario == 2 ? 0 : scenario == 3 ? 2 : 1;
    return scenario != 1;
}
static unsigned ml_get_cluster_count(void) { return scenario == 4 ? 2 : 3; }
static unsigned ml_get_die_cluster_id(unsigned cluster) { assert(cluster == 2); return scenario == 5 ? 1 : 2; }
static const ml_topology_info_t *ml_get_topology_info(void) { return scenario == 6 ? NULL : &topology; }
static int current_thread(void) { return 31; }
static unsigned thread_bound_cluster_id(int thread) { assert(thread == 31); return scenario == 7 ? 1 : UINT32_MAX; }
static int thread_get_requested_qos(int thread, int *priority) { assert(thread == 31 && !priority); return scenario == 8 ? 4 : 6; }
static void proc_selfname(char *buffer, int size) { snprintf(buffer, size, "%s", scenario == 9 ? "Unity" : "Yuanshen"); }
static const char *csproc_get_identity(int process) {
    assert(process == 37);
    return scenario == 10 ? NULL : scenario == 11 ? "com.miHoYo.other" : "com.miHoYo.Yuanshen";
}
static int proc_getcdhash(int process, unsigned char *bytes) {
    assert(process == 37);
    const unsigned char hash[] = {0x60,0x5c,0xdd,0x3f,0xd0,0x79,0x36,0xe6,0x08,0x1c,0x61,0x48,0x24,0x2c,0x0e,0xd4,0xcf,0x67,0x0b,0xb0};
    memcpy(bytes, hash, sizeof(hash));
    if (scenario == 12) bytes[19] ^= 1;
    return scenario == 13;
}
static int thread_bind_cluster_id(int thread, int cluster, int flags) {
    assert(thread == 31 && cluster == 2 && flags == 6);
    ++calls;
    return scenario == 20 ? 1 : 0;
}
static int proc_selfpid(void) { return 37; }
static int thread_tid(int thread) { return thread; }
#include "helper.h"

int main(void) {
    for (scenario = 0; scenario <= 20; ++scenario) {
        calls = 0;
        topology.num_clusters = scenario == 14 ? 2 : 3;
        topology.num_cpus = scenario == 15 ? 7 : 8;
        topology.clusters[2].cluster_type = scenario == 16 ? 0 : CLUSTER_TYPE_P;
        topology.clusters[2].num_cpus = scenario == 17 ? 3 : 1;
        topology.clusters[2].cpu_mask = scenario == 18 ? 0x40 : 0x80;
        elish_prefer_encode_prime(37, scenario == 19 ? "UnityGfx" : "native-metal-encode");
        assert(calls == (scenario == 0 || scenario == 20));
    }
    puts("21 host cases passed, including rejected soft bind without retry");
    return 0;
}
