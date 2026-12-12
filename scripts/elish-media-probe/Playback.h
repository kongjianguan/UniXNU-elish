#import <Foundation/Foundation.h>
#import <QuartzCore/QuartzCore.h>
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
    size_t expectedWidth, expectedHeight;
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
    if (play->width != play->expectedWidth || play->height != play->expectedHeight ||
        !CMTIME_IS_NUMERIC(pts) || CMTimeCompare(pts, CMTimeMake(play->frames, 24))) {
        play->failure = kVTVideoDecoderBadDataErr;
        return;
    }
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

static NSDictionary *playMovie(NSURL *url, BOOL hardware, AVSampleBufferDisplayLayer *layer) {
    if (!url) return @{@"error": @"Missing clip"};
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:url options:nil];
    AVAssetTrack *track = [asset tracksWithMediaType:AVMediaTypeVideo].firstObject;
    if (!track) return @{@"error": @"No video track"};
    NSError *error = nil;
    AVAssetReader *reader = [AVAssetReader assetReaderWithAsset:asset error:&error];
    if (!reader) return @{@"error": error.description};
    AVAssetReaderTrackOutput *output = [AVAssetReaderTrackOutput assetReaderTrackOutputWithTrack:track outputSettings:nil];
    output.alwaysCopiesSampleData = NO;
    [reader addOutput:output];
    if (![reader startReading]) return @{@"error": reader.error.description};
    NSDictionary *options = hardware ? @{(__bridge NSString *)kVTVideoDecoderSpecification_RequireHardwareAcceleratedVideoDecoder: @YES}
                                     : @{(__bridge NSString *)kVTVideoDecoderSpecification_EnableHardwareAcceleratedVideoDecoder: @NO};
    NSDictionary *pixels = @{(__bridge NSString *)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange),
                            (__bridge NSString *)kCVPixelBufferIOSurfacePropertiesKey: @{}};
    const BOOL uhd = [url.lastPathComponent hasSuffix:@"-2160.mp4"];
    Playback play = {.layer = layer, .expectedWidth = uhd ? 3840 : 1920, .expectedHeight = uhd ? 2160 : 1080};
    VTDecompressionOutputCallbackRecord cb = {outputFrame, &play};
    VTDecompressionSessionRef session = NULL;
    OSStatus status = VTDecompressionSessionCreate(NULL, (__bridge CMFormatDescriptionRef)track.formatDescriptions.firstObject,
                                                 (__bridge CFDictionaryRef)options, (__bridge CFDictionaryRef)pixels, &cb, &session);
    if (status) return @{@"error": [NSString stringWithFormat:@"create=%d", (int)status]};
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
    uint64_t total = 0, active = 0;
    if (validLoad && cpuLoad(&after)) {
        for (int i = 0; i < CPU_STATE_MAX; i++) {
            uint32_t delta = after.cpu_ticks[i] - before.cpu_ticks[i];
            total += delta;
            if (i != CPU_STATE_IDLE) active += delta;
        }
        if (total) busy = 100.0 * active / total;
    }
    CFTypeRef value = NULL;
    OSStatus prop = VTSessionCopyProperty(session, kVTDecompressionPropertyKey_UsingHardwareAcceleratedVideoDecoder, NULL, &value);
    BOOL hasProperty = !prop && value && CFGetTypeID(value) == CFBooleanGetTypeID();
    BOOL accelerated = hasProperty && CFBooleanGetValue((CFBooleanRef)value);
    BOOL modeOK = hardware ? accelerated : ((hasProperty && !accelerated) || prop == kVTPropertyNotSupportedErr);
    if (value) CFRelease(value);
    VTDecompressionSessionInvalidate(session);
    CFRelease(session);
    if (reader.status == AVAssetReaderStatusFailed) return @{@"error": reader.error.description};
    BOOL valid = reader.status == AVAssetReaderStatusCompleted && !status && !play.failure && modeOK &&
                 submitted == 36 && play.frames == submitted && layer.status == AVQueuedSampleBufferRenderingStatusRendering;
    return @{@"valid": @(valid), @"propertyStatus": @(prop), @"hardware": hasProperty ? @(accelerated) : NSNull.null,
             @"frames": @(play.frames), @"submitted": @(submitted), @"markers": @(markers),
             @"width": @(play.width), @"height": @(play.height), @"vt": @(status), @"output": @(play.failure),
             @"layer": @(layer.status), @"firstMs": @(play.frames ? (play.first - start)*1000 : -1),
             @"wallMs": @(elapsed), @"appCpuMs": @(ms), @"systemBusyPercent": @(busy),
             @"activeTicks": @(active), @"totalTicks": @(total)};
}

static NSDictionary *comparePlayback(NSURL *url, AVSampleBufferDisplayLayer *layer) {
    NSDictionary *hw = playMovie(url, YES, layer);
    NSDictionary *sw = playMovie(url, NO, layer);
    BOOL valid = [hw[@"valid"] boolValue] && [sw[@"valid"] boolValue];
    double h = [hw[@"systemBusyPercent"] doubleValue];
    double s = [sw[@"systemBusyPercent"] doubleValue];
    BOOL measured = valid && h > 0 && s > 0;
    return @{@"hardwareRequest": hw, @"softwareRequest": sw, @"valid": @(valid),
             @"systemCpuReductionPercent": measured ? @(100.0 * (1.0 - h / s)) : NSNull.null,
             @"systemCpuHalved": @((BOOL)(measured && 2 * h <= s))};
}
