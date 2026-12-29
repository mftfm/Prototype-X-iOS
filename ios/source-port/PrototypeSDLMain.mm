// SDL owns UIApplication and its native windows. The SDK's C++ entry point is
// compiled with -Dmain=prototype_game_main; this file keeps the real main.
#include <TargetConditionals.h>

#if TARGET_OS_IOS
#define SDL_MAIN_HANDLED 1
#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>

#import <UIKit/UIKit.h>
#import <Metal/Metal.h>
#include "PrototypeConfigDefaults.h"
#import <AVFoundation/AVFoundation.h>
#import <CoreFoundation/CoreFoundation.h>
#import "PrototypeImportViewController.h"
#import "PrototypeLanguage.h"
extern "C" NSString *PrototypeLauncherCredits(void);

#import "PrototypeVulkanLifecycle.h"
#include <mach/mach.h>
#include <CommonCrypto/CommonDigest.h>

#include <atomic>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <fcntl.h>
#include <string>
#include <unistd.h>
#include <vector>

// Deliberately C++ linkage, matching windowed_app_main_sdl.cpp.
int prototype_game_main(int argc, char **argv);

// The optional touch frontend installs on the actual game window, after SDL
// creates it. It must tolerate repeated shown events for the same window.
// An absent implementation provides no virtual controller.
extern "C" void prototype_install_touch_controls(SDL_Window *) __attribute__((weak_import));

static void ConfigureAudioTiming(void) {
    AVAudioSession *session = AVAudioSession.sharedInstance;
    NSError *error = nil;
    if (![session setCategory:AVAudioSessionCategoryPlayback
                          mode:AVAudioSessionModeDefault options:0 error:&error])
        fprintf(stderr, "[prototype-source] audio category: %s\n", error.localizedDescription.UTF8String);
    error = nil;
    if (![session setActive:YES error:&error])
        fprintf(stderr, "[prototype-source] audio activate: %s\n", error.localizedDescription.UTF8String);
    error = nil;
    if (![session setPreferredSampleRate:48000 error:&error])
        fprintf(stderr, "[prototype-source] audio rate preference: %s\n", error.localizedDescription.UTF8String);
    error = nil;
    if (![session setPreferredIOBufferDuration:256.0 / 48000.0 error:&error])
        fprintf(stderr, "[prototype-source] audio duration preference: %s\n", error.localizedDescription.UTF8String);
    fprintf(stderr, "[prototype-source] audio session actual_rate=%.0f actual_io_ms=%.3f preferred_io_ms=5.333\n",
            session.sampleRate, session.IOBufferDuration * 1000.0);
}

static void InstallAudioTiming(void) {
    SDL_SetHint(SDL_HINT_AUDIO_DEVICE_SAMPLE_FRAMES, "256");
    ConfigureAudioTiming();
    static id foregroundObserver;
    static id interruptionObserver;
    if (!foregroundObserver) {
        foregroundObserver = [NSNotificationCenter.defaultCenter
            addObserverForName:UIApplicationDidBecomeActiveNotification object:nil
            queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *) { ConfigureAudioTiming(); }];
        interruptionObserver = [NSNotificationCenter.defaultCenter
            addObserverForName:AVAudioSessionInterruptionNotification object:nil
            queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *notification) {
                if ([notification.userInfo[AVAudioSessionInterruptionTypeKey] unsignedIntegerValue] ==
                    AVAudioSessionInterruptionTypeEnded) ConfigureAudioTiming();
            }];
    }
}

static void InstallVulkanLifecycle(void) {
    static id willResignActive;
    static id didBecomeActive;
    if (willResignActive) return;
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    willResignActive = [center addObserverForName:UIApplicationWillResignActiveNotification
        object:nil queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *) {
            prototype_vulkan_suspend(1);
        }];
    didBecomeActive = [center addObserverForName:UIApplicationDidBecomeActiveNotification
        object:nil queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *) {
            prototype_vulkan_suspend(0);
        }];
}

static void LogTaskMemory(void) {
    task_vm_info_data_t info = {};
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    kern_return_t result = task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&info, &count);
    if (result == KERN_SUCCESS) {
        constexpr double megabyte = 1024.0 * 1024.0;
        fprintf(stderr, "[prototype-memory] footprint_mb=%.1f resident_mb=%.1f\n",
                info.phys_footprint / megabyte, info.resident_size / megabyte);
    } else {
        fprintf(stderr, "[prototype-memory] task_info failed=%d\n", result);
    }
}

