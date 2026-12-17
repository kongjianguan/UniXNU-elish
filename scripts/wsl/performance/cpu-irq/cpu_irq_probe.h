#ifndef ELISH_CPU_IRQ_PROBE_H
#define ELISH_CPU_IRQ_PROBE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

uint64_t ci_before_set(void);
void ci_after_set(unsigned cpu, uint64_t before, bool native);
void ci_ppi27(unsigned cpu);
void ci_dispatch(unsigned cpu, uint64_t dispatch_stamp, uint64_t runnable_stamp,
                 bool was_idle, uint64_t latency, bool interactive);
void ci_idle_return(unsigned cpu);
bool ci_arm(void);
bool ci_finish(void);

#ifdef ELISH_CPU_IRQ_IMPLEMENTATION

extern void elish_ramoops_log(const char *text);

enum { CI_OFF, CI_ARMING, CI_ON, CI_DRAIN, CI_DONE };
enum { CI_CPUS = 8, CI_HZ = 19200000, CI_LEAD = 60, CI_SECONDS = 310 };

struct ci_core {
    unsigned writers;
    uint64_t dispatches, from_idle, idle_returns, last_dispatch, backwards;
    uint64_t deadline, programs, cancelled, overwritten, uncertain, alternate;
    uint64_t entries, unmatched, invalid, matched, tail, peak_ticks;
    uint32_t wait[5002], delay[2002];
} __attribute__((aligned(128)));

static struct ci_core ci_cores[CI_CPUS];
static unsigned ci_state, ci_invalid_cpu;
static uint64_t ci_begin, ci_end, ci_mach_begin, ci_mach_end;

static inline bool
ci_active(void)
{
    return __atomic_load_n(&ci_state, __ATOMIC_ACQUIRE) == CI_ON;
}

static inline uint64_t
ci_counter(void)
{
    uint64_t stamp;
    __asm__ volatile("isb\n\tmrs %0, cntvct_el0" : "=r"(stamp) :: "memory");
    return stamp;
}

/* 每核独立计数，热路径不共享计数器；调用方在退出前完成 writers 配对。 */
static inline struct ci_core *
ci_enter(unsigned cpu)
{
    if (!ci_active()) {
        return NULL;
    }
    if (cpu >= CI_CPUS) {
        __atomic_fetch_add(&ci_invalid_cpu, 1, __ATOMIC_RELAXED);
        return NULL;
    }
    struct ci_core *core = &ci_cores[cpu];
    __atomic_fetch_add(&core->writers, 1, __ATOMIC_SEQ_CST);
    if (!ci_active()) {
        __atomic_fetch_sub(&core->writers, 1, __ATOMIC_SEQ_CST);
        return NULL;
    }
    return core;
}

static inline void
ci_leave(struct ci_core *core)
{
    __atomic_fetch_sub(&core->writers, 1, __ATOMIC_SEQ_CST);
}

/* 19.2 MHz 下 19.2 个计数为 1 微秒，桶上取整，最后一桶聚合超限样本。 */
static inline unsigned
ci_bucket(uint64_t ticks, unsigned limit)
{
    if (ticks > (uint64_t)limit * 96 / 5) {
        return limit + 1;
    }
    return (unsigned)((ticks * 5 + 95) / 96);
}

void
ci_dispatch(unsigned cpu, uint64_t stamp, uint64_t runnable,
            bool was_idle, uint64_t latency, bool interactive)
{
    if (!ci_active() || stamp < ci_mach_begin || stamp >= ci_mach_end) {
        return;
    }
    struct ci_core *core = ci_enter(cpu);
    if (core == NULL) {
        return;
    }
    core->dispatches++;
    core->from_idle += was_idle;
    core->backwards += stamp < core->last_dispatch;
    core->last_dispatch = stamp;
    if (runnable >= ci_mach_begin && runnable < ci_mach_end && interactive) {
        core->wait[ci_bucket(latency, 5000)]++;
    }
    ci_leave(core);
}

void
ci_idle_return(unsigned cpu)
{
    struct ci_core *core = ci_enter(cpu);
    if (core != NULL) {
        uint64_t now = ci_counter();
        core->idle_returns += now >= ci_begin && now < ci_end;
        ci_leave(core);
    }
}

/* ml_set_decrementer 与 PPI 27 在同核屏蔽中断期间串行访问记录。 */
uint64_t
ci_before_set(void)
{
    return ci_active() ? ci_counter() : 0;
}

void
ci_after_set(unsigned cpu, uint64_t before, bool native)
{
    struct ci_core *core = ci_enter(cpu);
    if (core == NULL) {
        return;
    }
    uint64_t after = ci_counter();
    if (core->deadline) {
        if (after < core->deadline) {
            core->cancelled++;
        } else if (before >= core->deadline) {
            core->overwritten++;
        } else {
            core->uncertain++;
        }
        core->deadline = 0;
    }
    if (!native) {
        core->alternate++;
    } else if (before < ci_end) {
        uint64_t deadline = __builtin_arm_rsr64("CNTV_CVAL_EL0");
        if (deadline >= ci_begin && deadline < ci_end) {
            core->deadline = deadline;
            core->programs++;
        }
    }
    ci_leave(core);
}

