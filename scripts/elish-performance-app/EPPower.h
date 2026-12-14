#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

@class EPRecording;

@interface EPPowerController : UIViewController
- (instancetype)initWithRecording:(EPRecording *)recording;
- (void)updateSample:(NSDictionary *)sample;
@end

NS_ASSUME_NONNULL_END
