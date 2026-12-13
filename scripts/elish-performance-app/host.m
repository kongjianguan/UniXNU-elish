#import "EPStore.h"
#import <sys/utsname.h>
#import <mach/mach.h>
#import <unistd.h>

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 2) return 2;
        struct utsname u;
        if (uname(&u)) return 3;
        NSURL *dir = [NSURL fileURLWithPath:@(argv[1]) isDirectory:YES];
        EPRecorder *writer = [[EPRecorder alloc] initAt:dir device:@{@"machine":@(u.machine),@"platform":@(u.sysname),
            @"system_version":NSProcessInfo.processInfo.operatingSystemVersionString}];
        if (writer.failure) { NSLog(@"%@",writer.failure); return 4; }
        uint64_t last = writer.started;
        unsigned seq = 0;
        while (seq < 1202) @autoreleasepool {
            usleep(1000);
            mach_task_basic_info_data_t info;
            mach_msg_type_number_t n = MACH_TASK_BASIC_INFO_COUNT;
            if (task_info(mach_task_self(), MACH_TASK_BASIC_INFO, (task_info_t)&info, &n)) return 5;
            uint64_t now = EPUptime();
            [writer append:@{@"seq":@(++seq),@"process":NSProcessInfo.processInfo.processName,@"pid":@(getpid()),
                             @"t_us":@(now),@"span_us":@(now-last),@"rss_mb":@(info.resident_size/1048576.)}];
            last = now;
        }
        EPRecording *open = [[EPRecording alloc] initWithURL:writer.url];
        if (open.failure || open.footer || [open.summary[@"samples"] unsignedIntValue] != seq) return 6;
        [writer finish];
        EPRecording *r = [[EPRecording alloc] initWithURL:writer.url];
        if (writer.failure || r.failure || !r.footer || r.pages < 2 || [r.summary[@"samples"] unsignedIntValue] != seq) return 7;
        unsigned actual = 0;
        for (NSUInteger i=0; i<r.pages; i++) {
            EPRecording *part = [r readPage:i];
            if (part.failure) return 8;
            for (NSDictionary *p in part.points) {
                NSDictionary *s = [part sampleAt:p];
                if ([s[@"seq"] unsignedIntValue] != ++actual || !s[@"rss_mb"] || p[@"fps"] || p[@"slow"]) return 9;
            }
        }
        if (actual != seq) return 10;
        puts(writer.url.fileSystemRepresentation);
        return 0;
    }
}
