constexpr uint32_t kGpuGxStatusDword = 0x50d0;
constexpr uint32_t kGpuGxOffBits = 0xc0;
constexpr uint32_t kGpuControlMaxPerf = 7;

bool gpuControlThermal(int32_t *temp0, int32_t *temp1) {
    if (!&elish_performance_thermal) return false;
    int32_t first = 0, second = 0;
    if (elish_performance_thermal(&first, &second) != 1) return false;
    if (temp0) *temp0 = first;
    if (temp1) *temp1 = second;
    return true;
}

void gpuControlFill(ElishGpuControlResponse *out) {
    out->perfIndex = __atomic_load_n(&gGpuCurrentPerf, __ATOMIC_RELAXED);
    out->bandwidthIndex = __atomic_load_n(&gGpuCurrentBandwidth, __ATOMIC_RELAXED);
    out->waitSleepUs = __atomic_load_n(&gGpuWaitSleepUs, __ATOMIC_RELAXED);
    out->waitSpinUs = __atomic_load_n(&gGpuWaitSpinUs, __ATOMIC_RELAXED);
    out->defaultPerfIndex = gGpuDefaultPerf;
    out->defaultBandwidthIndex = gGpuDefaultBandwidth;
    out->defaultWaitSleepUs = kGpuWaitSleepDefaultUs;
    out->defaultWaitSpinUs = kGpuWaitSpinDefaultUs;
    out->gpuCount = gStartup.gpu_count;
    out->bandwidthCount = gStartup.bandwidth_count;
    if (out->perfIndex < gStartup.gpu_count)
        out->gpuMHz = uint32_t(gStartup.gpu[out->perfIndex].hz / 1000000);
    if (out->defaultPerfIndex < gStartup.gpu_count)
        out->defaultGpuMHz = uint32_t(gStartup.gpu[out->defaultPerfIndex].hz / 1000000);
    uint32_t caps = 0;
    const bool published = gSubmit && gColdOk && gStartup.gpu_count > 1;
    if (published) caps |= ElishGpuCapPublished;
    if (published && gDevice.startup.completed && !gDevice.poisoned && !gDevice.hfi.poisoned)
        caps |= ElishGpuCapHfi;
    uint32_t gx = 0;
    const bool gxReadable = !gmuRead(nullptr, A650GmuCore, kGpuGxStatusDword * 4, &gx);
    out->gxStatus = gx;
    if (gxReadable && !(gx & kGpuGxOffBits)) {
        out->gxReady = 1;
        caps |= ElishGpuCapGxReady;
    }
    int32_t temp0 = 0, temp1 = 0;
    if (gpuControlThermal(&temp0, &temp1)) {
        out->thermalValid = 1;
        out->tempDeciC[0] = temp0;
        out->tempDeciC[1] = temp1;
        caps |= ElishGpuCapThermal;
    }
    if (gGpuControlLock && published) caps |= ElishGpuCapWait;
    out->capabilities = caps;
    out->generation = __atomic_load_n(&gGpuControlGeneration, __ATOMIC_ACQUIRE);
}

uint32_t gpuControlVoteStatus(A650GmuStatus status, uint32_t hfiStatus) {
    if (hfiStatus == AdrenoHfiFirmwareError) return ElishGpuControlHfiFirmware;
    if (hfiStatus == AdrenoHfiTimeout) return ElishGpuControlHfiTimeout;
    if (hfiStatus != AdrenoHfiSuccess) return ElishGpuControlHfiTransport;
    if (status == A650GmuArgument) return ElishGpuControlBadArgument;
    if (status == A650GmuTimeout) return ElishGpuControlHfiTimeout;
    if (status == A650GmuStateMismatch) return ElishGpuControlGxOff;
    if (status == A650GmuPoisoned) return ElishGpuControlNotReady;
    if (status == A650GmuIoError) return ElishGpuControlNotReady;
    if (status == A650GmuSuccess) return ElishGpuControlOk;
    return ElishGpuControlHfiTransport;
}

