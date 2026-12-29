"""Generate the app icons from the brand mark in the sidebar (ticket 03, C12).

The mark is the one in ``.mc-brand-mark``: a diamond outline with a small solid
diamond inside, in the theme accent colour. No Wizards or Scryfall artwork.
Pure standard library: ``uv run scripts/make_icons.py``.
"""

import struct
import zlib
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "src" / "magic_collector" / "static"
ACCENT = (89, 128, 166)  # --ac, light theme
TILE_BG = (242, 242, 243)  # --bg, light theme

# Half-diagonal of the outer diamond, ring thickness and inner diamond, as
# fractions of the icon size. Proportions follow the CSS (18px box, 6px core),
# with a thicker ring so it stays legible at 16px.
OUTER, RING, CORE = 0.47, 0.13, 0.47 / 3


def _pixel(u, v, outer, background):
    """Colour at unit-square coordinates, or None for transparent."""
    d = abs(u - 0.5) + abs(v - 0.5)
    if d <= outer * CORE / OUTER or outer - RING * outer / OUTER <= d <= outer:
        return ACCENT
    return background


def render(size, outer, background, samples=4):
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            acc, n = [0, 0, 0, 0], samples * samples
            for sy in range(samples):
                for sx in range(samples):
                    col = _pixel(
                        (x + (sx + 0.5) / samples) / size,
                        (y + (sy + 0.5) / samples) / size,
                        outer,
                        background,
                    )
                    if col:
                        acc[0] += col[0]
                        acc[1] += col[1]
                        acc[2] += col[2]
                        acc[3] += 1
            a = acc[3]
            row += bytes(
                (acc[0] // a, acc[1] // a, acc[2] // a, 255 * a // n) if a else (0, 0, 0, 0)
            )
        rows.append(bytes(row))
    return rows


def png_bytes(size, outer=OUTER, background=None):
    raw = b"".join(b"\x00" + r for r in render(size, outer, background))

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def ico_bytes(sizes):
    images = [png_bytes(s) for s in sizes]
    out = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for s, img in zip(sizes, images, strict=True):
        out += struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(img), offset)
        offset += len(img)
    return out + b"".join(images)


if __name__ == "__main__":
    # Browser tabs: transparent, mark fills the icon.
    for name, size in [("favicon-16x16.png", 16), ("favicon-32x32.png", 32)]:
        (STATIC / name).write_bytes(png_bytes(size))
    (STATIC / "favicon.ico").write_bytes(ico_bytes([16, 32]))
    # Home-screen icons: opaque tile, mark inside the safe zone.
    for name, size in [
        ("android-chrome-192x192.png", 192),
        ("android-chrome-512x512.png", 512),
        ("apple-touch-icon.png", 180),
    ]:
        (STATIC / name).write_bytes(png_bytes(size, outer=0.30, background=TILE_BG))
    print("icons written to", STATIC)
