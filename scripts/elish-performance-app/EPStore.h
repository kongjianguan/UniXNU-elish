#import <Foundation/Foundation.h>

#ifdef __cplusplus
extern "C" {
#endif
extern NSString *const EPRecordFileExtension;
extern NSString *const EPRule;
uint64_t EPUptime(void);
BOOL EPValidSample(id row);
NSString *EPSource(NSDictionary *row);
BOOL EPSplit(NSDictionary *previous, NSDictionary *row);
NSDictionary *EPPoint(NSDictionary *row, uint64_t start, uint64_t boundary, NSUInteger segment);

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
@property (nonatomic, readonly) NSDictionary *header, *footer, *summary;
@property (nonatomic, readonly) NSString *failure;
@property (nonatomic, readonly) NSUInteger pages, page;
@property (nonatomic, readonly) NSArray<NSDictionary *> *points, *events;
- (instancetype)initWithURL:(NSURL *)url;
- (EPRecording *)readPage:(NSUInteger)page;
- (NSDictionary *)sampleAt:(NSDictionary *)point;
@end
