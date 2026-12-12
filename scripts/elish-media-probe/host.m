#import "Playback.h"

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    @autoreleasepool {
        NSURL *folder = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]] isDirectory:YES];
        AVSampleBufferDisplayLayer *layer = [AVSampleBufferDisplayLayer layer];
        NSMutableDictionary *results = [NSMutableDictionary dictionary];
        BOOL decoded = YES;
        for (NSString *name in @[@"avc-1080", @"avc-2160", @"hevc-1080", @"hevc-2160"]) @autoreleasepool {
            NSURL *url = [folder URLByAppendingPathComponent:[name stringByAppendingString:@".mp4"]];
            NSDictionary *pair = comparePlayback(url, layer);
            results[name] = pair;
            decoded &= [pair[@"valid"] boolValue];
        }
        NSDictionary *output = @{@"platform": @"macOS", @"clips": results, @"decoded": @(decoded)};
        NSData *json = [NSJSONSerialization dataWithJSONObject:output options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys error:NULL];
        if (!json || fwrite(json.bytes, 1, json.length, stdout) != json.length) return 2;
        putchar('\n');
        return decoded ? 0 : 1;
    }
}