// Only the UIKit observer reads Foundation state. The render thread
// consumes a small atomic value without creating Objective-C objects.
static std::atomic<uint32_t> thermalLevel{0};
static std::atomic<bool> memoryPressure{false};
extern "C" bool PXConsumeMemoryWarning(void) {
    return memoryPressure.exchange(false, std::memory_order_relaxed);
}

extern "C" uint32_t PXThermalState(void) {
    return thermalLevel.load(std::memory_order_relaxed);
}

static void UpdateThermalLevel(void) {
    const auto state = NSProcessInfo.processInfo.thermalState;
    const uint32_t level = state == NSProcessInfoThermalStateCritical ? 3u :
                           state == NSProcessInfoThermalStateSerious ? 2u : 0u;
    thermalLevel.store(level, std::memory_order_relaxed);
}

static void InstallMemoryDiagnostics(void) {
    static id thermalObserver;
    if (!thermalObserver) {
        UpdateThermalLevel();
        thermalObserver = [NSNotificationCenter.defaultCenter
            addObserverForName:NSProcessInfoThermalStateDidChangeNotification object:nil
            queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *) {
                UpdateThermalLevel();
            }];
        UpdateThermalLevel();
    }
    static dispatch_source_t timer;
    static id warningObserver;
    if (!warningObserver) {
        warningObserver = [NSNotificationCenter.defaultCenter
            addObserverForName:UIApplicationDidReceiveMemoryWarningNotification object:nil
            queue:nil usingBlock:^(NSNotification *) {
                memoryPressure.store(true, std::memory_order_relaxed);
                fprintf(stderr, "[prototype-memory] iOS memory warning\n");
            }];
    }
    if (timer) return;
    timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0,
                                   dispatch_get_global_queue(QOS_CLASS_UTILITY, 0));
    if (!timer) {
        fprintf(stderr, "[prototype-memory] unable to create sampler\n");
        return;
    }
    dispatch_source_set_timer(timer, dispatch_time(DISPATCH_TIME_NOW, 5LL * NSEC_PER_SEC),
                              10LL * NSEC_PER_SEC, NSEC_PER_SEC);
    dispatch_source_set_event_handler(timer, ^{ LogTaskMemory(); });
    dispatch_resume(timer);
    LogTaskMemory();
}

@interface PrototypeSDLStartupError : UIViewController
@property(nonatomic, copy) NSString *message;
@property(nonatomic, copy) void (^retry)(void);
@end

