#pragma once

#include <mach/arm/thread_status.h>

namespace RenderWait {

struct Symbol {
    uint32_t type, index;
    uint32_t id, offset;
    char image[24], name[32];
};
static_assert(sizeof(Symbol) == sizeof(TraceRec));

static uint32_t symbol(uintptr_t address) {
    static std::unordered_map<uintptr_t, uint32_t> sites;
    address &= 0x0000ffffffffffffull;
    if (!address) return 0;
    auto found = sites.find(address);
    if (found != sites.end()) return found->second;
    if (sites.size() >= 2048) return 0;
    Dl_info info{};
    if (!dladdr(reinterpret_cast<void *>(address), &info) || !info.dli_fbase || !info.dli_fname)
        return 0;
    const char *slash = strrchr(info.dli_fname, '/');
    Symbol entry{};
    entry.type = 33;
    entry.id = static_cast<uint32_t>(sites.size()) + 1;
    entry.offset = static_cast<uint32_t>(address - reinterpret_cast<uintptr_t>(info.dli_fbase));
    strlcpy(entry.image, slash ? slash + 1 : info.dli_fname, sizeof(entry.image));
    if (info.dli_sname) strlcpy(entry.name, info.dli_sname, sizeof(entry.name));
    TraceRec record{};
    memcpy(&record, &entry, sizeof(record));
    tracePush(record);
    sites.emplace(address, entry.id);
    return entry.id;
}

static void sample(thread_t thread, uint32_t tid, uint64_t committed) {
    TraceRec record{};
    record.type = 32;
    record.t0 = nowUs();
    record.t1 = committed;
    record.tid = tid;
    thread_basic_info_data_t info{};
    mach_msg_type_number_t count = THREAD_BASIC_INFO_COUNT;
    auto status = thread_info(thread, THREAD_BASIC_INFO, reinterpret_cast<thread_info_t>(&info), &count);
    if (status != KERN_SUCCESS) return;
    record.a = info.run_state;
    record.b = info.flags;
    if (info.run_state == TH_STATE_WAITING) {
        arm_thread_state64_t state{};
        count = ARM_THREAD_STATE64_COUNT;
        status = thread_get_state(thread, ARM_THREAD_STATE64, reinterpret_cast<thread_state_t>(&state), &count);
        record.c = status;
        if (status == KERN_SUCCESS) {
            uintptr_t frames[7] = {arm_thread_state64_get_pc(state), arm_thread_state64_get_lr(state)};
            uintptr_t fp = arm_thread_state64_get_fp(state);
            const uintptr_t sp = arm_thread_state64_get_sp(state);
            uint32_t length = 2;
            while (length < 7 && fp >= sp && fp - sp < (1u << 20) && !(fp & 15)) {
                uintptr_t frame[2]{};
                vm_size_t bytes = 0;
                if (vm_read_overwrite(mach_task_self(), fp, sizeof(frame), reinterpret_cast<vm_address_t>(frame),
                                      &bytes) != KERN_SUCCESS || bytes != sizeof(frame)) break;
                frames[length++] = frame[1];
                if (frame[0] <= fp) break;
                fp = frame[0];
            }
            uint32_t ids[7]{};
            for (uint32_t i = 0; i < length; ++i) ids[i] = symbol(frames[i]);
            record.t2 = ids[0] | (uint64_t(ids[1]) << 32);
            record.t3 = ids[2] | (uint64_t(ids[3]) << 32);
            record.cpu0 = ids[4];
            record.cpu1 = ids[5];
            record.tid2 = ids[6];
        }
    }
    record.d = static_cast<uint32_t>(nowUs() - record.t0);
    tracePush(record);
}

static std::atomic<uint64_t> lastCommit{0};

static void observe(uint64_t committed, uint32_t tid) {
    static dispatch_queue_t queue = dispatch_queue_create("elish.display.wait", DISPATCH_QUEUE_SERIAL);
    lastCommit.store(committed, std::memory_order_release);
    const thread_t thread = mach_thread_self();
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_MSEC), queue, ^{
        while (lastCommit.load(std::memory_order_acquire) == committed && nowUs() - committed < 75000) {
            sample(thread, tid, committed);
            usleep(3000);
        }
        mach_port_deallocate(mach_task_self(), thread);
    });
}

}
