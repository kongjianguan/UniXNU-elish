static uint64_t elishScreenHistory[ElishFrameSlots], elishScreenSequence;

extern "C" void elish_performance_display(ElishPerformanceSnapshot *out) {
    IOLock *lock = __atomic_load_n(&legacyMetricsLock, __ATOMIC_ACQUIRE);
    if (!lock) return;
    IOLockLock(lock);
    out->hz = legacyRefreshHz();
    out->screenSequence = elishScreenSequence;
    memcpy(out->screenUs, elishScreenHistory, sizeof(elishScreenHistory));
    IOLockUnlock(lock);
}
