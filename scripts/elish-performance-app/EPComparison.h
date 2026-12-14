#import <UIKit/UIKit.h>

@class EPRecording, EPLibraryFile;

NS_ASSUME_NONNULL_BEGIN

@interface EPComparison : UIViewController
- (instancetype)initWithRecording:(EPRecording *)recording;
- (instancetype)initWithCurrentFile:(EPLibraryFile *)current comparisonFile:(EPLibraryFile *)other;
@end

NS_ASSUME_NONNULL_END
