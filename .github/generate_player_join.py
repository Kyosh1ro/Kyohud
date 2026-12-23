"""Build KyoHUD's original player join and shared cell atlas (Python 3)."""
from math import hypot
from pathlib import Path
from struct import pack

OUTPUT = Path(__file__).resolve().parents[1] / 'assets/guis/textures/kyohud/player_join.dds'
WIDTH, HEIGHT = 64, 128
# Logical coordinates match layout.local_backdrop, before HUD scaling.
SPAN, H, SLOPE, HALF_GAP, RADIUS = 48, 98, 26 / 98, 3.5, 5
LENGTH = hypot(1, SLOPE)
RIM = (200, 218, 230)
NIGHT, OPACITY = (18, 26, 34), .91


def coverage(distance):
    # Slightly more than one logical pixel so the ramp survives minification.
    return min(1.0, max(0.0, .5 + distance / 1.25))


def pixel(x, y):
    # x is relative to the centre of the strip. Positive distance is inside.
    axis = (H / 2 - y) * SLOPE
    side = 1 if x < axis else -1
    colour, opacity = NIGHT, OPACITY
    distance = (side * (axis - x) - HALF_GAP) / LENGTH
    cy = RADIUS if y < H / 2 else H - RADIUS
    cx = (H / 2 - cy) * SLOPE - side * (HALF_GAP + RADIUS * LENGTH)
    # Past the tangency, use the circular end instead of the straight line.
    normal = y - cy - SLOPE * (x - cx)
    fade = 1.0
    if (normal < 0 and y < H / 2) or (normal > 0 and y >= H / 2):
        reach = side * (x - cx)
        if reach <= 0:
            return bytes((*reversed(colour), round(255 * opacity)))
        distance = RADIUS - hypot(reach, y - cy)
        fade = min(1, reach)
    fill = coverage(distance)
    rim = .32 * fade * (fill - coverage(distance - 1))
    base = opacity * (fill - rim)
    alpha = base + rim
    # Straight alpha with edge-colour bleed prevents black filtering fringes.
    rgb = [round((c * base + r * rim) / alpha) if alpha else r for c, r in zip(colour, RIM)]
    return bytes((*reversed(rgb), round(255 * alpha)))


def header(width=WIDTH, height=HEIGHT):
    # DDSD_CAPS | HEIGHT | WIDTH | PITCH | PIXELFORMAT; one BGRA8 level.
    return pack('<4s31I', b'DDS ', 124, 0x100f, height, width, width * 4, 0, 1,
                *([0] * 11), 32, 0x41, 0, 32, 0xff0000, 0xff00, 0xff, 0xff000000,
                0x1000, 0, 0, 0, 0)


def make_dds():
    return header() + b''.join(
        pixel((u + .5) * SPAN / WIDTH - SPAN / 2, (v + .5) * H / HEIGHT)
        for v in range(HEIGHT) for u in range(WIDTH))


def make_cells_dds():
    # One frame shared by both 48 x 32 nominal cells. Cover a third of the
    # second texel at each side to match the horizontal stroke after scaling.
    border = bytes((107, 97, 89, 255))
    inside = bytes((*reversed(NIGHT), round(255 * OPACITY)))
    edge = bytes(round((a + 2 * b) / 3) for a, b in zip(border, inside))
    line = border + edge + inside * (WIDTH - 4) + edge + border
    # Pad the frame and extend the outer rows of the 42 x 80 equipment tile
    # into the gutters so the two crops cannot bleed into one another.
    rows = [border * WIDTH] + [line] * 30 + [border * WIDTH] * 5
    for v in range(len(rows), HEIGHT):
        y = max(0, min(79, v - 40))
        left = 11 + 8 * (1 - (y + .5) / 80)
        rows.append(b''.join(bytes((255, 255, 255, round(255 * max(0, min(1, x + 1 - left, left + 34 - x)))))
                              for x in range(WIDTH)))
    return header() + b''.join(rows)


if __name__ == '__main__':
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    for path, data in ((OUTPUT, make_dds()), (OUTPUT.with_name('player_cells.dds'), make_cells_dds())):
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)
        print(path, len(data), 'bytes')
