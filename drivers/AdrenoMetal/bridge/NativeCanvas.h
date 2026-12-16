#pragma once
#import <objc/runtime.h>

@protocol ElishCanvasApplication <NSObject>
- (NSString *)bundleIdentifier;
@end

@protocol ElishCanvasScreen <NSObject>
+ (instancetype)mainScreen;
- (CGRect)nativeBounds;
@end

namespace NativeCanvas {
using Application=id<ElishCanvasApplication>;
static NSInteger (*systemMode)(Application,SEL);

static NSInteger launchMode(Application app,SEL cmd) {
    NSInteger mode=systemMode(app,cmd);
    if(mode<=0 || ![app.bundleIdentifier isEqualToString:@"com.miHoYo.Yuanshen"])return mode;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        os_log(OS_LOG_DEFAULT,"ElishCanvas original=%ld native=2560x1600",(long)mode);
    });
    return 0;
}

static void install() {
    Class<ElishCanvasScreen> screen=(Class<ElishCanvasScreen>)objc_lookUpClass("UIScreen");
    if(![screen respondsToSelector:@selector(mainScreen)] ||
       !class_getInstanceMethod(screen,@selector(nativeBounds)))return;
    CGSize panel=[[screen mainScreen] nativeBounds].size;
    if(panel.width!=1600 || panel.height!=2560)return;
    Class cls=objc_lookUpClass("SBApplication");
    SEL mode=sel_registerName("_defaultClassicMode");
    Method method=class_getInstanceMethod(cls,mode);
    Method identifier=class_getInstanceMethod(cls,@selector(bundleIdentifier));
    if(!method || !identifier || strcmp(method_getTypeEncoding(method),"q16@0:8") ||
       strcmp(method_getTypeEncoding(identifier),"@16@0:8"))return;
    systemMode=reinterpret_cast<decltype(systemMode)>(method_getImplementation(method));
    class_replaceMethod(cls,mode,reinterpret_cast<IMP>(launchMode),method_getTypeEncoding(method));
}
}
