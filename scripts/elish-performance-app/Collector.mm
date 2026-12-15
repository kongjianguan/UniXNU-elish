#import "Monitor.h"
#import <TargetConditionals.h>
#import "../wsl/performance/ElishPerformance.h"
#import <IOKit/IOKitLib.h>
#import <mach/mach.h>
#import <mach/mach_time.h>
#import <errno.h>
#import <unistd.h>
#import <sys/resource.h>
#import <sys/sysctl.h>
#if TARGET_OS_IOS
#import <sys/socket.h>
#import <net/if.h>
#import <net/if_dl.h>
#import <net/if_types.h>
#import <ifaddrs.h>
#endif
#include <algorithm>
#include <cmath>
#include <vector>

extern "C" int proc_pidinfo(int,int,uint64_t,void *,int);
extern "C" int proc_name(int,void *,uint32_t);
extern "C" int proc_pid_rusage(int,int,rusage_info_t *);

namespace {
struct TaskInfo {
    uint64_t virt, resident, user, system, liveUser, liveSystem;
    int32_t policy, faults, pageins, cow, sent, received, machCalls, unixCalls, switches, threads, running, priority;
};
struct ThreadInfo {
    uint64_t user, system;
    int32_t usage, policy, state, flags, sleep, current, priority, maxPriority;
    char name[64];
};
static_assert(sizeof(TaskInfo)==96 && sizeof(ThreadInfo)==112);
constexpr int taskFlavor = 4, tidFlavor = 28, threadFlavor = 15;
constexpr unsigned limit = 512;
constexpr uint64_t maxCounterSpanUs = 500000;
struct PreviousThread {
    uint64_t tid, ns, cycles;
    bool info, pmu;
};
struct Tick {
    uint32_t busy, idle;
};
struct FrameStream {
    uint64_t sequence, time;
};
struct Account {
    uint64_t user, system, seen;
};

static bool readUsage(pid_t pid, rusage_info_v4 &usage) {
    int result;
    do {
        result = proc_pid_rusage(pid,RUSAGE_INFO_V4,reinterpret_cast<rusage_info_t *>(&usage));
    } while (result < 0 && errno == EINTR);
    return result == 0 && !usage.ri_proc_exit_abstime;
}

static void appendUsage(NSMutableDictionary *sample, const rusage_info_v4 &prior,
                        const rusage_info_v4 &current, uint64_t span) {
    if (current.ri_diskio_bytesread >= prior.ri_diskio_bytesread)
        sample[@"app_disk_read_bps"] = @(double(current.ri_diskio_bytesread-prior.ri_diskio_bytesread)*1e6/span);
    if (current.ri_diskio_byteswritten >= prior.ri_diskio_byteswritten)
        sample[@"app_disk_write_bps"] = @(double(current.ri_diskio_byteswritten-prior.ri_diskio_byteswritten)*1e6/span);

    // IPC 的分子、分母来自同一对进程快照，线程 PMU 的采样窗口另计。
    if (!prior.ri_instructions || !prior.ri_cycles || current.ri_instructions <= prior.ri_instructions ||
        current.ri_cycles <= prior.ri_cycles || current.ri_user_time < prior.ri_user_time ||
        current.ri_system_time < prior.ri_system_time ||
        (current.ri_user_time == prior.ri_user_time && current.ri_system_time == prior.ri_system_time)) return;
    const uint64_t instructions = current.ri_instructions-prior.ri_instructions;
    const uint64_t cycles = current.ri_cycles-prior.ri_cycles;
    const double ipc = double(instructions)/cycles;
#if TARGET_OS_IOS
    // SM8250 八核合计按每核 4 GHz、每周期 8 条指令留出余量，排除计数跳变。
    if (cycles > span*8*4000 || ipc > 8) return;
#endif
    sample[@"instructions"] = @(instructions);
    sample[@"app_rusage_cycles"] = @(cycles);
    sample[@"app_ipc"] = @(ipc);
}

static int processInfo(pid_t pid, int flavor, uint64_t tid, void *buffer, int size) {
    int result;
    do {
        errno = 0;
        result = proc_pidinfo(pid,flavor,tid,buffer,size);
    } while (result <= 0 && errno == EINTR);
    return result;
}

static NSString *text(const char *p, size_t size) {
    return [[NSString alloc] initWithBytes:p length:strnlen(p,size) encoding:NSUTF8StringEncoding];
}
static uint64_t usec(timeval t) {
    return uint64_t(t.tv_sec)*1000000 + t.tv_usec;
}
static NSDictionary *touchSample(const ElishTouchStats &touch, uint64_t previous, bool reset) {
    NSMutableDictionary *result = [@{@"sequence":@(touch.sequence), @"reports":@(touch.reports),
        @"active":@(touch.active), @"irq":@(touch.irq), @"irq_gaps":@(touch.irqGaps),
        @"read_errors":@(touch.readErrors), @"forced_releases":@(touch.forcedReleases),
        @"idle_read_errors":@(touch.idleReadErrors), @"signal_read_errors":@(touch.signalReadErrors),
        @"retries":@(touch.retries), @"recovered_reads":@(touch.recoveredReads),
        @"bad_reports":@(touch.badReports), @"out_of_range":@(touch.outOfRange),
        @"limit_clamps":@(touch.limitClamps), @"reenters":@(touch.reenters),
        @"continuous_reenters":@(touch.continuousReenters), @"coalesced_moves":@(touch.coalescedMoves),
        @"injected_reports":@(touch.injectedReports),
        @"firmware_resets":@(touch.resets), @"polling_reason":@(touch.pollingReason),
        @"overflows":@(touch.overflows), @"hid_errors":@(touch.hidErrors)} mutableCopy];
    if (reset || touch.sequence < previous) {
        result[@"discontinuity"] = @YES;
        return result;
    }
    if (touch.sequence - previous > ElishTouchSlots) {
        result[@"overrun"] = @(touch.sequence - previous - ElishTouchSlots);
        previous = touch.sequence - ElishTouchSlots;
    }
    NSMutableArray *changes = [NSMutableArray array];
    for (uint64_t index = previous; index < touch.sequence; ++index) {
        const unsigned slot = index % ElishTouchSlots;
        const auto &event = touch.changes[slot];
        NSString *source;
        switch (event.source) {
            case ElishTouchController: source = @"controller"; break;
            case ElishTouchIrq: source = @"irq"; break;
            case ElishTouchInjected: source = @"injected"; break;
            case ElishTouchRelease: source = @"release"; break;
        }
        NSMutableDictionary *entry = [@{@"t_us":@(event.deliveredUs), @"active":@(event.active),
                                         @"began":@(event.began), @"edge":@(event.edge), @"source":source} mutableCopy];
        if (event.singlePath) entry[@"single_path"] = @(event.singlePath);
        if (touch.latencyUs[slot] != UINT32_MAX) {
            if (event.source == ElishTouchIrq) entry[@"irq_to_hid_us"] = @(touch.latencyUs[slot]);
            if (event.source == ElishTouchInjected) entry[@"inject_to_hid_us"] = @(touch.latencyUs[slot]);
        }
        [changes addObject:entry];
    }
    result[@"changes"] = changes;
    return result;
}

static NSDictionary *audioSample(const ElishAudioStats &audio) {
    NSMutableDictionary *result = [@{@"t_us":@(audio.sampledUs), @"rate":@(audio.rate),
        @"state":@(audio.state), @"period_frames":@(audio.periodFrames), @"lead_frames":@(audio.leadFrames),
        @"io_frames":@(audio.ioFrames), @"timeline":@(audio.timeline), @"written":@(audio.written),
        @"taken":@(audio.taken), @"sent":@(audio.sent), @"returned":@(audio.returned),
        @"errors":@(audio.errors), @"late":@(audio.late), @"resyncs":@(audio.resyncs),
        @"holes":@(audio.holes)} mutableCopy];
    if (audio.writeUs) result[@"write_us"] = @(audio.writeUs);
    return result;
}

static void frames(NSMutableDictionary *s, const ElishPerformanceSnapshot &raw, bool app,
                   FrameStream &stream, bool reset, bool primary) {
    const uint64_t seq = app ? raw.appSequence : raw.screenSequence;
    NSString *prefix = app ? @"app" : @"screen";
    s[[prefix stringByAppendingString:@"_sequence"]] = @(seq);
    if (reset || seq < stream.sequence) {
        stream = {seq,seq ? (app ? raw.frames[(seq-1)%64].timeUs : raw.screenUs[(seq-1)%64]) : 0};
        if (primary) s[@"frame_break"] = @1;
        return;
    }
    uint64_t n = seq-stream.sequence;
    if (n > ElishFrameSlots) {
        s[[prefix stringByAppendingString:@"_overrun"]] = @(n-ElishFrameSlots);
        stream.time = 0;
        n = ElishFrameSlots;
        if (primary) s[@"frame_break"] = @1;
    }
    NSMutableArray *pairs = [NSMutableArray arrayWithCapacity:n];
    NSMutableArray *timings = [NSMutableArray array];
    uint64_t queue = 0, gpu = 0, draws = 0, total = 0, missed = 0;
    unsigned qn = 0, gn = 0, dn = 0, jank = 0;
    for (uint64_t i = seq-n; i < seq; ++i) {
        unsigned slot = i%ElishFrameSlots;
        const auto &f = raw.frames[slot];
        uint64_t now = app ? f.timeUs : raw.screenUs[slot];
        if (!now || now > raw.timestampUs || now <= stream.time) {
            stream.time = 0;
            if (primary) s[@"frame_break"] = @1;
            continue;
        }
        if (app) {
            NSMutableDictionary *item = [@{@"t_us":@(now),@"flags":@(f.flags)} mutableCopy];
            if (f.flags&1) { item[@"queue_us"] = @(f.queueUs); queue += f.queueUs; qn++; }
            if (f.flags&2) { item[@"gpu_us"] = @(f.gpuUs); gpu += f.gpuUs; gn++; }
            if (f.flags&4) { item[@"draws"] = @(f.draws); draws += f.draws; dn++; }
            [timings addObject:item];
        }
        if (stream.time) {
            const uint64_t dt = now-stream.time;
            [pairs addObject:@[@(now),@(dt)]];
            total += dt;
            double periods = dt*double(raw.hz)/1e6;
            if (periods > 1.5) { ++jank; missed += llround(periods)-1; }
        }
        stream.time = now;
    }
    stream.sequence = seq;
    s[[prefix stringByAppendingString:@"_frames"]] = pairs;
    if (app) {
        s[@"present"] = timings;
        if (qn) s[@"queue_us"] = @(double(queue)/qn);
        if (gn) s[@"gpu_us"] = @(double(gpu)/gn);
        if (dn) s[@"draws"] = @(draws);
    }
    if (!primary) return;
    s[@"frames"] = pairs;
    s[@"fps_source"] = prefix;
    if (total && !s[@"frame_break"]) {
        s[@"fps"] = @(pairs.count*1e6/total);
        if (raw.hz) { s[@"jank"] = @(jank); s[@"missed"] = @(missed); }
    }
}
}