void gpuControl(const ElishGpuControlRequest *request, ElishGpuControlResponse *response) {
    if (request->version != ElishGpuControlVersion || request->magic != ElishGpuControlMagic ||
        request->reserved != 0) {
        response->status = ElishGpuControlBadArgument;
        return;
    }
    IOLock *lock = gGpuControlLock;
    if (!lock) {
        response->status = ElishGpuControlNoResources;
        return;
    }
    IOLockLock(lock);
    uint32_t status = ElishGpuControlOk;
    uint32_t hfiStatus = 0, hfiError = 0, hfiAttempted = 0;
    const uint32_t action = request->action;
    if (action == ElishGpuControlQuery) {
        if (request->perfIndex || request->bandwidthIndex || request->waitSleepUs || request->waitSpinUs)
            status = ElishGpuControlBadArgument;
    } else if (action == ElishGpuControlApply || action == ElishGpuControlRestore) {
        const bool apply = action == ElishGpuControlApply;
        if (!apply && (request->perfIndex || request->bandwidthIndex || request->waitSleepUs || request->waitSpinUs)) {
            status = ElishGpuControlBadArgument;
        } else {
            const uint32_t perf = apply ? request->perfIndex : gGpuDefaultPerf;
            const uint32_t bandwidth = apply ? request->bandwidthIndex : gGpuDefaultBandwidth;
            const uint32_t waitSleep = apply ? request->waitSleepUs : kGpuWaitSleepDefaultUs;
            const uint32_t waitSpin = apply ? request->waitSpinUs : kGpuWaitSpinDefaultUs;
            if (apply && (perf < 1 || perf > kGpuControlMaxPerf || perf >= gStartup.gpu_count ||
                          bandwidth >= gStartup.bandwidth_count || bandwidth > (A650GmuDdrVote ? 1u : 0u) ||
                          waitSleep < ElishGpuWaitSleepMinUs || waitSleep > ElishGpuWaitSleepMaxUs ||
                          waitSpin < ElishGpuWaitSpinMinUs || waitSpin > ElishGpuWaitSpinMaxUs)) {
                status = ElishGpuControlBadArgument;
            } else if (!gSubmit || !gColdOk || gStartup.gpu_count < 2) {
                status = ElishGpuControlNotReady;
            }
            uint32_t gx = 0;
            const bool gxReadable = !gmuRead(nullptr, A650GmuCore, kGpuGxStatusDword * 4, &gx);
            if (status == ElishGpuControlOk && !gxReadable) status = ElishGpuControlNotReady;
            if (status == ElishGpuControlOk && (gx & kGpuGxOffBits)) status = ElishGpuControlGxOff;
            int32_t temp0 = 0, temp1 = 0;
            if (status == ElishGpuControlOk && apply && !gpuControlThermal(&temp0, &temp1))
                status = ElishGpuControlThermalUnavailable;
            if (status == ElishGpuControlOk) {
                const bool needVote = perf != gGpuCurrentPerf || bandwidth != gGpuCurrentBandwidth;
                if (needVote) {
                    if (!gDevice.startup.completed || gDevice.poisoned || gDevice.hfi.poisoned) {
                        status = ElishGpuControlNotReady;
                    } else {
                        A650GmuGxResult result{};
                        hfiAttempted = 1;
                        const A650GmuStatus vote = A650GmuSetFrequency(&gDevice, perf, bandwidth, &result);
                        hfiStatus = result.vote_status;
                        hfiError = result.vote_error;
                        if (vote != A650GmuSuccess) {
                            status = gpuControlVoteStatus(vote, result.vote_status);
                        } else {
                            __atomic_store_n(&gGpuCurrentPerf, perf, __ATOMIC_RELAXED);
                            __atomic_store_n(&gGpuCurrentBandwidth, bandwidth, __ATOMIC_RELAXED);
                            __atomic_store_n(&native_elish_gpu_perf_level, perf, __ATOMIC_RELEASE);
                        }
                    }
                }
                if (!apply) {
                    __atomic_store_n(&gGpuWaitSleepUs, kGpuWaitSleepDefaultUs, __ATOMIC_RELEASE);
                    __atomic_store_n(&gGpuWaitSpinUs, kGpuWaitSpinDefaultUs, __ATOMIC_RELEASE);
                } else if (status == ElishGpuControlOk) {
                    __atomic_store_n(&gGpuWaitSleepUs, waitSleep, __ATOMIC_RELEASE);
                    __atomic_store_n(&gGpuWaitSpinUs, waitSpin, __ATOMIC_RELEASE);
                }
                if (status == ElishGpuControlOk)
                    __atomic_add_fetch(&gGpuControlGeneration, 1ull, __ATOMIC_RELEASE);
            }
        }
    } else {
        status = ElishGpuControlBadArgument;
    }
    gpuControlFill(response);
    response->status = status;
    response->hfiVoteStatus = hfiStatus;
    response->hfiVoteError = hfiError;
    response->hfiAttempted = hfiAttempted;
    IOLockUnlock(lock);
}
