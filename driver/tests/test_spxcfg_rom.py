"""Run the ordinary C getter plus its bounded Z80 reader over synthetic RAM.

Only cartridge paging is modeled. The real C/ASM entry, pointer checks,
configuration parser, copy and register/IFF preservation execute in ticks.
No firmware string getter or physical flash write is invoked.
"""

from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def symbols(source):
    return {m[1]: int(m[2], 16) for m in
            re.finditer(r"^(\w+)\s*=\s*\$([0-9a-f]+)\b", source, re.I | re.M)}


def build(work, held=False):
    sources = ["tests/spxcfg_reader_fixture.asm", "tests/spxcfg_reader_entry.c",
               "lib/spxcfg/spxcfg_get_string.c", "lib/spxcfg/spxcfg_set_string.c",
               "lib/spxcfg/spxcfg_state.c",
               "lib/spxn_rom/regs.asm", "spxcfg_rom.asm"]
    subprocess.run([shutil.which("zcc"), "+zx", "-clib=sdcc_iy", "--no-crt",
                    "-compiler=sdcc", "-SO3", "-m", f"-I{ROOT}",
                    *(["-DSPXN_ROM_HELD", "-Ca-DSPXN_ROM_HELD"] if held else []),
                    *[str(ROOT / src) for src in sources], "-o", str(work / "reader")],
                   check=True, capture_output=True)
    sym = symbols((work / "reader.map").read_text())
    memory = bytearray(65536)
    code = (work / "reader_code_user.bin").read_bytes()
    memory[0x8000:0x8000 + len(code)] = code
    # PAGEIN/PAGEOUT are RET; SETPAGEA updates the canonical live byte.
    memory[0x3FF9:0x3FFC] = b"\xc3" + sym["cfg_pagein"].to_bytes(2, "little")
    memory[0x007C:0x007F] = b"\xc3" + sym["cfg_pageout"].to_bytes(2, "little")
    memory[0x3E33:0x3E37] = b"\x32\x06\x3f\xc9"
    return memory, sym


def run(work, base, sym, entries, expected, value=None, item=0, dest=0x9400,
        global_size=None, section_size=None, pointer=0x1004, active=1, iff=0,
        held=False, mode=0, source_value=None):
    memory = base.copy()
    end = 0x1006 + len(entries)
    total = end - 0x1000 if global_size is None else global_size
    memory[0x1000:0x1002] = total.to_bytes(2, "little")
    size = len(entries) if section_size is None else section_size
    memory[0x1004:0x1006] = size.to_bytes(2, "little")
    memory[0x1006:end] = entries
    memory[end:end + 2] = b"\xff\xff"
    memory[0x3FF3:0x3FF5] = pointer.to_bytes(2, "little")
    memory[0x3941] = active
    memory[0x3F06] = 0x23
    memory[0x9200] = item
    memory[0x9201:0x9203] = dest.to_bytes(2, "little")
    memory[0x9203] = iff
    memory[0x9204] = mode
    memory[sym["_spxn_rom_held"]] = int(held)
    if mode:
        memory[dest:dest + len(source_value)] = source_value
    elif 0x4000 <= dest <= 0xFF01:
        memory[dest:dest + 255] = b"\xa5" * 255
    before = memory.copy()
    source, output = work / "in.bin", work / "out.bin"
    source.write_bytes(memory)
    result = subprocess.run([shutil.which("z88dk-ticks"), "-mz80", "-l", "0",
                             "-pc", hex(sym["cfg_boot"]), "-end", hex(sym["cfg_done"]),
                             "-counter", "500000", "-output", str(output), str(source)],
                            capture_output=True, check=True)
    after = output.read_bytes()
    assert int.from_bytes(after[65542:65544], "little") == sym["cfg_done"], result.stdout
    actual = int.from_bytes(after[0x9300:0x9302], "little", signed=True)
    assert actual == expected, (entries[:20], actual, expected, pointer, size, total)
    assert after[0x9302:0x9306] == b"\x11\x11\x22\x22"
    assert after[0x9306] == iff and after[0x3F06] == 0x23
    expected_pages = int(not held and expected != -6 and not mode)
    assert after[0x9307:0x9309] == bytes([expected_pages, expected_pages])
    assert after[0x1000:0x2000] == before[0x1000:0x2000]
    if mode:
        assert after[dest:dest + len(source_value)] == source_value
        assert int.from_bytes(after[0x9310:0x9312], "little") == (0xFE0A if expected == 0 else 0)
    elif 0x4000 <= dest <= 0xFF01:
        wanted = value + b"\0" if expected == 0 else (b"" if expected == -6 else b"\0")
        assert after[dest:dest + len(wanted)] == wanted
        assert after[dest + len(wanted):dest + 255] == b"\xa5" * (255 - len(wanted))
    else:
        assert after[dest] == before[dest], "invalid destination was written"


def main():
    with tempfile.TemporaryDirectory(prefix="spxcfg-reader-") as directory:
        work = Path(directory)
        base, sym = build(work)
        for iff in (0, 1):
            for item in (0, 63):
                for value in (b"", b"X", b"X" * 254):
                    run(work, base, sym, bytes([item]) + value + b"\0", 0,
                        value=value, item=item, iff=iff)
                run(work, base, sym, bytes([item]) + b"X" * 255 + b"\0", -7,
                    item=item, iff=iff)
                run(work, base, sym, bytes([item]) + b"unterminated", -7,
                    item=item, iff=iff)
        for dest in (0x4000, 0xFF01):
            run(work, base, sym, b"\0value\0", 0, value=b"value", dest=dest)
        for dest in (0x3FFF, 0xFF02):
            run(work, base, sym, b"\0value\0", -6, dest=dest)
        run(work, base, sym, b"\0value\0", -6, item=64)
        run(work, base, sym, b"\x80X\xc1YZ\x01skip\0\0value\0", 0, value=b"value")
        for entries in (b"", b"\x01other\0", b"\x80X", b"\xc0XY"):
            run(work, base, sym, entries, -24)
        for entries in (b"\x01unterminated", b"\x80", b"\xc0", b"\xc0X"):
            run(work, base, sym, entries, -7)
        for total in (0, 1, 0xF00, 0xFFFF):
            run(work, base, sym, b"\0value\0", -7, global_size=total)
        for pointer in (0x1002, 0x2000, 0xFFFF):
            run(work, base, sym, b"\0value\0", -7, pointer=pointer)
        for size in (0x1000, 0xFFFF):
            run(work, base, sym, b"\0value\0", -7, section_size=size)
        run(work, base, sym, b"\0value\0", -2, active=0)
        for dest, value, expected in ((0x3FFF, b"X\0", -6),
                                      (0xFFFF, b"X", -6),
                                      (0xFFFE, b"X\0", 0),
                                      (0xFF02, b"X" * 254, -6),
                                      (0xFF02, b"X" * 253 + b"\0", 0),
                                      (0xFF01, b"X" * 254 + b"\0", 0)):
            run(work, base, sym, b"", expected, dest=dest, mode=1, source_value=value)
        base, sym = build(work, held=True)
        for held in (False, True):
            for expected, value in ((0, b"value\0"), (-7, b"X" * 255)):
                run(work, base, sym, b"\0" + value, expected,
                    value=b"value", held=held)
    print("Config C/Z80: bounded GET, malformed refusal, GET/SET ranges, ambient/held mapping and IFF/register preservation PASS")


if __name__ == "__main__":
    main()
