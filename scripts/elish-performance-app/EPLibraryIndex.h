#import <Foundation/Foundation.h>

@class EPRecording;

@interface EPLibrarySummary : NSObject
@property(nonatomic,readonly) NSDictionary<NSString *,NSString *> *apps;
@property(nonatomic,readonly) NSString *startedUTC, *device, *duration, *appTitle, *noteKey, *failure;
@end

@interface EPLibraryFile : NSObject
@property(nonatomic,readonly) NSURL *url;
@property(nonatomic,readonly) NSString *revision, *serviceID;
@property(nonatomic,readonly) NSString *noteKey;
@property(nonatomic,readonly) NSDate *modified;
@property(nonatomic,readonly) unsigned long long bytes;
@property(nonatomic,strong) EPLibrarySummary *summary;
- (instancetype)initWithURL:(NSURL *)url;
+ (NSArray<EPLibraryFile *> *)filesExcept:(NSString *)active error:(NSError **)error;
- (BOOL)isCurrent;
- (EPLibrarySummary *)readSummary;
+ (void)cacheRecording:(EPRecording *)recording forFile:(EPLibraryFile *)file;
@end
