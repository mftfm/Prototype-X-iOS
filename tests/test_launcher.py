"""Launcher source contracts shared by both IPA build paths. UIKit still needs device testing."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = (ROOT / 'ios/import/PrototypeImportViewController.m').read_text(encoding='utf8')
STARTUP = (ROOT / 'ios/source-port/PrototypeSDLMain.mm').read_text(encoding='utf8')
PAD = (ROOT / 'ios/source-port/PrototypeNativePad.m').read_text(encoding='utf8')


class LauncherTests(unittest.TestCase):
    def test_explicit_launch_after_verification(self):
        action = LAUNCHER.split('- (void)performAction {')[1].split('- (void)startImport {')[0]
        self.assertIn('if (!_finished) { [self startImport]; return; }', action)
        self.assertIn('!ImportWindowActive(self.view.window)', action)
        self.assertIn('if (_ready()) _ready = nil;', action)
        self.assertEqual(LAUNCHER.count('_ready()'), 1)
        self.assertIn('self->_finished = ok;', LAUNCHER)
        self.assertIn('if (_running || _finished || !ImportWindowActive', LAUNCHER)

    def test_language_change_stays_in_launcher(self):
        switch = LAUNCHER.split('- (void)languageChanged:')[1].split('- (void)updateLanguage')[0]
        self.assertIn('PXSetLanguage(@[@"en", @"fa", @"zh-Hans"][index]);', switch)
        self.assertNotIn('[self startImport]', switch)
        self.assertIn('UIApplicationDidEnterBackgroundNotification', LAUNCHER)
        self.assertIn('if (self->_needsRecheck)', LAUNCHER)
        self.assertIn('UISemanticContentAttributeForceRightToLeft', LAUNCHER)
        self.assertIn('UISemanticContentAttributeForceLeftToRight', LAUNCHER)
        self.assertNotIn('prototype.toml', LAUNCHER)
        self.assertNotIn('user_language', LAUNCHER)
        self.assertNotIn('game-zh', STARTUP)
        arguments = STARTUP.split('std::vector<std::string> arguments;')[1].split('std::vector<char *> pointers;')[0]
        self.assertNotIn('PXLanguage', arguments)
        self.assertIn('"/game"', arguments)

    def test_ui_localizations_preserve_format_and_credit_names(self):
        literal = r'@"((?:[^"\\]|\\.)*)"'
        call = re.compile(r'PXLocalized\(\s*' + r'\s*,\s*'.join([literal]*3) + r'\s*\)')
        for source in (LAUNCHER, STARTUP, PAD):
            translations = call.findall(source)
            self.assertGreater(len(translations), 0)
            self.assertEqual(len(translations), source.count('PXLocalized('))
            for en, fa, zh in translations:
                self.assertNotRegex(en, r'[\u4e00-\u9fff]')
                self.assertRegex(fa, r'[\u0600-\u06ff]')
                self.assertRegex(zh, r'[\u4e00-\u9fff]')
                for other in (fa, zh):
                    self.assertEqual(re.findall(r'%[\d.l]*[@dfsu]', en), re.findall(r'%[\d.l]*[@dfsu]', other))
                self.assertEqual(fa.count(r'\u2066'), fa.count(r'\u2069'))
        credits = LAUNCHER.split('NSString *PrototypeLauncherCredits(void) {')[1].split('}')[0]
        for name in ('MftFM', 'hyc1743', 'fungalspores', 'penettrator', 'ReXGlue', 'MoltenVK'):
            self.assertEqual(credits.count(name), 3)


if __name__ == '__main__':
    unittest.main()
