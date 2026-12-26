#import "PrototypeImportViewController.h"
#import "PrototypeResourceInstaller.h"
#include <stdio.h>
#include <math.h>

static BOOL ImportWindowActive(UIWindow *window) {
    if (!window) return NO;
    UIWindowScene *scene = window.windowScene;
    return scene ? scene.activationState == UISceneActivationStateForegroundActive
                 : UIApplication.sharedApplication.applicationState == UIApplicationStateActive;
}

@implementation PrototypeImportViewController {
    UILabel *_status;
    UIProgressView *_progress;
    UIButton *_retry;
    BOOL _running;
    BOOL _finished;
    BOOL (^_ready)(void);
}
- (instancetype)initWithReady:(BOOL (^)(void))ready {
    if ((self = [super init])) _ready = [ready copy];
    return self;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    UILabel *title = [UILabel new];
    title.text = @"Import Game Files";
    title.accessibilityTraits |= UIAccessibilityTraitHeader;
    title.font = [UIFont boldSystemFontOfSize:24];
    title.textAlignment = NSTextAlignmentCenter;
    UILabel *help = [UILabel new];
    NSURL *manifestURL = [NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"dm/PrototypeData.manifest.json"];
    id json = [NSJSONSerialization JSONObjectWithData:[NSData dataWithContentsOfURL:manifestURL] ?: [NSData data]
        options:0 error:NULL];
    NSDictionary *manifest = [json isKindOfClass:NSDictionary.class] ? json : nil;
    NSUInteger partCount = [manifest[@"parts"] isKindOfClass:NSArray.class] ? [manifest[@"parts"] count] : 0;
    double storageGB = [manifest[@"total_bytes"] isKindOfClass:NSNumber.class] ? [manifest[@"total_bytes"] doubleValue] / 1000000000.0 : 0;
    NSString *device = UIDevice.currentDevice.userInterfaceIdiom == UIUserInterfaceIdiomPad ? @"iPad" : @"iPhone";
    NSString *folder = [NSBundle.mainBundle objectForInfoDictionaryKey:@"CFBundleDisplayName"] ?: @"Prototype";
    if (partCount && storageGB > 0) {
        help.text = [NSString stringWithFormat:
            @"In Files, copy all %lu PrototypeData parts to On My %@ → %@ or its ResourcePacks folder.\n"
            @"Keep the app open and leave at least %.1f GB free for unpacking.",
            (unsigned long)partCount, device, folder, ceil(storageGB * 10.0) / 10.0];
    } else {
        help.text = @"The app needs a valid game data manifest. Check your installation.";
    }
    help.numberOfLines = 0;
    help.font = [UIFont systemFontOfSize:15];
    help.textAlignment = NSTextAlignmentCenter;
    _status = [UILabel new];
    _status.numberOfLines = 0;
    _status.font = [UIFont systemFontOfSize:14];
    _status.textAlignment = NSTextAlignmentCenter;
    UIScrollView *statusScroll = [UIScrollView new];
    statusScroll.alwaysBounceVertical = YES;
    _status.translatesAutoresizingMaskIntoConstraints = NO;
    [statusScroll addSubview:_status];
    NSLayoutConstraint *statusHeight = [statusScroll.heightAnchor constraintEqualToConstant:88];
    statusHeight.priority = UILayoutPriorityDefaultHigh;
    [NSLayoutConstraint activateConstraints:@[
        [_status.topAnchor constraintEqualToAnchor:statusScroll.contentLayoutGuide.topAnchor],
        [_status.bottomAnchor constraintEqualToAnchor:statusScroll.contentLayoutGuide.bottomAnchor],
        [_status.leadingAnchor constraintEqualToAnchor:statusScroll.contentLayoutGuide.leadingAnchor],
        [_status.trailingAnchor constraintEqualToAnchor:statusScroll.contentLayoutGuide.trailingAnchor],
        [_status.widthAnchor constraintEqualToAnchor:statusScroll.frameLayoutGuide.widthAnchor],
        [statusScroll.heightAnchor constraintGreaterThanOrEqualToConstant:32],
        [statusScroll.heightAnchor constraintLessThanOrEqualToConstant:120],
        statusHeight
    ]];
    _progress = [UIProgressView new];
    _progress.accessibilityLabel = @"Current file progress";
    _retry = [UIButton buttonWithType:UIButtonTypeSystem];
    [_retry setTitle:@"Check Files and Resume" forState:UIControlStateNormal];
    [[_retry.heightAnchor constraintGreaterThanOrEqualToConstant:44] setActive:YES];
    [_retry addTarget:self action:@selector(startImport) forControlEvents:UIControlEventTouchUpInside];
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[title, help, _progress, statusScroll, _retry]];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = 12;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:stack];
    NSLayoutConstraint *preferredWidth = [stack.widthAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.widthAnchor multiplier:0.88];
    preferredWidth.priority = UILayoutPriorityDefaultHigh;
    [NSLayoutConstraint activateConstraints:@[
        [stack.centerXAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.centerXAnchor],
        [stack.centerYAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.centerYAnchor constant:-16],
        [stack.topAnchor constraintGreaterThanOrEqualToAnchor:self.view.safeAreaLayoutGuide.topAnchor constant:12],
        [stack.bottomAnchor constraintLessThanOrEqualToAnchor:self.view.safeAreaLayoutGuide.bottomAnchor constant:-48],
        [stack.widthAnchor constraintLessThanOrEqualToConstant:680],
        [stack.leadingAnchor constraintGreaterThanOrEqualToAnchor:self.view.safeAreaLayoutGuide.leadingAnchor constant:24],
        [stack.trailingAnchor constraintLessThanOrEqualToAnchor:self.view.safeAreaLayoutGuide.trailingAnchor constant:-24],
        preferredWidth
    ]];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(startImport)
        name:UISceneDidActivateNotification object:nil];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(startImport)
        name:UIApplicationDidBecomeActiveNotification object:nil];
}
- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    [self startImport];
}
- (void)dealloc { [NSNotificationCenter.defaultCenter removeObserver:self]; }
- (void)finishIfActive {
    if (!_finished || !_ready || !ImportWindowActive(self.view.window)) return;
    if (_ready()) _ready = nil;
    else {
        _finished = NO;
        _status.text = @"Check game/default.xex and game/00art.rcf, then try again.";
    }
}
- (void)startImport {
    [self finishIfActive];
    if (_running || _finished || !ImportWindowActive(self.view.window)) return;
    _running = YES;
    _retry.enabled = NO;
    _progress.progress = 0;
    _status.text = @"Checking game files…";
    UIApplication.sharedApplication.idleTimerDisabled = YES;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        @autoreleasepool {
            NSError *error = nil;
            NSURL *manifest = [NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"dm/PrototypeData.manifest.json"];
            NSURL *documents = [NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
            PrototypeResourceInstaller *installer = [[PrototypeResourceInstaller alloc] initWithManifestURL:manifest documentsURL:documents error:&error];
            BOOL ok = installer && [installer installWithProgress:^(NSString *phase, double fraction) {
                dispatch_async(dispatch_get_main_queue(), ^{
                    self->_status.text = phase;
                    self->_progress.progress = (float)fraction;
                });
            } error:&error];
            fprintf(stderr, "resources: %s\n", ok ? "ready" : error.localizedDescription.UTF8String);
            dispatch_async(dispatch_get_main_queue(), ^{
                self->_running = NO;
                self->_finished = ok;
                self->_retry.enabled = YES;
                UIApplication.sharedApplication.idleTimerDisabled = NO;
                if (ok) {
                    self->_status.text = @"Game files ready. Launching…";
                    self->_progress.progress = 1;
                    [self finishIfActive];
                } else {
                    self->_status.text = error.localizedDescription ?: @"Check that all parts finished copying and try again.";
                }
            });
        }
    });
}
@end
