#!/usr/bin/env python3
"""Build and inspect table-driven Spectranext installer packages (SPXI v2).

An SPXI package is the one file the installer fetches from the network. The
installer stages it whole in ROM-reserved cartridge SRAM pages, checks its
CRC, validates every table record and block header, and only then touches the
local XFS mount. Each entry is a sequence of independently compressed ZX0
blocks, so one installed file may be larger than the Spectrum RAM left above
the installer: every block expands in place into the fixed output window.

Layout (all integers little-endian):

    header   12 bytes  "SPXI", format 2, entry count, header size u16,
                       product version (3 bytes), reserved 0
    table    count x 32-byte records
             +0  role (4 printable ASCII bytes)
             +4  raw size u24
             +7  block count u8
             +8  CRC-16/CCITT-FALSE of the raw bytes
             +10 reserved, 4 zero bytes
             +14 flags (bit 0 version marker, bit 1 local launcher)
             +15 name length, +16 NUL-padded name
    payload  every entry's blocks, in table order, back to back
             block = raw size u16, packed size u16, in-place delta u16,
                     classic ZX0 stream
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable


MAGIC = b"SPXI"
FORMAT_VERSION = 2
HEADER_SIZE = 12
ENTRY_SIZE = 32
BLOCK_HEADER_SIZE = 6
MAX_ENTRIES = 15
MAX_NAME = 15
MAX_BLOCKS = 255
MAX_RAW_SIZE = 0xFFFFFF

# Installer RAM map. driver/installer/installer_runtime.asm binds the same
# values and tools/build_installer.py checks the assembled symbols against them.
INSTALLER_ADDR = 0x6000
WORK_BASE = 0x7000  # the installer image must end at or below this address
TABLE_BUFFER = WORK_BASE  # header plus table copy, at most 492 bytes
TABLE_CAPACITY = 0x200
CRC_TABLE = TABLE_BUFFER + TABLE_CAPACITY  # two 256-byte pages
OUT_BASE = CRC_TABLE + 0x200  # fetch bounce buffer, then block output window
BLOCK_CAPACITY = 0x10000 - OUT_BASE
# ZX0 offsets reach at most 32,640 bytes back, so larger blocks cannot compress
# better; this bound also leaves the in-place delta ample room in the window.
BLOCK_RAW_MAX = 0x8000

# Staging lives only in cartridge SRAM pages obtained from RESERVEPAGE. The
# allocator hands out pages $C3..$D9; $C1/$C2 are the ROM's own.
SRAM_PAGE_SIZE = 0x1000
SRAM_MAX_PAGES = 23
MAX_PACKAGE_SIZE = SRAM_PAGE_SIZE * SRAM_MAX_PAGES
VERSION_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?(?:-[-A-Za-z0-9.]+)?$")

FLAG_VERSION = 0x01
FLAG_LAUNCHER = 0x02
RESERVED_FILENAMES = frozenset({"boot.zx", "spxi.tmp"})

if HEADER_SIZE + MAX_ENTRIES * ENTRY_SIZE > TABLE_CAPACITY:
    raise AssertionError("SPXI table does not fit the installer table buffer")
if BLOCK_RAW_MAX >= BLOCK_CAPACITY:
    raise AssertionError("SPXI blocks leave no room for the in-place delta")


def sram_pages(package_size: int) -> int:
    """Cartridge SRAM pages the installer reserves to stage a package."""

    return (package_size + SRAM_PAGE_SIZE - 1) // SRAM_PAGE_SIZE


class PackageError(ValueError):
    """Invalid manifest input, compressor output, or SPXI package."""


@dataclass(frozen=True)
class InputEntry:
    role: str
    name: str
    data: bytes
    flags: int = 0


@dataclass(frozen=True)
class PackedBlock:
    raw_size: int
    packed: bytes
    delta: int


@dataclass(frozen=True)
class PackedEntry:
    role: bytes
    name: str
    raw: bytes
    blocks: tuple[PackedBlock, ...]
    offset: int
    stored_size: int
    crc: int
    flags: int


@dataclass(frozen=True)
class DecodedEntry:
    role: str
    name: str
    data: bytes
    offset: int
    stored_size: int
    raw_size: int
    block_count: int
    flags: int


class _ZX0Reader:
    """Classic ZX0 v1 bit reader over an input buffer.

    With `output_pos` set, the input sits in the same buffer as the output
    (in-place expansion) and every input read asserts that the output has not
    yet overwritten that byte.
    """

    def __init__(self, memory: bytearray | bytes, start: int, end: int) -> None:
        self.memory = memory
        self.pos = start
        self.end = end
        self.bit_mask = 0
        self.bit_value = 0
        self.backtrack = False
        self.last_byte = 0
        self.output_pos: int | None = None

    def read_byte(self) -> int:
        if self.pos >= self.end:
            raise PackageError("truncated ZX0 stream")
        if self.output_pos is not None and self.output_pos > self.pos:
            raise PackageError("ZX0 output overran unread in-place input")
        self.last_byte = self.memory[self.pos]
        self.pos += 1
        return self.last_byte

    def read_bit(self) -> int:
        if self.backtrack:
            self.backtrack = False
            return self.last_byte & 1
        self.bit_mask >>= 1
        if self.bit_mask == 0:
            self.bit_mask = 0x80
            self.bit_value = self.read_byte()
        return 1 if self.bit_value & self.bit_mask else 0

    def read_elias(self) -> int:
        value = 1
        while self.read_bit() == 0:
            value = (value << 1) | self.read_bit()
        return value


def _decode_zx0(
    reader: _ZX0Reader, memory: bytearray, out_start: int, out_limit: int
) -> int:
    """Decode into memory[out_start:]; return the output end address."""

    out = out_start

    def put(value: int) -> None:
        nonlocal out
        if out >= out_limit:
            raise PackageError("ZX0 output exceeds its window")
        if out == len(memory):
            memory.append(value)
        else:
            memory[out] = value
        out += 1
        if reader.output_pos is not None:
            reader.output_pos = out

    last_offset = 1
    while True:
        for _ in range(reader.read_elias()):
            put(reader.read_byte())
        if reader.read_bit() == 0:
            length = reader.read_elias()
            if last_offset > out - out_start:
                raise PackageError("ZX0 last offset precedes output")
            for _ in range(length):
                put(memory[out - last_offset])
            if reader.read_bit() == 0:
                continue
        while True:
            last_offset = reader.read_elias()
            if last_offset == 256:
                if reader.pos != reader.end:
                    raise PackageError("trailing bytes after ZX0 stream")
                return out
            last_offset = last_offset * 128 - (reader.read_byte() >> 1)
            if last_offset <= 0 or last_offset > out - out_start:
                raise PackageError("ZX0 new offset precedes output")
            reader.backtrack = True
            for _ in range(reader.read_elias() + 1):
                put(memory[out - last_offset])
            if reader.read_bit() == 0:
                break


def decompress_zx0(data: bytes) -> bytes:
    """Decode one complete classic ZX0 v1 stream."""

    if not data:
        raise PackageError("empty ZX0 stream")
    output = bytearray()
    _decode_zx0(_ZX0Reader(data, 0, len(data)), output, 0, MAX_RAW_SIZE + 1)
    return bytes(output)


def expand_in_place(packed: bytes, raw_size: int) -> bytes:
    """Replay the installer's in-place expansion of one block.

    The packed stream ends at $FFFF and expands to OUT_BASE, exactly as the
    Z80 runtime lays it out. The decode fails if the output would overwrite a
    packed byte before it is read, independently of the compressor's delta.
    """

    if not packed or len(packed) > BLOCK_CAPACITY:
        raise PackageError("packed block does not fit the output window")
    memory = bytearray(0x10000)
    start = 0x10000 - len(packed)
    memory[start:] = packed
    reader = _ZX0Reader(memory, start, 0x10000)
    reader.output_pos = OUT_BASE
    end = _decode_zx0(reader, memory, OUT_BASE, 0x10000)
    if end - OUT_BASE != raw_size:
        raise PackageError("ZX0 block size mismatch")
    return bytes(memory[OUT_BASE:end])


def crc16_ccitt(data: bytes, value: int = 0xFFFF) -> int:
    for byte in data:
        value ^= byte << 8
        for _ in range(8):
            value = (
                ((value << 1) ^ 0x1021) & 0xFFFF
                if value & 0x8000
                else (value << 1) & 0xFFFF
            )
    return value


def parse_version(value: str) -> tuple[int, int, int]:
    match = VERSION_RE.fullmatch(value)
    if match is None:
        raise PackageError(f"unsupported product version: {value!r}")
    fields = tuple(int(part or 0) for part in match.groups())
    if any(part > 255 for part in fields):
        raise PackageError("version components must fit one byte")
    return fields  # type: ignore[return-value]


def validate_name(name: str) -> bytes:
    if not isinstance(name, str):
        raise PackageError("installed filename must be a string")
    try:
        encoded = name.encode("ascii")
    except UnicodeEncodeError as error:
        raise PackageError(f"installed filename is not ASCII: {name!r}") from error
    if not 1 <= len(encoded) <= MAX_NAME:
        raise PackageError(f"installed filename must be 1..{MAX_NAME} bytes: {name!r}")
    if any(byte <= 0x20 or byte > 0x7E for byte in encoded):
        raise PackageError(f"unsafe installed filename: {name!r}")
    folded = name.casefold()
    if any(char in name for char in '/\\:"') or folded in RESERVED_FILENAMES:
        raise PackageError(f"forbidden installed filename: {name!r}")
    return encoded


def validate_role(role: str) -> bytes:
    if not isinstance(role, str):
        raise PackageError("role must be a string")
    try:
        encoded = role.encode("ascii")
    except UnicodeEncodeError as error:
        raise PackageError(f"role is not ASCII: {role!r}") from error
    if len(encoded) != 4 or any(not (0x21 <= byte <= 0x7E) for byte in encoded):
        raise PackageError(f"role must be four printable ASCII bytes: {role!r}")
    return encoded


def _compress_zx0(executable: str, data: bytes, label: str) -> tuple[bytes, int]:
    with tempfile.TemporaryDirectory(prefix="spxi-zx0-") as raw_temp:
        work = Path(raw_temp)
        source = work / "source.bin"
        packed_path = work / "source.zx0"
        source.write_bytes(data)
        try:
            result = subprocess.run(
                (executable, "-f", str(source), str(packed_path)),
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
            )
        except OSError as error:
            raise PackageError(
                f"cannot execute ZX0 compressor {executable!r}: {error}"
            ) from error
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise PackageError(f"ZX0 failed for {label}: {detail}")
        match = re.search(r"\(delta\s+(\d+)\)", result.stdout + result.stderr)
        if match is None:
            raise PackageError(f"ZX0 did not report in-place delta for {label}")
        packed = packed_path.read_bytes()
        if decompress_zx0(packed) != data:
            raise PackageError(f"ZX0 round-trip mismatch for {label}")
        return packed, int(match.group(1))


Compressor = Callable[[bytes, str], tuple[bytes, int]]


def _pack_blocks(
    data: bytes, label: str, compress: Compressor, block_raw_max: int
) -> tuple[PackedBlock, ...]:
    blocks: list[PackedBlock] = []
    for start in range(0, len(data), block_raw_max):
        chunk = data[start : start + block_raw_max]
        block_label = f"{label} block {len(blocks)}"
        packed, delta = compress(chunk, block_label)
        if not packed or len(packed) > BLOCK_CAPACITY or not 0 <= delta <= 0xFFFF:
            raise PackageError(f"compressed {block_label} is outside target bounds")
        if len(chunk) + delta > BLOCK_CAPACITY:
            raise PackageError(f"{block_label} cannot expand in place")
        if expand_in_place(packed, len(chunk)) != chunk:
            raise PackageError(f"{block_label} does not survive in-place expansion")
        blocks.append(PackedBlock(len(chunk), packed, delta))
    if not 1 <= len(blocks) <= MAX_BLOCKS:
        raise PackageError(f"{label} needs 1..{MAX_BLOCKS} blocks")
    return tuple(blocks)


def _block_bytes(block: PackedBlock) -> bytes:
    return (
        block.raw_size.to_bytes(2, "little")
        + len(block.packed).to_bytes(2, "little")
        + block.delta.to_bytes(2, "little")
        + block.packed
    )


def build_package(
    entries: Iterable[InputEntry],
    version: tuple[int, int, int],
    zx0: str = "z88dk-zx0",
    compressor: Compressor | None = None,
    *,
    block_raw_max: int = BLOCK_RAW_MAX,
) -> tuple[bytes, tuple[PackedEntry, ...]]:
    source_entries = tuple(entries)
    if not 1 <= len(source_entries) <= MAX_ENTRIES:
        raise PackageError(f"package needs 1..{MAX_ENTRIES} entries")
    if any(not 0 <= part <= 255 for part in version):
        raise PackageError("version components must fit one byte")
    if not 1 <= block_raw_max <= BLOCK_RAW_MAX:
        raise PackageError(f"block size must be 1..{BLOCK_RAW_MAX} bytes")
    if compressor is None:

        def compress(data: bytes, label: str) -> tuple[bytes, int]:
            return _compress_zx0(zx0, data, label)

    else:
        compress = compressor

    names: set[str] = set()
    version_count = 0
    launcher_count = 0
    packed_entries: list[PackedEntry] = []
    offset = HEADER_SIZE + ENTRY_SIZE * len(source_entries)
    for item in source_entries:
        validate_name(item.name)
        folded = item.name.casefold()
        if folded in names:
            raise PackageError(f"duplicate installed filename: {item.name}")
        names.add(folded)
        if not item.data or len(item.data) > MAX_RAW_SIZE:
            raise PackageError(f"{item.name} is outside the 24-bit target range")
        if item.flags & ~(FLAG_VERSION | FLAG_LAUNCHER):
            raise PackageError(f"unknown entry flags for {item.name}")
        if item.flags & FLAG_VERSION and item.data != b"SPXV" + bytes(version):
            raise PackageError("version marker must match the SPXI header version")
        version_count += bool(item.flags & FLAG_VERSION)
        launcher_count += bool(item.flags & FLAG_LAUNCHER)
        blocks = _pack_blocks(item.data, item.name, compress, block_raw_max)
        stored = sum(BLOCK_HEADER_SIZE + len(block.packed) for block in blocks)
        if offset + stored > MAX_PACKAGE_SIZE:
            raise PackageError(
                f"SPXI package exceeds {SRAM_MAX_PAGES} cartridge SRAM pages "
                f"({MAX_PACKAGE_SIZE} bytes)"
            )
        packed_entries.append(
            PackedEntry(
                role=validate_role(item.role),
                name=item.name,
                raw=item.data,
                blocks=blocks,
                offset=offset,
                stored_size=stored,
                crc=crc16_ccitt(item.data),
                flags=item.flags,
            )
        )
        offset += stored

    if version_count != 1:
        raise PackageError("package needs exactly one version marker")
    if not source_entries[-1].flags & FLAG_VERSION:
        raise PackageError("version marker must be the final package entry")
    if launcher_count != 1:
        raise PackageError("package needs exactly one local launcher")

    header = bytearray(MAGIC)
    header.extend((FORMAT_VERSION, len(packed_entries)))
    header.extend(
        (HEADER_SIZE + ENTRY_SIZE * len(packed_entries)).to_bytes(2, "little")
    )
    header.extend((*version, 0))
    for entry in packed_entries:
        name = entry.name.encode("ascii")
        header.extend(entry.role)
        header.extend(len(entry.raw).to_bytes(3, "little"))
        header.append(len(entry.blocks))
        header.extend(entry.crc.to_bytes(2, "little"))
        header.extend(bytes(4))
        header.extend((entry.flags, len(name)))
        header.extend(name.ljust(16, b"\0"))
    package = bytes(header) + b"".join(
        _block_bytes(block) for entry in packed_entries for block in entry.blocks
    )
    validate_package(package)
    return package, tuple(packed_entries)


def decode_package(package: bytes) -> tuple[DecodedEntry, ...]:
    """Decode and check a package exactly as strictly as the Z80 runtime."""

    if len(package) > MAX_PACKAGE_SIZE:
        raise PackageError("SPXI package exceeds cartridge SRAM staging")
    if len(package) < HEADER_SIZE or package[:4] != MAGIC:
        raise PackageError("SPXI magic mismatch")
    if package[4] != FORMAT_VERSION or package[11] != 0:
        raise PackageError("unsupported SPXI header")
    count = package[5]
    if not 1 <= count <= MAX_ENTRIES:
        raise PackageError("invalid SPXI entry count")
    header_size = int.from_bytes(package[6:8], "little")
    if header_size != HEADER_SIZE + ENTRY_SIZE * count or header_size > len(package):
        raise PackageError("invalid SPXI header size")
    seen: set[str] = set()
    cursor = header_size
    result: list[DecodedEntry] = []
    version_count = launcher_count = 0
    for index in range(count):
        start = HEADER_SIZE + index * ENTRY_SIZE
        record = package[start : start + ENTRY_SIZE]
        try:
            role = record[:4].decode("ascii", errors="strict")
            validate_role(role)
        except UnicodeDecodeError as error:
            raise PackageError("invalid SPXI role") from error
        raw_size = int.from_bytes(record[4:7], "little")
        block_count = record[7]
        flags = record[14]
        name_len = record[15]
        if not raw_size or not block_count or any(record[10:14]):
            raise PackageError("invalid SPXI entry bounds")
        if flags & ~(FLAG_VERSION | FLAG_LAUNCHER):
            raise PackageError("invalid SPXI entry flags")
        if flags & FLAG_VERSION and index != count - 1:
            raise PackageError("SPXI version marker must be the final entry")
        if not 1 <= name_len <= MAX_NAME or any(record[16 + name_len : 32]):
            raise PackageError("invalid SPXI entry name")
        try:
            name = record[16 : 16 + name_len].decode("ascii", errors="strict")
        except UnicodeDecodeError as error:
            raise PackageError("invalid SPXI entry name") from error
        validate_name(name)
        if name.casefold() in seen:
            raise PackageError("duplicate SPXI entry name")
        seen.add(name.casefold())
        entry_start = cursor
        restored = bytearray()
        for _ in range(block_count):
            if cursor + BLOCK_HEADER_SIZE > len(package):
                raise PackageError("invalid SPXI payload layout")
            block_raw = int.from_bytes(package[cursor : cursor + 2], "little")
            block_packed = int.from_bytes(package[cursor + 2 : cursor + 4], "little")
            delta = int.from_bytes(package[cursor + 4 : cursor + 6], "little")
            cursor += BLOCK_HEADER_SIZE
            if (
                not block_raw
                or not block_packed
                or block_raw + delta > BLOCK_CAPACITY
                or block_packed > BLOCK_CAPACITY
                or cursor + block_packed > len(package)
            ):
                raise PackageError("invalid SPXI payload layout")
            restored += expand_in_place(
                package[cursor : cursor + block_packed], block_raw
            )
            cursor += block_packed
        if len(restored) != raw_size or crc16_ccitt(restored) != int.from_bytes(
            record[8:10], "little"
        ):
            raise PackageError("SPXI entry integrity mismatch")
        if flags & FLAG_VERSION and bytes(restored) != b"SPXV" + package[8:11]:
            raise PackageError("SPXI version marker mismatch")
        version_count += bool(flags & FLAG_VERSION)
        launcher_count += bool(flags & FLAG_LAUNCHER)
        result.append(
            DecodedEntry(
                role,
                name,
                bytes(restored),
                entry_start,
                cursor - entry_start,
                raw_size,
                block_count,
                flags,
            )
        )
    if cursor != len(package):
        raise PackageError("trailing SPXI package bytes")
    if version_count != 1 or launcher_count != 1:
        raise PackageError("SPXI role cardinality mismatch")
    return tuple(result)


def validate_package(package: bytes) -> tuple[dict[str, int], ...]:
    return tuple(
        {
            "offset": entry.offset,
            "stored_size": entry.stored_size,
            "raw_size": entry.raw_size,
            "blocks": entry.block_count,
            "flags": entry.flags,
        }
        for entry in decode_package(package)
    )
