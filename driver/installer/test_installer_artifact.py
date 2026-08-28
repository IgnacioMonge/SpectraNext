"""Static and assembler gate for the reusable SPXI installer runtime."""

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY))
from tools import installer_package  # noqa: E402


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "spectranext_installer.asm"
MODULES = tuple(ROOT.glob("installer_*.asm"))


def map_symbol(text: str, name: str) -> int:
    match = re.search(
        rf"^{re.escape(name)}\s*=\s*\$([0-9A-Fa-f]+)\b", text, re.MULTILINE
    )
    if match is None:
        raise SystemExit(f"validator vector is missing {name}")
    return int(match.group(1), 16)


def target_validator_gate(assembler: str) -> None:
    package, _ = installer_package.build_package(
        [
            installer_package.InputEntry(
                "LOAD",
                "DEMO.ZX",
                b"launcher" * 4,
                installer_package.FLAG_LAUNCHER,
            ),
            installer_package.InputEntry("DATA", "DEMO.DAT", bytes(range(64))),
            installer_package.InputEntry(
                "VERS",
                "DEMO.VER",
                b"SPXV\x01\x02\x03",
                installer_package.FLAG_VERSION,
            ),
        ],
        (1, 2, 3),
    )
    second = installer_package.HEADER_SIZE + installer_package.ENTRY_SIZE
    third = second + installer_package.ENTRY_SIZE
    nonfinal_marker = bytearray(package)
    (
        nonfinal_marker[second:third],
        nonfinal_marker[third : third + installer_package.ENTRY_SIZE],
    ) = (
        nonfinal_marker[third : third + installer_package.ENTRY_SIZE],
        nonfinal_marker[second:third],
    )
    wrap_exact = bytearray(package)
    raw = int.from_bytes(wrap_exact[16:18], "little")
    wrap_delta = (
        0x10000 - installer_package.copy_buffer_for_package(len(package)) - (raw - 1)
    )
    wrap_exact[24:26] = wrap_delta.to_bytes(2, "little")
    zero_raw = bytearray(package)
    zero_raw[16:18] = b"\x00\x00"
    zero_packed = bytearray(package)
    zero_packed[18:20] = b"\x00\x00"
    mutations = {
        "valid": (package, 0),
        "magic": (b"X" + package[1:], 1),
        "offset": (package[:20] + b"\x00\x00" + package[22:], 1),
        "path": (package[:28] + b"/" + package[29:], 1),
        "noncanonical-offset": (
            package[:HEADER_SECOND_OFFSET]
            + bytes((package[HEADER_SECOND_OFFSET] ^ 1,))
            + package[HEADER_SECOND_OFFSET + 1 :],
            1,
        ),
        "second-marker": (
            package[:HEADER_SECOND_FLAGS]
            + bytes((installer_package.FLAG_VERSION,))
            + package[HEADER_SECOND_FLAGS + 1 :],
            1,
        ),
        "nonfinal-marker": (bytes(nonfinal_marker), 1),
        "destination-wrap-exact": (bytes(wrap_exact), 1),
        "zero-raw-size": (bytes(zero_raw), 1),
        "zero-packed-size": (bytes(zero_packed), 1),
    }
    emulator = shutil.which("z88dk-ticks")
    if emulator is None:
        raise SystemExit("z88dk-ticks not found")
    for label, (image, expected) in mutations.items():
        with tempfile.TemporaryDirectory(prefix=f"spxi-{label}-") as raw_work:
            work = Path(raw_work)
            for module in (SOURCE,) + MODULES:
                shutil.copy2(module, work / module.name)
            (work / "installer_config.asm").write_text(
                f"defc INSTALL_PACKAGE_SIZE = {len(image)}\n"
                "defc INSTALL_PACKAGE_CRC = 0\n",
                encoding="ascii",
            )
            (work / "installer_paths.asm").write_text(
                "SECTION data_user\n"
                'INSTALL_PACKAGE_PATH: defm "DEMO.PKG", 0\n'
                'INSTALL_TEMP_PATH: defm "DEMO.$$$", 0\n'
                'INSTALL_REPLACE_PATH: defm "SPXI.TMP", 0\n',
                encoding="ascii",
            )
            (work / "package.bin").write_bytes(image)
            (work / "validator.asm").write_text(
                'INCLUDE "spectranext_installer.asm"\n'
                "PUBLIC test_start\nPUBLIC test_done\nPUBLIC test_result\n"
                "SECTION validator_glue\n"
                "ORG $8000\n"
                "test_start:\n"
                "    di\n    ld sp,$5FFF\n"
                f"    ld hl,test_package+{len(image) - 1}\n"
                f"    ld de,COPY_BUFFER+{len(image) - 1}\n"
                f"    ld bc,{len(image)}\n    lddr\n"
                "    call validate_package\n    ld a,0\n    jr nc,test_store\n"
                "    inc a\n"
                "test_store:\n    ld (test_result),a\n"
                "test_done:\n    nop\n"
                "test_result: defb $FF\n"
                'test_package: BINARY "package.bin"\n',
                encoding="ascii",
            )
            result = subprocess.run(
                [
                    assembler,
                    "-b",
                    "-m",
                    f"-O{work}",
                    "-ovalidator",
                    str(work / "validator.asm"),
                ],
                cwd=work,
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode:
                raise SystemExit((result.stdout + result.stderr).strip())
            map_text = (work / "validator.map").read_text(encoding="utf-8")
            start = map_symbol(map_text, "test_start")
            done = map_symbol(map_text, "test_done")
            result_address = map_symbol(map_text, "test_result")
            ram = bytearray(0x10000)
            for section, head in (
                ("validator_code_user.bin", "__code_user_head"),
                ("validator_data_user.bin", "__data_user_head"),
                ("validator_validator_glue.bin", "test_start"),
            ):
                blob = work / section
                if not blob.is_file():
                    continue
                addr = map_symbol(map_text, head)
                data = blob.read_bytes()
                ram[addr : addr + len(data)] = data
            source = work / "validator64.bin"
            source.write_bytes(bytes(ram))
            memory = work / "validator.ram"
            executed = subprocess.run(
                [
                    emulator,
                    "-mz80",
                    "-l",
                    "0x0000",
                    "-pc",
                    f"{start:04x}",
                    "-end",
                    f"{done:04x}",
                    "-counter",
                    "2000000",
                    "-output",
                    str(memory),
                    str(source),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if executed.returncode:
                raise SystemExit((executed.stdout + executed.stderr).strip())
            ram = memory.read_bytes()
            actual = ram[result_address] if len(ram) > result_address else None
            if actual != expected:
                raise SystemExit(
                    f"target validator {label} returned {actual!r}, expected {expected}"
                )


HEADER_SECOND_FLAGS = installer_package.HEADER_SIZE + installer_package.ENTRY_SIZE + 14
HEADER_SECOND_OFFSET = installer_package.HEADER_SIZE + installer_package.ENTRY_SIZE + 8


def progress_schedule(entry_count: int) -> list[int]:
    """Return the rounded target for each real installer work unit."""

    interior = 8 * 8 - 10
    total = entry_count + 3
    return [
        interior
        if completed == total
        else (interior * completed + total // 2) // total
        for completed in range(1, total + 1)
    ]


def progress_schedule_gate() -> None:
    """Keep the host contract aligned with the runtime's dynamic schedule."""

    expected_schedules = {
        1: [14, 27, 41, 54],
        3: [9, 18, 27, 36, 45, 54],
        15: list(range(3, 55, 3)),
    }
    for entry_count in (1, 3, 15):
        targets = progress_schedule(entry_count)
        if len(targets) != entry_count + 3:
            raise SystemExit(
                f"progress schedule has filler/missing units for N={entry_count}"
            )
        if targets != expected_schedules[entry_count]:
            raise SystemExit(
                f"progress schedule is not proportional for N={entry_count}: {targets!r}"
            )
        if any(current <= previous for previous, current in zip(targets, targets[1:])):
            raise SystemExit(f"progress schedule regresses for N={entry_count}: {targets!r}")
        if targets[-1] != 8 * 8 - 10:
            raise SystemExit(f"progress schedule does not finish full for N={entry_count}")


def main() -> int:
    text = "\n".join(path.read_text(encoding="ascii") for path in (SOURCE,) + MODULES)
    for forbidden in ("DEMOAPP1", "SJPK", "SJVR", "CLEAR42", "boot.zx", "/CFG"):
        if forbidden in text:
            raise SystemExit(f"product/full-screen/reserved string leaked: {forbidden}")
    if "$3F6F" in text or "CURRENT_MOUNTPOINT" in text:
        raise SystemExit(
            "installer must select its source slot, not inherit the global one"
        )
    for contract in (
        "defc RESERVEPAGE = $3E9F",
        "defc FREEPAGE = $3EA2",
        "defc SRAM_WINDOW = $1000",
        "call sram_reserve",
        "call sram_release",
        # RESERVEPAGE consumes A as the owner tag it writes into the ROM
        # allocation table, where zero means "free".
        "ld a,SRAM_OWNER_TAG",
        # The ROM keeps the displaced Page A on the Z80 stack between the pair,
        # so both halves must be reached by CALL from one frame.
        "call PUSHPAGEA",
        "call POPPAGEA",
    ):
        if contract not in text:
            raise SystemExit(f"installer SRAM contract is missing: {contract}")
    for forbidden in ("jp PUSHPAGEA", "jp POPPAGEA", "SRAM_FIRST_PAGE"):
        if forbidden in text:
            raise SystemExit(f"installer SRAM contract is violated: {forbidden}")
    owner = re.search(r"defc SRAM_OWNER_TAG\s*=\s*(\S+)", text)
    if owner is None or owner.group(1) in ("0", "$00", "'\0'"):
        raise SystemExit("the SRAM owner tag must be a non-zero byte")
    assembler = shutil.which("z88dk-z80asm")
    if assembler is None:
        raise SystemExit("z88dk-z80asm not found")
    with tempfile.TemporaryDirectory(prefix="spxi-installer-") as work:
        result = subprocess.run(
            [assembler, "-b", "-m", "-s", f"-O{work}", "-oinstaller", str(SOURCE)],
            cwd=work,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            raise SystemExit((result.stdout + result.stderr).strip())
        binary = Path(work) / "installer_code_user.bin"
        if not binary.is_file() or binary.stat().st_size < 256:
            raise SystemExit("installer artifact is missing or implausibly small")
        size = binary.stat().st_size
        capacity = installer_package.copy_buffer_for_package(0) - 0x6000
        if size > capacity:
            raise SystemExit(
                f"installer artifact exceeds {capacity}-byte staging capacity: {size}"
            )
        map_text = (Path(work) / "installer.map").read_text(encoding="utf-8")
        package_path = map_symbol(map_text, "INSTALL_PACKAGE_PATH")
        temp_path = map_symbol(map_text, "INSTALL_TEMP_PATH")
        replace_path = map_symbol(map_text, "INSTALL_REPLACE_PATH")
        data_tail = map_symbol(map_text, "__data_user_tail")
        copy_buffer = map_symbol(map_text, "COPY_BUFFER")
        copy_primary_size = map_symbol(map_text, "COPY_PRIMARY_SIZE")
        copy_spill_size = map_symbol(map_text, "COPY_SPILL_SIZE")
        if "bar_targets" in text or "bar_targets" in map_text:
            raise SystemExit("installer still exposes the fixed bar_targets contract")
        if package_path < 0x4000 or temp_path < 0x4000 or replace_path < 0x4000:
            raise SystemExit(
                "installer paths must live in Spectrum RAM "
                f"(${package_path:04X}, ${temp_path:04X}, ${replace_path:04X})"
            )
        if data_tail > copy_buffer:
            raise SystemExit(
                f"installer image ${data_tail:04X} overlaps COPY_BUFFER ${copy_buffer:04X}"
            )
        expected_geometry = (
            installer_package.copy_buffer_for_package(0),
            installer_package.primary_size_for_package(0),
            installer_package.SRAM_STAGING_SIZE,
        )
        actual_geometry = (
            copy_buffer,
            copy_primary_size,
            copy_spill_size,
        )
        if actual_geometry != expected_geometry:
            raise SystemExit(
                "installer runtime staging geometry differs from host package geometry: "
                f"{actual_geometry!r} != {expected_geometry!r}"
            )
    progress_schedule_gate()
    target_validator_gate(assembler)
    counts = ", ".join(
        f"{path.name}={len(path.read_text(encoding='ascii').splitlines())} lines"
        for path in (SOURCE,) + MODULES
    )
    print(f"SPXI installer static/artifact check: PASS ({size} bytes; {counts})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
