#import "EP.h"
#import <math.h>

@implementation EPTheme
+ (UIColor *)background { return [UIColor colorWithRed:.036 green:.050 blue:.085 alpha:1]; }
+ (UIColor *)card { return [UIColor colorWithRed:.079 green:.098 blue:.145 alpha:1]; }
+ (UIColor *)cardAlt { return [UIColor colorWithRed:.145 green:.178 blue:.238 alpha:1]; }
+ (UIColor *)accent { return [UIColor colorWithRed:.26 green:.65 blue:1 alpha:1]; }
+ (UIColor *)orange { return [UIColor colorWithRed:1 green:.62 blue:.28 alpha:1]; }
+ (UIColor *)text { return [UIColor colorWithRed:0.949 green:0.953 blue:0.961 alpha:1.0]; }
+ (UIColor *)subtext { return [UIColor colorWithRed:.66 green:.72 blue:.81 alpha:1]; }
+ (UIColor *)faint { return [UIColor colorWithRed:0.376 green:0.396 blue:0.427 alpha:1.0]; }
+ (UIColor *)good { return [UIColor colorWithRed:0.243 green:0.835 blue:0.596 alpha:1.0]; }
+ (UIColor *)warn { return [UIColor colorWithRed:0.949 green:0.78 blue:0.267 alpha:1.0]; }
+ (UIColor *)bad { return [UIColor colorWithRed:1.0 green:0.353 blue:0.396 alpha:1.0]; }
+ (UIColor *)divider { return [UIColor colorWithRed:.17 green:.20 blue:.26 alpha:1]; }
+ (UIFont *)font:(CGFloat)size weight:(UIFontWeight)weight {
    return [UIFont systemFontOfSize:size weight:weight];
}
+ (UIFont *)mono:(CGFloat)size weight:(UIFontWeight)weight {
    return [UIFont monospacedDigitSystemFontOfSize:size weight:weight];
}
@end

BOOL EPHas(NSDictionary *dict, NSString *key) {
    if (![dict isKindOfClass:NSDictionary.class]) return NO;
    id value = dict[key];
    return value != nil && value != NSNull.null;
}

double EPNumber(NSDictionary *dict, NSString *key, double fallback) {
    if (!EPHas(dict, key)) return fallback;
    id value = dict[key];
    if ([value isKindOfClass:NSNumber.class]) return [value doubleValue];
    return fallback;
}

NSString *EPMetric(NSDictionary *dict, NSString *key, int decimals, NSString *unit) {
    if (!EPHas(dict, key)) return @"不可用";
    id value = dict[key];
    if (![value isKindOfClass:NSNumber.class]) return @"不可用";
    return [NSString stringWithFormat:@"%.*f%@", decimals, [value doubleValue], unit];
}

NSString *EPMetricInt(NSDictionary *dict, NSString *key, NSString *unit) {
    if (!EPHas(dict, key)) return @"不可用";
    id value = dict[key];
    if (![value isKindOfClass:NSNumber.class]) return @"不可用";
    return [NSString stringWithFormat:@"%lld%@", (long long)[value longLongValue], unit];
}

NSString *EPReading(NSDictionary *dict, NSString *key, NSString *unit) {
    if ([key hasSuffix:@"_bps"] && EPHas(dict,key)) {
        double rate = [dict[key] doubleValue];
        if (rate >= 1048576.) return [NSString stringWithFormat:@"%.2f MiB/s",rate/1048576.];
        if (rate >= 1024.) return [NSString stringWithFormat:@"%.1f KiB/s",rate/1024.];
        return [NSString stringWithFormat:@"%.0f B/s",rate];
    }
    if ([key isEqual:@"fps"] || [key isEqual:@"frame_ms"] || [key isEqual:@"cpu_us"] || [key isEqual:@"app_ipc"])
        return EPMetric(dict,key,3,unit);
    if ([key hasSuffix:@"_mib"] || [key isEqual:@"temp_c"] || [key isEqual:@"battery_pct"]) return EPMetric(dict,key,1,unit);
    if ([key hasSuffix:@"_pct"] || [key isEqual:@"gpu_us"] || [key isEqual:@"queue_us"] || [key isEqual:@"rss_mb"])
        return EPMetric(dict,key,2,unit);
    return EPMetricInt(dict,key,unit);
}

