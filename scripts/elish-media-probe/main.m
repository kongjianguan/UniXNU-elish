#import <UIKit/UIKit.h>
#import <AVFoundation/AVFoundation.h>
#import <VideoToolbox/VideoToolbox.h>
#import <sys/resource.h>
#import <mach/mach.h>

static double cpuSeconds(void) {
    struct rusage usage;
    if (getrusage(RUSAGE_SELF, &usage)) abort();
    return usage.ru_utime.tv_sec + usage.ru_stime.tv_sec +
        1e-6 * (usage.ru_utime.tv_usec + usage.ru_stime.tv_usec);
}

static BOOL cpuLoad(host_cpu_load_info_data_t *load) {
    mach_msg_type_number_t size = HOST_CPU_LOAD_INFO_COUNT;
    mach_port_t host = mach_host_self();
    kern_return_t result = host_statistics(host, HOST_CPU_LOAD_INFO, (host_info_t)load, &size);
    mach_port_deallocate(mach_task_self(), host);
    return result == KERN_SUCCESS && size == HOST_CPU_LOAD_INFO_COUNT;
}

typedef struct {
    double first;
    __unsafe_unretained AVSampleBufferDisplayLayer *layer;
    OSStatus failure;
    int frames;
    size_t width, height;
} Playback;

static void outputFrame(void *context, void *ref, OSStatus status, VTDecodeInfoFlags flags,
                        CVImageBufferRef image, CMTime pts, CMTime duration) {
    (void)ref;
    Playback *play = context;
    if (play->failure) return;
    if (status || !image || (flags & kVTDecodeInfo_FrameDropped)) {
        play->failure = status ?: kVTVideoDecoderBadDataErr;
        return;
    }
    if (!play->frames) play->first = CACurrentMediaTime();
    play->width = CVPixelBufferGetWidth(image);
    play->height = CVPixelBufferGetHeight(image);
    CMVideoFormatDescriptionRef format = NULL;
    CMSampleBufferRef sample = NULL;
    CMSampleTimingInfo timing = {duration, pts, kCMTimeInvalid};
    status = CMVideoFormatDescriptionCreateForImageBuffer(NULL, image, &format);
    if (!status) status = CMSampleBufferCreateReadyWithImageBuffer(NULL, image, format, &timing, &sample);
    if (format) CFRelease(format);
    if (status) {
        play->failure = status;
        return;
    }
    CFArrayRef attrs = CMSampleBufferGetSampleAttachmentsArray(sample, true);
    CFDictionarySetValue((CFMutableDictionaryRef)CFArrayGetValueAtIndex(attrs, 0), kCMSampleAttachmentKey_DisplayImmediately, kCFBooleanTrue);
    [play->layer enqueueSampleBuffer:sample];
    CFRelease(sample);
    play->frames++;
}

static NSString *playMovie(NSString *name, BOOL hardware, AVSampleBufferDisplayLayer *layer) {
    NSURL *url = [NSBundle.mainBundle URLForResource:name withExtension:@"mp4"];
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:url options:nil];
    AVAssetTrack *track = [asset tracksWithMediaType:AVMediaTypeVideo].firstObject;
    if (!track) return @"No video track";
    NSError *error = nil;
    AVAssetReader *reader = [AVAssetReader assetReaderWithAsset:asset error:&error];
    if (!reader) return error.description;
    AVAssetReaderTrackOutput *output = [AVAssetReaderTrackOutput assetReaderTrackOutputWithTrack:track outputSettings:nil];
    output.alwaysCopiesSampleData = NO;
    [reader addOutput:output];
    if (![reader startReading]) return reader.error.description;
    NSDictionary *options = hardware ? @{(__bridge NSString *)kVTVideoDecoderSpecification_RequireHardwareAcceleratedVideoDecoder: @YES}
                                     : @{(__bridge NSString *)kVTVideoDecoderSpecification_EnableHardwareAcceleratedVideoDecoder: @NO};
    NSDictionary *pixels = @{(__bridge NSString *)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange),
                            (__bridge NSString *)kCVPixelBufferIOSurfacePropertiesKey: @{}};
    Playback play = {.layer = layer};
    VTDecompressionOutputCallbackRecord cb = {outputFrame, &play};
    VTDecompressionSessionRef session = NULL;
    OSStatus status = VTDecompressionSessionCreate(NULL, (__bridge CMFormatDescriptionRef)track.formatDescriptions.firstObject,
                                                 (__bridge CFDictionaryRef)options, (__bridge CFDictionaryRef)pixels, &cb, &session);
    if (status) return [NSString stringWithFormat:@"create=%d", (int)status];
    [layer flush];
    int submitted = 0, markers = 0;
    host_cpu_load_info_data_t before = {}, after = {};
    BOOL validLoad = cpuLoad(&before);
    const double cpu = cpuSeconds(), start = CACurrentMediaTime();
    while (!status && !play.failure) {
        CMSampleBufferRef sample = [output copyNextSampleBuffer];
        if (!sample) break;
        if (!CMSampleBufferGetNumSamples(sample) && !CMSampleBufferGetTotalSampleSize(sample)) {
            markers++;
            CFRelease(sample);
            continue;
        }
        double delay = start + CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(sample)) - CACurrentMediaTime();
        if (delay > 0) [NSThread sleepForTimeInterval:delay];
        status = VTDecompressionSessionDecodeFrame(session, sample, 0, NULL, NULL);
        if (!status) submitted++;
        CFRelease(sample);
    }
    if (!status) status = VTDecompressionSessionFinishDelayedFrames(session);
    if (!status) status = VTDecompressionSessionWaitForAsynchronousFrames(session);
    const double ms = (cpuSeconds() - cpu) * 1000;
    const double elapsed = (CACurrentMediaTime() - start) * 1000;
    double busy = -1;
    if (validLoad && cpuLoad(&after)) {
        uint64_t total = 0, active = 0;
        for (int i = 0; i < CPU_STATE_MAX; i++) {
            uint32_t delta = after.cpu_ticks[i] - before.cpu_ticks[i];
            total += delta;
            if (i != CPU_STATE_IDLE) active += delta;
        }
        if (total) busy = 100.0 * active / total;
    }
    CFTypeRef value = NULL;
    OSStatus prop = VTSessionCopyProperty(session, kVTDecompressionPropertyKey_UsingHardwareAcceleratedVideoDecoder, NULL, &value);
    NSString *used = prop || !value ? [NSString stringWithFormat:@"err%d", (int)prop] : [(__bridge NSNumber *)value stringValue];
    if (value) CFRelease(value);
    VTDecompressionSessionInvalidate(session);
    CFRelease(session);
    if (reader.status == AVAssetReaderStatusFailed) return reader.error.description;
    return [NSString stringWithFormat:@"hw=%@ %d/%d %zux%zu vt=%d out=%d layer=%ld m=%d\n    first=%.1fms wall=%.0fms app=%.1fms system=%.2f%%",
            used, play.frames, submitted, play.width, play.height, (int)status, (int)play.failure, (long)layer.status,
            markers, play.frames ? (play.first - start)*1000 : -1, elapsed, ms, busy];
}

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
            for (int hw = 1; hw >= 0; --hw) @autoreleasepool {
                NSString *line = [NSString stringWithFormat:@"%@ %@ %@\n", clip, hw ? @"HW" : @"SW", playMovie(clip, hw, self.video)];
                dispatch_sync(dispatch_get_main_queue(), ^{ self.info.text = [self.info.text stringByAppendingString:line]; });
            }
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
