"""Window previews: a strip of cards (thumbnail + title + close button) above a dock icon.

It's its own little surface, not a GtkPopover: a layer-shell overlay on
Wayland, a borderless pop-up placed with Xlib on X11. Thumbnails are captured
in a worker thread; until one arrives, the card shows the app's icon.
"""

from __future__ import annotations

import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

THUMB_W, THUMB_H = 220, 138
THUMB_TTL = 4.0  # seconds before a cached thumbnail is captured again

CSS = b"""
window.lm-preview { background: transparent; }
.lm-preview-box {
    background: rgba(28, 28, 32, 0.92);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 14px;
    padding: 10px;
}
.lm-card { border-radius: 10px; padding: 6px; }
.lm-card:hover { background: rgba(255, 255, 255, 0.10); }
.lm-card.lm-active { background: rgba(255, 255, 255, 0.16); }
.lm-thumb { background: rgba(0, 0, 0, 0.35); border-radius: 6px; }
.lm-title { color: white; font-size: 0.9em; }
.lm-minimized { color: rgba(255, 255, 255, 0.55); font-size: 0.8em; }
.lm-close {
    min-width: 22px; min-height: 22px; padding: 0; border-radius: 999px;
    background: rgba(0, 0, 0, 0.6); color: white;
}
.lm-close:hover { background: #e01b24; }
"""


def texture(thumb) -> Gdk.Texture:
    return Gdk.MemoryTexture.new(thumb.width, thumb.height, Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED,
                                 GLib.Bytes.new(thumb.data), thumb.stride)