#if TARGET_OS_IOS
extern "C" int proc_listallpids(void *,int);
extern "C" int proc_pidpath(int,void *,uint32_t);

namespace {
struct WifiCounters {
    uint16_t index;
    int32_t changedSeconds, changedMicros;
    uint32_t rxBytes, txBytes, rxPackets, txPackets;
};

static WifiCounters wifiCounters() {
    ifaddrs *list = nullptr;
    if (getifaddrs(&list) != 0) return {};
    WifiCounters result = {};
    for (const ifaddrs *item = list; item; item = item->ifa_next) {
        // T970WifiNet 将 QCA6390 注册成 en0，隧道流量已计入物理接口。
        if (!item->ifa_name || strcmp(item->ifa_name,"en0") || !item->ifa_addr ||
            item->ifa_addr->sa_family != AF_LINK || !item->ifa_data) continue;
        constexpr unsigned required = IFF_UP | IFF_RUNNING;
        if ((item->ifa_flags & required) != required || (item->ifa_flags & (IFF_LOOPBACK | IFF_POINTOPOINT))) continue;
        const auto *link = reinterpret_cast<const sockaddr_dl *>(item->ifa_addr);
        const auto *data = static_cast<const if_data *>(item->ifa_data);
        if (link->sdl_len < offsetof(sockaddr_dl,sdl_data) || !link->sdl_index || data->ifi_type != IFT_ETHER) continue;
        result = {link->sdl_index,data->ifi_lastchange.tv_sec,data->ifi_lastchange.tv_usec,
                  data->ifi_ibytes,data->ifi_obytes,data->ifi_ipackets,data->ifi_opackets};
        break;
    }
    freeifaddrs(list);
    return result;
}

static NSNumber *wifiRate(uint32_t before, uint32_t after, uint32_t packets, uint64_t span) {
    // Darwin if_data 只保留低 32 位。回绕时同时核对包数和字节增量。
    const uint32_t bytes = after-before;
    if (!bytes && packets) return nil;
    if (after < before && (bytes < uint64_t(packets)*14 || bytes > uint64_t(packets)*2048)) return nil;
    return @(double(bytes)*1e6/span);
}

static void appendWifi(NSMutableDictionary *sample, WifiCounters &previous, uint64_t span) {
    const WifiCounters current = wifiCounters();
    if (span && current.index && current.index == previous.index &&
        current.changedSeconds == previous.changedSeconds && current.changedMicros == previous.changedMicros) {
        sample[@"net_rx_bps"] = wifiRate(previous.rxBytes,current.rxBytes,current.rxPackets-previous.rxPackets,span);
        sample[@"net_tx_bps"] = wifiRate(previous.txBytes,current.txBytes,current.txPackets-previous.txPackets,span);
    }
    previous = current;
}

// 21H461 的 PROC_PIDTASKALLINFO 使用 Darwin proc_bsdinfo 和 proc_taskinfo 的连续布局。
struct ProcessInfo {
    uint32_t flags, status, exitStatus, pid, ppid, uid, gid, ruid, rgid, svuid, svgid, reserved;
    char command[16], name[32];
    uint32_t files, group, jobCount, terminal, terminalGroup;
    int32_t nice;
    uint64_t startSeconds, startMicros;
    TaskInfo task;
};
static_assert(offsetof(ProcessInfo,task)==136 && sizeof(ProcessInfo)==232);

static NSString *processKey(const ProcessInfo &info) {
    NSString *name = text(info.name,sizeof(info.name));
    if (!name.length) name = text(info.command,sizeof(info.command));
    return [NSString stringWithFormat:@"%u-%llu-%llu-%@",info.pid,info.startSeconds,info.startMicros,name ?: @""];
}
static NSDictionary *identity(const ProcessInfo &info, NSString *key) {
    char bytes[4096] = {};
    NSString *path = proc_pidpath(info.pid,bytes,sizeof(bytes)) > 0 ? text(bytes,sizeof(bytes)) : nil;
    NSString *command = path.lastPathComponent;
    if (!command.length) command = text(info.name,sizeof(info.name));
    if (!command.length) command = text(info.command,sizeof(info.command));
    NSMutableDictionary *meta = [@{@"id":key,@"pid":@(info.pid),@"name":command ?: @"未知进程"} mutableCopy];
    if (path.length) meta[@"path"] = path;
    NSString *directory = path.stringByDeletingLastPathComponent;
    if ([directory.pathExtension isEqual:@"app"]) {
        NSBundle *app = [NSBundle bundleWithPath:directory];
        if ([app.executablePath.lastPathComponent isEqual:command] && app.bundleIdentifier.length) {
            meta[@"bundle"] = app.bundleIdentifier;
            NSString *name = [app objectForInfoDictionaryKey:@"CFBundleDisplayName"] ?: [app objectForInfoDictionaryKey:@"CFBundleName"];
            if ([name isKindOfClass:NSString.class] && name.length) meta[@"name"] = name;
        }
    }
    return meta;
}
static BOOL readProcess(pid_t pid, ProcessInfo &info) {
    return pid > 0 && processInfo(pid,2,0,&info,sizeof(info)) == sizeof(info) && info.pid == uint32_t(pid);
}
}

