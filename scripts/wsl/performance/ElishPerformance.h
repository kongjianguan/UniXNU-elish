#pragma once
#include <stdint.h>

enum : uint32_t {
    ElishPerformanceVersion = 1,
    ElishPerformanceMethod = 0x7110,
    ElishFrameNote = 0x45504631,
    ElishReadPerformance = 1,
    ElishReadThreads = 2,
    ElishFrameSlots = 64,
    ElishThreadSlots = 64,
};

struct ElishPerformanceRequest {
    uint32_t version, kind, pid, count;
    uint64_t tid[ElishThreadSlots];
};

struct ElishApplicationFrame {
    uint64_t timeUs;
    uint32_t queueUs, gpuUs, draws, flags;
};

struct ElishPerformanceSnapshot {
    uint32_t version, hz, pid, cpuValid;
    uint64_t timestampUs, screenSequence, appSequence;
    uint64_t busyTicks, submitCount, submitPhases[6];
    uint64_t cycles[8];
    uint32_t cpuMHz[3], gpuMHz;
    int32_t temperature[2];
    uint32_t gpuValid, thermalValid;
    uint64_t screenUs[ElishFrameSlots];
    ElishApplicationFrame frames[ElishFrameSlots];
};

struct ElishThreadSnapshot {
    uint64_t cycles[ElishThreadSlots];
    uint64_t mask;
};

static_assert(sizeof(ElishPerformanceSnapshot) < 4096);
static_assert(sizeof(ElishThreadSnapshot) < 4096);
