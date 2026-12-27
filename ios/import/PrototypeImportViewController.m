#import "PrototypeImportViewController.h"
#import "PrototypeResourceInstaller.h"
#import "PrototypeLanguage.h"
#include <stdio.h>
#include <math.h>

static NSString *const PXGraphicsProfileKey = @"PrototypeXGraphicsProfile";

static NSArray<NSString *> *GraphicsProfiles(void) {
    return @[@"auto", @"low", @"performance", @"balanced", @"quality"];
}

NSString *PXGraphicsProfile(void) {
    NSString *saved = [NSUserDefaults.standardUserDefaults stringForKey:PXGraphicsProfileKey];
    return saved && [GraphicsProfiles() containsObject:saved] ? saved : @"auto";
}

static BOOL ImportWindowActive(UIWindow *window) {
    if (!window) return NO;
    UIWindowScene *scene = window.windowScene;
    return scene ? scene.activationState == UISceneActivationStateForegroundActive
                 : UIApplication.sharedApplication.applicationState == UIApplicationStateActive;
}

static UILabel *LauncherLabel(UIFontTextStyle style) {
    UILabel *label = [UILabel new];
    label.font = [UIFont preferredFontForTextStyle:style];
    label.adjustsFontForContentSizeCategory = YES;
    label.textAlignment = NSTextAlignmentCenter;
    label.numberOfLines = 0;
    return label;
}

// Keep the original credits on both the launcher and the SDL recovery screen.
NSString *PrototypeLauncherCredits(void) {
    return PXLocalized(
        @"Prototype X by MftFM · Original iOS port by hyc1743\nSwitch port by fungalspores · Native renderer by penettrator\nReXGlue contributors · Apple graphics by MoltenVK",
        @"پروتوتایپ ایکس از \u2066MftFM\u2069 · نسخهٔ اولیهٔ \u2066iOS\u2069 از \u2066hyc1743\u2069\nنسخهٔ سوییچ از \u2066fungalspores\u2069 · رندر بومی از \u2066penettrator\u2069\nمشارکت‌کنندگان \u2066ReXGlue\u2069 · گرافیک اپل با \u2066MoltenVK\u2069",
        @"Prototype X 由 MftFM 制作 · 原始 iOS 移植由 hyc1743 完成\nSwitch 移植由 fungalspores 完成 · 原生渲染器由 penettrator 开发\nReXGlue 贡献者 · Apple 图形支持由 MoltenVK 提供");
}

@implementation PrototypeImportViewController {
    UILabel *_languageLabel, *_help, *_status, *_credits;
    UISegmentedControl *_language;
    UIProgressView *_progress;
    UIButton *_graphics, *_action;
    NSUInteger _partCount;
    double _storageGB;
    BOOL _running, _finished, _changedDuringImport, _needsRecheck;
    BOOL (^_ready)(void);
}

