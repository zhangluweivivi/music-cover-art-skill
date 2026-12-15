#!/usr/bin/env python3
"""cover_specs.py — 封面输出规格：比例、分辨率、格式

python3 cover_specs.py            # 列出所有比例和常用分辨率（JSON）
python3 cover_specs.py 3:4 1536x2048   # 校验一个规格，输出生图尺寸和导出尺寸
"""
import json, sys

DEFAULT = {"ratio": "1:1", "size": "1080x1080", "format": "webp"}
FORMATS = ("webp", "png")

# 每种比例：生图尺寸（长边 2048，MiniMax-H3-Image 支持任意宽高）+ 常用导出分辨率
RATIOS = {
    "1:1":  {"gen": "2048x2048", "sizes": {
        "1080x1080": "默认；社交平台、预览",
        "1400x1400": "播客封面最低要求",
        "2048x2048": "生图原始尺寸，不放大",
        "3000x3000": "音乐发行（Spotify、Apple Music、QQ 音乐、网易云等）"}},
    "3:4":  {"gen": "1536x2048", "sizes": {
        "1080x1440": "小红书竖图", "1536x2048": "生图原始尺寸", "2250x3000": "高清竖版海报"}},
    "4:3":  {"gen": "2048x1536", "sizes": {
        "1440x1080": "横版图文", "2048x1536": "生图原始尺寸", "3000x2250": "高清横版"}},
    "9:16": {"gen": "1152x2048", "sizes": {
        "720x1280": "Spotify Canvas 最低", "1080x1920": "抖音、视频号、Stories 竖屏",
        "1440x2560": "2K 竖屏", "2160x3840": "4K 竖屏（放大）"}},
    "16:9": {"gen": "2048x1152", "sizes": {
        "1280x720": "YouTube 缩略图", "1920x1080": "1080p 视频封面、横屏",
        "2560x1440": "2K 横屏", "3840x2160": "4K 横屏（放大）"}},
    "2:3":  {"gen": "1360x2048", "sizes": {"1080x1620": "竖版海报", "2000x3000": "高清竖版海报"}},
    "3:2":  {"gen": "2048x1360", "sizes": {"1620x1080": "横版", "3000x2000": "高清横版"}},
}


def parse_size(s):
    w, h = (int(x) for x in s.lower().replace("×", "x").split("x"))
    return w, h


def resolve(ratio=None, size=None, fmt=None):
    """返回 {ratio, size, format, gen, upscale}；比例和分辨率对不上时报错"""
    ratio = ratio or DEFAULT["ratio"]
    if ratio not in RATIOS:
        raise ValueError("不支持的比例 %s，可选：%s" % (ratio, ", ".join(RATIOS)))
    size = size or (DEFAULT["size"] if ratio == "1:1" else list(RATIOS[ratio]["sizes"])[1 if len(RATIOS[ratio]["sizes"]) > 2 else 0])
    w, h = parse_size(size)
    rw, rh = (int(x) for x in ratio.split(":"))
    if abs(w / h - rw / rh) > 0.01:
        raise ValueError("分辨率 %s 和比例 %s 不一致" % (size, ratio))
    fmt = (fmt or DEFAULT["format"]).lower()
    if fmt not in FORMATS:
        raise ValueError("不支持的格式 %s，可选：webp、png" % fmt)
    gw, gh = parse_size(RATIOS[ratio]["gen"])
    return {"ratio": ratio, "size": "%dx%d" % (w, h), "format": fmt, "gen": RATIOS[ratio]["gen"], "upscale": w > gw}


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(resolve(*sys.argv[1:4]), ensure_ascii=False))
    else:
        print(json.dumps({"default": DEFAULT, "formats": FORMATS, "ratios": RATIOS}, ensure_ascii=False, indent=1))
