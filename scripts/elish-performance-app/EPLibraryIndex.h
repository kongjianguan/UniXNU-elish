#import <Foundation/Foundation.h>

@class EPRecording;

typedef NS_ENUM(NSInteger, EPLibrarySort) {
    EPLibrarySortStart, EPLibrarySortDuration, EPLibrarySortSize
};

NSString *EPLibraryDateSearchText(NSDate *date);

@interface EPLibrarySummary : NSObject
@property(nonatomic,readonly) NSDictionary<NSString *,NSString *> *apps;
@property(nonatomic,readonly) NSString *startedUTC, *device, *duration, *appTitle, *noteKey, *failure;
@property(nonatomic,readonly) NSDate *started;
@property(nonatomic,readonly) NSNumber *durationUS;
@property(nonatomic,readonly) NSString *searchText;
@property(nonatomic,readonly) NSString *appKey, *readings;
+ (NSString *)noteKeyForRecording:(EPRecording *)recording;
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
- (BOOL)matchesQuery:(NSString *)query;
- (NSComparisonResult)compareFile:(EPLibraryFile *)other by:(EPLibrarySort)sort ascending:(BOOL)ascending;
- (EPLibrarySummary *)readSummary;
+ (void)cacheRecording:(EPRecording *)recording forFile:(EPLibraryFile *)file;
@end