- (instancetype)initWithReady:(BOOL (^)(void))ready {
    if ((self = [super init])) _ready = [ready copy];
    return self;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    NSURL *manifestURL = [NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"dm/PrototypeData.manifest.json"];
    id json = [NSJSONSerialization JSONObjectWithData:[NSData dataWithContentsOfURL:manifestURL] ?: [NSData data]
        options:0 error:NULL];
    NSDictionary *manifest = [json isKindOfClass:NSDictionary.class] ? json : nil;
    _partCount = [manifest[@"parts"] isKindOfClass:NSArray.class] ? [manifest[@"parts"] count] : 0;
    _storageGB = [manifest[@"total_bytes"] isKindOfClass:NSNumber.class] ? [manifest[@"total_bytes"] doubleValue] / 1000000000.0 : 0;

    UILabel *title = LauncherLabel(UIFontTextStyleTitle1);
    title.text = @"Prototype X";
    title.accessibilityTraits |= UIAccessibilityTraitHeader;
    _languageLabel = LauncherLabel(UIFontTextStyleSubheadline);
    _language = [[UISegmentedControl alloc] initWithItems:@[@"English", @"Persian", @"Chinese"]];
    _language.accessibilityIdentifier = @"launcher.language";
    [_language addTarget:self action:@selector(languageChanged:) forControlEvents:UIControlEventValueChanged];
    _graphics = [UIButton buttonWithConfiguration:UIButtonConfiguration.tintedButtonConfiguration primaryAction:nil];
    _graphics.accessibilityIdentifier = @"launcher.graphics";
    _graphics.showsMenuAsPrimaryAction = YES;
    _help = LauncherLabel(UIFontTextStyleSubheadline);
    _status = LauncherLabel(UIFontTextStyleHeadline);
    _status.accessibilityIdentifier = @"launcher.status";
    _progress = [UIProgressView new];
    _action = [UIButton buttonWithConfiguration:UIButtonConfiguration.filledButtonConfiguration primaryAction:nil];
    _action.accessibilityIdentifier = @"launcher.action";
    [_action addTarget:self action:@selector(performAction) forControlEvents:UIControlEventTouchUpInside];
    _credits = LauncherLabel(UIFontTextStyleCaption1);
    _credits.textColor = UIColor.secondaryLabelColor;

    // Scroll the whole panel on compact landscape displays or large Dynamic Type.
    UIScrollView *scroll = [UIScrollView new];
    scroll.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:scroll];
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:
        @[title, _languageLabel, _language, _graphics, _status, _progress, _help, _action, _credits]];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = 10;
    [stack setCustomSpacing:4 afterView:_languageLabel];
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [scroll addSubview:stack];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    UILayoutGuide *content = scroll.contentLayoutGuide;
    UILayoutGuide *frame = scroll.frameLayoutGuide;
    NSLayoutConstraint *fit = [content.heightAnchor constraintEqualToAnchor:frame.heightAnchor];
    fit.priority = UILayoutPriorityDefaultLow;
    NSLayoutConstraint *width = [stack.widthAnchor constraintEqualToAnchor:frame.widthAnchor constant:-40];
    width.priority = UILayoutPriorityDefaultHigh;
    [NSLayoutConstraint activateConstraints:@[
        [scroll.topAnchor constraintEqualToAnchor:safe.topAnchor],
        [scroll.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor],
        [scroll.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [scroll.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [content.widthAnchor constraintEqualToAnchor:frame.widthAnchor],
        [content.heightAnchor constraintGreaterThanOrEqualToAnchor:frame.heightAnchor], fit,
        [stack.centerXAnchor constraintEqualToAnchor:content.centerXAnchor],
        [stack.centerYAnchor constraintEqualToAnchor:content.centerYAnchor],
        [stack.topAnchor constraintGreaterThanOrEqualToAnchor:content.topAnchor constant:12],
        [stack.bottomAnchor constraintLessThanOrEqualToAnchor:content.bottomAnchor constant:-12],
        [stack.widthAnchor constraintLessThanOrEqualToConstant:560], width,
        [stack.widthAnchor constraintLessThanOrEqualToAnchor:frame.widthAnchor constant:-24],
        [_language.heightAnchor constraintGreaterThanOrEqualToConstant:44],
        [_graphics.heightAnchor constraintGreaterThanOrEqualToConstant:44],
        [_action.heightAnchor constraintGreaterThanOrEqualToConstant:44]
    ]];
    [self updateLanguage];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(activated:)
        name:UISceneDidActivateNotification object:nil];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(activated:)
        name:UIApplicationDidBecomeActiveNotification object:nil];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(backgrounded:)
        name:UIApplicationDidEnterBackgroundNotification object:nil];
}

- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    [self startImport];
}
- (void)backgrounded:(NSNotification *)notification {
    // Files can change while the launcher is away. Recheck the receipt on return.
    _needsRecheck = YES;
    _finished = NO;
    _action.enabled = NO;
}
- (void)activated:(NSNotification *)notification { [self startImport]; }
- (void)dealloc { [NSNotificationCenter.defaultCenter removeObserver:self]; }

