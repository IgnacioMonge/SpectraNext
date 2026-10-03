import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build_installer  # noqa: E402
import direct_resource  # noqa: E402
import package_resource  # noqa: E402

CODE_ORG = 24000
CODE = bytes(range(256)) * 3


def tap_block(payload: bytes) -> bytes:
    checksum = 0
    for byte in payload:
        checksum ^= byte
    block = payload + bytes((checksum,))
    return len(block).to_bytes(2, "little") + block


def program_tap(loader: bytes, name: bytes = b"app", org: int = CODE_ORG) -> bytes:
    """A z88dk -create-app style TAP: BASIC loader line 10, then one CODE."""
    program = (10).to_bytes(2, "big") + len(loader).to_bytes(2, "little") + loader
    basic_header = (
        b"\x00\x00" + name.ljust(10) + len(program).to_bytes(2, "little")
        + (10).to_bytes(2, "little") + len(program).to_bytes(2, "little")
    )
    code_header = (
        b"\x00\x03" + name.ljust(10) + len(CODE).to_bytes(2, "little")
        + org.to_bytes(2, "little") + (32768).to_bytes(2, "little")
    )
    return b"".join(
        (
            tap_block(basic_header),
            tap_block(b"\xff" + program),
            tap_block(code_header),
            tap_block(b"\xff" + CODE),
        )
    )


VAL_LOADER = b'\xfd\xb0"23999":\xef""\xaf:\xf9\xc0\xb0"24000"\r'
BINARY_LOADER = (
    b"\xfd" + build_installer._zx_integer(23999) + b':\xef""\xaf:\xf9\xc0'
    + build_installer._zx_integer(24000) + b"\r"
)


class DirectResourceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="spxn-direct-")
        self.root = Path(self.temp.name).resolve()
        (self.root / "packaging/spectranext").mkdir(parents=True)
        (self.root / "release").mkdir()
        self.screen = bytes((i * 7) & 0xFF for i in range(6912))
        (self.root / "packaging/spectranext/loading.scr").write_bytes(self.screen)
        (self.root / "release/APP.tap").write_bytes(program_tap(VAL_LOADER))
        (self.root / "release/APP.OVL").write_bytes(b"OVERLAY" * 10)
        (self.root / "release/APP.DAT").write_bytes(b"DATA" * 5)
        self.manifest = self.root / "packaging/spectranext/installer.json"
        self.write_manifest()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_manifest(self, mode: str = "tape-compact") -> None:
        launch = {"tap": "APP.tap"}
        if mode != "tape":
            launch["mode"] = mode
        self.manifest.write_text(
            json.dumps(
                {
                    "resource": "Sample application",
                    "stem": "APP",
                    "version": "1.2.3",
                    "minimum_firmware": "0.9-6fc153a3",
                    "screen": {"source": "loading.scr", "placement": "bottom"},
                    "launch": launch,
                    "files": [
                        {"source": "../../release/APP.tap", "name": "APP.tap", "role": "TAPE"},
                        {"source": "../../release/APP.OVL", "name": "APP.OVL", "role": "OVLY"},
                        {"source": "../../release/APP.DAT", "name": "APP.DAT", "role": "DATA"},
                    ],
                }
            ),
            encoding="utf-8",
        )

    def test_parses_both_loader_number_forms(self) -> None:
        for loader in (VAL_LOADER, BINARY_LOADER, b" \xfd \xb0 \"23999\" : \xef \"\" \xaf : \xf9 \xc0 \xb0 \"24000\"\r"):
            program = (10).to_bytes(2, "big") + len(loader).to_bytes(2, "little") + loader
            self.assertEqual(direct_resource.parse_loader(program), (10, 23999, 24000))

    def test_rejects_non_canonical_loader(self) -> None:
        custom = b'\xfd\xb0"23999":\xef""\xaf:\xef""\xaa:\xf9\xc0\xb0"24000"\r'
        with self.assertRaisesRegex(direct_resource.BuildError, "canonical"):
            direct_resource.add_loading_screen(program_tap(custom), self.screen, "APP")
        with self.assertRaisesRegex(direct_resource.BuildError, "6912"):
            direct_resource.add_loading_screen(program_tap(VAL_LOADER), b"x", "APP")
        with self.assertRaisesRegex(direct_resource.BuildError, "do not match CODE"):
            direct_resource.add_loading_screen(
                program_tap(b'\xfd\xb0"23999":\xef""\xaf:\xf9\xc0\xb0"30000"\r'),
                self.screen, "APP",
            )

    def test_direct_tap_keeps_code_and_appends_screen(self) -> None:
        tap = program_tap(VAL_LOADER)
        direct = direct_resource.add_loading_screen(tap, self.screen, "APP")
        plain = direct_resource.split_blocks(tap)
        blocks = direct_resource.split_blocks(direct)
        self.assertEqual(len(blocks), 6)
        self.assertEqual(blocks[2:4], plain[2:4])
        self.assertEqual(blocks[0][:2], b"\x00\x00")
        self.assertEqual(blocks[0][2:12], b"app       ")
        self.assertEqual(int.from_bytes(blocks[0][14:16], "little"), 10)
        program = blocks[1][1:-1]
        self.assertEqual(int.from_bytes(program[:2], "big"), 10)
        self.assertEqual(int.from_bytes(program[2:4], "little"), len(program) - 4)
        zx = build_installer._zx_integer
        self.assertEqual(
            program[4:],
            b" \xfd " + zx(23999) + b":\xe7 " + zx(0) + b':\xef ""\xaf:\xef ""\xaa:\xf2 '
            + zx(100) + b":\xf9 \xc0 " + zx(24000) + b"\r",
        )
        self.assertEqual(blocks[4][:2], b"\x00\x03")
        self.assertEqual(blocks[4][2:12], b"APP       ")
        self.assertEqual(blocks[4][12:18], bytes.fromhex("001b00400080"))
        self.assertEqual(blocks[5][0], 0xFF)
        self.assertEqual(blocks[5][1:-1], self.screen)

    def test_builds_and_verifies_direct_resource(self) -> None:
        output = self.root / "build/spectranext-direct"
        written = direct_resource.build(self.manifest, output)
        names = sorted(path.name for path in written)
        self.assertEqual(
            names,
            sorted([".nojekyll", "APP.DAT", "APP.OVL", "APP.tap", "boot.zx",
                    "index.html", "index.txt", "package.json"]),
        )
        self.assertEqual((output / "APP.OVL").read_bytes(), b"OVERLAY" * 10)
        self.assertEqual((output / "APP.DAT").read_bytes(), b"DATA" * 5)
        self.assertEqual(
            (output / "boot.zx").read_bytes(),
            build_installer.build_compact_tape_launcher("APP.tap", "APP"),
        )
        # tape-compact: the installer's compacted headers, then the screen.
        compact = build_installer.compact_tap_headers(program_tap(VAL_LOADER), "APP")
        self.assertEqual(
            (output / "APP.tap").read_bytes(),
            direct_resource.add_loading_screen(compact, self.screen, "APP"),
        )
        package = json.loads((output / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(package["version"], "1.2.3")
        for item in package["files"]:
            data = (output / item["name"]).read_bytes()
            self.assertEqual(item["size"], len(data))
            self.assertEqual(item["sha256"].lower(), hashlib.sha256(data).hexdigest())
        index = (output / "index.txt").read_text(encoding="ascii")
        self.assertTrue(index.startswith("type=file name=boot.zx size="))
        self.assertNotIn(".nojekyll", index)
        self.assertNotIn("APP.ZX", index)
        self.assertNotIn("APP.VER", index)
        direct_resource.verify(self.manifest, output)

        (output / "APP.DAT").write_bytes(b"stale")
        with self.assertRaisesRegex(direct_resource.BuildError, "stale"):
            direct_resource.verify(self.manifest, output)

    def test_plain_tape_mode_keeps_original_headers(self) -> None:
        self.write_manifest(mode="tape")
        output = self.root / "build/direct-plain"
        direct_resource.build(self.manifest, output)
        blocks = direct_resource.split_blocks((output / "APP.tap").read_bytes())
        self.assertEqual(blocks[2][2:12], b"app       ")

    def test_rejects_direct_code_launch(self) -> None:
        loader = b'\xfd\xb0"32767":\xef""\xaf:\xf9\xc0\xb0"32768"\r'
        (self.root / "release/APP.tap").write_bytes(program_tap(loader, org=32768))
        self.write_manifest(mode="direct-code")
        with self.assertRaisesRegex(direct_resource.BuildError, "direct-code"):
            direct_resource.build(self.manifest, self.root / "build/direct-code")

    def test_main_reports_success_and_errors(self) -> None:
        output = self.root / "build/cli"
        self.assertEqual(direct_resource.main([str(self.manifest), str(output)]), 0)
        self.assertTrue(package_resource.valid_remote_name("boot.zx"))
        self.assertEqual(direct_resource.main([str(self.manifest), str(output)]), 1)


if __name__ == "__main__":
    unittest.main()
