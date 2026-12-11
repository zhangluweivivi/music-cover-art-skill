#!/usr/bin/env python3
"""fetch_refs.py — 从公开封面库读取审美画像、挑选候选参考图。

数据源（--base）默认是公开封面库 https://www.zerozone.online，也可以是一个本地目录
（目录里需要有 cover-library/data.json、cover-library/taste_profile.md、cover-library/orig/、votes.json）。

用法:
  python3 fetch_refs.py profile                      # 打印最新审美画像（markdown）
  python3 fetch_refs.py genres                       # 列出分类及数量（含被标"喜欢"的数量）
  python3 fetch_refs.py candidates --out ref/ [--genre 嘻哈说唱] [--keyword "trap,dance"] [--n 8]
      挑 n 张候选：先取被标"喜欢"的同分类封面，再按关键词补充，绝不选被标"不喜欢"的；
      下载原图到 out/A.jpg、B.jpg…，拼成 out/ref_choices.jpg，并输出每张的信息（JSON）。
"""
import argparse, io, json, os, sys, urllib.request, urllib.error

try:  # 非 UTF-8 终端也能输出中文
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    import io as _io; sys.stdout = _io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

UA = {"User-Agent": "music-cover-art-skill"}


def get(base, path, raw=False):
    if base.startswith("http"):
        url = base.rstrip("/") + "/" + path.lstrip("/")
        b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
    else:
        b = open(os.path.join(base, path.lstrip("/")), "rb").read()
    return b if raw else b.decode("utf-8")


def load(base):
    items = json.loads(get(base, "cover-library/data.json"))["items"]
    try:
        votes = json.loads(get(base, "covers-api/votes" if base.startswith("http") else "votes.json"))
        # 本地目录里的 votes.json 是服务端原始格式 {id: {"v": 1/-1, "t": 时间}}，统一成 {id: 1/-1}
        votes = {k: (v.get("v") if isinstance(v, dict) else v) for k, v in votes.items()}
    except Exception:
        votes = {}
    return items, votes


def cmd_profile(a):
    print(get(a.base, "cover-library/taste_profile.md"))


def cmd_genres(a):
    items, votes = load(a.base)
    cnt, liked = {}, {}
    for d in items:
        cnt[d["k"]] = cnt.get(d["k"], 0) + 1
        if votes.get(d["i"]) == 1:
            liked[d["k"]] = liked.get(d["k"], 0) + 1
    for k, n in sorted(cnt.items(), key=lambda x: -x[1]):
        print("%s\t共 %d\t喜欢 %d" % (k, n, liked.get(k, 0)))


def cmd_candidates(a):
    from PIL import Image, ImageDraw, ImageFont
    items, votes = load(a.base)
    kws = [k.strip().lower() for k in (a.keyword or "").split(",") if k.strip()]

    def score(d):
        text = (d["t"] + " " + d.get("g", "") + " " + d["k"]).lower()
        s = 10 if (a.genre and a.genre in d["k"]) else 0  # 分类优先，支持写"嘻哈"这样的部分名称
        return s + sum(1 for k in kws if k in text)

    pool = [d for d in items if votes.get(d["i"]) != -1]          # 绝不用"不喜欢"的
    liked = sorted([d for d in pool if votes.get(d["i"]) == 1], key=score, reverse=True)
    picked = [d for d in liked if score(d) > 0] or liked
    if len(picked) < a.n:                                         # 不够时从未标注的同类里补
        picked += sorted([d for d in pool if votes.get(d["i"]) != 1 and score(d) > 0], key=score, reverse=True)
    picked = picked[:a.n]
    os.makedirs(a.out, exist_ok=True)
    T, meta = 360, []
    sheet = Image.new("RGB", (4 * T, max(1, (len(picked) + 3) // 4) * (T + 40)), "white")
    draw = ImageDraw.Draw(sheet)
    font = None
    for fp in ["/System/Library/Fonts/PingFang.ttc", "C:/Windows/Fonts/msyh.ttc",
               "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
               "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
               "/usr/share/fonts/wqy-microhei/wqy-microhei.ttc",
               "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"]:
        if os.path.exists(fp):
            font = ImageFont.truetype(fp, 20); break
    for i, d in enumerate(picked):
        key = chr(65 + i)
        b = get(a.base, "cover-library/orig/%s.%s" % (d["i"], d["x"]), raw=True)
        path = os.path.join(a.out, "%s.%s" % (key, d["x"]))
        open(path, "wb").write(b)
        im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((T, T))
        x, y = (i % 4) * T, (i // 4) * (T + 40)
        sheet.paste(im, (x + (T - im.width) // 2, y + (T - im.height) // 2))
        label = "%s  %s" % (key, d["t"][:22])
        if font is None:  # 没有中文字体时默认字体只支持拉丁字符，只写字母编号
            label = label.encode("latin-1", "ignore").decode("latin-1").strip() or key
        draw.text((x + 8, y + T + 8), label, fill="black", font=font)
        meta.append({"key": key, "file": path, "title": d["t"], "author": d["c"], "genre": d["k"],
                     "tags": d.get("g", "")[:120], "liked": votes.get(d["i"]) == 1,
                     "source": "https://suno.com/song/" + d["i"]})
    sheet_path = os.path.join(a.out, "ref_choices.jpg"); sheet.save(sheet_path, quality=88)
    print(json.dumps({"sheet": sheet_path, "candidates": meta}, ensure_ascii=False, indent=1))


ap = argparse.ArgumentParser()
ap.add_argument("cmd", choices=["profile", "genres", "candidates"])
ap.add_argument("--base", default=os.environ.get("COVER_LIBRARY", "https://www.zerozone.online"))
ap.add_argument("--out", default="ref")
ap.add_argument("--genre"); ap.add_argument("--keyword"); ap.add_argument("--n", type=int, default=8)
a = ap.parse_args()
for _k in ("genre", "keyword"):  # 非 UTF-8 终端传入的中文参数还原成正常字符串
    _v = getattr(a, _k)
    if _v:
        try:
            setattr(a, _k, os.fsencode(_v).decode("utf-8"))
        except Exception:
            pass
try:
    {"profile": cmd_profile, "genres": cmd_genres, "candidates": cmd_candidates}[a.cmd](a)
except urllib.error.URLError as e:
    sys.exit("无法访问封面库 %s：%s。可用 --base 或环境变量 COVER_LIBRARY 换成可访问的地址或本地目录。" % (a.base, e))
