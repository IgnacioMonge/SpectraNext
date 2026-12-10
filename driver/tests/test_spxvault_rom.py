"""Run actual sdcc_iy Vault C/ASM over a synthetic MODULECALL.

No approval dialog or secret storage is simulated. The test binds argument
validation, exact function/IX ABI, full signed results and interrupt/paging
ownership, using synthetic non-secret bytes only.
"""
from pathlib import Path
import argparse
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def build(work, split=False, held=False):
    sources = ["tests/spxvault_fixture.asm", "tests/spxvault_entry.c",
               "spxvault_rom.asm", "lib/spxn_rom/regs.asm"]
    sources += ([str(p.relative_to(ROOT)) for p in
                 sorted((ROOT / "lib/spxvault").glob("*.c"))] if split else ["spxvault.c"])
    result = subprocess.run([shutil.which("zcc"), "+zx", "-clib=sdcc_iy", "--no-crt",
                             "-compiler=sdcc", "-SO3", "-m", f"-I{ROOT}",
                             *(["-DSPXN_ROM_HELD"] if held else []),
                             *[str(ROOT / s) for s in sources], "-o", str(work / "vault")],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    sym = {m[1]: int(m[2], 16) for m in re.finditer(
        r"^(\w+)\s*=\s*\$([0-9a-f]+)\b", (work / "vault.map").read_text(), re.I | re.M)}
    memory = bytearray(65536)
    code = (work / "vault_code_user.bin").read_bytes()
    memory[0x8000:0x8000 + len(code)] = code
    memory[0x3FF8:0x3FFB] = b"\xc3" + sym["vault_module"].to_bytes(2, "little")
    return memory, sym


def run(work, base, sym, mode=0, name=b"product.key\0", description=b"Paste test value\0",
        name_ptr=0xA000, desc_ptr=0xA040, buf=0xA100, length=3778,
        result=3778, carry=0, error_a=0, expected=None, dispatch=True, iff=0,
        held=False, unsupported=False, rom=False, missing=False):
    mem = base.copy()
    mem[0x9200] = mode
    for address, value in ((0x9201, name_ptr), (0x9203, buf), (0x9205, length),
                           (0x9207, desc_ptr), (0x920C, result & 0xFFFF)):
        mem[address:address + 2] = value.to_bytes(2, "little")
    mem[0x9209] = iff
    mem[0x920B] = int(unsupported)
    mem[0x920E:0x9210] = bytes([carry, error_a])
    mem[sym["_spxn_rom_held"]] = int(held)
    if rom:
        mem[0x3F07] = 0x23
        if missing:
            mem[0x3FB4] = 0
    mem[name_ptr:name_ptr + len(name)] = name
    mem[desc_ptr:desc_ptr + len(description)] = description
    source, output = work / "in.bin", work / "out.bin"
    source.write_bytes(mem)
    completed = subprocess.run([shutil.which("z88dk-ticks"), "-mz80", "-l", "0",
                               "-pc", hex(sym["vault_boot"]), "-end", hex(sym["vault_done"]),
                               "-counter", "500000", "-output", str(output), str(source)],
                              capture_output=True, check=True)
    after = output.read_bytes()
    assert int.from_bytes(after[65542:65544], "little") == sym["vault_done"], completed.stdout
    actual = int.from_bytes(after[0x9300:0x9302], "little", signed=True)
    assert actual == (result if expected is None else expected), (mode, actual, expected, length)
    assert after[0x9302:0x9306] == b"\x11\x11\x22\x22"
    assert after[0x9306:0x9309] == bytes([iff, 0, 0xF0])
    assert after[0x9334] == 0, "index registers not restored before EI"
    if rom:
        assert after[0x3F07] == 0x23, "MODULECALL did not restore Page B"
        assert after[0x9341] == int(not held and not unsupported), "MODULECALL paging imbalance"
    assert after[0x9318] == int(dispatch), "unexpected/missing module dispatch"
    if dispatch:
        function = (25, 26, 0x9F, 29, 28)[mode]
        assert after[0x9310:0x9312] == bytes([function, 0xDA])
        expected_buffer, expected_length = (buf, length) if mode < 3 else (0x4000, 0)
        assert int.from_bytes(after[0x9314:0x9316], "little") == expected_buffer
        assert int.from_bytes(after[0x9316:0x9318], "little") == expected_length
        assert after[0x9319] == 0, "module called with interrupts enabled"
        if mode == 2:
            assert int.from_bytes(after[0x931A:0x931C], "little") == desc_ptr
            assert int.from_bytes(after[0x931C:0x931E], "little") == name_ptr
        else:
            assert int.from_bytes(after[0x9312:0x9314], "little") == name_ptr
    end = min(65536, buf + min(length, 3778))
    assert after[buf:end] == mem[buf:end], "input changed"


def main(rom_dirs=(), rom_only=False):
    with tempfile.TemporaryDirectory(prefix="spxvault-") as directory:
        work = Path(directory)
        for split, held_build in (() if rom_only else ((False, False), (True, False), (True, True))):
            base, sym = build(work, split, held_build)
            for mode in range(5):
                for iff in (0, 1):
                    results = ((3778,) if split else (0, 255, 256, 3778)) if mode in (0, 2) else (0, 1)
                    for result in results:
                        run(work, base, sym, mode=mode, iff=iff, result=result)
                    for error in ((-7,) if split else range(-1, -8, -1)):
                        run(work, base, sym, mode=mode, iff=iff, result=error, carry=1, error_a=1)
                    run(work, base, sym, mode=mode, iff=iff, result=0x1234,
                        carry=1, error_a=255, expected=-5)
                run(work, base, sym, mode=mode, unsupported=True, expected=-5, dispatch=False)
                if held_build:
                    run(work, base, sym, mode=mode, held=True, expected=-5, dispatch=False)
                if split:
                    continue
                for name in (b"\0", b"X" * 32 + b"\0", b"bad\x1F\0", b"bad\x7F\0", b"bad\x80\0"):
                    run(work, base, sym, mode=mode, name=name, expected=-6, dispatch=False)
                run(work, base, sym, mode=mode, name_ptr=0x3FFF, expected=-6, dispatch=False)
                run(work, base, sym, mode=mode, name_ptr=0, expected=-6, dispatch=False)
                run(work, base, sym, mode=mode, name_ptr=0xFFFF, name=b"X", expected=-6, dispatch=False)
                run(work, base, sym, mode=mode, name=b"X" * 31 + b"\0", result=0)
                run(work, base, sym, mode=mode, name_ptr=0xFFE0, name=b"X" * 31 + b"\0", result=0)
            if split:
                continue
            for mode in (0, 1, 2):
                for buf, length, expected in ((0, 1, -6), (0x3FFF, 1, -6),
                        (0xFFFF, 2, -6), (0xA100, 3779, 0), (0xA100, 4096, 0), (0xFFFF, 0, 0),
                        (0xFFFF, 1, 0), (0xF13E, 3778, 0)):
                    run(work, base, sym, mode=mode, buf=buf, length=length,
                        result=0, expected=expected, dispatch=expected == 0)
            for desc in (b"\0", b"X" * 80 + b"\0", b"bad\n\0"):
                run(work, base, sym, mode=2, description=desc, expected=-6, dispatch=False)
            run(work, base, sym, mode=2, desc_ptr=0xFFFF, description=b"X", expected=-6, dispatch=False)
            run(work, base, sym, mode=2, desc_ptr=0, expected=-6, dispatch=False)
            run(work, base, sym, mode=2, description=b"X" * 79 + b"\0", result=3778)
            run(work, base, sym, mode=2, desc_ptr=0xFFB0, description=b"X" * 79 + b"\0", result=3778)
        for rom_dir in rom_dirs:
            base, sym = build(work)
            base[:4096] = (rom_dir / "page00.bin").read_bytes()
            # Execute the shipped dispatcher, page stack and $3FF8 RST $30.
            # DA is a purely synthetic test double; no Vault ROM is loaded.
            # The M1 unpage event is simulated.
            base[0x3FF8] = 0xF7
            base[0x2010:0x2013] = b"\xc3" + sym["vault_module"].to_bytes(2, "little")
            base[0x007C:0x007F] = b"\xc3" + sym["vault_pageout"].to_bytes(2, "little")
            base[0x3FB4:0x3FC4] = b"\xEE" * 14 + b"\xDA\0"
            for mode in range(5):
                for iff in (0, 1):
                    run(work, base, sym, mode=mode, iff=iff, rom=True)
                    run(work, base, sym, mode=mode, iff=iff, rom=True,
                        result=-7, carry=1, error_a=7)
                    run(work, base, sym, mode=mode, iff=iff, rom=True,
                        expected=-5, dispatch=False, missing=True)
            print(f"Vault shipped page-0 dispatcher + synthetic DA: {rom_dir.parent.name} PASS")
    if not rom_only:
        print("Vault C/Z80: aggregate/split, all five IX ABIs, full results, missing module, ranges, detect/held refusal, IFF/index preservation PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom-dir", action="append", type=Path, default=[],
                        help="optional local firmware z80 directory (not redistributed)")
    parser.add_argument("--rom-only", action="store_true", help="run only the optional shipped-ROM checks")
    args = parser.parse_args()
    if args.rom_only and not args.rom_dir:
        parser.error("--rom-only requires --rom-dir")
    main(args.rom_dir, args.rom_only)
