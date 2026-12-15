#import "EP.h"

NS_ASSUME_NONNULL_BEGIN

@interface EPReplayStats : UIView
@property(nonatomic,copy,nullable) void (^locate)(NSString *metric, NSUInteger index);
@property(nonatomic,copy,nullable) void (^locatePage)(NSString *metric, NSUInteger page, NSUInteger index);
- (void)updateRecording:(EPRecording *)recording;
@end

@interface EPReplayDistribution : UIStackView
@property(nonatomic,copy,nullable) void (^selectRange)(NSArray<NSDictionary *> *events, NSUInteger longest);
- (void)updateEvents:(NSArray<NSDictionary *> *)events;
@end

NS_ASSUME_NONNULL_END
