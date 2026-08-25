from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools import installer_screen_template, spectrum_screen


class InstallerScreenTemplateTests(unittest.TestCase):
    def test_template_has_canonical_geometry(self) -> None:
        screen = installer_screen_template.build_template("DEMO")
        self.assertEqual(len(screen), spectrum_screen.SCR_SIZE)
        bar = screen[
            6144
            + installer_screen_template.PROGRESS_Y * 32
            + installer_screen_template.PROGRESS_X : 6144
            + installer_screen_template.PROGRESS_Y * 32
            + installer_screen_template.PROGRESS_X
            + installer_screen_template.PROGRESS_WIDTH
        ]
        self.assertEqual(bar, b"F" * installer_screen_template.PROGRESS_WIDTH)
        self.assertEqual(installer_screen_template.ARTWORK_HEIGHT, 168)
        self.assertEqual(installer_screen_template.ABOVE_BAR_HEIGHT, 168)
        self.assertEqual(installer_screen_template.PROGRESS_X, 10)
        self.assertEqual(installer_screen_template.PROGRESS_WIDTH, 13)

    def test_writes_scr_and_png_preview(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "template.scr"
            preview = root / "template.png"
            installer_screen_template.write_template(output, preview, "DEMO")
            self.assertEqual(output.stat().st_size, 6912)
            self.assertTrue(preview.read_bytes().startswith(b"\x89PNG"))

    def test_rejects_title_that_does_not_fit(self) -> None:
        with self.assertRaisesRegex(ValueError, "at most 32"):
            installer_screen_template.build_template("X" * 32)


if __name__ == "__main__":
    unittest.main()
