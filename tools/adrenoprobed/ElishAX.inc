namespace ax {

std::mutex requestLock;

struct Runtime {
    void *framework = dlopen("/System/Library/PrivateFrameworks/AXRuntime.framework/AXRuntime", RTLD_NOW | RTLD_LOCAL);
    void *support = dlopen("/usr/lib/libAccessibility.dylib", RTLD_NOW | RTLD_LOCAL);
    Class element = NSClassFromString(@"AXElement");
    using ReadFlag = bool (*)();
    using WriteFlag = void (*)(bool);
    ReadFlag automation = (ReadFlag)dlsym(support, "_AXSAutomationEnabled");
    ReadFlag enabled = (ReadFlag)dlsym(support, "_AXSApplicationAccessibilityEnabled");
    WriteFlag setAutomation = (WriteFlag)dlsym(support, "_AXSSetAutomationEnabled");
    WriteFlag setEnabled = (WriteFlag)dlsym(support, "_AXSApplicationAccessibilitySetEnabled");
    ReadFlag canDisable = (ReadFlag)dlsym(support, "_AXSCanDisableApplicationAccessibility");
    ReadFlag allowed = (ReadFlag)dlsym(framework, "AXProcessCanContactSystemWideServer");
    using Timeout = void (*)(int);
    Timeout timeout = (Timeout)dlsym(framework, "_AXUIElementSetGlobalTimeout");
    bool ownsAutomation = false;
    bool originallyEnabled = false;
    unsigned generation = 0;
    NSDictionary<NSString *, NSNumber *> *traits = nil;

    bool load() {
        if (!framework || !support || !element || !automation || !enabled || !setAutomation ||
            !setEnabled || !canDisable || !allowed || !timeout) return false;
        if (traits) return true;
        NSMutableDictionary *values = [NSMutableDictionary dictionary];
        for (NSString *name in @[@"SecureTextField", @"SearchField", @"TextArea", @"TextEntry",
                                @"Toggle", @"TabButton", @"KeyboardKey", @"Button", @"Link", @"Adjustable",
                                @"Scrollable", @"Header", @"StaticText", @"Image", @"NotEnabled", @"Selected",
                                @"IsEditing", @"ReadOnly"]) {
            NSString *symbol = [NSString stringWithFormat:@"kAX%@Trait", name];
            auto field = static_cast<const uint64_t *>(dlsym(framework, symbol.UTF8String));
            if (!field || !*field) return false;
            values[name] = @(*field);
        }
        traits = [values copy];
        timeout(1000);
        return true;
    }

    void restore() {
        if (!ownsAutomation) return;
        setAutomation(false);
        if (originallyEnabled && !enabled()) setEnabled(true);
        if (!originallyEnabled && enabled() && canDisable()) setEnabled(false);
        ownsAutomation = false;
    }

    void begin() {
        if (!automation() && !ownsAutomation) {
            originallyEnabled = enabled();
            ownsAutomation = true;
            setAutomation(true);
        }
    }

    void scheduleRestore() {
        if (!ownsAutomation) return;
        const unsigned lease = ++generation;
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 45 * NSEC_PER_SEC),
                       dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
            std::lock_guard<std::mutex> guard(requestLock);
            if (generation == lease) restore();
        });
    }
};

Runtime &runtime() {
    static Runtime api;
    return api;
}

void closeSession() {
    std::lock_guard<std::mutex> guard(requestLock);
    runtime().restore();
}

Result json(id object) {
    if (![NSJSONSerialization isValidJSONObject:object]) return failure(EPROTO, "AX data");
    NSData *data = [NSJSONSerialization dataWithJSONObject:object options:0 error:nullptr];
    if (!data) return failure(EINVAL, "AX JSON");
    if (data.length > 2 * 1024 * 1024) return failure(EOVERFLOW, "AX response");
    return {0, std::string(static_cast<const char *>(data.bytes), data.length)};
}

NSString *stringValue(id value) {
    if ([value isKindOfClass:NSString.class]) return value;
    if ([value isKindOfClass:NSAttributedString.class]) return [value string];
    if ([value isKindOfClass:NSNumber.class]) return [value stringValue];
    return @"";
}

