from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "package_resource.py"
SPEC = importlib.util.spec_from_file_location("package_resource", MODULE_PATH)
assert SPEC and SPEC.loader
package_resource = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(package_resource)


class ResourcePackageTests(unittest.TestCase):
    def test_stages_payload_manifest_and_http_index(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "entry.zx").write_bytes(b"ZX")
            (root / "game.tap").write_bytes(b"TAPE")
            manifest = root / "resource.json"
            manifest.write_text(
                json.dumps(
                    {
                        "resource": "Example",
                        "version": "1.2.3",
                        "minimum_firmware": "0.9-6fc153a3",
                        "files": [
                            {"source": "entry.zx", "name": "boot.zx"},
                            {"source": "game.tap", "name": "GAME.tap"},
                        ],
                    }
                ),
                encoding="utf-8",
            )

            output = root / "public"
            package_resource.stage(manifest, output)

            self.assertEqual((output / "boot.zx").read_bytes(), b"ZX")
            public = json.loads((output / "package.json").read_text())
            self.assertEqual(public["version"], "1.2.3")
            self.assertEqual(public["files"][1]["size"], 4)
            index = (output / "index.txt").read_text(encoding="ascii")
            self.assertIn("type=file name=boot.zx size=2\n", index)
            self.assertIn("type=file name=package.json size=", index)
            self.assertNotIn("index.html", index)
            self.assertTrue((output / ".nojekyll").is_file())
            self.assertIn(
                "Example", (output / "index.html").read_text(encoding="utf-8")
            )
            self.assertNotIn("index.html", [item["name"] for item in public["files"]])

    def test_rejects_missing_boot_and_dirty_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "data.bin").write_bytes(b"x")
            manifest = root / "resource.json"
            manifest.write_text(
                json.dumps(
                    {
                        "resource": "Bad",
                        "version": "1",
                        "minimum_firmware": "0.8",
                        "files": [{"source": "data.bin", "name": "data.bin"}],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "boot.zx"):
                package_resource.stage(manifest, root / "public")

            output = root / "dirty"
            output.mkdir()
            (output / "old").write_text("old")
            manifest.write_text(
                json.dumps(
                    {
                        "resource": "Valid",
                        "version": "1",
                        "minimum_firmware": "0.8",
                        "files": [{"source": "data.bin", "name": "boot.zx"}],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "not empty"):
                package_resource.stage(manifest, output)

    def test_reads_version_from_canonical_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "VERSION").write_text("2.4\n", encoding="ascii")
            (root / "entry.zx").write_bytes(b"ZX")
            manifest = root / "resource.json"
            manifest.write_text(
                json.dumps(
                    {
                        "resource": "Example",
                        "version": {"source": "VERSION"},
                        "minimum_firmware": "0.9-6fc153a3",
                        "files": [{"source": "entry.zx", "name": "boot.zx"}],
                    }
                ),
                encoding="utf-8",
            )

            output = root / "public"
            package_resource.stage(manifest, output)

            public = json.loads((output / "package.json").read_text())
            self.assertEqual(public["version"], "2.4")

    def test_rejects_unindexable_names(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "entry.zx").write_bytes(b"ZX")
            manifest = root / "resource.json"
            manifest.write_text(
                json.dumps(
                    {
                        "resource": "Bad",
                        "version": "1",
                        "minimum_firmware": "0.8",
                        "files": [{"source": "entry.zx", "name": "boot file.zx"}],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "unsafe"):
                package_resource.stage(manifest, root / "public")

    def test_rejects_parent_names_and_case_variant_boot(self) -> None:
        self.assertFalse(package_resource.valid_remote_name(".."))
        self.assertFalse(package_resource.valid_remote_name("."))
        self.assertFalse(package_resource.valid_remote_name(".nojekyll"))
        self.assertTrue(package_resource.valid_remote_name("APP.tap"))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "entry.zx").write_bytes(b"ZX")
            manifest = root / "resource.json"
            manifest.write_text(
                json.dumps(
                    {
                        "resource": "Bad",
                        "version": "1",
                        "minimum_firmware": "0.8",
                        "files": [{"source": "entry.zx", "name": "BOOT.ZX"}],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "must contain remote boot.zx"):
                package_resource.stage(manifest, root / "public")
            self.assertFalse((root / "public").exists())


if __name__ == "__main__":
    unittest.main()
