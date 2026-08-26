from __future__ import annotations

import unittest

from tools import installer_package as package


# Classic ZX0 streams produced by z88dk-zx0 for the repeated fixture bytes.
def compressor(data: bytes, label: str) -> tuple[bytes, int]:
    # Literal-only ZX0 fixtures are awkward to author; exercise the installed
    # canonical compressor in the integration test while unit tests use a
    # tiny valid stream cache filled lazily by the real wrapper.
    return package._compress_zx0("z88dk-zx0", data, label)


class InstallerPackageTests(unittest.TestCase):
    def entries(self) -> list[package.InputEntry]:
        return [
            package.InputEntry(
                "LOAD", "DEMO.ZX", b"launcher" * 4, package.FLAG_LAUNCHER
            ),
            package.InputEntry("DATA", "DEMO.DAT", bytes(range(64))),
            package.InputEntry(
                "VERS", "DEMO.VER", b"SPXV\x01\x02\x03", package.FLAG_VERSION
            ),
        ]

    def test_builds_and_validates_table_driven_package(self) -> None:
        image, entries = package.build_package(
            self.entries(), (1, 2, 3), compressor=compressor
        )
        self.assertEqual(image[:6], b"SPXI\x01\x03")
        self.assertEqual(
            int.from_bytes(image[6:8], "little"),
            package.HEADER_SIZE + 3 * package.ENTRY_SIZE,
        )
        self.assertEqual(image[8:12], b"\x01\x02\x03\0")
        self.assertEqual(
            [entry.name for entry in entries], ["DEMO.ZX", "DEMO.DAT", "DEMO.VER"]
        )
        self.assertEqual(len(package.validate_package(image)), 3)

    def test_rejects_unsafe_or_ambiguous_entries(self) -> None:
        cases = [
            [package.InputEntry("LOAD", "boot.zx", b"x", package.FLAG_LAUNCHER)],
            [package.InputEntry("LOAD", "/CFG/X", b"x", package.FLAG_LAUNCHER)],
            [package.InputEntry("LOAD", "BAD:NAME", b"x", package.FLAG_LAUNCHER)],
            [package.InputEntry("LOAD", 'BAD"NAME', b"x", package.FLAG_LAUNCHER)],
            [package.InputEntry("BAD", "X", b"x", package.FLAG_LAUNCHER)],
        ]
        for entries in cases:
            with self.subTest(entries=entries), self.assertRaises(package.PackageError):
                package.build_package(entries, (1, 0, 0), compressor=compressor)

    def test_requires_one_launcher_and_version_marker(self) -> None:
        with self.assertRaisesRegex(package.PackageError, "version marker"):
            package.build_package(
                [
                    package.InputEntry("LOAD", "DEMO.ZX", b"x", package.FLAG_LAUNCHER),
                ],
                (1, 0, 0),
                compressor=compressor,
            )
        with self.assertRaisesRegex(package.PackageError, "local launcher"):
            package.build_package(
                [
                    package.InputEntry(
                        "VERS",
                        "DEMO.VER",
                        b"SPXV\x01\0\0",
                        package.FLAG_VERSION,
                    ),
                ],
                (1, 0, 0),
                compressor=compressor,
            )

    def test_version_marker_must_match_header(self) -> None:
        entries = self.entries()
        entries[-1] = package.InputEntry(
            "VERS", "DEMO.VER", b"SPXV\x09\x09\x09", package.FLAG_VERSION
        )
        with self.assertRaisesRegex(package.PackageError, "header version"):
            package.build_package(entries, (1, 2, 3), compressor=compressor)

    def test_version_marker_must_be_the_final_entry(self) -> None:
        entries = self.entries()
        entries[1], entries[2] = entries[2], entries[1]
        with self.assertRaisesRegex(package.PackageError, "final package entry"):
            package.build_package(entries, (1, 2, 3), compressor=compressor)

        image, _ = package.build_package(
            self.entries(), (1, 2, 3), compressor=compressor
        )
        malformed = bytearray(image)
        second = package.HEADER_SIZE + package.ENTRY_SIZE
        third = second + package.ENTRY_SIZE
        malformed[second:third], malformed[third : third + package.ENTRY_SIZE] = (
            malformed[third : third + package.ENTRY_SIZE],
            malformed[second:third],
        )
        with self.assertRaisesRegex(package.PackageError, "final entry"):
            package.validate_package(bytes(malformed))

    def test_detects_corruption_and_noncanonical_layout(self) -> None:
        image, _ = package.build_package(
            self.entries(), (1, 2, 3), compressor=compressor
        )
        corrupt = bytearray(image)
        corrupt[package.HEADER_SIZE + 10] ^= 1
        with self.assertRaises(package.PackageError):
            package.validate_package(bytes(corrupt))
        bad_offset = bytearray(image)
        bad_offset[package.HEADER_SIZE + 8] += 1
        with self.assertRaisesRegex(package.PackageError, "payload layout"):
            package.validate_package(bytes(bad_offset))

    def test_version_parser(self) -> None:
        self.assertEqual(package.parse_version("1.2"), (1, 2, 0))
        self.assertEqual(package.parse_version("1.2.3-beta.1"), (1, 2, 3))
        with self.assertRaises(package.PackageError):
            package.parse_version("1.256.0")

    def test_split_staging_capacity_includes_bitmap_spill(self) -> None:
        self.assertEqual(
            package.PRIMARY_PACKAGE_SIZE,
            0x10000 - package.COMPACT_COPY_BUFFER,
        )
        self.assertEqual(
            package.SPLIT_PRIMARY_PACKAGE_SIZE,
            0x10000 - package.COPY_BUFFER,
        )
        self.assertEqual(
            package.SCREEN_SPILL_SIZE,
            package.SCREEN_BITMAP_END - package.SCREEN_STAGING_BASE,
        )
        self.assertEqual(
            package.MAX_PACKAGE_SIZE,
            package.SPLIT_PRIMARY_PACKAGE_SIZE + package.SCREEN_SPILL_SIZE,
        )

    def test_split_staging_accounts_for_packed_screen_backup(self) -> None:
        package.validate_split_staging(package.PRIMARY_PACKAGE_SIZE + 1, 0x100)
        with self.assertRaisesRegex(package.PackageError, "screen staging RAM"):
            package.validate_split_staging(package.MAX_PACKAGE_SIZE, 0x301)

    def test_screen_spill_reports_only_package_bytes_below_copy_buffer(self) -> None:
        self.assertEqual(package.screen_spill_size(package.PRIMARY_PACKAGE_SIZE), 0)
        self.assertEqual(package.screen_spill_size(43287), 5399)


if __name__ == "__main__":
    unittest.main()
