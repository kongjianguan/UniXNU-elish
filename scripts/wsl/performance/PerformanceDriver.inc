extern "C" void elish_performance_cpu(ElishPerformanceSnapshot *);
extern "C" void elish_performance_gpu(ElishPerformanceSnapshot *);
extern "C" void elish_performance_display(ElishPerformanceSnapshot *);
extern "C" void elish_performance_touch(ElishTouchStats *);
extern "C" void elish_performance_irq(ElishTouchStats *);
extern "C" void elish_performance_controller(ElishTouchStats *);
extern "C" void elish_performance_audio(ElishAudioStats *);
extern "C" void elish_performance_threads(const ElishPerformanceRequest *, ElishThreadSnapshot *);

static IOLock *elishSampleLock;
static uint32_t elishSamplePid;
static uint32_t elishFrameTracePid, elishFrameTraceSequence;
static uint64_t elishSampleUntil, elishAppSequence;
static ElishApplicationFrame elishAppHistory[ElishFrameSlots];

static uint64_t elishSampleTime() {
    uint64_t ns = 0;
    absolutetime_to_nanoseconds(mach_absolute_time(), &ns);
    return ns / 1000;
}

static IOReturn elishRecordFrame(const NativeAdrenoAbiNote &note) {
    if (note.count != 4) return kIOReturnBadArgument;
    const uint32_t pid = uint32_t(proc_selfpid());
    if (pid && pid == __atomic_load_n(&elishFrameTracePid, __ATOMIC_ACQUIRE)) {
        const uint64_t t = elishSampleTime();
        const uint32_t seq = __atomic_add_fetch(&elishFrameTraceSequence, 1, __ATOMIC_RELAXED);
        char line[160];
        snprintf(line, sizeof(line), "[elish-game-frame] pid=%u seq=%u us=%llu schedule=%u gpu=%u draws=%u flags=%u",
                 pid, seq, (unsigned long long)t, note.words[0], note.words[1], note.words[2], note.words[3]);
        elish_ramoops_log(line);
    }
    if (pid != __atomic_load_n(&elishSamplePid, __ATOMIC_ACQUIRE) || !pid)
        return kIOReturnSuccess;
    const uint64_t us = elishSampleTime();
    IOLockLock(elishSampleLock);
    if (pid == elishSamplePid && us <= elishSampleUntil) {
        auto &f = elishAppHistory[elishAppSequence % ElishFrameSlots];
        f = {us, note.words[0], note.words[1], note.words[2], note.words[3]};
        ++elishAppSequence;
    }
    IOLockUnlock(elishSampleLock);
    return kIOReturnSuccess;
}

static IOReturn elishReadPerformance(IOExternalMethodArguments *args) {
    if (!elishSampleLock) return kIOReturnNotReady;
    if (!args || !args->structureInput || !args->structureOutput ||
        args->structureInputSize != sizeof(ElishPerformanceRequest) ||
        args->structureInputDescriptor || args->structureOutputDescriptor ||
        args->scalarInputCount || args->scalarOutputCount)
        return kIOReturnBadArgument;
    if (IOUserClient::clientHasPrivilege(current_task(), kIOClientPrivilegeAdministrator) != kIOReturnSuccess)
        return kIOReturnNotPrivileged;
    const auto &q = *static_cast<const ElishPerformanceRequest *>(args->structureInput);
    if (q.version != ElishPerformanceVersion || q.count > ElishThreadSlots)
        return kIOReturnBadArgument;
    if (q.kind == ElishReadThreads && args->structureOutputSize == sizeof(ElishThreadSnapshot)) {
        auto *out = static_cast<ElishThreadSnapshot *>(args->structureOutput);
        bzero(out, sizeof(*out));
        IOLockLock(elishSampleLock);
        elish_performance_threads(&q, out);
        IOLockUnlock(elishSampleLock);
        return kIOReturnSuccess;
    }
    if (q.kind != ElishReadPerformance || args->structureOutputSize != sizeof(ElishPerformanceSnapshot))
        return kIOReturnBadArgument;
    auto *out = static_cast<ElishPerformanceSnapshot *>(args->structureOutput);
    bzero(out, sizeof(*out));
    out->version = ElishPerformanceVersion;
    out->pid = q.pid;
    elish_performance_cpu(out);
    elish_performance_gpu(out);
    elish_performance_display(out);
    elish_performance_touch(&out->touch);
    elish_performance_irq(&out->touch);
    elish_performance_controller(&out->touch);
    elish_performance_audio(&out->audio);
    IOLockLock(elishSampleLock);
    out->timestampUs = elishSampleTime();
    if (elishSamplePid != q.pid || out->timestampUs > elishSampleUntil) {
        elishAppSequence = 0;
        bzero(elishAppHistory, sizeof(elishAppHistory));
        __atomic_store_n(&elishSamplePid, q.pid, __ATOMIC_RELEASE);
    }
    elishSampleUntil = out->timestampUs + 3000000;
    out->appSequence = elishAppSequence;
    memcpy(out->frames, elishAppHistory, sizeof(elishAppHistory));
    IOLockUnlock(elishSampleLock);
    return kIOReturnSuccess;
}
