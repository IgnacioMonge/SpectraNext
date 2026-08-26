from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from tools import build_installer, installer_package, spectrum_screen


class BuildInstallerTests(unittest.TestCase):
    def fixture(self, root: Path) -> Path:
        (root / "VERSION").write_text("1.2.3\n", encoding="ascii")
        (root / "DEMO.tap").write_bytes(b"TAPE" * 32)
        (root / "DEMO.DAT").write_bytes(bytes(range(128)))
        (root / "loading.scr").write_bytes(bytes(6912))
        manifest = root / "installer.json"
        manifest.write_text(
            json.dumps(
                {
                    "resource": "Demo application",
                    "stem": "DEMO",
                    "version": {"source": "VERSION"},
                    "minimum_firmware": "0.9-6fc153a3",
                    "screen": {
                        "source": "loading.scr",
                        "placement": "bottom",
                    },
                    "launch": {"tap": "DEMO.tap"},
                    "files": [
                        {"source": "DEMO.tap", "name": "DEMO.tap", "role": "TAPE"},
                        {"source": "DEMO.DAT", "name": "DEMO.DAT", "role": "DATA"},
                    ],
                }
            ),
            encoding="utf-8",
        )
        return manifest

    def test_builds_complete_publishable_resource(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "public"
            preview = root / "preview.png"
            written = build_installer.build(self.fixture(root), output, preview=preview)
            self.assertEqual(
                {path.name for path in written},
                {
                    "boot.zx",
                    "DEMO.INS",
                    "DEMO.PKG",
                    "DEMO.SCR",
                    "package.json",
                    "index.txt",
                },
            )
            package = (output / "DEMO.PKG").read_bytes()
            records = installer_package.validate_package(package)
            self.assertEqual(len(records), 4)
            self.assertTrue((output / "boot.zx").read_bytes())
            self.assertGreater((output / "DEMO.INS").stat().st_size, 1700)
            self.assertEqual((output / "DEMO.SCR").stat().st_size, 6912)
            self.assertEqual(
                (output / "DEMO.SCR").read_bytes(),
                (root / "loading.scr").read_bytes(),
            )
            self.assertTrue(preview.read_bytes().startswith(b"\x89PNG"))
            public = json.loads((output / "package.json").read_text())
            self.assertEqual(public["version"], "1.2.3")

    def test_rejects_missing_launch_payload_and_unsafe_stem(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = self.fixture(root)
            data = json.loads(manifest.read_text())
            data["launch"]["tap"] = "MISSING.tap"
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(build_installer.BuildError, "launch TAP"):
                build_installer.build(manifest, root / "public")
            data["stem"] = "bad-name"
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(build_installer.BuildError, "stem"):
                build_installer.build(manifest, root / "public2")

    def test_preview_cannot_leak_into_publishable_resource(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "public"
            with self.assertRaisesRegex(build_installer.BuildError, "preview"):
                build_installer.build(
                    self.fixture(root), output, preview=output / "preview.png"
                )

    def test_rejects_noncanonical_placement(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = self.fixture(root)
            data = json.loads(manifest.read_text())
            data["screen"]["placement"] = "middle"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(build_installer.BuildError, "top.*bottom"):
                build_installer.validate_inputs(manifest)

    def test_screen_defaults_to_bottom_placement(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = self.fixture(root)
            data = json.loads(manifest.read_text())
            del data["screen"]["placement"]
            manifest.write_text(json.dumps(data), encoding="utf-8")

            self.assertEqual(
                build_installer.validate_inputs(manifest).placement, "bottom"
            )

    def test_accepts_offset_and_independent_panel_palettes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = self.fixture(root)
            data = json.loads(manifest.read_text())
            data["screen"]["placement"] = "top"
            data["screen"].update(
                {
                    "row_offset": 0,
                    "bar_palette": "yellow-on-black",
                    "text_palette": "white-on-black",
                }
            )
            manifest.write_text(json.dumps(data), encoding="utf-8")
            inputs = build_installer.validate_inputs(manifest)
            self.assertEqual(inputs.row_offset, 0)
            self.assertEqual(inputs.palette, "white-on-black")
            self.assertEqual(inputs.bar_palette, "yellow-on-black")
            self.assertEqual(inputs.text_palette, "white-on-black")
            config = build_installer._config_text(
                b"",
                inputs.placement,
                palette=inputs.palette,
                row_offset=inputs.row_offset,
                bar_palette=inputs.bar_palette,
                text_palette=inputs.text_palette,
            )
            self.assertIn("defc PROGRESS_Y = 1", config)
            self.assertIn("defc BAR_UI_ATTR = $46", config)
            self.assertIn("defc STATUS_UI_ATTR = $47", config)
            data["screen"]["bar_palette"] = "invalid"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(
                build_installer.BuildError, "ink.*paper.*ZX"
            ):
                build_installer.validate_inputs(manifest)

    def test_legacy_palette_still_applies_to_bar_and_text(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = self.fixture(root)
            data = json.loads(manifest.read_text())
            data["screen"]["palette"] = "black-on-white"
            manifest.write_text(json.dumps(data), encoding="utf-8")

            inputs = build_installer.validate_inputs(manifest)

            self.assertEqual(inputs.bar_palette, "black-on-white")
            self.assertEqual(inputs.text_palette, "black-on-white")

    def test_assembles_split_staging_installer_without_screen_backup(self) -> None:
        package = bytes(installer_package.PRIMARY_PACKAGE_SIZE + 1)
        image = build_installer.assemble_installer(
            build_installer._config_text(package, "bottom"),
            build_installer._paths_text("LONGNAME.PKG", "LONGNAME.$$$"),
        )
        self.assertGreater(len(image), 2700)

    def test_split_build_computes_the_package_sram_tail(self) -> None:
        self.assertEqual(installer_package.sram_tail_size(43287), 5815)

    def test_force_install_is_an_explicit_development_build_option(self) -> None:
        normal = build_installer._config_text(b"package", "bottom")
        forced = build_installer._config_text(
            b"package", "bottom", force_install=True
        )

        self.assertIn("defc INSTALL_FORCE_INSTALL = 0", normal)
        self.assertIn("defc INSTALL_FORCE_INSTALL = 1", forced)


if __name__ == "__main__":
    unittest.main()
