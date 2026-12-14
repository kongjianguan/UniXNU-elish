#pragma once

static NSUInteger elishAdjacentPageCount(id, SEL) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        os_log(os_log_create("local.elish.display", "adjacent-page"), "One adjacent home page");
    });
    return 1;
}

static void configureHomeScreenPages() {
    if (![NSBundle.mainBundle.bundleIdentifier isEqualToString:@"com.apple.springboard"]) return;
    dispatch_async(dispatch_get_main_queue(), ^{
        Class root = objc_lookUpClass("SBRootFolderView");
        Class folder = objc_lookUpClass("SBFolderView");
        SEL count = sel_registerName("countOfAdditionalPagesToKeepVisibleInOneDirection");
        Method inherited = class_getInstanceMethod(folder, count);
        if (!root || !inherited || class_getInstanceMethod(root, count) != inherited ||
            method_getNumberOfArguments(inherited) != 2) return;
        char result[16]{};
        method_getReturnType(inherited, result, sizeof(result));
        if (strcmp(result, @encode(NSUInteger))) return;
        // 主屏幕保留相邻一页，文件夹和应用资源库各自管理可见范围。
        if (!class_addMethod(root, count, reinterpret_cast<IMP>(elishAdjacentPageCount),
                             method_getTypeEncoding(inherited)))
            os_log_error(os_log_create("local.elish.display", "adjacent-page"), "Home page registration failed");
    });
}
