#pragma once

@protocol ElishRootController <NSObject>
- (NSArray *)iconListViews;
- (NSInteger)pageIndexForIconListViewIndex:(NSUInteger)index;
- (BOOL)isPageManagementUIVisible;
- (BOOL)iconListViewsContainWidget;
@end

namespace HomeWidgetViews {

using PageControllers = NSArray *(*)(id, SEL, NSInteger, NSInteger);
static PageControllers original;

static NSArray *controllers(id<ElishRootController> owner, SEL selector, NSInteger first, NSInteger last) {
    // 只扩展桌面图标页的控件生命周期，页面范围仍由系统布局和实际手势决定。
    if (first <= last && !owner.isPageManagementUIVisible) {
        NSUInteger count = owner.iconListViews.count;
        if (count > 1 && owner.iconListViewsContainWidget) {
            NSInteger start = [owner pageIndexForIconListViewIndex:0];
            NSInteger end = [owner pageIndexForIconListViewIndex:count - 1];
            if (start >= 0 && end > start && first >= start && last <= end) {
                if (first > start) --first;
                if (last < end) ++last;
            }
        }
    }
    return original(owner, selector, first, last);
}

static NSUInteger adjacentPages(id, SEL) {
    return 1;
}

static void install() {
    Class root = objc_lookUpClass("SBRootFolderView");
    Class controller = objc_lookUpClass("SBRootFolderController");
    SEL range = sel_registerName("pageViewControllersForLeadingPageIndex:trailingPageIndex:");
    SEL pages = sel_registerName("countOfAdditionalPagesToKeepVisibleInOneDirection");
    Method list = class_getInstanceMethod(controller, range);
    Method count = class_getInstanceMethod(root, pages);
    if (!list || !count || list != class_getInstanceMethod(objc_lookUpClass("SBFolderController"), range) ||
        count != class_getInstanceMethod(objc_lookUpClass("SBFolderView"), pages)) return;
    if (!class_getInstanceMethod(controller, @selector(pageIndexForIconListViewIndex:)) ||
        !class_getInstanceMethod(controller, @selector(iconListViews)) ||
        !class_getInstanceMethod(controller, @selector(isPageManagementUIVisible)) ||
        !class_getInstanceMethod(controller, @selector(iconListViewsContainWidget))) return;
    if (strcmp(method_getTypeEncoding(list), "@32@0:8q16q24") ||
        strcmp(method_getTypeEncoding(count), "Q16@0:8")) return;
    original = reinterpret_cast<PageControllers>(method_getImplementation(list));
    if (!class_addMethod(controller, range, reinterpret_cast<IMP>(controllers), method_getTypeEncoding(list))) return;
    if (!class_addMethod(root, pages, reinterpret_cast<IMP>(adjacentPages), method_getTypeEncoding(count))) {
        class_replaceMethod(controller, range, reinterpret_cast<IMP>(original), method_getTypeEncoding(list));
        return;
    }
    os_log(os_log_create("local.elish.display", "widget-views"), "Enabled adjacent widget views");
}

}
