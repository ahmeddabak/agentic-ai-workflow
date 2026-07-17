#!/usr/bin/env python3
"""Export copilot-presentation.py to a PowerPoint .pptx.

Each terminal slide is rendered to a pixel-faithful PNG — same dark
GitHub palette, same monospace box-drawing and ASCII art — then embedded
full-bleed on a 16:9 slide.

The original renderers in copilot-presentation.py are reused as-is: a
tiny ANSI terminal emulator captures their output into a character grid,
which is then painted with a real monospace font.

Run with:  python3 export-pptx.py
"""

import importlib.util
import os
import shutil
import tempfile

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Emu
from pptx.dml.color import RGBColor


# ── Config ──────────────────────────────────────────────────────────────────
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'copilot-presentation.py')
OUT_PPTX = os.path.join(HERE, 'copilot-presentation.pptx')

# Virtual terminal size — cols*cellW : rows*cellH lands close to 16:9.
COLS, ROWS = 110, 32

FONT_REG = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
FONT_BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'
FONT_SIZE = 40

BG = (13, 17, 23)               # GitHub dark  #0D1117
DEFAULT_FG = (201, 209, 217)

# DejaVu Sans Mono has no emoji — swap the two used for monochrome glyphs.
EMOJI_SUB = {'💡': '★', '🎯': '◆'}

# Block-element glyphs are drawn as exact rectangles so the ASCII-art
# letters tile seamlessly — font glyphs leave hairline gaps between cells.
# Each value is (x0, y0, x1, y1) as fractions of the cell.
BLOCKS = {
    '█': (0.0, 0.0, 1.0, 1.0),   # full block
    '▀': (0.0, 0.0, 1.0, 0.5),   # upper half
    '▄': (0.0, 0.5, 1.0, 1.0),   # lower half
    '▌': (0.0, 0.0, 0.5, 1.0),   # left half
    '▐': (0.5, 0.0, 1.0, 1.0),   # right half
    '▍': (0.0, 0.0, 0.375, 1.0),  # left three-eighths
}

SLIDE_W = 12192000              # 13.333in in EMU  (16:9)
SLIDE_H = 6858000               # 7.5in   in EMU


# ── xterm 256-colour palette ────────────────────────────────────────────────
def _xterm256():
    pal = [
        (0, 0, 0), (128, 0, 0), (0, 128, 0), (128, 128, 0),
        (0, 0, 128), (128, 0, 128), (0, 128, 128), (192, 192, 192),
        (128, 128, 128), (255, 0, 0), (0, 255, 0), (255, 255, 0),
        (0, 0, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255),
    ]
    levels = [0, 95, 135, 175, 215, 255]
    for r in levels:
        for g in levels:
            for b in levels:
                pal.append((r, g, b))
    for i in range(24):
        v = 8 + i * 10
        pal.append((v, v, v))
    return pal


XTERM = _xterm256()


def is_wide(cp: int) -> bool:
    """Match the width-2 ranges used by copilot-presentation.vlen()."""
    return (
        0x1100 <= cp <= 0x115F or
        0x2E80 <= cp <= 0x303E or
        0x3041 <= cp <= 0x33FF or
        0x3400 <= cp <= 0x4DB5 or
        0x4E00 <= cp <= 0x9FFF or
        0xA000 <= cp <= 0xA4CF or
        0xAC00 <= cp <= 0xD7A3 or
        0xF900 <= cp <= 0xFAFF or
        0xFE30 <= cp <= 0xFE4F or
        0xFF00 <= cp <= 0xFF60 or
        0xFFE0 <= cp <= 0xFFE6 or
        0x1F000 <= cp <= 0x1FFFF or
        0x2600 <= cp <= 0x27BF
    )


