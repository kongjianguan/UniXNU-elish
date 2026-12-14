#pragma once

#import <UIKit/UIWindow.h>
#import <objc/runtime.h>
#include <notify.h>
#include <os/log.h>
#include <pthread.h>
#include <stdlib.h>
#include <cmath>
#include <cstring>
#include <type_traits>

@protocol ELKScreen <NSObject>
- (CGRect)bounds;
- (CGFloat)keyboardWidth;
- (NSInteger)idiom;
- (NSInteger)orientation;
- (BOOL)isFloating;
- (BOOL)isSplit;
@end

@protocol ELKPlane <NSObject>
- (int)type;
- (NSString *)name;
- (BOOL)isAlphabeticPlane;
- (CGRect)frame;
- (CGRect)originalFrame;
@end

@protocol ELKLayout <NSObject>
- (id)sizeDelegate;
- (id<ELKScreen>)screenTraits;
- (id<ELKPlane>)keyboard;
- (id<ELKPlane>)keyplane;
- (UIView *)currentKeyplaneView;
- (NSInteger)currentHandBias;
- (BOOL)ignoringKeyplaneChange;
@end

@protocol ELKSecurity <NSObject>
- (BOOL)isSecureTextEntry;
@end

@protocol ELKOwner <NSObject>
- (UIView<ELKLayout> *)_layout;
- (id<ELKSecurity>)textInputTraits;
@end

@protocol ELKChange <NSObject>
- (BOOL)sizeDidChange;
@end

