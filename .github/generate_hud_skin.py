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
    # Same 2.522 logical units as the 10 x 20 divider displayed at 6.5 x 13.
    return x >= 53 or abs(x-46+(y-120)*.30573) < 1.94 * (6.5/10) * (12/5)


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


# Strips have constant opaque span and varying shear. A sub-rectangle at
# the TOP scales the displacement, not the width of the body. See mark_crop.
# (top, height, opaque span, maximum displacement); leave four texels of
# bleed around each profile, including beyond the first and last scanline.
STRIPS = ((4,42,470,16), (54,48,320,42), (110,50,144,60),
          (168,42,54,112), (218,32,18,192))
MARKS = OUTPUT.with_name('hud_marks.dds')


def make_marks():
    width, height = 512, 256
    pixels = bytearray(header(width, height)) + bytearray(b'\xff\xff\xff\x00' * (width*height))

    def write(x, y, d):
        pixels[131 + 4*(y*width+x)] = round(255 * min(1, max(0, .5 + d/1.6)))

    for top, h, span, shift in STRIPS:
        scale = hypot(1, shift/h)
        for y in range(top-3, top+h+3):
            left = 4 + shift*(1 - (y+.5-top)/h)
            for x in range(4+shift+span+4):
                write(x, y, min(x+.5-left, left+span-x-.5)/scale)

    # Mirror both arrowheads and the dark inset through the texel centres.
    for top, inset in ((114, 0), (170, 4)):
        for j in range(48):
            for i in range(24):
                x, y = i+.5, abs(j+.5-24)
                slope = (24-2*inset)/(24-inset)
                d = min(x-inset, (24-inset-x-y*slope)/hypot(1, slope))
                write(380+i, top+j, d)
                write(439-i, top+j, d)
    return bytes(pixels)


if __name__ == '__main__':
    for path, data in ((SKIN, make_skin()), (MARKS, make_marks())):
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)
        print(path, len(data), 'bytes')
