#import "EPLibraryIndex.h"
#import "EP.h"
#import <sys/stat.h>

@implementation EPLibrarySummary
- (instancetype)initWithRecording:(EPRecording *)recording error:(NSString *)error {
    if (!(self = [super init])) return nil;
    _failure = error ?: recording.failure;
    if (_failure) return self;
    NSDictionary *session = recording.header[@"session"];
    _startedUTC = session[@"started_utc"];
    NSString *duration = EPDuration([recording.summary[@"duration_us"] doubleValue]/1e6);
    _duration = recording.footer ? duration : [@"中断 · 已记录 " stringByAppendingString:duration];
    NSMutableArray *device = [NSMutableArray array];
    for (NSString *key in @[@"machine",@"system_version"]) {
        id value = recording.header[@"device"][key];
        if ([value isKindOfClass:NSString.class] && [value length]) [device addObject:value];
    }
    _device = [device componentsJoinedByString:@" · "];
    NSMutableDictionary *apps = [NSMutableDictionary dictionary];
    NSString *firstApp = nil;
    for (NSDictionary *target in recording.targets) {
        NSString *bundle = target[@"bundle"], *process = target[@"process"];
        if (bundle.length) {
            NSString *key = [@"bundle:" stringByAppendingString:bundle];
            if (!firstApp) firstApp = key;
            if (process.length || !apps[key]) apps[key] = process.length ? process : bundle;
        } else if (process.length) {
            apps[[@"process:" stringByAppendingString:process]] = process;
        } else {
            apps[@"unknown"] = @"前台未知";
        }
    }
    _apps = apps.copy;
    _appTitle = firstApp ? _apps[firstApp] : [_apps.allValues sortedArrayUsingSelector:@selector(localizedStandardCompare:)].firstObject;
    NSString *digest = recording.footer[@"sha256"];
    if (digest.length) _noteKey = [@"recording.note." stringByAppendingString:digest];
    else if ([session[@"id"] isKindOfClass:NSString.class] && [session[@"id"] length])
        _noteKey = [NSString stringWithFormat:@"recording.interrupted.%@.%@",session[@"id"],_startedUTC];
    return self;
}
@end

static NSCache<NSString *,EPLibrarySummary *> *summaryCache(void) {
    static NSCache *cache;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        cache = [NSCache new];
        cache.countLimit = 256;
        cache.totalCostLimit = 8192;
    });
    return cache;
}

@implementation EPLibraryFile
- (instancetype)initWithURL:(NSURL *)url {
    if (!(self = [super init])) return nil;
    struct stat info;
    if (lstat(url.fileSystemRepresentation,&info) || !S_ISREG(info.st_mode)) return nil;
    _url = url;
    _bytes = info.st_size;
    _modified = [NSDate dateWithTimeIntervalSince1970:info.st_mtimespec.tv_sec + info.st_mtimespec.tv_nsec/1e9];
    _revision = [NSString stringWithFormat:@"%@/%@/%@/%@/%@/%@/%@/%@",@(info.st_dev),@(info.st_ino),
        @(info.st_size),@(info.st_mtimespec.tv_sec),@(info.st_mtimespec.tv_nsec),
        @(info.st_ctimespec.tv_sec),@(info.st_ctimespec.tv_nsec),url.lastPathComponent];
    NSString *name = url.lastPathComponent.stringByDeletingPathExtension;
    if ([name hasPrefix:@"Performance-"] && name.length > 37 && [name characterAtIndex:name.length-37] == '-') {
        NSString *suffix = [name substringFromIndex:name.length-36];
        _serviceID = [[NSUUID alloc] initWithUUIDString:suffix].UUIDString;
    }
    _summary = [summaryCache() objectForKey:_revision];
    return self;
}
+ (NSArray<EPLibraryFile *> *)filesExcept:(NSString *)active error:(NSError **)error {
    NSFileManager *manager = NSFileManager.defaultManager;
    NSURL *directory = EPDirectory();
    if (![manager createDirectoryAtURL:directory withIntermediateDirectories:YES attributes:nil error:error]) return nil;
    NSArray *urls = [manager contentsOfDirectoryAtURL:directory includingPropertiesForKeys:@[]
                                              options:NSDirectoryEnumerationSkipsHiddenFiles error:error];
    if (!urls) return nil;
    NSMutableArray *files = [NSMutableArray array];
    for (NSURL *url in urls) @autoreleasepool {
        if (![url.pathExtension.lowercaseString isEqual:EPRecordFileExtension] ||
            [url.lastPathComponent isEqual:active] || [url.lastPathComponent.stringByDeletingPathExtension isEqual:active]) continue;
        EPLibraryFile *file = [[self alloc] initWithURL:url];
        if (file && ![file.serviceID isEqual:active]) [files addObject:file];
    }
    return [files sortedArrayUsingComparator:^NSComparisonResult(EPLibraryFile *a, EPLibraryFile *b) {
        NSComparisonResult order = [b.modified compare:a.modified];
        return order == NSOrderedSame ? [b.url.lastPathComponent compare:a.url.lastPathComponent] : order;
    }];
}
- (BOOL)isCurrent {
    EPLibraryFile *current = [[EPLibraryFile alloc] initWithURL:_url];
    return [current.revision isEqual:_revision];
}
- (NSString *)noteKey {
    return _summary.noteKey ?: [@"recording.file." stringByAppendingString:_revision];
}
- (EPLibrarySummary *)readSummary {
    EPLibrarySummary *cached = [summaryCache() objectForKey:_revision];
    if (cached) return cached;
    NSFileCoordinator *coordinator = [[NSFileCoordinator alloc] initWithFilePresenter:nil];
    __block EPLibrarySummary *summary = nil;
    NSError *error = nil;
    [coordinator coordinateReadingItemAtURL:_url options:0 error:&error byAccessor:^(NSURL *source) {
        if (![self isCurrent]) return;
        EPRecording *recording = [[EPRecording alloc] initWithURL:source];
        if (![self isCurrent]) return;
        summary = [[EPLibrarySummary alloc] initWithRecording:recording error:nil];
        if (!summary.failure) [summaryCache() setObject:summary forKey:self.revision cost:1+summary.apps.count];
    }];
    return summary ?: [[EPLibrarySummary alloc] initWithRecording:nil error:error.localizedDescription ?: @"文件已变化，请刷新"];
}
+ (void)cacheRecording:(EPRecording *)recording forFile:(EPLibraryFile *)file {
    if (recording.failure || !file.isCurrent) return;
    EPLibrarySummary *summary = [[EPLibrarySummary alloc] initWithRecording:recording error:nil];
    [summaryCache() setObject:summary forKey:file.revision cost:1+summary.apps.count];
}
@end