namespace KeyboardLayoutDiagnostics {

using Layout = UIView<ELKLayout> *;
using Owner = UIView<ELKOwner> *;
enum Plane : unsigned { Missing, Alphabetic, Numbers, Symbols, Other, Mixed };
enum Phase : unsigned {
    LayoutPass, Request, BeforeHostSize, AfterHostSize, Returned, Initial, Settled, Rebuild,
    BeforeLayoutSize, AfterLayoutSize
};

struct Rect { int x, y, width, height; };
struct Geometry {
    Rect window, parent, host, layout, inWindow, planeView, screen, keyboard, original, plane;
    int keyboardWidth, orientation, idiom, floating, split, hand, attached, windowX, parentX;
};
static_assert(std::has_unique_object_representations_v<Geometry>);

struct State {
    Geometry geometry;
    Plane last;
    unsigned sequence, requests, entered, left, initial, rebuilds, mixedRequests;
    bool pending;
};

static os_log_t log;
static int lockToken;
static Class layoutClass, hostClass, treeClass, screenClass, changeClass;
static __weak Owner currentHost;
static __weak Layout currentLayout;
static State state{};
static uint64_t generation;

static void clear() {
    ++generation;
    currentHost = nil;
    currentLayout = nil;
    state = {};
}

static bool eligible(Owner owner, Layout layout) {
    if (![owner isKindOfClass:hostClass] || ![layout isKindOfClass:layoutClass] || owner._layout != layout)
        return false;
    uint64_t locked = 1;
    if (notify_get_state(lockToken, &locked) != NOTIFY_STATUS_OK || locked) {
        clear();
        return false;
    }
    id<ELKSecurity> traits = owner.textInputTraits;
    if (![traits respondsToSelector:@selector(isSecureTextEntry)] || traits.isSecureTextEntry) {
        clear();
        return false;
    }
    if (currentHost != owner) {
        clear();
        currentHost = owner;
    }
    return true;
}

// 仅对面板元数据归类。原始名称不进入状态、异步回调或日志。
static Plane category(id value) {
    if (![value isKindOfClass:NSString.class]) return Other;
    NSString *name = [value lowercaseString];
    if ([name hasSuffix:@"numbers"] || [name hasSuffix:@"numbers-and-punctuation"] ||
        [name hasSuffix:@"numbersandpunctuation"] || [name hasSuffix:@"numberpad"]) return Numbers;
    if ([name hasSuffix:@"numberssymbols"] || [name hasSuffix:@"numbers-and-symbols"]) return Mixed;
    if ([name hasSuffix:@"symbols"]) return Symbols;
    if ([name hasSuffix:@"letters"]) return Alphabetic;
    return Other;
}

static int halfPoints(CGFloat value) {
    return std::isfinite(value) && std::abs(value) < 16384 ? (int)std::lround(value * 2) : -32768;
}

static Rect rect(CGRect value) {
    return {halfPoints(value.origin.x), halfPoints(value.origin.y),
            halfPoints(value.size.width), halfPoints(value.size.height)};
}

static void geometryLog(const Geometry &g, Phase phase) {
    os_log(log, "ELK1 geometry seq=%{public}u phase=%{public}u window=%{public}d,%{public}d "
           "parent=%{public}d,%{public}d host=%{public}d,%{public}d,%{public}d,%{public}d "
           "layout=%{public}d,%{public}d,%{public}d,%{public}d inWindow=%{public}d,%{public}d "
           "planeView=%{public}d,%{public}d,%{public}d,%{public}d attached=%{public}d "
           "windowX=%{public}d parentX=%{public}d",
           state.sequence, phase, g.window.width, g.window.height, g.parent.width, g.parent.height,
           g.host.x, g.host.y, g.host.width, g.host.height, g.layout.x, g.layout.y, g.layout.width, g.layout.height,
           g.inWindow.x, g.inWindow.y, g.planeView.x, g.planeView.y, g.planeView.width, g.planeView.height,
           g.attached, g.windowX, g.parentX);
    os_log(log, "ELK1 template seq=%{public}u screen=%{public}d,%{public}d width=%{public}d "
           "keyboard=%{public}d,%{public}d original=%{public}d,%{public}d plane=%{public}d,%{public}d "
           "originsX=%{public}d,%{public}d,%{public}d "
           "orientation=%{public}d idiom=%{public}d floating=%{public}d split=%{public}d hand=%{public}d",
           state.sequence, g.screen.width, g.screen.height, g.keyboardWidth, g.keyboard.width, g.keyboard.height,
           g.original.width, g.original.height, g.plane.width, g.plane.height,
           g.keyboard.x, g.original.x, g.plane.x, g.orientation, g.idiom,
           g.floating, g.split, g.hand);
}

static void sample(Owner owner, Layout layout, Phase phase, Plane target = Missing, int sizeChange = -1) {
    if (!eligible(owner, layout)) return;
    id<ELKScreen> screen = layout.screenTraits;
    id<ELKPlane> plane = layout.keyplane;
    id<ELKPlane> keyboard = layout.keyboard;
    if (![screen isKindOfClass:screenClass]) screen = nil;
    // 21H461 的 UIKBTree.type == 2 表示面板。重建期间允许面板暂时为空。
    if (![plane isKindOfClass:treeClass] || plane.type != 2) plane = nil;
    if (![keyboard isKindOfClass:treeClass]) keyboard = nil;
    Plane active = Missing;
    if (plane) {
        active = category(plane.name);
        if (active == Other && plane.isAlphabeticPlane) active = Alphabetic;
    }
    bool replaced = state.sequence && currentLayout != layout;
    currentLayout = layout;
    bool transition = active != Missing && active != state.last;
    bool numeric = state.pending || active == Numbers || state.last == Numbers;
    if (transition) {
        if (state.last != Missing && active == Numbers) ++state.entered;
        if (state.last == Numbers) ++state.left;
        state.last = active;
    }
    if (numeric && phase == Initial) ++state.initial;
    if (numeric && phase == Rebuild) ++state.rebuilds;

    UIWindow *window = layout.window;
    UIView *parent = owner.superview;
    UIView *planeView = layout.currentKeyplaneView;
    Geometry g{window ? rect(window.bounds) : Rect{}, parent ? rect(parent.bounds) : Rect{},
               rect(owner.frame), rect(layout.frame),
               window ? rect([layout convertRect:layout.bounds toView:window]) : Rect{},
               planeView ? rect(planeView.frame) : Rect{}, screen ? rect(screen.bounds) : Rect{},
               keyboard ? rect(keyboard.frame) : Rect{},
               plane ? rect(plane.originalFrame) : Rect{}, plane ? rect(plane.frame) : Rect{}, halfPoints(screen.keyboardWidth),
               (int)screen.orientation, (int)screen.idiom, screen.isFloating, screen.isSplit,
               screen ? (int)layout.currentHandBias : 0, window != nil,
               window ? halfPoints(window.frame.origin.x) : 0, parent ? halfPoints(parent.frame.origin.x) : 0};
    bool changed = !state.sequence || std::memcmp(&state.geometry, &g, sizeof(g)) != 0;
    bool numericEvent = (numeric && (phase == Initial || phase == Rebuild || sizeChange == 1)) ||
                        (state.pending && (phase == BeforeHostSize || phase == AfterHostSize ||
                                           phase == BeforeLayoutSize || phase == AfterLayoutSize));
    bool requestEvent = target == Numbers || target == Mixed || target == Symbols;
    if (!changed && !transition && !replaced && !numericEvent && !requestEvent) return;
    ++state.sequence;
    if (changed || replaced || phase == Settled) {
        state.geometry = g;
        geometryLog(g, phase);
    }
    os_log(log, "ELK1 panel seq=%{public}u phase=%{public}u active=%{public}u target=%{public}u "
           "sizeChange=%{public}d requests=%{public}u entered=%{public}u left=%{public}u "
           "initial=%{public}u rebuilds=%{public}u replaced=%{public}d ignoring=%{public}d mixedRequests=%{public}u",
           state.sequence, phase, active, target, sizeChange, state.requests, state.entered, state.left,
           state.initial, state.rebuilds, replaced, layout.ignoringKeyplaneChange, state.mixedRequests);
}

static void (*originalLayout)(Layout, SEL);
static void (*originalSet)(Layout, SEL, id);
static void (*originalInitial)(Layout, SEL);
static void (*originalResize)(Layout, SEL, id);
static void (*originalChange)(Owner, SEL, id<ELKChange>);
static void (*originalUpdate)(Owner, SEL);

static void layoutPass(Layout layout, SEL selector) {
    originalLayout(layout, selector);
    if (pthread_main_np()) sample(layout.sizeDelegate, layout, LayoutPass);
}

static void setPlane(Layout layout, SEL selector, id name) {
    if (!pthread_main_np()) return originalSet(layout, selector, name);
    Owner owner = layout.sizeDelegate;
    if (!eligible(owner, layout)) return originalSet(layout, selector, name);
    Plane target = category(name);
    bool follow = target == Numbers || target == Mixed;
    if (follow) {
        if (target == Numbers) ++state.requests;
        else ++state.mixedRequests;
        state.pending = true;
        ++generation;
    }
    uint64_t ticket = generation;
    sample(owner, layout, Request, target);
    originalSet(layout, selector, name);
    if (ticket != generation) return;
    sample(owner, owner._layout, Returned, target);
    if (!follow || ticket != generation) return;
    __weak Owner weakOwner = owner;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 500 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
        Owner live = weakOwner;
        if (ticket != generation || !live || live != currentHost) return;
        state.pending = false;
        sample(live, live._layout, Settled, target);
    });
}

