#import "EP.h"

@interface EPGlass : UIView
@property(nonatomic) BOOL fixedBackground;
- (void)setScrolling:(BOOL)scrolling;
@end

@interface EPSectionPicker : EPGlass
@property(nonatomic) NSInteger selected;
@property(nonatomic,copy) void (^changed)(NSInteger index);
@end