# ── Tiny ANSI terminal emulator ─────────────────────────────────────────────
class Term:
    """Consumes the exact ANSI stream the presentation emits into a grid."""

    def __init__(self, cols: int, rows: int):
        self.cols = cols
        self.rows = rows
        self.clear()

    def clear(self):
        # grid cell: (char, (r,g,b), bold)  ·  None = empty
        self.grid = [[None] * self.cols for _ in range(self.rows)]
        self.r = 1
        self.c = 1
        self.fg = DEFAULT_FG
        self.bold = False

    def feed(self, s: str):
        i, n = 0, len(s)
        while i < n:
            ch = s[i]
            if ch == '\033':
                if i + 1 < n and s[i + 1] == '[':
                    j = i + 2
                    while j < n and (s[j].isdigit() or s[j] in ';?'):
                        j += 1
                    if j >= n:
                        break
                    self._csi(s[i + 2:j], s[j])
                    i = j + 1
                    continue
                i += 1
            elif ch == '\n':
                self.r += 1
                self.c = 1
                i += 1
            elif ch == '\r':
                self.c = 1
                i += 1
            else:
                self._put(ch)
                i += 1

    def _csi(self, params: str, final: str):
        if final == 'm':
            self._sgr(params)
        elif final in ('H', 'f'):
            ps = params.split(';') if params else []
            self.r = int(ps[0]) if ps and ps[0] else 1
            self.c = int(ps[1]) if len(ps) > 1 and ps[1] else 1
        elif final == 'J':
            if params in ('', '0', '2'):
                self.clear()
        elif final == 'K':
            if 1 <= self.r <= self.rows:
                for c in range(self.c - 1, self.cols):
                    self.grid[self.r - 1][c] = None
        # h / l (cursor + alt-screen toggles) and anything else: ignored

    def _sgr(self, params: str):
        parts = params.split(';') if params else ['0']
        k = 0
        while k < len(parts):
            p = parts[k]
            if p in ('', '0'):
                self.fg, self.bold = DEFAULT_FG, False
            elif p == '1':
                self.bold = True
            elif p in ('2', '3'):
                pass  # dim / italic — not modelled
            elif p == '38' and k + 2 < len(parts) and parts[k + 1] == '5':
                self.fg = XTERM[int(parts[k + 2])]
                k += 2
            elif p == '48' and k + 2 < len(parts) and parts[k + 1] == '5':
                k += 2  # background — slides never use it
            k += 1

    def _put(self, ch: str):
        wide = is_wide(ord(ch))
        if 1 <= self.r <= self.rows and 1 <= self.c <= self.cols:
            self.grid[self.r - 1][self.c - 1] = (ch, self.fg, self.bold)
            if wide and self.c < self.cols:
                self.grid[self.r - 1][self.c] = None  # continuation cell
        self.c += 2 if wide else 1


# ── Grid → image ────────────────────────────────────────────────────────────
def _load_fonts():
    reg = ImageFont.truetype(FONT_REG, FONT_SIZE)
    bold = ImageFont.truetype(FONT_BOLD, FONT_SIZE)
    cell_w = round(reg.getlength('M'))
    ascent, descent = reg.getmetrics()
    cell_h = ascent + descent
    return reg, bold, cell_w, cell_h


def paint(term: Term, fonts) -> Image.Image:
    reg, bold, cell_w, cell_h = fonts
    img = Image.new('RGB', (cell_w * term.cols, cell_h * term.rows), BG)
    draw = ImageDraw.Draw(img)
    for r in range(term.rows):
        for c in range(term.cols):
            cell = term.grid[r][c]
            if cell is None:
                continue
            char, fg, is_bold = cell
            if char == ' ':
                continue
            x, y = c * cell_w, r * cell_h
            if char in BLOCKS:
                fx0, fy0, fx1, fy1 = BLOCKS[char]
                draw.rectangle(
                    [x + fx0 * cell_w, y + fy0 * cell_h,
                     x + fx1 * cell_w, y + fy1 * cell_h],
                    fill=fg,
                )
                continue
            font = bold if is_bold else reg
            glyph = EMOJI_SUB.get(char, char)
            if is_wide(ord(char)):
                gw = font.getlength(glyph)
                x += (cell_w * 2 - gw) / 2
            draw.text((x, y), glyph, font=font, fill=fg)
    return img


# ── pptx assembly ───────────────────────────────────────────────────────────
def build_pptx(png_paths):
    prs = Presentation()
    prs.slide_width = Emu(SLIDE_W)
    prs.slide_height = Emu(SLIDE_H)
    blank = prs.slide_layouts[6]

    for path in png_paths:
        slide = prs.slides.add_slide(blank)
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor(*BG)

        with Image.open(path) as im:
            iw, ih = im.size
        if iw / ih >= SLIDE_W / SLIDE_H:
            w, h = SLIDE_W, round(SLIDE_W * ih / iw)
        else:
            w, h = round(SLIDE_H * iw / ih), SLIDE_H
        left, top = (SLIDE_W - w) // 2, (SLIDE_H - h) // 2
        slide.shapes.add_picture(path, Emu(left), Emu(top), Emu(w), Emu(h))

    prs.save(OUT_PPTX)


# ── Main ────────────────────────────────────────────────────────────────────
def main():
    spec = importlib.util.spec_from_file_location('copilot_presentation', SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    term = Term(COLS, ROWS)
    mod.out = lambda *parts: term.feed(''.join(parts))
    mod.shutil.get_terminal_size = lambda fallback=(80, 24): os.terminal_size((COLS, ROWS))

    fonts = _load_fonts()
    slides = mod.SLIDES
    total = len(slides)

    tmp = tempfile.mkdtemp(prefix='copilot-slides-')
    try:
        paths = []
        for idx, slide in enumerate(slides):
            term.clear()
            mod.render_slide(slide, idx, total)
            path = os.path.join(tmp, f'slide{idx + 1:02d}.png')
            paint(term, fonts).save(path)
            paths.append(path)
            print(f'  rendered slide {idx + 1}/{total}')
        build_pptx(paths)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f'\n✓ wrote {OUT_PPTX}  ({total} slides)')


if __name__ == '__main__':
    main()