- (void)updateGraphicsMenu {
    NSString *label = PXLocalized(@"Graphics", @"گرافیک", @"画质");
    NSString *selected = PXGraphicsProfile();
    NSDictionary<NSString *, NSString *> *titles = @{
        @"auto": PXLocalized(@"Automatic", @"خودکار", @"自动"),
        @"low": PXLocalized(@"Low · 640 × 352", @"پایین · \u2066640 × 352\u2069", @"低画质 · 640 × 352"),
        @"performance": PXLocalized(@"Performance · 800 × 448", @"عملکرد · \u2066800 × 448\u2069", @"流畅 · 800 × 448"),
        @"balanced": PXLocalized(@"Balanced · 960 × 544", @"متعادل · \u2066960 × 544\u2069", @"均衡 · 960 × 544"),
        @"quality": PXLocalized(@"Quality · 1280 × 720", @"کیفیت · \u20661280 × 720\u2069", @"高清 · 1280 × 720")
    };
    NSMutableArray<UIMenuElement *> *items = [NSMutableArray array];
    __weak typeof(self) weakSelf = self;
    for (NSString *profile in GraphicsProfiles()) {
        UIAction *choice = [UIAction actionWithTitle:titles[profile] image:nil identifier:profile
            handler:^(UIAction *action) {
                [NSUserDefaults.standardUserDefaults setObject:profile forKey:PXGraphicsProfileKey];
                [weakSelf updateGraphicsMenu];
            }];
        if ([profile isEqualToString:@"auto"]) {
            choice.subtitle = PXLocalized(@"Chooses a preset for your GPU", @"انتخاب متناسب با پردازندهٔ گرافیکی", @"根据图形处理器自动选择");
        }
        choice.state = [selected isEqualToString:profile] ? UIMenuElementStateOn : UIMenuElementStateOff;
        [items addObject:choice];
    }
    _graphics.menu = [UIMenu menuWithTitle:label image:nil identifier:nil options:UIMenuOptionsSingleSelection children:items];
    UIButtonConfiguration *button = _graphics.configuration;
    button.image = [UIImage systemImageNamed:@"slider.horizontal.3"];
    button.imagePadding = 8;
    button.titleLineBreakMode = NSLineBreakByWordWrapping;
    button.title = [NSString stringWithFormat:@"%@ · %@", label, titles[selected]];
    _graphics.configuration = button;
    _graphics.accessibilityLabel = label;
    _graphics.accessibilityValue = titles[selected];
}

- (void)languageChanged:(UISegmentedControl *)sender {
    NSInteger index = sender.selectedSegmentIndex;
    if (index < 0 || index > 2) return;
    PXSetLanguage(@[@"en", @"fa", @"zh-Hans"][index]);
    // The installer can reuse a preformatted phase for an entire file. Show
    // localized progress without restarting a multi-gigabyte transfer.
    _changedDuringImport = _running;
    [self updateLanguage];
    if (!_running && !_finished) {
        _status.text = PXLocalized(@"Check your game files, then try again.",
                                   @"فایل‌های بازی را بررسی کنید و دوباره تلاش کنید.",
                                   @"请检查游戏文件，然后重试。");
    }
}

- (void)updateLanguage {
    NSString *language = PXLanguage();
    BOOL rtl = [language isEqualToString:@"fa"];
    self.view.semanticContentAttribute = rtl ? UISemanticContentAttributeForceRightToLeft
                                            : UISemanticContentAttributeForceLeftToRight;
    _language.selectedSegmentIndex = rtl ? 1 : ([language isEqualToString:@"zh-Hans"] ? 2 : 0);
    [_language setTitle:PXLocalized(@"English", @"انگلیسی", @"英语") forSegmentAtIndex:0];
    [_language setTitle:PXLocalized(@"Persian", @"فارسی", @"波斯语") forSegmentAtIndex:1];
    [_language setTitle:PXLocalized(@"Chinese", @"چینی", @"简体中文") forSegmentAtIndex:2];
    _languageLabel.text = PXLocalized(@"Launcher language", @"زبان راه‌انداز", @"启动器语言");
    _language.accessibilityLabel = _languageLabel.text;
    [self updateGraphicsMenu];
    _progress.accessibilityLabel = PXLocalized(@"Current file progress", @"پیشرفت فایل فعلی", @"当前文件进度");
    _credits.text = PrototypeLauncherCredits();
    for (UIView *view in @[_languageLabel, _language, _graphics, _status, _progress, _help, _action, _credits])
        view.accessibilityLanguage = language;
    NSString *device = UIDevice.currentDevice.userInterfaceIdiom == UIUserInterfaceIdiomPad ? @"iPad" : @"iPhone";
    NSString *folder = [NSBundle.mainBundle objectForInfoDictionaryKey:@"CFBundleDisplayName"] ?: @"Prototype";
    if (_partCount && _storageGB > 0) {
        _help.text = [NSString stringWithFormat:PXLocalized(
            @"In Files, copy all %lu PrototypeData parts to On My %@ → %@ or its ResourcePacks folder. Keep the app open and leave at least %.1f GB free for unpacking.",
            @"در برنامهٔ Files، هر %lu بخش \u2066PrototypeData\u2069 را در مسیر \u2066On My %@ → %@\u2069 یا پوشهٔ \u2066ResourcePacks\u2069 داخل آن کپی کنید. برنامه را باز نگه دارید و حداقل %.1f گیگابایت فضا برای استخراج خالی بگذارید.",
            @"在“文件”中，将全部 %lu 个 PrototypeData 分卷复制到“我的 %@”→“%@”或其中的 ResourcePacks 文件夹。请保持应用打开，并预留至少 %.1f GB 空间用于解包。"),
            (unsigned long)_partCount, device, folder, ceil(_storageGB * 10.0) / 10.0];
    } else {
        _help.text = PXLocalized(@"The game file list is invalid. Check your installation.",
                                 @"فهرست فایل‌های بازی معتبر نیست. نصب برنامه را بررسی کنید.",
                                 @"游戏文件清单无效。请检查应用安装。");
    }
    [self updateState];
}

