import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

IMPORT = Path(__file__).resolve().parents[1] / "ios/import"


class ImportTranslationTests(unittest.TestCase):
    def test_installer_catalog_covers_progress_and_errors(self):
        source = (IMPORT / "PrototypeResourceInstaller.m").read_text(encoding="utf8")
        header = (IMPORT / "PrototypeLanguage.h").read_text(encoding="utf8")
        entries = re.findall(r'@"([^"]+)": @\[@"([^"]+)", @"([^"]+)"\]', header)
        keys = {english for english, _, _ in entries}
        self.assertEqual(len(keys), len(entries), "duplicate catalog key")
        used = set(re.findall(r'(?:PXText\(|DiskFailure(?:Named)?\((?:error|&readError), )@"([^"]+)"', source))
        self.assertEqual(keys, used)
        self.assertIn("Checking game files…", keys)
        self.assertIn("Verifying part %lu of %lu", keys)
        self.assertIn("Unpacking %@", keys)
        self.assertIn("Game files ready", keys)
        self.assertNotRegex(source, r'(?:\bFailure\(error, \d+, |progress\()@"')
        self.assertNotRegex(source, r'stringWithFormat:@"(?!PrototypeData\.part|\.prototype-import-|%@ \(%s\))')
        for english, persian, chinese in entries:
            with self.subTest(message=english):
                self.assertRegex(persian, r'[\u0600-\u06ff]')
                self.assertRegex(chinese, r'[\u4e00-\u9fff]')
                for translated in (persian, chinese):
                    self.assertEqual(re.findall(r'%\w+|%@', translated), re.findall(r'%\w+|%@', english))
                    self.assertEqual(translated.count(r"\n"), english.count(r"\n"))
                if "%@" in english and r"\n" not in english:
                    self.assertIn(r"\u2068%@\u2069", persian)

    @unittest.skipUnless(sys.platform == "darwin", "Requires macOS Foundation")
    def test_native_approach_in_objc_and_objcxx(self):
        fixture = r'''
#import "PrototypeLanguage.h"
#include <assert.h>
int main(void) {
    @autoreleasepool {
        NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
        NSString *key = @"PrototypeXLauncherLanguage";
        id previous = [defaults objectForKey:key];
        [defaults removeObjectForKey:key];
        assert([PXLanguage() isEqualToString:@"en"]);
        assert([PXText(@"Game files ready") isEqualToString:@"Game files ready"]);
        PXSetLanguage(@"fa");
        assert([[defaults stringForKey:key] isEqualToString:@"fa"]);
        assert([PXLocalized(@"one", @"two", @"three") isEqualToString:@"two"]);
        assert([PXText(@"Game files ready") isEqualToString:@"فایل‌های بازی آماده‌اند"]);
        NSString *phase = [NSString stringWithFormat:PXText(@"Verifying part %lu of %lu"), 2ul, 14ul];
        assert([phase containsString:@"2"] && [phase containsString:@"14"]);
        PXSetLanguage(@"zh-Hans");
        assert([PXText(@"Game files ready") isEqualToString:@"游戏文件已就绪"]);
        assert([PXText(@"Unknown") isEqualToString:@"Unknown"]);
        PXSetLanguage(@"unsupported");
        assert([PXLanguage() isEqualToString:@"en"]);
        if (previous) [defaults setObject:previous forKey:key];
        else [defaults removeObjectForKey:key];
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "PrototypeXLanguageTest"
            for language in ("objective-c", "objective-c++"):
                subprocess.run(["xcrun", "--sdk", "macosx", "clang++", "-x", language,
                                "-fobjc-arc", "-fblocks", "-I", str(IMPORT), "-", "-framework",
                                "Foundation", "-o", str(binary)], input=fixture.encode(), check=True)
                subprocess.run([str(binary)], check=True)
