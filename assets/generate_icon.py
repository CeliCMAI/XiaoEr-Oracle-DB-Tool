"""
Generate the XiaoEr logo in pure Python (standard library only).

Outputs:
  assets/logo.png  - 256x256 PNG used inside the application header
  assets/icon.ico  - multi-size Windows icon (16, 32, 48, 256) used for the EXE

Design: rounded-square teal-to-navy gradient, a white bold "X" (XiaoEr) and a
small database-cylinder badge in the lower-right corner (Oracle DB).
"""

import math
import struct
import zlib
from pathlib import Path

ICON_SIZES = (16, 32, 48, 256)
SUPERSAMPLE = 2  # 2x2 samples per pixel for smooth edges


def _lerp(a, b, t):
    return a + (b - a) * t


def _rounded_box_sd(x, y, s, radius):
    """Signed distance to a rounded square covering [0, s] x [0, s]."""
    cx = cy = s / 2.0
    half = s / 2.0 - radius
    qx = abs(x - cx) - half
    qy = abs(y - cy) - half
    outside = math.hypot(max(qx, 0.0), max(qy, 0.0))
    inside = min(max(qx, qy), 0.0)
    return outside + inside - radius


def _segment_distance(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    length_sq = vx * vx + vy * vy
    t = 0.0 if length_sq == 0 else max(0.0, min(1.0, (wx * vx + wy * vy) / length_sq))
    dx, dy = ax + t * vx - px, ay + t * vy - py
    return math.hypot(dx, dy)


def _coverage(dist, edge_width=0.8):
    """Anti-aliased coverage from a signed distance (negative = inside)."""
    t = (edge_width / 2.0 - dist) / edge_width
    return max(0.0, min(1.0, t))


def _render_pixel(x, y, s):
    """Return (r, g, b, a) for a point in an s x s canvas."""
    # Rounded-square background mask
    bg_alpha = _coverage(_rounded_box_sd(x, y, s, s * 0.22))
    if bg_alpha <= 0.0:
        return (0, 0, 0, 0)

    # Diagonal gradient: teal (top-left) -> navy (bottom-right)
    t = (x + y) / (2.0 * s)
    r = _lerp(14, 30, t)
    g = _lerp(165, 58, t)
    b = _lerp(164, 138, t)

    # Bold white "X"
    stroke = s * 0.085
    lo, hi = s * 0.27, s * 0.73
    d1 = _segment_distance(x, y, lo, lo, hi, hi) - stroke / 2.0
    d2 = _segment_distance(x, y, hi, lo, lo, hi) - stroke / 2.0
    x_alpha = max(_coverage(d1, s * 0.01), _coverage(d2, s * 0.01))

    # Database cylinder badge (lower-right), drawn as a darker plate with a light body
    bx, by = s * 0.73, s * 0.73
    br = s * 0.17
    cyl_top = by - br * 0.55
    cyl_bot = by + br * 0.55
    in_body = abs(x - bx) <= br and cyl_top <= y <= cyl_bot
    dist_top = math.hypot((x - bx) / br, (y - cyl_top) / (br * 0.38)) - 1.0
    dist_bot = math.hypot((x - bx) / br, (y - cyl_bot) / (br * 0.38)) - 1.0
    cyl_sd = min(dist_top, dist_bot)
    if in_body:
        cyl_sd = min(cyl_sd, -1.0)
    else:
        cyl_sd = min(cyl_sd, max(abs(x - bx) - br, 0.0) + max(0.0, cyl_top - y, y - cyl_bot))
    cyl_alpha = _coverage(cyl_sd * br, s * 0.01)
    if cyl_alpha > 0.0:
        # Cylinder: white rim, cyan fill
        ring = abs(dist_top) < 0.25 or abs(dist_bot) < 0.25
        fr, fg, fb = (255, 255, 255) if ring else (125, 240, 235)
        r = _lerp(r, fr, cyl_alpha)
        g = _lerp(g, fg, cyl_alpha)
        b = _lerp(b, fb, cyl_alpha)

    r = _lerp(r, 255, x_alpha)
    g = _lerp(g, 255, x_alpha)
    b = _lerp(b, 255, x_alpha)

    return (int(r), int(g), int(b), int(bg_alpha * 255))


def render_rgba(size: int) -> bytes:
    """Render the logo as raw RGBA rows (top-down)."""
    samples = SUPERSAMPLE
    rows = bytearray()
    for py in range(size):
        for px in range(size):
            acc_r = acc_g = acc_b = acc_a = 0
            for sy in range(samples):
                for sx in range(samples):
                    x = px + (sx + 0.5) / samples
                    y = py + (sy + 0.5) / samples
                    r, g, b, a = _render_pixel(x, y, size)
                    # Premultiply for correct averaging
                    acc_r += r * a
                    acc_g += g * a
                    acc_b += b * a
                    acc_a += a
            n = samples * samples
            if acc_a == 0:
                rows.extend(b"\x00\x00\x00\x00")
            else:
                rows.extend(bytes((
                    acc_r // acc_a,
                    acc_g // acc_a,
                    acc_b // acc_a,
                    acc_a // n,
                )))
    return bytes(rows)


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def encode_png(size: int, rgba: bytes) -> bytes:
    """Encode raw RGBA rows as a PNG file."""
    raw = bytearray()
    stride = size * 4
    for y in range(size):
        raw.append(0)  # filter type: none
        raw.extend(rgba[y * stride:(y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _png_chunk(b"IEND", b"")
    )


def create_logo_png(file_path: Path, size: int = 256):
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_bytes(encode_png(size, render_rgba(size)))


def create_ico(file_path: Path):
    """Write a multi-size .ico whose entries are PNG-compressed images."""
    images = [(s, encode_png(s, render_rgba(s))) for s in ICON_SIZES]

    header = struct.pack("<HHH", 0, 1, len(images))
    entries = b""
    offset = 6 + 16 * len(images)
    blobs = b""
    for size, png in images:
        dim = 0 if size >= 256 else size  # 0 means 256 in ICO directory
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        blobs += png

    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_bytes(header + entries + blobs)


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    logo = root / "assets" / "logo.png"
    ico = root / "assets" / "icon.ico"
    create_logo_png(logo)
    create_ico(ico)
    print(f"Created logo at {logo}")
    print(f"Created icon at {ico}")
