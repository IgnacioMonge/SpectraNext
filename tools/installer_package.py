#!/usr/bin/env python3
"""Build and inspect compact table-driven Spectranext installer packages."""

from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable


MAGIC = b"SPXI"
FORMAT_VERSION = 1
HEADER_SIZE = 12
ENTRY_SIZE = 32
MAX_ENTRIES = 15
MAX_NAME = 15
COPY_BUFFER = 0x6C00
COMPACT_COPY_BUFFER = 0x6B20
PRIMARY_PACKAGE_SIZE = 0x10000 - COMPACT_COPY_BUFFER
SPLIT_PRIMARY_PACKAGE_SIZE = 0x10000 - COPY_BUFFER
SCREEN_STAGING_BASE = 0x4000
SCREEN_BITMAP_END = 0x5800
SCREEN_STAGING_END = 0x5B00
SCREEN_STAGING_SIZE = SCREEN_STAGING_END - SCREEN_STAGING_BASE
SCREEN_SPILL_SIZE = SCREEN_BITMAP_END - SCREEN_STAGING_BASE
MAX_PACKAGE_SIZE = SPLIT_PRIMARY_PACKAGE_SIZE + SCREEN_SPILL_SIZE
VERSION_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?(?:-[-A-Za-z0-9.]+)?$")

FLAG_VERSION = 0x01
FLAG_LAUNCHER = 0x02


def copy_buffer_for_package(package_size: int) -> int:
    return (
        COMPACT_COPY_BUFFER
        if package_size <= PRIMARY_PACKAGE_SIZE
        else COPY_BUFFER
    )


def primary_size_for_package(package_size: int) -> int:
    return (
        PRIMARY_PACKAGE_SIZE
        if package_size <= PRIMARY_PACKAGE_SIZE
        else SPLIT_PRIMARY_PACKAGE_SIZE
    )


def screen_spill_size(package_size: int) -> int:
    """Return the screen prefix overwritten by split package staging."""
    return (
        0
        if package_size <= PRIMARY_PACKAGE_SIZE
        else package_size - SPLIT_PRIMARY_PACKAGE_SIZE
    )


class PackageError(ValueError):
    """Invalid manifest input, compressor output, or SPXI package."""


def validate_split_staging(
    package_size: int, packed_screen_size: int, resident_screen_size: int = 0
) -> None:
    """Reject split packages whose spill leaves no room for the screen backup."""
    if package_size <= PRIMARY_PACKAGE_SIZE:
        return
    if not 0 <= resident_screen_size <= packed_screen_size:
        raise PackageError("invalid resident loading-screen backup size")
    spill_size = screen_spill_size(package_size)
    backup_capacity = SCREEN_STAGING_SIZE - spill_size + resident_screen_size
    if packed_screen_size <= 0 or packed_screen_size > backup_capacity:
        maximum = min(
            MAX_PACKAGE_SIZE,
            SPLIT_PRIMARY_PACKAGE_SIZE
            + max(0, SCREEN_STAGING_SIZE - packed_screen_size),
        )
        raise PackageError(
            "package plus loading-screen backup exceeds screen staging RAM: "
            f"package={package_size}, packed_screen={packed_screen_size}, "
            f"maximum_package={maximum}"
        )


@dataclass(frozen=True)
class InputEntry:
    role: str
    name: str
    data: bytes
    flags: int = 0


@dataclass(frozen=True)
class PackedEntry:
    role: bytes
    name: str
    raw: bytes
    packed: bytes
    offset: int
    crc: int
    delta: int
    flags: int


@dataclass(frozen=True)
class DecodedEntry:
    role: str
    name: str
    data: bytes
    offset: int
    packed_size: int
    raw_size: int
    flags: int


class _ZX0Reader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0
        self.bit_mask = 0
        self.bit_value = 0
        self.backtrack = False
        self.last_byte = 0

    def read_byte(self) -> int:
        if self.pos >= len(self.data):
            raise PackageError("truncated ZX0 stream")
        self.last_byte = self.data[self.pos]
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


def decompress_zx0(data: bytes) -> bytes:
    """Decode one complete classic ZX0 v1 stream."""

    if not data:
        raise PackageError("empty ZX0 stream")
    reader = _ZX0Reader(data)
    output = bytearray()
    last_offset = 1
    while True:
        for _ in range(reader.read_elias()):
            output.append(reader.read_byte())
        if reader.read_bit() == 0:
            length = reader.read_elias()
            if last_offset > len(output):
                raise PackageError("ZX0 last offset precedes output")
            for _ in range(length):
                output.append(output[-last_offset])
            if reader.read_bit() == 0:
                continue
        while True:
            last_offset = reader.read_elias()
            if last_offset == 256:
                if reader.pos != len(data):
                    raise PackageError("trailing bytes after ZX0 stream")
                return bytes(output)
            last_offset = last_offset * 128 - (reader.read_byte() >> 1)
            if last_offset <= 0 or last_offset > len(output):
                raise PackageError("ZX0 new offset precedes output")
            reader.backtrack = True
            for _ in range(reader.read_elias() + 1):
                output.append(output[-last_offset])
            if reader.read_bit() == 0:
                break


