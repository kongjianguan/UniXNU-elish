#import "EP.h"
#import <AVKit/AVKit.h>
#import <AVFoundation/AVFoundation.h>

@interface EPHUDController () <AVPictureInPictureSampleBufferPlaybackDelegate, AVPictureInPictureControllerDelegate>
@end

@implementation EPHUDController {
    UIView *_preview;
    AVSampleBufferDisplayLayer *_layer;
    AVPictureInPictureController *_pip;
    NSDictionary *_state;
    BOOL _paused, _starting, _audio;
    NSUInteger _ticket;
}
- (instancetype)init {
    if ((self = [super init])) {
        _preview = [UIView new];
        _preview.userInteractionEnabled = NO;
        _preview.backgroundColor = [UIColor colorWithRed:.03 green:.05 blue:.09 alpha:1];
        _preview.clipsToBounds = YES;
        _preview.layer.cornerRadius = 12;
        _layer = [AVSampleBufferDisplayLayer layer];
        _layer.videoGravity = AVLayerVideoGravityResizeAspect;
        [_preview.layer addSublayer:_layer];
        if ([AVPictureInPictureController isPictureInPictureSupported]) {
            AVPictureInPictureControllerContentSource *source = [[AVPictureInPictureControllerContentSource alloc]
                initWithSampleBufferDisplayLayer:_layer playbackDelegate:self];
            _pip = [[AVPictureInPictureController alloc] initWithContentSource:source];
            _pip.delegate = self;
            _pip.requiresLinearPlayback = YES;
        }
    }
    return self;
}
- (BOOL)active { return _pip.pictureInPictureActive || _starting; }
- (UIView *)previewView { return _preview; }
static void label(NSString *text, CGFloat x, CGFloat y, CGFloat w, CGFloat size, UIColor *color) {
    NSMutableParagraphStyle *style = [NSMutableParagraphStyle new];
    style.lineBreakMode = NSLineBreakByTruncatingTail;
    [text drawInRect:CGRectMake(x,y,w,size*1.4) withAttributes:@{
        NSForegroundColorAttributeName:color,NSFontAttributeName:[EPTheme mono:size weight:UIFontWeightSemibold],
        NSParagraphStyleAttributeName:style}];
}
- (void)paint:(NSDictionary *)s {
    [[UIColor colorWithRed:.03 green:.05 blue:.09 alpha:1] setFill];
    UIRectFill(CGRectMake(0,0,720,288));
    BOOL rec = [_state[@"recording"] boolValue];
    UIColor *accent = [UIColor colorWithRed:.38 green:.75 blue:1 alpha:1];
    label(rec ? [@"录制  " stringByAppendingString:EPDuration([_state[@"elapsed"] doubleValue])] : @"实时监测",
          24,15,250,30,rec ? EPTheme.bad : EPTheme.good);
    label(s.count ? EPForeground(s) : _state[@"message"],282,15,415,30,EPTheme.subtext);
    NSDictionary *p = [_state[@"series"] lastObject];
    BOOL idle = s.count && [p[@"idle"] boolValue];
    NSString *fps = idle ? @"静止" : EPMetric(s,@"fps",1,@"");
    label(fps,20,53,270,77,accent);
    label([@"FPS  " stringByAppendingString:EPSource(s)],24,151,300,28,EPTheme.text);
    label([@"CPU  " stringByAppendingString:EPMetric(s,@"cpu_pct",0,@"%")],315,68,380,42,EPTheme.text);
    label([@"GPU  " stringByAppendingString:EPMetric(s,@"gpu_pct",0,@"%")],315,131,380,42,EPTheme.text);
    [EPTheme.divider setFill];
    UIRectFill(CGRectMake(24,201,672,2));
    label([@"慢帧  " stringByAppendingString:s.count ? EPMetricInt(p,@"jank",@"") : @"不可用"],24,222,222,32,EPTheme.orange);
    label(EPMetric(s,@"gpu_mhz",0,@" MHz"),265,222,227,32,EPTheme.text);
    label(EPMetric(s,@"temp_c",1,@" °C"),510,222,193,32,EPTheme.text);
}
- (void)updateState:(NSDictionary *)state {
    _state = state;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _layer.frame = _preview.bounds;
    [CATransaction commit];
    if (_paused || (!_preview.window && !self.active)) return;
    if (_layer.status == AVQueuedSampleBufferRenderingStatusFailed || _layer.requiresFlushToResumeDecoding) [_layer flush];
    if (!_layer.readyForMoreMediaData) return;
    CVPixelBufferRef buffer = NULL;
    CVReturn status = CVPixelBufferCreate(NULL,720,288,kCVPixelFormatType_32BGRA,
        (__bridge CFDictionaryRef)@{(__bridge NSString *)kCVPixelBufferIOSurfacePropertiesKey:@{}},&buffer);
    if (status) { self.changed(@"悬浮窗图像内存不可用"); return; }
    if (CVPixelBufferLockBaseAddress(buffer,0)) { CVPixelBufferRelease(buffer); self.changed(@"图像写入失败"); return; }
    CGColorSpaceRef rgb = CGColorSpaceCreateDeviceRGB();
    CGContextRef ctx = CGBitmapContextCreate(CVPixelBufferGetBaseAddress(buffer),720,288,8,
        CVPixelBufferGetBytesPerRow(buffer),rgb,(CGBitmapInfo)kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little);
    CGColorSpaceRelease(rgb);
    if (!ctx) {
        CVPixelBufferUnlockBaseAddress(buffer,0);
        CVPixelBufferRelease(buffer);
        self.changed(@"绘图上下文不可用");
        return;
    }
    CGContextTranslateCTM(ctx,0,288);
    CGContextScaleCTM(ctx,1,-1);
    UIGraphicsPushContext(ctx);
    [self paint:state[@"sample"]];
    UIGraphicsPopContext();
    CGContextRelease(ctx);
    CVPixelBufferUnlockBaseAddress(buffer,0);
    CMVideoFormatDescriptionRef desc = NULL;
    CMSampleBufferRef sample = NULL;
    CMSampleTimingInfo timing = {kCMTimeInvalid,CMClockGetTime(CMClockGetHostTimeClock()),kCMTimeInvalid};
    OSStatus error = CMVideoFormatDescriptionCreateForImageBuffer(NULL,buffer,&desc);
    if (!error) error = CMSampleBufferCreateReadyWithImageBuffer(NULL,buffer,desc,&timing,&sample);
    CVPixelBufferRelease(buffer);
    if (desc) CFRelease(desc);
    if (error) { self.changed(@"悬浮窗图像转换失败"); return; }
    CFArrayRef attachments = CMSampleBufferGetSampleAttachmentsArray(sample,true);
    CFDictionarySetValue((CFMutableDictionaryRef)CFArrayGetValueAtIndex(attachments,0),
                         kCMSampleAttachmentKey_DisplayImmediately,kCFBooleanTrue);
    [_layer enqueueSampleBuffer:sample];
    CFRelease(sample);
}
- (void)releaseSession:(NSString *)message {
    _starting = _paused = NO;
    _ticket++;
    NSError *error = nil;
    if (_audio) [AVAudioSession.sharedInstance setActive:NO error:&error];
    _audio = NO;
    self.changed(error.localizedDescription ?: message);
}
- (void)tryStart:(NSUInteger)ticket attempts:(NSInteger)attempts {
    if (ticket != _ticket) return;
    if (_pip.pictureInPicturePossible) { [_pip startPictureInPicture]; return; }
    if (!attempts) { [self releaseSession:@"系统暂时无法开启画中画，请检查系统设置"]; return; }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,100*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
        [self tryStart:ticket attempts:attempts-1];
    });
}
- (void)toggle {
    if (_pip.pictureInPictureActive) { [_pip stopPictureInPicture]; return; }
    if (_starting) return;
    if (!_pip) { self.changed(@"当前系统不支持画中画"); return; }
    if (![_state[@"online"] boolValue]) { self.changed(@"等待本机性能服务提供数据"); return; }
    AVAudioSession *session = AVAudioSession.sharedInstance;
    NSError *error = nil;
    if (![session setCategory:AVAudioSessionCategoryPlayback mode:AVAudioSessionModeDefault
                      options:AVAudioSessionCategoryOptionMixWithOthers error:&error] ||
        ![session setActive:YES error:&error]) {
        self.changed(error.localizedDescription);
        return;
    }
    _audio = YES;
    if (!(session.categoryOptions & AVAudioSessionCategoryOptionMixWithOthers) ||
        (session.categoryOptions & (AVAudioSessionCategoryOptionDuckOthers | (AVAudioSessionCategoryOptionInterruptSpokenAudioAndMixWithOthers & ~AVAudioSessionCategoryOptionMixWithOthers)))) {
        [self releaseSession:@"系统未允许无干扰混音，已取消画中画"];
        return;
    }
    _starting = YES;
    _paused = NO;
    self.changed(@"正在开启画中画");
    [self updateState:_state];
    [_pip invalidatePlaybackState];
    [self tryStart:++_ticket attempts:30];
}
- (void)pictureInPictureControllerDidStartPictureInPicture:(AVPictureInPictureController *)controller {
    (void)controller;
    _starting = NO;
    self.changed(@"画中画已开启，可拖动到屏幕边缘");
}
- (void)pictureInPictureControllerDidStopPictureInPicture:(AVPictureInPictureController *)controller {
    (void)controller;
    [self releaseSession:@"画中画已关闭，本机服务独立管理录制"];
}
- (void)pictureInPictureController:(AVPictureInPictureController *)controller failedToStartPictureInPictureWithError:(NSError *)error {
    (void)controller;
    [self releaseSession:error.localizedDescription];
}
- (void)pictureInPictureController:(AVPictureInPictureController *)controller setPlaying:(BOOL)playing {
    _paused = !playing;
    [controller invalidatePlaybackState];
    if (playing) [self updateState:_state];
    self.changed(playing ? @"画中画正在更新" : @"画中画已暂停，不影响本机服务录制");
}
- (BOOL)pictureInPictureControllerIsPlaybackPaused:(AVPictureInPictureController *)controller {
    (void)controller;
    return _paused;
}
- (CMTimeRange)pictureInPictureControllerTimeRangeForPlayback:(AVPictureInPictureController *)controller {
    (void)controller;
    return CMTimeRangeMake(kCMTimeZero,kCMTimePositiveInfinity);
}
- (void)pictureInPictureController:(AVPictureInPictureController *)controller didTransitionToRenderSize:(CMVideoDimensions)size {
    (void)controller; (void)size;
}
- (void)pictureInPictureController:(AVPictureInPictureController *)controller skipByInterval:(CMTime)interval
                completionHandler:(void (^)(void))completion {
    (void)controller; (void)interval;
    completion();
}
- (BOOL)pictureInPictureControllerShouldProhibitBackgroundAudioPlayback:(AVPictureInPictureController *)controller {
    (void)controller;
    return YES;
}
@end
