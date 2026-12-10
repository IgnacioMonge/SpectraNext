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


def parse_prerequisites(image, page, table_addr):
    hashed_offsets = []
    corrupt_offsets = []
    for _ in range(6):
        address = int.from_bytes(image[table_addr:table_addr + 2], "little")
        count = image[table_addr + 2]
        table_addr += 3
        offset = address - 0x2000
        if count & 0x80:
            length = count & 0x7F
            corrupt_offsets.extend(range(offset, offset + 3))
            if page[offset] != 0xC3:
                return None, corrupt_offsets
            target = int.from_bytes(page[offset + 1:offset + 3], "little")
            if target < 0x2000 or target + length > 0x3000:
                return None, corrupt_offsets
            t_off = target - 0x2000
            hashed_offsets.extend(range(t_off, t_off + length))
            corrupt_offsets.extend(range(t_off, t_off + length))
        else:
            hashed_offsets.extend(range(offset, offset + count))
            corrupt_offsets.extend(range(offset, offset + count))
    return hashed_offsets, corrupt_offsets


def time_window(work, image, symbols, held, page, entry_bytes):
    timed_img = bytearray(image)
    table = symbols["profile_checks"]
    timed_img[table:table + 3] = entry_bytes
    timed_img[0x2000:0x3000] = page
    timed_img[symbols["_spxn_rom_held"]] = held
    timed_img[symbols["profile_test_cart"]] = held
    source = work / "window.bin"
    source.write_bytes(timed_img)
    timed = subprocess.run([shutil.which("z88dk-ticks"), "-mz80", "-l", "0",
                            "-pc", hex(symbols["profile_test_start"]),
                            "-end", hex(symbols["profile_unmapped"]),
                            "-counter", "1000000", str(source)],
                           check=True, capture_output=True)
    bound = int(timed.stdout.strip()) + 300
    assert bound < 17500, bound
    return bound


def relocate_page(page, vectors, shift):
    relocated = bytearray(0x1000)
    relocated[0:2] = page[0:2]
    relocated[0xAC:0xAC + 18] = page[0xAC:0xAC + 18]
    for vec_addr, new_target in zip(vectors, shift):
        v_off = vec_addr - 0x2000
        old_target = int.from_bytes(page[v_off + 1:v_off + 3], "little")
        o_off = old_target - 0x2000
        n_off = new_target - 0x2000
        relocated[v_off] = 0xC3
        relocated[v_off + 1:v_off + 3] = new_target.to_bytes(2, "little")
        relocated[n_off:n_off + 14] = page[o_off:o_off + 14]
    return relocated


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
            hashed_offsets, corrupt_offsets = parse_prerequisites(image, page, table)
            assert hashed_offsets is not None
            assert len(hashed_offsets) == 76
            assert len(corrupt_offsets) == 88
            assert zlib.crc32(bytes(page[o] for o in hashed_offsets)) == 0x16965A9C
            timing = run(work, image, symbols, held, enabled, page, 1)
            print(f"profile held={held} iff={enabled} ticks: {timing}")
            # Execute the longest (18-byte) direct range and an indirect (14-byte)
            # range first, stopping before final IFF restoration (+300 T margin).
            bound_direct = time_window(work, image, symbols, held, page,
                                       image[table + 3:table + 6])
            bound_indirect = time_window(work, image, symbols, held, page,
                                         image[table + 6:table + 9])
            print(f"profile maximum DI window <= {max(bound_direct, bound_indirect)} T "
                  f"(direct {bound_direct} T, indirect {bound_indirect} T)")
            # Every compared byte is individually necessary, including jump vectors.
            for offset in corrupt_offsets:
                bad = bytearray(page)
                bad[offset] ^= 1
                run(work, image, symbols, held, enabled, bad, 0)
                checked += 1
            # Focused indirect-jump validation: non-$C3 opcode and out-of-bounds targets.
            vectors = (0x201C, 0x201F, 0x2022, 0x204C)
            bad_op = bytearray(page)
            bad_op[0x201C - 0x2000] = 0xC9
            run(work, image, symbols, held, enabled, bad_op, 0)
            for bad_target in (0x1FFF, 0x3000, 0x2FF3, 0x2FFF):
                bad_tgt = bytearray(page)
                bad_tgt[0x204C - 0x2000 + 1:0x204C - 0x2000 + 3] = bad_target.to_bytes(2, "little")
                run(work, image, symbols, held, enabled, bad_tgt, 0)
            # Relocated prologues (like firmware 2.1 +$14) and $2FF2 boundary end ($2FFF).
            reloc_21 = relocate_page(page, vectors, (0x27EE, 0x281C, 0x284A, 0x2925))
            run(work, image, symbols, held, enabled, reloc_21, 1)
            reloc_edge = relocate_page(page, vectors, (0x27EE, 0x281C, 0x284A, 0x2FF2))
            run(work, image, symbols, held, enabled, reloc_edge, 1)
            if not held:
                run(work, image, symbols, held, enabled, page, 0, detect=0)
            for path in args.firmware:
                data = path.read_bytes()
                real_page = data[0xB000:0xC000] if len(data) > 4096 else data
                fw_hashed, _ = parse_prerequisites(image, real_page, table)
                expected = (
                    fw_hashed is not None
                    and zlib.crc32(bytes(real_page[o] for o in fw_hashed)) == 0x16965A9C
                )
                run(work, image, symbols, held, enabled, real_page, int(expected))
                print(f"profile {path.parent.parent.name} held={held} iff={enabled}: {expected}")
    print(f"mount profile: PASS; {checked} individual byte-corruption cases; mapping/IFF restored")


if __name__ == "__main__":
    main()
