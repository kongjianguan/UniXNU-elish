#import <Foundation/Foundation.h>

#ifdef __cplusplus
extern "C" {
#endif
extern NSString *const EPRecordFileExtension;
extern NSString *const EPRule;
uint64_t EPUptime(void);
BOOL EPValidSample(id row);
NSString *EPSource(NSDictionary *row);
NSString *EPForegroundChange(NSDictionary *previous, NSDictionary *point);
BOOL EPSplit(NSDictionary *previous, NSDictionary *row);
NSNumber *EPGPULoad(uint64_t ticks, uint64_t span);
NSArray *EPFramePairs(NSDictionary *row, NSString *source);
BOOL EPValidInterval(NSArray *pair, uint64_t boundary, uint64_t time);
NSDictionary *EPPoint(NSDictionary *row, NSDictionary *previous, uint64_t start,
                      uint64_t boundary, NSUInteger segment, NSDictionary *selection);

#ifdef __cplusplus
}
#endif

@interface EPRecorder : NSObject
@property (nonatomic, readonly) NSURL *url;
@property (nonatomic, readonly) uint64_t started, count, lost, bytes;
@property (nonatomic, readonly) NSString *failure;
- (instancetype)initAt:(NSURL *)directory device:(NSDictionary *)device;
- (void)append:(NSDictionary *)sample;
- (void)mark:(NSString *)reason lost:(uint64_t)lost next:(uint64_t)next;
- (void)finish;
@end

@interface EPRecording : NSObject
@property (nonatomic, readonly) NSURL *url;
@property (nonatomic, readonly) NSDictionary *header, *footer, *summary, *selection;
@property (nonatomic, readonly) NSString *failure;
@property (nonatomic, readonly) NSUInteger pages, page;
@property (nonatomic, readonly) NSArray<NSDictionary *> *points, *events, *targetEvents, *recoveries, *targets;
@property (nonatomic, readonly) NSArray<NSDictionary *> *foregroundEvents;
- (instancetype)initWithURL:(NSURL *)url;
- (instancetype)initWithURL:(NSURL *)url selection:(NSDictionary *)selection;
- (EPRecording *)readPage:(NSUInteger)page;
- (NSDictionary *)sampleAt:(NSDictionary *)point;
- (NSURL *)exportCSV:(NSError **)error;
@end
