#pragma once
#include <stdint.h>

enum : uint32_t {
    ElishPerformanceVersion = 3,
    ElishPerformanceMethod = 0x7110,
    ElishFrameNote = 0x45504631,
    ElishReadPerformance = 1,
    ElishReadThreads = 2,
    ElishFrameSlots = 64,
    ElishThreadSlots = 64,
    ElishTouchSlots = 80,
};

struct ElishPerformanceRequest {
    uint32_t version, kind, pid, count;
    uint64_t tid[ElishThreadSlots];
};

struct ElishApplicationFrame {
    uint64_t timeUs;
    uint32_t queueUs, gpuUs, draws, flags;
};

enum ElishTouchSource : uint8_t {
    ElishTouchController, ElishTouchIrq, ElishTouchInjected, ElishTouchRelease
};

struct ElishTouchChange {
    uint64_t deliveredUs;
    uint16_t active, began, edge;
    ElishTouchSource source;
    uint8_t singlePath;
};
static_assert(sizeof(ElishTouchChange) == 16);

struct ElishTouchStats {
    uint64_t sequence, irqGaps, readErrors, overflows, hidErrors;
    uint32_t irq, forcedReleases, resets, pollingReason, reports;
    uint32_t idleReadErrors, signalReadErrors, retries, recoveredReads;
    uint32_t badReports, outOfRange, limitClamps, reenters, continuousReenters;
    uint32_t coalescedMoves, injectedReports;
    uint16_t active;
    uint32_t latencyUs[ElishTouchSlots];
    ElishTouchChange changes[ElishTouchSlots];
};

struct ElishAudioStats {
    uint64_t sampledUs, written, taken, writeUs, timeline;
    uint32_t rate, periodFrames, leadFrames, ioFrames, state;
    uint32_t sent, returned, errors, late, resyncs, holes;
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
    ElishTouchStats touch;
    ElishAudioStats audio;
};

struct ElishThreadSnapshot {
    uint64_t cycles[ElishThreadSlots];
    uint64_t mask;
};

static_assert(sizeof(ElishPerformanceSnapshot) < 4096);
static_assert(sizeof(ElishThreadSnapshot) < 4096);
