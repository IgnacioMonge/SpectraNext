"""Execute the capacity guard, optionally with the actual Z80 OTA dispatchers."""

import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

from test_rom_dispatch import symbols

ROOT = Path(__file__).resolve().parents[1]


def execute(work, data, sym, entry, counter=50000):
    src, out = work / "input.bin", work / "output.bin"
    src.write_bytes(data)
    subprocess.run(
        [
            shutil.which("z88dk-ticks"),
            "-mz80",
            "-l",
            "0",
            "-pc",
            hex(sym[entry]),
            "-end",
            hex(sym["done"]),
            "-counter",
            str(counter),
            "-output",
            str(out),
            str(src),
        ],
        capture_output=True,
        check=True,
    )
    result = out.read_bytes()
    assert int.from_bytes(result[65542:65544], "little") == sym["done"]
    return result


def run(work, base, sym, vector, mounted, expected, value):
    data = base.copy()
    data[sym["vector"] : sym["vector"] + 2] = vector.to_bytes(2, "little")
    data[0x3F99] = 0x0B if mounted else 0  # mount table, slot 2
    data[0x1300:0x1304] = value.to_bytes(4, "little")
    data[0x1006] = 0xFF
    result = execute(work, data, sym, "boot")
    flags, error = result[sym["result_af"] : sym["result_af"] + 2]
    command = result[sym["command"]]
    if expected == "unsupported":
        assert flags & 0x41 == 0x40 and command == 0 and result[0x1006] == 0xFF
    elif expected == "unmounted":
        assert flags & 0x41 == 1 and error == 0x23 and command == 0
    else:
        assert flags & 0x41 == 0 and result[0x1006] == 2
        assert command == (0x14 if vector == 0x3EBD else 0x15)
        assert (
            int.from_bytes(result[sym["result_lo"] : sym["result_hi"] + 2], "little")
            == value
        )


def setpageb(flash):
    assert flash[0x3F36] == 0xC3
    return int.from_bytes(flash[0x3F37:0x3F39], "little")


def ota(base, sym, path):
    flash = path.read_bytes()
    image = base.copy()
    image[:4096] = flash[:4096]
    image[0x2000:0x3000] = flash[0xB000:0xC000]
    image[0x3E00:0x3EF8] = flash[0x3F00:0x3FF8]  # reset's RAM jump table
    image[0x3FB1:0x3FB4] = bytes.fromhex("c3 00 20")  # writable module JP
    # The ticks CPU has no cartridge paging/companion. The flash retains its
    # real mount selection, command number, error path and DEHL decoding.
    for address in (setpageb(flash), 0x20AC, 0x20BE):
        image[address] = 0xC9
    image[0x208E:0x2091] = b"\xc3" + sym["record_command"].to_bytes(2, "little")
    image[0x2098:0x209A] = bytes.fromhex("af c9")  # completed mailbox
    return image


def check_provider(work, base, sym, flash_path=None):
    if flash_path:
        flash = flash_path.read_bytes()
        base = base.copy()
        base[:4096] = flash[:4096]
        base[0x3E00:0x3EF8] = flash[0x3F00:0x3FF8]
        target = setpageb(flash)
        base[target : target + 3] = b"\xc3" + sym["provider_set_page"].to_bytes(
            2, "little"
        )
        for field, page in (("provider_tnfs_header", 3), ("provider_xfs_header", 11)):
            at = sym[field]
            base[at : at + 2] = flash[page * 4096 : page * 4096 + 2]
    for slot, path, expected in (
        (0, "name", 0),
        (2, "name", 1),
        (0, "2:name", 1),
        (2, "0:name", 0),
        (2, "1:name", 0),
        (2, "4:name", 1),
        (4, "name", 0),
    ):
        image = base.copy()
        image[0x3F6F] = slot
        image[0x3F07] = 0x44
        image[0x3F97:0x3F9B] = bytes((0x0B, 0, 0x6A, 0))
        image[0x2000:0x2002] = b"XY"
        at = sym["provider_name"]
        image[at : at + len(path) + 1] = path.encode() + b"\0"
        result = execute(work, image, sym, "provider_boot")
        assert result[sym["result_lo"]] == expected
        assert result[0x2000:0x2002] == b"XY" and result[0x3F6F] == slot
        assert result[0x3F07] == 0x44


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stable-flash", type=Path)
    parser.add_argument("--beta-flash", type=Path)
    parser.add_argument("--beta2-flash", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        subprocess.run(
            [
                shutil.which("z88dk-z80asm"),
                "-b",
                "-m",
                f"-O{work}",
                "-ospace",
                str(ROOT / "tests/space_rom_fixture.asm"),
                str(ROOT / "spxf_space_rom.asm"),
                str(ROOT / "lib/spxn_rom/tnfs_path.asm"),
            ],
            check=True,
            capture_output=True,
        )
        sym = symbols((work / "space.map").read_text())
        code = (work / "space_code_user.bin").read_bytes()
        base = bytearray(65536)
        base[: len(code)] = code
        check_provider(work, base, sym)
        for flash_path in (args.stable_flash, args.beta_flash, args.beta2_flash):
            if flash_path:
                check_provider(work, base, sym, flash_path)
        for vector in (0x3EBD, 0x3EC0):
            relocated = base.copy()
            relocated[0x0D8A:0x0DDA] = base[0x0D68:0x0DB8]
            relocated[vector + 1 : vector + 3] = (0x0D8A).to_bytes(2, "little")
            for fixture, target in ((base, 0x0D68), (relocated, 0x0D8A)):
                for address in (
                    *range(vector, vector + 3),
                    *range(target, target + 12),
                ):
                    bad = fixture.copy()
                    bad[address] ^= 1
                    run(work, bad, sym, vector, True, "unsupported", 0)
            images = [base, relocated]
            images.extend(
                ota(base, sym, path)
                for path in (args.beta_flash, args.beta2_flash)
                if path
            )
            for image in images:
                run(work, image, sym, vector, False, "unmounted", 0)
                for value in (0, 0x12345678):
                    run(work, image, sym, vector, True, "ok", value)
            if args.stable_flash:
                run(
                    work,
                    ota(base, sym, args.stable_flash),
                    sym,
                    vector,
                    True,
                    "unsupported",
                    0,
                )
    print("capacity Z80 ABI, slot, counters, carry and incompatible ROMs: PASS")


if __name__ == "__main__":
    main()
