#!/usr/bin/env python3
"""finish_cover.py — 封面后处理：检测 / 排版 / 导出
用法:
  python3 finish_cover.py analyze IMG                      # 输出留白率、主色数、各区域繁忙度(JSON)
  python3 finish_cover.py finish IMG OUT.webp [--title T] [--artist A]
          [--mode display|caption|script] [--zone auto|top|bottom|middle]
          [--color auto|#RRGGBB] [--ratio 1:1] [--size 1080x1080] [--format webp|png]
  不传 --title 则只裁切+导出纯画面。默认 1:1、1080x1080、WebP（自动压到 <3MB）。
  比例和分辨率见 cover_specs.py；按比例居中裁切，比生图尺寸大时用 LANCZOS 放大。
  PNG 为无损，不做体积压缩。--title 后期排版只支持 1:1；其他比例请让模型直接在画面里写字。
"""
import sys, json, argparse, colorsys, os, unicodedata
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps, ImageStat, ImageChops

try:  # 非 UTF-8 终端也能输出中文
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    import io as _io; sys.stdout = _io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

SIZE = 1080
MAX_BYTES = 3 * 1024 * 1024

# ---------- 字体 ----------
FONT_DIRS = ["/System/Library/Fonts", "/System/Library/Fonts/Supplemental", "/Library/Fonts",   # macOS
             os.path.expanduser("~/Library/Fonts"),
             "C:/Windows/Fonts", os.path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts"),  # Windows
             "/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),      # Linux
             os.path.expanduser("~/.local/share/fonts")]
FONTS = {  # (文件名候选, 字重/样式关键词候选)
    "display": [("Didot.ttc", ["Italic"]), ("Bodoni 72.ttc", ["Book Italic", "Italic"]),
                ("Baskerville.ttc", ["Italic"]), ("Times New Roman Italic.ttf", [""]), ("georgiai.ttf", [""]), ("timesi.ttf", [""]),
                ("DejaVuSerif-Italic.ttf", [""]), ("DejaVuSerif.ttf", [""])],
    "caption": [("Avenir Next.ttc", ["Medium", "Regular"]), ("Futura.ttc", ["Medium"]),
                ("HelveticaNeue.ttc", ["Medium", "Regular"]), ("segoeui.ttf", [""]), ("arial.ttf", [""]),
                ("DejaVuSans.ttf", [""])],
    "script":  [("SnellRoundhand.ttc", ["Regular", ""]), ("Zapfino.ttf", [""]), ("segoesc.ttf", [""]),
                ("DejaVuSerif-Italic.ttf", [""])],
    "cjk_display": [("Songti.ttc", ["Bold", "Black", "Regular"]), ("simsun.ttc", [""]), ("NotoSerifCJK-Bold.ttc", [""]),
                    ("NotoSansCJK-Bold.ttc", [""])],
    "cjk_caption": [("PingFang.ttc", ["Regular", ""]), ("Hiragino Sans GB.ttc", [""]),
                    ("Songti.ttc", ["Regular", "Light"]), ("msyh.ttc", [""]), ("NotoSansCJK-Regular.ttc", [""]),
                    ("wqy-microhei.ttc", [""])],
}

def _find(name):
    for d in FONT_DIRS:
        for root, _, files in os.walk(d):
            if name in files:
                return os.path.join(root, name)
    return None

def load_font(kind, size):
    for fname, styles in FONTS[kind]:
        path = _find(fname)
        if not path:
            continue
        faces = []
        for i in range(32):
            try:
                f = ImageFont.truetype(path, size, index=i)
                faces.append(f)
            except Exception:
                break
        for st in styles:
            for f in faces:
                fam, sty = f.getname()
                if (st == "" or st.lower() == sty.lower() or st.lower() in sty.lower()) and \
                   not ("condensed" in sty.lower() and "Condensed" not in st):
                    return f
        if faces:
            return faces[0]
    return ImageFont.load_default(size=size)

def has_cjk(s):
    return any(unicodedata.east_asian_width(c) in "WF" for c in s)

# ---------- 分析 ----------
def to_square(img):
    img = ImageOps.exif_transpose(img).convert("RGB")
    return ImageOps.fit(img, (SIZE, SIZE), Image.LANCZOS, centering=(0.5, 0.5))

GRID = 12

