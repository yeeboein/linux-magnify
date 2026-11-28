"""Window thumbnails: scale a captured image down to preview-card size.

A thumbnail is a ``Thumb`` (width, height, stride, BGRA premultiplied bytes):
cairo's ARGB32 layout, which GTK turns straight into a texture.
"""

from __future__ import annotations

from dataclasses import dataclass

import cairo


@dataclass
class Thumb:
    width: int
    height: int
    stride: int
    data: bytes


def _scaled(src: cairo.ImageSurface, max_w: int, max_h: int) -> Thumb:
    sw, sh = src.get_width(), src.get_height()
    scale = min(max_w / sw, max_h / sh, 1.0)
    w, h = max(1, int(sw * scale)), max(1, int(sh * scale))
    dst = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(dst)
    cr.scale(scale, scale)
    cr.set_source_surface(src, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_GOOD)
    cr.paint()
    dst.flush()
    return Thumb(w, h, dst.get_stride(), bytes(dst.get_data()))


def from_raw(data: bytes, width: int, height: int, stride: int, has_alpha: bool,
             max_w: int, max_h: int) -> Thumb | None:
    """``data`` is 32-bit BGRA/BGRX little-endian (X11 ZPixmap, KWin ARGB32)."""
    if width <= 0 or height <= 0 or len(data) < stride * height:
        return None
    fmt = cairo.FORMAT_ARGB32 if has_alpha else cairo.FORMAT_RGB24
    src = cairo.ImageSurface.create_for_data(bytearray(data[:stride * height]), fmt, width, height, stride)
    return _scaled(src, max_w, max_h)


def from_png(path: str, max_w: int, max_h: int) -> Thumb | None:
    try:
        src = cairo.ImageSurface.create_from_png(path)
    except (cairo.Error, OSError, MemoryError):
        return None
    return _scaled(src, max_w, max_h)
