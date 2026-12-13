#import "EP.h"
#import <Metal/Metal.h>
#import <AVFAudio/AVFAudio.h>

@implementation EPDiagnostics {
    CAMetalLayer *_surface;
    UITextView *_values;
    CGSize _lastSize;
    NSString *_measured;
    BOOL _sampling;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"显示与音频诊断";
    self.view.backgroundColor = EPTheme.background;
    _surface = [CAMetalLayer layer];
    _surface.device = MTLCreateSystemDefaultDevice();
    _surface.pixelFormat = MTLPixelFormatBGRA8Unorm;
    _surface.allowsNextDrawableTimeout = YES;
    [self.view.layer addSublayer:_surface];
    _values = [UITextView new];
    _values.editable = NO;
    _values.backgroundColor = EPTheme.background;
    _values.textColor = EPTheme.text;
    _values.font = [UIFont monospacedSystemFontOfSize:15 weight:UIFontWeightRegular];
    _values.textContainerInset = UIEdgeInsetsMake(20,16,26,16);
    [self.view addSubview:_values];
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"重新读取" style:UIBarButtonItemStylePlain
                                                                           target:self action:@selector(measure)];
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    _values.frame = self.view.bounds;
    UIWindow *window = self.view.window;
    if (!window.windowScene || CGRectIsEmpty(window.bounds)) return;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _surface.frame = [self.view convertRect:window.bounds fromView:window];
    _surface.contentsScale = window.screen.scale;
    [CATransaction commit];
    if (!CGSizeEqualToSize(_surface.drawableSize,_lastSize) || !_measured) [self measure];
    else [self update];
}
- (void)measure {
    if (_sampling) return;
    _sampling = YES;
    _lastSize = _surface.drawableSize;
    _measured = @"读取中";
    [self update];
    CAMetalLayer *surface = _surface;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        @autoreleasepool {
            id<CAMetalDrawable> d = surface.device ? [surface nextDrawable] : nil;
            NSString *pixels = d.texture ? [NSString stringWithFormat:@"%lu × %lu px",
                                            (unsigned long)d.texture.width,(unsigned long)d.texture.height] : @"不可用";
            dispatch_async(dispatch_get_main_queue(),^{
                self->_sampling = NO;
                self->_measured = pixels;
                if (!CGSizeEqualToSize(self->_lastSize,surface.drawableSize)) [self measure];
                else [self update];
            });
        }
    });
}
- (void)update {
    UIWindow *window = self.view.window;
    UIWindowScene *scene = window.windowScene;
    if (!scene) return;
    UIScreen *screen = scene.screen;
    NSDictionary *plist = NSBundle.mainBundle.infoDictionary;
    AVAudioSession *audio = AVAudioSession.sharedInstance;
    NSString *orientation = @{@1:@"竖屏",@2:@"倒置竖屏",@3:@"横屏左",@4:@"横屏右"}[@(scene.interfaceOrientation)] ?: @"未知";
    NSString *text = [NSString stringWithFormat:
        @"%@    %ld Hz 上限\n\nUIScreen.bounds   %@ pt\nnativeBounds      %@ px\nscale             %.4f\nnativeScale       %.4f\n"
         "\nUIWindowScene.coordinateSpace.bounds\n%@ pt\nwindow.bounds     %@ pt\nview.bounds       %@ pt\n"
         "safeAreaInsets    %@\nwindow.layer.contentsScale   %.4f\n"
         "\n窗口大小的诊断图层\nCAMetalLayer.bounds   %@ pt\ndrawableSize          %@ px\n实际 drawable.texture  %@\n"
         "Metal 设备   %@\n只读取诊断图层的纹理尺寸，不提交显示帧。\n"
         "\n多场景声明    %@\n已连接场景    %lu\n当前场景窗口  %lu\n启动屏        %@\n全屏限制      %@\n支持方向\n%@\n"
         "\n音频类别    %@\n允许混音    %@\n降低其他音量  %@\n其他音频正在播放  %@",
        orientation,(long)screen.maximumFramesPerSecond,NSStringFromCGRect(screen.bounds),NSStringFromCGRect(screen.nativeBounds),
        screen.scale,screen.nativeScale,NSStringFromCGRect(scene.coordinateSpace.bounds),NSStringFromCGRect(window.bounds),
        NSStringFromCGRect(self.view.bounds),NSStringFromUIEdgeInsets(window.safeAreaInsets),window.layer.contentsScale,
        NSStringFromCGRect(_surface.bounds),NSStringFromCGSize(_surface.drawableSize),_measured ?: @"不可用",
        _surface.device.name ?: @"不可用",
        [plist[@"UIApplicationSceneManifest"][@"UIApplicationSupportsMultipleScenes"] boolValue] ? @"开启" : @"关闭",
        (unsigned long)UIApplication.sharedApplication.connectedScenes.count,(unsigned long)scene.windows.count,
        plist[@"UILaunchScreen"] ? @"UILaunchScreen" : @"未声明",
        [plist[@"UIRequiresFullScreen"] boolValue] ? @"开启" : @"关闭",
        [plist[@"UISupportedInterfaceOrientations"] componentsJoinedByString:@"\n"],audio.category,
        audio.categoryOptions & AVAudioSessionCategoryOptionMixWithOthers ? @"是" : @"否",
        audio.categoryOptions & AVAudioSessionCategoryOptionDuckOthers ? @"是" : @"否",audio.otherAudioPlaying ? @"是" : @"否"];
    if (![_values.text isEqual:text]) _values.text = text;
}
@end
