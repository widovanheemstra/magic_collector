"""Generate the neutral app icons (no Wizards or Scryfall artwork; ticket 03, C12).

Two overlapping playing cards on a rounded indigo tile. Pure standard library,
so it runs without extra dependencies: ``uv run scripts/make_icons.py``.
"""
import math
import struct
import zlib
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / 'src' / 'magic_collector' / 'static'
BG, CARD_BACK, CARD_FRONT, ACCENT = (63, 81, 181), (197, 202, 233), (255, 255, 255), (63, 81, 181)


def _in_round_rect(x, y, cx, cy, hw, hh, r, angle):
    dx, dy = x - cx, y - cy
    c, s = math.cos(-angle), math.sin(-angle)
    px, py = abs(dx * c - dy * s), abs(dx * s + dy * c)
    qx, qy = px - (hw - r), py - (hh - r)
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) <= r


def _pixel(u, v):
    """Colour at unit-square coordinates, or None for transparent."""
    if not _in_round_rect(u, v, .5, .5, .5, .5, .22, 0):
        return None
    if _in_round_rect(u, v, .58, .5, .20, .29, .04, math.radians(10)):
        # a diamond emblem on the front card
        a = math.radians(10)
        dx, dy = u - .58, v - .5
        rx, ry = dx * math.cos(-a) - dy * math.sin(-a), dx * math.sin(-a) + dy * math.cos(-a)
        return ACCENT if abs(rx) + abs(ry) < .085 else CARD_FRONT
    if _in_round_rect(u, v, .40, .5, .20, .29, .04, math.radians(-14)):
        return CARD_BACK
    return BG


def render(size, samples=4):
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            acc, n = [0, 0, 0, 0], samples * samples
            for sy in range(samples):
                for sx in range(samples):
                    col = _pixel((x + (sx + .5) / samples) / size, (y + (sy + .5) / samples) / size)
                    if col:
                        acc[0] += col[0]; acc[1] += col[1]; acc[2] += col[2]; acc[3] += 1
            a = acc[3]
            row += bytes((acc[0] // a, acc[1] // a, acc[2] // a, 255 * a // n) if a else (0, 0, 0, 0))
        rows.append(bytes(row))
    return rows


def png_bytes(size):
    raw = b''.join(b'\x00' + r for r in render(size))
    def chunk(tag, data):
        body = tag + data
        return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def ico_bytes(sizes):
    images = [png_bytes(s) for s in sizes]
    out = struct.pack('<HHH', 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for s, img in zip(sizes, images):
        out += struct.pack('<BBBBHHII', s, s, 0, 0, 1, 32, len(img), offset)
        offset += len(img)
    return out + b''.join(images)


if __name__ == '__main__':
    for name, size in [('android-chrome-192x192.png', 192), ('android-chrome-512x512.png', 512),
                       ('apple-touch-icon.png', 180), ('favicon-16x16.png', 16),
                       ('favicon-32x32.png', 32)]:
        (STATIC / name).write_bytes(png_bytes(size))
    (STATIC / 'favicon.ico').write_bytes(ico_bytes([16, 32]))
    print('icons written to', STATIC)