@implementation EPProcessMonitor {
    NSDictionary *_previous;
    mach_timebase_info_data_t _clock;
}
- (instancetype)init {
    if ((self = [super init])) mach_timebase_info(&_clock);
    return self;
}
- (NSDictionary *)snapshot {
    int count = proc_listallpids(nullptr,0);
    if (count <= 0) return @{@"ok":@NO,@"error":@"无法读取系统进程列表"};
    std::vector<pid_t> pids(count+32);
    int received = proc_listallpids(pids.data(),int(pids.size()*sizeof(pid_t)));
    if (received <= 0 || size_t(received) >= pids.size()) return @{@"ok":@NO,@"error":@"进程列表发生变化，正在重新采样"};
    NSMutableDictionary *current = [NSMutableDictionary dictionaryWithCapacity:received];
    NSMutableArray *rows = [NSMutableArray arrayWithCapacity:received];
    for (int i = 0; i < received; ++i) {
        ProcessInfo info = {};
        if (!readProcess(pids[i],info)) continue;
        uint64_t now = EPUptime();
        NSString *key = processKey(info);
        NSDictionary *last = _previous[key];
        NSDictionary *meta = last[@"identity"] ?: identity(info,key);
        NSMutableDictionary *row = [meta mutableCopy];
        row[@"uid"] = @(info.uid);
        row[@"resident"] = @(info.task.resident);
        uint64_t ticks = info.task.user + info.task.system;
        uint64_t prior = [last[@"ticks"] unsignedLongLongValue];
        uint64_t start = [last[@"time"] unsignedLongLongValue];
        if (start && now > start && now-start <= 3000000 && ticks >= prior && _clock.denom) {
            double ns = double(ticks-prior)*_clock.numer/_clock.denom;
            row[@"pct"] = @(ns/((now-start)*10.));
            row[@"span_us"] = @(now-start);
        }
        current[key] = @{@"identity":meta,@"ticks":@(ticks),@"time":@(now)};
        [rows addObject:row];
    }
    _previous = current;
    if (!rows.count) return @{@"ok":@NO,@"error":@"无法读取进程统计"};
    return @{@"ok":@YES,@"rows":rows};
}
- (NSDictionary *)detail:(NSDictionary *)request {
    NSDictionary *ended = @{@"ok":@NO,@"error":@"进程已退出或无法读取"};
    if (![request[@"pid"] isKindOfClass:NSNumber.class] || ![request[@"id"] isKindOfClass:NSString.class]) return ended;
    pid_t pid = [request[@"pid"] intValue];
    ProcessInfo info = {};
    if (!readProcess(pid,info) || ![processKey(info) isEqual:request[@"id"]]) return ended;
    NSMutableDictionary *detail = [@{@"ok":@YES,@"ppid":@(info.ppid),@"status":@(info.status),@"gid":@(info.gid),
        @"start":@(info.startSeconds),@"priority":@(info.task.priority),@"running":@(info.task.running),
        @"threads":@(info.task.threads),@"faults":@(info.task.faults),@"pageins":@(info.task.pageins),
        @"switches":@(info.task.switches),@"files":@(info.files)} mutableCopy];
    rusage_info_v0 usage = {};
    if (proc_pid_rusage(pid,RUSAGE_INFO_V0,reinterpret_cast<rusage_info_t *>(&usage)) == 0)
        detail[@"footprint"] = @(usage.ri_phys_footprint);
    uint64_t ids[limit+1] = {};
    int size = processInfo(pid,tidFlavor,0,ids,sizeof(ids));
    if (size > 0 && size%8 == 0 && size <= int(sizeof(ids))) {
        NSMutableArray *threads = [NSMutableArray array];
        for (unsigned i=0;i<std::min(limit,unsigned(size/8));++i) {
            ThreadInfo thread = {};
            if (processInfo(pid,threadFlavor,ids[i],&thread,sizeof(thread)) != sizeof(thread)) continue;
            [threads addObject:@{@"tid":@(ids[i]),@"name":text(thread.name,sizeof(thread.name)) ?: @"",
               @"state":@(thread.state),@"priority":@(thread.current),@"time":@(thread.user+thread.system)}];
        }
        detail[@"items"] = [threads sortedArrayUsingDescriptors:@[[NSSortDescriptor sortDescriptorWithKey:@"time" ascending:NO]]];
    }
    if (!readProcess(pid,info) || ![processKey(info) isEqual:request[@"id"]]) return ended;
    return detail;
}
@end

