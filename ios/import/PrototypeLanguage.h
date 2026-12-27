#pragma once
#import <Foundation/Foundation.h>
#import <dispatch/dispatch.h>

// This preference belongs to the launcher. Never pass it to the game runtime.
static inline NSString *PXLanguage(void) {
    NSString *saved = [NSUserDefaults.standardUserDefaults stringForKey:@"PrototypeXLauncherLanguage"];
    if ([saved isEqualToString:@"fa"] || [saved isEqualToString:@"zh-Hans"]) return saved;
    return @"en";
}

static inline void PXSetLanguage(NSString *language) {
    if (![language isEqualToString:@"fa"] && ![language isEqualToString:@"zh-Hans"]) language = @"en";
    [NSUserDefaults.standardUserDefaults setObject:language forKey:@"PrototypeXLauncherLanguage"];
}

static inline NSString *PXLocalized(NSString *english, NSString *persian, NSString *chinese) NS_FORMAT_ARGUMENT(1);
static inline NSString *PXLocalized(NSString *english, NSString *persian, NSString *chinese) {
    NSString *language = PXLanguage();
    if ([language isEqualToString:@"fa"]) return persian;
    if ([language isEqualToString:@"zh-Hans"]) return chinese;
    return english;
}

// Files and paths use directional isolates in the Persian presentation only.
static inline NSString *PXText(NSString *english) NS_FORMAT_ARGUMENT(1);
static inline NSString *PXText(NSString *english) {
    NSString *language = PXLanguage();
    if ([language isEqualToString:@"en"]) return english;
    static NSDictionary<NSString *, NSArray<NSString *> *> *messages;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        messages = @{
            @"Could not create the game folder": @[@"ساخت پوشهٔ بازی ممکن نشد", @"无法创建游戏文件夹"],
            @"Could not safely open the folder %@": @[@"باز کردن امن پوشهٔ \u2068%@\u2069 ممکن نشد", @"无法安全打开文件夹 %@"],
            @"Could not open the game folder": @[@"باز کردن پوشهٔ بازی ممکن نشد", @"无法打开游戏文件夹"],
            @"Could not safely open a folder in the game data": @[@"باز کردن امن یکی از پوشه‌های دادهٔ بازی ممکن نشد", @"无法安全打开游戏数据中的文件夹"],
            @"Could not safely read %@": @[@"خواندن امن \u2068%@\u2069 ممکن نشد", @"无法安全读取 %@"],
            @"Replace %@ with a regular file. Links are unsupported.": @[@"به‌جای \u2068%@\u2069 خود فایل را کپی کنید. پیوندها پشتیبانی نمی‌شوند.", @"请将 %@ 替换为普通文件。此处不支持链接。"],
            @"The manifest or verification record has an invalid size.": @[@"اندازهٔ فهرست فایل‌ها یا گزارش تأیید نامعتبر است.", @"清单或验证记录的大小无效。"],
            @"Could not read the game data manifest": @[@"خواندن فهرست داده‌های بازی ممکن نشد", @"无法读取游戏数据清单"],
            @"Could not write game data. Check your free space": @[@"ذخیرهٔ داده‌های بازی ممکن نشد. فضای خالی دستگاه را بررسی کنید", @"无法写入游戏数据。请检查剩余空间"],
            @"Invalid manifest or Documents folder.": @[@"فهرست فایل‌ها یا پوشهٔ Documents نامعتبر است.", @"清单或 Documents 文件夹无效。"],
            @"Could not open the built-in game data manifest": @[@"باز کردن فهرست داده‌های بازی در برنامه ممکن نشد", @"无法打开内置游戏数据清单"],
            @"The built-in game data manifest is invalid.": @[@"فهرست داده‌های بازی در برنامه نامعتبر است.", @"内置游戏数据清单无效。"],
            @"Unsupported game data manifest format.": @[@"قالب فهرست داده‌های بازی پشتیبانی نمی‌شود.", @"不支持此游戏数据清单格式。"],
            @"Invalid file or part count in the manifest.": @[@"تعداد فایل‌ها یا بخش‌ها در فهرست نامعتبر است.", @"清单中的文件数或分卷数无效。"],
            @"Invalid part details in the manifest.": @[@"مشخصات بخش‌ها در فهرست نامعتبر است.", @"清单中的分卷信息无效。"],
            @"The total size does not match the listed parts.": @[@"اندازهٔ کل با مجموع اندازهٔ بخش‌های فهرست یکسان نیست.", @"总大小与所列分卷的大小之和不符。"],
            @"The manifest contains an invalid file path or file details.": @[@"مسیر یا مشخصات یک فایل در فهرست نامعتبر است.", @"清单中的文件路径或文件信息无效。"],
            @"Folder names conflict in capitalization or Unicode spelling.": @[@"نام پوشه‌ها از نظر بزرگی و کوچکی حروف یا نگارش یونیکد تداخل دارند.", @"文件夹名称存在大小写或 Unicode 拼写冲突。"],
            @"Game paths conflict in capitalization, Unicode spelling or folder names.": @[@"مسیرهای بازی از نظر بزرگی و کوچکی حروف، نگارش یونیکد یا نام پوشه‌ها تداخل دارند.", @"游戏路径的大小写、Unicode 拼写或文件夹名称存在冲突。"],
            @"A file and a folder share the same path.": @[@"یک فایل و یک پوشه مسیر یکسانی دارند.", @"文件和文件夹使用了相同的路径。"],
            @"File paths are duplicated or out of order.": @[@"مسیر فایل‌ها تکراری یا نامرتب است.", @"文件路径重复或顺序错误。"],
            @"Invalid part range in the manifest.": @[@"محدودهٔ یک بخش در فهرست نامعتبر است.", @"清单中的分卷范围无效。"],
            @"A segment extends beyond the part or file.": @[@"یک قطعه از محدودهٔ بخش یا فایل خارج است.", @"数据段超出了分卷或文件的范围。"],
            @"A file size does not match its segments.": @[@"اندازهٔ فایل با مجموع اندازهٔ قطعه‌های آن یکسان نیست.", @"文件大小与其数据段的总大小不符。"],
            @"The manifest does not cover all required game data.": @[@"فهرست شامل همهٔ داده‌های لازم برای بازی نیست.", @"清单未包含全部必需的游戏数据。"],
            @"Could not read game file details": @[@"خواندن مشخصات فایل بازی ممکن نشد", @"无法读取游戏文件信息"],
            @"Could not read the entire file. Wait for copying to finish and try again.": @[@"فایل کامل خوانده نشد. پس از پایان کپی دوباره تلاش کنید.", @"无法读取完整文件。请等待复制完成后重试。"],
            @"A file changed during verification. Wait for copying to finish and try again.": @[@"یکی از فایل‌ها هنگام بررسی تغییر کرد. پس از پایان کپی دوباره تلاش کنید.", @"文件在验证期间发生变化。请等待复制完成后重试。"],
            @"A file changed after verification. Wait for copying to finish and try again.": @[@"یکی از فایل‌ها پس از بررسی تغییر کرد. پس از پایان کپی دوباره تلاش کنید.", @"文件在验证后发生变化。请等待复制完成后重试。"],
            @"The verification record must be a regular file.": @[@"گزارش تأیید باید یک فایل معمولی باشد.", @"验证记录必须是普通文件。"],
            @"Could not create the verification record": @[@"ساخت گزارش تأیید ممکن نشد", @"无法创建验证记录"],
            @"Could not save the verification record": @[@"ذخیرهٔ گزارش تأیید ممکن نشد", @"无法保存验证记录"],
            @"Could not update the verification record": @[@"به‌روزرسانی گزارش تأیید ممکن نشد", @"无法更新验证记录"],
            @"Could not create the game file": @[@"ساخت فایل بازی ممکن نشد", @"无法创建游戏文件"],
            @"The temporary game file must be a regular file.": @[@"فایل موقت بازی باید یک فایل معمولی باشد.", @"游戏临时文件必须是普通文件。"],
            @"Could not reset the temporary game file": @[@"بازنشانی فایل موقت بازی ممکن نشد", @"无法重置游戏临时文件"],
            @"Could not read a part. Wait for copying to finish and try again.": @[@"یکی از بخش‌ها خوانده نشد. پس از پایان کپی دوباره تلاش کنید.", @"无法读取分卷。请等待复制完成后重试。"],
            @"Verification failed for %@. Copy the corresponding parts again.": @[@"فایل \u2068%@\u2069 تأیید نشد. بخش‌های مربوط را دوباره کپی کنید.", @"%@ 验证失败。请重新复制对应的分卷。"],
            @"Could not save the game file": @[@"ذخیرهٔ فایل بازی ممکن نشد", @"无法保存游戏文件"],
            @"The destination must be a regular file.": @[@"مقصد باید یک فایل معمولی باشد.", @"目标必须是普通文件。"],
            @"Could not replace the game file": @[@"جایگزینی فایل بازی ممکن نشد", @"无法替换游戏文件"],
            @"Could not read the new game file details": @[@"خواندن مشخصات فایل جدید بازی ممکن نشد", @"无法读取新游戏文件的信息"],
            @"Could not safely open the Documents folder": @[@"باز کردن امن پوشهٔ Documents ممکن نشد", @"无法安全打开 Documents 文件夹"],
            @"Another import may be running. Try again shortly.": @[@"ممکن است وارد کردن فایل‌های دیگری در جریان باشد. کمی بعد دوباره تلاش کنید.", @"可能有其他导入任务正在运行。请稍后重试。"],
            @"Checking game files…": @[@"در حال بررسی فایل‌های بازی…", @"正在检查游戏文件…"],
            @"Game files ready": @[@"فایل‌های بازی آماده‌اند", @"游戏文件已就绪"],
            @"Verifying %@": @[@"در حال بررسی \u2068%@\u2069", @"正在验证 %@"],
            @"Could not safely open the ResourcePacks folder": @[@"باز کردن امن پوشهٔ ResourcePacks ممکن نشد", @"无法安全打开 ResourcePacks 文件夹"],
            @"Copy the missing parts and try again.\n%@": @[@"بخش‌های زیر را کپی کنید و دوباره تلاش کنید.\n%@", @"请复制以下缺失的分卷后重试。\n%@"],
            @"%@ has the wrong size. Wait for copying to finish or copy it again.": @[@"اندازهٔ \u2068%@\u2069 درست نیست. تا پایان کپی صبر کنید یا فایل را دوباره کپی کنید.", @"%@ 的大小不正确。请等待复制完成或重新复制该文件。"],
            @"Verifying part %lu of %lu": @[@"در حال بررسی بخش %lu از %lu", @"正在验证第 %lu 卷，共 %lu 卷"],
            @"Verification failed for %@. Copy this part again.": @[@"بخش \u2068%@\u2069 تأیید نشد. این بخش را دوباره کپی کنید.", @"%@ 验证失败。请重新复制此分卷。"],
            @"Unpacking %@": @[@"در حال استخراج \u2068%@\u2069", @"正在解包 %@"],
        };
    });
    NSArray<NSString *> *pair = messages[english];
    return pair ? pair[[language isEqualToString:@"fa"] ? 0 : 1] : english;
}
