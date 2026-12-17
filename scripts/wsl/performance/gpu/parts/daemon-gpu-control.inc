namespace gpu_control {
constexpr uint32_t kVersion = 1;
constexpr uint32_t kSelector = 0x7111;
constexpr uint32_t kMagic = 0x45475031u;
constexpr uint32_t kQuery = 1;
constexpr uint32_t kApply = 2;
constexpr uint32_t kRestore = 3;
constexpr uint32_t kSleepMinUs = 10;
constexpr uint32_t kSleepMaxUs = 1000;
constexpr uint32_t kSpinMinUs = 1;
constexpr uint32_t kSpinMaxUs = 100;

struct Request {
    uint32_t version, magic, action, reserved;
    uint32_t perfIndex, bandwidthIndex, waitSleepUs, waitSpinUs;
};

struct Response {
    uint32_t version, magic, status, capabilities;
    uint32_t perfIndex, bandwidthIndex, waitSleepUs, waitSpinUs;
    uint32_t defaultPerfIndex, defaultBandwidthIndex, defaultWaitSleepUs, defaultWaitSpinUs;
    uint32_t gpuCount, bandwidthCount, gpuMHz, defaultGpuMHz;
    uint32_t thermalValid, gxReady, gxStatus, hfiVoteStatus;
    uint32_t hfiVoteError, hfiAttempted, reserved1, reserved2;
    int32_t tempDeciC[2];
    uint64_t generation;
};

static_assert(sizeof(Request) == 32);
static_assert(sizeof(Response) == 112);

const char *statusName(uint32_t status)
{
    switch (status) {
    case 0: return "ok";
    case 1: return "bad_argument";
    case 2: return "not_ready";
    case 3: return "thermal_unavailable";
    case 4: return "hfi_firmware";
    case 5: return "hfi_timeout";
    case 6: return "hfi_transport";
    case 7: return "gx_off";
    case 8: return "no_resources";
    default: return "unknown";
    }
}

Result responseResult(const Response &response, const char *action)
{
    NSDictionary *capabilities = @{
        @"published": @((response.capabilities & 1u) != 0),
        @"gx_ready": @((response.capabilities & 2u) != 0),
        @"thermal": @((response.capabilities & 4u) != 0),
        @"hfi": @((response.capabilities & 8u) != 0),
        @"wait": @((response.capabilities & 16u) != 0),
    };
    NSArray *temps = response.thermalValid
        ? @[@(response.tempDeciC[0]), @(response.tempDeciC[1])]
        : @[NSNull.null, NSNull.null];
    NSDictionary *body = @{
        @"command": [NSString stringWithUTF8String:action],
        @"ok": @(response.status == 0),
        @"status": [NSString stringWithUTF8String:statusName(response.status)],
        @"status_code": @(response.status),
        @"capabilities": capabilities,
        @"capability_bits": @(response.capabilities),
        @"perf_index": @(response.perfIndex),
        @"bandwidth_index": @(response.bandwidthIndex),
        @"wait_sleep_us": @(response.waitSleepUs),
        @"wait_spin_us": @(response.waitSpinUs),
        @"defaults": @{
            @"perf_index": @(response.defaultPerfIndex),
            @"bandwidth_index": @(response.defaultBandwidthIndex),
            @"wait_sleep_us": @(response.defaultWaitSleepUs),
            @"wait_spin_us": @(response.defaultWaitSpinUs),
            @"gpu_mhz": @(response.defaultGpuMHz),
        },
        @"limits": @{
            @"gpu_count": @(response.gpuCount),
            @"perf_min": @1,
            @"perf_max": @(response.gpuCount > 1 ? response.gpuCount - 1 : 0),
            @"bandwidth_count": @(response.bandwidthCount),
            @"wait_sleep_min_us": @(kSleepMinUs),
            @"wait_sleep_max_us": @(kSleepMaxUs),
            @"wait_spin_min_us": @(kSpinMinUs),
            @"wait_spin_max_us": @(kSpinMaxUs),
        },
        @"gpu_mhz": @(response.gpuMHz),
        @"thermal_valid": @(response.thermalValid != 0),
        @"temp_deci_c": temps,
        @"gx_ready": @(response.gxReady != 0),
        @"gx_status": @(response.gxStatus),
        @"hfi_vote_status": @(response.hfiVoteStatus),
        @"hfi_vote_error": @(response.hfiVoteError),
        @"hfi_attempted": @(response.hfiAttempted != 0),
        @"generation": @(response.generation),
    };
    NSError *error = nil;
    NSData *json = [NSJSONSerialization dataWithJSONObject:body options:NSJSONWritingSortedKeys error:&error];
    if (!json) return failure(EIO, "gpu-control response");
    return {0, std::string(static_cast<const char *>(json.bytes), json.length)};
}

Result execute(NSArray<NSString *> *args)
{
    const NSUInteger count = args.count;
    const std::string action = count > 1 ? utf8(args[1]) : "";
    Request request{};
    request.version = kVersion;
    request.magic = kMagic;
    if (action == "state" && count == 2) {
        request.action = kQuery;
    } else if (action == "restore" && count == 2) {
        request.action = kRestore;
    } else if (action == "set" && count == 6) {
        request.action = kApply;
        if (!number(utf8(args[2]), request.perfIndex) ||
            !number(utf8(args[3]), request.bandwidthIndex) ||
            !number(utf8(args[4]), request.waitSleepUs) ||
            !number(utf8(args[5]), request.waitSpinUs))
            return failure(EINVAL, "gpu-control set arguments");
    } else {
        return failure(EINVAL, "gpu-control state|set <perf> <bandwidth> <sleep_us> <spin_us>|restore");
    }

    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOAcceleratorES"));
    if (!service) return failure(ENOENT, "IOAcceleratorES");
    io_connect_t connection = MACH_PORT_NULL;
    const kern_return_t opened = IOServiceOpen(service, mach_task_self(), 0x4147, &connection);
    IOObjectRelease(service);
    if (opened != KERN_SUCCESS) return {static_cast<int>(opened), "IOAcceleratorES open " + std::to_string(opened)};
    Response response{};
    size_t outputSize = sizeof(response);
    const kern_return_t called = IOConnectCallStructMethod(connection, kSelector, &request, sizeof(request),
                                                          &response, &outputSize);
    IOServiceClose(connection);
    if (called != KERN_SUCCESS)
        return {static_cast<int>(called), "gpu-control call " + std::to_string(called)};
    if (outputSize != sizeof(response) || response.version != kVersion || response.magic != kMagic)
        return failure(EIO, "gpu-control protocol");
    return responseResult(response, action.c_str());
}
}
