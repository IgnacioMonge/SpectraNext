"""Run the compiled long OPEN on the Z80 dispatcher and XFS module of an OTA.

Paging, RESALLOC and the RP2350 are modeled. The real page 0 code trims and
prefix-parses the path, and the real module fills the controller mailbox.
"""

from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

from test_rom_dispatch import symbols
from test_spxf_space_rom import execute, setpageb

ROOT = Path(__file__).resolve().parents[1]
LONG = 0x8000


def build(work, library):
    subprocess.run(
        [
            shutil.which("zcc"),
            "+zx",
            "-clib=sdcc_iy",
            "--no-crt",
            "-m",
            f"-L{library}",
            "-lspectranext",
            str(ROOT / "tests/open_long_fixture.asm"),
            "-o",
            str(work / "long"),
        ],
        check=True,
    )
    sym = symbols((work / "long.map").read_text(encoding="utf-8"))
    return (work / "long_code_user.bin").read_bytes(), sym


def machine(code, sym, flash):
    image = bytearray(65536)
    image[:0x1000] = flash[:0x1000]
    image[0x2000:0x3000] = flash[0xB000:0xC000]
    image[0x3E00:0x3EF8] = flash[0x3F00:0x3FF8]  # reset's RAM jump table
    image[0x3FB1:0x3FB4] = bytes.fromhex("c3 00 20")  # writable module JP
    image[0x3FFD:0x3FFF] = bytes.fromhex("dd e9")  # IXCALL without paging
    image[setpageb(flash)] = 0xC9
    # The module's own page-A helpers end in OR A / RET and plain RET.
    image[0x20AC:0x20AE] = bytes.fromhex("b7 c9")
    image[0x20BE] = 0xC9
    for address, name in ((0x208E, "submit"), (0x2098, "wait"), (0x3EED, "alloc")):
        image[address : address + 3] = b"\xc3" + sym[name].to_bytes(2, "little")
    image[0x3F97:0x3F9B] = bytes([0x0B] * 4)  # XFS owns every slot
    image[0x3F6F] = 1
    image[0x6000 : 0x6000 + len(code)] = code
    return image


def review(work, code, sym, root):
    image = machine(code, sym, (root / "z80/flash.bin").read_bytes())
    for size in (127, 128, 131, 132, 250, 251, 252, 254, 300, 507):
        for prefix, slot in ((b"", 1), (b"2:", 2)):
            name = (b"https://h.example/" + bytes(97 + i % 26 for i in range(size)))[
                :size
            ]
            path = prefix + name + b"\0"
            data = image.copy()
            data[0x7000 : 0x7000 + len(path)] = path
            after = execute(work, data, sym, "boot", 500000)
            label = (root.name, size, prefix)
            result = struct.unpack_from("<h", after, sym["result"])[0]
            assert result == 5, (*label, result, hex(after[sym["result"] + 2]))
            assert after[0x7000 : 0x7000 + len(path)] == path, label
            wire = after[sym["wire"] : sym["wire"] + 0x301]
            assert wire[0] == 2 and wire[1 + 6] == slot, label
            block = wire[1:]
            flags, mode = struct.unpack_from("<HH", block, 0x88)
            assert flags == (1 | LONG if size > 127 else 1) and mode == 0x1A4, label
            sent = block[8:0x88] + (block[0x8C : 0x8C + 380] if flags & LONG else b"")
            assert sent.split(b"\0", 1)[0] == name, label
    print(f"{root.name} long OPEN, 127 to 507 bytes: PASS")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("usage: test_open_long_ota.py LIBDIR UNPACKED_FIRMWARE [...]")
    with tempfile.TemporaryDirectory() as directory:
        code, sym = build(Path(directory), Path(sys.argv[1]).resolve())
        for arg in sys.argv[2:]:
            review(Path(directory), code, sym, Path(arg))
