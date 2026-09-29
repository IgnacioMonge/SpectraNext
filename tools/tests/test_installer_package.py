from __future__ import annotations

import unittest

from tools import installer_package as package


# Classic ZX0 streams produced by z88dk-zx0 for the repeated fixture bytes.
def compressor(data: bytes, label: str) -> tuple[bytes, int]:
    # Literal-only ZX0 fixtures are awkward to author; exercise the installed
    # canonical compressor in the integration test while unit tests use a
    # tiny valid stream cache filled lazily by the real wrapper.
    return package._compress_zx0("z88dk-zx0", data, label)


def literal_compressor(data: bytes, label: str) -> tuple[bytes, int]:
    """A valid, deliberately incompressible classic ZX0 stream: one literal run."""

    out = bytearray()
    state = {"mask": 0, "index": 0}

    def bit(value: int) -> None:
        if not state["mask"]:
            out.append(0)
            state["index"] = len(out) - 1
            state["mask"] = 0x80
        if value:
            out[state["index"]] |= state["mask"]
        state["mask"] >>= 1

    def elias(value: int) -> None:
        for char in bin(value)[3:]:
            bit(0)
            bit(int(char))
        bit(1)

    elias(len(data))
    out.extend(data)
    bit(1)
    elias(256)
    return bytes(out), 2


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
        self.assertEqual(image[:6], b"SPXI\x02\x03")
        self.assertEqual(
            int.from_bytes(image[6:8], "little"),
            package.HEADER_SIZE + 3 * package.ENTRY_SIZE,
        )
        self.assertEqual(image[8:12], b"\x01\x02\x03\0")
        self.assertEqual(
            [entry.name for entry in entries], ["DEMO.ZX", "DEMO.DAT", "DEMO.VER"]
        )
        records = package.validate_package(image)
        self.assertEqual(len(records), 3)
        self.assertEqual(records[0]["offset"], package.HEADER_SIZE + 3 * package.ENTRY_SIZE)
        self.assertEqual(
            records[-1]["offset"] + records[-1]["stored_size"], len(image)
        )
        record = image[package.HEADER_SIZE + package.ENTRY_SIZE :][: package.ENTRY_SIZE]
        self.assertEqual(int.from_bytes(record[4:7], "little"), 64)
        self.assertEqual(record[7], 1)
        self.assertEqual(
            int.from_bytes(record[8:10], "little"), package.crc16_ccitt(bytes(range(64)))
        )
        self.assertEqual(record[10:14], bytes(4))

    def test_rejects_unsafe_or_ambiguous_entries(self) -> None:
        cases = [
            [package.InputEntry("LOAD", "boot.zx", b"x", package.FLAG_LAUNCHER)],
            [package.InputEntry("LOAD", "SPXI.TMP", b"x", package.FLAG_LAUNCHER)],
            [package.InputEntry("LOAD", "spxi.tmp", b"x", package.FLAG_LAUNCHER)],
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
        corrupt[package.HEADER_SIZE + 8] ^= 1  # CRC of the first entry
        with self.assertRaises(package.PackageError):
            package.validate_package(bytes(corrupt))
        reserved = bytearray(image)
        reserved[package.HEADER_SIZE + 12] = 1
        with self.assertRaisesRegex(package.PackageError, "entry bounds"):
            package.validate_package(bytes(reserved))
        more_blocks = bytearray(image)
        more_blocks[package.HEADER_SIZE + 7] = 2
        with self.assertRaisesRegex(package.PackageError, "payload layout|integrity"):
            package.validate_package(bytes(more_blocks))
        first_block = package.HEADER_SIZE + 3 * package.ENTRY_SIZE
        oversized = bytearray(image)
        oversized[first_block + 4 : first_block + 6] = (
            package.BLOCK_CAPACITY
        ).to_bytes(2, "little")
        with self.assertRaisesRegex(package.PackageError, "payload layout"):
            package.validate_package(bytes(oversized))
        with self.assertRaisesRegex(package.PackageError, "trailing"):
            package.validate_package(image + b"\0")

    def test_splits_large_entries_into_in_place_blocks(self) -> None:
        big = bytes((index * 37 + (index >> 8)) & 0xFF for index in range(70_000))
        entries = self.entries()
        entries[1] = package.InputEntry("DATA", "DEMO.OVL", big)
        image, packed = package.build_package(entries, (1, 2, 3), compressor=compressor)
        blocks = packed[1].blocks
        self.assertEqual([block.raw_size for block in blocks], [0x8000, 0x8000, 4464])
        for block in blocks:
            self.assertLessEqual(block.raw_size + block.delta, package.BLOCK_CAPACITY)
        decoded = package.decode_package(image)
        self.assertEqual(decoded[1].data, big)
        self.assertEqual(decoded[1].block_count, 3)
        record = image[package.HEADER_SIZE + package.ENTRY_SIZE :][: package.ENTRY_SIZE]
        self.assertEqual(int.from_bytes(record[4:7], "little"), 70_000)

        small, packed_small = package.build_package(
            self.entries(), (1, 2, 3), compressor=compressor, block_raw_max=16
        )
        self.assertEqual(len(packed_small[1].blocks), 4)
        self.assertEqual(package.decode_package(small)[1].data, bytes(range(64)))

    def test_in_place_expansion_rejects_overrun(self) -> None:
        stream, _ = compressor(bytes(64), "zeros")
        self.assertEqual(package.expand_in_place(stream, 64), bytes(64))
        with self.assertRaisesRegex(package.PackageError, "size mismatch"):
            package.expand_in_place(stream, 63)

    def test_version_parser(self) -> None:
        self.assertEqual(package.parse_version("1.2"), (1, 2, 0))
        self.assertEqual(package.parse_version("1.2.3-beta.1"), (1, 2, 3))
        with self.assertRaises(package.PackageError):
            package.parse_version("1.256.0")

    def test_staging_uses_only_reserved_sram_pages(self) -> None:
        self.assertEqual(package.MAX_PACKAGE_SIZE, 23 * 0x1000)
        self.assertEqual(package.sram_pages(1), 1)
        self.assertEqual(package.sram_pages(0x1000), 1)
        self.assertEqual(package.sram_pages(0x1001), 2)
        self.assertEqual(package.sram_pages(package.MAX_PACKAGE_SIZE), 23)
        self.assertEqual(package.OUT_BASE, 0x7400)
        self.assertEqual(package.BLOCK_CAPACITY, 0x8C00)
        self.assertLess(package.BLOCK_RAW_MAX, package.BLOCK_CAPACITY)

    def test_rejects_package_beyond_sram_staging(self) -> None:
        entries = self.entries()
        entries[1] = package.InputEntry(
            "DATA", "DEMO.OVL", bytes(range(256)) * 400
        )
        with self.assertRaisesRegex(package.PackageError, "SRAM pages"):
            package.build_package(entries, (1, 2, 3), compressor=literal_compressor)


if __name__ == "__main__":
    unittest.main()
