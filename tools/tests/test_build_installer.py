from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from tools import build_installer, installer_package, spectrum_screen


class BuildInstallerTests(unittest.TestCase):
    @staticmethod
    def tap_code(payload: bytes, address: int = 0x7000) -> bytes:
        header = (
            b"\0\x03"
            + b"DEMO".ljust(10, b" ")
            + len(payload).to_bytes(2, "little")
            + address.to_bytes(2, "little")
            + (0x8000).to_bytes(2, "little")
        )
        return b"".join(
            (
                build_installer._tap_block(header),
                build_installer._tap_block(b"\xff" + payload),
            )
        )

    @staticmethod
    def basic_lines(image: bytes) -> list[tuple[int, bytes]]:
        """Return tokenized BASIC lines from a generated single-program .ZX."""
        header_length = int.from_bytes(image[:2], "little")
        data_block = 2 + header_length
        data_length = int.from_bytes(image[data_block : data_block + 2], "little")
        payload_start = data_block + 2
        payload = image[payload_start : payload_start + data_length - 1]
        if payload[:1] != b"\xff":
            raise AssertionError(".ZX data block is not a BASIC program")

        program = payload[1:]
        lines: list[tuple[int, bytes]] = []
        offset = 0
        while offset < len(program):
            number = int.from_bytes(program[offset : offset + 2], "big")
            length = int.from_bytes(program[offset + 2 : offset + 4], "little")
            body = program[offset + 4 : offset + 4 + length]
            lines.append((number, body[1:-1]))
            offset += 4 + length
        return lines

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

    def test_metadata_without_payloads_still_validates_declarations(self) -> None:
        cases = (
            ("files", [{"source": "", "name": "DEMO.tap", "role": "TAPE"}], "source"),
            ("files", [{"source": 1, "name": "DEMO.tap", "role": "TAPE"}], "source"),
            ("files", [{"source": "DEMO.tap", "name": "../DEMO.tap", "role": "TAPE"}], "name"),
            ("files", [{"source": "DEMO.tap", "name": "DEMO.tap", "role": "BAD"}], "role"),
            ("launch", {"tap": "MISSING.tap"}, "launch TAP"),
            ("launch", {"tap": "DEMO.tap", "mode": "bad"}, "launch mode"),
            ("version", {"source": "MISSING.version"}, "version source"),
            ("screen", {"source": "MISSING.scr"}, "source file"),
            ("screen", {"source": "loading.scr", "placement": "middle"}, "placement"),
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = self.fixture(root)
            original = json.loads(manifest.read_text(encoding="utf-8"))
            (root / "DEMO.tap").unlink()
            (root / "DEMO.DAT").unlink()
            self.assertEqual(build_installer.validate_metadata(manifest).version, (1, 2, 3))
            for field, value, error in cases:
                with self.subTest(field=field, value=value):
                    manifest.write_text(
                        json.dumps({**original, field: value}), encoding="utf-8"
                    )
                    with self.assertRaisesRegex(build_installer.BuildError, error):
                        build_installer.validate_metadata(manifest)

    def test_firmware_minimum_and_beta_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            manifest = self.fixture(Path(temporary))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            for firmware in ("0.8", "0.8-c66d0eaf", "0.9-0881254b", "0.9-deadbeef", "0.9", "0.10-beta", "1.1-deadbeef"):
                with self.subTest(firmware=firmware):
                    data["minimum_firmware"] = firmware
                    manifest.write_text(json.dumps(data), encoding="utf-8")
                    with self.assertRaises(build_installer.BuildError):
                        build_installer.load_manifest(manifest)
            for firmware in (
                "0.9-6fc153a3",
                "0.9-9cca51b2",
                "0.9-a08ce27e",
                "1.0-35711222",
                "1.1-88b77c01",
                "1.5-540277fd",
                "1.6-5fa04408",
                "2.0-79607872",
                "2.0-cba36a12",
                "2.1-9ba5a90d",
                "2.1-981cb29b",
                "2.1-d4450169",
                "0.10",
                "1.0.0",
            ):
                data["minimum_firmware"] = firmware
                manifest.write_text(json.dumps(data), encoding="utf-8")
                self.assertEqual(build_installer.load_manifest(manifest)["minimum_firmware"], firmware)
        self.assertLess(
            build_installer.firmware_version("2.1-9ba5a90d", "beta"),
            build_installer.firmware_version("2.1-981cb29b", "stable"),
        )
        self.assertLess(
            build_installer.firmware_version("2.1-981cb29b", "previous"),
            build_installer.firmware_version("2.1-d4450169", "stable"),
        )
        self.assertLess(
            build_installer.firmware_version("0.9-6fc153a3", "minimum"),
            build_installer.firmware_version("0.9-9cca51b2", "actual"),
        )
        self.assertLess(
            build_installer.firmware_version("0.9-9cca51b2", "previous"),
            build_installer.firmware_version("0.9-a08ce27e", "actual"),
        )
        self.assertLess(
            build_installer.firmware_version("0.9-a08ce27e", "previous"),
            build_installer.firmware_version("1.0-35711222", "actual"),
        )
        self.assertLess(
            build_installer.firmware_version("1.0", "minimum"),
            build_installer.firmware_version("1.0-35711222", "actual"),
        )
        self.assertLess(
            build_installer.firmware_version("1.0-35711222", "previous"),
            build_installer.firmware_version("1.1-88b77c01", "actual"),
        )
        self.assertLess(
            build_installer.firmware_version("1.1", "minimum"),
            build_installer.firmware_version("1.1-88b77c01", "actual"),
        )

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
                    "index.html",
                    ".nojekyll",
                },
            )
            package = (output / "DEMO.PKG").read_bytes()
            records = installer_package.validate_package(package)
            self.assertEqual(len(records), 4)
            self.assertTrue((output / "boot.zx").read_bytes())
            self.assertGreater((output / "DEMO.INS").stat().st_size, 1700)
            self.assertIn(b"DEMO 1.2.3\0", (output / "DEMO.INS").read_bytes())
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
            with self.assertRaisesRegex(build_installer.BuildError, "ink.*paper.*ZX"):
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

    def test_assembles_largest_staging_installer_below_work_area(self) -> None:
        package = bytes(installer_package.MAX_PACKAGE_SIZE)
        image = build_installer.assemble_installer(
            build_installer._config_text(package, "bottom"),
            build_installer._paths_text("LONGNAME.PKG"),
        )
        self.assertGreater(len(image), 2700)
        self.assertLessEqual(
            installer_package.INSTALLER_ADDR + len(image), installer_package.WORK_BASE
        )

    def test_rejects_package_beyond_sram_staging(self) -> None:
        with self.assertRaisesRegex(build_installer.BuildError, "SPXI package"):
            build_installer._config_text(
                bytes(installer_package.MAX_PACKAGE_SIZE + 1), "bottom"
            )

    def test_config_binds_fetch_progress(self) -> None:
        config = build_installer._config_text(b"package", "bottom")
        self.assertIn(
            "defc PROGRESS_FETCHED_TARGET = "
            f"{build_installer.fetched_progress_target()}",
            config,
        )

    def test_force_install_is_an_explicit_development_build_option(self) -> None:
        normal = build_installer._config_text(b"package", "bottom")
        forced = build_installer._config_text(b"package", "bottom", force_install=True)

        self.assertIn("defc INSTALL_FORCE_INSTALL = 0", normal)
        self.assertIn("defc INSTALL_FORCE_INSTALL = 1", forced)

    def test_controller_fetch_is_off_by_default(self) -> None:
        normal = build_installer._config_text(b"package", "bottom")
        proof = build_installer._config_text(b"package", "bottom", controller_fetch=True)

        self.assertIn("defc INSTALL_CONTROLLER_FETCH = 0", normal)
        self.assertIn("defc INSTALL_CONTROLLER_FETCH = 1", proof)

    def test_exact_identity_sets_one_build_time_panel_width(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = self.fixture(root)
            (root / "VERSION").write_text(
                "1.2.3-development.42\n", encoding="ascii"
            )

            inputs = build_installer.validate_inputs(manifest)
            self.assertEqual(inputs.identity, "DEMO 1.2.3-DEVELOPMENT.42")
            self.assertGreater(
                inputs.panel_width, spectrum_screen.INSTALLER_PANEL_WIDTH
            )
            config = build_installer._config_text(
                b"package", "bottom", panel_width=inputs.panel_width
            )
            paths = build_installer._paths_text("DEMO.PKG", identity=inputs.identity)
            self.assertIn(f"defc PROGRESS_WIDTH = {inputs.panel_width}", config)
            self.assertIn(
                f"defc PROGRESS_X = {spectrum_screen.installer_panel_x(inputs.panel_width)}",
                config,
            )
            self.assertIn(
                'install_identity: defm "DEMO 1.2.3-DEVELOPMENT.42", 0', paths
            )

            (root / "VERSION").write_text(
                "1.2.3-" + "X" * 52 + "\n", encoding="ascii"
            )
            with self.assertRaisesRegex(build_installer.BuildError, "identity.*at most"):
                build_installer.validate_inputs(manifest)

    def test_remote_boot_stops_on_failure_then_loads_local_launcher(self) -> None:
        lines = self.basic_lines(
            build_installer.build_remote_boot(
                "DEMO", "DEMO.INS", "DEMO.SCR"
            )
        )
        statements = [body for _, body in lines]
        success = (
            bytes((build_installer.TOKEN_IF,))
            + b" "
            + bytes((build_installer.TOKEN_USR,))
            + b" "
            + build_installer._zx_integer(build_installer.INSTALLER_ADDR)
            + b" "
            + bytes((build_installer.TOKEN_THEN,))
            + b" "
            + bytes((build_installer.TOKEN_STOP,))
        )
        launch = (
            bytes((build_installer.TOKEN_CLEAR,)),
            b"%fs " + build_installer._zx_integer(0),
            b'%load "DEMO.ZX"',
        )

        success_index = statements.index(success)
        self.assertEqual(tuple(statements[success_index + 1 :]), launch)
        self.assertEqual(
            sum(build_installer.TOKEN_CLEAR in statement for statement in statements),
            2,
        )

    def test_local_launcher_starts_black_then_selects_slot_and_launches_tape(
        self,
    ) -> None:
        lines = self.basic_lines(
            build_installer.build_local_launcher("DEMO", "DEMO.tap")
        )
        statements = [body for _, body in lines]
        expected = (
            bytes((build_installer.TOKEN_BORDER,))
            + b" "
            + build_installer._zx_integer(0),
            bytes((build_installer.TOKEN_PAPER,))
            + b" "
            + build_installer._zx_integer(0),
            bytes((build_installer.TOKEN_CLS,)),
            b"%fs " + build_installer._zx_integer(0),
            b'%tapein "DEMO.tap"',
            bytes((build_installer.TOKEN_LOAD,)) + b' ""',
        )
        self.assertEqual(tuple(statements), expected)

    def test_direct_code_launch_installs_raw_code_and_avoids_tape_rom(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = self.fixture(root)
            code = bytes(range(256)) * 4
            (root / "DEMO.tap").write_bytes(self.tap_code(code))
            data = json.loads(manifest.read_text())
            data["launch"]["mode"] = "direct-code"
            manifest.write_text(json.dumps(data), encoding="utf-8")

            inputs = build_installer.validate_inputs(manifest)

            self.assertEqual(inputs.launch_name, "DEMO.BIN")
            self.assertEqual(inputs.launch_address, 0x7000)
            installed = {entry.name: entry.data for entry in inputs.entries}
            self.assertNotIn("DEMO.tap", installed)
            self.assertEqual(installed["DEMO.BIN"], code)
            statements = [body for _, body in self.basic_lines(installed["DEMO.ZX"])]
            self.assertNotIn(b'%tapein "DEMO.tap"', statements)
            self.assertEqual(
                statements[3],
                bytes((build_installer.TOKEN_CLEAR,))
                + b" "
                + build_installer._zx_integer(0x6FFF),
            )
            self.assertNotIn(b"%fs " + build_installer._zx_integer(0), statements)
            self.assertIn(
                b'%aload "DEMO.BIN" '
                + bytes((build_installer.TOKEN_CODE,))
                + b" "
                + build_installer._zx_integer(0x7000),
                statements,
            )
            self.assertEqual(
                statements[-1],
                bytes((build_installer.TOKEN_RANDOMIZE,))
                + b" "
                + bytes((build_installer.TOKEN_USR,))
                + b" "
                + build_installer._zx_integer(0x7000),
            )

    def test_direct_code_rejects_rom_display_and_basic_launcher_memory(self) -> None:
        for address in (0x0001, 0x3FFF, 0x4000, 0x5FFF):
            with self.subTest(address=address):
                with self.assertRaisesRegex(build_installer.BuildError, "overlaps"):
                    build_installer.extract_tap_code(self.tap_code(b"X", address))
        self.assertEqual(
            (0x6000, b"X"),
            build_installer.extract_tap_code(self.tap_code(b"X", 0x6000)),
        )
        self.assertEqual(
            (0xFFFF, b"X"),
            build_installer.extract_tap_code(self.tap_code(b"X", 0xFFFF)),
        )
        with self.assertRaisesRegex(build_installer.BuildError, "overlaps"):
            build_installer.extract_tap_code(self.tap_code(b"XY", 0xFFFF))

    def test_compact_tape_launch_reuses_stem_in_all_headers(self) -> None:
        tap = self.tap_code(bytes(range(32)))

        compact = build_installer.compact_tap_headers(tap, "DEMO")

        self.assertEqual(compact[4:14], b"DEMO".ljust(10))
        self.assertEqual(
            (0x7000, bytes(range(32))), build_installer.extract_tap_code(compact)
        )

    def test_compact_tape_launcher_is_one_unspaced_line(self) -> None:
        launcher = build_installer.build_compact_tape_launcher("APP_CHAT.TAP", "APP01")

        self.assertEqual(b"APP01".ljust(10), launcher[4:14])
        self.assertIn(b'%tapein"APP_CHAT.TAP":\xef""\r', launcher)
        self.assertNotIn(b"%fs", launcher)

    def test_progress_targets_weight_real_installed_bytes(self) -> None:
        def entry(name: str, size: int) -> installer_package.PackedEntry:
            return installer_package.PackedEntry(
                b"DATA", name, bytes(size), (), 0, 0, 0, 0
            )

        targets = build_installer.entry_progress_targets(
            (entry("LARGE", 70), entry("MEDIUM", 20), entry("SMALL", 10))
        )

        self.assertEqual(targets, (41, 47, 50))
        self.assertEqual(targets[-1], build_installer.PROGRESS_INSTALLED_TARGET)
        self.assertEqual(
            build_installer.entry_progress_targets(
                (entry("LARGE", 70), entry("MEDIUM", 20), entry("SMALL", 10)),
                panel_width=10,
            ),
            (54, 62, 66),
        )


if __name__ == "__main__":
    unittest.main()
