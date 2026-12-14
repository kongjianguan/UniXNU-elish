#import "Forecast.h"
#include <notify.h>
#include <os/log.h>

const char * const ELForecastChanged = "local.elish.weather.forecast-changed";

static NSURL *archiveURL(void) {
    NSURL *container = [NSFileManager.defaultManager containerURLForSecurityApplicationGroupIdentifier:@"group.com.apple.weather"];
    return [container URLByAppendingPathComponent:@"local.elish.forecast.plist"];
}

static BOOL number(id value, double low, double high) {
    return [value isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)value) != CFBooleanGetTypeID() &&
           [value doubleValue] >= low && [value doubleValue] <= high;
}

static BOOL text(id value) {
    return [value isKindOfClass:NSString.class] && [value length] > 0 && [value length] <= 160;
}

static BOOL validCity(NSDictionary *city) {
    return [city isKindOfClass:NSDictionary.class] && text(city[@"name"]) && text(city[@"country"]) &&
           (!city[@"admin1"] || text(city[@"admin1"])) && number(city[@"latitude"], -90, 90) &&
           number(city[@"longitude"], -180, 180) && number(city[@"id"], 1, INT32_MAX);
}

static NSString *condition(NSNumber *code) {
    switch (code.integerValue) {
        case 0: return @"晴";
        case 1: return @"晴间多云";
        case 2: return @"多云";
        case 3: return @"阴";
        case 45: case 48: return @"雾";
        case 51: case 53: case 55: return @"毛毛雨";
        case 56: case 57: case 66: case 67: return @"冻雨";
        case 61: return @"小雨";
        case 63: return @"中雨";
        case 65: return @"大雨";
        case 71: return @"小雪";
        case 73: return @"中雪";
        case 75: return @"大雪";
        case 77: return @"米雪";
        case 80: case 81: case 82: return @"阵雨";
        case 85: case 86: return @"阵雪";
        case 95: return @"雷雨";
        case 96: case 99: return @"雷雨伴冰雹";
        default: return [NSString stringWithFormat:@"WMO %@", code];
    }
}

static NSURLSessionDataTask *request(NSString *address, NSDictionary *parameters,
                                     void (^completion)(NSDictionary *, NSString *)) {
    NSURLComponents *parts = [NSURLComponents componentsWithString:address];
    NSMutableArray *items = [NSMutableArray array];
    for (NSString *key in parameters) {
        [items addObject:[NSURLQueryItem queryItemWithName:key value:parameters[key]]];
    }
    parts.queryItems = items;
    static NSURLSession *session;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        NSURLSessionConfiguration *settings = NSURLSessionConfiguration.ephemeralSessionConfiguration;
        settings.HTTPShouldSetCookies = NO;
        settings.URLCredentialStorage = nil;
        settings.timeoutIntervalForRequest = 15;
        settings.timeoutIntervalForResource = 22;
        session = [NSURLSession sessionWithConfiguration:settings];
    });
    NSURLSessionDataTask *task = [session dataTaskWithURL:parts.URL completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
        NSInteger status = [(NSHTTPURLResponse *)response statusCode];
        NSString *issue = error.localizedDescription;
        NSDictionary *json = nil;
        if (!error && status != 200) issue = [NSString stringWithFormat:@"预报服务返回 HTTP %ld", (long)status];
        if (!issue) {
            json = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
            if (![json isKindOfClass:NSDictionary.class]) issue = @"无法读取服务响应";
        }
        os_log(OS_LOG_DEFAULT, "Elish weather HTTP %{public}ld error %{public}ld", (long)status, (long)error.code);
        dispatch_async(dispatch_get_main_queue(), ^{ completion(json, issue); });
    }];
    [task resume];
    return task;
}

@implementation ELForecast {
    NSString *_timeZone;
}

+ (NSString *)cityLabel:(NSDictionary *)city {
    NSMutableOrderedSet *labels = [NSMutableOrderedSet orderedSetWithObject:city[@"name"]];
    if (city[@"admin1"]) [labels addObject:city[@"admin1"]];
    [labels addObject:city[@"country"]];
    return [labels.array componentsJoinedByString:@"，"];
}

+ (NSURLSessionDataTask *)find:(NSString *)name completion:(void (^)(NSArray *, NSString *))completion {
    return request(@"https://geocoding-api.open-meteo.com/v1/search", @{
        @"name":name, @"count":@"12", @"language":@"zh", @"format":@"json"
    }, ^(NSDictionary *json, NSString *issue) {
        if (issue) { completion(nil, issue); return; }
        NSMutableArray *cities = [NSMutableArray array];
        if ([json[@"results"] isKindOfClass:NSArray.class]) {
            for (NSDictionary *city in json[@"results"]) {
                if (!validCity(city)) continue;
                NSMutableDictionary *entry = [NSMutableDictionary dictionary];
                for (NSString *key in @[@"name", @"admin1", @"country", @"latitude", @"longitude", @"id"]) entry[key] = city[key];
                [cities addObject:entry];
            }
        }
        completion(cities, cities.count ? nil : @"没有找到城市，请输入完整名称");
    });
}

+ (NSURLSessionDataTask *)fetch:(NSDictionary *)city completion:(void (^)(ELForecast *, NSString *))completion {
    return request(@"https://api.open-meteo.com/v1/forecast", @{
        @"latitude":[NSString stringWithFormat:@"%.2f", [city[@"latitude"] doubleValue]],
        @"longitude":[NSString stringWithFormat:@"%.2f", [city[@"longitude"] doubleValue]],
        @"current":@"temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,is_day,wind_speed_10m",
        @"daily":@"weather_code,temperature_2m_max,temperature_2m_min", @"forecast_days":@"7",
        @"timezone":@"auto", @"timeformat":@"unixtime"
    }, ^(NSDictionary *json, NSString *issue) {
        if (issue) { completion(nil, issue); return; }
        ELForecast *result = [[self alloc] initWithCity:city data:json];
        if (!result || result.age < -300 || result.age > 3600) {
            completion(nil, @"预报内容不完整或时间已过期");
            return;
        }
        completion(result, nil);
    });
}

