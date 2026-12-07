"""Mac window top, as in GlintMail: no separate title bar strip. The page runs under a clear title bar, the traffic
lights sit on the app's own surface, and an empty unified toolbar gives them the taller Mac app spacing (52 pt).
The page leaves room for them (html.mac-native in the frontend)."""
from __future__ import annotations

import sys

_TOKENS: list = []


def clear(w) -> None:
    """macOS 26 paints the title bar container opaque even when it is 'transparent'; clear it."""
    try:
        box = w.standardWindowButton_(0).superview().superview()  # NSTitlebarContainerView
    except Exception:
        return
    import warnings

    warnings.filterwarnings("ignore", message="PyObjCPointer created")
    stack = [box]
    while stack:
        v = stack.pop()
        layer = v.layer()
        if layer is not None and layer.backgroundColor() is not None and "Widget" not in str(v.className()):
            layer.setBackgroundColor_(None)
        stack.extend(v.subviews() or [])


def _on_main(fn) -> None:
    from Foundation import NSOperationQueue, NSThread

    if NSThread.isMainThread():
        fn()
    else:
        NSOperationQueue.mainQueue().addOperationWithBlock_(fn)


def apply(window) -> None:
    if sys.platform != "darwin":
        return

    def go():
        import AppKit

        w = getattr(window, "native", None)
        if w is None:
            return
        w.setStyleMask_(w.styleMask() | AppKit.NSWindowStyleMaskFullSizeContentView)
        w.setTitlebarAppearsTransparent_(True)
        w.setTitleVisibility_(AppKit.NSWindowTitleHidden)
        w.setMovableByWindowBackground_(False)
        if w.toolbar() is None:
            bar = AppKit.NSToolbar.alloc().initWithIdentifier_("tuyi")
            bar.setShowsBaselineSeparator_(False)
            w.setToolbar_(bar)
            w.setToolbarStyle_(AppKit.NSWindowToolbarStyleUnified)
        clear(w)
        if _TOKENS:
            return
        nc = AppKit.NSNotificationCenter.defaultCenter()

        def watch(name, fn):
            _TOKENS.append(nc.addObserverForName_object_queue_usingBlock_(
                name, w, AppKit.NSOperationQueue.mainQueue(), lambda _note: fn()))

        for name in ("NSWindowDidBecomeKeyNotification", "NSWindowDidResignKeyNotification",
                     "NSWindowDidEndLiveResizeNotification", "NSWindowDidChangeScreenNotification",
                     "NSWindowDidExitFullScreenNotification"):
            watch(name, lambda: clear(w))
        # In full screen the lights hide, so the empty toolbar would only leave a gap
        watch("NSWindowWillEnterFullScreenNotification", lambda: w.toolbar() and w.toolbar().setVisible_(False))
        watch("NSWindowDidExitFullScreenNotification", lambda: w.toolbar() and w.toolbar().setVisible_(True))

    try:
        _on_main(go)
    except Exception:
        pass


def zoom(window) -> None:
    """Double press on the top strip: what the system setting says (zoom or minimize), as on a real title bar."""
    if sys.platform != "darwin":
        return

    def go():
        from Foundation import NSUserDefaults

        w = getattr(window, "native", None)
        if w is None:
            return
        act = NSUserDefaults.standardUserDefaults().stringForKey_("AppleActionOnDoubleClick") or "Maximize"
        if act == "Minimize":
            w.performMiniaturize_(None)
        elif act != "None":
            w.performZoom_(None)

    _on_main(go)
