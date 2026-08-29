"""Compile PNG artwork (or raw .scr) into a ZX Spectrum loading screen."""

from __future__ import annotations

import argparse
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

WIDTH, HEIGHT = 256, 192
SCR_SIZE = 6912
INSTALLER_PANEL_X = 12
INSTALLER_PANEL_WIDTH = 8
INSTALLER_PANEL_MAX_WIDTH = 30
INSTALLER_IDENTITY_PADDING = 2
INSTALLER_PANEL_ROWS = {"top": 1, "bottom": 21}
ZX_COLOR_CODES = {
    "black": 0,
    "blue": 1,
    "red": 2,
    "magenta": 3,
    "green": 4,
    "cyan": 5,
    "yellow": 6,
    "white": 7,
}
INSTALLER_PANEL_PALETTES = {
    f"{ink}-on-{paper}": 0x40 | ink_code | (paper_code << 3)
    for ink, ink_code in ZX_COLOR_CODES.items()
    for paper, paper_code in ZX_COLOR_CODES.items()
}
INSTALLER_ATTR = INSTALLER_PANEL_PALETTES["white-on-black"]
_SIG = b"\x89PNG\r\n\x1a\n"
_COLORS = (
    (0, 0, 0),
    (0, 0, 205),
    (205, 0, 0),
    (205, 0, 205),
    (0, 205, 0),
    (0, 205, 205),
    (205, 205, 0),
    (205, 205, 205),
)
_PALETTE = _COLORS + tuple(
    (min(255, r + 85), min(255, g + 85), min(255, b + 85)) for r, g, b in _COLORS
)
_IKKLE_LUT = (0x00, 0x22, 0x44, 0x55, 0x66, 0x88, 0xAA, 0xCC, 0xEE, 0xFF)
_IKKLE_FONT = bytes.fromhex(
    "000000 555505 066000 068686 285818 614756 262674 250000 255552 522225 "
    "062826 022822 000225 000800 000077 112255 266862 272228 261258 812162 "
    "566811 857117 457662 811222 262662 266417 005005 020225 012521 008080 "
    "052125 261202 268852 266866 767667 455554 766667 857558 857555 265862 "
    "668666 822228 411162 668766 555558 688866 866666 266662 766755 266674 "
    "766766 452162 822222 666668 666662 668882 662666 666222 812258"
)


@dataclass(frozen=True)
class ScreenCompilation:
    screen: bytes
    notice: str | None = None


