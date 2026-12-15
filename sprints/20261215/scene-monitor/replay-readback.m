#import "EPRecorder.h"
#import <sys/stat.h>

static void require(BOOL ok, NSString *message) {
    if (ok) return;
    fprintf(stderr,"%s\n",message.UTF8String);
    exit(1);
}

static NSDictionary *readRecording(NSURL *source, NSDictionary *selection) {
    EPRecording *base = [[EPRecording alloc] initWithURL:source];
    require(!base.failure && base.footer,base.failure ?: @"录制缺少结束行");
    EPRecording *recording = [selection isEqual:base.selection] ? base : [base recordingWithSelection:selection];
    require(!recording.failure && [recording hasSameSourceAs:base],recording.failure ?: @"筛选后源文件不匹配");
    require(recording.pages && [recording.selection isEqual:selection],@"筛选没有命中样本或条件不符");

    __block NSUInteger consumed = 0;
    __block uint64_t threadUS = 0;
    uint64_t origin = [base.header[@"session"][@"started_us"] unsignedLongLongValue];
    EPRecording *stream = [[EPRecording alloc] initWithURL:source selection:selection task:[NSBlockOperation new]
        selectedSample:^BOOL(NSDictionary *sample, uint64_t relative, NSUInteger segment) {
            require(segment && relative+origin == [sample[@"t_us"] unsignedLongLongValue],@"顺序读取时间或分段异常");
            consumed++;
            for (NSDictionary *thread in sample[@"threads"]) threadUS += [thread[@"cpu_us"] unsignedLongLongValue];
            return YES;
        }];
    require(!stream.failure && [stream.summary isEqual:recording.summary],stream.failure ?: @"两条读取路径的摘要不一致");
    NSMutableArray *pages = [NSMutableArray array];
    NSUInteger total = 0;
    for (NSUInteger i = 0; i < recording.pages; ++i) @autoreleasepool {
        EPRecording *page = [recording readPage:i];
        require(!page.failure && page.page == i && page.points.count && [page hasSameSourceAs:base],
                page.failure ?: @"分页定位失败");
        if (!i) require([page.points isEqual:recording.points],@"重读首页与初次读取不一致");
        NSUInteger index = 0;
        for (NSDictionary *point in page.points) @autoreleasepool {
            NSDictionary *sample = [page sampleAt:point];
            require(sample && [point[@"index"] unsignedIntegerValue] == index && [point[@"seq"] isEqual:sample[@"seq"]] &&
                    [sample[@"t_us"] unsignedLongLongValue] == origin+(uint64_t)llround([point[@"x"] doubleValue]*1e6),
                    @"样本序号、时刻或页内位置不符");
            index++;
        }
        total += index;
        [pages addObject:@{@"samples":@(index),@"first_seq":page.points.firstObject[@"seq"],@"last_seq":page.points.lastObject[@"seq"]}];
    }
    require(total == consumed && total == [recording.summary[@"selected_samples"] unsignedIntegerValue],@"样本覆盖不完整");
    require([recording readPage:recording.pages].failure != nil,@"越界翻页未拒绝");
    NSError *error = nil;
    NSURL *csv = [recording exportCSV:&error];
    require(csv && !error,error.localizedDescription ?: @"CSV 导出失败");
    return @{@"csv":csv.path,@"pages":pages,@"stream_samples":@(consumed),@"thread_cpu_us":@(threadUS),
             @"segments":recording.summary[@"segments"],@"sha256":recording.footer[@"sha256"]};
}

static NSDictionary *changeSource(NSURL *source, NSURL *other, NSURL *work) {
    NSFileManager *manager = NSFileManager.defaultManager;
    NSURL *first = [work URLByAppendingPathComponent:@"first.elishperf"];
    NSURL *second = [work URLByAppendingPathComponent:@"second.elishperf"];
    NSError *error = nil;
    require([manager copyItemAtURL:source toURL:first error:&error],@"复制历史录制失败");
    require([manager copyItemAtURL:other toURL:second error:&error],@"复制另一份录制失败");
    EPRecording *recording = [[EPRecording alloc] initWithURL:first];
    require(!recording.failure && recording.pages > 1 && recording.footer,@"导入副本缺少跨页样本");
    NSDictionary *point = recording.points.firstObject;
    require([recording sampleAt:point] != nil,@"切换前详情不可用");
    require(chmod(first.fileSystemRepresentation,0400) == 0,@"调整副本权限失败");
    require([recording sampleAt:point] && ![recording readPage:1].failure,@"只变更副本权限后读取失败");
    require(rename(second.fileSystemRepresentation,first.fileSystemRepresentation) == 0,@"替换导入副本失败");
    EPRecording *replacement = [[EPRecording alloc] initWithURL:first];
    require(!replacement.failure && replacement.footer && ![recording hasSameSourceAs:replacement] &&
            ![recording.footer[@"sha256"] isEqual:replacement.footer[@"sha256"]],@"新来源校验失败或内容相同");
    require(![recording sampleAt:point],@"详情接受了已替换的来源");
    EPRecording *page = [recording readPage:1];
    EPRecording *filtered = [recording recordingWithSelection:@{@"source":@"primary",@"from_us":@0}];
    require(page.failure && filtered.failure,@"翻页或筛选接受了已替换的来源");
    require(![recording exportCSV:&error] && error,@"CSV 接受了已替换的来源");
    return @{@"from":recording.footer[@"sha256"],@"to":replacement.footer[@"sha256"],@"metadata_readable":@YES,
             @"detail_rejected":@YES,@"page_error":page.failure,@"selection_error":filtered.failure,@"csv_error":error.localizedDescription};
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        require(argc == 4,@"用法：replay-readback read 录制 筛选JSON 或 replace 录制 另一份录制");
        NSFileManager *manager = NSFileManager.defaultManager;
        NSURL *work = [NSURL fileURLWithPath:manager.currentDirectoryPath isDirectory:YES];
        NSURL *cache = [manager URLForDirectory:NSCachesDirectory inDomain:NSUserDomainMask appropriateForURL:nil create:NO error:NULL];
        NSString *prefix = [work.URLByResolvingSymlinksInPath.path stringByAppendingString:@"/"];
        require([prefix containsString:@"/.local/gfx-work/readback/run-"] &&
                [cache.URLByResolvingSymlinksInPath.path hasPrefix:prefix],@"缓存目录未限定在本次暂存区");
        NSString *mode = @(argv[1]);
        NSURL *source = [NSURL fileURLWithPath:@(argv[2])];
        NSDictionary *result;
        if ([mode isEqual:@"replace"]) {
            result = changeSource(source,[NSURL fileURLWithPath:@(argv[3])],work);
        } else {
            require([mode isEqual:@"read"],@"读取模式无效");
            NSData *data = [@(argv[3]) dataUsingEncoding:NSUTF8StringEncoding];
            NSDictionary *selection = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
            require([selection isKindOfClass:NSDictionary.class],@"筛选条件无效");
            result = readRecording(source,selection);
        }
        NSData *json = [NSJSONSerialization dataWithJSONObject:result options:0 error:NULL];
        require(json && fwrite(json.bytes,1,json.length,stdout) == json.length,@"输出回执失败");
    }
    return 0;
}
