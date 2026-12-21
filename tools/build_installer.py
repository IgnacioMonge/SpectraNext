#!/usr/bin/env python3
"""Compile one product manifest into a publishable Spectranext installer."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

try:
    from tools import installer_package, package_resource, spectrum_screen
except ImportError:  # Direct execution from tools/.
    import installer_package  # type: ignore[no-redef]
    import package_resource  # type: ignore[no-redef]
    import spectrum_screen  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
INSTALLER_DIR = ROOT / "driver" / "installer"
INSTALLER_SOURCE = "spectranext_installer.asm"
INSTALLER_ADDR = 0x6000
SCREEN_ADDR = 0x4000
DIRECT_CODE_MIN_ADDR = INSTALLER_ADDR
STEM_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,7}$")
DEFAULT_INSTALL_IDENTITY = "PACKAGE 0.0.0"
MINIMUM_FIRMWARE = "0.9-6fc153a3"
# Build identities in docs/status.md and docs/sources.md. Physical verdicts are separate.
KNOWN_FIRMWARE_BUILDS = (
    MINIMUM_FIRMWARE,
    "0.9-9cca51b2",
    "0.9-a08ce27e",
    "1.0-35711222",
    "1.1-88b77c01",
    "1.5-540277fd",
    "1.6-5fa04408",
    "2.0-79607872",
    "2.0-cba36a12",
    "2.1-9ba5a90d",
    "2.1-981cb29b",
    "2.1-d4450169",
)
FIRMWARE_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?([-+][0-9A-Za-z.-]+)?$")

TOKEN_CODE = 0xAF
TOKEN_USR = 0xC0
TOKEN_THEN = 0xCB
TOKEN_STOP = 0xE2
TOKEN_LOAD = 0xEF
TOKEN_RANDOMIZE = 0xF9
TOKEN_IF = 0xFA
TOKEN_CLS = 0xFB
TOKEN_CLEAR = 0xFD
TOKEN_PAPER = 0xDA
TOKEN_BORDER = 0xE7


class BuildError(RuntimeError):
    """Invalid installer manifest or failed host/target build step."""


def firmware_version(value: object, name: str) -> tuple[int, int, int, int]:
    match = FIRMWARE_RE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise BuildError(f"{name} must be a firmware version MAJOR.MINOR[.PATCH][-BUILD]")
    version = tuple(int(part or 0) for part in match.groups()[:3])
    if value in KNOWN_FIRMWARE_BUILDS:
        return (*version, KNOWN_FIRMWARE_BUILDS.index(value) + 1)
    if version == (0, 9, 0) or (version > (0, 9, 0) and match[4]):
        raise BuildError(
            f"{name} has an unverified firmware build: {value}; "
            "record the build identity and ordering in docs/sources.md or docs/status.md before admission"
        )
    return (*version, 0)


@dataclass(frozen=True)
class InstallerInputs:
    manifest: dict[str, Any]
    version_text: str
    version: tuple[int, int, int]
    identity: str
    panel_width: int
    tap_name: str
    launch_name: str
    launch_address: int | None
    placement: str
    row_offset: int
    palette: str
    bar_palette: str
    text_palette: str
    screen: bytes
    screen_notice: str | None
    entries: tuple[installer_package.InputEntry, ...]


@dataclass(frozen=True)
class InstallerMetadata:
    manifest: dict[str, Any]
    version_text: str
    version: tuple[int, int, int]
    identity: str
    panel_width: int
    tap_name: str
    launch_mode: str
    placement: str
    row_offset: int
    palette: str
    bar_palette: str
    text_palette: str
    screen: bytes
    screen_notice: str | None


def _zx_integer(value: int) -> bytes:
    if not 0 <= value <= 0xFFFF:
        raise BuildError(f"integer outside ZX BASIC range: {value}")
    return str(value).encode("ascii") + bytes((0x0E, 0, 0, value & 0xFF, value >> 8, 0))


def _basic_line(number: int, body: bytes) -> bytes:
    content = b" " + body + b"\r"
    return number.to_bytes(2, "big") + len(content).to_bytes(2, "little") + content


def _tap_block(payload: bytes) -> bytes:
    checksum = 0
    for byte in payload:
        checksum ^= byte
    block = payload + bytes((checksum,))
    return len(block).to_bytes(2, "little") + block


def _header_block(name: str, length: int, start: int, data_length: int) -> bytes:
    encoded = name.encode("ascii")
    if len(encoded) > 10:
        raise BuildError("internal ZX filename exceeds 10 bytes")
    header = (
        b"\0\0"
        + encoded.ljust(10, b" ")
        + length.to_bytes(2, "little")
        + start.to_bytes(2, "little")
        + data_length.to_bytes(2, "little")
    )
    return _tap_block(header)


def _build_image(program: bytes, internal_name: str) -> bytes:
    return b"".join(
        (
            _header_block(internal_name, len(program), 10, len(program)),
            _tap_block(b"\xff" + program),
        )
    )


def _launch_statements(name: str, address: int | None) -> tuple[bytes, ...]:
    black = (
        bytes((TOKEN_BORDER,)) + b" " + _zx_integer(0),
        bytes((TOKEN_PAPER,)) + b" " + _zx_integer(0),
        bytes((TOKEN_CLS,)),
    )
    if address is None:
        return black + (
            b"%fs " + _zx_integer(0),
            b'%tapein "' + name.encode("ascii") + b'"',
            bytes((TOKEN_LOAD,)) + b' ""',
        )
    return black + (
        bytes((TOKEN_CLEAR,)) + b" " + _zx_integer(address - 1),
        b'%aload "'
        + name.encode("ascii")
        + b'" '
        + bytes((TOKEN_CODE,))
        + b" "
        + _zx_integer(address),
        bytes((TOKEN_RANDOMIZE,))
        + b" "
        + bytes((TOKEN_USR,))
        + b" "
        + _zx_integer(address),
    )


def build_local_launcher(
    stem: str, launch_name: str, launch_address: int | None = None
) -> bytes:
    statements = _launch_statements(launch_name, launch_address)
    program = b"".join(
        _basic_line(number, statement)
        for number, statement in zip(
            range(10, 10 * (len(statements) + 1), 10), statements
        )
    )
    return _build_image(program, stem)


def build_compact_tape_launcher(launch_name: str, stem: str) -> bytes:
    statement = (
        b'%tapein"'
        + launch_name.encode("ascii")
        + b'":'
        + bytes((TOKEN_LOAD,))
        + b'""\r'
    )
    program = (10).to_bytes(2, "big") + len(statement).to_bytes(2, "little") + statement
    return _build_image(program, stem)


def build_remote_boot(
    stem: str,
    code_name: str,
    screen_name: str,
) -> bytes:
    statements = (
        bytes((TOKEN_BORDER,)) + b" " + _zx_integer(0),
        bytes((TOKEN_PAPER,)) + b" " + _zx_integer(0),
        bytes((TOKEN_CLEAR,)) + b" " + _zx_integer(INSTALLER_ADDR - 1),
        b'%aload "'
        + code_name.encode("ascii")
        + b'" '
        + bytes((TOKEN_CODE,))
        + b" "
        + _zx_integer(INSTALLER_ADDR),
        b'%aload "'
        + screen_name.encode("ascii")
        + b'" '
        + bytes((TOKEN_CODE,))
        + b" "
        + _zx_integer(SCREEN_ADDR),
        bytes((TOKEN_IF,))
        + b" "
        + bytes((TOKEN_USR,))
        + b" "
        + _zx_integer(INSTALLER_ADDR)
        + b" "
        + bytes((TOKEN_THEN,))
        + b" "
        + bytes((TOKEN_STOP,)),
    ) + (
        bytes((TOKEN_CLEAR,)),
        b"%fs " + _zx_integer(0),
        b'%load "' + f"{stem}.ZX".encode("ascii") + b'"',
    )
    program = b"".join(
        _basic_line(number, statement)
        for number, statement in zip(
            range(10, 10 * (len(statements) + 1), 10), statements
        )
    )
    return _build_image(program, "INSTALL")


def extract_tap_code(tap: bytes) -> tuple[int, bytes]:
    """Return the sole CODE block from a complete TAP image."""

    blocks: list[tuple[int, bytes]] = []
    offset = 0
    while offset < len(tap):
        if offset + 2 > len(tap):
            raise BuildError("launch TAP has a truncated block length")
        size = int.from_bytes(tap[offset : offset + 2], "little")
        offset += 2
        if size < 2 or offset + size > len(tap):
            raise BuildError("launch TAP has an invalid block")
        block = tap[offset : offset + size]
        offset += size
        checksum = 0
        for value in block:
            checksum ^= value
        if checksum:
            raise BuildError("launch TAP has an invalid checksum")
        blocks.append((block[0], block[1:-1]))

    matches: list[tuple[int, bytes]] = []
    for index, (flag, header) in enumerate(blocks[:-1]):
        if flag != 0 or len(header) != 17 or header[0] != 3:
            continue
        data_flag, payload = blocks[index + 1]
        size = int.from_bytes(header[11:13], "little")
        if data_flag != 0xFF or size != len(payload):
            raise BuildError("launch TAP CODE header/data mismatch")
        matches.append((int.from_bytes(header[13:15], "little"), payload))
    if len(matches) != 1:
        raise BuildError(
            "direct-code launch needs exactly one CODE block, "
            f"found {len(matches)}"
        )
    address, payload = matches[0]
    if (
        address < DIRECT_CODE_MIN_ADDR
        or not payload
        or address + len(payload) > 0x10000
    ):
        raise BuildError(
            "launch TAP CODE block overlaps ROM, display, or BASIC launcher memory"
        )
    return address, payload


def compact_tap_headers(tap: bytes, stem: str) -> bytes:
    """Give every TAP header one repeated name; safe for empty-name LOADs."""

    result = bytearray(tap)
    name = stem.encode("ascii").ljust(10)
    offset = 0
    headers = 0
    while offset < len(result):
        if offset + 2 > len(result):
            raise BuildError("launch TAP has a truncated block length")
        size = int.from_bytes(result[offset : offset + 2], "little")
        end = offset + 2 + size
        if size < 2 or end > len(result):
            raise BuildError("launch TAP has an invalid block")
        block = result[offset + 2 : end]
        checksum = 0
        for byte in block:
            checksum ^= byte
        if checksum:
            raise BuildError("launch TAP has an invalid checksum")
        if size == 19 and block[0] == 0:
            block[2:12] = name
            block[-1] = 0
            for byte in block[:-1]:
                block[-1] ^= byte
            result[offset + 2 : end] = block
            headers += 1
        offset = end
    if not headers:
        raise BuildError("launch TAP has no header blocks")
    return bytes(result)


def _read_version(
    value: object, manifest_path: Path
) -> tuple[str, tuple[int, int, int]]:
    if isinstance(value, dict) and set(value) == {"source"}:
        source = value["source"]
        if not isinstance(source, str) or not source:
            raise BuildError("version source must be a non-empty string")
        try:
            text = (manifest_path.parent / source).read_text(encoding="ascii").strip()
        except (OSError, UnicodeDecodeError) as error:
            raise BuildError(f"cannot read version source: {error}") from error
    elif isinstance(value, str):
        text = value
    else:
        raise BuildError("version must be a string or source object")
    try:
        return text, installer_package.parse_version(text)
    except installer_package.PackageError as error:
        raise BuildError(str(error)) from error


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BuildError(f"cannot read manifest {path}: {error}") from error
    if not isinstance(result, dict):
        raise BuildError("manifest root must be an object")
    required = {
        "resource",
        "stem",
        "version",
        "minimum_firmware",
        "screen",
        "launch",
        "files",
    }
    missing = required - set(result)
    if missing:
        raise BuildError(f"manifest is missing {sorted(missing)!r}")
    if not isinstance(result["resource"], str) or not result["resource"]:
        raise BuildError("resource must be a non-empty string")
    if firmware_version(result["minimum_firmware"], "minimum_firmware") < firmware_version(
        MINIMUM_FIRMWARE, "platform minimum"
    ):
        raise BuildError(f"minimum_firmware is older than platform minimum {MINIMUM_FIRMWARE}")
    stem = result["stem"]
    if not isinstance(stem, str) or STEM_RE.fullmatch(stem) is None:
        raise BuildError("stem must be 1..8 uppercase filesystem characters")
    if not isinstance(result["files"], list) or not result["files"]:
        raise BuildError("files must be a non-empty list")
    return result


def _source(manifest_path: Path, value: object) -> Path:
    if not isinstance(value, str) or not value:
        raise BuildError("source must be a non-empty string")
    path = (manifest_path.parent / value).resolve()
    if not path.is_file():
        raise BuildError(f"source file does not exist: {path}")
    return path


def validate_metadata(manifest_path: Path) -> InstallerMetadata:
    """Validate installer metadata without requiring generated payloads."""
    manifest_path = manifest_path.resolve()
    manifest = load_manifest(manifest_path)
    stem = manifest["stem"]
    version_text, version = _read_version(manifest["version"], manifest_path)
    identity = f"{stem} {version_text}".upper()
    try:
        _, panel_width = spectrum_screen.installer_panel_geometry(identity)
    except ValueError as error:
        raise BuildError(f"invalid installer identity: {error}") from error

    launch = manifest["launch"]
    if not isinstance(launch, dict) or set(launch) not in (
        {"tap"},
        {"tap", "mode"},
    ):
        raise BuildError("launch needs a tap name and optional mode")
    launch_mode = launch.get("mode", "tape")
    if launch_mode not in ("tape", "tape-compact", "direct-code"):
        raise BuildError(
            "launch mode must be 'tape', 'tape-compact' or 'direct-code'"
        )
    tap_name = launch["tap"]
    try:
        installer_package.validate_name(tap_name)
    except (installer_package.PackageError, TypeError) as error:
        raise BuildError(f"invalid launch TAP name: {error}") from error

    screen_spec = manifest["screen"]
    screen_keys = {
        "source",
        "placement",
        "row_offset",
        "palette",
        "bar_palette",
        "text_palette",
    }
    if (
        not isinstance(screen_spec, dict)
        or "source" not in screen_spec
        or not set(screen_spec).issubset(screen_keys)
    ):
        raise BuildError("screen needs a source and optional panel style")
    placement = screen_spec.get("placement", "bottom")
    if placement not in spectrum_screen.INSTALLER_PANEL_ROWS:
        raise BuildError("screen placement must be 'top' or 'bottom'")
    row_offset = screen_spec.get("row_offset", 0)
    try:
        spectrum_screen.installer_panel_row(placement, row_offset)
    except ValueError as error:
        raise BuildError(f"screen {error}") from error
    palette = screen_spec.get("palette", "white-on-black")
    bar_palette = screen_spec.get("bar_palette", palette)
    text_palette = screen_spec.get("text_palette", palette)
    for value in (palette, bar_palette, text_palette):
        if value not in spectrum_screen.INSTALLER_PANEL_PALETTES:
            raise BuildError(
                "screen palette must be '<ink>-on-<paper>' using ZX colours"
            )
    screen_path = _source(manifest_path, screen_spec["source"])
    try:
        compilation = spectrum_screen.compile_screen_report(screen_path)
    except ValueError as error:
        raise BuildError(f"invalid loading screen: {error}") from error

    launch_found = False
    for item in manifest["files"]:
        if not isinstance(item, dict) or set(item) != {"source", "name", "role"}:
            raise BuildError("each file needs exactly source, name and role")
        if not isinstance(item["source"], str) or not item["source"]:
            raise BuildError("file source must be a non-empty string")
        name = item["name"]
        role = item["role"]
        try:
            installer_package.validate_name(name)
            installer_package.validate_role(role)
        except (installer_package.PackageError, TypeError) as error:
            raise BuildError(str(error)) from error
        if name.casefold() == tap_name.casefold():
            launch_found = True
    if not launch_found:
        raise BuildError("launch TAP must be one of the installed files")

    return InstallerMetadata(
        manifest=manifest,
        version_text=version_text,
        version=version,
        identity=identity,
        panel_width=panel_width,
        tap_name=tap_name,
        launch_mode=launch_mode,
        placement=placement,
        row_offset=row_offset,
        palette=palette,
        bar_palette=bar_palette,
        text_palette=text_palette,
        screen=compilation.screen,
        screen_notice=compilation.notice,
    )


def validate_inputs(manifest_path: Path) -> InstallerInputs:
    """Validate every product-owned installer input without assembling it."""
    manifest_path = manifest_path.resolve()
    metadata = validate_metadata(manifest_path)
    manifest = metadata.manifest
    stem = manifest["stem"]
    launch_name = metadata.tap_name
    launch_address: int | None = None
    entries: list[installer_package.InputEntry] = []
    for item in manifest["files"]:
        name = item["name"]
        role = item["role"]
        data = _source(manifest_path, item["source"]).read_bytes()
        if name.casefold() == metadata.tap_name.casefold():
            if metadata.launch_mode == "direct-code":
                launch_address, data = extract_tap_code(data)
                launch_name = f"{stem}.BIN"
                role = "CODE"
                name = launch_name
                try:
                    installer_package.validate_name(name)
                except installer_package.PackageError as error:
                    raise BuildError(f"invalid direct-code name: {error}") from error
            elif metadata.launch_mode == "tape-compact":
                data = compact_tap_headers(data, stem)
        entries.append(installer_package.InputEntry(role, name, data))
    entries.insert(
        0,
        installer_package.InputEntry(
            "LOAD",
            f"{stem}.ZX",
            build_compact_tape_launcher(launch_name, stem)
            if metadata.launch_mode == "tape-compact"
            else build_local_launcher(stem, launch_name, launch_address),
            installer_package.FLAG_LAUNCHER,
        ),
    )
    entries.append(
        installer_package.InputEntry(
            "VERS",
            f"{stem}.VER",
            b"SPXV" + bytes(metadata.version),
            installer_package.FLAG_VERSION,
        )
    )
    return InstallerInputs(
        manifest=manifest,
        version_text=metadata.version_text,
        version=metadata.version,
        identity=metadata.identity,
        panel_width=metadata.panel_width,
        tap_name=metadata.tap_name,
        launch_name=launch_name,
        launch_address=launch_address,
        placement=metadata.placement,
        row_offset=metadata.row_offset,
        palette=metadata.palette,
        bar_palette=metadata.bar_palette,
        text_palette=metadata.text_palette,
        screen=metadata.screen,
        screen_notice=metadata.screen_notice,
        entries=tuple(entries),
    )


PROGRESS_INTERIOR = spectrum_screen.INSTALLER_PANEL_WIDTH * 8 - 10
PROGRESS_INSTALLED_TARGET = PROGRESS_INTERIOR - 4


def installed_progress_target(
    panel_width: int = spectrum_screen.INSTALLER_PANEL_WIDTH,
) -> int:
    """Bar pixels once every entry is installed; READY fills the last four."""

    return panel_width * 8 - 14


def fetched_progress_target(
    panel_width: int = spectrum_screen.INSTALLER_PANEL_WIDTH,
) -> int:
    """Bar pixels once the package is staged: two fifths of the install span."""

    return installed_progress_target(panel_width) * 2 // 5


def entry_progress_targets(
    entries: Iterable[installer_package.PackedEntry],
    panel_width: int = spectrum_screen.INSTALLER_PANEL_WIDTH,
) -> tuple[int, ...]:
    """Map cumulative installed bytes into the user-visible install span."""

    spectrum_screen.installer_panel_x(panel_width)
    raw_sizes = [len(entry.raw) for entry in entries]
    total = sum(raw_sizes)
    if not total:
        raise BuildError("progress needs at least one non-empty package entry")
    installed_target = installed_progress_target(panel_width)
    fetched_target = fetched_progress_target(panel_width)
    span = installed_target - fetched_target
    cumulative = 0
    result: list[int] = []
    for size in raw_sizes:
        cumulative += size
        result.append(fetched_target + (span * cumulative + total // 2) // total)
    result[-1] = installed_target
    return tuple(result)


def _config_text(
    package: bytes,
    placement: str,
    palette: str = "white-on-black",
    row_offset: int = 0,
    *,
    bar_palette: str | None = None,
    text_palette: str | None = None,
    force_install: bool = False,
    controller_fetch: bool = False,
    panel_width: int = spectrum_screen.INSTALLER_PANEL_WIDTH,
) -> str:
    if len(package) > installer_package.MAX_PACKAGE_SIZE:
        raise BuildError(
            f"SPXI package exceeds {installer_package.MAX_PACKAGE_SIZE} bytes of "
            "cartridge SRAM staging"
        )
    y = spectrum_screen.installer_panel_row(placement, row_offset)
    x = spectrum_screen.installer_panel_x(panel_width)
    bar_palette = palette if bar_palette is None else bar_palette
    text_palette = palette if text_palette is None else text_palette
    return "\n".join(
        (
            "; Generated by tools/build_installer.py; do not edit.",
            f"defc INSTALL_PACKAGE_SIZE = {len(package)}",
            f"defc INSTALL_PACKAGE_CRC = ${installer_package.crc16_ccitt(package):04X}",
            f"defc INSTALL_FORCE_INSTALL = {int(force_install)}",
            f"defc INSTALL_CONTROLLER_FETCH = {int(controller_fetch)}",
            f"defc PROGRESS_X = {x}",
            f"defc PROGRESS_Y = {y}",
            f"defc PROGRESS_WIDTH = {panel_width}",
            f"defc PROGRESS_FETCHED_TARGET = {fetched_progress_target(panel_width)}",
            f"defc UI_ATTR = ${spectrum_screen.INSTALLER_PANEL_PALETTES[palette]:02X}",
            f"defc BAR_UI_ATTR = ${spectrum_screen.INSTALLER_PANEL_PALETTES[bar_palette]:02X}",
            f"defc STATUS_UI_ATTR = ${spectrum_screen.INSTALLER_PANEL_PALETTES[text_palette]:02X}",
            "",
        )
    )


def _paths_text(
    package_name: str,
    progress_targets: Iterable[int] | None = None,
    *,
    identity: str = DEFAULT_INSTALL_IDENTITY,
) -> str:
    spectrum_screen.installer_panel_geometry(identity)
    targets = tuple(progress_targets) if progress_targets is not None else (
        (PROGRESS_INSTALLED_TARGET,) * installer_package.MAX_ENTRIES
    )
    if not targets:
        raise BuildError("installer needs entry progress targets")
    return "\n".join(
        (
            "; Generated by tools/build_installer.py; do not edit.",
            "SECTION data_user",
            'INSTALL_PACKAGE_PATH: defm "' + package_name + '", 0',
            'INSTALL_REPLACE_PATH: defm "SPXI.TMP", 0',
            'install_identity: defm "' + identity.upper() + '", 0',
            "progress_entry_targets: defb " + ",".join(map(str, targets)),
            "",
        )
    )


def assemble_installer(
    config: str,
    paths: str,
    assembler: str = "z88dk-z80asm",
) -> bytes:
    with tempfile.TemporaryDirectory(prefix="spxi-assembler-") as raw_temp:
        work = Path(raw_temp)
        for source in INSTALLER_DIR.glob("*.asm"):
            if source.name not in {
                "installer_config.asm",
                "installer_paths.asm",
            }:
                shutil.copy2(source, work / source.name)
        (work / "installer_paths.asm").write_text(paths, encoding="ascii")
        (work / "installer_config.asm").write_text(config, encoding="ascii")

        def assemble() -> tuple[bytes, str]:
            try:
                result = subprocess.run(
                    (
                        assembler,
                        "-b",
                        "-m",
                        "-s",
                        f"-O{work}",
                        "-oinstaller",
                        str(work / INSTALLER_SOURCE),
                    ),
                    cwd=work,
                    capture_output=True,
                    text=True,
                    errors="replace",
                    check=False,
                )
            except OSError as error:
                raise BuildError(
                    f"cannot execute assembler {assembler!r}: {error}"
                ) from error
            if result.returncode:
                raise BuildError(
                    "installer assembly failed: "
                    + (result.stdout + result.stderr).strip()
                )
            binary = work / "installer_code_user.bin"
            if not binary.is_file():
                raise BuildError("assembler did not emit installer CODE binary")
            return (
                binary.read_bytes(),
                (work / "installer.map").read_text(encoding="utf-8"),
            )

        image, map_text = assemble()

        def symbol(name: str) -> int:
            match = re.search(
                rf"^{re.escape(name)}\s*=\s*\$([0-9A-Fa-f]+)\b",
                map_text,
                re.MULTILINE,
            )
            if match is None:
                raise BuildError(f"installer map is missing {name}")
            return int(match.group(1), 16)

        symbols = {}
        for name in (
            "__code_user_head",
            "__code_user_tail",
            "__data_user_head",
            "__data_user_tail",
        ):
            symbols[name] = symbol(name)
        path_match = re.search(
            r"^INSTALL_PACKAGE_PATH\s*=\s*\$([0-9A-Fa-f]+)\b",
            map_text,
            re.MULTILINE,
        )
        if path_match is None or int(path_match.group(1), 16) < 0x4000:
            raise BuildError("installer package path must live in Spectrum RAM")
        if (
            symbols["__code_user_head"] != INSTALLER_ADDR
            or symbols["__code_user_tail"] != symbols["__data_user_head"]
            or len(image) != symbols["__data_user_tail"] - INSTALLER_ADDR
        ):
            raise BuildError("installer CODE image does not contain contiguous DATA")
        for name, expected in (
            ("WORK_BASE", installer_package.WORK_BASE),
            ("CRC_TABLE", installer_package.CRC_TABLE),
            ("OUT_BASE", installer_package.OUT_BASE),
            ("BLOCK_CAPACITY", installer_package.BLOCK_CAPACITY),
        ):
            if symbol(name) != expected:
                raise BuildError(
                    f"installer {name} ${symbol(name):04X} disagrees with the "
                    f"package builder's ${expected:04X}"
                )
        if symbols["__data_user_tail"] > installer_package.WORK_BASE:
            raise BuildError(
                "installer image overlaps its work area: "
                f"tail=${symbols['__data_user_tail']:04X}, "
                f"work=${installer_package.WORK_BASE:04X}"
            )
        return image


def build(
    manifest_path: Path,
    output: Path,
    *,
    zx0: str = "z88dk-zx0",
    assembler: str = "z88dk-z80asm",
    preview: Path | None = None,
    force_install: bool = False,
    controller_fetch: bool = False,
) -> list[Path]:
    manifest_path = manifest_path.resolve()
    output = output.resolve()
    if preview is not None:
        preview = preview.resolve()
        if preview == output or output in preview.parents:
            raise BuildError("preview must stay outside the publishable resource")
    inputs = validate_inputs(manifest_path)
    manifest = inputs.manifest
    stem = manifest["stem"]
    try:
        package, packed_entries = installer_package.build_package(
            inputs.entries, inputs.version, zx0=zx0
        )
    except installer_package.PackageError as error:
        raise BuildError(str(error)) from error

    code_name = f"{stem}.INS"
    package_name = f"{stem}.PKG"
    screen_name = f"{stem}.SCR"
    config = _config_text(
        package,
        inputs.placement,
        inputs.palette,
        inputs.row_offset,
        bar_palette=inputs.bar_palette,
        text_palette=inputs.text_palette,
        force_install=force_install,
        controller_fetch=controller_fetch,
        panel_width=inputs.panel_width,
    )
    paths = _paths_text(
        package_name,
        entry_progress_targets(packed_entries, inputs.panel_width),
        identity=inputs.identity,
    )
    installer = assemble_installer(config, paths, assembler)
    boot = build_remote_boot(
        stem,
        code_name,
        screen_name,
    )

    with tempfile.TemporaryDirectory(prefix="spxi-resource-") as raw_temp:
        staging = Path(raw_temp)
        artifacts = {
            "boot.zx": boot,
            code_name: installer,
            package_name: package,
            screen_name: inputs.screen,
        }
        for name, data in artifacts.items():
            (staging / name).write_bytes(data)
        resource_manifest = staging / "resource.json"
        resource_manifest.write_text(
            json.dumps(
                {
                    "resource": manifest["resource"],
                    "version": inputs.version_text,
                    "minimum_firmware": manifest["minimum_firmware"],
                    "files": [{"source": name, "name": name} for name in artifacts],
                }
            ),
            encoding="utf-8",
        )
        try:
            written = package_resource.stage(resource_manifest, output)
        except RuntimeError as error:
            raise BuildError(str(error)) from error
    if preview is not None:
        try:
            preview.parent.mkdir(parents=True, exist_ok=True)
            spectrum_screen.write_preview(
                spectrum_screen.installer_overlay(
                    inputs.screen,
                    inputs.placement,
                    row_offset=inputs.row_offset,
                    palette=inputs.palette,
                    bar_palette=inputs.bar_palette,
                    text_palette=inputs.text_palette,
                    status=inputs.identity,
                    progress=0,
                    panel_width=inputs.panel_width,
                ),
                preview,
            )
        except OSError as error:
            raise BuildError(f"cannot write preview {preview}: {error}") from error
    if inputs.screen_notice:
        print(f"screen    : {inputs.screen_notice}")
    return written


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--zx0", default="z88dk-zx0")
    parser.add_argument("--assembler", default="z88dk-z80asm")
    parser.add_argument("--preview", type=Path)
    parser.add_argument(
        "--force-install",
        action="store_true",
        help="development only: reinstall even when local artifacts are current",
    )
    parser.add_argument(
        "--controller-fetch",
        action="store_true",
        help="firmware 1.4 proof only: fetch through controller cp and operation 8",
    )
    args = parser.parse_args(argv)
    try:
        written = build(
            args.manifest,
            args.output,
            zx0=args.zx0,
            assembler=args.assembler,
            preview=args.preview,
            force_install=args.force_install,
            controller_fetch=args.controller_fetch,
        )
    except BuildError as error:
        print(f"error: {error}")
        return 1
    for path in written:
        print(f"{path.name}: {path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
