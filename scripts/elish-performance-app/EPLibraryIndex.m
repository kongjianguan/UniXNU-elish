#import "EPLibraryIndex.h"
#import "EP.h"
#import <sys/stat.h>

NSString *EPLibraryDateSearchText(NSDate *date) {
    if (!date) return @"";
    NSCalendar *calendar = [NSCalendar calendarWithIdentifier:NSCalendarIdentifierGregorian];
    NSDateComponents *parts = [calendar components:NSCalendarUnitYear|NSCalendarUnitMonth|NSCalendarUnitDay fromDate:date];
    long year = parts.year, month = parts.month, day = parts.day;
    NSString *local = [NSDateFormatter localizedStringFromDate:date dateStyle:NSDateFormatterMediumStyle timeStyle:NSDateFormatterMediumStyle];
    NSString *padded = [NSString stringWithFormat:@"%04ld-%02ld-%02ld",year,month,day];
    NSString *shortDate = [NSString stringWithFormat:@"%ld-%ld-%ld",year,month,day];
    NSString *chinese = [NSString stringWithFormat:@"%ld年%ld月%ld日",year,month,day];
    return [@[local,padded,shortDate,chinese,
              [padded stringByReplacingOccurrencesOfString:@"-" withString:@"/"],
              [shortDate stringByReplacingOccurrencesOfString:@"-" withString:@"/"],
              [padded stringByReplacingOccurrencesOfString:@"-" withString:@""]] componentsJoinedByString:@"\n"];
}

@implementation EPLibrarySummary
+ (NSString *)noteKeyForRecording:(EPRecording *)recording {
    NSString *digest = recording.footer[@"sha256"];
    if (digest.length) return [@"recording.note." stringByAppendingString:digest];
    NSDictionary *session = recording.header[@"session"];
    if (![session[@"id"] isKindOfClass:NSString.class] || ![session[@"id"] length]) return nil;
    return [NSString stringWithFormat:@"recording.interrupted.%@.%@",session[@"id"],session[@"started_utc"]];
}
- (instancetype)initWithRecording:(EPRecording *)recording error:(NSString *)error {
    if (!(self = [super init])) return nil;
    _failure = error ?: recording.failure;
    if (_failure) return self;
    NSDictionary *session = recording.header[@"session"];
    _startedUTC = session[@"started_utc"];
    NSISO8601DateFormatter *parser = [NSISO8601DateFormatter new];
    if ([_startedUTC containsString:@"."]) parser.formatOptions |= NSISO8601DateFormatWithFractionalSeconds;
    _started = [parser dateFromString:_startedUTC];
    _durationUS = recording.summary[@"duration_us"];
    NSString *duration = EPDuration(_durationUS.doubleValue/1e6);
    _duration = recording.footer ? duration : [@"中断 · 已记录 " stringByAppendingString:duration];
    NSMutableArray *device = [NSMutableArray array];
    for (NSString *key in @[@"machine",@"system_version"]) {
        id value = recording.header[@"device"][key];
        if ([value isKindOfClass:NSString.class] && [value length]) [device addObject:value];
    }
    _device = [device componentsJoinedByString:@" · "];
    NSMutableDictionary *apps = [NSMutableDictionary dictionary];
    NSMutableOrderedSet<NSString *> *terms = [NSMutableOrderedSet orderedSetWithObject:EPLibraryDateSearchText(_started)];
    NSString *firstApp = nil;
    for (NSDictionary *target in recording.targets) {
        NSString *bundle = target[@"bundle"], *process = target[@"process"];
        if (bundle.length) [terms addObject:bundle];
        if (process.length) [terms addObject:process];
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
    if (apps[@"unknown"]) [terms addObject:apps[@"unknown"]];
    _searchText = [terms.array componentsJoinedByString:@"\n"];
    _appKey = firstApp ?: [_apps keysSortedByValueUsingSelector:@selector(localizedStandardCompare:)].firstObject;
    if (_appKey) _appTitle = _apps[_appKey];
    _noteKey = [EPLibrarySummary noteKeyForRecording:recording];
    NSMutableArray *readings = [NSMutableArray array];
    for (NSString *source in @[@"app",@"screen",@"compositor"]) {
        NSDictionary *stat = recording.summary[@"frames"][source];
        if (!EPHas(stat,@"fps")) continue;
        [readings addObject:[NSString stringWithFormat:@"%@ %@",EPSource(@{@"fps_source":source}),EPMetric(stat,@"fps",1,@" FPS")]];
    }
    NSNumber *net = recording.summary[@"mean_battery_mw"];
    if (net) [readings addObject:[NSString stringWithFormat:@"整机净功率 %+.2f W",net.doubleValue/1000]];
    _readings = [readings componentsJoinedByString:@"    "];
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
    // 文件提供程序更新元数据会改变 ctime。录制内容另外由结束行的 SHA-256 校验。
    _revision = [NSString stringWithFormat:@"%@/%@/%@/%@/%@/%@",@(info.st_dev),@(info.st_ino),
        @(info.st_size),@(info.st_mtimespec.tv_sec),@(info.st_mtimespec.tv_nsec),url.lastPathComponent];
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
- (BOOL)matchesQuery:(NSString *)query {
    if (!query.length || [_summary.searchText localizedStandardContainsString:query]) return YES;
    NSString *note = [NSUserDefaults.standardUserDefaults stringForKey:self.noteKey];
    return [note localizedStandardContainsString:query];
}
- (NSComparisonResult)compareFile:(EPLibraryFile *)other by:(EPLibrarySort)sort ascending:(BOOL)ascending {
    NSComparisonResult order;
    if (sort == EPLibrarySortSize) {
        order = _bytes == other.bytes ? NSOrderedSame : _bytes < other.bytes ? NSOrderedAscending : NSOrderedDescending;
    } else {
        id left = sort == EPLibrarySortStart ? (id)_summary.started : _summary.durationUS;
        id right = sort == EPLibrarySortStart ? (id)other.summary.started : other.summary.durationUS;
        if (!left && right) return NSOrderedDescending;
        if (left && !right) return NSOrderedAscending;
        order = left ? [left compare:right] : NSOrderedSame;
    }
    if (order != NSOrderedSame) return ascending ? order : (NSComparisonResult)-order;
    order = [other.modified compare:_modified];
    return order == NSOrderedSame ? [_url.lastPathComponent compare:other.url.lastPathComponent] : order;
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
