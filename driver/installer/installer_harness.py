"""Host harness that runs a real SPXI installer image against a mock ROM.

`harness_rom.asm` reproduces the documented jump table, trampolines and mount
sysvars at their real addresses. This module assembles it, patches an emulated
VFS into the low 16K, drops an unmodified installer binary at $6000 and runs the
whole thing under `z88dk-ticks` with the ZX Next memory model, whose extra 8K
pages back the cartridge SRAM pages and the files a paging run creates. The
journal it returns records every ROM call with its registers, the current mount
point, the path bytes at HL and the ROM result, so a test can assert that the
installer reaches `OPEN <PACKAGE>` with the right ABI instead of inferring it
from the source.

Only the emulated ROM is scaffolding: the installer bytes are the candidate's.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent

MOCK_SOURCE = ROOT / "harness_rom.asm"

FILE_TABLE = 0x5D00
FILE_STRIDE = 32
FILE_MAX = 8
PRELOAD_BASE = 0x2400
PRELOAD_END = 0x2C00
HEAP_BASE = 0x2C00
CUR_SLOT = 0x3F6F
MOUNT_FLAGS = 0x3F97
INSTALLER_ADDR = 0x6000
LOG_BASE = 0x1000
LOG_END = 0x2400
# A paging run creates only paged files, so its journal takes the heap.
LOG_PAGED_BASE = 0x2C00
LOG_PAGED_END = 0x3E00
LOG_STRIDE = 48
# The mock owns $1000..$1FFF as the live Page A window.
PAGE_WINDOW = 0x1000
PAGE_SIZE = 0x1000
PAGE_FIRST = 0xC1
PAGE_COUNT = 25
FLAG_PAGED = 0x40
# Each paged file owns twelve 8K Next pages.
PAGED_FILE_LIMIT = 12 * 0x2000

CALL_NAMES = {
    1: "OPENDIR",
    2: "OPEN",
    3: "UNLINK",
    4: "MKDIR",
    5: "CHMOD",
    6: "READ",
    7: "WRITE",
    8: "LSEEK",
    9: "VCLOSE",
    10: "READDIR",
    11: "CLOSEDIR",
    12: "SETMOUNTPOINT",
    13: "UNSUPPORTED",
    14: "RENAME",
    15: "TRAPOFF",
    16: "SPECTRANEXT",
    17: "GETCWD",
}


class HarnessError(RuntimeError):
    """The harness could not assemble, run or decode a candidate."""


@dataclass
class MockFile:
    name: str
    slot: int
    data: bytes = b""
    directory: bool = False
    committed: bool = True
    capacity: int | None = None
    address: int | None = None
    # A sink keeps its preloaded readable image and records only the length and
    # CRC-16/CCITT of the byte stream written to it, so a candidate can be held
    # to files far larger than the 64K test image.
    sink: bool = False
    # Paging runs only: the file lives in Next pages with a 24-bit size. Its
    # preload is copied there at boot; its contents are not in the RAM dump.
    paged: bool = False
    written: int = 0
    crc: int = 0xFFFF
    size: int = 0


@dataclass
class Call:
    index: int
    name: str
    a: int
    bc: int
    de: int
    hl: int
    slot: int
    result: int
    out_a: int
    out_bc: int
    path: str
    # SPECTRANEXT operation 8 only: request bytes $80..$8A (offset s32, page,
    # page offset u16, length u32).
    request: bytes = b""

    @property
    def failed(self) -> bool:
        return self.result != 0


@dataclass
class Result:
    calls: list[Call]
    files: list[MockFile]
    result_bc: int
    result_hl: int
    page_fault: int = 0
    phase_fault: int = 0
    interrupt_fault: int = 0
    final_iff: int = 0
    mapped_pages: tuple[int, ...] = ()
    pages: bytes = b""
    foreign_pages: int = 0
    controller_temp: bool = False
    memory: bytes = field(repr=False, default=b"")

    @property
    def leaked_pages(self) -> list[int]:
        """Allocator slots still owned after the run, excluding the ROM's own
        and those another owner held before the candidate started."""
        return [
            PAGE_FIRST + index
            for index, owner in enumerate(self.pages)
            if owner and index > 1 + self.foreign_pages
        ]

    def first(self, name: str) -> Call | None:
        for call in self.calls:
            if call.name == name:
                return call
        return None

    def named(self, name: str) -> list[Call]:
        return [call for call in self.calls if call.name == name]

    def file(self, name: str, slot: int = 0) -> MockFile | None:
        for entry in self.files:
            if entry.name == name and entry.slot == slot:
                return entry
        return None

    def trace(self) -> str:
        lines = []
        for call in self.calls:
            lines.append(
                f"{call.index:3d} slot={call.slot} {call.name:<13} "
                f"A=${call.a:02X} BC=${call.bc:04X} DE=${call.de:04X} "
                f"HL=${call.hl:04X} -> {'ERR $%02X' % call.result if call.failed else 'OK'} "
                f"A=${call.out_a:02X} BC=${call.out_bc:04X} {call.path!r}"
            )
        return "\n".join(lines)


def _tool(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        raise HarnessError(f"{name} not found")
    return found


def _assemble_mock(work: Path) -> tuple[bytes, dict[str, int]]:
    assembler = _tool("z88dk-z80asm")
    shutil.copy2(MOCK_SOURCE, work / MOCK_SOURCE.name)
    completed = subprocess.run(
        [
            assembler,
            "-mz80n",
            "-b",
            "-m",
            f"-O{work}",
            "-oharness",
            str(work / MOCK_SOURCE.name),
        ],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode:
        raise HarnessError((completed.stdout + completed.stderr).strip())
    binary = (work / "harness_code_user.bin").read_bytes()
    map_text = (work / "harness.map").read_text(encoding="utf-8")
    symbols = {
        match.group(1): int(match.group(2), 16)
        for match in re.finditer(
            r"^(\w+)\s*=\s*\$([0-9A-Fa-f]+)\b", map_text, re.MULTILINE
        )
    }
    return binary, symbols


def _pack_files(image: bytearray, files: list[MockFile]) -> None:
    if len(files) > FILE_MAX:
        raise HarnessError("too many preloaded files for the mock table")
    cursor = PRELOAD_BASE
    for index, entry in enumerate(files):
        capacity = entry.capacity or max(len(entry.data), 1)
        # A candidate package is larger than the mock's low-memory heap. Placing
        # it at the installer's own staging buffer makes the ROM read a
        # self-copy, so a real artifact can still be validated end to end.
        where = entry.address if entry.address is not None else cursor
        if entry.address is None and cursor + capacity > PRELOAD_END:
            raise HarnessError("preloaded file data does not fit below the mock heap")
        base = FILE_TABLE + index * FILE_STRIDE
        name = entry.name.encode("ascii")
        if len(name) > 23:
            raise HarnessError(f"mock file name too long: {entry.name}")
        image[base : base + 24] = name.ljust(24, b"\0")
        image[base + 24] = entry.slot
        flags = 1
        if entry.committed:
            flags |= 2
        if entry.directory:
            flags |= 4
            if not entry.committed:
                flags |= 8
        if entry.sink:
            flags |= 0x20
        if entry.paged:
            if entry.sink or entry.directory:
                raise HarnessError("a paged mock file is neither a sink nor a directory")
            flags |= FLAG_PAGED
            capacity = 0  # bytes 28/29 carry the 24-bit size's high byte
        if len(entry.data) > 0xFFFF:
            raise HarnessError("preloaded mock files are limited to 64K")
        image[base + 25] = flags
        image[base + 26] = len(entry.data) & 0xFF
        image[base + 27] = len(entry.data) >> 8
        image[base + 28] = capacity & 0xFF
        image[base + 29] = capacity >> 8
        image[base + 30] = where & 0xFF
        image[base + 31] = where >> 8
        image[where : where + len(entry.data)] = entry.data
        if entry.address is None:
            cursor += capacity


def _decode_files(
    memory: bytes, count: int, crc_base: int, written_base: int
) -> list[MockFile]:
    files: list[MockFile] = []
    for index in range(count):
        base = FILE_TABLE + index * FILE_STRIDE
        raw = memory[base : base + 24]
        name = raw.split(b"\0", 1)[0].decode("ascii", "replace")
        flags = memory[base + 25]
        size = memory[base + 26] | (memory[base + 27] << 8)
        data_ptr = memory[base + 30] | (memory[base + 31] << 8)
        if flags & FLAG_PAGED:
            size |= memory[base + 28] << 16
            data = b""
        else:
            data = bytes(memory[data_ptr : data_ptr + size])
        files.append(
            MockFile(
                name=name,
                slot=memory[base + 24],
                data=data,
                directory=bool(flags & 4),
                committed=bool(flags & 2),
                sink=bool(flags & 0x20),
                paged=bool(flags & FLAG_PAGED),
                size=size,
                written=int.from_bytes(
                    memory[written_base + index * 3 : written_base + index * 3 + 3],
                    "little",
                ),
                crc=memory[crc_base + index * 2]
                | (memory[crc_base + index * 2 + 1] << 8),
            )
        )
        if not flags & 1:
            files[-1].name = f"(unlinked){name}"
    return files


def _decode_log(memory: bytes, log_ptr: int, paging: bool) -> list[Call]:
    calls: list[Call] = []
    cursor = LOG_PAGED_BASE if paging else LOG_BASE
    end = LOG_PAGED_END if paging else LOG_END
    index = 0
    while cursor + LOG_STRIDE <= min(log_ptr, end):
        record = memory[cursor : cursor + LOG_STRIDE]
        path = record[12:36].split(b"\0", 1)[0]
        calls.append(
            Call(
                index=index,
                name=CALL_NAMES.get(record[0], f"ID{record[0]}"),
                a=record[1],
                bc=record[2] | (record[3] << 8),
                de=record[4] | (record[5] << 8),
                hl=record[6] | (record[7] << 8),
                slot=record[8],
                result=record[9],
                out_a=record[36],
                out_bc=record[10] | (record[11] << 8),
                path=path.decode("ascii", "replace"),
                request=bytes(record[37:48]) if record[0] == 16 and record[1] == 8 else b"",
            )
        )
        cursor += LOG_STRIDE
        index += 1
    return calls


def run_installer(
    installer: bytes,
    files: list[MockFile],
    *,
    mounted: tuple[int, ...] = (0, 2),
    start_slot: int = 2,
    initial_screen: bytes | None = None,
    faults: dict[str, int] | None = None,
    paging: bool = False,
    interrupts_enabled: bool = False,
    foreign_pages: int = 0,
    firmware_14_page_a: int = 0,
    entry: int = INSTALLER_ADDR,
    cycles: int = 400_000_000,
) -> Result:
    """Run `installer` (a raw $6000 image) against the emulated ROM.

    A non-zero `firmware_14_page_a` models firmware 1.4: OPEN with O_TRUNC
    alone creates, and failing UNLINK/MKDIR/CHMOD/RENAME return that byte (the
    caller's page A) instead of errno.
    """

    emulator = _tool("z88dk-ticks")
    with tempfile.TemporaryDirectory(prefix="spxi-harness-") as raw_work:
        work = Path(raw_work)
        mock, symbols = _assemble_mock(work)
        image = bytearray(0x10000)
        image[: len(mock)] = mock
        if initial_screen is not None:
            if len(initial_screen) != 6912:
                raise HarnessError("initial SCR must be exactly 6912 bytes")
            image[0x4000:0x5B00] = initial_screen
        end = INSTALLER_ADDR + len(installer)
        if end > 0x10000:
            raise HarnessError("installer image does not fit in RAM")
        image[INSTALLER_ADDR:end] = installer
        _pack_files(image, files)
        if not INSTALLER_ADDR <= entry < end:
            raise HarnessError("the entry point lies outside the loaded image")
        operand = symbols["harness_entry_call"] + 1
        image[operand : operand + 2] = entry.to_bytes(2, "little")
        crc_base = symbols["harness_file_crc"]
        for index in range(len(files)):
            image[crc_base + index * 2] = 0xFF
            image[crc_base + index * 2 + 1] = 0xFF
        image[symbols["harness_file_count"]] = len(files)
        image[CUR_SLOT] = start_slot
        image[symbols["harness_initial_iff"]] = int(interrupts_enabled)
        if not 0 <= firmware_14_page_a <= 0xFF:
            raise HarnessError("the firmware 1.4 page A must be one byte")
        image[symbols["harness_fw14_page_a"]] = firmware_14_page_a
        if paging:
            image[symbols["harness_paging_mode"]] = 1
            for entry in files:
                where = entry.address
                if where is None:
                    continue
                end = where + max(len(entry.data), entry.capacity or 1)
                if where < PAGE_WINDOW + PAGE_SIZE and end > PAGE_WINDOW:
                    raise HarnessError(
                        "a paging run must place every file outside the Page A window"
                    )
                if where < LOG_PAGED_END and end > LOG_PAGED_BASE:
                    raise HarnessError(
                        "a paging run must place every file outside its journal"
                    )
        elif any(entry.paged for entry in files):
            raise HarnessError("paged mock files need a paging run")
        if not 0 <= foreign_pages <= PAGE_COUNT - 2:
            raise HarnessError("foreign pages must leave the ROM's own two")
        page_table = symbols["harness_page_table"]
        for index in range(2, 2 + foreign_pages):
            image[page_table + index] = ord("R")
        for name, code in (faults or {}).items():
            symbol = f"harness_fault_{name}"
            if symbol not in symbols:
                raise HarnessError(f"unknown fault injection point: {name}")
            image[symbols[symbol]] = code or 1
        for slot in mounted:
            image[MOUNT_FLAGS + slot] = 1
        source = work / "image.bin"
        source.write_bytes(bytes(image))
        output = work / "out.bin"
        executed = subprocess.run(
            [
                emulator,
                "-mz80n",
                "-b",
                "zxn",
                "-l",
                "0x0000",
                "-pc",
                f"{symbols['harness_boot']:04x}",
                "-end",
                f"{symbols['harness_done']:04x}",
                "-counter",
                str(cycles),
                "-output",
                str(output),
                str(source),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if executed.returncode:
            raise HarnessError((executed.stdout + executed.stderr).strip())
        memory = output.read_bytes()
        if memory[symbols["harness_completed"]] != 1:
            raise HarnessError(
                f"the candidate did not return within {cycles} cycles"
            )
        log_ptr = memory[symbols["harness_log_ptr"]] | (
            memory[symbols["harness_log_ptr"] + 1] << 8
        )
        return Result(
            calls=_decode_log(memory, log_ptr, paging),
            files=_decode_files(
                memory,
                memory[symbols["harness_file_count"]],
                symbols["harness_file_crc"],
                symbols["harness_file_written"],
            ),
            page_fault=memory[symbols["harness_page_fault"]],
            phase_fault=memory[symbols["harness_phase_fault"]],
            interrupt_fault=memory[symbols["harness_interrupt_fault"]],
            final_iff=memory[symbols["harness_final_iff"]],
            mapped_pages=tuple(
                page
                for page in (
                    memory[symbols["harness_page_a"]],
                    memory[symbols["harness_page_live"]],
                )
                if page
            ),
            pages=bytes(memory[page_table : page_table + PAGE_COUNT]),
            foreign_pages=foreign_pages,
            controller_temp=bool(
                memory[symbols["harness_ctl_file"]]
                | memory[symbols["harness_ctl_file"] + 1]
            ),
            result_bc=memory[symbols["harness_result_bc"]]
            | (memory[symbols["harness_result_bc"] + 1] << 8),
            result_hl=memory[symbols["harness_result_hl"]]
            | (memory[symbols["harness_result_hl"] + 1] << 8),
            memory=memory,
        )


def _main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", help="raw installer image loaded at $6000")
    parser.add_argument("--package", help="package file served from the source slot")
    parser.add_argument("--package-name", default="PACKAGE.BIN")
    parser.add_argument("--slot", type=int, default=2)
    parser.add_argument("--truncate", type=int, default=0)
    args = parser.parse_args()

    files: list[MockFile] = []
    if args.package:
        data = Path(args.package).read_bytes()
        if args.truncate:
            data = data[: args.truncate]
        files.append(MockFile(args.package_name, args.slot, data))
    result = run_installer(
        Path(args.installer).read_bytes(), files, start_slot=args.slot
    )
    print(result.trace())
    print(f"USR result BC=${result.result_bc:04X} HL=${result.result_hl:04X}")
    for entry in result.files:
        print(
            f"file slot={entry.slot} {entry.name!r} {len(entry.data)} bytes "
            f"committed={entry.committed}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
