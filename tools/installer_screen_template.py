#!/usr/bin/env python3
"""Generate the canonical Spectrum installer artwork template."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Iterable

try:
    from tools import spectrum_screen
except ImportError:  # Direct execution from tools/.
    import spectrum_screen  # type: ignore[no-redef]


WIDTH = 256
HEIGHT = 192
ARTWORK_WIDTH = 256
ARTWORK_HEIGHT = 168
ABOVE_BAR_HEIGHT = 168
PROGRESS_X = 10
PROGRESS_Y = 21
PROGRESS_WIDTH = 13

_GLYPHS = {
    " ": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F),
    "3": (0x1E, 0x01, 0x01, 0x0E, 0x01, 0x01, 0x1E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x10, 0x1E, 0x01, 0x01, 0x1E),
    "6": (0x0E, 0x10, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x01, 0x0E),
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E),
    "D": (0x1E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1E),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F),
    "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0E),
    "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "J": (0x07, 0x02, 0x02, 0x02, 0x12, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11),
    "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11),
    "N": (0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D),
    "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E),
    "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x15, 0x0A),
    "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04),
    "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
}


def _bitmap_offset(y: int, x: int) -> int:
    return ((y & 0xC0) << 5) | ((y & 0x07) << 8) | ((y & 0x38) << 2) | x


def _put_text(screen: bytearray, row: int, text: str, attr: int) -> None:
    text = text.upper()
    if len(text) > 32 or any(char not in _GLYPHS for char in text):
        raise ValueError("template text must be at most 32 supported ASCII characters")
    start = (32 - len(text)) // 2
    for index, char in enumerate(text):
        col = start + index
        screen[6144 + row * 32 + col] = attr
        for line, bits in enumerate(_GLYPHS[char]):
            screen[_bitmap_offset(row * 8 + line, col)] = bits << 1


def _put_pixel(screen: bytearray, x: int, y: int) -> None:
    screen[_bitmap_offset(y, x // 8)] |= 0x80 >> (x & 7)


def _draw_empty_bar(screen: bytearray) -> None:
    left = PROGRESS_X * 8
    right = left + PROGRESS_WIDTH * 8 - 1
    top = PROGRESS_Y * 8 + 5
    bottom = top + 3
    for x in range(left, right + 1):
        _put_pixel(screen, x, top)
        _put_pixel(screen, x, bottom)
    for y in range(top + 1, bottom):
        _put_pixel(screen, left, y)
        _put_pixel(screen, right, y)


def build_template(title: str = "APPLICATION") -> bytes:
    title = title.strip().upper()
    status = f"INSTALLING {title}"
    if not title or len(status) > 32:
        raise ValueError("title must produce an INSTALLING line of at most 32 characters")

    screen = bytearray(spectrum_screen.SCR_SIZE)
    for row in range(21):
        for col in range(32):
            screen[6144 + row * 32 + col] = 0x41  # bright blue ink on black
    for row in range(21, 24):
        for col in range(32):
            screen[6144 + row * 32 + col] = 0x4F  # bright white on blue

    screen = bytearray(spectrum_screen.apply_progress_bar(
        bytes(screen), PROGRESS_X, PROGRESS_Y, PROGRESS_WIDTH
    ))
    _put_text(screen, 8, "256 X 168 ARTWORK", 0x47)
    _put_text(screen, 9, "REPLACE THIS AREA", 0x47)
    _draw_empty_bar(screen)
    _put_text(screen, 23, status, 0x47)
    return bytes(screen)


def write_template(output: Path, preview: Path | None, title: str) -> None:
    screen = build_template(title)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(screen)
    if preview is not None:
        preview.parent.mkdir(parents=True, exist_ok=True)
        spectrum_screen.write_preview(screen, preview)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="6912-byte SCR template")
    parser.add_argument("--preview", type=Path, help="256x192 PNG template")
    parser.add_argument("--title", default="APPLICATION")
    args = parser.parse_args(argv)
    try:
        write_template(args.output, args.preview, args.title)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
