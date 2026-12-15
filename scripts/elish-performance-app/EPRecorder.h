#import "EPStore.h"

NS_ASSUME_NONNULL_BEGIN

typedef BOOL (^EPSelectedSampleHandler)(NSDictionary *sample, uint64_t relativeUS, NSUInteger segment);

@interface EPRecording (Reading)
- (instancetype)initWithURL:(NSURL *)url selection:(NSDictionary *)selection
                       task:(nullable NSOperation *)task
             selectedSample:(nullable EPSelectedSampleHandler)handler;
- (EPRecording *)recordingWithSelection:(NSDictionary *)selection;
- (BOOL)hasSameSourceAs:(EPRecording *)recording;
@end

NS_ASSUME_NONNULL_END