NSString *EPCyclesReason(NSDictionary *s, NSString *reason) {
    if ([reason isEqual:@"pmu_incomplete"] && s[@"pmu_thread_count"] && s[@"threads"])
        return [NSString stringWithFormat:@"PMU 匹配 %@/%lu 个线程",s[@"pmu_thread_count"],(unsigned long)[s[@"threads"] count]];
    return @{@"no_pid":@"前台 PID 不可用", @"baseline":@"缺少同一进程的连续样本",
             @"threads_changed":@"线程集合发生变化", @"pmu_incomplete":@"线程 PMU 计数不完整",
             @"thread_list_errno":@"读取线程列表失败", @"task_errno":@"读取进程信息失败",
             @"threads_truncated":@"线程列表超出采集上限", @"thread_limit":@"线程数达到采集上限",
             @"thread_count_mismatch":@"进程与线程列表数量不一致", @"invalid_tid":@"线程编号无效或重复",
             @"io_return":@"内核快照不可用", @"pmu_read":@"读取线程 PMU 失败"}[reason ?: @""] ?: @"缺少计数依据";
}

NSString *EPDuration(double seconds) {
    if (seconds < 0 || !isfinite(seconds)) return @"--:--";
    long total = (long)llround(seconds);
    long hours = total / 3600;
    long minutes = (total % 3600) / 60;
    long secs = total % 60;
    if (hours > 0) return [NSString stringWithFormat:@"%ld:%02ld:%02ld", hours, minutes, secs];
    return [NSString stringWithFormat:@"%02ld:%02ld", minutes, secs];
}

NSString *EPBytes(unsigned long long bytes) {
    double value = (double)bytes;
    if (value < 1024) return [NSString stringWithFormat:@"%llu B", bytes];
    if (value < 1024.0 * 1024.0) return [NSString stringWithFormat:@"%.1f KiB", value / 1024.0];
    if (value < 1024.0 * 1024.0 * 1024.0) return [NSString stringWithFormat:@"%.1f MiB", value / (1024.0 * 1024.0)];
    return [NSString stringWithFormat:@"%.2f GiB", value / (1024.0 * 1024.0 * 1024.0)];
}

NSString *EPForeground(NSDictionary *s) { return s[@"process"] ?: s[@"bundle"] ?: @"前台不可用"; }

NSString *EPMemoryPressure(NSDictionary *s) {
    return @{@"normal":@"正常",@"warning":@"偏高",@"critical":@"危急"}[s[@"memory_pressure"] ?: @""] ?: @"不可用";
}