def crc16_ccitt(data: bytes) -> int:
    value = 0xFFFF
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
    if any(char in name for char in '/\\:"') or name.casefold() == "boot.zx":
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


def build_package(
    entries: Iterable[InputEntry],
    version: tuple[int, int, int],
    zx0: str = "z88dk-zx0",
    compressor: Compressor | None = None,
) -> tuple[bytes, tuple[PackedEntry, ...]]:
    source_entries = tuple(entries)
    if not 1 <= len(source_entries) <= MAX_ENTRIES:
        raise PackageError(f"package needs 1..{MAX_ENTRIES} entries")
    if any(not 0 <= part <= 255 for part in version):
        raise PackageError("version components must fit one byte")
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
        if not item.data or len(item.data) > 0xFFFF:
            raise PackageError(f"{item.name} is outside the 16-bit target range")
        if item.flags & ~(FLAG_VERSION | FLAG_LAUNCHER):
            raise PackageError(f"unknown entry flags for {item.name}")
        if item.flags & FLAG_VERSION and item.data != b"SPXV" + bytes(version):
            raise PackageError("version marker must match the SPXI header version")
        version_count += bool(item.flags & FLAG_VERSION)
        launcher_count += bool(item.flags & FLAG_LAUNCHER)
        packed, delta = compress(item.data, item.name)
        if not packed or len(packed) > 0xFFFF or not 0 <= delta <= 0xFFFF:
            raise PackageError(f"compressed {item.name} is outside target bounds")
        source_start = 0x10000 - len(packed)
        destination_last = COPY_BUFFER + len(item.data) - 1
        if source_start < COPY_BUFFER:
            raise PackageError(f"packed {item.name} starts below staging RAM")
        if destination_last > 0xFFFF or 0xFFFF - destination_last < delta:
            raise PackageError(f"packed {item.name} cannot expand in place")
        if offset + len(packed) > MAX_PACKAGE_SIZE:
            raise PackageError("SPXI package exceeds the split staging window")
        packed_entries.append(
            PackedEntry(
                role=validate_role(item.role),
                name=item.name,
                raw=item.data,
                packed=packed,
                offset=offset,
                crc=crc16_ccitt(item.data),
                delta=delta,
                flags=item.flags,
            )
        )
        offset += len(packed)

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
        header.extend(len(entry.raw).to_bytes(2, "little"))
        header.extend(len(entry.packed).to_bytes(2, "little"))
        header.extend(entry.offset.to_bytes(2, "little"))
        header.extend(entry.crc.to_bytes(2, "little"))
        header.extend(entry.delta.to_bytes(2, "little"))
        header.extend((entry.flags, len(name)))
        header.extend(name.ljust(16, b"\0"))
    package = bytes(header) + b"".join(entry.packed for entry in packed_entries)
    validate_package(package)
    return package, tuple(packed_entries)


def decode_package(package: bytes) -> tuple[DecodedEntry, ...]:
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
    last_end = header_size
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
        raw_size = int.from_bytes(record[4:6], "little")
        packed_size = int.from_bytes(record[6:8], "little")
        offset = int.from_bytes(record[8:10], "little")
        flags = record[14]
        name_len = record[15]
        if not raw_size or not packed_size or flags & ~(FLAG_VERSION | FLAG_LAUNCHER):
            raise PackageError("invalid SPXI entry bounds or flags")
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
        if offset != last_end or offset + packed_size > len(package):
            raise PackageError("invalid SPXI payload layout")
        restored = decompress_zx0(package[offset : offset + packed_size])
        if len(restored) != raw_size or crc16_ccitt(restored) != int.from_bytes(
            record[10:12], "little"
        ):
            raise PackageError("SPXI entry integrity mismatch")
        if flags & FLAG_VERSION and restored != b"SPXV" + package[8:11]:
            raise PackageError("SPXI version marker mismatch")
        version_count += bool(flags & FLAG_VERSION)
        launcher_count += bool(flags & FLAG_LAUNCHER)
        last_end = offset + packed_size
        result.append(
            DecodedEntry(
                role,
                name,
                restored,
                offset,
                packed_size,
                raw_size,
                flags,
            )
        )
    if last_end != len(package):
        raise PackageError("trailing SPXI package bytes")
    if version_count != 1 or launcher_count != 1:
        raise PackageError("SPXI role cardinality mismatch")
    return tuple(result)


def validate_package(package: bytes) -> tuple[dict[str, int], ...]:
    return tuple(
        {
            "offset": entry.offset,
            "packed_size": entry.packed_size,
            "raw_size": entry.raw_size,
            "flags": entry.flags,
        }
        for entry in decode_package(package)
    )
