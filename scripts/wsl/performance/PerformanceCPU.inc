struct ElishThreadCount {
    uint64_t tid;
    uint64_t cycles;
    uint64_t touched;
};

struct alignas(64) ElishCpuCount {
    uint64_t last;
    uint64_t elapsed;
    uint64_t previous;
    uint64_t lastThread;
    uint32_t enabled;
};

static constexpr unsigned kPerfEntries = 4096;
static ElishThreadCount *gPerfThreads;
static ElishCpuCount gCpuCounts[8];
static uint64_t gSampleThrough, gSampleInterval;
static uint32_t gPerfFrequency[3], gPerfTemperatureValid;
static int gPerfTemperature[2];

static void updatePerformanceSensors() {
    for (unsigned d = 0; d < 3; ++d) {
        const unsigned freq = gDvfs[d].ready ?
            (rd32(gDomain[d].va, kRegDomainState) & 0xff) * kXoKHz / 1000 : 0;
        __atomic_store_n(&gPerfFrequency[d], freq, __ATOMIC_RELEASE);
    }
    for (unsigned d = 0; d < 2; ++d)
        __atomic_store_n(&gPerfTemperature[d], gTsensDeciC[d], __ATOMIC_RELEASE);
    __atomic_store_n(&gPerfTemperatureValid, unsigned(gThermalReady), __ATOMIC_RELEASE);
}

static bool initializeCycleCounter() {
    uint64_t dfr, mode, enable, interrupts;
    __asm__ volatile("mrs %0, id_aa64dfr0_el1" : "=r"(dfr));
    const unsigned version = (dfr >> 8) & 15;
    if (!version || version == 15) return false;
    __asm__ volatile("mrs %0, pmcr_el0" : "=r"(mode));
    __asm__ volatile("mrs %0, pmcntenset_el0" : "=r"(enable));
    __asm__ volatile("mrs %0, pmintenset_el1" : "=r"(interrupts));
    constexpr uint64_t cycleBit = 1ull << 31;
    if ((interrupts & cycleBit) || (!(mode & 1) && enable)) return false;
    if ((enable & cycleBit) && (mode & 1)) {
        uint64_t filter;
        __asm__ volatile("mrs %0, pmccfiltr_el0" : "=r"(filter));
        return !(filter & (3ull << 30)) && !(mode & 8);
    }
    // PMCR 的 P、C 位会重置计数器。保留已有事件，周期按每个时钟计数。
    const uint64_t next = (mode & ~14ull) | 65ull;
    __asm__ volatile("msr pmccfiltr_el0, xzr\n"
                     "msr pmcr_el0, %0\n"
                     "msr pmcntenset_el0, %1\n"
                     "isb" :: "r"(next), "r"(cycleBit) : "memory");
    __asm__ volatile("mrs %0, pmcntenset_el0" : "=r"(enable));
    return (enable & cycleBit) != 0;
}

static inline unsigned counterIndex(uint64_t tid) {
    return unsigned((tid * 11400714819323198485ull) >> 52);
}

static inline void accountCycles(ElishCpuCount &core, uint64_t now, uint64_t tid, uint64_t next) {
    if (core.enabled == 0) {
        __atomic_store_n(&core.enabled, initializeCycleCounter() ? 1u : 2u, __ATOMIC_RELEASE);
    }
    if (core.enabled != 1) return;
    uint64_t value;
    __asm__ volatile("isb\nmrs %0, pmccntr_el0" : "=r"(value));
    const uint64_t diff = value - core.previous;
    const uint64_t last = __atomic_load_n(&core.last, __ATOMIC_RELAXED);
    const bool valid = tid && tid == __atomic_load_n(&core.lastThread, __ATOMIC_RELAXED) &&
                       now > last && now - last < gSampleInterval && diff < 4000000000ull;
    __atomic_store_n(&core.lastThread, next, __ATOMIC_RELAXED);
    core.previous = value;
    __atomic_store_n(&core.last, now, __ATOMIC_RELEASE);
    if (!valid || !diff) return;
    __atomic_fetch_add(&core.elapsed, diff, __ATOMIC_RELAXED);
    ElishThreadCount *slots = __atomic_load_n(&gPerfThreads, __ATOMIC_ACQUIRE);
    if (!slots) return;
    for (unsigned i = 0; i < 8; ++i) {
        auto &entry = slots[(counterIndex(tid) + i) & (kPerfEntries - 1)];
        const uint64_t key = __atomic_load_n(&entry.tid, __ATOMIC_ACQUIRE);
        if (!key) return;
        if (key != tid) continue;
        __atomic_fetch_add(&entry.cycles, diff, __ATOMIC_RELAXED);
        return;
    }
}

