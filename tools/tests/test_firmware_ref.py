from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import struct
import tempfile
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


RET = b"\xaf\xc9"  # xor a / ret


def copy(size: int) -> bytes:  # ld bc,size / ld hl,$2800 / ldir / ret
    return b"\x01" + struct.pack("<H", size) + b"\x21\x00\x28\xed\xb0\xc9"


def page48(handlers: dict[int, bytes], version: bytes = b"1.0-test") -> bytes:
    """Chain at $2000, handler bodies, op $0F last (ld hl,version / ret), version."""
    ops = {**handlers, 0x0F: b"\x21\0\0\xc9\0"}
    addr = 0x2000 + 5 * len(ops) + 4
    head, bodies = b"", b""
    for op, body in ops.items():
        head += bytes((0xFE, op, 0xCA)) + struct.pack("<H", addr + len(bodies))
        bodies += body
    at = addr + len(bodies)
    return (
        head
        + b"\x3e\x01\x37\xc9"
        + bodies[:-4]
        + struct.pack("<H", at)
        + (b"\xc9\0" + version + bytes(32))
    )


CAP_LISTING = """\
  10000000  0048         ldr      r0, [pc, #0]  ; "snx: dequeue cmd=%u (%s)\\n"
  10000002  152c         cmp      r4, #0x15
  10000004  00f23a81     bhi.w    #0x10000100
  10000008  dfe814f0     tbh      [pc, r4, lsl #1]
"""


def write_build(root: Path, page: bytes) -> Path:
    (root / "rp2350").mkdir(parents=True, exist_ok=True)
    (root / "z80").mkdir(exist_ok=True)
    (root / "manifest.json").write_text(json.dumps({"header": {"version": "test"}}))
    (root / "rp2350" / "spectranext.bin").write_bytes(bytes(16) + page)
    (root / "rp2350" / "spectranext_text.s").write_text(CAP_LISTING)
    (root / "z80" / "flash.bin").write_bytes(bytes(0x20000))
    return root


class FirmwareRefTests(unittest.TestCase):
    def test_xfs_mount_selection_follows_each_vector(self) -> None:
        # Mixed handlers exercise both known shapes and an unknown handler.
        page = bytearray(4096)
        page[:2] = bytes.fromhex("aa 3d")
        for vector, target, prologue in (
            (0x1C, 0x180, "e5 d5 c5 cd 30 20 11 08 10"),
            (0x1F, 0x200, "e5 d5 c5 f5 cd 30 20 f1 32 06 10 11 08 10"),
            (0x22, 0x240, "c9"),
            (0x4C, 0x300, "e5 d5 c5 f5 cd 30 20 f1 32 06 10 01 08 10"),
        ):
            struct.pack_into("<BH", page, vector, 0xC3, 0x2000 + target)
            code = bytes.fromhex(prologue)
            page[target : target + len(code)] = code
        self.assertEqual(
            firmware_ref.xfs_path_mount_facts(bytes(4096) + page),
            {
                "xfs.unlink.stores_mount": False,
                "xfs.mkdir.stores_mount": True,
                "xfs.rmdir.stores_mount": None,
                "xfs.rename.stores_mount": True,
            },
        )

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


class FirmwareCheckTests(unittest.TestCase):
    HANDLERS = {0: RET, 1: RET, 2: copy(0x47), 3: copy(0x40), 4: RET, 5: RET}

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.baseline = self.root / "facts.json"
        build = write_build(self.root / "build", page48(self.HANDLERS))
        self.assertEqual(self.check(build, accept=True), 0)

    def check(self, build: Path, accept: bool = False) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return firmware_ref.check(build, self.baseline, accept)

    def test_identical_facts_pass_and_version_string_is_ignored(self) -> None:
        facts = json.loads(self.baseline.read_text())["facts"]
        self.assertEqual(facts["controller.op02.copy_sizes"], [0x47])
        self.assertEqual(facts["rp2350.dispatch_cap"], 0x15)
        self.assertIsNone(facts["jump.SPECTRANEXT"])  # blank flash: not extracted
        new = write_build(self.root / "new", page48(self.HANDLERS, b"2.0-other"))
        self.assertEqual(self.check(new), 0)

    def test_changed_copy_size_fails(self) -> None:
        new = write_build(self.root / "new", page48({**self.HANDLERS, 2: copy(0x48)}))
        self.assertEqual(self.check(new), 1)
        old = json.loads(self.baseline.read_text())["facts"]
        self.assertIn(
            "changed: controller.op02.copy_sizes [71] -> [72]",
            firmware_ref.compare_facts(old, firmware_ref.firmware_facts(new)),
        )

    def test_removed_op_fails(self) -> None:
        handlers = {op: body for op, body in self.HANDLERS.items() if op != 5}
        new = write_build(self.root / "new", page48(handlers))
        self.assertEqual(self.check(new), 1)

    def test_missing_chain_or_baseline_fails(self) -> None:
        new = write_build(self.root / "new", bytes(64))
        with self.assertRaisesRegex(SystemExit, "dispatch chain not found"):
            self.check(new)
        self.baseline.unlink()
        self.assertEqual(self.check(self.root / "build"), 1)


if __name__ == "__main__":
    unittest.main()
