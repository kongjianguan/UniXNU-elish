#import "Monitor.h"
#import <sys/resource.h>
#import <unistd.h>
#import <fcntl.h>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    @autoreleasepool {
        NSURL *work = [NSURL fileURLWithPath:@(argv[1]) isDirectory:YES];
        NSURL *root = [work URLByAppendingPathComponent:NSUUID.UUID.UUIDString isDirectory:YES];
        EPSessions *session = [[EPSessions alloc] initAt:root];
        NSDictionary *opened = [session request:@{@"op":@"start"}];
        NSString *key = opened[@"session"];
        if (!key.length) return 3;
        dispatch_queue_t queue = dispatch_queue_create("local.elish.performance.capture",DISPATCH_QUEUE_SERIAL);
        dispatch_source_t timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER,0,0,queue);
        dispatch_source_set_timer(timer,dispatch_time(DISPATCH_TIME_NOW,250*NSEC_PER_MSEC),250*NSEC_PER_MSEC,10*NSEC_PER_MSEC);
        dispatch_source_set_event_handler(timer,^{ @autoreleasepool { [session tick]; } });
        dispatch_resume(timer);
        uint64_t start = EPUptime();
        while (EPUptime()-start < 63000000) usleep(250000);
        dispatch_source_cancel(timer);
        dispatch_sync(queue,^{});
        NSDictionary *status = [session request:@{@"op":@"status"}];
        if (![status[@"session"] isEqual:key] || [status[@"samples_written"] integerValue] < 240) return 4;
        NSDictionary *stop = [session request:@{@"op":@"stop",@"id":key}];
        if (![stop[@"closed"] isEqual:key] || [stop[@"failure"] length]) return 5;
        NSDictionary *item = [[session request:@{@"op":@"list"}][@"records"] firstObject];
        if (![item[@"id"] isEqual:key]) return 6;
        NSURL *dest = [work URLByAppendingPathComponent:[key stringByAppendingPathExtension:@"elishperf"]];
        int fd = open(dest.fileSystemRepresentation,O_CREAT|O_EXCL|O_WRONLY,0600);
        if (fd < 0) return 7;
        off_t total = [item[@"size"] longLongValue], offset = 0;
        unsigned packets = 0;
        while (offset < total) @autoreleasepool {
            NSDictionary *r = [session request:@{@"op":@"read",@"id":key,@"offset":@(offset)}];
            if (![r[@"size"] isEqual:@(total)] || ![r[@"offset"] isEqual:@(offset)]) return 8;
            NSData *data = [[NSData alloc] initWithBase64EncodedString:r[@"data"] options:0];
            if (!data.length || data.length > 128*1024 || write(fd,data.bytes,data.length) != ssize_t(data.length)) return 9;
            offset += data.length;
            packets++;
        }
        if (fsync(fd) || close(fd)) return 10;
        EPRecording *replay = [[EPRecording alloc] initWithURL:dest];
        if (replay.failure || !replay.footer || [replay.footer[@"duration_us"] longLongValue] < 63000000 ||
            ![replay.footer[@"samples"] isEqual:status[@"samples_written"]]) return 11;
        NSDictionary *sample = [replay sampleAt:replay.points.lastObject];
        if (![sample[@"pid"] isEqual:@(getpid())] || !sample[@"rss_mb"] || !sample[@"cpu_pct"]) return 12;
        rusage usage = {};
        if (getrusage(RUSAGE_SELF,&usage)) return 13;
        fprintf(stderr,"packets=%u peak_bytes=%ld\n",packets,usage.ru_maxrss);
        puts(dest.fileSystemRepresentation);
        return usage.ru_maxrss < 64*1024*1024 ? 0 : 14;
    }
}
