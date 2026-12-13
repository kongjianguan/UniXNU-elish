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
    NSCache<NSString *, NSArray *> *paths = [NSCache new];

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
        paths.countLimit = 4096;
        timeout(1000);
        return true;
    }

    void restore() {
        [paths removeAllObjects];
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
    if ([value isKindOfClass:NSAttributedString.class] || [value isKindOfClass:NSClassFromString(@"AXAttributedString")])
        return [value string];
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

NSString *reference(int pid, NSArray *path, NSString *identifier, NSString *label, NSString *type) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:@[@(pid), path, identifier, label, type]
                                                  options:0 error:nullptr];
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.bytes, static_cast<CC_LONG>(data.length), digest);
    return [[NSData dataWithBytes:digest length:12] base64EncodedStringWithOptions:0];
}

NSDictionary *describe(id element, int pid, NSArray *path, NSInteger parent, NSInteger index) {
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

id resolve(id app, NSArray<NSNumber *> *path) {
    id element = app;
    for (NSNumber *part in path) {
        if (has(message<uint64_t>(element, "traits"), @"SecureTextField")) return nil;
        NSArray *children = message<id>(element, "children");
        if (part.unsignedIntegerValue >= children.count) return nil;
        element = children[part.unsignedIntegerValue];
    }
    return element;
}

struct Snapshot {
    const Connection &connection;
    int pid;
    NSDictionary *query;
    bool tree;
    NSMutableArray *nodes = [NSMutableArray array];
    NSMutableSet *seen = [NSMutableSet set];
    id target = nil;
    NSArray *targetPath = nil;
    const uint64_t deadline = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + 27 * NSEC_PER_SEC;

    bool candidate(id element, uint64_t bits, NSInteger parent) {
        if (query[@"type"] && ![query[@"type"] isEqual:(parent < 0 ? @"Application" : role(bits))]) return false;
        if (query[@"editing"] && [query[@"editing"] boolValue] != has(bits, @"IsEditing")) return false;
        if (query[@"selected"] && [query[@"selected"] boolValue] != has(bits, @"Selected")) return false;
        if (query[@"enabled"] && [query[@"enabled"] boolValue] == has(bits, @"NotEnabled")) return false;
        if (has(bits, @"SecureTextField")) return !query[@"identifier"] && !query[@"label"] && !query[@"value"];
        if (query[@"identifier"] && ![query[@"identifier"] isEqual:stringValue(message<id>(element, "identifier"))])
            return false;
        return !query[@"label"] || [query[@"label"] isEqual:stringValue(message<id>(element, "label"))];
    }

    void record(id element, NSArray *path, NSDictionary *node) {
        if (!tree && !matches(node, query)) return;
        [nodes addObject:node];
        [runtime().paths setObject:@[path, node[@"parent"], node[@"index"]] forKey:node[@"ref"]];
        target = element;
        targetPath = path;
    }

    int read(id app) {
        if (!query[@"ref"]) {
            const uint64_t readyBy = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) + 5 * NSEC_PER_SEC;
            for (;;) {
                int error = visit(app, @[], -1);
                if (error || seen.count >= 2) return error;
                if (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) >= readyBy) return ENODATA;
                for (NSDictionary *node in nodes) [runtime().paths removeObjectForKey:node[@"ref"]];
                [nodes removeAllObjects];
                [seen removeAllObjects];
                target = nil;
                targetPath = nil;
                usleep(200000);
                app = message<id>(runtime().element, "primaryApp");
                if (message<int>(app, "pid") != pid) return ESTALE;
            }
        }
        NSArray *entry = [runtime().paths objectForKey:query[@"ref"]];
        if (!entry) return ESTALE;
        id element = resolve(app, entry[0]);
        if (!element) return ESTALE;
        NSDictionary *node = describe(element, pid, entry[0], [entry[1] integerValue], [entry[2] integerValue]);
        if (![node[@"ref"] isEqual:query[@"ref"]]) return ESTALE;
        record(element, entry[0], node);
        return 0;
    }

    int visit(id element, NSArray *path, NSInteger parent) {
        if (!element || [seen containsObject:element]) return 0;
        if (path.count > 50 || seen.count >= 2048) return EOVERFLOW;
        if (!connection.alive()) return ECONNRESET;
        if (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) >= deadline) return ETIMEDOUT;
        NSInteger index = seen.count;
        [seen addObject:element];
        uint64_t bits = tree ? 0 : message<uint64_t>(element, "traits");
        if (tree || candidate(element, bits, parent)) {
            NSDictionary *node = describe(element, pid, path, parent, index);
            bits = [node[@"traits"] unsignedLongLongValue];
            record(element, path, node);
        }
        if (has(bits, @"SecureTextField")) return 0;
        NSArray *children = message<id>(element, "children");
        if (children && ![children isKindOfClass:NSArray.class]) return EPROTO;
        NSUInteger position = 0;
        for (id child in children) {
            @autoreleasepool {
                int error = visit(child, [path arrayByAddingObject:@(position++)], index);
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
    id system = nil, app = nil;
    NSString *bundle = nil;
    for (int attempt = 0; attempt < 20; ++attempt) {
        if (!connection.alive()) return failure(ECONNRESET, "AX client");
        system = message<id>(api.element, "systemApplication");
        if (message<int>(system, "pid") > 0) {
            if (message<bool>(system, "isScreenLocked")) return failure(EACCES, "AX screen locked");
            app = message<id>(api.element, "primaryApp");
            bundle = stringValue(message<id>(app, "bundleId"));
            if (message<int>(app, "pid") > 0 && bundle.length) break;
        }
        usleep(150000);
    }
    int pid = message<int>(app, "pid");
    if (pid <= 0 || !bundle.length || message<int>(system, "pid") <= 0) {
        id current = message<id>(message<id>(api.element, "systemWideElement"), "currentApplication");
        return {ENXIO, "AX primaryApp unavailable, system pid=" + std::to_string(message<int>(system, "pid")) +
                      " current pid=" + std::to_string(message<int>(current, "pid"))};
    }
    if (query[@"bundle"] && ![bundle isEqual:query[@"bundle"]]) return {ESTALE, "AX bundle mismatch"};
    Snapshot snapshot{connection, pid, query, tree};
    int error = snapshot.read(app);
    if (error == ESTALE) return {ESTALE, "AX stale reference, query controls again"};
    if (error) return failure(error, "AX traversal");
    id current = message<id>(api.element, "primaryApp");
    if (message<int>(current, "pid") != pid || ![bundle isEqual:message<id>(current, "bundleId")] ||
        message<bool>(system, "isScreenLocked")) return {ESTALE, "AX foreground changed"};
    if (tree || find) {
        NSArray *nodes = snapshot.nodes;
        return json(@{@"bundle": bundle, @"pid": @(pid), @"count": @(nodes.count), @"nodes": nodes});
    }
    if (snapshot.nodes.count != 1) {
        return {EINVAL, "AX expected one match, got " + std::to_string(snapshot.nodes.count)};
    }
    id target = snapshot.target;
    NSDictionary *node = snapshot.nodes.firstObject;
    if (![node[@"enabled"] boolValue] || [node[@"secure"] boolValue] || [node[@"parent"] integerValue] < 0)
        return failure(EPERM, "AX protected target");
    if (!connection.alive() || !message<bool>(target, "isValid")) return {ESTALE, "AX target unavailable"};
    NSDictionary *live = describe(target, pid, snapshot.targetPath, [node[@"parent"] integerValue],
                                  [node[@"index"] integerValue]);
    if (![node[@"ref"] isEqual:live[@"ref"]] || !matches(live, query) || ![live[@"enabled"] boolValue] ||
        [live[@"secure"] boolValue] || !connection.alive()) return {ESTALE, "AX target changed"};
    if (press && !message<bool>(target, "performAction:", 2010)) return failure(ENOTSUP, "AX activate");
    if (scroll && !message<bool>(target, "performAction:", [directions[args[3]] intValue]))
        return failure(ENOTSUP, "AX scroll");
    if (input) {
        uint64_t bits = [live[@"traits"] unsignedLongLongValue];
        if (has(bits, @"ReadOnly") || has(bits, @"SecureTextField") ||
            !(has(bits, @"SearchField") || has(bits, @"TextEntry") || has(bits, @"TextArea")))
            return failure(EPERM, "AX editable text required");
        message<void>(target, "setValue:", args[3]);
        for (int check = 0; check < 5; ++check) {
            usleep(150000);
            id front = message<id>(api.element, "primaryApp");
            if (!connection.alive() || message<int>(front, "pid") != pid ||
                message<bool>(system, "isScreenLocked")) return {ESTALE, "AX input foreground changed"};
            id field = resolve(front, snapshot.targetPath);
            if (!field) return {ESTALE, "AX input path changed"};
            NSDictionary *updated = describe(field, pid, snapshot.targetPath, [node[@"parent"] integerValue],
                                             [node[@"index"] integerValue]);
            if (![updated[@"ref"] isEqual:node[@"ref"]] || [updated[@"secure"] boolValue])
                return {ESTALE, "AX input field changed"};
            bool placeholder = !args[3].length && has(bits, @"SearchField") &&
                               [updated[@"value"] isEqual:updated[@"label"]] &&
                               NSEqualRanges(message<NSRange>(field, "selectedTextRange"), NSMakeRange(0, 0));
            if ([args[3] isEqual:updated[@"value"]] || placeholder) {
                return json(@{@"bundle": bundle, @"pid": @(pid), @"action": op, @"ref": node[@"ref"],
                              @"dispatched": @YES, @"verified": @YES});
            }
        }
        return failure(EIO, "AX input value not confirmed");
    }
    return json(@{@"bundle": bundle, @"pid": @(pid), @"action": op, @"ref": node[@"ref"], @"dispatched": @YES});
}

}
