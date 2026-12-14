#import "EP.h"

@interface EPReplayStats : UIView
@property(nonatomic,copy) void (^locate)(NSString *metric, NSUInteger index);
- (void)updateRecording:(EPRecording *)recording;
@end

@interface EPReplayDistribution : UIStackView
@property(nonatomic,copy) void (^selectRange)(NSArray<NSDictionary *> *events, NSUInteger longest);
- (void)updateEvents:(NSArray<NSDictionary *> *)events;
@end
