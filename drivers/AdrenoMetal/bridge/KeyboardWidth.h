#pragma once

#import <objc/runtime.h>

@protocol ElishKeyboardScreen <NSObject>
- (CGRect)bounds;
- (CGFloat)keyboardWidth;
- (NSInteger)idiom;
- (BOOL)isFloating;
- (BOOL)isSplit;
@end

@protocol ElishKeyboardLayout <NSObject>
- (id<ElishKeyboardScreen>)screenTraits;
- (NSInteger)currentHandBias;
@end

namespace KeyboardWidth {

using Layout = id<ElishKeyboardLayout>;
using Screen = id<ElishKeyboardScreen>;
static Class screenClass;
static CGSize (*modeSize)(Class, SEL, id, Screen, NSInteger);
static CGSize (*planeSize)(Layout, SEL, id);

static CGSize dockedSize(CGSize size, Screen screen) {
    if (![screen isKindOfClass:screenClass] || screen.idiom != 1 || screen.isFloating || screen.isSplit)
        return size;
    const CGSize bounds = screen.bounds.size;
    // 21H461 的模板宽度和系统实际排版宽度分别用于外层容器和按键面板。
    const bool portrait = bounds.width == 800 && bounds.height == 1280 && size.width == 768;
    const bool landscape = bounds.width == 1280 && bounds.height == 800 && size.width == 1024;
    if ((portrait || landscape) && screen.keyboardWidth == bounds.width)
        size.width = bounds.width;
    return size;
}

static CGSize inputMode(Class cls, SEL selector, id mode, Screen screen, NSInteger type) {
    return dockedSize(modeSize(cls, selector, mode, screen, type), screen);
}

static CGSize keyplane(Layout layout, SEL selector, id plane) {
    const CGSize size = planeSize(layout, selector, plane);
    if (layout.currentHandBias != 0) return size;
    return dockedSize(size, layout.screenTraits);
}

static bool matches(Class cls, const char *name, const char *type) {
    Method method = class_getInstanceMethod(cls, sel_registerName(name));
    return method && !strcmp(method_getTypeEncoding(method), type);
}

static void install() {
    Class layout = objc_lookUpClass("UIKeyboardLayoutStar");
    if (!layout) return;
    screenClass = objc_lookUpClass("UIKBScreenTraits");
    Class meta = object_getClass(layout);
    const char *mode = "keyboardSizeForInputMode:screenTraits:keyboardType:";
    const char *plane = "sizeForKeyplane:";
    if (!matches(meta, mode, "{CGSize=dd}40@0:8@16@24q32") ||
        !matches(layout, plane, "{CGSize=dd}24@0:8@16") ||
        !matches(layout, "currentHandBias", "q16@0:8") || !matches(layout, "screenTraits", "@16@0:8") ||
        !matches(screenClass, "bounds", "{CGRect={CGPoint=dd}{CGSize=dd}}16@0:8") ||
        !matches(screenClass, "keyboardWidth", "d16@0:8") || !matches(screenClass, "idiom", "q16@0:8") ||
        !matches(screenClass, "isFloating", "B16@0:8") || !matches(screenClass, "isSplit", "B16@0:8")) return;
    const SEL modeSelector = sel_registerName(mode);
    const SEL planeSelector = sel_registerName(plane);
    Method modeMethod = class_getInstanceMethod(meta, modeSelector);
    Method planeMethod = class_getInstanceMethod(layout, planeSelector);
    modeSize = reinterpret_cast<decltype(modeSize)>(method_getImplementation(modeMethod));
    planeSize = reinterpret_cast<decltype(planeSize)>(method_getImplementation(planeMethod));
    class_replaceMethod(meta, modeSelector, reinterpret_cast<IMP>(inputMode), method_getTypeEncoding(modeMethod));
    class_replaceMethod(layout, planeSelector, reinterpret_cast<IMP>(keyplane), method_getTypeEncoding(planeMethod));
}

static void configure() {
    static dispatch_once_t once;
    dispatch_once(&once, ^{ dispatch_async(dispatch_get_main_queue(), ^{ install(); }); });
}

}
