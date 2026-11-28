import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from linux_magnify import windows
from linux_magnify.config import Config
from linux_magnify.thumbs import from_raw
from linux_magnify.windows import Window


def gradient(w, h):
    return b"".join(bytes([x * 255 // w, 10, 200, 255]) for _ in range(h) for x in range(w))


class ThumbTest(unittest.TestCase):
    def test_scaled_to_fit_keeping_aspect(self):
        t = from_raw(gradient(800, 400), 800, 400, 3200, True, 220, 138)
        self.assertEqual((t.width, t.height), (220, 110))
        self.assertEqual(t.stride * t.height, len(t.data))

    def test_small_windows_are_not_enlarged(self):
        t = from_raw(gradient(100, 50), 100, 50, 400, True, 220, 138)
        self.assertEqual((t.width, t.height), (100, 50))

    def test_opaque_source_gets_full_alpha(self):
        data = b"".join(bytes([1, 2, 3, 0]) for _ in range(16))  # X11 BGRX: alpha byte is garbage
        t = from_raw(data, 4, 4, 16, False, 10, 10)
        self.assertEqual(t.data[3], 255)

    def test_truncated_data_is_rejected(self):
        self.assertIsNone(from_raw(b"\0" * 10, 100, 100, 400, True, 50, 50))


class KWinThumbnailTest(unittest.TestCase):
    def test_reads_the_helper_output(self):
        with tempfile.TemporaryDirectory() as d:
            helper = Path(d) / "linux-magnify-shot"
            raw = gradient(64, 32)
            (Path(d) / "img").write_bytes(raw)
            helper.write_text(f"#!/bin/sh\ncp {d}/img \"$2\"\necho 64 32 256 6\n")
            helper.chmod(0o755)
            backend = windows.KWinBackend.__new__(windows.KWinBackend)
            with mock.patch.dict(os.environ, {"PATH": f"{d}:{os.environ['PATH']}"}):
                t = backend.thumbnail(Window("{abc}", "x"), 32, 32)
        self.assertEqual((t.width, t.height), (32, 16))

    def test_no_helper_means_no_thumbnail(self):
        backend = windows.KWinBackend.__new__(windows.KWinBackend)
        with mock.patch.object(windows.shutil, "which", lambda name: None), \
                mock.patch.object(windows.os, "access", lambda *a: False):
            self.assertIsNone(backend.thumbnail(Window("{abc}", "x"), 32, 32))


class GrimTest(unittest.TestCase):
    def test_only_visible_windows_are_captured(self):
        calls = []
        with mock.patch.object(windows.shutil, "which", lambda n: "/usr/bin/grim"), \
                mock.patch.object(windows, "_run", lambda cmd, timeout=1.5: calls.append(cmd)):
            windows.grim_thumbnail(Window("1", "a", geometry=(0, 0, 800, 600), visible=False), 220, 138)
            windows.grim_thumbnail(Window("2", "a", geometry=(10, 20, 800, 600)), 220, 138)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][:3], ["grim", "-g", "10,20 800x600"])


class ConfigDefaultsTest(unittest.TestCase):
    def test_dock_behaviour_defaults(self):
        c = Config()
        self.assertTrue(c.show_previews)
        self.assertTrue(c.click_minimize)


if __name__ == "__main__":
    unittest.main()
