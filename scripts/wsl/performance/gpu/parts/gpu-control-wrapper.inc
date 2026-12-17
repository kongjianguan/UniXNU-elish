extern "C" void elish_performance_gpu_control(const ElishGpuControlRequest *request,
                                              ElishGpuControlResponse *response) {
    if (response) {
        bzero(response, sizeof(*response));
        response->version = ElishGpuControlVersion;
        response->magic = ElishGpuControlMagic;
    }
    if (!request || !response) return;
    gpuControl(request, response);
}