def busy_map(img, grid=GRID):
    """每格显著度 = 边缘强度 + 与背景主色的色差。主体(哪怕是平滑的白布)也会被识别。"""
    small = img.resize((360, 360)).filter(ImageFilter.GaussianBlur(1.5))
    e = small.convert("L").filter(ImageFilter.FIND_EDGES)
    # 背景色 = 画面四条边缘像素的中位色
    px = small.load()
    border = [px[i, 0] for i in range(360)] + [px[i, 359] for i in range(360)] + \
             [px[0, i] for i in range(360)] + [px[359, i] for i in range(360)]
    bg = tuple(sorted(c[k] for c in border)[len(border)//2] for k in range(3))
    dmap = ImageChops.difference(small, Image.new("RGB", small.size, bg)).convert("L")
    c = 360 // grid
    cells = []
    for y in range(grid):
        row = []
        for x in range(grid):
            box = (x*c, y*c, x*c+c, y*c+c)
            row.append(ImageStat.Stat(e.crop(box)).mean[0] * 1.0 +
                       ImageStat.Stat(dmap.crop(box)).mean[0] * 0.35)
        cells.append(row)
    return cells

def analyze(img):
    img = to_square(img)
    cells = busy_map(img)
    n = len(cells)
    flat = [v for r in cells for v in r]
    thr = 10
    calm = sum(1 for v in flat if v < thr) / len(flat)
    # 主体质心（显著格的加权中心），用于判断是否居中
    wsum = sum(v for v in flat if v >= thr) or 1
    cx = sum(cells[y][x] * (x + .5) for y in range(n) for x in range(n) if cells[y][x] >= thr) / wsum / n
    cy = sum(cells[y][x] * (y + .5) for y in range(n) for x in range(n) if cells[y][x] >= thr) / wsum / n
    centered = abs(cx - .5) < .12 and abs(cy - .5) < .12
    def zone(rows=None, cols=None):
        rows = rows or range(n); cols = cols or range(n)
        vals = [cells[y][x] for y in rows for x in cols]
        return round(max(vals) * .6 + sum(vals) / len(vals) * .4, 2)  # 只要有一格被主体占据就算忙
    zones = {"top": zone(rows=range(0, n//3)), "middle": zone(rows=range(n//3, 2*n//3)),
             "bottom": zone(rows=range(2*n//3, n)), "left": zone(cols=range(0, n//3)),
             "right": zone(cols=range(2*n//3, n))}
    lum = ImageStat.Stat(img.convert("L")).mean[0]
    # 主色：量化后按色相合并，饱和度/亮度过低视为中性色
    q = img.resize((200, 200)).quantize(colors=12, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:36]; counts = sorted(q.getcolors(), reverse=True)
    hues, neutral, swatches = [], 0.0, []
    total = 200 * 200
    for cnt, idx in counts:
        r, g, b = pal[idx*3:idx*3+3]
        h, l, s = colorsys.rgb_to_hls(r/255, g/255, b/255)
        share = cnt / total
        swatches.append({"hex": "#%02x%02x%02x" % (r, g, b), "share": round(share, 3)})
        if s < 0.18 or l < 0.08 or l > 0.93:
            neutral += share; continue
        for hv in hues:
            if min(abs(hv[0]-h), 1-abs(hv[0]-h)) < 0.07:
                hv[1] += share; break
        else:
            hues.append([h, share])
    main_hues = [h for h in hues if h[1] >= 0.04]
    return {
        "negative_space_ratio": round(calm, 2),
        "dominant_hue_count": len(main_hues),
        "neutral_share": round(neutral, 2),
        "zone_busyness": zones,
        # 文字优先放上/下带；中带只有明显更空时才用
        "calmest_zone": (lambda tb: "middle" if zones["middle"] < zones[tb] * 0.6 else tb)(
            min(("top", "bottom"), key=lambda k: zones[k])),
        "subject_center": [round(cx, 2), round(cy, 2)],
        "mean_luminance": round(lum, 1),
        "palette": swatches[:6],
        "checks": {
            "rule1_whitespace_ok": calm >= 0.45,
            "rule2_palette_ok": len(main_hues) <= 2,
            "subject_not_centered": not centered,
            "not_too_dark": lum >= 18,
        },
    }

# ---------- 排版 ----------
def text_w(draw, s, font, tracking=0):
    w = draw.textlength(s, font=font)
    return w + tracking * max(len(s) - 1, 0)

def draw_tracked(draw, xy, s, font, fill, tracking):
    x, y = xy
    for ch in s:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + tracking

def pick_color(img, box, override):
    if override and override != "auto":
        return override
    region = img.crop(box).convert("L")
    lum = ImageStat.Stat(region).mean[0]
    return "#f4efe6" if lum < 140 else "#141414"

def place(zone, block_h, margin):
    if zone == "top":
        return margin
    if zone == "bottom":
        return SIZE - margin - block_h
    return (SIZE - block_h) // 2

def typeset(img, title, artist, mode, zone, color):
    d = ImageDraw.Draw(img)
    k = SIZE / 1080  # 字号按 1080 设计，其他分辨率等比缩放
    cjk = has_cjk(title)
    if mode == "script" and (cjk or len(title.split()) > 2):
        mode = "caption"  # 手写体只适合1–2个拉丁词
    if mode == "display":
        words = title if cjk else title.split()
        lines = list(words) if cjk and len(title) <= 4 else ([title] if cjk else _balance(words))
        font_kind = "cjk_display" if cjk else "display"
        # 字号：最长行 ≤ 画宽 86%，且整块高度 ≤ 所在空白带（上/下带 34%，中带 40%）
        max_h = SIZE * (0.40 if zone == "middle" else 0.34)
        lk = 1.0 if cjk else 0.92
        def fit(ls):
            s = int(400 * k)
            while s > 40 * k:
                f = load_font(font_kind, s)
                if max(text_w(d, ln, f) for ln in ls) <= SIZE * 0.86 and int(s * lk) * len(ls) <= max_h:
                    return s, f
                s -= max(1, int(6 * k))
            return s, load_font(font_kind, s)
        options = [lines] + ([[title]] if len(lines) > 1 else [])
        size, f, lines = max(((*fit(ls), ls) for ls in options), key=lambda t: t[0])
        lh = int(size * lk)
        block_h = lh * len(lines)
        y = place(zone, block_h, int(SIZE * 0.05))
        fill = pick_color(img, (0, max(y, 0), SIZE, min(y + block_h, SIZE)), color)
        for ln in lines:
            d.text((int(SIZE * 0.07), y), ln, font=f, fill=fill)
            y += lh
    elif mode == "caption":
        s = title if cjk else title.upper()
        size = int((30 if cjk else 26) * k)
        f = load_font("cjk_caption" if cjk else "caption", size)
        tr = size * (0.5 if cjk else 0.42)
        w = text_w(d, s, f, tr)
        while w > SIZE * 0.8 and size > 16 * k:
            size -= max(1, int(2 * k)); f = load_font("cjk_caption" if cjk else "caption", size)
            tr = size * (0.5 if cjk else 0.42); w = text_w(d, s, f, tr)
        sub = (artist or "").upper()
        fs = load_font("cjk_caption" if has_cjk(sub) else "caption", int(size * 0.62))
        block_h = size + (int(size * 1.4) if sub else 0)
        y = place(zone, block_h, int(SIZE * 0.13))
        fill = pick_color(img, (0, max(y - int(20 * k), 0), SIZE, min(y + block_h + int(20 * k), SIZE)), color)
        draw_tracked(d, ((SIZE - w) / 2, y), s, f, fill, tr)
        if sub:
            tr2 = size * 0.35; w2 = text_w(d, sub, fs, tr2)
            draw_tracked(d, ((SIZE - w2) / 2, y + int(size * 1.6)), sub, fs, fill, tr2)
    else:  # script
        f = load_font("script", int(120 * k))
        x, y = int(SIZE * 0.06), int(SIZE * 0.05) if zone != "bottom" else int(SIZE * 0.80)
        fill = pick_color(img, (x, y, x + int(500 * k), y + int(160 * k)), color)
        d.text((x, y), title, font=f, fill=fill)
    return img

def _balance(words):
    if len(words) <= 1:
        return words
    if len(words) == 2:
        return words
    best, bd = None, 1e9
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        if abs(len(a) - len(b)) < bd:
            best, bd = [a, b], abs(len(a) - len(b))
    return best

# ---------- 导出 ----------
def save_webp(img, out):
    for q in (92, 88, 84, 80, 75, 70, 60):
        img.save(out, "WEBP", quality=q, method=6)
        if os.path.getsize(out) < MAX_BYTES:
            return q, os.path.getsize(out)
    return q, os.path.getsize(out)

def fit_to(img, w, h):
    img = ImageOps.exif_transpose(img).convert("RGB")
    return ImageOps.fit(img, (w, h), Image.LANCZOS, centering=(0.5, 0.5))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["analyze", "finish"])
    ap.add_argument("img"); ap.add_argument("out", nargs="?")
    ap.add_argument("--title"); ap.add_argument("--artist")
    ap.add_argument("--mode", default="caption", choices=["display", "caption", "script"])
    ap.add_argument("--zone", default="auto", choices=["auto", "top", "bottom", "middle"])
    ap.add_argument("--color", default="auto")
    ap.add_argument("--ratio"); ap.add_argument("--size"); ap.add_argument("--format")
    a = ap.parse_args()
    img = Image.open(a.img)
    if a.cmd == "analyze":
        print(json.dumps(analyze(img), ensure_ascii=False, indent=1)); return
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cover_specs import resolve, parse_size
    try:
        spec = resolve(a.ratio, a.size, a.format or (os.path.splitext(a.out)[1].lstrip(".") or None))
    except ValueError as e:
        sys.exit(str(e))
    w, h = parse_size(spec["size"])
    src = "%dx%d" % img.size
    if a.title:
        if spec["ratio"] != "1:1":
            sys.exit("--title 后期排版只支持 1:1；其他比例请让模型直接在画面里写字")
        global SIZE
        SIZE = w  # 直接在目标分辨率上排版，字不会被放大糊掉
        sq = to_square(img)
        zone = a.zone if a.zone != "auto" else analyze(sq)["calmest_zone"]
        out_img = typeset(sq, a.title, a.artist, a.mode, zone, a.color)
    else:
        out_img = fit_to(img, w, h)
    if spec["format"] == "png":
        out_img.save(a.out, "PNG")
        q, size = None, os.path.getsize(a.out)
    else:
        q, size = save_webp(out_img, a.out)
    print(json.dumps({"out": a.out, "ratio": spec["ratio"], "size": f"{out_img.width}x{out_img.height}",
                      "format": spec["format"], "source": src, "upscaled": w > img.size[0] or h > img.size[1],
                      "quality": q, "bytes": size, "under_3MB": size < MAX_BYTES}, ensure_ascii=False))

if __name__ == "__main__":
    main()
