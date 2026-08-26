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
STEM_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,7}$")

TOKEN_CODE = 0xAF
TOKEN_USR = 0xC0
TOKEN_THEN = 0xCB
TOKEN_STOP = 0xE2
TOKEN_LOAD = 0xEF
TOKEN_IF = 0xFA
TOKEN_CLEAR = 0xFD
TOKEN_PAPER = 0xDA
TOKEN_BORDER = 0xE7


class BuildError(RuntimeError):
    """Invalid installer manifest or failed host/target build step."""


@dataclass(frozen=True)
class InstallerInputs:
    manifest: dict[str, Any]
    version_text: str
    version: tuple[int, int, int]
    tap_name: str
    placement: str
    row_offset: int
    palette: str
    bar_palette: str
    text_palette: str
    screen: bytes
    screen_notice: str | None
    entries: tuple[installer_package.InputEntry, ...]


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


def build_local_launcher(stem: str, tap_name: str) -> bytes:
    statements = (
        b"%fs " + _zx_integer(0),
        b'%tapein "' + tap_name.encode("ascii") + b'"',
        bytes((TOKEN_LOAD,)) + b' ""',
    )
    program = b"".join(
        _basic_line(number, statement)
        for number, statement in zip(range(10, 40, 10), statements)
    )
    return _build_image(program, stem)


def build_remote_boot(
    stem: str, code_name: str, screen_name: str, tap_name: str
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
        b"%fs " + _zx_integer(0),
        b'%tapein "' + tap_name.encode("ascii") + b'"',
        bytes((TOKEN_LOAD,)) + b' ""',
    )
    program = b"".join(
        _basic_line(number, statement)
        for number, statement in zip(range(10, 100, 10), statements)
    )
    return _build_image(program, "INSTALL")


def _read_version(
    value: object, manifest_path: Path
) -> tuple[str, tuple[int, int, int]]:
    if isinstance(value, dict) and set(value) == {"source"}:
        source = value["source"]
        if not isinstance(source, str) or not source:
            raise BuildError("version source must be a non-empty string")
        try:
            text = (manifest_path.parent / source).read_text(encoding="ascii").strip()
        except OSError as error:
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
    if (
        not isinstance(result["minimum_firmware"], str)
        or not result["minimum_firmware"]
    ):
        raise BuildError("minimum_firmware must be a non-empty string")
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


def validate_inputs(manifest_path: Path) -> InstallerInputs:
    """Validate every product-owned installer input without assembling it."""
    manifest_path = manifest_path.resolve()
    manifest = load_manifest(manifest_path)
    stem = manifest["stem"]
    version_text, version = _read_version(manifest["version"], manifest_path)

    launch = manifest["launch"]
    if not isinstance(launch, dict) or set(launch) != {"tap"}:
        raise BuildError("launch needs exactly one tap name")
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

    entries: list[installer_package.InputEntry] = [
        installer_package.InputEntry(
            "LOAD",
            f"{stem}.ZX",
            build_local_launcher(stem, tap_name),
            installer_package.FLAG_LAUNCHER,
        )
    ]
    installed_names: set[str] = set()
    for item in manifest["files"]:
        if not isinstance(item, dict) or set(item) != {"source", "name", "role"}:
            raise BuildError("each file needs exactly source, name and role")
        name = item["name"]
        role = item["role"]
        try:
            installer_package.validate_name(name)
            installer_package.validate_role(role)
        except (installer_package.PackageError, TypeError) as error:
            raise BuildError(str(error)) from error
        entries.append(
            installer_package.InputEntry(
                role, name, _source(manifest_path, item["source"]).read_bytes()
            )
        )
        installed_names.add(name.casefold())
    if tap_name.casefold() not in installed_names:
        raise BuildError("launch TAP must be one of the installed files")
    entries.append(
        installer_package.InputEntry(
            "VERS",
            f"{stem}.VER",
            b"SPXV" + bytes(version),
            installer_package.FLAG_VERSION,
        )
    )
    return InstallerInputs(
        manifest=manifest,
        version_text=version_text,
        version=version,
        tap_name=tap_name,
        placement=placement,
        row_offset=row_offset,
        palette=palette,
        bar_palette=bar_palette,
        text_palette=text_palette,
        screen=compilation.screen,
        screen_notice=compilation.notice,
        entries=tuple(entries),
    )


def _config_text(
    package: bytes,
    placement: str,
    screen_packed_size: int = 0,
    palette: str = "white-on-black",
    row_offset: int = 0,
    *,
    bar_palette: str | None = None,
    text_palette: str | None = None,
) -> str:
    y = spectrum_screen.installer_panel_row(placement, row_offset)
    bar_palette = palette if bar_palette is None else bar_palette
    text_palette = palette if text_palette is None else text_palette
    return "\n".join(
        (
            "; Generated by tools/build_installer.py; do not edit.",
            f"defc INSTALL_PACKAGE_SIZE = {len(package)}",
            f"defc INSTALL_PACKAGE_CRC = ${installer_package.crc16_ccitt(package):04X}",
            f"defc INSTALL_SCREEN_PACKED_SIZE = {screen_packed_size}",
            "defc INSTALL_SCREEN_RESIDENT_SIZE = 0",
            f"defc PROGRESS_X = {spectrum_screen.INSTALLER_PANEL_X}",
            f"defc PROGRESS_Y = {y}",
            f"defc PROGRESS_WIDTH = {spectrum_screen.INSTALLER_PANEL_WIDTH}",
            f"defc UI_ATTR = ${spectrum_screen.INSTALLER_PANEL_PALETTES[palette]:02X}",
            f"defc BAR_UI_ATTR = ${spectrum_screen.INSTALLER_PANEL_PALETTES[bar_palette]:02X}",
            f"defc STATUS_UI_ATTR = ${spectrum_screen.INSTALLER_PANEL_PALETTES[text_palette]:02X}",
            "",
        )
    )


