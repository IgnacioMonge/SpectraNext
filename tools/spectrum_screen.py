"""Compile PNG artwork (or raw .scr) into a ZX Spectrum loading screen."""

from __future__ import annotations

import argparse
import struct
import zlib
from pathlib import Path
from typing import Iterable

WIDTH, HEIGHT = 256, 192
SCR_SIZE = 6912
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
    if (w, h) != (WIDTH, HEIGHT):
        raise ValueError("PNG must be exactly 256x192")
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


def apply_progress_bar(scr: bytes, x: int, y: int, width: int) -> bytes:
    if len(scr) != SCR_SIZE:
        raise ValueError("SCR must be 6912 bytes")
    if width == 0:
        return scr
    if width < 0 or x < 0 or y < 0 or x + width > 32 or y + 2 >= 24:
        raise ValueError("installer UI needs bar rows y/y+1 and status row y+2")
    result = bytearray(scr)
    for bar_row in (y, y + 1):
        for col in range(x, x + width):
            result[6144 + bar_row * 32 + col] = 0x46
            for pixel_row in range(bar_row * 8, bar_row * 8 + 8):
                result[_bitmap_offset(pixel_row, col)] = 0
    status_row = y + 2
    for col in range(32):
        result[6144 + status_row * 32 + col] = 0x47
        for pixel_row in range(status_row * 8, status_row * 8 + 8):
            result[_bitmap_offset(pixel_row, col)] = 0
    return bytes(result)


def compile_screen(
    source: Path | str,
    *,
    bar_x: int = 0,
    bar_y: int = 23,
    bar_width: int = 0,
    progress: tuple[int, int, int] | None = None,
) -> bytes:
    """Return a 6912-byte screen; ``progress`` is the (x, y, width) bar rectangle."""
    if progress is not None:
        if len(progress) != 3:
            raise ValueError("progress must be (x, y, width)")
        bar_x, bar_y, bar_width = progress
    path = Path(source)
    if path.suffix.lower() == ".scr":
        data = path.read_bytes()
        if len(data) != SCR_SIZE:
            raise ValueError("SCR must be exactly 6912 bytes")
    elif path.suffix.lower() == ".png":
        data = convert_pixels(decode_png(path))
    else:
        raise ValueError("source must end in .scr or .png")
    return apply_progress_bar(data, bar_x, bar_y, bar_width)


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
    p.add_argument("--bar-x", type=int, default=0)
    p.add_argument("--bar-y", type=int, default=23)
    p.add_argument("--bar-width", type=int, default=0)
    p.add_argument("--preview")
    a = p.parse_args(argv)
    scr = compile_screen(a.source, bar_x=a.bar_x, bar_y=a.bar_y, bar_width=a.bar_width)
    Path(a.output).write_bytes(scr)
    if a.preview:
        write_preview(scr, a.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