@implementation PrototypeSDLStartupError
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    self.view.semanticContentAttribute = [PXLanguage() isEqualToString:@"fa"]
        ? UISemanticContentAttributeForceRightToLeft : UISemanticContentAttributeForceLeftToRight;
    UILabel *title = [UILabel new];
    title.text = PXLocalized(@"Could not launch the game", @"بازی اجرا نشد", @"无法启动游戏");
    title.font = [UIFont preferredFontForTextStyle:UIFontTextStyleTitle2];
    title.accessibilityTraits |= UIAccessibilityTraitHeader;
    UILabel *message = [UILabel new];
    message.text = [self.message stringByAppendingString:PXLocalized(
        @"\n\nCheck log.txt and engine.log in the app’s folder in Files, then try again.",
        @"\n\nدر برنامهٔ Files، فایل‌های \u2066log.txt\u2069 و \u2066engine.log\u2069 را در پوشهٔ برنامه بررسی کنید و دوباره تلاش کنید.",
        @"\n\n请在“文件”的应用文件夹中检查 log.txt 和 engine.log，然后重试。")];
    message.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
    UIButton *retry = [UIButton buttonWithType:UIButtonTypeSystem];
    [retry setTitle:PXLocalized(@"Try Again", @"تلاش دوباره", @"重试") forState:UIControlStateNormal];
    retry.accessibilityLanguage = PXLanguage();
    [retry addTarget:self action:@selector(retryStartup) forControlEvents:UIControlEventTouchUpInside];
    UILabel *credits = [UILabel new];
    credits.text = PrototypeLauncherCredits();
    credits.font = [UIFont preferredFontForTextStyle:UIFontTextStyleCaption1];
    credits.textColor = UIColor.secondaryLabelColor;
    for (UILabel *label in @[title, message, credits]) {
        label.numberOfLines = 0;
        label.adjustsFontForContentSizeCategory = YES;
        label.textAlignment = NSTextAlignmentCenter;
        label.accessibilityLanguage = PXLanguage();
    }
    UIScrollView *scroll = [UIScrollView new];
    scroll.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:scroll];
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[title, message, retry, credits]];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = 12;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [scroll addSubview:stack];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    UILayoutGuide *content = scroll.contentLayoutGuide;
    UILayoutGuide *frame = scroll.frameLayoutGuide;
    NSLayoutConstraint *fit = [content.heightAnchor constraintEqualToAnchor:frame.heightAnchor];
    fit.priority = UILayoutPriorityDefaultLow;
    [NSLayoutConstraint activateConstraints:@[
        [scroll.topAnchor constraintEqualToAnchor:safe.topAnchor],
        [scroll.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor],
        [scroll.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [scroll.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [content.widthAnchor constraintEqualToAnchor:frame.widthAnchor],
        [content.heightAnchor constraintGreaterThanOrEqualToAnchor:frame.heightAnchor], fit,
        [stack.centerXAnchor constraintEqualToAnchor:content.centerXAnchor],
        [stack.centerYAnchor constraintEqualToAnchor:content.centerYAnchor],
        [stack.widthAnchor constraintEqualToAnchor:frame.widthAnchor multiplier:0.86],
        [stack.topAnchor constraintGreaterThanOrEqualToAnchor:content.topAnchor constant:12],
        [stack.bottomAnchor constraintLessThanOrEqualToAnchor:content.bottomAnchor constant:-12],
        [retry.heightAnchor constraintGreaterThanOrEqualToConstant:44]
    ]];
}
- (void)retryStartup { if (self.retry) self.retry(); }
- (UIInterfaceOrientationMask)supportedInterfaceOrientations { return UIInterfaceOrientationMaskLandscape; }
@end

static UIWindow *NativeWindow(SDL_Window *window) {
    if (!window) return nil;
    void *pointer = SDL_GetPointerProperty(SDL_GetWindowProperties(window), SDL_PROP_WINDOW_UIKIT_WINDOW_POINTER, nullptr);
    return (__bridge UIWindow *)pointer;
}

// This nested loop is used only while the SDK has no running game. UIKit and
// main-queue importer callbacks continue to run, including foreground retries.
static bool PumpStartupUI(void) {
    bool running = true;
    if (SDL_WasInit(SDL_INIT_VIDEO)) {
        SDL_PumpEvents();
        SDL_Event event;
        while (SDL_PeepEvents(&event, 1, SDL_GETEVENT, SDL_EVENT_FIRST, SDL_EVENT_LAST) > 0)
            if (event.type == SDL_EVENT_QUIT || event.type == SDL_EVENT_TERMINATING) running = false;
    }
    CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.01, true);
    return running;
}

static bool WaitForRetry(NSString *message, SDL_Window *sdlWindow = nullptr) {
    NSLog(@"Prototype startup: %@", message);
    UIWindow *window = NativeWindow(sdlWindow);
    if (!window) {
        for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
            if (![scene isKindOfClass:UIWindowScene.class]) continue;
            for (UIWindow *candidate in ((UIWindowScene *)scene).windows)
                if (candidate.isKeyWindow) window = candidate;
        }
    }
    BOOL temporaryWindow = window == nil;
    if (!window) {
        UIWindowScene *availableScene = nil;
        for (UIScene *scene in UIApplication.sharedApplication.connectedScenes)
            if ([scene isKindOfClass:UIWindowScene.class] && scene.activationState == UISceneActivationStateForegroundActive)
                availableScene = (UIWindowScene *)scene;
        window = availableScene ? [[UIWindow alloc] initWithWindowScene:availableScene]
                                : [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    }
    UIViewController *previous = window.rootViewController;
    __block BOOL retry = NO;
    PrototypeSDLStartupError *controller = [PrototypeSDLStartupError new];
    controller.message = message ?: PXLocalized(@"An unknown error interrupted startup.",
                @"خطایی ناشناخته راه‌اندازی را متوقف کرد.", @"启动时发生未知错误。");
    controller.retry = ^{ retry = YES; };
    window.rootViewController = controller;
    [window makeKeyAndVisible];
    bool running = true;
    while (!retry && running) {
        @autoreleasepool { running = PumpStartupUI(); }
    }
    controller.retry = nil;
    window.rootViewController = previous;
    if (temporaryWindow) window.hidden = YES;
    return running && retry;
}

static NSError *StartupError(NSString *message) {
    return [NSError errorWithDomain:@"PrototypeSDLStartup" code:1
        userInfo:@{NSLocalizedDescriptionKey: message}];
}

