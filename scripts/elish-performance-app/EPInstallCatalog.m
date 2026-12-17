#import "EPInstallCatalog.h"

struct archive;
struct archive_entry;
extern struct archive *archive_read_new(void);
extern int archive_read_support_format_zip_seekable(struct archive *);
extern int archive_read_open_filename(struct archive *,const char *,size_t);
extern int archive_read_next_header(struct archive *,struct archive_entry **);
extern const char *archive_entry_pathname(struct archive_entry *);
extern int64_t archive_entry_size(struct archive_entry *);
extern ssize_t archive_read_data(struct archive *,void *,size_t);
extern int archive_read_free(struct archive *);

NSDictionary *EPInstallPackageInfo(NSURL *url) {
    struct archive *reader = archive_read_new();
    if (!reader) return nil;
    NSDictionary *info = nil;
    int status = archive_read_support_format_zip_seekable(reader);
    if (!status) status = archive_read_open_filename(reader,url.fileSystemRepresentation,65536);
    while (!status) {
        struct archive_entry *entry = NULL;
        status = archive_read_next_header(reader,&entry);
        if (status) break;
        const char *path = archive_entry_pathname(entry);
        if (!path || strncmp(path,"Payload/",8)) continue;
        NSArray<NSString *> *parts = [[NSString stringWithUTF8String:path] componentsSeparatedByString:@"/"];
        if (parts.count != 3 || ![parts[1] hasSuffix:@".app"] || ![parts[2] isEqual:@"Info.plist"]) continue;
        int64_t length = archive_entry_size(entry);
        if (info || length <= 0 || length > 4*1024*1024) break;
        NSMutableData *bytes = [NSMutableData dataWithLength:(NSUInteger)length];
        NSUInteger cursor = 0;
        while (cursor < bytes.length) {
            ssize_t n = archive_read_data(reader,(uint8_t *)bytes.mutableBytes+cursor,bytes.length-cursor);
            if (n <= 0) break;
            cursor += (NSUInteger)n;
        }
        if (cursor != bytes.length) break;
        id value = [NSPropertyListSerialization propertyListWithData:bytes options:NSPropertyListImmutable format:nil error:nil];
        if (![value isKindOfClass:NSDictionary.class] || ![value[@"CFBundlePackageType"] isEqual:@"APPL"]) break;
        info = value;
    }
    archive_read_free(reader);
    if (status != 1) return nil;
    for (NSString *key in @[@"CFBundleIdentifier",@"CFBundleVersion"]) {
        if (![info[key] isKindOfClass:NSString.class] || ![info[key] length]) return nil;
    }
    return info;
}

void EPFindStoreProduct(NSString *identifier,EPStoreLookup completion) {
    if (!identifier.length || identifier.length>255 ||
        [identifier rangeOfString:@"[^a-zA-Z0-9.-]" options:NSRegularExpressionSearch].location!=NSNotFound) {
        completion(nil,@"安装包中的应用标识无效。");
        return;
    }
    NSURLComponents *url = [NSURLComponents componentsWithString:@"https://itunes.apple.com/lookup"];
    url.queryItems = @[[NSURLQueryItem queryItemWithName:@"bundleId" value:identifier],
                       [NSURLQueryItem queryItemWithName:@"country" value:@"cn"],
                       [NSURLQueryItem queryItemWithName:@"entity" value:@"software"]];
    NSURLRequest *request = [NSURLRequest requestWithURL:url.URL cachePolicy:NSURLRequestReloadIgnoringLocalCacheData timeoutInterval:15];
    [[NSURLSession.sharedSession dataTaskWithRequest:request completionHandler:^(NSData *data,NSURLResponse *response,NSError *error) {
        if (error || ![response isKindOfClass:NSHTTPURLResponse.class] || ((NSHTTPURLResponse *)response).statusCode!=200) {
            completion(nil,error.localizedDescription ?: @"Apple 暂时无法提供应用信息。");
            return;
        }
        id reply = data.length ? [NSJSONSerialization JSONObjectWithData:data options:0 error:nil] : nil;
        NSArray *results = [reply isKindOfClass:NSDictionary.class] ? reply[@"results"] : nil;
        if (![results isKindOfClass:NSArray.class]) {
            completion(nil,@"无法读取 App Store 返回的应用信息。");
            return;
        }
        NSDictionary *app = results.firstObject;
        if (results.count!=1 || ![app isKindOfClass:NSDictionary.class] || ![app[@"bundleId"] isEqual:identifier]) {
            completion(nil,@"中国大陆 App Store 未找到与安装包标识匹配的应用。");
            return;
        }
        NSNumber *track = app[@"trackId"];
        if (![track isKindOfClass:NSNumber.class] || track.longLongValue<=0 ||
            CFGetTypeID((__bridge CFTypeRef)track)==CFBooleanGetTypeID() || ![track isEqual:@(track.longLongValue)]) {
            completion(nil,@"应用页面编号无效。");
            return;
        }
        NSString *address = [NSString stringWithFormat:@"https://apps.apple.com/cn/app/id%lld",track.longLongValue];
        completion([NSURL URLWithString:address],@"请在 App Store 查看应用详情与下载状态。");
    }] resume];
}
