"""Run the ROM bridge through its mapped jump table in both modes."""

from pathlib import Path
import re
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "rom_dispatch_fixture.asm"


def symbols(map_text: str) -> dict[str, int]:
    return {
        match.group(1): int(match.group(2), 16)
        for match in re.finditer(
            r"^(\w+)\s*=\s*\$([0-9A-Fa-f]+)\b", map_text, re.MULTILINE
        )
    }


def build(work: Path, held: bool, enabled: bool) -> tuple[bytearray, dict[str, int]]:
    assembler = shutil.which("z88dk-z80asm")
    emulator = shutil.which("z88dk-ticks")
    if assembler is None or emulator is None:
        raise SystemExit("z88dk-z80asm and z88dk-ticks are required")
    args = [assembler, "-b", "-m", "-s", f"-O{work}", "-odispatch"]
    if held:
        args.append("-DSPXN_ROM_HELD")
    if not enabled:
        args.append("-DSPXN_TEST_IFF_DISABLED")
    args.extend((str(FIXTURE), str(ROOT / "spxmount_rom.asm")))
    completed = subprocess.run(
        args, cwd=ROOT, capture_output=True, text=True, check=False
    )
    if completed.returncode:
        raise SystemExit((completed.stdout + completed.stderr).strip())
    image = bytearray(0x10000)
    code = (work / "dispatch_code_user.bin").read_bytes()
    image[: len(code)] = code
    table = symbols((work / "dispatch.map").read_text(encoding="utf-8"))
    source = work / "dispatch-image.bin"
    source.write_bytes(image)
    output = work / "dispatch-output.bin"
    completed = subprocess.run(
        [
            emulator,
            "-mz80",
            "-l",
            "0x0000",
            "-pc",
            f"{table['dispatch_boot']:04x}",
            "-end",
            f"{table['dispatch_done']:04x}",
            "-counter",
            "20000000",
            "-output",
            str(output),
            str(source),
        ],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode:
        raise SystemExit((completed.stdout + completed.stderr).strip())
    memory = bytearray(output.read_bytes())
    # ticks appends registers after RAM; a cycle-limit exit is not completion.
    require(int.from_bytes(memory[0x10006:0x10008], "little") == table["dispatch_done"],
            "fixture did not reach its completion address")
    return memory, table


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit("ROM dispatch check: " + message)


def run(held: bool, enabled: bool) -> None:
    with tempfile.TemporaryDirectory(prefix="spxn-rom-dispatch-") as raw:
        memory, table = build(Path(raw), held, enabled)
    require(memory[table["dispatch_status"]] == 0, "linked fixture reported failure")
    require(memory[table["irq_restore_fault"]] == 0,
            "interrupts were enabled before restoring caller IX/IY")
    require(memory[table["irq_restore_checks"]] == (3 if enabled else 0) + int(held),
            "interrupt-enable boundary was not exercised as expected")
    require(memory[table["hlcall_count"]] == 1, "HL trampoline count mismatch")
    require(memory[table["ixcall_count"]] == 1, "IX trampoline count mismatch")
    require(memory[table["pagein_count"]] == (4 if held else 3),
            "PAGEIN count mismatch")
    require(memory[table["pageout_count"]] == (4 if held else 3),
            "PAGEOUT count mismatch")
    require(memory[table["direct_count"]] == (2 if held else 0),
            "direct-call count mismatch")
    for mode in (("paged", "held") if held else ("paged",)):
        for bridge, expected_a in (("hl", 0xE1), ("ix", 0)):
            prefix = f"{mode}_{bridge}"
            returned_f = memory[table[prefix + "_flags"]]
            returned_af = table[prefix + "_af"]
            require(memory[returned_af] == returned_f,
                    prefix + " did not preserve ROM F for ASM callers")
            require(memory[returned_af + 1] == expected_a,
                    prefix + " did not preserve ROM A for ASM callers")

    hl_start = table["_spxn_rom_hlcall"]
    ix_start = table["_spxn_rom_ixcall"]
    store = table["store"]
    code = memory
    if held:
        require(b"\xE9" in code[hl_start:store],
                "held HL path has no JP (HL)")
        require(b"\xDD\xE9" in code[ix_start:store],
                "held IX path has no JP (IX)")
    else:
        require(b"\xCD\xFA\x3F" in code[hl_start:ix_start],
                "default HL path lost HLCALL")
        require(b"\xCD\xFD\x3F" in code[ix_start:store],
                "default IX path lost IXCALL")
    print("ROM dispatch held=%s caller-IFF=%d: PASS" %
          ("yes" if held else "no", enabled))


def main() -> int:
    for held in (False, True):
        for enabled in (False, True):
            run(held, enabled)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
