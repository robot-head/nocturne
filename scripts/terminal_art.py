"""Rebuild the freestanding terminal's 4-bit glyph and emblem atlas."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT/"vesperglass/terminal/data/atlas.bin"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def glyphs(path):
    import freetype
    face = freetype.Face(str(path))
    face.set_pixel_sizes(0, 13)
    for code in range(32, 127):
        face.load_char(chr(code), freetype.FT_LOAD_RENDER | freetype.FT_LOAD_TARGET_NORMAL)
        glyph = face.glyph
        bitmap = glyph.bitmap
        assert glyph.advance.x == 512 and bitmap.pitch >= 0
        values = bitmap.buffer
        for y in range(16):
            for x in range(8):
                i = x-glyph.bitmap_left
                j = y+glyph.bitmap_top-12
                value = values[j*bitmap.pitch+i] if 0 <= i < bitmap.width and 0 <= j < bitmap.rows else 0
                yield (value+8)//17


def emblem():
    with TemporaryDirectory() as tmp:
        source = Path(tmp)/"mark.typ"
        shutil.copyfile(ROOT/"brand/nocturne.svg", source.with_suffix(".svg"))
        source.write_text('#set page(width: 128pt, height: 128pt, margin: 0pt, fill: rgb("111821"))\n'
                          '#image("mark.svg", width: 128pt, height: 128pt)\n')
        subprocess.run(["typst", "compile", "--ppi", "72", source, source.with_suffix(".png")], check=True)
        rgb = subprocess.check_output(["magick", source.with_suffix(".png"), "-depth", "8", "rgb:-"])
    assert len(rgb) == 128*128*3
    # Preserve the source palette. Use intermediate colors for coverage.
    bg, teal, cyan, white = 0x111821, 0x00768b, 0x40d7dc, 0xeaf0f6
    channels = lambda color: tuple(color >> shift & 255 for shift in (16, 8, 0))
    palette = list(map(channels, (bg, teal, cyan, white)))
    for low, high in ((bg, teal), (bg, cyan), (bg, white), (teal, white)):
        for mix in range(1, 4):
            palette.append(tuple((x*(4-mix)+y*mix)//4 for x, y in zip(channels(low), channels(high))))
    colors = [n for triple in palette for n in triple]
    result = []
    for offset in range(0, len(rgb), 3):
        pixel = rgb[offset:offset+3]
        result.append(min(range(len(palette)), key=lambda i: sum(
            (a-b)**2 for a, b in zip(palette[i], pixel))))
    return bytes(colors), result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font", type=Path, default=FONT)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    colors, mark = emblem()
    values = [*glyphs(args.font), *mark]
    data = colors+bytes(a*16+b for a, b in zip(values[::2], values[1::2], strict=True))
    assert len(data) == 14320
    if args.write:
        OUTPUT.write_bytes(data)
    if data != OUTPUT.read_bytes():
        parser.error("font or mark differs from the checked-in atlas")
    print(sha256(data).hexdigest(), OUTPUT)


if __name__ == "__main__":
    main()
