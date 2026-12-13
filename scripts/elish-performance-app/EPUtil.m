#import "EP.h"
#import <math.h>

@implementation EPTheme
+ (UIColor *)background { return [UIColor colorWithRed:0.031 green:0.035 blue:0.043 alpha:1.0]; }
+ (UIColor *)card { return [UIColor colorWithRed:0.078 green:0.082 blue:0.098 alpha:1.0]; }
+ (UIColor *)cardAlt { return [UIColor colorWithRed:0.110 green:0.114 blue:0.133 alpha:1.0]; }
+ (UIColor *)accent { return [UIColor colorWithRed:0.239 green:0.482 blue:1.0 alpha:1.0]; }
+ (UIColor *)orange { return [UIColor colorWithRed:0.941 green:0.635 blue:0.235 alpha:1.0]; }
+ (UIColor *)text { return [UIColor colorWithRed:0.949 green:0.953 blue:0.961 alpha:1.0]; }
+ (UIColor *)subtext { return [UIColor colorWithRed:0.604 green:0.627 blue:0.659 alpha:1.0]; }
+ (UIColor *)faint { return [UIColor colorWithRed:0.376 green:0.396 blue:0.427 alpha:1.0]; }
+ (UIColor *)good { return [UIColor colorWithRed:0.243 green:0.835 blue:0.596 alpha:1.0]; }
+ (UIColor *)warn { return [UIColor colorWithRed:0.949 green:0.78 blue:0.267 alpha:1.0]; }
+ (UIColor *)bad { return [UIColor colorWithRed:1.0 green:0.353 blue:0.396 alpha:1.0]; }
+ (UIColor *)divider { return [UIColor colorWithRed:0.149 green:0.157 blue:0.180 alpha:1.0]; }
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
    if (value < 1024.0 * 1024.0) return [NSString stringWithFormat:@"%.1f KB", value / 1024.0];
    if (value < 1024.0 * 1024.0 * 1024.0) return [NSString stringWithFormat:@"%.1f MB", value / (1024.0 * 1024.0)];
    return [NSString stringWithFormat:@"%.2f GB", value / (1024.0 * 1024.0 * 1024.0)];
}

NSString *EPForeground(NSDictionary *s) { return s[@"process"] ?: s[@"bundle"] ?: @"前台不可用"; }

static NSString *details(NSDictionary *s, BOOL live) {
    if (!s.count) return @"采样数据不可用";
    NSMutableString *out = [NSMutableString stringWithFormat:@"%@    PID %@\n%@\n\n",
                            EPForeground(s),EPMetricInt(s,@"pid",@""),s[@"bundle"] ?: @"应用标识不可用"];
    NSArray *fields = @[
        @[@"刷新率",@"hz",@" Hz"],@[@"帧率",@"fps",@" FPS"],@[@"区间时长",@"span_us",@" µs"],
        @[@"服务慢帧",@"jank",@""],@[@"错过刷新",@"missed",@""],@[@"全机 CPU",@"cpu_pct",@"%"],
        @[@"进程 CPU",@"app_cpu_pct",@"%"],@[@"CPU cycles",@"cycles",@""],@[@"指令",@"instructions",@""],
        @[@"常驻内存",@"rss_mb",@" MB"],@[@"GPU 负载",@"gpu_pct",@"%"],@[@"GPU 频率",@"gpu_mhz",@" MHz"],
        @[@"平均执行",@"gpu_us",@" µs"],@[@"排队等待",@"queue_us",@" µs"],@[@"绘制次数",@"draws",@""],
        @[@"芯片温度",@"temp_c",@" °C"],@[@"功耗",@"power_mw",@" mW"],@[@"电量",@"battery_pct",@"%"]
    ];
    [out appendFormat:@"帧率来源    %@\n",EPSource(s)];
    for (NSArray *field in fields) {
        NSNumber *v = s[field[1]];
        [out appendFormat:@"%@    %@%@\n",field[0],v ?: @"不可用",v ? field[2] : @""];
    }
    [out appendFormat:@"\n采集服务 CPU    %@\n采集耗时    %@\n采集峰值内存    %@\n",
         EPMetric(s,@"collector_cpu_pct",2,@"%"),EPMetricInt(s,@"collector_us",@" µs"),
         [s[@"collector_peak_bytes"] isKindOfClass:NSNumber.class] ? EPBytes([s[@"collector_peak_bytes"] unsignedLongLongValue]) : @"不可用"];
    [out appendString:@"\n核心    负载  /  频率  /  cycles\n"];
    if (![s[@"cores"] count]) [out appendString:@"不可用\n"];
    for (NSDictionary *c in s[@"cores"]) [out appendFormat:@"%@    %@  /  %@  /  %@\n",
        c[@"id"] ?: @"不可用",EPMetric(c,@"pct",1,@"%"),EPMetric(c,@"mhz",0,@" MHz"),c[@"cycles"] ?: @"不可用"];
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
    for (NSDictionary *t in threads) [out appendFormat:@"%@   TID %@   %@\n%@  /  %@  /  %@\n\n",
        t[@"name"] ?: @"名称不可用",t[@"tid"] ?: @"不可用",t[@"state"] ?: @"状态不可用",
        EPMetric(t,@"pct",1,@"%"),EPMetricInt(t,@"cpu_us",@" µs"),t[@"cycles"] ?: @"不可用"];
    return out;
}

NSString *EPDetails(NSDictionary *s) { return details(s,NO); }
NSString *EPLiveDetails(NSDictionary *s) { return details(s,YES); }