static void initialPlane(Layout layout, SEL selector) {
    if (pthread_main_np()) sample(layout.sizeDelegate, layout, Initial);
    originalInitial(layout, selector);
}

static void resize(Layout layout, SEL selector, id plane) {
    if (!pthread_main_np()) return originalResize(layout, selector, plane);
    sample(layout.sizeDelegate, layout, BeforeLayoutSize);
    originalResize(layout, selector, plane);
    sample(layout.sizeDelegate, layout, AfterLayoutSize);
}

static void changedPlane(Owner owner, SEL selector, id<ELKChange> context) {
    if (!pthread_main_np() || ![context isKindOfClass:changeClass])
        return originalChange(owner, selector, context);
    int changed = context.sizeDidChange;
    sample(owner, owner._layout, BeforeHostSize, Missing, changed);
    originalChange(owner, selector, context);
    sample(owner, owner._layout, AfterHostSize, Missing, changed);
}

static void update(Owner owner, SEL selector) {
    if (pthread_main_np() && currentHost == owner && (state.pending || state.last == Numbers))
        sample(owner, owner._layout, Rebuild);
    originalUpdate(owner, selector);
}

static bool matches(Class cls, const char *name, const char *type) {
    Method method = class_getInstanceMethod(cls, sel_registerName(name));
    return method && std::strcmp(method_getTypeEncoding(method), type) == 0;
}

