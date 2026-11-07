from __future__ import annotations

import hashlib
import importlib.util
import struct
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "firmware_ref.py"
SPEC = importlib.util.spec_from_file_location("spxn_firmware_ref", MODULE_PATH)
assert SPEC and SPEC.loader
firmware_ref = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(firmware_ref)


def container(app: bytes) -> bytearray:
    head = bytearray(0x21000)
    head[0:6] = b"MXNS\x01\x00"
    head[6:0x26] = hashlib.sha256(app).digest()
    head[0x26:0x36] = struct.pack("<4I", len(app), 1, 1793665025, 1793662831)
    head[0x36:0x42] = b"1.4-5217bab9"
    head[0x76:0x80] = b"Test note\n"
    return head + app


def chain(ops: list[int]) -> bytes:
    return (
        b"".join(bytes((0xFE, op, 0xCA, 0x00, 0x21)) for op in ops)
        + b"\x3e\x01\x37\xc9"
    )


class FirmwareRefTests(unittest.TestCase):
    def test_header_checks_rp2350_digest(self) -> None:
        data = container(b"\x00" * 64)
        header = firmware_ref.parse_header(bytes(data))
        self.assertEqual(header["version"], "1.4-5217bab9")
        self.assertEqual(header["note"], "Test note")
        data[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            firmware_ref.parse_header(bytes(data))

    def test_controller_chain_is_taken_from_the_rp2350_image(self) -> None:
        app = b"\x00" * 16 + chain(list(range(8)))
        data = container(app)
        data[0x5000 : 0x5000 + 64] = chain(
            list(range(12))
        )  # a longer Z80 module dispatcher
        start, ops = firmware_ref.controller_ops(bytes(data))
        self.assertEqual(start, 0x21010)
        self.assertEqual([op for op, _ in ops], list(range(8)))

    def test_romfs_table_and_tap_basic(self) -> None:
        def entry(directory: str, name: str, kind: int, off: int, size: int) -> bytes:
            return (
                directory.encode().ljust(0x80, b"\0")
                + name.encode().ljust(0x40, b"\0")
                + struct.pack("<4I", kind, off, size, 0)
            )

        program = struct.pack(">H", 10) + struct.pack("<H", 4) + b'\xf5"A"\x0d'
        tap = (
            struct.pack("<H", 19)
            + b"\0\0"
            + b"Loader    "
            + struct.pack("<3H", len(program), 10, len(program))
            + b"\0"
        )
        tap += struct.pack("<H", len(program) + 2) + b"\xff" + program + b"\0"
        table = entry("/", "sys", 2, 0, 0) + entry("/sys", "a.tap", 1, 0, len(tap))
        data = b"\xff" * 0x300 + table + tap
        rows = firmware_ref.romfs_entries(data)
        self.assertEqual([r["name"] for r in rows], ["sys", "a.tap"])
        offset = rows[1]["container_offset"]
        blocks = firmware_ref.tap_blocks(data[offset : offset + rows[1]["size"]])
        self.assertEqual(blocks[0][0]["name"], "Loader")
        self.assertEqual(firmware_ref.detokenize(blocks[0][1]).strip(), '10 PRINT "A"')

    def test_pointer_tables_need_eight_rows(self) -> None:
        base = 0x10000000
        image = {"base": base, "offset": 0, "size": 0x1000}

        def resolve(addr: int) -> int | None:
            return addr - base if 0 <= addr - base < 0x1000 else None

        def build(rows: int) -> bytes:
            data = bytearray(0x1000)
            data[0x800:0x810] = b"cmd\0help text\0\0\0"
            data[0x900:0x904] = b"t1\0\0"
            for i in range(rows):  # console rows, then self-test rows
                struct.pack_into(
                    "<3I",
                    data,
                    0x100 + 12 * i,
                    base + 0x800,
                    base + 0x804,
                    base + 0x201,
                )
                struct.pack_into(
                    "<5I",
                    data,
                    0x400 + 20 * i,
                    base + 0x900,
                    base + 0x810,
                    16,
                    base + 0x301,
                    0,
                )
            return bytes(data)

        for rows, expected in ((8, 8), (7, 0)):
            data = build(rows)
            commands = firmware_ref.command_tables(data, image, base + 0x400, resolve)
            tests = firmware_ref.self_tests(data, image, base + 0x400, resolve)
            self.assertEqual(len(commands), expected)
            self.assertEqual(len(tests["z80"]), expected)
        self.assertEqual(commands[:1], [])
        data = build(8)
        self.assertEqual(
            firmware_ref.command_tables(data, image, base + 0x400, resolve)[0]["help"],
            "help text",
        )


if __name__ == "__main__":
    unittest.main()
