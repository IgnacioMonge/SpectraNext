from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools import installer_screen_template, spectrum_screen


class InstallerScreenTemplateTests(unittest.TestCase):
    def test_template_has_canonical_geometry(self) -> None:
        screen = installer_screen_template.build_template("DEMO")
        self.assertEqual(len(screen), spectrum_screen.SCR_SIZE)
        bottom_row = spectrum_screen.INSTALLER_PANEL_ROWS["bottom"]
        for row in range(bottom_row, bottom_row + 2):
            start = 6144 + row * 32 + installer_screen_template.PANEL_X
            self.assertEqual(
                screen[start : start + installer_screen_template.PANEL_WIDTH],
                bytes((spectrum_screen.INSTALLER_ATTR,))
                * installer_screen_template.PANEL_WIDTH,
            )
        self.assertEqual(installer_screen_template.ARTWORK_HEIGHT, 192)
        self.assertEqual(installer_screen_template.PANEL_X, 12)
        self.assertEqual(installer_screen_template.PANEL_WIDTH, 8)

    def test_top_template_moves_only_the_fixed_panel(self) -> None:
        screen = installer_screen_template.build_template("DEMO", "top")
        top_row = spectrum_screen.INSTALLER_PANEL_ROWS["top"]
        start = 6144 + top_row * 32 + installer_screen_template.PANEL_X
        self.assertEqual(
            screen[start : start + installer_screen_template.PANEL_WIDTH],
            bytes((spectrum_screen.INSTALLER_ATTR,))
            * installer_screen_template.PANEL_WIDTH,
        )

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
