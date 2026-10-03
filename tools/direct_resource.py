#!/usr/bin/env python3
"""Build a direct HTTP(S) launch resource from the product's installer manifest.

usage: direct_resource.py INSTALLER_JSON OUTPUT [--preview PNG]

The direct resource launches straight from the mounted HTTP(S) folder: no
installer, no SPXI package and no copy to local XFS. It reuses everything the
installer manifest already declares:

- `boot.zx` is the canonical compact tape launcher (`%tapein`, then `LOAD ""`)
  and keeps the inherited launch mount;
- the launch TAP keeps its CODE block byte-identical, with the same header
  compaction the installer applies, and gains the installer loading screen as a
  SCREEN$ block loaded after the code (so it covers the ROM's "Bytes:" line);
  its one-line loader becomes `CLEAR n: BORDER 0: LOAD ""CODE: LOAD ""SCREEN$:
  PAUSE 100: RANDOMIZE USR m` (any key ends the pause early);
- every other declared file (OVL, DAT, ...) is copied unchanged.

Only the canonical z88dk `-create-app` loader is rewritten
(`CLEAR n: LOAD ""CODE: RANDOMIZE USR m`); anything else fails closed so a
hand-written loader is never silently replaced. Direct-code launches have no
BASIC loader to carry a screen and are rejected.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Iterable

try:
    from tools import build_installer, package_resource, spectrum_screen
except ImportError:  # Direct execution from tools/.
    import build_installer  # type: ignore[no-redef]
    import package_resource  # type: ignore[no-redef]
    import spectrum_screen  # type: ignore[no-redef]

BuildError = build_installer.BuildError

SCREEN_BYTES = 6912
SCREEN_ADDR = 16384
PAUSE_FRAMES = 100
BORDER_COLOUR = 0

TOKEN_CLEAR = 0xFD
TOKEN_VAL = 0xB0
TOKEN_LOAD = 0xEF
TOKEN_CODE = 0xAF
TOKEN_SCREEN = 0xAA
TOKEN_RANDOMIZE = 0xF9
TOKEN_USR = 0xC0
TOKEN_BORDER = 0xE7
TOKEN_PAUSE = 0xF2

# A ZX BASIC number is either VAL "digits" or digits followed by the hidden
# five-byte binary form introduced by $0E.
_NUMBER = rb'(?:\xb0 ?"(\d{1,5})"|(\d{1,5})\x0e.{5})'
_CANONICAL_LOADER = re.compile(
    rb"\A ?\xfd ?" + _NUMBER
    + rb" ?: ?\xef ?\"\" ?\xaf"
    + rb" ?: ?\xf9 ?\xc0 ?" + _NUMBER
    + rb" ?\r\Z",
    re.DOTALL,
)


def split_blocks(tap: bytes) -> list[bytes]:
    """Return every TAP block (flag byte, payload, checksum) after validation."""
    blocks: list[bytes] = []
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
        blocks.append(block)
    return blocks


def _number(match: re.Match[bytes], first: int) -> int:
    text = match.group(first) or match.group(first + 1)
    value = int(text)
    if value > 0xFFFF:
        raise BuildError(f"loader number outside ZX BASIC range: {value}")
    return value


def parse_loader(program: bytes) -> tuple[int, int, int]:
    """Return (line number, CLEAR address, USR address) of a canonical loader."""
    if len(program) < 5:
        raise BuildError("launch TAP BASIC loader is truncated")
    line = int.from_bytes(program[:2], "big")
    length = int.from_bytes(program[2:4], "little")
    body = program[4:]
    if length != len(body) or not body.endswith(b"\r"):
        raise BuildError("launch TAP BASIC loader is not a single line")
    match = _CANONICAL_LOADER.match(body)
    if match is None:
        raise BuildError(
            "launch TAP loader is not the canonical z88dk "
            'CLEAR n: LOAD ""CODE: RANDOMIZE USR m line; '
            "direct launch rewrites only that loader"
        )
    return line, _number(match, 1), _number(match, 3)


def direct_loader(clear: int, usr: int) -> bytes:
    """One tokenized line: CLEAR, black border, CODE, SCREEN$, PAUSE, USR."""
    zx = build_installer._zx_integer
    body = b":".join(
        (
            bytes((TOKEN_CLEAR,)) + b" " + zx(clear),
            bytes((TOKEN_BORDER,)) + b" " + zx(BORDER_COLOUR),
            bytes((TOKEN_LOAD,)) + b' ""' + bytes((TOKEN_CODE,)),
            bytes((TOKEN_LOAD,)) + b' ""' + bytes((TOKEN_SCREEN,)),
            bytes((TOKEN_PAUSE,)) + b" " + zx(PAUSE_FRAMES),
            bytes((TOKEN_RANDOMIZE,)) + b" " + bytes((TOKEN_USR,)) + b" " + zx(usr),
        )
    )
    return body


def add_loading_screen(tap: bytes, screen: bytes, screen_name: str) -> bytes:
    """Rewrite the loader and append the screen; CODE blocks stay byte-identical."""
    if len(screen) != SCREEN_BYTES:
        raise BuildError(f"loading screen must be {SCREEN_BYTES} bytes")
    blocks = split_blocks(tap)
    if (
        len(blocks) != 4
        or blocks[0][:2] != b"\x00\x00"
        or blocks[1][0] != 0xFF
        or blocks[2][:2] != b"\x00\x03"
        or blocks[3][0] != 0xFF
    ):
        raise BuildError(
            "launch TAP must be one BASIC loader followed by one CODE block"
        )
    program_name = blocks[0][2:12].decode("ascii", errors="replace").rstrip()
    line, clear, usr = parse_loader(blocks[1][1:-1])
    code_start = int.from_bytes(blocks[2][14:16], "little")
    code_length = int.from_bytes(blocks[2][12:14], "little")
    if code_start < SCREEN_ADDR + SCREEN_BYTES:
        raise BuildError(
            f"launch CODE at {code_start} overlaps the loading screen"
        )
    if clear >= code_start or usr < code_start or usr >= code_start + code_length:
        raise BuildError(
            f"loader CLEAR {clear}/USR {usr} do not match CODE {code_start}"
            f"+{code_length}"
        )
    program = build_installer._basic_line(line, direct_loader(clear, usr))
    tap_block = build_installer._tap_block
    header_block = build_installer._header_block
    screen_header = (
        b"\x00\x03"
        + screen_name.encode("ascii").ljust(10, b" ")
        + SCREEN_BYTES.to_bytes(2, "little")
        + SCREEN_ADDR.to_bytes(2, "little")
        + (32768).to_bytes(2, "little")
    )
    def raw(block: bytes) -> bytes:  # validated blocks keep their checksum
        return len(block).to_bytes(2, "little") + block

    return b"".join(
        (
            header_block(program_name, len(program), 10, len(program)),
            tap_block(b"\xff" + program),
            raw(blocks[2]),
            raw(blocks[3]),
            tap_block(screen_header),
            tap_block(b"\xff" + screen),
        )
    )


def direct_artifacts(manifest_path: Path) -> tuple[build_installer.InstallerInputs, dict[str, bytes]]:
    """Return the validated installer inputs and the direct resource files."""
    inputs = build_installer.validate_inputs(manifest_path)
    stem = inputs.manifest["stem"]
    if inputs.launch_address is not None:
        raise BuildError(
            "direct launch needs a tape loader; launch mode 'direct-code' has none"
        )
    artifacts: dict[str, bytes] = {
        "boot.zx": build_installer.build_compact_tape_launcher(inputs.launch_name, stem)
    }
    for entry in inputs.entries:
        if entry.role in ("LOAD", "VERS"):
            continue  # local launcher and version marker belong to the installer
        data = entry.data
        if entry.name == inputs.launch_name:
            data = add_loading_screen(data, inputs.screen, stem)
        if entry.name in artifacts:
            raise BuildError(f"duplicate resource file: {entry.name}")
        artifacts[entry.name] = data
    return inputs, artifacts


def build(manifest_path: Path, output: Path, *, preview: Path | None = None) -> list[Path]:
    """Stage the direct resource with the canonical resource packager."""
    import tempfile

    manifest_path = manifest_path.resolve()
    output = output.resolve()
    if preview is not None:
        preview = preview.resolve()
        if preview == output or output in preview.parents:
            raise BuildError("preview must stay outside the publishable resource")
    inputs, artifacts = direct_artifacts(manifest_path)
    with tempfile.TemporaryDirectory(prefix="spxn-direct-") as raw_temp:
        staging = Path(raw_temp)
        for name, data in artifacts.items():
            (staging / name).write_bytes(data)
        resource_manifest = staging / "resource.json"
        resource_manifest.write_text(
            json.dumps(
                {
                    "resource": inputs.manifest["resource"],
                    "version": inputs.version_text,
                    "minimum_firmware": inputs.manifest["minimum_firmware"],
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
            spectrum_screen.write_preview(inputs.screen, preview)
        except OSError as error:
            raise BuildError(f"cannot write preview {preview}: {error}") from error
    if inputs.screen_notice:
        print(f"screen    : {inputs.screen_notice}")
    return written


def verify(manifest_path: Path, output: Path) -> None:
    """Fail unless the staged resource matches a rebuild from current inputs."""
    _, artifacts = direct_artifacts(manifest_path.resolve())
    try:
        package = json.loads((output / "package.json").read_text(encoding="utf-8"))
        index = (output / "index.txt").read_text(encoding="ascii")
    except (OSError, ValueError) as error:
        raise BuildError(f"direct resource metadata unreadable: {error}") from error
    entries = {item["name"]: item for item in package.get("files", [])}
    if set(entries) != set(artifacts):
        raise BuildError("direct resource package.json does not list the current files")
    for name, data in artifacts.items():
        try:
            staged = (output / name).read_bytes()
        except OSError as error:
            raise BuildError(f"direct resource file missing: {error}") from error
        if staged != data:
            raise BuildError(f"direct resource file is stale: {name}")
        if (
            entries[name].get("size") != len(data)
            or str(entries[name].get("sha256", "")).lower()
            != hashlib.sha256(data).hexdigest()
        ):
            raise BuildError(f"direct resource metadata is stale: {name}")
        if f"type=file name={name} size={len(data)}\n" not in index:
            raise BuildError(f"direct resource index.txt does not list {name}")


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("manifest", type=Path, help="product installer.json")
    parser.add_argument("output", type=Path, help="new or empty resource directory")
    parser.add_argument("--preview", type=Path, help="256x192 PNG of the loading screen")
    args = parser.parse_args(argv)
    try:
        written = build(args.manifest, args.output, preview=args.preview)
        verify(args.manifest, args.output.resolve())
    except (BuildError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    for path in written:
        print(f"{path.name}: {path.stat().st_size} bytes")
    print(f"direct resource: {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
