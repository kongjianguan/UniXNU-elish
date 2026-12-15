#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#import <Foundation/Foundation.h>

#import "EPStore.h"

NS_ASSUME_NONNULL_BEGIN


@interface EPTheme : NSObject
+ (UIColor *)background;
+ (UIColor *)card;
+ (UIColor *)cardAlt;
+ (UIColor *)accent;
+ (UIColor *)orange;
+ (UIColor *)text;
+ (UIColor *)subtext;
+ (UIColor *)faint;
+ (UIColor *)good;
+ (UIColor *)warn;
+ (UIColor *)bad;
+ (UIColor *)divider;
+ (UIFont *)font:(CGFloat)size weight:(UIFontWeight)weight;
+ (UIFont *)mono:(CGFloat)size weight:(UIFontWeight)weight;
@end

BOOL EPHas(NSDictionary *dict, NSString *key);
double EPNumber(NSDictionary *dict, NSString *key, double fallback);
NSString *EPMetric(NSDictionary *dict, NSString *key, int decimals, NSString *unit);
NSString *EPMetricInt(NSDictionary *dict, NSString *key, NSString *unit);
NSString *EPReading(NSDictionary *dict, NSString *key, NSString *unit);
NSString *EPCyclesReason(NSDictionary *sample, NSString * _Nullable reason);
NSString *EPDuration(double seconds);
NSString *EPBytes(unsigned long long bytes);
NSString *EPMemoryPressure(NSDictionary *sample);
NSURL *EPDirectory(void);
NSString *EPDetails(NSDictionary *sample, NSDictionary *point);
NSString *EPLiveDetails(NSDictionary *sample);
NSString *EPForeground(NSDictionary *sample);
NSDictionary<NSString *, NSDictionary *> *EPReplayPageStatistics(EPRecording *recording);
@interface EPClient : NSObject
@property (nonatomic, copy) void (^update)(NSDictionary *state);
- (void)setInterval:(double)interval;
- (void)setEnabled:(BOOL)enabled;
- (void)setProcessesVisible:(BOOL)visible;
- (void)record:(BOOL)record minutes:(NSInteger)minutes;
- (void)setOverlayEnabled:(BOOL)enabled;
- (void)configureHUD:(NSDictionary *)options;
+ (nullable NSDictionary *)processDetail:(NSDictionary *)row error:(NSError **)error;
+ (nullable NSArray *)catalog:(NSError **)error;
+ (NSURL * _Nullable)retrieve:(NSDictionary *)item error:(NSError **)error;
@end

@interface EPOverview : UIView
@property(nonatomic, copy) void (^showMetric)(NSString *metric);
@property(nonatomic, copy) void (^showProcesses)(NSDictionary * _Nullable row);
- (void)updateSample:(NSDictionary *)sample series:(NSArray *)series history:(NSArray *)history processes:(NSArray *)processes;
@end

UIImage *EPProcessIcon(NSDictionary *row);
@interface EPProcessList : UIView
@property(nonatomic, readonly) UITableView *table;
@property(nonatomic, copy) void (^presentDetail)(UIViewController *detail);
- (void)updateProcesses:(NSArray *)rows error:(NSString *)error;
- (void)focusProcess:(NSDictionary *)row;
@end

@interface EPLineChart : UIView
@property (nonatomic, strong) NSArray<NSDictionary *> *points;
@property (nonatomic, strong) UIColor *tint;
@property (nonatomic, copy) NSString *unit;
@property (nonatomic, copy) NSString *emptyText;
@property (nonatomic, copy) NSString *metric;
@property (nonatomic, copy) NSString *eventKey;
@property (nonatomic) NSInteger cursor;
@property (nonatomic, copy, nullable) void (^inspect)(NSUInteger index);
@end

@interface EPCard : UIView
@property (nonatomic, strong, readonly) UILabel *titleLabel;
@property (nonatomic, strong, readonly) UIView *contentView;
- (instancetype)initWithTitle:(nullable NSString *)title;
@end

@interface EPStatTile : UIView
@property (nonatomic, strong, readonly) UILabel *valueLabel;
@property (nonatomic, strong, readonly) UILabel *captionLabel;
@property (nonatomic, strong, readonly) UILabel *detailLabel;
- (instancetype)initWithCaption:(NSString *)caption;
- (void)setValue:(NSString *)value detail:(nullable NSString *)detail tint:(UIColor *)tint;
@end

@interface EPDiagnostics : UIViewController
@end

NS_ASSUME_NONNULL_END
