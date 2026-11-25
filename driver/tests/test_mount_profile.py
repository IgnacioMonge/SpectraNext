"""Execute the real profile gate, including mapping/IFF and fail-closed checks.

The synthetic page contains only the exact bounded prerequisites the gate
requires; optional --firmware paths also verify locally downloaded OTA pages.
"""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]


def build(work, held, enabled):
    command = [shutil.which("z88dk-z80asm"), "-b", "-m", f"-O{work}", "-oprofile"]
    if held:
        command.append("-DSPXN_ROM_HELD")
    if enabled:
        command.append("-DPROFILE_TEST_ENABLED")
    command += [str(ROOT / "tests/mount_profile_fixture.asm"),
                str(ROOT / "spxf_mount_profile.asm")]
    subprocess.run(command, check=True, capture_output=True)
    symbols = {m[1]: int(m[2], 16) for m in re.finditer(
        r"^(\w+)\s*=\s*\$([0-9A-Fa-f]+)\b",
        (work / "profile.map").read_text(), re.M)}
    image = bytearray(65536)
    code = (work / "profile_code_user.bin").read_bytes()
    image[:len(code)] = code
    subprocess.run([shutil.which("z88dk-z80asm"), "-b", f"-O{work}", "-opage",
                    str(ROOT / "tests/mount_profile_page.asm")], check=True, capture_output=True)
    image[0x2000:0x3000] = (work / "page_code_user.bin").read_bytes()[-4096:]
    return image, symbols


def run(work, base, symbols, held, enabled, page, expected, detect=1):
    image = bytearray(base)
    image[0x2000:0x3000] = page
    image[symbols["_spxn_rom_held"]] = held
    image[symbols["profile_test_cart"]] = held
    image[symbols["profile_test_detect"]] = detect
    source, output = work / "image.bin", work / "out.bin"
    source.write_bytes(image)
    completed = subprocess.run([shutil.which("z88dk-ticks"), "-mz80", "-l", "0",
                    "-pc", hex(symbols["profile_test_start"]),
                    "-end", hex(symbols["profile_test_done"]),
                    "-counter", "1000000", "-output", str(output), str(source)],
                   check=True, capture_output=True)
    memory = output.read_bytes()
    assert int.from_bytes(memory[0x10006:0x10008], "little") == symbols["profile_test_done"]
    assert memory[symbols["_spxf_mount_profile_ready"]] == expected
    result = symbols["profile_test_result"]
    assert int.from_bytes(memory[result:result+2], "little") == (0 if expected else 65532)
    assert memory[symbols["profile_test_cart"]] == held
    assert memory[symbols["profile_test_page_b"]] == 0x44
    # A held caller must already have interrupts disabled.
    assert memory[symbols["profile_test_iff"]] == enabled
    shadow = symbols["profile_test_shadow"]
    assert memory[shadow:shadow+6] == bytes.fromhex("34127856bc9a")
    for name, expected_word in (("ix", 0x1357), ("iy", 0x2468), ("sp", 0xFF00)):
        where = symbols["profile_test_" + name]
        assert int.from_bytes(memory[where:where+2], "little") == expected_word
    return completed.stdout.decode(errors="replace").strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--firmware", action="append", default=[], type=Path)
    args = parser.parse_args()
    checked = 0
    for held, enabled in ((0, 0), (0, 1), (1, 0)):
        with tempfile.TemporaryDirectory(prefix="spxf-profile-") as raw:
            work = Path(raw)
            image, symbols = build(work, held, enabled)
            table = symbols["profile_checks"]
            page = bytearray(image[0x2000:0x3000])
            ranges = []
            for _ in range(8):
                address = int.from_bytes(image[table:table+2], "little")
                count = image[table+2]
                ranges += list(range(address-8192, address-8192+count))
                table += 3
            assert zlib.crc32(bytes(page[o] for o in ranges)) == 0x123043C1
            timing = run(work, image, symbols, held, enabled, page, 1)
            print(f"profile held={held} iff={enabled} ticks: {timing}")
            # Execute the longest (18-byte) range first and stop before the
            # final IFF restoration. Total includes fixture/setup overhead;
            # 300 more T conservatively covers that short restoration tail.
            longest = bytearray(image)
            table = symbols["profile_checks"]
            longest[table:table+3] = image[table+21:table+24]
            longest[0x2000:0x3000] = page
            longest[symbols["_spxn_rom_held"]] = held
            longest[symbols["profile_test_cart"]] = held
            source = work / "window.bin"
            source.write_bytes(longest)
            timed = subprocess.run([shutil.which("z88dk-ticks"), "-mz80", "-l", "0",
                                    "-pc", hex(symbols["profile_test_start"]),
                                    "-end", hex(symbols["profile_unmapped"]),
                                    "-counter", "1000000", str(source)],
                                   check=True, capture_output=True)
            bound = int(timed.stdout.strip()) + 300
            assert bound < 17500, bound
            print(f"profile maximum DI window <= {bound} T (includes setup)")
            # Every compared byte is individually necessary, including vectors.
            for offset in ranges:
                bad = bytearray(page)
                bad[offset] ^= 1
                run(work, image, symbols, held, enabled, bad, 0)
                checked += 1
            if not held:
                run(work, image, symbols, held, enabled, page, 0, detect=0)
            for path in args.firmware:
                data = path.read_bytes()
                real_page = data[0xB000:0xC000] if len(data) > 4096 else data
                expected = all(real_page[o] == page[o] for o in ranges)
                run(work, image, symbols, held, enabled, real_page, int(expected))
                print(f"profile {path.parent.parent.name} held={held} iff={enabled}: {expected}")
    print(f"mount profile: PASS; {checked} individual byte-corruption cases; mapping/IFF restored")


if __name__ == "__main__":
    main()
