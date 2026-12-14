#import "Forecast.h"
#include <objc/runtime.h>

@interface ELWeatherController : UITableViewController <UITextFieldDelegate>
@property(nonatomic, weak) UIButton *entry;
@end

@implementation ELWeatherController {
    ELForecast *_forecast;
    UITextField *_name;
    UIButton *_search;
    UILabel *_message;
    UIStackView *_header;
    NSArray<NSDictionary *> *_cities;
    NSURLSessionDataTask *_task;
    NSTimer *_timer;
    NSUInteger _revision;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"Open-Meteo";
    self.navigationItem.leftBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"系统天气" style:UIBarButtonItemStylePlain
        target:self action:@selector(close)];
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"刷新" style:UIBarButtonItemStylePlain
        target:self action:@selector(refresh)];
    self.tableView.keyboardDismissMode = UIScrollViewKeyboardDismissModeOnDrag;
    self.tableView.rowHeight = UITableViewAutomaticDimension;
    self.tableView.estimatedRowHeight = 46;
    _name = [UITextField new];
    _name.borderStyle = UITextBorderStyleRoundedRect;
    _name.returnKeyType = UIReturnKeySearch;
    _name.clearButtonMode = UITextFieldViewModeWhileEditing;
    _name.placeholder = @"输入城市名称";
    _name.accessibilityLabel = @"预报城市";
    _name.accessibilityIdentifier = @"elish.weather.city";
    _name.delegate = self;
    [_name addTarget:self action:@selector(editing) forControlEvents:UIControlEventEditingChanged];
    _search = [UIButton buttonWithType:UIButtonTypeSystem];
    _search.configuration = UIButtonConfiguration.filledButtonConfiguration;
    [_search setTitle:@"搜索" forState:UIControlStateNormal];
    [_search addTarget:self action:@selector(search) forControlEvents:UIControlEventTouchUpInside];
    _search.accessibilityIdentifier = @"elish.weather.search";
    [_search setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    UIStackView *input = [[UIStackView alloc] initWithArrangedSubviews:@[_name, _search]];
    input.spacing = 10;
    [input.heightAnchor constraintGreaterThanOrEqualToConstant:44].active = YES;
    _message = [UILabel new];
    _message.font = [UIFont preferredFontForTextStyle:UIFontTextStyleFootnote];
    _message.textColor = UIColor.secondaryLabelColor;
    _message.numberOfLines = 0;
    _header = [[UIStackView alloc] initWithArrangedSubviews:@[input, _message]];
    _header.axis = UILayoutConstraintAxisVertical;
    _header.spacing = 10;
    _header.layoutMarginsRelativeArrangement = YES;
    _header.layoutMargins = UIEdgeInsetsMake(12, 20, 12, 20);
    self.tableView.tableHeaderView = _header;
    _forecast = ELForecast.saved;
    [self update:nil];
}

- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    CGSize target = CGSizeMake(self.tableView.bounds.size.width, 0);
    CGSize size = [_header systemLayoutSizeFittingSize:target withHorizontalFittingPriority:UILayoutPriorityRequired
                          verticalFittingPriority:UILayoutPriorityFittingSizeLevel];
    if (fabs(_header.bounds.size.height - size.height) > .5) {
        _header.frame = (CGRect){CGPointZero, size};
        self.tableView.tableHeaderView = _header;
    }
}

- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    self.entry.hidden = YES;
    [self refreshIfNeeded];
    __weak ELWeatherController *weakSelf = self;
    _timer = [NSTimer scheduledTimerWithTimeInterval:60 repeats:YES block:^(NSTimer *timer) {
        [weakSelf refreshIfNeeded];
    }];
}

- (void)viewDidDisappear:(BOOL)animated {
    [super viewDidDisappear:animated];
    self.entry.hidden = NO;
    [_timer invalidate];
    [self cancel];
}

- (void)close {
    [self dismissViewControllerAnimated:YES completion:nil];
}

- (void)cancel {
    ++_revision;
    [_task cancel];
    _task = nil;
}

- (void)update:(NSString *)message {
    self.navigationItem.rightBarButtonItem.enabled = _forecast && !_task;
    _search.enabled = _name.text.length > 0 && !_task;
    _message.text = message ?: (_forecast ? [ELForecast cityLabel:_forecast.city] :
        @"搜索时向 Open-Meteo 发送城市名。选中后使用城市中心的预报，桌面天气组件同步显示。");
    [self.tableView reloadData];
    [self.view setNeedsLayout];
}

- (void)editing {
    [self cancel];
    _cities = nil;
    [self update:nil];
}

- (BOOL)textFieldShouldReturn:(UITextField *)textField {
    [self search];
    return YES;
}