def _unfilter(
    data: bytes, width: int, height: int, stride: int, bpp: int
) -> list[bytes]:
    rows: list[bytes] = []
    pos = 0
    previous = bytearray(stride)
    for _ in range(height):
        if pos + stride + 1 > len(data):
            raise ValueError("truncated PNG image data")
        kind, raw = data[pos], bytearray(data[pos + 1 : pos + 1 + stride])
        pos += stride + 1
        if kind not in range(5):
            raise ValueError("unsupported PNG filter")
        for i in range(stride):
            left = raw[i - bpp] if i >= bpp else 0
            up = previous[i]
            ul = previous[i - bpp] if i >= bpp else 0
            if kind == 1:
                raw[i] = (raw[i] + left) & 255
            elif kind == 2:
                raw[i] = (raw[i] + up) & 255
            elif kind == 3:
                raw[i] = (raw[i] + ((left + up) // 2)) & 255
            elif kind == 4:
                p = left + up - ul
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - ul)
                raw[i] = (
                    raw[i] + (left if pa <= pb and pa <= pc else up if pb <= pc else ul)
                ) & 255
        rows.append(bytes(raw))
        previous = raw
    if pos != len(data):
        raise ValueError("extra PNG image data")
    return rows


def decode_png(path_or_data: Path | str | bytes) -> list[list[tuple[int, int, int]]]:
    """Decode supported 8-bit, non-interlaced PNG into RGB pixels."""
    data = (
        Path(path_or_data).read_bytes()
        if isinstance(path_or_data, (Path, str))
        else path_or_data
    )
    if not data.startswith(_SIG):
        raise ValueError("not a PNG")
    pos = 8
    ihdr = None
    palette = None
    transparency = None
    idat = bytearray()
    seen_iend = False
    while pos + 12 <= len(data):
        n = struct.unpack_from(">I", data, pos)[0]
        typ = data[pos + 4 : pos + 8]
        end = pos + 12 + n
        if end > len(data):
            raise ValueError("truncated PNG chunk")
        payload = data[pos + 8 : pos + 8 + n]
        if (zlib.crc32(typ + payload) & 0xFFFFFFFF) != struct.unpack_from(
            ">I", data, pos + 8 + n
        )[0]:
            raise ValueError("bad PNG CRC")
        if typ == b"IHDR":
            if n != 13 or ihdr is not None:
                raise ValueError("invalid PNG header")
            ihdr = struct.unpack(">IIBBBBB", payload)
        elif typ == b"PLTE":
            if n == 0 or n > 768 or n % 3:
                raise ValueError("invalid PNG palette")
            palette = [tuple(payload[i : i + 3]) for i in range(0, n, 3)]
        elif typ == b"tRNS":
            transparency = payload
        elif typ == b"IDAT":
            idat += payload
        elif typ == b"IEND":
            seen_iend = True
            break
        pos = end
    if ihdr is None or not seen_iend:
        raise ValueError("incomplete PNG")
    w, h, depth, ctype, comp, filt, interlace = ihdr
    if w < 1 or h < 1:
        raise ValueError("PNG dimensions must be positive")
    if depth != 8 or interlace != 0 or comp != 0 or filt != 0:
        raise ValueError("unsupported PNG format")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None:
        raise ValueError("unsupported PNG color type")
    if ctype == 3 and (not palette or len(palette) > 256):
        raise ValueError("indexed PNG has no valid palette")
    if transparency is not None:
        valid_transparency = (
            (ctype == 0 and len(transparency) == 2)
            or (ctype == 2 and len(transparency) == 6)
            or (
                ctype == 3 and palette is not None and len(transparency) <= len(palette)
            )
        )
        if not valid_transparency:
            raise ValueError("invalid PNG transparency")
    try:
        inflated = zlib.decompress(bytes(idat))
    except zlib.error as error:
        raise ValueError(f"invalid PNG image data: {error}") from error
    rows = _unfilter(inflated, w, h, w * channels, channels)
    grayscale_transparent = (
        int.from_bytes(transparency, "big")
        if transparency is not None and ctype == 0
        else None
    )
    rgb_transparent = (
        tuple(
            int.from_bytes(transparency[index : index + 2], "big")
            for index in range(0, 6, 2)
        )
        if transparency is not None and ctype == 2
        else None
    )
    out = []
    for row in rows:
        pixels = []
        for x in range(w):
            vals = row[x * channels : (x + 1) * channels]
            if ctype == 0:
                alpha = 0 if vals[0] == grayscale_transparent else 255
                rgb = ((vals[0] * alpha + 127) // 255,) * 3
            elif ctype == 2:
                alpha = 0 if rgb_transparent == tuple(vals) else 255
                rgb = tuple((value * alpha + 127) // 255 for value in vals)
            elif ctype == 3:
                if vals[0] >= len(palette):
                    raise ValueError("palette index out of range")
                rgb = palette[vals[0]]
                alpha = (
                    transparency[vals[0]]
                    if transparency is not None and vals[0] < len(transparency)
                    else 255
                )
                rgb = tuple((value * alpha + 127) // 255 for value in rgb)
            elif ctype == 4:
                value, alpha = vals
                rgb = ((value * alpha + 127) // 255,) * 3
            else:
                alpha = vals[3]
                rgb = tuple((value * alpha + 127) // 255 for value in vals[:3])
            pixels.append(rgb)
        out.append(pixels)
    return out


def fit_pixels(
    pixels: list[list[tuple[int, int, int]]]
) -> tuple[list[list[tuple[int, int, int]]], str | None]:
    """Place artwork on a 256x192 canvas, shrinking only when it is too large."""
    source_h = len(pixels)
    source_w = len(pixels[0]) if pixels else 0
    if source_w < 1 or source_h < 1 or any(len(row) != source_w for row in pixels):
        raise ValueError("image rows must have consistent positive dimensions")
    if (source_w, source_h) == (WIDTH, HEIGHT):
        return pixels, None
    if source_w <= WIDTH and source_h <= HEIGHT:
        fitted_w, fitted_h = source_w, source_h
    elif WIDTH * source_h <= HEIGHT * source_w:
        fitted_w = WIDTH
        fitted_h = max(1, source_h * WIDTH // source_w)
    else:
        fitted_h = HEIGHT
        fitted_w = max(1, source_w * HEIGHT // source_h)
    left = (WIDTH - fitted_w) // 2
    top = (HEIGHT - fitted_h) // 2
    fitted = [[(0, 0, 0)] * WIDTH for _ in range(HEIGHT)]
    for y in range(fitted_h):
        source_row = pixels[y * source_h // fitted_h]
        target_row = fitted[top + y]
        for x in range(fitted_w):
            target_row[left + x] = source_row[x * source_w // fitted_w]
    notice = (
        f"adapted PNG {source_w}x{source_h} to {fitted_w}x{fitted_h}, "
        f"centred on a {WIDTH}x{HEIGHT} black canvas"
    )
    return fitted, notice


def rcs_screen(scr: bytes) -> bytes:
    """Reorder a SCR for the integrated RCS+ZX0 screen decoder."""
    if len(scr) != SCR_SIZE:
        raise ValueError("SCR must be 6912 bytes")
    result = bytearray(SCR_SIZE)
    for logical in range(6144):
        address = 0x4000 + logical
        high, low = address >> 8, address & 0xFF
        physical_high = ((high ^ low) & 0xF8) ^ low
        physical_low = physical_high ^ high ^ low
        physical_low = ((physical_low << 2) | (physical_low >> 6)) & 0xFF
        physical = (physical_high << 8) | physical_low
        result[logical] = scr[physical - 0x4000]
    result[6144:] = scr[6144:]
    return bytes(result)


def _bitmap_offset(y: int, xb: int) -> int:
    return ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | xb


def convert_pixels(pixels: list[list[tuple[int, int, int]]]) -> bytes:
    if len(pixels) != HEIGHT or any(len(r) != WIDTH for r in pixels):
        raise ValueError("screen must be 256x192")
    bitmap = bytearray(6144)
    attrs = bytearray(768)
    for cy in range(24):
        for cx in range(32):
            cell = [
                pixels[y][x]
                for y in range(cy * 8, cy * 8 + 8)
                for x in range(cx * 8, cx * 8 + 8)
            ]
            # Most loading screens have broad flat areas.  Collapsing repeated
            # RGB values keeps the exhaustive, deterministic choice inexpensive.
            counts = {}
            for rgb in cell:
                counts[rgb] = counts.get(rgb, 0) + 1
            best = None
            for bright in range(2):
                base = bright * 8
                for paper in range(8):
                    for ink in range(8):
                        pcol, icol = _PALETTE[base + paper], _PALETTE[base + ink]
                        score = sum(
                            n
                            * min(
                                sum((a - b) ** 2 for a, b in zip(rgb, pcol)),
                                sum((a - b) ** 2 for a, b in zip(rgb, icol)),
                            )
                            for rgb, n in counts.items()
                        )
                        key = (score, bright, paper, ink)
                        if best is None or key < best[0]:
                            best = (key, bright, paper, ink)
            _, bright, paper, ink = best
            attrs[cy * 32 + cx] = (bright << 6) | (paper << 3) | ink
            pcol, icol = _PALETTE[bright * 8 + paper], _PALETTE[bright * 8 + ink]
            for yy in range(8):
                bits = 0
                for xx in range(8):
                    rgb = pixels[cy * 8 + yy][cx * 8 + xx]
                    dpaper = sum((a - b) ** 2 for a, b in zip(rgb, pcol))
                    dink = sum((a - b) ** 2 for a, b in zip(rgb, icol))
                    if dink <= dpaper:
                        bits |= 0x80 >> xx
                bitmap[_bitmap_offset(cy * 8 + yy, cx)] = bits
    return bytes(bitmap + attrs)


def _set_pixel(screen: bytearray, x: int, y: int) -> None:
    screen[_bitmap_offset(y, x // 8)] |= 0x80 >> (x & 7)


def _installer_glyph(char: str) -> bytes:
    char = char.upper()
    if char == "_":
        return b"\0\0\x09"
    if char not in " -.0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        raise ValueError(f"unsupported installer text character: {char!r}")
    offset = (ord(char) - 32) * 3
    return _IKKLE_FONT[offset : offset + 3]


def installer_panel_x(panel_width: int) -> int:
    if (
        isinstance(panel_width, bool)
        or not isinstance(panel_width, int)
        or not INSTALLER_PANEL_WIDTH <= panel_width <= INSTALLER_PANEL_MAX_WIDTH
    ):
        raise ValueError(
            "installer panel width must be "
            f"{INSTALLER_PANEL_WIDTH}..{INSTALLER_PANEL_MAX_WIDTH} cells"
        )
    return (32 - panel_width) // 2


def installer_panel_geometry(identity: str) -> tuple[int, int]:
    identity = identity.upper()
    if not identity:
        raise ValueError("installer identity must not be empty")
    for char in identity:
        _installer_glyph(char)
    panel_width = max(
        INSTALLER_PANEL_WIDTH,
        (len(identity) + INSTALLER_IDENTITY_PADDING + 1) // 2,
    )
    if panel_width > INSTALLER_PANEL_MAX_WIDTH:
        maximum = INSTALLER_PANEL_MAX_WIDTH * 2 - INSTALLER_IDENTITY_PADDING
        raise ValueError(f"installer identity must be at most {maximum} characters")
    return installer_panel_x(panel_width), panel_width


def installer_panel_row(placement: str, row_offset: int = 0) -> int:
    if placement not in INSTALLER_PANEL_ROWS:
        raise ValueError("installer placement must be 'top' or 'bottom'")
    if isinstance(row_offset, bool) or not isinstance(row_offset, int):
        raise ValueError("installer row_offset must be an integer")
    row = INSTALLER_PANEL_ROWS[placement] + row_offset
    if not 0 <= row <= 22:
        raise ValueError("installer row_offset places the panel outside the screen")
    return row


def installer_overlay(
    scr: bytes,
    placement: str,
    *,
    row_offset: int = 0,
    palette: str = "white-on-black",
    bar_palette: str | None = None,
    text_palette: str | None = None,
    status: str = "INSTALLING",
    progress: int = 5,
    panel_width: int = INSTALLER_PANEL_WIDTH,
) -> bytes:
    """Render one artifact's fixed runtime UI over an immutable SCR copy."""
    if len(scr) != SCR_SIZE:
        raise ValueError("SCR must be 6912 bytes")
    panel_row = installer_panel_row(placement, row_offset)
    panel_x = installer_panel_x(panel_width)
    bar_palette = palette if bar_palette is None else bar_palette
    text_palette = palette if text_palette is None else text_palette
    for value in (bar_palette, text_palette):
        if value not in INSTALLER_PANEL_PALETTES:
            raise ValueError(
                "installer palette must be '<ink>-on-<paper>' using a ZX colour"
            )
    status = status.upper()
    if len(status) > panel_width * 2:
        raise ValueError("installer status does not fit its compiled panel width")
    glyphs = tuple(_installer_glyph(char) for char in status)
    if not 0 <= progress <= 8:
        raise ValueError("installer progress must be between 0 and 8")

    result = bytearray(scr)
    blank_pixels = bytes(panel_width)
    panel_attrs = (
        INSTALLER_PANEL_PALETTES[bar_palette],
        INSTALLER_PANEL_PALETTES[text_palette],
    )
    for row, attribute in zip((panel_row, panel_row + 1), panel_attrs):
        start = 6144 + row * 32 + panel_x
        result[start : start + panel_width] = bytes((attribute,)) * panel_width
        for y in range(row * 8, row * 8 + 8):
            offset = _bitmap_offset(y, panel_x)
            result[offset : offset + panel_width] = blank_pixels

    left = panel_x * 8 + 4
    right = (panel_x + panel_width) * 8 - 5
    top = panel_row * 8 + 2
    bottom = top + 3
    for x in range(left, right + 1):
        _set_pixel(result, x, top)
        _set_pixel(result, x, bottom)
    interior = right - left - 1
    fill = (interior * progress + 4) // 8
    for y in range(top + 1, bottom):
        _set_pixel(result, left, y)
        _set_pixel(result, right, y)
        for x in range(left + 1, left + 1 + fill):
            _set_pixel(result, x, y)

    text_x = panel_x * 8 + (panel_width * 8 - len(status) * 4) // 2
    text_y = (panel_row + 1) * 8 + 1
    for glyph in glyphs:
        rows = tuple(nibble for byte in glyph for nibble in (byte >> 4, byte & 15))
        for dy, nibble in enumerate(rows):
            bits = _IKKLE_LUT[nibble] >> 4
            for dx in range(4):
                if bits & (8 >> dx):
                    _set_pixel(result, text_x + dx, text_y + dy)
        text_x += 4
    return bytes(result)


def compile_screen_report(source: Path | str) -> ScreenCompilation:
    """Compile artwork without reserving or modifying installer UI cells."""
    path = Path(source)
    if path.suffix.lower() == ".scr":
        data = path.read_bytes()
        if len(data) != SCR_SIZE:
            raise ValueError("SCR must be exactly 6912 bytes")
        return ScreenCompilation(data)
    if path.suffix.lower() == ".png":
        pixels, notice = fit_pixels(decode_png(path))
        return ScreenCompilation(convert_pixels(pixels), notice)
    raise ValueError("source must end in .scr or .png")


def compile_screen(source: Path | str) -> bytes:
    return compile_screen_report(source).screen


def _png_rgb(pixels: bytes, width: int, height: int) -> bytes:
    raw = b"".join(
        b"\0" + pixels[y * width * 3 : (y + 1) * width * 3] for y in range(height)
    )

    def chunk(t, d):
        return (
            struct.pack(">I", len(d))
            + t
            + d
            + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
        )

    return (
        _SIG
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def write_preview(scr: bytes, output: Path | str) -> None:
    if len(scr) != SCR_SIZE:
        raise ValueError("SCR must be 6912 bytes")
    rgb = bytearray(WIDTH * HEIGHT * 3)
    for y in range(HEIGHT):
        for xb in range(32):
            a = scr[6144 + (y // 8) * 32 + xb]
            ink, paper = (
                _PALETTE[a & 7 | ((a >> 6) & 1) * 8],
                _PALETTE[((a >> 3) & 7) | ((a >> 6) & 1) * 8],
            )
            bits = scr[_bitmap_offset(y, xb)]
            for bit in range(8):
                rgb[
                    (y * WIDTH + xb * 8 + bit) * 3 : (y * WIDTH + xb * 8 + bit + 1) * 3
                ] = bytes(ink if bits & (0x80 >> bit) else paper)
    Path(output).write_bytes(_png_rgb(bytes(rgb), WIDTH, HEIGHT))


def main(argv: Iterable[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("source")
    p.add_argument("output")
    p.add_argument("--preview")
    a = p.parse_args(argv)
    compilation = compile_screen_report(a.source)
    scr = compilation.screen
    Path(a.output).write_bytes(scr)
    if a.preview:
        write_preview(scr, a.preview)
    if compilation.notice:
        print(compilation.notice)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
