#import <UIKit/UIKit.h>

// Read after the launcher returns, before building the engine arguments.
FOUNDATION_EXPORT NSString *PXGraphicsProfile(void);

@interface PrototypeImportViewController : UIViewController
- (instancetype)initWithReady:(BOOL (^)(void))ready;
@end