bool has(uint64_t bits, NSString *name) {
    return (bits & runtime().traits[name].unsignedLongLongValue) != 0;
}

NSString *role(uint64_t bits) {
    for (NSString *name in @[@"SecureTextField", @"SearchField", @"TextArea", @"TextEntry", @"Toggle",
                            @"TabButton", @"KeyboardKey", @"Button", @"Link", @"Adjustable",
                            @"Header", @"StaticText", @"Image", @"Scrollable"]) {
        if (has(bits, name)) return name;
    }
    return @"Other";
}

NSString *reference(int pid, NSString *path, NSString *identifier, NSString *label, NSString *type) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:@[@(pid), path, identifier, label, type]
                                                  options:0 error:nullptr];
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.bytes, static_cast<CC_LONG>(data.length), digest);
    return [[NSData dataWithBytes:digest length:12] base64EncodedStringWithOptions:0];
}

NSDictionary *describe(id element, int pid, NSString *path, NSInteger parent, NSInteger index) {
    id ui = message<id>(element, "uiElement");
    message<void>(ui, "enableCache:", false);
    // 21H461 的 AX 属性依次为特征、边界、可见性、标识符。
    message<void>(ui, "updateCacheWithAttributes:", @[@2004, @2003, @2025, @2031]);
    uint64_t bits = message<uint64_t>(element, "traits");
    bool secure = has(bits, @"SecureTextField");
    if (!secure) message<void>(ui, "updateCacheWithAttributes:", @[@2001, @2006]);
    NSString *type = parent < 0 ? @"Application" : role(bits);
    NSString *identifier = secure ? @"" : stringValue(message<id>(element, "identifier"));
    NSString *label = secure ? @"" : stringValue(message<id>(element, "label"));
    NSString *value = secure ? @"" : stringValue(message<id>(element, "value"));
    CGRect frame = message<CGRect>(element, "frame");
    bool visible = message<bool>(element, "isVisible");
    message<void>(ui, "disableCache");
    return @{@"index": @(index), @"parent": @(parent), @"ref": reference(pid, path, identifier, label, type),
             @"identifier": identifier, @"label": label, @"value": value, @"type": type,
             @"traits": @(bits), @"enabled": @(!has(bits, @"NotEnabled")),
             @"selected": @(has(bits, @"Selected")), @"secure": @(secure),
             @"editing": @(has(bits, @"IsEditing")), @"visible": @(visible),
             @"frame": @[@(frame.origin.x), @(frame.origin.y), @(frame.size.width), @(frame.size.height)]};
}

bool matches(NSDictionary *node, NSDictionary *query) {
    for (NSString *key in query) {
        if ([key isEqual:@"bundle"]) continue;
        if (![node[key] isEqual:query[key]]) return false;
    }
    return true;
}

struct Snapshot {
    const Connection &connection;
    int pid;
    NSDictionary *query;
    NSMutableArray *nodes = [NSMutableArray array];
    NSMutableSet *seen = [NSMutableSet set];
    NSMutableArray *results = [NSMutableArray array];
    id target = nil;
    NSString *targetPath = nil;
    const uint64_t deadline = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + 27 * NSEC_PER_SEC;

    int visit(id element, NSString *path, NSInteger parent, unsigned depth) {
        if (!element || [seen containsObject:element]) return 0;
        if (depth > 50 || nodes.count >= 2048) return EOVERFLOW;
        if (!connection.alive()) return ECONNRESET;
        if (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) >= deadline) return ETIMEDOUT;
        [seen addObject:element];
        NSInteger index = nodes.count;
        NSDictionary *node = describe(element, pid, path, parent, index);
        [nodes addObject:node];
        if (query.count && matches(node, query)) {
            [results addObject:node];
            target = element;
            targetPath = path;
        }
        if ([node[@"secure"] boolValue]) return 0;
        NSArray *children = message<id>(element, "children");
        if (children && ![children isKindOfClass:NSArray.class]) return EPROTO;
        NSUInteger position = 0;
        for (id child in children) {
            @autoreleasepool {
                NSString *childPath = [path stringByAppendingFormat:@".%lu", (unsigned long)position++];
                int error = visit(child, childPath, index, depth + 1);
                if (error) return error;
            }
        }
        return 0;
    }
};