- (void)search {
    NSString *query = [_name.text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    if (query.length < 2 || query.length > 100) {
        [self update:@"请输入 2 到 100 个字符的城市名"];
        return;
    }
    [_name resignFirstResponder];
    [self cancel];
    NSUInteger token = _revision;
    _cities = nil;
    _task = [ELForecast find:query completion:^(NSArray *cities, NSString *message) {
        if (self->_revision != token) return;
        self->_task = nil;
        self->_cities = cities;
        [self update:message ?: @"选择一个城市，应用和桌面天气组件将显示该城市的预报。"];
    }];
    [self update:@"正在查找城市…"];
}

- (void)refreshIfNeeded {
    if (_forecast && !_task && !_cities.count && !_name.text.length && _forecast.age >= 900 &&
        UIApplication.sharedApplication.applicationState == UIApplicationStateActive) [self refresh];
}

- (void)refresh { [self load:_forecast.city]; }

- (void)load:(NSDictionary *)city {
    if (!city) return;
    [self cancel];
    NSUInteger token = _revision;
    _task = [ELForecast fetch:city completion:^(ELForecast *result, NSString *issue) {
        if (self->_revision != token) return;
        self->_task = nil;
        if (issue) { [self update:issue]; return; }
        if (![result save]) { [self update:@"无法保存到天气共享目录"]; return; }
        self->_forecast = result;
        self->_cities = nil;
        self->_name.text = nil;
        [self update:nil];
        [self.tableView setContentOffset:CGPointMake(0, -self.tableView.adjustedContentInset.top) animated:NO];
    }];
    [self update:[NSString stringWithFormat:@"正在获取%@的预报…", city[@"name"]]];
}

- (NSInteger)numberOfSectionsInTableView:(UITableView *)tableView {
    return _cities.count || !_forecast ? 1 : 3;
}

- (NSInteger)tableView:(UITableView *)tableView numberOfRowsInSection:(NSInteger)section {
    if (_cities.count) return _cities.count;
    if (!_forecast) return 0;
    return section == 1 ? 7 : 1;
}

- (NSString *)tableView:(UITableView *)tableView titleForHeaderInSection:(NSInteger)section {
    if (section != 1) return nil;
    return @"七天预报     最低 / 最高";
}

- (UIView *)tableView:(UITableView *)tableView viewForFooterInSection:(NSInteger)section {
    if (section + 1 != tableView.numberOfSections) return nil;
    UITextView *credit = [UITextView new];
    credit.scrollEnabled = NO;
    credit.editable = NO;
    credit.backgroundColor = UIColor.clearColor;
    NSMutableAttributedString *text = [[NSMutableAttributedString alloc] initWithString:@"天气数据由 Open-Meteo 提供，地名来自 GeoNames。\nCC BY 4.0 · 气温以摄氏度取整，时间为城市当地时间。"
        attributes:@{NSFontAttributeName:[UIFont preferredFontForTextStyle:UIFontTextStyleCaption1],
                     NSForegroundColorAttributeName:UIColor.secondaryLabelColor}];
    NSDictionary *links = @{@"Open-Meteo":@"https://open-meteo.com/", @"GeoNames":@"https://www.geonames.org/",
                            @"CC BY 4.0":@"https://creativecommons.org/licenses/by/4.0/"};
    for (NSString *title in links) [text addAttribute:NSLinkAttributeName value:links[title] range:[text.string rangeOfString:title]];
    credit.attributedText = text;
    return credit;
}

- (UITableViewCell *)tableView:(UITableView *)tableView cellForRowAtIndexPath:(NSIndexPath *)path {
    UITableViewCell *cell = [[UITableViewCell alloc] initWithStyle:UITableViewCellStyleValue1 reuseIdentifier:nil];
    cell.selectionStyle = UITableViewCellSelectionStyleNone;
    UIListContentConfiguration *content = UIListContentConfiguration.valueCellConfiguration;
    if (_cities.count) {
        NSDictionary *city = _cities[path.row];
        content.text = [ELForecast cityLabel:city];
        cell.accessibilityIdentifier = [@"elish.weather.place." stringByAppendingString:[city[@"id"] stringValue]];
        cell.accessoryType = UITableViewCellAccessoryDisclosureIndicator;
        cell.selectionStyle = UITableViewCellSelectionStyleDefault;
    } else if (path.section == 0) {
        content = UIListContentConfiguration.subtitleCellConfiguration;
        content.text = [NSString stringWithFormat:@"%@   %@   %@", _forecast.title, _forecast.temperature, _forecast.conditions];
        content.textProperties.font = [UIFont systemFontOfSize:30 weight:UIFontWeightMedium];
        content.textProperties.color = UIColor.whiteColor;
        content.secondaryTextProperties.color = UIColor.whiteColor;
        content.secondaryTextProperties.numberOfLines = 0;
        content.secondaryTextProperties.font = [UIFont preferredFontForTextStyle:UIFontTextStyleSubheadline];
        NSDictionary *now = _forecast.current;
        NSString *stamp = (_forecast.age > 3600 || _forecast.age < -300) ? @"上次预报" : @"预报时间";
        content.secondaryText = [NSString stringWithFormat:@"%@\n体感 %.0f°   湿度 %@%%   风速 %.1f km/h\n%@  %@", _forecast.range,
            [now[@"apparent_temperature"] doubleValue], now[@"relative_humidity_2m"], [now[@"wind_speed_10m"] doubleValue],
            stamp, _forecast.localTime];
        content.directionalLayoutMargins = NSDirectionalEdgeInsetsMake(18, 18, 18, 18);
        content.textToSecondaryTextVerticalPadding = 10;
        cell.backgroundColor = _forecast.sky;
        cell.accessibilityIdentifier = @"elish.weather.current";
    } else if (path.section == 1) {
        content.text = [_forecast day:path.row];
        content.secondaryText = [_forecast descriptionForDay:path.row];
        content.secondaryTextProperties.color = UIColor.labelColor;
    } else {
        content.text = @"停用 Open-Meteo 并清除城市";
        content.textProperties.color = UIColor.systemRedColor;
        cell.accessibilityIdentifier = @"elish.weather.disable";
        cell.selectionStyle = UITableViewCellSelectionStyleDefault;
    }
    cell.contentConfiguration = content;
    cell.isAccessibilityElement = YES;
    cell.accessibilityLabel = content.text;
    cell.accessibilityValue = content.secondaryText;
    if (_cities.count || path.section == 2) cell.accessibilityTraits = UIAccessibilityTraitButton;
    return cell;
}

- (void)tableView:(UITableView *)tableView didSelectRowAtIndexPath:(NSIndexPath *)path {
    [tableView deselectRowAtIndexPath:path animated:YES];
    if (_cities.count) { [self load:_cities[path.row]]; return; }
    if (path.section != 2) return;
    [self cancel];
    if (![ELForecast remove]) { [self update:@"无法清除天气数据"]; return; }
    _forecast = nil;
    [self close];
}
@end

static void showForecast(UIButton *entry) {
    UIViewController *root = entry.window.rootViewController;
    if (!root.viewIfLoaded.window || root.presentedViewController) return;
    ELWeatherController *locations = [[ELWeatherController alloc] initWithStyle:UITableViewStyleInsetGrouped];
    locations.entry = entry;
    UINavigationController *page = [[UINavigationController alloc] initWithRootViewController:locations];
    page.modalPresentationStyle = UIModalPresentationFormSheet;
    page.preferredContentSize = CGSizeMake(540, 740);
    [root presentViewController:page animated:YES completion:nil];
}

static void attach(UIWindow *window) {
    static char added;
    if (!window.isKeyWindow || window.windowLevel != UIWindowLevelNormal || !window.rootViewController ||
        ![window.windowScene.session.role isEqualToString:UIWindowSceneSessionRoleApplication] ||
        objc_getAssociatedObject(window, &added)) return;
    UIButtonConfiguration *config = UIButtonConfiguration.tintedButtonConfiguration;
    config.title = @"Open-Meteo";
    config.baseForegroundColor = UIColor.whiteColor;
    config.baseBackgroundColor = UIColor.systemBlueColor;
    config.background.backgroundColor = [UIColor colorWithRed:.04 green:.27 blue:.45 alpha:.97];
    config.cornerStyle = UIButtonConfigurationCornerStyleCapsule;
    UIButton *entry = [UIButton buttonWithConfiguration:config primaryAction:[UIAction actionWithHandler:^(UIAction *action) {
        showForecast(action.sender);
    }]];
    entry.accessibilityIdentifier = @"elish.weather.open";
    entry.translatesAutoresizingMaskIntoConstraints = NO;
    [window addSubview:entry];
    [NSLayoutConstraint activateConstraints:@[
        [entry.trailingAnchor constraintEqualToAnchor:window.safeAreaLayoutGuide.trailingAnchor constant:-18],
        [entry.bottomAnchor constraintEqualToAnchor:window.safeAreaLayoutGuide.bottomAnchor constant:-16],
        [entry.heightAnchor constraintGreaterThanOrEqualToConstant:44]
    ]];
    objc_setAssociatedObject(window, &added, entry, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (ELForecast.saved) dispatch_async(dispatch_get_main_queue(), ^{ showForecast(entry); });
}

void ELInstallWeatherApp(void) {
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    [center addObserverForName:UIWindowDidBecomeKeyNotification object:nil queue:NSOperationQueue.mainQueue
                    usingBlock:^(NSNotification *event) { attach(event.object); }];
    for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
        if ([scene isKindOfClass:UIWindowScene.class]) attach(((UIWindowScene *)scene).keyWindow);
    }
}
