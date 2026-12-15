#import <Foundation/Foundation.h>

NSDictionary *EPInstallPackageInfo(NSURL *url);

typedef void (^EPStoreLookup)(NSURL *product,NSString *reason);
void EPFindStoreProduct(NSString *identifier,EPStoreLookup completion);