class PreviewWindow(Gtk.Window):
    def __init__(self, app, mode: str, on_focus, on_close, on_hover_change):
        super().__init__(application=app, title="linux-magnify previews")
        self.mode = mode
        self._on_focus, self._on_close, self._on_hover_change = on_focus, on_close, on_hover_change
        self.set_decorated(False)
        self.set_resizable(False)
        self.add_css_class("lm-preview")
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.item = None
        self.pointer_inside = False
        self._thumbs: dict[str, tuple[float, object]] = {}
        self._pictures: dict[str, Gtk.Overlay] = {}
        self._generation = 0
        self._x11 = None
        self.shown = False

        self.box = Gtk.Box(spacing=8)
        self.box.add_css_class("lm-preview-box")
        self.set_child(self.box)

        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_: self._set_inside(True))
        motion.connect("leave", lambda *_: self._set_inside(False))
        self.add_controller(motion)

        if mode == "layer":
            gi.require_version("Gtk4LayerShell", "1.0")
            from gi.repository import Gtk4LayerShell as LS
            LS.init_for_window(self)
            LS.set_namespace(self, "magdoc-preview")
            LS.set_layer(self, LS.Layer.OVERLAY)
            LS.set_keyboard_mode(self, LS.KeyboardMode.NONE)
            LS.set_exclusive_zone(self, -1)
        elif mode == "x11":
            from .x11 import X11Popup
            self._x11 = X11Popup(self)
            # Map it once now, off-screen, and later only move it: a window that is mapped
            # right after a click gets focused by the window manager, a moved one doesn't.
            self._x11.hide()
            self.set_visible(True)

    def _set_inside(self, inside: bool):
        self.pointer_inside = inside
        self._on_hover_change(inside)

    # ---------------------------------------------------------------- content
    def show_for(self, item, backend, cfg, anchor: tuple[int, int], monitor) -> None:
        """Show the windows of ``item``. ``anchor`` is the icon's centre on the monitor
        (along the dock) and the distance from the screen edge to stay clear of."""
        self.item = item
        self._generation += 1
        self._fill(item, backend)
        self.shown = True
        self._placement = (cfg, anchor, monitor)
        self._place(cfg, anchor, monitor)
        if not self.get_visible():
            self.set_visible(True)  # not present(): that asks the window manager to focus it
        self._capture(item, backend, self._generation)

    def refresh(self, backend) -> None:
        """The item's windows changed (one closed, a title changed): rebuild the cards."""
        if self.item is None or not self.shown:
            return
        if not self.item.windows:
            self.hide_preview()
            return
        self._generation += 1
        self._fill(self.item, backend)
        if getattr(self, "_placement", None):
            self._place(*self._placement)  # fewer/more cards: keep the strip centred on the icon
        self._capture(self.item, backend, self._generation)

    def hide_preview(self) -> None:
        self.item = None
        self.pointer_inside = False
        self.shown = False
        if self._x11 is not None:
            self._x11.hide()  # stays mapped (see __init__), but invisible and click-through
        else:
            self.set_visible(False)

    def _fill(self, item, backend) -> None:
        while (child := self.box.get_first_child()) is not None:
            self.box.remove(child)
        self._pictures.clear()
        for win in item.windows:
            self.box.append(self._card(item, win, backend))

    def _card(self, item, win, backend) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.add_css_class("lm-card")
        if win.focused:
            card.add_css_class("lm-active")

        overlay = Gtk.Overlay()
        overlay.set_size_request(THUMB_W, THUMB_H)
        frame = Gtk.Box()
        frame.add_css_class("lm-thumb")
        frame.set_size_request(THUMB_W, THUMB_H)
        overlay.set_child(frame)
        cached = self._thumbs.get(win.wid)
        self._set_picture(overlay, frame, item, cached[1] if cached else None)
        self._pictures[win.wid] = overlay

        close = Gtk.Button.new_from_icon_name("window-close-symbolic")
        close.add_css_class("lm-close")
        close.set_tooltip_text("Close window")
        close.set_halign(Gtk.Align.END)
        close.set_valign(Gtk.Align.START)
        close.set_margin_top(4)
        close.set_margin_end(4)
        close.connect("clicked", lambda *_: self._on_close(win))
        overlay.add_overlay(close)
        card.append(overlay)

        title = Gtk.Label(label=win.title or item.name, xalign=0)
        title.set_ellipsize(Pango.EllipsizeMode.END)
        title.set_max_width_chars(26)
        title.set_width_chars(1)
        title.set_size_request(THUMB_W, -1)
        title.add_css_class("lm-title")
        card.append(title)
        if win.minimized:
            state = Gtk.Label(label="Minimized", xalign=0)
            state.add_css_class("lm-minimized")
            card.append(state)

        click = Gtk.GestureClick()
        click.set_button(0)

        def released(gesture, *_):
            if gesture.get_current_button() == Gdk.BUTTON_MIDDLE:
                self._on_close(win)
            else:
                self._on_focus(win)
        click.connect("released", released)
        card.add_controller(click)
        card.set_tooltip_text(win.title or item.name)
        return card

    def _set_picture(self, overlay: Gtk.Overlay, frame: Gtk.Box, item, thumb) -> None:
        while (child := frame.get_first_child()) is not None:
            frame.remove(child)
        if thumb is not None:
            pic = Gtk.Picture.new_for_paintable(texture(thumb))
            pic.set_content_fit(Gtk.ContentFit.CONTAIN)
            pic.set_hexpand(True)
            pic.set_vexpand(True)
            frame.append(pic)
        else:
            img = Gtk.Image.new_from_gicon(item.icon) if item.icon else Gtk.Image.new_from_icon_name(
                "application-x-executable")
            img.set_pixel_size(64)
            img.set_hexpand(True)
            img.set_halign(Gtk.Align.CENTER)
            img.set_valign(Gtk.Align.CENTER)
            frame.append(img)

    # -------------------------------------------------------------- thumbnails
    def _capture(self, item, backend, generation: int) -> None:
        wins = [w for w in item.windows
                if w.wid not in self._thumbs or time.monotonic() - self._thumbs[w.wid][0] > THUMB_TTL]
        if not wins:
            return

        def work():
            for w in wins:
                if generation != self._generation:
                    return
                try:
                    thumb = backend.thumbnail(w, THUMB_W, THUMB_H)
                except Exception:
                    thumb = None
                GLib.idle_add(self._got_thumb, generation, item, w.wid, thumb)
        threading.Thread(target=work, daemon=True).start()

    def _got_thumb(self, generation, item, wid, thumb):
        if thumb is None:
            if wid not in self._thumbs:
                self._thumbs[wid] = (time.monotonic(), None)
            return GLib.SOURCE_REMOVE
        self._thumbs[wid] = (time.monotonic(), thumb)
        overlay = self._pictures.get(wid)
        if generation == self._generation and overlay is not None:
            self._set_picture(overlay, overlay.get_child(), item, thumb)
        return GLib.SOURCE_REMOVE

    # --------------------------------------------------------------- placement
    def _size(self) -> tuple[int, int]:
        child = self.get_child()
        w = child.measure(Gtk.Orientation.HORIZONTAL, -1).natural
        h = child.measure(Gtk.Orientation.VERTICAL, w).natural
        return w, h

    def _place(self, cfg, anchor: tuple[int, int], monitor) -> None:
        center, gap = anchor
        g = monitor.get_geometry()
        w, h = self._size()
        horizontal = cfg.position in ("bottom", "top")
        length = g.width if horizontal else g.height
        size = w if horizontal else h
        start = int(max(8, min(center - size / 2, length - size - 8)))
        if self.mode == "layer":
            from gi.repository import Gtk4LayerShell as LS
            edge = {"bottom": LS.Edge.BOTTOM, "top": LS.Edge.TOP, "left": LS.Edge.LEFT, "right": LS.Edge.RIGHT}
            along = LS.Edge.LEFT if horizontal else LS.Edge.TOP
            for name, e in edge.items():
                LS.set_anchor(self, e, name == cfg.position or e == along)
                LS.set_margin(self, e, 0)
            LS.set_margin(self, edge[cfg.position], gap)
            LS.set_margin(self, along, start)
            LS.set_monitor(self, monitor)
        elif self._x11 is not None:
            if cfg.position == "bottom":
                x, y = g.x + start, g.y + g.height - gap - h
            elif cfg.position == "top":
                x, y = g.x + start, g.y + gap
            elif cfg.position == "left":
                x, y = g.x + gap, g.y + start
            else:
                x, y = g.x + g.width - gap - w, g.y + start
            self._x11.place(x, y, w, h)