@interface EPBatteryCache : NSObject
@property(atomic, copy) NSDictionary *snapshot;
@property(atomic, copy) NSString *status;
- (void)appendTo:(NSMutableDictionary *)sample at:(uint64_t)now;
@end

@implementation EPBatteryCache {
    dispatch_source_t _timer;
    io_service_t _service;
}
- (void)refresh {
    if (!_service) {
        CFMutableDictionaryRef match = IOServiceMatching("ElishBattery");
        if (match) _service = IOServiceGetMatchingService(MACH_PORT_NULL, match);
        if (!_service) {
            self.status = @"no_service";
            return;
        }
    }
    CFMutableDictionaryRef properties = nullptr;
    kern_return_t kr = IORegistryEntryCreateCFProperties(_service, &properties, kCFAllocatorDefault, 0);
    NSDictionary *p = CFBridgingRelease(properties);
    if (kr != KERN_SUCCESS || !p) {
        IOObjectRelease(_service);
        _service = IO_OBJECT_NULL;
        self.snapshot = nil;
        self.status = [NSString stringWithFormat:@"registry_0x%x", unsigned(kr)];
        return;
    }
    for (NSString *key in @[@"CurrentCapacity", @"MaxCapacity", @"Voltage", @"InstantAmperage",
                             @"Temperature", @"UpdateTime", @"ExternalConnected", @"IsCharging"]) {
        if (![p[key] isKindOfClass:NSNumber.class]) {
            self.snapshot = nil;
            self.status = [@"missing_" stringByAppendingString:key];
            return;
        }
    }
    int percent = [p[@"CurrentCapacity"] intValue];
    int mv = [p[@"Voltage"] intValue];
    // OSNumber 保存 32 位补码，负电流表示电池放电。
    int ma = [p[@"InstantAmperage"] intValue];
    int centiC = [p[@"Temperature"] intValue];
    int64_t updated = [p[@"UpdateTime"] longLongValue];
    const int64_t age = time(nullptr) - updated;
    if ([p[@"MaxCapacity"] intValue] != 100 || percent < 0 || percent > 100 || mv <= 0 ||
        updated <= 0 || age < 0 || age > 25) {
        self.snapshot = nil;
        self.status = @"invalid_or_stale";
        return;
    }
    BOOL external = [p[@"ExternalConnected"] boolValue];
    double net = double(mv) * ma / 1000.;
    NSMutableDictionary *values = [@{@"battery_pct":@(percent), @"battery_voltage_mv":@(mv),
        @"battery_current_ma":@(ma), @"battery_power_mw":@(net), @"battery_temp_c":@(centiC / 100.),
        @"battery_external":@(external), @"battery_charging":@([p[@"IsCharging"] boolValue]),
        @"battery_update_s":@(updated), @"battery_read_us":@(EPUptime())} mutableCopy];
    if (!external && ma <= 0) values[@"power_mw"] = @(-net);
    self.snapshot = values;
    self.status = @"ok";
}
- (instancetype)init {
    if (!(self = [super init])) return nil;
    _status = @"pending";
    dispatch_queue_t queue = dispatch_get_global_queue(QOS_CLASS_UTILITY, 0);
    _timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, queue);
    __weak EPBatteryCache *owner = self;
    dispatch_source_set_event_handler(_timer, ^{ @autoreleasepool { [owner refresh]; } });
    dispatch_source_set_timer(_timer, DISPATCH_TIME_NOW, 10 * NSEC_PER_SEC, 250 * NSEC_PER_MSEC);
    dispatch_resume(_timer);
    return self;
}
- (void)dealloc {
    dispatch_source_cancel(_timer);
    if (_service) IOObjectRelease(_service);
}
- (void)appendTo:(NSMutableDictionary *)sample at:(uint64_t)now {
    NSDictionary *values = self.snapshot;
    if (!values) return;
    const uint64_t read = [values[@"battery_read_us"] unsignedLongLongValue];
    const int64_t age = time(nullptr) - [values[@"battery_update_s"] longLongValue];
    if (now >= read && now - read <= 25000000 && age >= 0 && age <= 25)
        [sample addEntriesFromDictionary:values];
}
@end
#endif

