from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apple_sdl import controller_source, window_source


class UIKitLifetimeTests(unittest.TestCase):
    def test_destroy_detaches_before_release(self):
        source = window_source("            [data.viewcontroller stopAnimation];\n"
                               "            CFRelease(window->internal);")
        self.assertLess(source.index("deinitKeyboard"), source.index("window = NULL"))
        self.assertLess(source.index("window = NULL"), source.index("CFRelease"))
        with self.assertRaises(ValueError):
            window_source(source + source)

    def test_retained_controller_cannot_follow_dead_window(self):
        signatures = [
            "void)keyboardWillShow:(NSNotification *)notification",
            "void)keyboardWillHide:(NSNotification *)notification",
            "void)textFieldTextDidChange:(NSNotification *)notification",
            "void)updateKeyboard", "void)viewDidLayoutSubviews", "void)startAnimation",
            "BOOL)textFieldShouldReturn:(UITextField *)_textField",
            "NSUInteger)supportedInterfaceOrientations", "BOOL)prefersStatusBarHidden",
            "UIRectEdge)preferredScreenEdgesDeferringSystemGestures",
        ]
        original = "".join("- (" + sig + "\n{\n}\n" for sig in signatures)
        original += "    hidingKeyboard = YES;\n    bool startTextInputMomentarily = false;"
        changed = controller_source(original)
        for sig in signatures:
            self.assertIn(sig + "\n{\n    if (!window || !window->internal)", changed)
        self.assertIn("notification.object != textField", changed)
        with self.assertRaises(ValueError):
            controller_source(original.replace("updateKeyboard", "changed"))