- (void)updateState {
    _help.hidden = _finished;
    _progress.hidden = !_running;
    _action.enabled = !_running && _ready != nil;
    UIButtonConfiguration *button = _action.configuration;
    button.title = _finished ? PXLocalized(@"Start Game", @"شروع بازی", @"开始游戏")
                   : _running ? PXLocalized(@"Preparing…", @"در حال آماده‌سازی…", @"正在准备…")
                              : PXLocalized(@"Check Files and Resume", @"بررسی فایل‌ها و ادامه", @"重新检查并继续");
    _action.configuration = button;
    if (_finished) _status.text = PXLocalized(@"Game files ready", @"فایل‌های بازی آماده‌اند", @"游戏文件已就绪");
    else if (_running) _status.text = PXLocalized(@"Preparing game files…", @"در حال آماده‌سازی فایل‌های بازی…", @"正在准备游戏文件…");
}

- (void)performAction {
    if (!_finished) { [self startImport]; return; }
    if (!_ready || _running || !ImportWindowActive(self.view.window)) return;
    _action.enabled = NO;
    if (_ready()) _ready = nil;
    else {
        _finished = NO;
        [self updateState];
        _status.text = PXLocalized(@"Check game/default.xex and game/00art.rcf, then try again.",
                                   @"فایل‌های \u2066game/default.xex\u2069 و \u2066game/00art.rcf\u2069 را بررسی کنید و دوباره تلاش کنید.",
                                   @"请检查 game/default.xex 和 game/00art.rcf，然后重试。");
    }
}

- (void)startImport {
    if (_running || _finished || !ImportWindowActive(self.view.window)) return;
    _needsRecheck = NO;
    _running = YES;
    _changedDuringImport = NO;
    _progress.progress = 0;
    [self updateState];
    UIApplication.sharedApplication.idleTimerDisabled = YES;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        @autoreleasepool {
            NSError *error = nil;
            NSURL *manifest = [NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"dm/PrototypeData.manifest.json"];
            NSURL *documents = [NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
            PrototypeResourceInstaller *installer = [[PrototypeResourceInstaller alloc] initWithManifestURL:manifest documentsURL:documents error:&error];
            BOOL ok = installer && [installer installWithProgress:^(NSString *phase, double fraction) {
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (!self->_changedDuringImport) self->_status.text = phase;
                    self->_progress.progress = (float)fraction;
                });
            } error:&error];
            fprintf(stderr, "resources: %s\n", ok ? "ready" : error.localizedDescription.UTF8String);
            dispatch_async(dispatch_get_main_queue(), ^{
                self->_running = NO;
                if (self->_needsRecheck) {
                    UIApplication.sharedApplication.idleTimerDisabled = NO;
                    [self startImport];
                    return;
                }
                self->_finished = ok;
                UIApplication.sharedApplication.idleTimerDisabled = NO;
                [self updateState];
                if (!ok) {
                    self->_status.text = error.localizedDescription ?: PXLocalized(
                        @"Check that all parts finished copying and try again.",
                        @"مطمئن شوید که کپی همهٔ بخش‌ها تمام شده است و دوباره تلاش کنید.",
                        @"请确认所有分卷已复制完成，然后重试。");
                }
            });
        }
    });
}
@end