def _screen_text(screen: bytes) -> str:
    lines = [
        "; Generated by tools/build_installer.py; do not edit.",
        "SECTION data_user",
        "INSTALL_SCREEN_PACKED:",
    ]
    lines.extend(
        "    defb " + ",".join(f"${byte:02X}" for byte in screen[offset : offset + 16])
        for offset in range(0, len(screen), 16)
    )
    return "\n".join(lines) + "\n"


def _paths_text(package_name: str, temp_name: str) -> str:
    return "\n".join(
        (
            "; Generated by tools/build_installer.py; do not edit.",
            "SECTION data_user",
            'INSTALL_PACKAGE_PATH: defm "' + package_name + '", 0',
            'INSTALL_TEMP_PATH: defm "' + temp_name + '", 0',
            "",
        )
    )


def assemble_installer(
    config: str,
    paths: str,
    assembler: str = "z88dk-z80asm",
    screen: bytes = b"",
) -> bytes:
    with tempfile.TemporaryDirectory(prefix="spxi-assembler-") as raw_temp:
        work = Path(raw_temp)
        for source in INSTALLER_DIR.glob("*.asm"):
            if source.name not in {
                "installer_config.asm",
                "installer_paths.asm",
                "installer_screen.asm",
            }:
                shutil.copy2(source, work / source.name)
        (work / "installer_paths.asm").write_text(paths, encoding="ascii")
        (work / "installer_screen.asm").write_text(
            _screen_text(screen), encoding="ascii"
        )

        resident_pattern = re.compile(
            r"^defc INSTALL_SCREEN_RESIDENT_SIZE = \d+$", re.MULTILINE
        )
        if resident_pattern.search(config) is None:
            raise BuildError("installer config is missing screen resident size")

        def assemble(resident_size: int) -> tuple[bytes, str]:
            configured = resident_pattern.sub(
                f"defc INSTALL_SCREEN_RESIDENT_SIZE = {resident_size}", config
            )
            (work / "installer_config.asm").write_text(configured, encoding="ascii")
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

        image, map_text = assemble(len(screen))

        def symbol(name: str) -> int:
            match = re.search(
                rf"^{re.escape(name)}\s*=\s*\$([0-9A-Fa-f]+)\b",
                map_text,
                re.MULTILINE,
            )
            if match is None:
                raise BuildError(f"installer map is missing {name}")
            return int(match.group(1), 16)

        if screen:
            screen_start = symbol("INSTALL_SCREEN_PACKED")
            copy_buffer = symbol("COPY_BUFFER")
            if screen_start > copy_buffer:
                raise BuildError("installer runtime overlaps COPY_BUFFER")
            resident_size = min(len(screen), copy_buffer - screen_start)
            package_match = re.search(
                r"^defc INSTALL_PACKAGE_SIZE = (\d+)$", config, re.MULTILINE
            )
            if package_match is None:
                raise BuildError("installer config is missing package size")
            try:
                installer_package.validate_split_staging(
                    int(package_match.group(1)), len(screen), resident_size
                )
            except installer_package.PackageError as error:
                raise BuildError(str(error)) from error
            image, map_text = assemble(resident_size)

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
        copy_buffer = symbol("COPY_BUFFER")
        if symbols["__data_user_tail"] > copy_buffer:
            screen_match = re.search(
                r"^INSTALL_SCREEN_PACKED\s*=\s*\$([0-9A-Fa-f]+)\b",
                map_text,
                re.MULTILINE,
            )
            if (
                not screen
                or screen_match is None
                or int(screen_match.group(1), 16) > copy_buffer
                or symbols["__data_user_tail"]
                != int(screen_match.group(1), 16) + len(screen)
            ):
                raise BuildError("installer image overlaps COPY_BUFFER")
        return image


def build(
    manifest_path: Path,
    output: Path,
    *,
    zx0: str = "z88dk-zx0",
    assembler: str = "z88dk-z80asm",
    preview: Path | None = None,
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
        package, _ = installer_package.build_package(
            inputs.entries, inputs.version, zx0=zx0
        )
    except installer_package.PackageError as error:
        raise BuildError(str(error)) from error

    code_name = f"{stem}.INS"
    package_name = f"{stem}.PKG"
    screen_name = f"{stem}.SCR"
    temp_name = f"{stem}.$$$"
    screen_packed = b""
    if len(package) > installer_package.PRIMARY_PACKAGE_SIZE:
        try:
            screen_packed, _ = installer_package._compress_zx0(
                zx0, spectrum_screen.rcs_screen(inputs.screen), screen_name
            )
        except installer_package.PackageError as error:
            raise BuildError(str(error)) from error
    config = _config_text(
        package,
        inputs.placement,
        len(screen_packed),
        inputs.palette,
        inputs.row_offset,
        bar_palette=inputs.bar_palette,
        text_palette=inputs.text_palette,
    )
    paths = _paths_text(package_name, temp_name)
    installer = assemble_installer(config, paths, assembler, screen_packed)
    boot = build_remote_boot(stem, code_name, screen_name, inputs.tap_name)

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
                    status="INSTALLING",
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
    args = parser.parse_args(argv)
    try:
        written = build(
            args.manifest,
            args.output,
            zx0=args.zx0,
            assembler=args.assembler,
            preview=args.preview,
        )
    except BuildError as error:
        print(f"error: {error}")
        return 1
    for path in written:
        print(f"{path.name}: {path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
