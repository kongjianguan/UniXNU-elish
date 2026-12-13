extern "C" void elish_performance_gpu(ElishPerformanceSnapshot *out) {
    const unsigned perf = native_elish_gpu_perf_level;
    if (!perf || perf >= gStartup.gpu_count || !gSubmit) return;
    uint32_t lo = 0, hi = 0, next = 0;
    if (gmuRead(nullptr, A650GmuCore, 0x5045 * 4, &hi) ||
        gmuRead(nullptr, A650GmuCore, 0x5044 * 4, &lo) ||
        gmuRead(nullptr, A650GmuCore, 0x5045 * 4, &next)) return;
    if (next != hi && gmuRead(nullptr, A650GmuCore, 0x5044 * 4, &lo)) return;
    out->busyTicks = (uint64_t(next) << 32) | lo;
    out->gpuMHz = uint32_t(gStartup.gpu[perf].hz / 1000000);
    out->gpuValid = 1;
    if (&native_adreno_submit_phase) {
        out->submitCount = native_adreno_submit_phase[6];
        for (unsigned i = 0; i < 6; ++i)
            absolutetime_to_nanoseconds(native_adreno_submit_phase[i], &out->submitPhases[i]);
    }
}