@implementation EPCollector {
#if TARGET_OS_IOS
    EPForegroundMonitor *_foreground;
    EPBatteryCache *_battery;
    WifiCounters _wifi;
#endif
    io_connect_t _port;
    kern_return_t _kr;
    ElishPerformanceSnapshot _raw;
    FrameStream _app, _screen;
    Tick _ticks[8];
    unsigned _cores;
    PreviousThread _previous[limit];
    unsigned _count;
    unsigned _threadInfoCount, _deltaCount, _pmuCount;
    int _taskError, _listError, _threadError;
    uint64_t _last, _lastBegin, _selfCPU;
    pid_t _pid;
    NSString *_bundle;
    Account _task;
    rusage_info_v4 _usage;
    mach_timebase_info_data_t _timebase;
    BOOL _hadIO, _lastApp;
    uint64_t _pollCost;
}
- (instancetype)init {
    if (!(self = [super init])) return nil;
    mach_timebase_info(&_timebase);
#if TARGET_OS_IOS
    _foreground = [EPForegroundMonitor new];
    _battery = [EPBatteryCache new];
#endif
    return self;
}
- (void)dealloc { if (_port) IOServiceClose(_port); }
- (NSDictionary *)health {
    NSMutableDictionary *health = [@{@"kernel":@(_hadIO),@"io_return":@(uint32_t(_kr)),
             @"pid":@(_pid),@"abi":@(ElishPerformanceVersion),@"poll_us":@(_pollCost),
             @"bundle":_bundle ?: @"",@"task_errno":@(_taskError),@"thread_list_errno":@(_listError),
             @"thread_errno":@(_threadError),@"thread_info_count":@(_threadInfoCount),
             @"thread_delta_count":@(_deltaCount),@"pmu_thread_count":@(_pmuCount),
             @"threads":@(_count),@"cpu_valid":@(_raw.cpuValid),@"gpu_valid":@(_raw.gpuValid),
             @"thermal_valid":@(_raw.thermalValid),@"screen_sequence":@(_raw.screenSequence),
             @"app_sequence":@(_raw.appSequence)} mutableCopy];
#if TARGET_OS_IOS
    [health addEntriesFromDictionary:_foreground.health];
    health[@"battery_status"] = _battery.status;
#endif
    return health;
}
- (BOOL)read:(ElishPerformanceRequest &)q into:(void *)out length:(size_t)expected {
    if (!_port) {
        io_service_t service = IOServiceGetMatchingService(MACH_PORT_NULL,IOServiceMatching("IOAcceleratorES"));
        if (!service) { _kr = kIOReturnNotFound; return NO; }
        _kr = IOServiceOpen(service,mach_task_self(),0x4147,&_port);
        IOObjectRelease(service);
        if (_kr != KERN_SUCCESS) { _port = 0; return NO; }
    }
    size_t size = expected;
    _kr = IOConnectCallStructMethod(_port,ElishPerformanceMethod,&q,sizeof(q),out,&size);
    if (_kr == KERN_SUCCESS && size == expected) return YES;
    if (!_kr) _kr = kIOReturnBadArgument;
    IOServiceClose(_port);
    _port = 0;
    return NO;
}
- (void)cores:(NSMutableDictionary *)s snapshot:(const ElishPerformanceSnapshot &)r
       valid:(BOOL)valid contiguous:(BOOL)contiguous {
    natural_t cpuCount = 0;
    processor_info_array_t list = nullptr;
    mach_msg_type_number_t words = 0;
    mach_port_t host = mach_host_self();
    kern_return_t kr = host_processor_info(host,PROCESSOR_CPU_LOAD_INFO,&cpuCount,&list,&words);
    mach_port_deallocate(mach_task_self(),host);
    unsigned count = !kr && list && words >= cpuCount*CPU_STATE_MAX ? std::min(8u,cpuCount) : 0;
    NSMutableArray *cores = [NSMutableArray array];
    uint64_t busy = 0, all = 0;
    for (unsigned c=0;c<(valid ? 8u : count);c++) {
        NSMutableDictionary *item = [@{@"id":@(c)} mutableCopy];
        if (c < count) {
            auto p = reinterpret_cast<processor_cpu_load_info_t>(list)[c].cpu_ticks;
            Tick now = {uint32_t(p[CPU_STATE_USER]+p[CPU_STATE_SYSTEM]+p[CPU_STATE_NICE]),p[CPU_STATE_IDLE]};
            if (contiguous && count == _cores) {
                uint32_t diff = now.busy-_ticks[c].busy;
                uint64_t ticks = uint64_t(diff)+uint32_t(now.idle-_ticks[c].idle);
                if (ticks) {
                    item[@"pct"] = @(100.*diff/ticks);
                    busy += diff;
                    all += ticks;
                }
            }
            _ticks[c] = now;
        }
        uint32_t freq = r.cpuMHz[c < 4 ? 0 : c < 7 ? 1 : 2];
        if (valid && freq) item[@"mhz"] = @(freq);
        if (valid && contiguous && _hadIO && (r.cpuValid & _raw.cpuValid & (1u<<c)) && r.cycles[c] >= _raw.cycles[c])
            item[@"cycles"] = @(r.cycles[c]-_raw.cycles[c]);
        [cores addObject:item];
    }
    _cores = count;
    if (list) vm_deallocate(mach_task_self(),reinterpret_cast<vm_address_t>(list),words*sizeof(integer_t));
    if (cores.count) s[@"cores"] = cores;
    if (all) s[@"cpu_pct"] = @(100.*busy/all);
}
- (void)process:(NSMutableDictionary *)s pid:(pid_t)pid span:(uint64_t)span valid:(BOOL)valid {
    TaskInfo task = {};
    const BOOL taskOK = processInfo(pid,taskFlavor,0,&task,sizeof(task)) == sizeof(task);
    const int taskError = taskOK ? 0 : (errno ? errno : EIO);
    rusage_info_v4 usage = {};
    if (readUsage(pid,usage)) {
        s[@"footprint_bytes"] = @(usage.ri_phys_footprint);
        if (_usage.ri_proc_start_abstime && usage.ri_proc_start_abstime) {
            if (usage.ri_proc_start_abstime != _usage.ri_proc_start_abstime ||
                memcmp(usage.ri_uuid,_usage.ri_uuid,sizeof(usage.ri_uuid))) {
                span = 0;
                _count = 0;
            } else if (span && span <= maxCounterSpanUs) {
                appendUsage(s,_usage,usage,span);
            }
        }
        _usage = usage;
    } else _usage = {};
    if (taskOK) {
        s[@"rss_mb"] = @(task.resident/1048576.);
        if (span && _task.seen && _timebase.denom && task.user >= _task.user && task.system >= _task.system) {
            // 21H461 的进程时间使用 Mach 时钟计数，线程时间已转换为纳秒。
            uint64_t ticks = (task.user-_task.user) + (task.system-_task.system);
            double nanoseconds = double(ticks)*_timebase.numer/_timebase.denom;
            s[@"app_cpu_pct"] = @(nanoseconds/(span*10));
        }
        _task = {task.user,task.system,1};
    } else {
        _taskError = taskError;
        s[@"task_errno"] = @(_taskError);
        _task = {};
    }
    uint64_t ids[limit+1] = {};
    int bytes = processInfo(pid,tidFlavor,0,ids,sizeof(ids));
    if (bytes <= 0 || bytes%8 || bytes > int(sizeof(ids))) {
        _listError = errno ? errno : EIO;
        s[@"thread_list_errno"] = @(_listError);
        s[@"cycles_reason"] = @"thread_list_errno";
        _count = 0;
        return;
    }
    unsigned count = std::min(unsigned(bytes/8),limit);
    std::sort(ids,ids+count);
    PreviousThread current[limit] = {};
    NSMutableArray *threads = [NSMutableArray arrayWithCapacity:count];
    uint64_t sum = 0;
    unsigned matched = 0;
    NSString *reason = nil;
    if (!taskOK) reason = @"task_errno";
    else if (bytes/8 > int(limit) || task.threads > int(limit)) reason = @"threads_truncated";
    else if (count == limit) reason = @"thread_limit";
    else if (!span || !_count) reason = @"baseline";
    else if (!valid) reason = @"io_return";
    else if (count != _count) reason = @"threads_changed";
    else if (task.threads != int32_t(count)) reason = @"thread_count_mismatch";
    BOOL canRead = valid;
    for (unsigned i=0;i<count;i+=ElishThreadSlots) {
        ElishPerformanceRequest q = {};
        q.version = ElishPerformanceVersion;
        q.kind = ElishReadThreads;
        q.pid = pid;
        q.count = std::min(unsigned(ElishThreadSlots),count-i);
        memcpy(q.tid,ids+i,q.count*sizeof(uint64_t));
        ElishThreadSnapshot pmu = {};
        canRead = canRead && [self read:q into:&pmu length:sizeof(pmu)];
        for (unsigned j=0;j<q.count;j++) {
            unsigned k = i+j;
            uint64_t tid = ids[k];
            if (!tid || (k && ids[k-1] == tid)) { reason = @"invalid_tid"; continue; }
            ThreadInfo info = {};
            BOOL ok = processInfo(pid,threadFlavor,tid,&info,sizeof(info)) == sizeof(info);
            if (!ok && !_threadError) _threadError = errno ? errno : EIO;
            auto &cur = current[k];
            cur = {tid,info.user+info.system,pmu.cycles[j],bool(ok),bool(canRead && (pmu.mask & (1ull<<j)))};
            auto prior = std::lower_bound(_previous,_previous+_count,tid,[](const PreviousThread &a,uint64_t b){return a.tid<b;});
            BOOL same = span && prior != _previous+_count && prior->tid == tid;
            if (!same && !reason) reason = @"threads_changed";
            NSMutableDictionary *row = [@{@"tid":@(tid)} mutableCopy];
            if (ok) {
                ++_threadInfoCount;
                NSString *name = text(info.name,sizeof(info.name));
                if (name.length) row[@"name"] = name;
                row[@"state"] = @(info.state);
                if (same && prior->info && cur.ns >= prior->ns) {
                    ++_deltaCount;
                    const uint64_t delta = cur.ns-prior->ns;
                    row[@"cpu_us"] = @(delta/1000.);
                    row[@"pct"] = @(delta/double(span*10));
                }
            }
            if (same && cur.pmu && prior->pmu && cur.cycles >= prior->cycles) {
                row[@"cycles"] = @(cur.cycles-prior->cycles);
                sum += cur.cycles-prior->cycles;
                matched++;
            }
            [threads addObject:row];
        }
    }
    if (!reason && !canRead) reason = @"pmu_read";
    if (!reason && matched != count) reason = @"pmu_incomplete";
    if (reason) s[@"cycles_reason"] = reason;
    else s[@"cycles"] = @(sum);
    if (bytes/8 > int(limit) || (taskOK && task.threads > int(limit))) s[@"threads_truncated"] = @1;
    if (_threadError) s[@"thread_errno"] = @(_threadError);
    _pmuCount = matched;
    s[@"thread_info_count"] = @(_threadInfoCount);
    s[@"threads"] = threads;
    s[@"pmu_thread_count"] = @(matched);
    memcpy(_previous,current,count*sizeof(PreviousThread));
    _count = count;
}
- (NSDictionary *)sample {
    const uint64_t begin = EPUptime();
    NSMutableDictionary *s = [NSMutableDictionary dictionary];
#if TARGET_OS_OSX
    NSString *bundle = NSBundle.mainBundle.bundleIdentifier;
    pid_t pid = getpid();
#else
    pid_t pid = [_foreground identify:s];
    NSString *bundle = s[@"bundle"];
#endif
    ElishPerformanceRequest q = {};
    q.version = ElishPerformanceVersion;
    q.kind = ElishReadPerformance;
    q.pid = pid;
    ElishPerformanceSnapshot r = {};
    BOOL valid = TARGET_OS_IOS && [self read:q into:&r length:sizeof(r)] && r.version == ElishPerformanceVersion &&
        r.pid == q.pid && r.timestampUs && r.timestampUs <= EPUptime() && r.timestampUs > _last;
    const uint64_t now = valid ? r.timestampUs : EPUptime();
    const uint64_t span = _last && now > _last ? now-_last : 0;
    BOOL contiguous = span && span < 1000000;
    BOOL same = contiguous && pid == _pid && (bundle == _bundle || [bundle isEqual:_bundle]);
    if (!same) { _count = 0; _task = {}; }
    const bool countersContinuous = span && span <= maxCounterSpanUs && begin > _lastBegin && begin-_lastBegin <= maxCounterSpanUs;
    _lastBegin = begin;
    if (!same || !countersContinuous) _usage = {};
    s[@"t_us"] = @(now);
#if TARGET_OS_IOS
    [_battery appendTo:s at:now];
    appendWifi(s,_wifi,countersContinuous ? span : 0);
#endif
    if (span) s[@"span_us"] = @(span);
    if (valid) {
        if (r.hz) s[@"hz"] = @(r.hz);
        if (r.thermalValid) {
            s[@"thermal_c"] = @[@(r.temperature[0]/10.),@(r.temperature[1]/10.)];
            s[@"temp_c"] = @(std::max(r.temperature[0],r.temperature[1])/10.);
        }
        if (r.gpuValid) {
            if (r.gpuMHz) s[@"gpu_mhz"] = @(r.gpuMHz);
            s[@"busy_ticks"] = @(r.busyTicks);
            s[@"submit_count"] = @(r.submitCount);
            NSMutableArray *phases = [NSMutableArray array];
            for (auto value : r.submitPhases) [phases addObject:@(value)];
            s[@"submit_phases_ns"] = phases;
            if (contiguous && _hadIO && _raw.gpuValid && r.busyTicks >= _raw.busyTicks) {
                uint64_t ticks = r.busyTicks-_raw.busyTicks;
                NSNumber *load = EPGPULoad(ticks,span);
                if (load) {
                    s[@"gpu_pct"] = load;
                    if (ticks/19.2 > span) s[@"gpu_pct_adjusted"] = @1;
                }
            }
        }
        BOOL application = pid && ![bundle isEqual:@"com.apple.springboard"];
        BOOL app = application && r.appSequence;
        BOOL reset = !same || !_hadIO || r.hz != _raw.hz;
        s[@"touch"] = touchSample(r.touch, _raw.touch.sequence, !contiguous || !_hadIO);
        if (r.audio.rate) s[@"audio"] = audioSample(r.audio);
        frames(s,r,false,_screen,reset || (_lastApp && !app),!app);
        if (application) frames(s,r,true,_app,reset,app);
        if (app && !_lastApp) s[@"frame_break"] = @1;
        _lastApp = app;
    } else {
        s[@"io_return"] = @(uint32_t(_kr));
        s[@"frame_break"] = @1;
    }
    vm_statistics64_data_t memory = {};
    mach_msg_type_number_t memoryCount = HOST_VM_INFO64_COUNT;
    const host_t host = mach_host_self();
    const auto result = host_statistics64(host, HOST_VM_INFO64, reinterpret_cast<host_info64_t>(&memory), &memoryCount);
    mach_port_deallocate(mach_task_self(), host);
    if (result == KERN_SUCCESS && memoryCount >= HOST_VM_INFO64_COUNT) {
        const uint64_t total = NSProcessInfo.processInfo.physicalMemory;
        const uint64_t freeBytes = uint64_t(memory.free_count) * vm_kernel_page_size;
        const uint64_t wired = uint64_t(memory.wire_count) * vm_kernel_page_size;
        if (total && freeBytes <= total && wired <= total - freeBytes) {
            s[@"physical_bytes"] = @(total);
            s[@"free_bytes"] = @(freeBytes);
            s[@"wired_bytes"] = @(wired);
            s[@"page_bytes"] = @(vm_kernel_page_size);
            s[@"file_backed_bytes"] = @(uint64_t(memory.external_page_count) * vm_kernel_page_size);
            s[@"purgeable_bytes"] = @(uint64_t(memory.purgeable_count) * vm_kernel_page_size);
            s[@"speculative_bytes"] = @(uint64_t(memory.speculative_count) * vm_kernel_page_size);
            s[@"compressor_bytes"] = @(uint64_t(memory.compressor_page_count) * vm_kernel_page_size);
            s[@"compressions"] = @(memory.compressions);
            s[@"decompressions"] = @(memory.decompressions);
            s[@"pageins"] = @(memory.pageins);
            s[@"pageouts"] = @(memory.pageouts);
            s[@"swapins"] = @(memory.swapins);
            s[@"swapouts"] = @(memory.swapouts);
        }
    }
    uint32_t pressure = 0;
    size_t length = sizeof(pressure);
    if (sysctlbyname("kern.memorystatus_vm_pressure_level",&pressure,&length,nullptr,0) == 0 && length == sizeof(pressure)) {
        switch (pressure) {
            case DISPATCH_MEMORYPRESSURE_NORMAL: s[@"memory_pressure"] = @"normal"; break;
            case DISPATCH_MEMORYPRESSURE_WARN: s[@"memory_pressure"] = @"warning"; break;
            case DISPATCH_MEMORYPRESSURE_CRITICAL: s[@"memory_pressure"] = @"critical"; break;
        }
    }
    [self cores:s snapshot:r valid:valid contiguous:contiguous];
    _threadInfoCount = _deltaCount = _pmuCount = 0;
    _taskError = _listError = _threadError = 0;
    if (pid) {
        s[@"pid"] = @(pid);
        char name[128] = {};
        if (proc_name(pid,name,sizeof(name)) > 0) {
            NSString *process = text(name,sizeof(name));
            if (process.length) s[@"process"] = process;
        }
        [self process:s pid:pid span:same ? span : 0 valid:valid];
    } else s[@"cycles_reason"] = @"no_pid";
    _pid = pid;
    _bundle = bundle;
    _last = now;
    _hadIO = valid;
    _raw = r;
    rusage usage = {};
    if (!getrusage(RUSAGE_SELF,&usage)) {
        uint64_t total = usec(usage.ru_utime)+usec(usage.ru_stime);
        if (contiguous && _selfCPU && total >= _selfCPU) s[@"collector_cpu_pct"] = @(100.*(total-_selfCPU)/span);
        _selfCPU = total;
        s[@"collector_peak_bytes"] = @(usage.ru_maxrss);
    }
    _pollCost = EPUptime()-begin;
    s[@"collector_us"] = @(_pollCost);
    return s;
}
@end
