"""Detach SDL UIKit callbacks while the native SDL_Window is still owned."""
import difflib
import hashlib

# libsdl-org/SDL 8bf3b7215ad9fc3deb583c6a3a37c6c67f2e24e4
PINS = {
    "SDL_uikitwindow.m": "18546e7e68bf2c609becb459fa02f230cc6de20fb8043ee518a5b5be43a76c60",
    "SDL_uikitviewcontroller.m": "ffb721ab2c14032b1443ea646bf1465d8b96519af797b5e67db61f98fe97e55a",
}


def once(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError("SDL UIKit window lifecycle changed at " + anchor)
    return text.replace(anchor, replacement, 1)


def window_source(text):
    # UIKit can retain the controller after SDL destroys its backing window.
    anchor = "            [data.viewcontroller stopAnimation];"
    text = once(text, anchor, anchor + """
#ifdef SDL_IPHONE_KEYBOARD
            [data.viewcontroller deinitKeyboard];
#endif""")
    anchor = "            CFRelease(window->internal);"
    return once(text, anchor, "            data.viewcontroller.window = NULL;\n" + anchor)


def controller_source(text):
    for method, result in [
        ("void)keyboardWillShow:(NSNotification *)notification", ""),
        ("void)keyboardWillHide:(NSNotification *)notification", ""),
        ("void)textFieldTextDidChange:(NSNotification *)notification", ""),
        ("void)updateKeyboard", ""),
        ("void)viewDidLayoutSubviews", ""),
        ("void)startAnimation", ""),
        ("BOOL)textFieldShouldReturn:(UITextField *)_textField", " YES"),
        ("NSUInteger)supportedInterfaceOrientations", " UIInterfaceOrientationMaskAll"),
        ("BOOL)prefersStatusBarHidden", " NO"),
        ("UIRectEdge)preferredScreenEdgesDeferringSystemGestures", " UIRectEdgeNone"),
    ]:
        anchor = "- (" + method + "\n{"
        text = once(text, anchor, anchor + "\n    if (!window || !window->internal) { return" + result + "; }")
    # Ignore system keyboard changes from other windows when no text field
    # is active. A height of zero must still undo a previous translation.
    text = once(text, "    hidingKeyboard = YES;", """    if (!textFieldFocused && !keyboardHeight) { return; }
    hidingKeyboard = YES;""")
    text = once(text, "    bool startTextInputMomentarily =", """    if (notification.object != textField) { return; }
    bool startTextInputMomentarily =""")
    return text


def patch_uikit(sdk, diffs):
    records = []
    for name, transform in zip(PINS, (window_source, controller_source)):
        path = sdk / "thirdparty/sdl3/src/video/uikit" / name
        before = path.read_text(encoding="utf8")
        digest = hashlib.sha256(before.encode()).hexdigest()
        if digest != PINS[name]:
            raise ValueError("Unexpected pinned SDL source: " + name)
        after = transform(before)
        path.write_text(after, encoding="utf8", newline="\n")
        target = diffs / (name + ".diff")
        target.write_text("".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                                      "a/" + name, "b/" + name)), encoding="utf8")
        records.append({"path": "sdk/" + path.relative_to(sdk).as_posix(), "before_sha256": digest,
                        "after_sha256": hashlib.sha256(after.encode()).hexdigest(), "diff": target.name})
    return records
