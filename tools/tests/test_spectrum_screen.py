import re
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from tools.spectrum_screen import (
    INSTALLER_ATTR,
    INSTALLER_PANEL_PALETTES,
    INSTALLER_PANEL_MAX_WIDTH,
    INSTALLER_PANEL_WIDTH,
    INSTALLER_PANEL_X,
    SCR_SIZE,
    _SIG,
    _IKKLE_FONT,
    _bitmap_offset,
    compile_screen,
    compile_screen_report,
    convert_pixels,
    decode_png,
    fit_pixels,
    installer_overlay,
    installer_panel_geometry,
    installer_panel_x,
    rcs_screen,
    write_preview,
)


def chunk(kind, data):
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def png(
    rows,
    color_type=2,
    filt=0,
    *,
    bit_depth=8,
    interlace=0,
    extra_chunks=(),
    encoded=False,
    width=256,
    height=192,
):
    raw = b"".join(rows) if encoded else b"".join(bytes([filt]) + row for row in rows)

    return (
        _SIG
        + chunk(
            b"IHDR",
            struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, interlace),
        )
        + b"".join(extra_chunks)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


class SpectrumScreenTests(unittest.TestCase):
    def test_preview_font_matches_embedded_installer_glyphs(self):
        source = (
            Path(__file__).parents[2] / "driver" / "installer" / "installer_ui.asm"
        ).read_text(encoding="ascii")
        values = bytes(
            int(value, 16)
            for value in re.findall(
                r"\$([0-9A-Fa-f]{2})", source.split("ui_font:", 1)[1]
            )
        )
        expected = b"".join(
            _IKKLE_FONT[(ord(char) - 32) * 3 : (ord(char) - 32) * 3 + 3]
            for char in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-."
        ) + b"\0\0\x09"
        self.assertEqual(expected, values)

    def test_scr_passthrough_and_size(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.scr"
            p.write_bytes(bytes(range(256)) * 27)
            self.assertEqual(compile_screen(p), p.read_bytes())
            p.write_bytes(b"x")
            with self.assertRaises(ValueError):
                compile_screen(p)

    def test_layout_and_deterministic_rgb(self):
        px = [[(255, 0, 0)] * 256 for _ in range(192)]
        a = convert_pixels(px)
        self.assertEqual(a, convert_pixels(px))
        self.assertEqual(a[6144], 2)  # black paper, red ink
        self.assertEqual(a[_bitmap_offset(0, 0)], 255)
        self.assertEqual(a[_bitmap_offset(63, 0)], 255)

    def test_png_decode_filter_and_preview(self):
        # Filter 0 image, plus grayscale support.
        row = bytes([255, 0, 0]) * 256
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.png"
            p.write_bytes(png([row] * 192))
            self.assertEqual(decode_png(p)[0][0], (255, 0, 0))
            scr = compile_screen(p)
            out = Path(d) / "preview.png"
            write_preview(scr, out)
            self.assertTrue(out.read_bytes().startswith(_SIG))
            self.assertEqual(struct.unpack(">II", out.read_bytes()[16:24]), (256, 192))

    def test_png_is_adapted_with_an_explicit_report(self):
        row = bytes([255, 0, 0]) * 320
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "wide.png"
            p.write_bytes(png([row] * 200, width=320, height=200))
            result = compile_screen_report(p)
            self.assertEqual(len(result.screen), SCR_SIZE)
            self.assertEqual(
                result.notice,
                "adapted PNG 320x200 to 256x160, centred on a 256x192 black canvas",
            )

    def test_smaller_png_keeps_its_natural_size(self):
        pixels = [[(255, 0, 0)] * 64 for _ in range(48)]
        fitted, notice = fit_pixels(pixels)

        self.assertEqual(notice, "adapted PNG 64x48 to 64x48, centred on a 256x192 black canvas")
        self.assertEqual(fitted[72][96], (255, 0, 0))
        self.assertEqual(fitted[71][96], (0, 0, 0))

    def test_rcs_screen_is_a_complete_bitmap_permutation(self):
        source = bytes(range(256)) * 27
        transformed = rcs_screen(source)

        self.assertEqual(sorted(transformed[:6144]), sorted(source[:6144]))
        self.assertEqual(transformed[6144:], source[6144:])

    def test_png_all_filters_and_color_types(self):
        # Exercise each unfilter branch using a deliberately varying row.
        source = bytes((i * 17) & 255 for i in range(256 * 3))
        for filt in range(5):
            encoded = bytearray()
            previous = bytearray(len(source))
            bpp = 3
            for rowno in range(192):
                current = bytearray((v + rowno * 3) & 255 for v in source)
                encoded.append(filt)
                for i, value in enumerate(current):
                    left = current[i - bpp] if i >= bpp else 0
                    up = previous[i]
                    ul = previous[i - bpp] if i >= bpp else 0
                    if filt == 0:
                        predictor = 0
                    elif filt == 1:
                        predictor = left
                    elif filt == 2:
                        predictor = up
                    elif filt == 3:
                        predictor = (left + up) // 2
                    else:
                        p = left + up - ul
                        distances = (abs(p - left), abs(p - up), abs(p - ul))
                        predictor = (left, up, ul)[distances.index(min(distances))]
                    encoded.append((value - predictor) & 255)
                previous = current
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / ("filter%d.png" % filt)
                p.write_bytes(
                    png(
                        [
                            bytes(encoded[i : i + 1 + len(source)])
                            for i in range(0, len(encoded), 1 + len(source))
                        ],
                        encoded=True,
                    )
                )
                self.assertEqual(decode_png(p)[0][0], tuple(source[:3]))

        # grayscale, grayscale+alpha, RGBA, and indexed palette.
        with tempfile.TemporaryDirectory() as d:
            cases = (
                (0, bytes([123]) * 256),
                (4, bytes([123, 77]) * 256),
                (6, bytes([1, 2, 3, 255]) * 256),
            )
            for ctype, row in cases:
                p = Path(d) / ("c%d.png" % ctype)
                p.write_bytes(png([row] * 192, ctype))
                expected = 37 if ctype == 4 else 1 if ctype == 6 else 123
                self.assertEqual(decode_png(p)[0][0][0], expected)
            p = Path(d) / "alpha.png"
            p.write_bytes(png([bytes([200, 100, 50, 0]) * 256] * 192, 6))
            self.assertEqual(decode_png(p)[0][0], (0, 0, 0))
            grayscale_transparency = chunk(b"tRNS", b"\x00\x7b")
            p = Path(d) / "gray-trns.png"
            p.write_bytes(
                png(
                    [bytes([123]) * 256] * 192,
                    0,
                    extra_chunks=(grayscale_transparency,),
                )
            )
            self.assertEqual(decode_png(p)[0][0], (0, 0, 0))
            rgb_transparency = chunk(b"tRNS", b"\x00\x01\x00\x02\x00\x03")
            p = Path(d) / "rgb-trns.png"
            p.write_bytes(
                png(
                    [bytes([1, 2, 3]) * 256] * 192,
                    2,
                    extra_chunks=(rgb_transparency,),
                )
            )
            self.assertEqual(decode_png(p)[0][0], (0, 0, 0))
            p = Path(d) / "indexed.png"
            palette_data = bytes((9, 8, 7, 1, 2, 3))
            palette = (
                struct.pack(">I", 6)
                + b"PLTE"
                + palette_data
                + struct.pack(">I", zlib.crc32(b"PLTE" + palette_data) & 0xFFFFFFFF)
            )
            p.write_bytes(png([bytes([0]) * 256] * 192, 3, extra_chunks=(palette,)))
            self.assertEqual(decode_png(p)[0][0], (9, 8, 7))

    def test_png_rejects_unsupported_depth_interlace_and_crc(self):
        row = bytes([0, 0, 0]) * 256
        with tempfile.TemporaryDirectory() as d:
            for name, data in (
                ("depth.png", png([row] * 192, bit_depth=4)),
                ("interlace.png", png([row] * 192, interlace=1)),
            ):
                p = Path(d) / name
                p.write_bytes(data)
                with self.assertRaises(ValueError):
                    decode_png(p)
            bad = bytearray(png([row] * 192))
            bad[-5] ^= 1
            p = Path(d) / "crc.png"
            p.write_bytes(bad)
            with self.assertRaises(ValueError):
                decode_png(p)

    def test_fixed_overlay_does_not_modify_the_source_or_other_attributes(self):
        source = bytes(range(256)) * 27
        out = installer_overlay(source, "bottom")
        self.assertEqual(source, bytes(range(256)) * 27)
        for row in range(24):
            for col in range(32):
                actual = out[6144 + row * 32 + col]
                if row in (21, 22) and INSTALLER_PANEL_X <= col < (
                    INSTALLER_PANEL_X + INSTALLER_PANEL_WIDTH
                ):
                    self.assertEqual(actual, INSTALLER_ATTR)
                else:
                    self.assertEqual(actual, source[6144 + row * 32 + col])
        with self.assertRaisesRegex(ValueError, "top.*bottom"):
            installer_overlay(source, "middle")

    def test_fixed_overlay_supports_offset_and_independent_palettes(self):
        source = bytes(range(256)) * 27
        out = installer_overlay(
            source,
            "top",
            bar_palette="yellow-on-black",
            text_palette="white-on-black",
        )
        for row in range(24):
            for col in range(32):
                actual = out[6144 + row * 32 + col]
                if row == 1 and INSTALLER_PANEL_X <= col < (
                    INSTALLER_PANEL_X + INSTALLER_PANEL_WIDTH
                ):
                    self.assertEqual(
                        actual, INSTALLER_PANEL_PALETTES["yellow-on-black"]
                    )
                elif row == 2 and INSTALLER_PANEL_X <= col < (
                    INSTALLER_PANEL_X + INSTALLER_PANEL_WIDTH
                ):
                    self.assertEqual(
                        actual, INSTALLER_PANEL_PALETTES["white-on-black"]
                    )
                else:
                    self.assertEqual(actual, source[6144 + row * 32 + col])
        with self.assertRaisesRegex(ValueError, "ink.*paper.*ZX"):
            installer_overlay(source, "top", palette="invalid")
        with self.assertRaisesRegex(ValueError, "outside"):
            installer_overlay(source, "bottom", row_offset=2)

    def test_identity_sets_one_static_panel_geometry(self):
        identity = "DEMO_APP 1.2.3-DEV.4"
        panel_x, panel_width = installer_panel_geometry(identity)
        self.assertEqual(panel_x, installer_panel_x(panel_width))
        self.assertGreater(panel_width, INSTALLER_PANEL_WIDTH)

        source = bytes(range(256)) * 27
        out = installer_overlay(
            source,
            "bottom",
            status=identity,
            panel_width=panel_width,
        )
        for col in range(32):
            actual = out[6144 + 22 * 32 + col]
            if panel_x <= col < panel_x + panel_width:
                self.assertEqual(actual, INSTALLER_ATTR)
            else:
                self.assertEqual(actual, source[6144 + 22 * 32 + col])

        maximum = INSTALLER_PANEL_MAX_WIDTH * 2 - 2
        with self.assertRaisesRegex(ValueError, f"at most {maximum}"):
            installer_panel_geometry("X" * (maximum + 1))


if __name__ == "__main__":
    unittest.main()
