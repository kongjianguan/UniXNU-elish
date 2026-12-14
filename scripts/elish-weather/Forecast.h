#import <UIKit/UIKit.h>

extern const char * const ELForecastChanged;

@interface ELForecast : NSObject
@property(nonatomic, readonly) NSDictionary *city;
@property(nonatomic, readonly) NSDictionary *current;
@property(nonatomic, readonly) NSDictionary *daily;
@property(nonatomic, readonly) NSString *title;
@property(nonatomic, readonly) NSString *conditions;
@property(nonatomic, readonly) NSString *temperature;
@property(nonatomic, readonly) NSString *range;
@property(nonatomic, readonly) NSString *localTime;
@property(nonatomic, readonly) NSTimeInterval age;
+ (instancetype)saved;
+ (BOOL)remove;
- (BOOL)save;
- (NSString *)day:(NSUInteger)index;
- (NSString *)descriptionForDay:(NSUInteger)index;
- (UIColor *)sky;
+ (NSString *)cityLabel:(NSDictionary *)city;
+ (NSURLSessionDataTask *)find:(NSString *)name completion:(void (^)(NSArray *, NSString *))completion;
+ (NSURLSessionDataTask *)fetch:(NSDictionary *)city completion:(void (^)(ELForecast *, NSString *))completion;
@end

void ELInstallWeatherApp(void);
void ELInstallWeatherWidget(void);
