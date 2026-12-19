"""Original tintable KyoHUD masks, straight-alpha BGRA8. No runtime dependencies."""
from math import hypot, sqrt
from generate_player_join import OUTPUT, header

SKIN = OUTPUT.with_name('hud_skin.dds')


def shield(x, y, width, top, bottom):
    if x > width or y < top:
        return False
    t = sqrt(1 - x / width)
    return y <= 13 + (bottom - 13) * t * (1.55 - .55 * t)


def covered(x, y):
    if y < 32:
        if x < 32:
            a, b = sorted((abs(x - 16), abs(y - 16)))
            return hypot(max(0, a - 3), max(0, b - 11.5)) <= 1.5
        dx = abs(x - 48)
        return shield(dx, y, 12.5, 2, 30) and not shield(dx, y, 9, 5.5, 26)
    if x < 40 and y < 116:
        # 82 high at the nominal human size; both edges meet the same baseline.
        u, v = (40-x, 116-y) if x >= 20 else (x, y-34)
        arc = max(0, 7-max(0,min(v,82-v)))
        return u*1.394 >= 2 + (82-v)*.18 + 7-sqrt(49-arc*arc)
    if x < 40:
        return abs(x-8 + (y-122)*.26) < 5 if x < 16 else True
    if y < 66:
        u = 64-x if x >= 52 else x-40
        arc = max(0, 3-max(0,min(y-34,65-y)))
        return u >= 3-sqrt(9-arc*arc)
    if y < 92:
        return hypot(max(0, abs(x-52)-8), max(0, abs(y-78)-8)) <= 3
    # The rail ends, HP dividers and armor notch all lean the same way.
    if y < 113:
        if x < 47:
            return x >= 43.5-(y-102)*.30573
        if x < 54:
            return x <= 50.5-(y-102)*.30573
        return abs(x-59+(y-102)*.30573) < 1.94
    return x >= 53 or abs(x-46+(y-120)*.30573) < 3.6


def make_skin():
    pixels = bytearray(header())
    offsets = [(i + .5) / 8 for i in range(8)]
    for y in range(128):
        for x in range(64):
            count = sum(covered(x + u, y + v) for u in offsets for v in offsets)
            # A restrained vertical highlight, invariant under horizontal stretching.
            shade = 255 - (y-116) if 16 <= x < 40 and y >= 116 else 255
            pixels.extend((shade, shade, shade, round(255 * count / 64)))
    return bytes(pixels)


if __name__ == '__main__':
    data = make_skin()
    if not SKIN.exists() or SKIN.read_bytes() != data:
        SKIN.write_bytes(data)
    print(SKIN, len(data), 'bytes')
