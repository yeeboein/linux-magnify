"""X11 support: turn the GTK window into an EWMH dock and position it.

GTK4 dropped window type hints and window positioning, so we talk to the X
server directly with python-xlib. Works with XFCE, Cinnamon, MATE, Budgie,
KDE Plasma (X11), GNOME on Xorg, i3, Openbox, ...
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("GdkX11", "4.0")
from gi.repository import Gdk, GdkX11, GLib  # noqa: E402


class X11Dock:
    def __init__(self, window):
        self.window = window
        try:
            from Xlib import display
        except ImportError:
            print("linux-magnify: python-xlib is not installed; the dock cannot be positioned on X11.")
            self.dpy = None
            return
        self.dpy = display.Display()
        window.connect("realize", self._on_realize)

    def _xwin(self):
        surface = self.window.get_surface()
        if surface is None or not isinstance(surface, GdkX11.X11Surface):
            return None
        return self.dpy.create_resource_object("window", surface.get_xid())

    def _atom(self, name: str) -> int:
        return self.dpy.intern_atom(name)

    def _on_realize(self, *_):
        from Xlib import Xatom

        w = self._xwin()
        if w is None:
            return
        w.change_property(self._atom("_NET_WM_WINDOW_TYPE"), Xatom.ATOM, 32,
                          [self._atom("_NET_WM_WINDOW_TYPE_DOCK")])
        w.change_property(self._atom("_NET_WM_STATE"), Xatom.ATOM, 32, [
            self._atom("_NET_WM_STATE_ABOVE"), self._atom("_NET_WM_STATE_STICKY"),
            self._atom("_NET_WM_STATE_SKIP_TASKBAR"), self._atom("_NET_WM_STATE_SKIP_PAGER"),
        ])
        w.change_property(self._atom("_NET_WM_DESKTOP"), Xatom.CARDINAL, 32, [0xFFFFFFFF])
        self.dpy.flush()

    def _tell_gdk(self, w, x, y, width, height):
        """GTK doesn't know we moved the window behind its back; without this it
        thinks the dock sits at (0, 0) and squeezes popovers (the right-click menu).
        A synthetic ConfigureNotify carries root coordinates, which GDK trusts."""
        from Xlib import X
        from Xlib.protocol import event

        try:
            ev = event.ConfigureNotify(event=w, window=w, above_sibling=X.NONE, x=x, y=y,
                                       width=width, height=height, border_width=0, override=False)
            w.send_event(ev, event_mask=X.StructureNotifyMask)
            self.dpy.flush()
        except Exception as exc:
            print(f"linux-magnify: could not update window position for GTK: {exc}")
        return True

    def place(self):
        if self.dpy is None:
            return
        from Xlib import Xatom

        w = self._xwin()
        if w is None:
            return
        win = self.window
        cfg = win.cfg
        monitors = Gdk.Display.get_default().get_monitors()
        idx = cfg.monitor if 0 <= cfg.monitor < monitors.get_n_items() else 0
        mon = monitors.get_item(idx)
        if mon is None:
            return
        scale = win.get_surface().get_scale_factor()
        g = mon.get_geometry()
        mx, my, mw, mh = g.x * scale, g.y * scale, g.width * scale, g.height * scale
        ww, wh = (v * scale for v in win.view.preferred_size())

        if cfg.position == "bottom":
            x, y = mx + (mw - ww) // 2, my + mh - wh
        elif cfg.position == "top":
            x, y = mx + (mw - ww) // 2, my
        elif cfg.position == "left":
            x, y = mx, my + (mh - wh) // 2
        else:
            x, y = mx + mw - ww, my + (mh - wh) // 2
        w.configure(x=int(x), y=int(y), width=int(ww), height=int(wh))
        self._tell_gdk(w, int(x), int(y), int(ww), int(wh))
        GLib.timeout_add(400, lambda: self._tell_gdk(w, int(x), int(y), int(ww), int(wh)) and False)

        root = self.dpy.screen()
        sw, sh = root.width_in_pixels, root.height_in_pixels
        strut = [0] * 12
        if not cfg.autohide:
            r = win.view.reserved * scale
            if cfg.position == "bottom":
                strut[3] = sh - (my + mh) + r
                strut[10], strut[11] = mx, mx + mw - 1
            elif cfg.position == "top":
                strut[2] = my + r
                strut[8], strut[9] = mx, mx + mw - 1
            elif cfg.position == "left":
                strut[0] = mx + r
                strut[4], strut[5] = my, my + mh - 1
            else:
                strut[1] = sw - (mx + mw) + r
                strut[6], strut[7] = my, my + mh - 1
        w.change_property(self._atom("_NET_WM_STRUT_PARTIAL"), Xatom.CARDINAL, 32, [int(v) for v in strut])
        w.change_property(self._atom("_NET_WM_STRUT"), Xatom.CARDINAL, 32, [int(v) for v in strut[:4]])
        self.dpy.flush()


class X11Popup:
    """A borderless, always-on-top pop-up (the window previews) placed at exact coordinates."""

    def __init__(self, window):
        self.window = window
        self.pending = None
        self.hidden = False
        try:
            from Xlib import display
        except ImportError:
            self.dpy = None
            return
        self.dpy = display.Display()
        window.connect("realize", self._on_realize)
        window.connect("map", lambda *_: GLib.idle_add(self._apply))

    def _xwin(self):
        surface = self.window.get_surface()
        if surface is None or not isinstance(surface, GdkX11.X11Surface):
            return None
        return self.dpy.create_resource_object("window", surface.get_xid())

    def _on_realize(self, *_):
        from Xlib import Xatom

        w = self._xwin()
        if w is None:
            return
        atom = self.dpy.intern_atom
        # Window managers don't give focus to notification/tooltip windows.
        w.change_property(atom("_NET_WM_WINDOW_TYPE"), Xatom.ATOM, 32,
                          [atom("_NET_WM_WINDOW_TYPE_NOTIFICATION"), atom("_NET_WM_WINDOW_TYPE_TOOLTIP")])
        w.change_property(atom("_NET_WM_STATE"), Xatom.ATOM, 32, [
            atom("_NET_WM_STATE_ABOVE"), atom("_NET_WM_STATE_STICKY"),
            atom("_NET_WM_STATE_SKIP_TASKBAR"), atom("_NET_WM_STATE_SKIP_PAGER"),
        ])
        # No title bar or border (Motif hints, honoured by practically every window manager).
        w.change_property(atom("_MOTIF_WM_HINTS"), atom("_MOTIF_WM_HINTS"), 32, [2, 0, 0, 0, 0])
        # Never take keyboard focus away from the user's windows.
        self._no_focus(w)
        self.dpy.flush()

    def _no_focus(self, w):
        """GTK asks for focus (input hint + WM_TAKE_FOCUS); a preview mustn't take it."""
        from Xlib import Xatom, Xutil

        atom = self.dpy.intern_atom
        w.set_wm_hints(flags=Xutil.InputHint, input=0)
        w.change_property(atom("_NET_WM_USER_TIME"), Xatom.CARDINAL, 32, [0])
        protocols = [p for p in (w.get_wm_protocols() or []) if p != atom("WM_TAKE_FOCUS")]
        w.set_wm_protocols(protocols)

    def place(self, x: int, y: int, width: int, height: int):
        self.pending = (int(x), int(y), int(width), int(height))
        self.hidden = False
        if self.window.get_mapped():
            self._apply()

    def hide(self):
        """Make the (still mapped) pop-up invisible and click-through with an empty shape.
        Moving it off-screen isn't enough: some window managers pull windows back into view."""
        self.pending = None
        self.hidden = True
        self._set_shape(empty=True)

    def _set_shape(self, empty: bool):
        if self.dpy is None:
            return
        w = self._xwin()
        if w is None:
            return
        try:
            from Xlib import X
            from Xlib.ext import shape
            if empty:
                w.shape_rectangles(shape.SO.Set, shape.SK.Bounding, X.Unsorted, 0, 0, [])
            else:
                w.shape_mask(shape.SO.Set, shape.SK.Bounding, 0, 0, X.NONE)
            self.dpy.flush()
        except Exception as exc:
            print(f"linux-magnify: preview shape: {exc}")

    def _apply(self):
        if self.hidden:
            self._set_shape(empty=True)
            return False
        if self.dpy is None or self.pending is None:
            return False
        w = self._xwin()
        if w is None:
            return False
        x, y, width, height = self.pending
        self._set_shape(empty=False)
        self._no_focus(w)  # GTK may have re-applied its hints when mapping
        w.configure(x=x, y=y, width=width, height=height)
        X11Dock._tell_gdk(self, w, x, y, width, height)
        self.dpy.flush()
        return False