static bool PrepareDocuments(NSURL **documents, NSError **error) {
    NSFileManager *files = NSFileManager.defaultManager;
    NSURL *root = [files URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
    if (!root) { *error = StartupError(PXLocalized(@"Could not find the app’s Documents folder.",
                @"پوشهٔ Documents برنامه پیدا نشد.", @"找不到应用的 Documents 文件夹。")); return false; }
    if (![files createDirectoryAtURL:root withIntermediateDirectories:YES attributes:nil error:error]) return false;
    for (NSString *name in @[@"game", @"saves", @"cache", @"ResourcePacks"])
        if (![files createDirectoryAtURL:[root URLByAppendingPathComponent:name isDirectory:YES]
            withIntermediateDirectories:YES attributes:nil error:error]) return false;
    for (NSString *name in @[@"game", @"cache", @"ResourcePacks"])
        [[root URLByAppendingPathComponent:name isDirectory:YES] setResourceValue:@YES
            forKey:NSURLIsExcludedFromBackupKey error:NULL];

    static bool logsPrepared = false;
    if (!logsPrepared) {
        NSURL *log = [root URLByAppendingPathComponent:@"log.txt"];
        NSURL *previous = [root URLByAppendingPathComponent:@"log.prev.txt"];
        if ([files fileExistsAtPath:log.path]) {
            if ([files fileExistsAtPath:previous.path] && ![files removeItemAtURL:previous error:error]) return false;
            if (![files moveItemAtURL:log toURL:previous error:error]) return false;
        }
        int fd = open(log.fileSystemRepresentation, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
        if (fd < 0 || dup2(fd, STDERR_FILENO) < 0 || dup2(fd, STDOUT_FILENO) < 0) {
            int saved = errno;
            if (fd >= 0 && fd != STDERR_FILENO && fd != STDOUT_FILENO) close(fd);
            *error = StartupError([NSString stringWithFormat:PXLocalized(@"Could not create the startup log (%s)",
                @"ایجاد گزارش راه‌اندازی ممکن نشد (\u2066%s\u2069)", @"无法创建启动日志（%s）"), strerror(saved)]);
            return false;
        }
        if (fd != STDERR_FILENO && fd != STDOUT_FILENO) close(fd);
        setvbuf(stdout, nullptr, _IOLBF, 0);
        setvbuf(stderr, nullptr, _IOLBF, 0);
        logsPrepared = true;
        fprintf(stderr, "[prototype-source] native iOS SDL startup\n");
    }

    NSURL *config = [root URLByAppendingPathComponent:@"prototype.toml"];
    BOOL directory = NO;
    if ([files fileExistsAtPath:config.path isDirectory:&directory]) {
        if (directory) { *error = StartupError(PXLocalized(@"Replace the prototype.toml folder with a configuration file.",
                @"به جای پوشهٔ \u2066prototype.toml\u2069، فایل تنظیمات را قرار دهید.", @"请将 prototype.toml 文件夹替换为配置文件。")); return false; }
    } else {
        NSURL *bundled = [NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"dm/prototype.toml"];
        if (![files copyItemAtURL:bundled toURL:config error:error]) return false;
    }
    // Repair the shipped Russian default on upgrades too. Preserve all other
    // player settings and keep a backup before the first migration.
    NSURL *migration = [root URLByAppendingPathComponent:@".prototype-config-v2"];
    if (![files fileExistsAtPath:migration.path]) {
        NSString *text = [NSString stringWithContentsOfURL:config encoding:NSUTF8StringEncoding error:error];
        if (!text) return false;
        NSRegularExpression *russian = [NSRegularExpression regularExpressionWithPattern:
            @"(?m)^([\\t ]*user_language[\\t ]*=[\\t ]*)12([\\t ]*(?:#[^\\r\\n]*)?)(\\r?$)" options:0 error:NULL];
        NSMutableString *migrated = [text mutableCopy];
        NSArray<NSTextCheckingResult *> *matches = [russian matchesInString:text options:0
            range:NSMakeRange(0, text.length)];
        // Replace only the value, working backwards so earlier offsets remain
        // valid. Numeric replacement templates can confuse group 1 + '1'
        // with group 11 in ICU's replacement syntax.
        for (NSTextCheckingResult *match in matches.reverseObjectEnumerator)
            [migrated replaceCharactersInRange:NSMakeRange(NSMaxRange([match rangeAtIndex:1]), 2)
                withString:@"1"];
        NSString *changed = migrated;
        NSRegularExpression *audio = [NSRegularExpression regularExpressionWithPattern:
            @"(?m)^[\\t ]*audio_maxqframes[\\t ]*=" options:0 error:NULL];
        if (![audio numberOfMatchesInString:changed options:0 range:NSMakeRange(0, changed.length)])
            changed = [changed stringByAppendingString:@"\n# iOS audio buffering\naudio_maxqframes = 8\n"];
        if (![changed isEqualToString:text]) {
            NSURL *backup = [root URLByAppendingPathComponent:@"prototype.pre-v2.toml"];
            if (![files fileExistsAtPath:backup.path] && ![files copyItemAtURL:config toURL:backup error:error]) return false;
            if (![changed writeToURL:config atomically:YES encoding:NSUTF8StringEncoding error:error]) return false;
            fprintf(stderr, "[prototype-source] migrated legacy language/audio defaults (backup: prototype.pre-v2.toml)\n");
        }
        if (![@"2\n" writeToURL:migration atomically:YES encoding:NSUTF8StringEncoding error:error]) return false;
    }
    // Documents survives an IPA upgrade. Undo dev.4's persisted queue value
    // even when the earlier language migration marker already exists.
    NSURL *audioMigration = [root URLByAppendingPathComponent:@".prototype-config-v3"];
    if (![files fileExistsAtPath:audioMigration.path]) {
        NSString *text = [NSString stringWithContentsOfURL:config encoding:NSUTF8StringEncoding error:error];
        if (!text) return false;
        NSRegularExpression *queue = [NSRegularExpression regularExpressionWithPattern:
            @"(?m)^([\\t ]*audio_maxqframes[\\t ]*=[\\t ]*)32([\\t ]*(?:#[^\\r\\n]*)?)(\\r?$)" options:0 error:NULL];
        NSMutableString *changed = [text mutableCopy];
        NSArray<NSTextCheckingResult *> *matches = [queue matchesInString:text options:0
            range:NSMakeRange(0, text.length)];
        for (NSTextCheckingResult *match in matches.reverseObjectEnumerator)
            [changed replaceCharactersInRange:NSMakeRange(NSMaxRange([match rangeAtIndex:1]), 2)
                withString:@"8"];
        if (![changed isEqualToString:text]) {
            NSURL *backup = [root URLByAppendingPathComponent:@"prototype.pre-v3.toml"];
            if (![files fileExistsAtPath:backup.path] && ![files copyItemAtURL:config toURL:backup error:error]) return false;
            if (![changed writeToURL:config atomically:YES encoding:NSUTF8StringEncoding error:error]) return false;
        }
        if (![@"3\n" writeToURL:audioMigration atomically:YES encoding:NSUTF8StringEncoding error:error]) return false;
    }
    NSURL *pumpMigration = [root URLByAppendingPathComponent:@".prototype-config-v4"];
    if (![files fileExistsAtPath:pumpMigration.path]) {
        NSString *text = [NSString stringWithContentsOfURL:config encoding:NSUTF8StringEncoding error:error];
        if (!text) return false;
        NSRegularExpression *pump = [NSRegularExpression regularExpressionWithPattern:
            @"(?m)^[\\t ]*audio_sdl_pump[\\t ]*=" options:0 error:NULL];
        if (![pump numberOfMatchesInString:text options:0 range:NSMakeRange(0, text.length)]) {
            NSString *changed = [text stringByAppendingString:@"\n# Pace guest audio requests on iOS\naudio_sdl_pump = true\n"];
            if (![changed writeToURL:config atomically:YES encoding:NSUTF8StringEncoding error:error]) return false;
        }
        if (![@"4\n" writeToURL:pumpMigration atomically:YES encoding:NSUTF8StringEncoding error:error]) return false;
    }
    NSURL *queryMigration = [root URLByAppendingPathComponent:@".prototype-config-v5"];
    if (![files fileExistsAtPath:queryMigration.path]) {
        NSString *text = [NSString stringWithContentsOfURL:config encoding:NSUTF8StringEncoding error:error];
        if (!text) return false;
        NSRegularExpression *query = [NSRegularExpression regularExpressionWithPattern:
            @"(?m)^[\\t ]*p2_native_occlusion_queries[\\t ]*=" options:0 error:NULL];
        if (![query numberOfMatchesInString:text options:0 range:NSMakeRange(0, text.length)]) {
            NSString *changed = [text stringByAppendingString:@"\n# Apple guest query compatibility\np2_native_occlusion_queries = false\n"];
            if (![changed writeToURL:config atomically:YES encoding:NSUTF8StringEncoding error:error]) return false;
        }
        if (![@"5\n" writeToURL:queryMigration atomically:YES encoding:NSUTF8StringEncoding error:error]) return false;
    }
    // Migrate only known defaults. Keep user edits and save data intact.
    NSURL *profileMarker = [root URLByAppendingPathComponent:@".prototype-x-v14"];
    if (![files fileExistsAtPath:profileMarker.path]) {
        NSString *previous = [NSString stringWithContentsOfURL:config encoding:NSUTF8StringEncoding error:error];
        if (!previous) return false;
        const auto next = PrototypeUpgradeFPSDefaults(previous.UTF8String);
        NSString *updated = [NSString stringWithUTF8String:next.c_str()];
        if (![previous isEqualToString:updated]) {
            NSURL *backup = [root URLByAppendingPathComponent:@"prototype.pre-x14.toml"];
            if (![files fileExistsAtPath:backup.path] && ![files copyItemAtURL:config toURL:backup error:error]) return false;
            if (![updated writeToURL:config atomically:YES encoding:NSUTF8StringEncoding error:error]) return false;
        }
        if (![@"14\n" writeToURL:profileMarker atomically:YES encoding:NSUTF8StringEncoding error:error]) return false;
    }
    fprintf(stderr, "[prototype-source] build=%s renderer=sdk-vertex-expansion audio=stereo-paced config=%s\n",
        [[NSBundle.mainBundle objectForInfoDictionaryKey:@"CFBundleVersion"] UTF8String], config.fileSystemRepresentation);
    NSString *game = [root.path stringByAppendingPathComponent:@"game"];
    NSString *saves = [root.path stringByAppendingPathComponent:@"saves"];
    // PrototypeApp::OnConfigurePaths applies CONFIG_PATH before its existing
    // nonempty-game-root return; the SDK otherwise looks inside the app bundle.
    if (setenv("PROTOTYPE_DOCUMENTS_ROOT", root.fileSystemRepresentation, 1) ||
        setenv("PROTOTYPE_GAME_ROOT", game.fileSystemRepresentation, 1) ||
        setenv("PROTOTYPE_SAVE_ROOT", saves.fileSystemRepresentation, 1) ||
        setenv("PROTOTYPE_CONFIG_PATH", config.fileSystemRepresentation, 1) || chdir(root.fileSystemRepresentation)) {
        *error = StartupError([NSString stringWithFormat:PXLocalized(@"Could not set up the game folder (%s)",
                @"تنظیم پوشهٔ بازی ممکن نشد (\u2066%s\u2069)", @"无法设置游戏文件夹（%s）"), strerror(errno)]);
        return false;
    }
    *documents = root;
    return true;
}

static bool ImportResources(SDL_Window *sdlWindow) {
    UIWindow *window = NativeWindow(sdlWindow);
    if (!window) return false;
    UIViewController *previous = window.rootViewController;
    __block BOOL ready = NO;
    PrototypeImportViewController *controller = [[PrototypeImportViewController alloc] initWithReady:^{
        ready = YES;
        return YES;
    }];
    window.rootViewController = controller;
    [window makeKeyAndVisible];
    bool running = true;
    while (!ready && running) {
        @autoreleasepool { running = PumpStartupUI(); }
    }
    window.rootViewController = previous;
    return running && ready;
}

static bool SDLCALL GameWindowShown(void *, SDL_Event *event) {
    if (event->type == SDL_EVENT_WINDOW_SHOWN && prototype_install_touch_controls) {
        SDL_WindowID windowID = event->window.windowID;
        dispatch_async(dispatch_get_main_queue(), ^{
            SDL_Window *window = SDL_GetWindowFromID(windowID);
            if (window && prototype_install_touch_controls) prototype_install_touch_controls(window);
        });
    }
    return true;
}

// Verify the table and both source fonts before enabling the in-memory RCF view. No writes
// to the original archive, no second 162 MB file, no patched disk cache.
static bool PXCheckRange(FILE *file, long offset, size_t count, const char *digest) {
    std::vector<unsigned char> data(count);
    if (fseek(file, offset, SEEK_SET) || fread(data.data(), 1, count, file) != count) return false;
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.data(), (CC_LONG)count, hash);
    char hex[65];
    for (unsigned i = 0; i < sizeof(hash); ++i) snprintf(hex + i * 2, 3, "%02x", hash[i]);
    return !strcmp(hex, digest);
}

static bool PXEnablePackedFont(NSURL *documents, NSString *art) {
    unsetenv("PROTOTYPE_RCF_FONT");
    NSURL *game = [documents URLByAppendingPathComponent:@"game"];
    if ([NSFileManager.defaultManager fileExistsAtPath:[game URLByAppendingPathComponent:@"art/hud"].path])
        return false;
    FILE *source = fopen([game URLByAppendingPathComponent:@"00art.rcf"].fileSystemRepresentation, "rb");
    if (!source) return false;
    const bool match = PXCheckRange(source, 60, 16332,
        "f1ea22769be9c4a9fe9a238c1241289f73f200e88804c1101a6e8349688160c5") &&
        PXCheckRange(source, 34228224, 130610,
        "496c12a9072105a2e9552970ca84d8e46a0d5f12daaeb33bc22d47b7dc79026c") &&
        PXCheckRange(source, 34359296, 145126,
        "5844753c86f8031d692851a11c633627219d39441a4a04df72daf701cf6d5d9d");
    fclose(source);
    if (!match) return false;
    NSString *font = [art stringByAppendingPathComponent:@"hud/fonts_latin.gfx"];
    FILE *asset = fopen(font.fileSystemRepresentation, "rb");
    if (!asset) return false;
    const bool valid = PXCheckRange(asset, 0, 101857,
        "0a7fa72305af0f0d17b02c64c693751abb04bdb341d7c5f4e68358e02a018ede");
    fclose(asset);
    if (!valid) return false;
    NSString *library = [art stringByAppendingPathComponent:@"hud/gfxfontlib.gfx"];
    asset = fopen(library.fileSystemRepresentation, "rb");
    if (!asset) return false;
    const bool exportsValid = PXCheckRange(asset, 0, 116820,
        "a705b192cfeff8f0eed039638746b25912c0173557e3e3eb3fc769fe0c999d46");
    fclose(asset);
    return exportsValid && setenv("PROTOTYPE_RCF_FONT", font.fileSystemRepresentation, 1) == 0;
}

static int SDLCALL PrototypeSDLMain(int argc, char **argv) {
    @autoreleasepool {
        for (;;) {
            NSError *error = nil;
            NSURL *documents = nil;
            if (!PrepareDocuments(&documents, &error)) {
                if (!WaitForRetry(error.localizedDescription)) return EXIT_SUCCESS;
                continue;
            }
            InstallAudioTiming();
            InstallVulkanLifecycle();
            InstallMemoryDiagnostics();
            SDL_SetHintWithPriority(SDL_HINT_VIDEO_DRIVER, "uikit", SDL_HINT_OVERRIDE);
            SDL_SetHint(SDL_HINT_APP_NAME, "Prototype X");
            // GameController input is merged with touch by the virtual pad.
            // Keep one logical player instead of also opening each pad in SDL.
            SDL_SetHint(SDL_HINT_JOYSTICK_MFI, "0");
            SDL_SetHint(SDL_HINT_ORIENTATIONS, "LandscapeLeft LandscapeRight");
            if (!SDL_Init(SDL_INIT_VIDEO | SDL_INIT_GAMEPAD)) {
                NSString *message = [NSString stringWithFormat:PXLocalized(@"Could not start SDL (%s)",
                @"اجرای SDL ممکن نشد (\u2066%s\u2069)", @"无法启动 SDL（%s）"), SDL_GetError()];
                SDL_Quit();
                if (!WaitForRetry(message)) return EXIT_SUCCESS;
                continue;
            }
            SDL_Window *window = SDL_CreateWindow("Prototype X resources", 1280, 720,
                SDL_WINDOW_FULLSCREEN | SDL_WINDOW_HIGH_PIXEL_DENSITY);
            if (!window || !NativeWindow(window)) {
                NSString *message = [NSString stringWithFormat:PXLocalized(@"Could not create the game window (%s)",
                @"ایجاد پنجرهٔ بازی ممکن نشد (\u2066%s\u2069)", @"无法创建游戏窗口（%s）"), SDL_GetError()];
                bool retry = WaitForRetry(message, window);
                if (window) SDL_DestroyWindow(window);
                SDL_Quit();
                if (!retry) return EXIT_SUCCESS;
                continue;
            }
            bool ready = ImportResources(window);
            SDL_DestroyWindow(window);
            if (!ready) { SDL_Quit(); return EXIT_SUCCESS; }

            NSString *art = [NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:@"dm/art"];
            unsetenv("PROTOTYPE_UI_ART");
            unsetenv("PROTOTYPE_RCF_FONT");
            std::vector<std::string> arguments;
            arguments.emplace_back(argc > 0 && argv && argv[0] ? argv[0] : "Prototype");
            for (int i = 1; i < argc; ++i) if (argv[i]) arguments.emplace_back(argv[i]);
            arguments.emplace_back("--game_data_root=" + std::string(documents.fileSystemRepresentation) + "/game");
            arguments.emplace_back("--user_data_root=" + std::string(documents.fileSystemRepresentation) + "/saves");
            arguments.emplace_back("--cache_root=" + std::string(documents.fileSystemRepresentation) + "/cache");
            arguments.emplace_back("--log_file=" + std::string(documents.fileSystemRepresentation) + "/engine.log");
            arguments.emplace_back("--video_driver=uikit");
            // Apply after the launcher returns so changes affect this launch.
            NSString *selection = PXGraphicsProfile();
            id<MTLDevice> gpu = MTLCreateSystemDefaultDevice();
            const bool bc = gpu && gpu.supportsBCTextureCompression;
            // Preserve the original archive and fonts on the native BC path.
            const auto graphics = PrototypeGraphics(selection.UTF8String, bc);
            if (!bc && PXEnablePackedFont(documents, art))
                setenv("PROTOTYPE_UI_ART", art.fileSystemRepresentation, 1);
            fprintf(stderr, "[apple-ui] original_font=%d\n", !getenv("PROTOTYPE_RCF_FONT"));
            arguments.emplace_back("--proto_render_width=" + std::to_string(graphics.width));
            arguments.emplace_back("--proto_render_height=" + std::to_string(graphics.height));
            if (graphics.width <= 800) {
                arguments.emplace_back("--present_effect=bilinear");
                arguments.emplace_back("--proto_apple_tile_batches=true");
                arguments.emplace_back("--proto_apple_single_sample=true");
                arguments.emplace_back("--p2_native_texture_lod_bias=0");
                arguments.emplace_back(graphics.width == 640 ? "--proto_apple_ambient_percent=25"
                                                              : "--proto_apple_ambient_percent=50");
                arguments.emplace_back("--p2_native_fragment_copies=true");
                if (graphics.width == 640) {
                    arguments.emplace_back("--p2_native_gpu_profile=true");
                    arguments.emplace_back("--p2_native_scene_r11g11b10=true");
                }
                if (!bc) arguments.emplace_back("--proto_apple_compact_bc1=true");
            }
            fprintf(stderr, "[prototype-graphics] preset=%s internal=%ux%u metal_bc=%d\n",
                    selection.UTF8String, graphics.width, graphics.height, int(bc));
            std::vector<char *> pointers;
            for (std::string &argument : arguments) pointers.push_back(argument.data());
            pointers.push_back(nullptr);
            bool watching = SDL_AddEventWatch(GameWindowShown, nullptr);
            NSString *failure = nil;
            int result = EXIT_FAILURE;
            // The importer releases its temporary idle-timer override when it
            // finishes. Keep the display awake during controller-only play.
            UIApplication.sharedApplication.idleTimerDisabled = YES;
            try {
                result = prototype_game_main(static_cast<int>(arguments.size()), pointers.data());
            } catch (const std::exception &exception) {
                failure = [NSString stringWithFormat:PXLocalized(@"The game stopped during startup (%s)",
                @"بازی هنگام راه‌اندازی متوقف شد (\u2066%s\u2069)", @"游戏在启动时停止运行（%s）"), exception.what()];
            } catch (...) {
                failure = PXLocalized(@"An unexpected error interrupted startup.",
                @"خطایی غیرمنتظره راه‌اندازی را متوقف کرد.", @"启动时发生意外错误。");
            }
            UIApplication.sharedApplication.idleTimerDisabled = NO;
            if (watching) SDL_RemoveEventWatch(GameWindowShown, nullptr);
            fprintf(stderr, "[prototype-source] SDK entry returned %d\n", result);
            if (!failure && result == EXIT_SUCCESS) { SDL_Quit(); return result; }
            if (!failure) failure = [NSString stringWithFormat:PXLocalized(@"The game exited with code %d.",
                @"بازی با کد %d بسته شد.", @"游戏退出，代码为 %d。"), result];
            bool retry = WaitForRetry(failure);
            SDL_Quit();
            if (!retry) return result;
        }
    }
}

int main(int argc, char **argv) {
    return SDL_RunApp(argc, argv, PrototypeSDLMain, nullptr);
}
#endif  // TARGET_OS_IOS