template <class Function>
static void observe(Class cls, const char *name, Function &original, Function replacement) {
    SEL selector = sel_registerName(name);
    Method method = class_getInstanceMethod(cls, selector);
    original = reinterpret_cast<Function>(method_getImplementation(method));
    class_replaceMethod(cls, selector, reinterpret_cast<IMP>(replacement), method_getTypeEncoding(method));
}

static void install() {
    log = os_log_create("local.elish.display", "keyboard-layout");
    layoutClass = objc_lookUpClass("UIKeyboardLayoutStar");
    hostClass = objc_lookUpClass("UIKeyboardImpl");
    treeClass = objc_lookUpClass("UIKBTree");
    screenClass = objc_lookUpClass("UIKBScreenTraits");
    changeClass = objc_lookUpClass("UIKBKeyplaneChangeContext");
    const char *rectangle = "{CGRect={CGPoint=dd}{CGSize=dd}}16@0:8";
    if (!matches(layoutClass, "layoutSubviews", "v16@0:8") ||
        !matches(layoutClass, "setKeyplaneName:", "v24@0:8@16") ||
        !matches(layoutClass, "setToInitialKeyplane", "v16@0:8") ||
        !matches(layoutClass, "updateKeyboardForKeyplane:", "v24@0:8@16") ||
        !matches(layoutClass, "ignoringKeyplaneChange", "B16@0:8") ||
        !matches(hostClass, "_didChangeKeyplaneWithContext:", "v24@0:8@16") ||
        !matches(hostClass, "updateLayout", "v16@0:8") ||
        !matches(hostClass, "_layout", "@16@0:8") || !matches(hostClass, "textInputTraits", "@16@0:8") ||
        !matches(objc_lookUpClass("UITextInputTraits"), "isSecureTextEntry", "B16@0:8") ||
        !matches(layoutClass, "sizeDelegate", "@16@0:8") || !matches(treeClass, "type", "i16@0:8") ||
        !matches(layoutClass, "screenTraits", "@16@0:8") || !matches(layoutClass, "keyboard", "@16@0:8") ||
        !matches(layoutClass, "keyplane", "@16@0:8") || !matches(layoutClass, "currentKeyplaneView", "@16@0:8") ||
        !matches(layoutClass, "currentHandBias", "q16@0:8") || !matches(changeClass, "sizeDidChange", "B16@0:8") ||
        !matches(treeClass, "frame", rectangle) || !matches(treeClass, "originalFrame", rectangle) ||
        !matches(treeClass, "name", "@16@0:8") || !matches(treeClass, "isAlphabeticPlane", "B16@0:8") ||
        !matches(screenClass, "bounds", rectangle) || !matches(screenClass, "keyboardWidth", "d16@0:8") ||
        !matches(screenClass, "idiom", "q16@0:8") || !matches(screenClass, "orientation", "q16@0:8") ||
        !matches(screenClass, "isFloating", "B16@0:8") || !matches(screenClass, "isSplit", "B16@0:8")) {
        os_log_error(log, "ELK1 incompatible layout interface");
        return;
    }
    if (notify_register_dispatch("com.apple.springboard.lockstate", &lockToken, dispatch_get_main_queue(),
                                 ^(int) { clear(); }) != NOTIFY_STATUS_OK) {
        os_log_error(log, "ELK1 lock state unavailable");
        return;
    }
    observe(layoutClass, "layoutSubviews", originalLayout, layoutPass);
    observe(layoutClass, "setKeyplaneName:", originalSet, setPlane);
    observe(layoutClass, "setToInitialKeyplane", originalInitial, initialPlane);
    observe(layoutClass, "updateKeyboardForKeyplane:", originalResize, resize);
    observe(hostClass, "_didChangeKeyplaneWithContext:", originalChange, changedPlane);
    observe(hostClass, "updateLayout", originalUpdate, update);
    os_log(log, "ELK1 layout diagnostics ready");
}

static void configure() {
    NSString *bundle = NSBundle.mainBundle.bundleIdentifier;
    const char *process = getprogname();
    if (!process || !(([bundle isEqualToString:@"com.apple.InputUI"] && !std::strcmp(process, "InputUI")) ||
                      ([bundle isEqualToString:@"com.apple.Preferences"] && !std::strcmp(process, "Preferences")))) return;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ dispatch_async(dispatch_get_main_queue(), ^{ install(); }); });
}

}
