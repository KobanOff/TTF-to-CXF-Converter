import math, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from skimage.morphology import skeletonize
from fontTools.ttLib import TTFont
from fontTools.pens.basePen import BasePen

class CXFPen(BasePen):
    def __init__(self, glyphSet, scale, slant=0.0):
        super().__init__(glyphSet)
        self.scale, self.slant, self.lines = scale, slant, []
        self.cur = self.start = None

    def _pt(self, p):
        return ((p[0] + p[1] * self.slant) * self.scale, p[1] * self.scale)

    def _moveTo(self, p):
        self.cur = self.start = self._pt(p)

    def _lineTo(self, p):
        np_ = self._pt(p)
        if self.cur != np_:
            self.lines.append((self.cur, np_))
        self.cur = np_

    def _qCurveToOne(self, p1, p2):
        p0, c1, c2 = self.cur, self._pt(p1), self._pt(p2)
        prev = p0
        for i in range(1, 7):
            t = i / 6.0; mt = 1.0 - t
            pt = (mt*mt*p0[0] + 2*mt*t*c1[0] + t*t*c2[0], mt*mt*p0[1] + 2*mt*t*c1[1] + t*t*c2[1])
            self.lines.append((prev, pt)); prev = pt
        self.cur = c2

    def _curveToOne(self, p1, p2, p3):
        p0, c1, c2, c3 = self.cur, self._pt(p1), self._pt(p2), self._pt(p3)
        prev = p0
        for i in range(1, 9):
            t = i / 8.0; mt = 1.0 - t
            pt = ((mt**3)*p0[0] + 3*(mt**2)*t*c1[0] + 3*mt*(t**2)*c2[0] + (t**3)*c3[0],
                  (mt**3)*p0[1] + 3*(mt**2)*t*c1[1] + 3*mt*(t**2)*c2[1] + (t**3)*c3[1])
            self.lines.append((prev, pt)); prev = pt
        self.cur = c3

    def _closePath(self):
        if self.cur and self.start and self.cur != self.start:
            self.lines.append((self.cur, self.start))

def skeleton_lines(pil_font, code, slant=0.0):
    ch = chr(code)
    try:
        bbox = pil_font.getbbox(ch)
    except Exception:
        return []
    if not bbox:
        return []
    w, h = bbox[2] - bbox[0] + 40, bbox[3] - bbox[1] + 40
    if w <= 40 or h <= 40:
        return []
    img = Image.new("L", (w, h), 0)
    ImageDraw.Draw(img).text((20 - bbox[0], 20 - bbox[1]), ch, font=pil_font, fill=255)
    skel = skeletonize(np.array(img) > 128)
    ys, xs = np.where(skel)
    pts = set(zip(xs.tolist(), ys.tolist()))
    lines = []
    scale = 10.0 / 120.0
    baseline = 100.0 - bbox[1]
    for x, y in pts:
        for dx, dy in [(1, 0), (0, 1), (1, 1), (-1, 1)]:
            if (x + dx, y + dy) in pts:
                x1, y1 = x - 20 + bbox[0], baseline - y
                x2, y2 = x + dx - 20 + bbox[0], baseline - (y + dy)
                p1 = ((x1 + y1 * slant) * scale, y1 * scale)
                p2 = ((x2 + y2 * slant) * scale, y2 * scale)
                lines.append((p1, p2))
    return lines

def convert(font_path, cxf_path, italic=False):
    font = TTFont(font_path)
    upem = font["head"].unitsPerEm
    scale = 10.0 / upem
    slant = math.tan(math.radians(15.0)) if italic else 0.0
    cmap = font.getBestCmap() or {}
    if not cmap:
        for table in font["cmap"].tables:
            if table.cmap:
                cmap.update(table.cmap)
    gset = font.getGlyphSet()
    is_single = "graver" in os.path.basename(font_path).lower()
    pil_font = None if is_single else ImageFont.truetype(font_path, 120)
    out = ["# Format: CXF", "# LetterSpacing: 2.0", "# WordSpacing: 6.0", "# LineSpacingFactor: 1.4", ""]
    for code in sorted(cmap.keys()):
        if code < 32 or code > 0xFFFF:
            continue
        if is_single:
            pen = CXFPen(gset, scale, slant)
            try:
                gset[cmap[code]].draw(pen)
            except Exception:
                continue
            clean, seen = [], set()
            for a, b in pen.lines:
                k = (round(a[0], 3), round(a[1], 3), round(b[0], 3), round(b[1], 3))
                rk = (k[2], k[3], k[0], k[1])
                if k not in seen and rk not in seen:
                    seen.add(k); seen.add(rk); clean.append((a, b))
        else:
            clean = skeleton_lines(pil_font, code, slant)
        if clean or code == 32:
            out.append(f"[{code:04X}] {chr(code)}")
            for a, b in clean:
                out.append(f"L {a[0]:.4f},{a[1]:.4f},{b[0]:.4f},{b[1]:.4f}")
            out.append("")
    with open(cxf_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))

os.makedirs("output_cxf", exist_ok=True)
files = [f for f in os.listdir(".") if f.lower().endswith((".ttf", ".otf"))]
for font_file in files:
    base = os.path.splitext(font_file)[0].replace(" ", "_")
    try:
        convert(font_file, f"output_cxf/{base}.cxf", False)
        convert(font_file, f"output_cxf/{base}_Italic.cxf", True)
        print("OK:", font_file)
    except Exception as e:
        print("SKIP:", font_file, e)
