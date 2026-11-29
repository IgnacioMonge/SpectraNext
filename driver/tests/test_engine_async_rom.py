"""Execute the real bounded mailbox primitive under z88dk-ticks."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def check_channel_ownership() -> None:
    """Use actual C objects, including initialized strong ownership symbols."""
    zcc, gcc, assembler = (shutil.which(name) for name in ("zcc", "gcc", "z88dk-z80asm"))
    if not all((zcc, gcc, assembler)):
        raise SystemExit("zcc, gcc and z88dk-z80asm are required")
    with tempfile.TemporaryDirectory(prefix="spxn-channel-owner-") as raw:
        work = Path(raw)
        for source, stem in (("spxmatch.c", "match"), ("spxengine_async.c", "engine")):
            for compiler, options, suffix in (
                (gcc, ["-DSPXN_HOST", "-DSPXMATCH_CHANNEL1"], "host"),
                (zcc, ["+zx", "-clib=sdcc_iy", "-compiler=sdcc", "-DSPXMATCH_CHANNEL1"], "z80"),
            ):
                result = subprocess.run(
                    [compiler, *options, "-c", str(ROOT / source),
                     "-o", str(work / f"{stem}-{suffix}.o")],
                    cwd=ROOT, capture_output=True, text=True)
                if result.returncode:
                    raise SystemExit(result.stdout + result.stderr)
        for linker, options, suffix in ((gcc, ["-r"], "host"), (assembler, ["-b"], "z80")):
            result = subprocess.run(
                [linker, *options, "-o" + str(work / ("clash-" + suffix)),
                 str(work / f"match-{suffix}.o"), str(work / f"engine-{suffix}.o")],
                cwd=ROOT, capture_output=True, text=True)
            error = result.stdout + result.stderr
            assert result.returncode != 0 and "spxn_channel1_owner" in error, error
            assert any(word in error.lower() for word in ("duplicate", "multiple definition", "already defined")), error
            print(f"channel-1 ownership {suffix}: incompatible composition rejected")


def run(held: bool, enabled: bool, beta2: bool) -> None:
    assembler = shutil.which("z88dk-z80asm")
    ticks = shutil.which("z88dk-ticks")
    if not assembler or not ticks:
        raise SystemExit("z88dk-z80asm and z88dk-ticks are required")
    with tempfile.TemporaryDirectory(prefix="spxn-async-") as raw:
        work = Path(raw)
        args = [assembler, "-b", "-m", f"-O{work}", "-oasync"]
        if held:
            args.append("-DSPXN_ROM_HELD")
        if beta2:
            args.append("-DSPXN_ASYNC_TEST_BETA2")
        if not enabled:
            args.append("-DSPXN_ASYNC_TEST_DI")
        args += [str(ROOT / "tests/engine_async_fixture.asm"),
                 str(ROOT / "spxengine_async_rom.asm")]
        built = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
        if built.returncode:
            raise SystemExit(built.stdout + built.stderr)
        table = {m.group(1): int(m.group(2), 16) for m in re.finditer(
            r"^(\w+)\s*=\s*\$([\dA-Fa-f]+)\b",
            (work / "async.map").read_text(), re.MULTILINE)}
        source = work / "image.bin"
        source.write_bytes((work / "async_code_user.bin").read_bytes().ljust(65536, b"\0"))
        pristine = source.read_bytes()
        output = work / "out.bin"
        completed = subprocess.run(
            [ticks, "-mz80", "-l", "0x0000", "-pc", f"{table['async_test_boot']:04x}",
             "-end", f"{table['async_test_done']:04x}", "-counter", "200000",
             "-output", str(output), str(source)],
            cwd=work, check=True, capture_output=True, text=True)
        memory = output.read_bytes()
        assert int.from_bytes(memory[0x10006:0x10008], "little") == table["async_test_done"], completed.stdout
        assert memory[table["async_test_fault"]] == 0, "mailbox/stack/register test failed"
        assert memory[table["async_test_irq_fault"]] == 0, "indices not restored before EI"
        assert memory[table["async_test_irq_checks"]] == (6 if enabled else 0)
        assert memory[table["async_test_pageins"]] == (0 if held else 6)
        assert memory[table["async_test_pageouts"]] == (0 if held else 6)
        assert memory[table["async_detect_calls"]] == (0 if held else 1)
        print(f"async ROM beta2={beta2} held={held} IFF={enabled}: PASS ({completed.stdout.strip()})")
        for mode, cached, name in ((1, 0, "first submit incl fingerprint"),
                                   (1, 1, "cached submit 10 bytes incl NULs"),
                                   (2, 1, "cached pending poll")):
            measured = bytearray(pristine)
            measured[table["async_measure_mode"]] = mode
            measured[table["spxengine_async_layout"]] = (2 if beta2 else 1) if cached else 0
            source.write_bytes(measured)
            timing = subprocess.run(
                [ticks, "-mz80", "-l", "0x0000", "-pc", f"{table['async_test_boot']:04x}",
                 "-start", f"{table['_spxengine_async_rom']:04x}",
                 "-end", f"{table['async_measure_done']:04x}", "-counter", "200000",
                 str(source)], cwd=work, check=True, capture_output=True, text=True)
            print(f"  {name}: {timing.stdout.strip()} T (mock cart/page helpers)")
        mutations = ((0x2052, 0x21A6, 0x21B0, 0x21BB, 0x21CD, 0x21E4, 0x2207, 0x220B)
                     if beta2 else (0x2048, 0x216F, 0x2179, 0x2183, 0x2190, 0x21B1, 0x21B5, 0x21B8))
        for address in mutations:
            mutated = bytearray(pristine)
            mutated[table["async_measure_mode"]] = 3
            mutated[address] ^= 1
            source.write_bytes(mutated)
            subprocess.run(
                [ticks, "-mz80", "-l", "0x0000", "-pc", f"{table['async_test_boot']:04x}",
                 "-end", f"{table['async_measure_done']:04x}", "-counter", "200000",
                 "-output", str(output), str(source)],
                cwd=work, check=True, capture_output=True, text=True)
            rejected = output.read_bytes()
            assert int.from_bytes(rejected[0x10004:0x10006], "little", signed=True) == -4
            assert rejected[0x2FFC:0x2FFE] == b"\0\0", "unsupported layout touched channel 1"
        print("  decisive ABI mutations: rejected before mailbox write")

        capacity = 512 if beta2 else 128
        for channel in (0, 1):
            base, command = ((0x2800, 0x2FFE) if channel == 0 else (0x2C00, 0x2FFC))
            other = 0x2C00 if channel == 0 else 0x2800
            for pointer, count, terminated, busy in (
                    (0xA000, capacity - 1, True, False),
                    (0xA000, capacity, True, False),
                    (0xA000, capacity, False, False),
                    (0xFFF0, 16, False, False),
                    (0x10000 - capacity, capacity, False, False),
                    (0x3FFF, 1, True, False),
                    (0xA000, capacity, False, True)):
                candidate = bytearray(pristine)
                candidate[table["async_measure_mode"]] = 1
                candidate[table["async_test_selector"]] = 1 if channel else 3
                candidate[table["async_test_input_pointer"]:table["async_test_input_pointer"] + 2] = pointer.to_bytes(2, "little")
                candidate[other:other + 1020] = b"\x5A" * 1020
                candidate[base + capacity] = 0xA5
                candidate[command] = 0xA6
                candidate[command + 1] = 0xFF if busy else 0
                candidate[pointer:pointer + count] = b"x" * count
                if terminated:
                    candidate[pointer + count] = 0
                source.write_bytes(candidate)
                subprocess.run(
                    [ticks, "-mz80", "-l", "0x0000", "-pc", f"{table['async_test_boot']:04x}",
                     "-end", f"{table['async_measure_done']:04x}", "-counter", "200000",
                     "-output", str(output), str(source)],
                    cwd=work, check=True, capture_output=True, text=True)
                memory = output.read_bytes()
                actual = int.from_bytes(memory[0x10004:0x10006], "little", signed=True)
                valid = pointer >= 0x4000 and count < capacity and terminated
                expected = -2 if busy else (0 if valid else -6)
                assert actual == expected, (beta2, channel, pointer, count, terminated, busy, actual)
                assert memory[other:other + 1020] == b"\x5A" * 1020, "other channel payload changed"
                if actual == 0:
                    assert memory[command:command + 2] == bytes((22 if beta2 else 6, 255))
                    assert memory[base:base + capacity] == b"x" * (capacity - 1) + b"\0"
                else:
                    assert memory[command] == 0xA6, "rejected request was submitted"
                    assert memory[base + capacity] == 0xA5, "copy exceeded input capacity"
        print("  both channels: max-length, overflow, unterminated, RAM wrap, busy isolation PASS")


if __name__ == "__main__":
    for beta2 in (False, True):
        for held in (False, True):
            for enabled in (False, True):
                run(held, enabled, beta2)
    check_channel_ownership()