void
ci_ppi27(unsigned cpu)
{
    if (!ci_active()) {
        return;
    }
    uint64_t now = ci_counter();
    uint64_t deadline = __builtin_arm_rsr64("CNTV_CVAL_EL0");
    uint64_t ctl = __builtin_arm_rsr64("CNTV_CTL_EL0");
    struct ci_core *core = ci_enter(cpu);
    if (core == NULL) {
        return;
    }
    if (core->deadline || (now >= ci_begin && now < ci_end)) {
        core->entries++;
        if (!core->deadline || core->deadline != deadline) {
            core->unmatched++;
        } else if (now < deadline || (ctl & 7) != 5) {
            core->invalid++;
        } else {
            uint64_t late = now - deadline;
            core->delay[ci_bucket(late, 2000)]++;
            core->matched++;
            core->tail += now >= ci_end;
            if (late > core->peak_ticks) {
                core->peak_ticks = late;
            }
            core->deadline = 0;
        }
    }
    ci_leave(core);
}

bool
ci_arm(void)
{
    uint64_t ns;
    unsigned state = CI_OFF;
    absolutetime_to_nanoseconds(CI_HZ, &ns);
    if (__builtin_arm_rsr64("CNTFRQ_EL0") != CI_HZ || ns != 1000000000ULL ||
        !__atomic_compare_exchange_n(&ci_state, &state, CI_ARMING, false,
            __ATOMIC_ACQ_REL, __ATOMIC_RELAXED)) {
        return false;
    }
    uint64_t before = ci_counter();
    uint64_t mach = mach_absolute_time();
    uint64_t after = ci_counter();
    ci_begin = before + (after - before) / 2 + (uint64_t)CI_LEAD * CI_HZ;
    ci_end = ci_begin + (uint64_t)CI_SECONDS * CI_HZ;
    ci_mach_begin = mach + (uint64_t)CI_LEAD * CI_HZ;
    ci_mach_end = ci_mach_begin + (uint64_t)CI_SECONDS * CI_HZ;
    __atomic_store_n(&ci_state, CI_ON, __ATOMIC_SEQ_CST);
    char line[192];
    snprintf(line, sizeof(line), "[ci-start] hz=%u begin=%llu end=%llu mach=%llu bracket=%llu",
        (unsigned)CI_HZ, ci_begin, ci_end, ci_mach_begin, after - before);
    elish_ramoops_log(line);
    return true;
}

static void
ci_distribution(bool irq)
{
    unsigned limit = irq ? 2000 : 5000;
    uint64_t n = 0, over = 0, cumulative = 0, below = 0;
    unsigned rank = 0;
    for (unsigned cpu = 0; cpu < CI_CPUS; cpu++) {
        const uint32_t *bins = irq ? ci_cores[cpu].delay : ci_cores[cpu].wait;
        for (unsigned i = 0; i <= limit + 1; i++) {
            n += bins[i];
        }
        over += bins[limit + 1];
    }
    if (n) {
        for (rank = 0; rank <= limit + 1; rank++) {
            below = cumulative;
            for (unsigned cpu = 0; cpu < CI_CPUS; cpu++) {
                cumulative += irq ? ci_cores[cpu].delay[rank] : ci_cores[cpu].wait[rank];
            }
            if (cumulative * 100 >= n * 99) {
                break;
            }
        }
    }
    char line[192];
    snprintf(line, sizeof(line), "[ci-p99] source=%s n=%llu bucket=%u below=%llu through=%llu over=%llu",
        irq ? "ppi27" : "interactive", n, rank, below, cumulative, over);
    elish_ramoops_log(line);
}

bool
ci_finish(void)
{
    unsigned state = __atomic_load_n(&ci_state, __ATOMIC_ACQUIRE);
    if (state == CI_ON && ci_counter() >= ci_end + CI_HZ) {
        __atomic_store_n(&ci_state, CI_DRAIN, __ATOMIC_SEQ_CST);
        state = CI_DRAIN;
    }
    if (state != CI_DRAIN) {
        return false;
    }
    for (unsigned cpu = 0; cpu < CI_CPUS; cpu++) {
        if (__atomic_load_n(&ci_cores[cpu].writers, __ATOMIC_SEQ_CST)) {
            return false;
        }
    }
    uint64_t before = ci_counter();
    uint64_t mach = mach_absolute_time();
    uint64_t after = ci_counter();
    char line[224];
    for (unsigned cpu = 0; cpu < CI_CPUS; cpu++) {
        const struct ci_core *c = &ci_cores[cpu];
        snprintf(line, sizeof(line), "[ci-cpu] cpu=%u dispatch=%llu from_idle=%llu returned=%llu backwards=%llu",
            cpu, c->dispatches, c->from_idle, c->idle_returns, c->backwards);
        elish_ramoops_log(line);
        snprintf(line, sizeof(line), "[ci-set] cpu=%u programmed=%llu cancelled=%llu overdue=%llu uncertain=%llu alternate=%llu pending=%u",
            cpu, c->programs, c->cancelled, c->overwritten, c->uncertain, c->alternate, (unsigned)(c->deadline != 0));
        elish_ramoops_log(line);
        snprintf(line, sizeof(line), "[ci-irq] cpu=%u entered=%llu matched=%llu unmatched=%llu invalid=%llu tail=%llu peak_ticks=%llu",
            cpu, c->entries, c->matched, c->unmatched, c->invalid, c->tail, c->peak_ticks);
        elish_ramoops_log(line);
    }
    ci_distribution(false);
    ci_distribution(true);
    snprintf(line, sizeof(line), "[ci-end] begin=%llu end=%llu invalid_cpu=%u counter=%llu mach=%llu bracket=%llu",
        ci_begin, ci_end, __atomic_load_n(&ci_invalid_cpu, __ATOMIC_RELAXED),
        before + (after - before) / 2, mach, after - before);
    elish_ramoops_log(line);
    __atomic_store_n(&ci_state, CI_DONE, __ATOMIC_RELEASE);
    return true;
}

#endif

#ifdef __cplusplus
}
#endif

#endif