Result executeRequest(NSArray<NSString *> *args, const Connection &connection) {
    std::lock_guard<std::mutex> guard(requestLock);
    Runtime &api = runtime();
    if (!api.load()) return failure(ENOSYS, "AXRuntime 21H461");
    if (args.count < 2 || args.count > 4) return failure(EINVAL, "ax command");
    NSString *op = args[1];
    if ([op isEqual:@"status"] || [op isEqual:@"close"]) {
        if (args.count != 2) return failure(EINVAL, "ax arguments");
        if ([op isEqual:@"close"]) api.restore();
        NSMutableDictionary *state = [@{@"allowed": @(api.allowed()), @"automation": @(api.automation()),
                                        @"enabled": @(api.enabled()), @"owned": @(api.ownsAutomation)} mutableCopy];
        if (api.enabled() && api.allowed() && [op isEqual:@"status"]) {
            id system = message<id>(api.element, "systemApplication");
            id primary = message<id>(api.element, "primaryApp");
            state[@"systemPID"] = @(message<int>(system, "pid"));
            state[@"pid"] = @(message<int>(primary, "pid"));
            state[@"bundle"] = stringValue(message<id>(primary, "bundleId"));
            state[@"locked"] = @(message<bool>(system, "isScreenLocked"));
            state[@"children"] = @([message<NSArray *>(primary, "children") count]);
            state[@"visibleElements"] = @([message<NSArray *>(primary, "visibleElements") count]);
        }
        return json(state);
    }
    bool tree = [op isEqual:@"tree"];
    bool find = [op isEqual:@"find"];
    bool press = [op isEqual:@"press"];
    bool input = [op isEqual:@"input"];
    bool scroll = [op isEqual:@"scroll"];
    if (!(tree || find || press || input || scroll) ||
        (tree ? args.count > 3 : args.count != (input || scroll ? 4 : 3))) {
        return failure(EINVAL, "ax arguments");
    }
    NSDictionary *query = @{};
    if (args.count >= 3) {
        query = [NSJSONSerialization JSONObjectWithData:[args[2] dataUsingEncoding:NSUTF8StringEncoding]
                                                options:0 error:nullptr];
        if (![query isKindOfClass:NSDictionary.class]) return failure(EINVAL, "AX selector");
    }
    for (NSString *key in query) {
        if ([@[@"enabled", @"selected", @"visible", @"editing"] containsObject:key]) {
            if (CFGetTypeID((__bridge CFTypeRef)query[key]) != CFBooleanGetTypeID())
                return failure(EINVAL, "AX boolean");
        } else if (![@[@"bundle", @"ref", @"identifier", @"label", @"value", @"type"] containsObject:key] ||
                   ![query[key] isKindOfClass:NSString.class] || ![query[key] length]) {
            return failure(EINVAL, "AX selector field");
        }
    }
    if (!tree && query.count <= (query[@"bundle"] ? 1 : 0)) return failure(EINVAL, "missing AX selector");
    if (tree && query.count > (query[@"bundle"] ? 1u : 0u)) return failure(EINVAL, "AX tree selector");
    // 21H461 的 UIAccessibilityScroll*PageAction 由 _UIAXInitializeConstantValues 初始化。
    NSDictionary *directions = @{@"down": @2006, @"up": @2007, @"left": @2008, @"right": @2009};
    if (scroll && !directions[args[3]]) return failure(EINVAL, "AX scroll direction");
    if (!api.allowed()) return failure(EACCES, "AX system-wide server");
    api.begin();
    struct Session {
        ~Session() { runtime().scheduleRestore(); }
    } session;
    if (!api.enabled()) return failure(EIO, "AX application accessibility inactive");
    id system = message<id>(api.element, "systemApplication");
    if (!system || message<bool>(system, "isScreenLocked")) return failure(EACCES, "AX screen locked");
    id app = nil;
    for (int attempt = 0; attempt < 20; ++attempt) {
        if (!connection.alive()) return failure(ECONNRESET, "AX client");
        app = message<id>(api.element, "primaryApp");
        if (app && message<int>(app, "pid") > 0) break;
        usleep(150000);
    }
    int pid = message<int>(app, "pid");
    if (pid <= 0) {
        id current = message<id>(message<id>(api.element, "systemWideElement"), "currentApplication");
        return {ENXIO, "AX primaryApp unavailable, system pid=" + std::to_string(message<int>(system, "pid")) +
                      " current pid=" + std::to_string(message<int>(current, "pid"))};
    }
    NSString *bundle = stringValue(message<id>(app, "bundleId"));
    if (query[@"bundle"] && ![bundle isEqual:query[@"bundle"]]) return failure(ESTALE, "AX bundle");
    Snapshot snapshot{connection, pid, query};
    int error = snapshot.visit(app, @"0", -1, 0);
    if (error) return failure(error, "AX traversal");
    if (snapshot.nodes.count < 2) return failure(ENODATA, "AX empty application");
    id current = message<id>(api.element, "primaryApp");
    if (message<int>(current, "pid") != pid || ![bundle isEqual:message<id>(current, "bundleId")] ||
        message<bool>(system, "isScreenLocked")) return failure(ESTALE, "AX foreground");
    if (tree || find) {
        NSArray *nodes = tree ? snapshot.nodes : snapshot.results;
        return json(@{@"bundle": bundle, @"pid": @(pid), @"count": @(nodes.count), @"nodes": nodes});
    }
    if (snapshot.results.count != 1) {
        return {EINVAL, "AX expected one match, got " + std::to_string(snapshot.results.count)};
    }
    id target = snapshot.target;
    NSDictionary *node = snapshot.results.firstObject;
    if (![node[@"enabled"] boolValue] || [node[@"secure"] boolValue] || [node[@"parent"] integerValue] < 0)
        return failure(EPERM, "AX protected target");
    if (!connection.alive() || !message<bool>(target, "isValid")) return failure(ESTALE, "AX target");
    NSDictionary *live = describe(target, pid, snapshot.targetPath, [node[@"parent"] integerValue],
                                  [node[@"index"] integerValue]);
    if (![node[@"ref"] isEqual:live[@"ref"]] || !matches(live, query) || ![live[@"enabled"] boolValue] ||
        [live[@"secure"] boolValue] || !connection.alive()) return failure(ESTALE, "AX target changed");
    if (press && !message<bool>(target, "performAction:", 2010)) return failure(ENOTSUP, "AX activate");
    if (scroll && !message<bool>(target, "performAction:", [directions[args[3]] intValue]))
        return failure(ENOTSUP, "AX scroll");
    if (input) {
        uint64_t bits = [live[@"traits"] unsignedLongLongValue];
        if (has(bits, @"ReadOnly") || has(bits, @"SecureTextField") ||
            !(has(bits, @"SearchField") || has(bits, @"TextEntry") || has(bits, @"TextArea")))
            return failure(EPERM, "AX editable text required");
        message<void>(target, "setValue:", args[3]);
        for (int check = 0; check < 15; ++check) {
            usleep(50000);
            if (!connection.alive() || !message<bool>(target, "isValid") ||
                has(message<uint64_t>(target, "traits"), @"SecureTextField")) return failure(ESTALE, "AX input");
            if ([args[3] isEqual:stringValue(message<id>(target, "value"))]) {
                return json(@{@"bundle": bundle, @"pid": @(pid), @"action": op, @"ref": node[@"ref"],
                              @"dispatched": @YES, @"verified": @YES});
            }
        }
        return failure(EIO, "AX input value not confirmed");
    }
    return json(@{@"bundle": bundle, @"pid": @(pid), @"action": op, @"ref": node[@"ref"], @"dispatched": @YES});
}

}
