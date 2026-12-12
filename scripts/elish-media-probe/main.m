#import <UIKit/UIKit.h>
#import "Playback.h"

@interface ProbeController : UIViewController
@property(nonatomic, strong) UILabel *info;
@property(nonatomic, strong) UIView *stripe;
@property(nonatomic, strong) CADisplayLink *link;
@property(nonatomic, strong) AVSampleBufferDisplayLayer *video;
@property(nonatomic, strong) UIStackView *buttons;
@property(nonatomic, strong) UIButton *play;
@end

@implementation ProbeController
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = [UIColor colorWithRed:0.04 green:0.09 blue:0.14 alpha:1];
    self.info = [UILabel new];
    self.info.numberOfLines = 0;
    self.info.textColor = UIColor.whiteColor;
    self.info.font = [UIFont monospacedSystemFontOfSize:13 weight:UIFontWeightMedium];
    self.info.text = [NSString stringWithFormat:@"Elish   /   CADisplayLink   %ld Hz\nVideoToolbox   /   AVC and HEVC   /   36 frames each", (long)UIScreen.mainScreen.maximumFramesPerSecond];
    [self.view addSubview:self.info];
    self.video = [AVSampleBufferDisplayLayer layer];
    self.video.videoGravity = AVLayerVideoGravityResizeAspect;
    [self.view.layer addSublayer:self.video];
    self.stripe = [UIView new];
    self.stripe.backgroundColor = [UIColor colorWithRed:0.1 green:0.86 blue:0.7 alpha:1];
    [self.view addSubview:self.stripe];
    self.buttons = [UIStackView new];
    self.buttons.distribution = UIStackViewDistributionFillEqually;
    self.buttons.spacing = 16;
    [self.view addSubview:self.buttons];
    [self button:@"Rotate" action:@selector(rotate)];
    [self button:@"Motion" action:@selector(motion)];
    self.play = [self button:@"Decode" action:@selector(decode)];
    self.link = [CADisplayLink displayLinkWithTarget:self selector:@selector(tick:)];
    self.link.preferredFrameRateRange = CAFrameRateRangeMake(120, 120, 120);
    [self.link addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
}
- (UIButton *)button:(NSString *)name action:(SEL)action {
    UIButton *b = [UIButton buttonWithType:UIButtonTypeSystem];
    UIButtonConfiguration *config = [UIButtonConfiguration tintedButtonConfiguration];
    config.title = name;
    config.baseForegroundColor = UIColor.whiteColor;
    b.configuration = config;
    [b addTarget:self action:action forControlEvents:UIControlEventTouchUpInside];
    [self.buttons addArrangedSubview:b];
    return b;
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    CGSize size = self.view.bounds.size;
    self.buttons.frame = CGRectMake(32, 54, size.width-64, 56);
    self.info.frame = CGRectMake(32, 116, size.width-64, 300);
    self.video.frame = CGRectMake(32, 420, size.width-64, size.height-520);
    self.stripe.bounds = CGRectMake(0, 0, 44, 48);
}
- (void)tick:(CADisplayLink *)link {
    CGSize size = self.view.bounds.size;
    self.stripe.center = CGPointMake(32 + (size.width-64) * (0.5 + 0.5*sin(link.targetTimestamp * M_PI)), size.height - 60);
}
- (void)motion {
    self.link.paused = !self.link.paused;
}
- (void)rotate {
    UIWindowScene *scene = self.view.window.windowScene;
    UIInterfaceOrientationMask mask = UIInterfaceOrientationIsPortrait(scene.interfaceOrientation) ?
        UIInterfaceOrientationMaskLandscapeRight : UIInterfaceOrientationMaskPortrait;
    [scene requestGeometryUpdateWithPreferences:[[UIWindowSceneGeometryPreferencesIOS alloc] initWithInterfaceOrientations:mask]
                                  errorHandler:^(NSError *error) { self.info.text = error.description; }];
}
- (void)decode {
    self.play.enabled = NO;
    self.link.paused = YES;
    self.info.text = @"VideoToolbox   /   requested mode, hardware property, app CPU time and system load\n";
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        for (NSString *clip in @[@"avc-1080", @"avc-2160", @"hevc-1080", @"hevc-2160"]) {
            NSURL *url = [NSBundle.mainBundle URLForResource:clip withExtension:@"mp4"];
            NSDictionary *pair = comparePlayback(url, self.video);
            NSMutableString *lines = [NSMutableString string];
            for (NSString *mode in @[@"hardwareRequest", @"softwareRequest"]) {
                NSDictionary *r = pair[mode];
                [lines appendFormat:@"%@ %@ ", clip, [mode isEqualToString:@"hardwareRequest"] ? @"HW" : @"SW"];
                if (r[@"error"]) [lines appendFormat:@"%@\n", r[@"error"]];
                else [lines appendFormat:@"hw=%@ %@/%@ %@x%@ vt=%@ out=%@ layer=%@ app=%.1fms system=%.2f%%\n",
                      r[@"hardware"], r[@"frames"], r[@"submitted"], r[@"width"], r[@"height"], r[@"vt"], r[@"output"],
                      r[@"layer"], [r[@"appCpuMs"] doubleValue], [r[@"systemBusyPercent"] doubleValue]];
            }
            id reduction = pair[@"systemCpuReductionPercent"];
            if (reduction == NSNull.null) [lines appendString:@"CPU comparison unavailable\n"];
            else [lines appendFormat:@"System CPU reduction %.1f%%    %@\n", [reduction doubleValue],
                  [pair[@"systemCpuHalved"] boolValue] ? @"PASS" : @"FAIL"];
            dispatch_sync(dispatch_get_main_queue(), ^{ self.info.text = [self.info.text stringByAppendingString:lines]; });
        }
        dispatch_async(dispatch_get_main_queue(), ^{ self.play.enabled = YES; });
    });
}
@end

@interface ProbeScene : UIResponder <UIWindowSceneDelegate>
@property(nonatomic, strong) UIWindow *window;
@end
@implementation ProbeScene
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    (void)session;
    (void)options;
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    self.window.rootViewController = [ProbeController new];
    [self.window makeKeyAndVisible];
}
@end

@interface ProbeApp : UIResponder <UIApplicationDelegate>
@end
@implementation ProbeApp
@end

int main(int argc, char **argv) {
    @autoreleasepool { return UIApplicationMain(argc, argv, nil, NSStringFromClass(ProbeApp.class)); }
}
