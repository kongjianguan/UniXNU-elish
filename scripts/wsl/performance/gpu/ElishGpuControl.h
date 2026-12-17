#pragma once
#include <stdint.h>

enum : uint32_t {
    ElishGpuControlVersion = 1,
    ElishGpuControlMethod = 0x7111,
    ElishGpuControlMagic = 0x45475031u,
    ElishGpuControlQuery = 1,
    ElishGpuControlApply = 2,
    ElishGpuControlRestore = 3,
    ElishGpuWaitSleepMinUs = 10,
    ElishGpuWaitSleepMaxUs = 1000,
    ElishGpuWaitSpinMinUs = 1,
    ElishGpuWaitSpinMaxUs = 100,
};

enum : uint32_t {
    ElishGpuControlOk = 0,
    ElishGpuControlBadArgument = 1,
    ElishGpuControlNotReady = 2,
    ElishGpuControlThermalUnavailable = 3,
    ElishGpuControlHfiFirmware = 4,
    ElishGpuControlHfiTimeout = 5,
    ElishGpuControlHfiTransport = 6,
    ElishGpuControlGxOff = 7,
    ElishGpuControlNoResources = 8,
};

enum : uint32_t {
    ElishGpuCapPublished = 1u << 0,
    ElishGpuCapGxReady = 1u << 1,
    ElishGpuCapThermal = 1u << 2,
    ElishGpuCapHfi = 1u << 3,
    ElishGpuCapWait = 1u << 4,
};

struct ElishGpuControlRequest {
    uint32_t version, magic, action, reserved;
    uint32_t perfIndex, bandwidthIndex, waitSleepUs, waitSpinUs;
};

struct ElishGpuControlResponse {
    uint32_t version, magic, status, capabilities;
    uint32_t perfIndex, bandwidthIndex, waitSleepUs, waitSpinUs;
    uint32_t defaultPerfIndex, defaultBandwidthIndex, defaultWaitSleepUs, defaultWaitSpinUs;
    uint32_t gpuCount, bandwidthCount, gpuMHz, defaultGpuMHz;
    uint32_t thermalValid, gxReady, gxStatus, hfiVoteStatus;
    uint32_t hfiVoteError, hfiAttempted, reserved1, reserved2;
    int32_t tempDeciC[2];
    uint64_t generation;
};

static_assert(sizeof(ElishGpuControlRequest) == 32);
static_assert(sizeof(ElishGpuControlResponse) == 112);