- (instancetype)initWithCity:(NSDictionary *)city data:(NSDictionary *)data {
    self = [super init];
    if (!self || !validCity(city) || !text(data[@"timezone"]) || ![NSTimeZone timeZoneWithName:data[@"timezone"]]) return nil;
    NSDictionary *current = data[@"current"], *daily = data[@"daily"];
    if (![current isKindOfClass:NSDictionary.class] || ![daily isKindOfClass:NSDictionary.class] ||
        !number(current[@"temperature_2m"], -100, 70) || !number(current[@"apparent_temperature"], -150, 100) ||
        !number(current[@"relative_humidity_2m"], 0, 100) || !number(current[@"wind_speed_10m"], 0, 600) ||
        !number(current[@"weather_code"], 0, 99) || !number(current[@"is_day"], 0, 1) ||
        !number(current[@"time"], 1, 1e10)) return nil;
    for (NSString *key in @[@"time", @"weather_code", @"temperature_2m_min", @"temperature_2m_max"]) {
        if (![daily[key] isKindOfClass:NSArray.class] || [daily[key] count] != 7) return nil;
    }
    for (NSUInteger index = 0; index < 7; index++) {
        if (!number(daily[@"time"][index], 1, 1e10) || !number(daily[@"weather_code"][index], 0, 99) ||
            !number(daily[@"temperature_2m_min"][index], -100, 70) || !number(daily[@"temperature_2m_max"][index], -100, 70)) return nil;
    }
    _city = [city copy];
    _timeZone = [data[@"timezone"] copy];
    _current = [current copy];
    _daily = [daily copy];
    return self;
}

+ (instancetype)saved {
    NSURL *url = archiveURL();
    if (!url) {
        os_log_error(OS_LOG_DEFAULT, "Weather group unavailable");
        return nil;
    }
    NSError *error = nil;
    NSDictionary *data = [NSDictionary dictionaryWithContentsOfURL:url error:&error];
    if (error && error.code != NSFileReadNoSuchFileError)
        os_log_error(OS_LOG_DEFAULT, "Weather group read error %{public}ld", (long)error.code);
    return [[self alloc] initWithCity:data[@"city"] data:data];
}

- (BOOL)save {
    NSURL *url = archiveURL();
    if (!url) return NO;
    NSDictionary *record = @{@"city":_city, @"timezone":_timeZone, @"current":_current, @"daily":_daily};
    NSData *data = [NSPropertyListSerialization dataWithPropertyList:record format:NSPropertyListBinaryFormat_v1_0 options:0 error:nil];
    if (![data writeToURL:url options:NSDataWritingAtomic | NSDataWritingFileProtectionComplete error:nil]) return NO;
    notify_post(ELForecastChanged);
    return YES;
}

+ (BOOL)remove {
    NSURL *url = archiveURL();
    if (!url || ![NSFileManager.defaultManager removeItemAtURL:url error:nil]) return NO;
    notify_post(ELForecastChanged);
    return YES;
}

- (NSString *)title { return _city[@"name"]; }
- (NSTimeInterval)age { return NSDate.date.timeIntervalSince1970 - [_current[@"time"] doubleValue]; }
- (NSString *)conditions { return condition(_current[@"weather_code"]); }
- (NSString *)temperature { return [NSString stringWithFormat:@"%.0f°", [_current[@"temperature_2m"] doubleValue]]; }
- (NSString *)range {
    return [NSString stringWithFormat:@"最高 %.0f°   最低 %.0f°", [_daily[@"temperature_2m_max"][0] doubleValue],
            [_daily[@"temperature_2m_min"][0] doubleValue]];
}
- (UIColor *)sky {
    if (![_current[@"is_day"] boolValue]) return [UIColor colorWithRed:.1 green:.16 blue:.29 alpha:1];
    return [_current[@"weather_code"] integerValue] <= 2 ? [UIColor colorWithRed:.08 green:.4 blue:.68 alpha:1] :
           [UIColor colorWithRed:.2 green:.33 blue:.43 alpha:1];
}
- (NSString *)date:(NSNumber *)time pattern:(NSString *)pattern {
    NSDateFormatter *format = [NSDateFormatter new];
    format.locale = [NSLocale localeWithLocaleIdentifier:@"zh_CN"];
    format.timeZone = [NSTimeZone timeZoneWithName:_timeZone];
    format.dateFormat = pattern;
    return [format stringFromDate:[NSDate dateWithTimeIntervalSince1970:time.doubleValue]];
}
- (NSString *)localTime { return [self date:_current[@"time"] pattern:@"M月d日 HH:mm"]; }
- (NSString *)day:(NSUInteger)index { return [self date:_daily[@"time"][index] pattern:@"M/d EEE"]; }
- (NSString *)descriptionForDay:(NSUInteger)index {
    return [NSString stringWithFormat:@"%@    %.0f° / %.0f°", condition(_daily[@"weather_code"][index]),
            [_daily[@"temperature_2m_min"][index] doubleValue], [_daily[@"temperature_2m_max"][index] doubleValue]];
}
@end

__attribute__((constructor)) static void configureForecast(void) {
    NSString *bundle = NSBundle.mainBundle.bundleIdentifier;
    if ([bundle isEqualToString:@"com.apple.weather"]) ELInstallWeatherApp();
    if ([bundle isEqualToString:@"com.apple.springboard"]) ELInstallWeatherWidget();
}