static NSString *details(NSDictionary *s, NSDictionary *point, BOOL live) {
    if (!s.count) return @"采样数据不可用";
    NSMutableString *out = [NSMutableString stringWithFormat:@"%@    PID %@\n%@\n\n",
                            EPForeground(s),EPMetricInt(s,@"pid",@""),s[@"bundle"] ?: @"应用标识不可用"];
    if (point) {
        [out appendFormat:@"回放来源    %@    %@\n按刷新率计慢帧    %@    错过刷新 %@\n",point[@"source"],
            EPReading(point,@"fps",@" FPS"),EPMetricInt(point,@"jank",@""),EPMetricInt(point,@"missed",@"")];
        if (point[@"target_slow"]) [out appendFormat:@"目标慢帧    %lu    错过目标帧 %@\n",
            (unsigned long)[point[@"target_slow"] count],point[@"target_missed"]];
        if ([point[@"recoveries"] count]) [out appendFormat:@"恢复间隔    %@ µs\n",point[@"recovery_us"]];
        [out appendString:@"\n"];
    }
    NSDictionary *ranking = s[@"cpu_ranking"];
    if ([ranking[@"rows"] count]) {
        double age = ([s[@"t_us"] doubleValue]-[ranking[@"t_us"] doubleValue])/1000.;
        [out appendFormat:@"CPU 占用排行    单核 100%%    %.0f ms 前采集\n",age];
        for (NSDictionary *entry in ranking[@"rows"]) {
            [out appendFormat:@"%@    PID %@    %@    %@    %.2f 秒均值\n",entry[@"name"],entry[@"pid"],
                EPBytes([entry[@"resident"] unsignedLongLongValue]),EPMetric(entry,@"pct",2,@"%"),
                [entry[@"span_us"] doubleValue]/1e6];
        }
        [out appendString:@"\n"];
    }
    NSArray *fields = @[
        @[@"物理刷新率",@"hz",@" Hz"],@[@"服务帧率",@"fps",@" FPS"],@[@"采样时长",@"span_us",@" µs"],
        @[@"服务慢帧",@"jank",@""],@[@"服务错过刷新",@"missed",@""],@[@"全机 CPU",@"cpu_pct",@"%"],
        @[@"进程 CPU",@"app_cpu_pct",@"%"],@[@"进程 CPU cycles",@"cycles",@""],@[@"指令",@"instructions",@""],
        @[@"进程资源计数周期",@"app_rusage_cycles",@""],@[@"每周期指令数",@"app_ipc",@""],
        @[@"Wi-Fi 接收",@"net_rx_bps",@" B/s"],@[@"Wi-Fi 发送",@"net_tx_bps",@" B/s"],
        @[@"前台磁盘读取",@"app_disk_read_bps",@" B/s"],@[@"前台磁盘写入",@"app_disk_write_bps",@" B/s"],
        @[@"常驻内存",@"rss_mb",@" MiB"],@[@"全机 GPU 负载",@"gpu_pct",@"%"],@[@"全机 GPU 频率",@"gpu_mhz",@" MHz"],
        @[@"应用 GPU 平均执行",@"gpu_us",@" µs"],@[@"应用平均排队",@"queue_us",@" µs"],@[@"应用绘制次数",@"draws",@""],
        @[@"芯片温度",@"temp_c",@" °C"],@[@"电池放电功率",@"power_mw",@" mW"],@[@"电量",@"battery_pct",@"%"],
        @[@"电压",@"battery_voltage_mv",@" mV"],@[@"电流",@"battery_current_ma",@" mA"],
        @[@"电池净功率",@"battery_power_mw",@" mW"],@[@"电池温度",@"battery_temp_c",@" °C"]
    ];
    if (s[@"physical_bytes"]) {
        [out appendFormat:@"系统管理内存    %@\n空闲内存    %@\n固定内存    %@\n",
            EPBytes([s[@"physical_bytes"] unsignedLongLongValue]),EPBytes([s[@"free_bytes"] unsignedLongLongValue]),
            EPBytes([s[@"wired_bytes"] unsignedLongLongValue])];
        [out appendFormat:@"内存压力    %@\n",EPMemoryPressure(s)];
        for (NSArray *field in @[@[@"前台内存足迹",@"footprint_bytes"],@[@"文件页",@"file_backed_bytes"],
                                 @[@"可清除内存",@"purgeable_bytes"],@[@"压缩器占用",@"compressor_bytes"],
                                 @[@"空闲中的预读页",@"speculative_bytes"]]) {
            if (s[field[1]]) [out appendFormat:@"%@    %@\n",field[0],EPBytes([s[field[1]] unsignedLongLongValue])];
        }
        if (s[@"page_bytes"]) {
            [out appendFormat:@"开机累计页数    每页 %@\n压缩 / 解压    %@ / %@\n调入 / 调出    %@ / %@\n换入 / 换出    %@ / %@\n",
                EPBytes([s[@"page_bytes"] unsignedLongLongValue]),s[@"compressions"],s[@"decompressions"],
                s[@"pageins"],s[@"pageouts"],s[@"swapins"],s[@"swapouts"]];
        }
    }
    [out appendFormat:@"服务主来源    %@\n",EPSource(s)];
    for (NSArray *field in fields) {
        NSString *key = field[1];
        NSDictionary *values = [key isEqual:@"gpu_pct"] && point ? point : s;
        [out appendFormat:@"%@    %@",field[0],EPReading(values,key,field[2])];
        if ([key isEqual:@"gpu_pct"] && [values[@"gpu_pct_adjusted"] boolValue])
            [out appendString:s[@"gpu_pct"] ? @"（计时偏差修正）" : @"（由忙碌计数复算）"];
        if ([key isEqual:@"cycles"]) {
            if (!s[key]) [out appendFormat:@"（%@）",EPCyclesReason(s,point[@"cycles_reason"] ?: s[@"cycles_reason"])];
            else if (![s[key] unsignedLongLongValue] && [s[@"app_cpu_pct"] doubleValue] > 0)
                [out appendString:@"（进程有 CPU 用时，计数未增长）"];
        }
        [out appendString:@"\n"];
    }
    if (s[@"foreground_source"] || s[@"pid_source"]) {
        [out appendFormat:@"\n前台识别    %@\n进程识别    %@\n",s[@"foreground_source"] ?: @"—",s[@"pid_source"] ?: @"—"];
    }
    [out appendFormat:@"\n采集服务 CPU    %@\n采集耗时    %@\n采集峰值内存    %@\n",
         EPMetric(s,@"collector_cpu_pct",2,@"%"),EPMetricInt(s,@"collector_us",@" µs"),
         [s[@"collector_peak_bytes"] isKindOfClass:NSNumber.class] ? EPBytes([s[@"collector_peak_bytes"] unsignedLongLongValue]) : @"不可用"];
    [out appendString:@"\n核心    负载  /  频率域  /  cycles\n"];
    if (![s[@"cores"] count]) [out appendString:@"不可用\n"];
    for (NSDictionary *c in s[@"cores"]) {
        BOOL stalled = [c[@"pct"] doubleValue] >= 100 && [c[@"cycles"] isEqual:@0];
        [out appendFormat:@"%@    %@  /  %@  /  %@%@\n",c[@"id"] ?: @"不可用",
            EPMetric(c,@"pct",1,@"%"),EPMetric(c,@"mhz",0,@" MHz"),c[@"cycles"] ?: @"不可用",
            stalled ? @"（满载，计数未增长）" : @""];
    }
    NSArray *threads = s[@"threads"];
    [out appendFormat:@"\n线程 %lu    负载  /  CPU 用时  /  cycles\n",(unsigned long)threads.count];
    if (s[@"thread_list_errno"]) [out appendFormat:@"读取线程列表失败，错误代码 %@\n",s[@"thread_list_errno"]];
    else if (!threads.count) [out appendString:@"不可用"];
    if (s[@"thread_errno"]) [out appendFormat:@"部分线程详情不可用，错误代码 %@\n",s[@"thread_errno"]];
    if ([s[@"threads_truncated"] boolValue]) [out appendString:@"线程数量超出采集上限\n"];
    if (live && threads.count > 8) {
        [out appendString:@"实时显示负载最高的 8 个线程，录制文件保留全部已采集线程。\n"];
        NSSortDescriptor *cpu = [NSSortDescriptor sortDescriptorWithKey:@"pct" ascending:NO];
        threads = [[threads sortedArrayUsingDescriptors:@[cpu]] subarrayWithRange:NSMakeRange(0,8)];
    }
    for (NSDictionary *t in threads) {
        BOOL stalled = [t[@"cpu_us"] doubleValue] > 0 && [t[@"cycles"] isEqual:@0];
        [out appendFormat:@"%@   TID %@   %@\n%@  /  %@  /  %@%@\n\n",
            t[@"name"] ?: @"名称不可用",t[@"tid"] ?: @"不可用",t[@"state"] ?: @"状态不可用",
            EPMetric(t,@"pct",2,@"%"),EPReading(t,@"cpu_us",@" µs"),t[@"cycles"] ?: @"不可用",
            stalled ? @"（计数未增长）" : @""];
    }
    return out;
}

NSString *EPDetails(NSDictionary *s, NSDictionary *point) { return details(s,point,NO); }
NSString *EPLiveDetails(NSDictionary *s) { return details(s,nil,YES); }