static inline void countSwitch(uint32_t cpu, uint64_t now, const perfcontrol_thread_data *off,
                               const perfcontrol_thread_data *on) {
    if (cpu >= 8 || !now || now >= __atomic_load_n(&gSampleThrough, __ATOMIC_ACQUIRE)) return;
    const uint64_t tid = off && off->perfctl_class != PERFCONTROL_CLASS_IDLE ? off->thread_id : 0;
    const uint64_t next = on && on->perfctl_class != PERFCONTROL_CLASS_IDLE ? on->thread_id : 0;
    accountCycles(gCpuCounts[cpu], now, tid, next);
}

static void sampleActiveThread(void *context) {
    auto &core = *static_cast<ElishCpuCount *>(context);
    const uint64_t tid = __atomic_load_n(&core.lastThread, __ATOMIC_RELAXED);
    if (tid && tid == thread_tid(current_thread())) accountCycles(core, mach_absolute_time(), tid, tid);
}

extern "C" void elish_performance_cpu(ElishPerformanceSnapshot *out) {
    if (gSampleInterval) {
        const uint64_t now = mach_absolute_time();
        __atomic_store_n(&gSampleThrough, now + 3 * gSampleInterval, __ATOMIC_RELEASE);
        unsigned pending = 0;
        for (unsigned cpu = 0; cpu < 8; ++cpu) {
            auto &core = gCpuCounts[cpu];
            const uint64_t last = __atomic_load_n(&core.last, __ATOMIC_ACQUIRE);
            if (!__atomic_load_n(&core.lastThread, __ATOMIC_RELAXED) || now <= last || now - last < gOneMs)
                continue;
            if (unsigned(cpu_number()) == cpu) continue;
            if (cpu_immediate_xcall(int(cpu), sampleActiveThread, &core) == KERN_SUCCESS) pending |= 1u << cpu;
        }
        // 回调只引用常驻的每核计数。线程已切换时，切换回调本身也会推进时间戳。
        while (pending && mach_absolute_time() - now < gOneMs / 4) {
            const unsigned cpu = unsigned(__builtin_ctz(pending));
            if (__atomic_load_n(&gCpuCounts[cpu].last, __ATOMIC_ACQUIRE) >= now) pending &= ~(1u << cpu);
        }
        for (unsigned cpu = 0; cpu < 8; ++cpu) {
            const auto &core = gCpuCounts[cpu];
            if (__atomic_load_n(&core.enabled, __ATOMIC_ACQUIRE) != 1) continue;
            out->cycles[cpu] = __atomic_load_n(&core.elapsed, __ATOMIC_ACQUIRE);
            if (out->cycles[cpu]) out->cpuValid |= 1u << cpu;
        }
    }
    for (unsigned d = 0; d < 3; ++d)
        out->cpuMHz[d] = __atomic_load_n(&gPerfFrequency[d], __ATOMIC_ACQUIRE);
    for (unsigned b = 0; b < 2; ++b)
        out->temperature[b] = __atomic_load_n(&gPerfTemperature[b], __ATOMIC_ACQUIRE);
    out->thermalValid = __atomic_load_n(&gPerfTemperatureValid, __ATOMIC_ACQUIRE);
}

extern "C" void elish_performance_threads(const ElishPerformanceRequest *q, ElishThreadSnapshot *out) {
    auto *slots = __atomic_load_n(&gPerfThreads, __ATOMIC_ACQUIRE);
    if (!slots) return;
    const uint64_t now = mach_absolute_time();
    for (unsigned j = 0; j < q->count; ++j) {
        const uint64_t tid = q->tid[j];
        if (!tid) continue;
        ElishThreadCount *freeSlot = nullptr;
        for (unsigned i = 0; i < 8; ++i) {
            auto &entry = slots[(counterIndex(tid) + i) & (kPerfEntries - 1)];
            const uint64_t key = __atomic_load_n(&entry.tid, __ATOMIC_ACQUIRE);
            if (key == tid) {
                entry.touched = now;
                out->cycles[j] = __atomic_load_n(&entry.cycles, __ATOMIC_ACQUIRE);
                out->mask |= uint64_t(1) << j;
                freeSlot = nullptr;
                break;
            }
            if (!freeSlot && (!key || now - entry.touched > 5 * gSampleInterval)) freeSlot = &entry;
            if (!key) break;
        }
        if (freeSlot) {
            freeSlot->touched = now;
            __atomic_store_n(&freeSlot->tid, tid, __ATOMIC_RELEASE);
            out->cycles[j] = __atomic_load_n(&freeSlot->cycles, __ATOMIC_ACQUIRE);
        }
    }
}
