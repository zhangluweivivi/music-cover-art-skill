#!/usr/bin/env python3
"""fetch_refs.py — 从公开封面库读取审美画像、挑选候选参考图。

数据源（--base）默认是公开封面库 https://www.zerozone.online，也可以是一个本地目录
（目录里需要有 cover-library/data.json、cover-library/taste_profile.md、cover-library/thumbs/、cover-library/orig/、votes.json）。

用法:
  python3 fetch_refs.py profile                      # 打印最新审美画像（markdown）
  python3 fetch_refs.py genres                       # 列出分类及数量（含被标"喜欢"的数量）
  python3 fetch_refs.py candidates --out ref/ [--genre 嘻哈说唱] [--keyword "trap,dance"] [--n 8]
      挑 n 张候选：先取被标"喜欢"的同分类封面，再按关键词补充，绝不选被标"不喜欢"的；
      用缩略图拼成 out/ref_choices.jpg（编号 A、B…），候选信息存到 out/candidates.json 并打印。
  python3 fetch_refs.py pick --out ref/ --keys A,C
      用户选定后，只下载这几张的原图到 out/A.jpg、C.jpg…，作为生图参考图。
  python3 fetch_refs.py snapshot --out DIR
      把封面数据、标注、审美画像拉一份到本地 DIR（批量时只拉一次）；之后用 --base DIR 读取，
      图片在本地没有时自动回源下载。
  candidates 可加 --exclude FILE（JSON 数组，要排除的封面 ID，如其他专辑用过的参考图）。
  candidates 的输出含 match：ok = 有同类"喜欢"的封面；weak = 只有同类未标注的；low = 没有同类。
"""
import argparse, gzip, io, json, os, sys, urllib.request, urllib.error

try:  # 非 UTF-8 终端也能输出中文
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    import io as _io; sys.stdout = _io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

UA = {"User-Agent": "music-cover-art-skill", "Accept-Encoding": "gzip"}


def get(base, path, raw=False):
    if base.startswith("http"):
        url = base.rstrip("/") + "/" + path.lstrip("/")
        r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60)
        b = r.read()
        if r.headers.get("Content-Encoding") == "gzip":  # 服务器压缩传输时解压
            b = gzip.decompress(b)
    else:
        f = os.path.join(base, path.lstrip("/"))
        snap = os.path.join(base, "snapshot.json")
        if not os.path.exists(f) and os.path.exists(snap):  # 快照里没有的图片，回源下载
            return get(json.load(open(snap, encoding="utf-8"))["origin"], path, raw)
        b = open(f, "rb").read()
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

    exclude = set(json.load(open(a.exclude, encoding="utf-8"))) if a.exclude and os.path.exists(a.exclude) else set()
    pool = [d for d in items if votes.get(d["i"]) != -1 and d["i"] not in exclude]  # 绝不用"不喜欢"的，也不用被排除的
    liked = sorted([d for d in pool if votes.get(d["i"]) == 1], key=score, reverse=True)
    hits = [d for d in liked if score(d) > 0]
    others = sorted([d for d in pool if votes.get(d["i"]) != 1 and score(d) > 0], key=score, reverse=True)
    match = "ok" if hits else ("weak" if others else "low")
    picked = hits or liked
    if len(picked) < a.n:                                         # 不够时从未标注的同类里补
        picked += others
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
        try:  # 选择图用缩略图拼，原图等用户选定后再下载
            b = get(a.base, "cover-library/thumbs/%s.webp" % d["i"], raw=True)
        except Exception:
            b = get(a.base, "cover-library/orig/%s.%s" % (d["i"], d["x"]), raw=True)
        im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((T, T))
        x, y = (i % 4) * T, (i // 4) * (T + 40)
        sheet.paste(im, (x + (T - im.width) // 2, y + (T - im.height) // 2))
        label = "%s  %s" % (key, d["t"][:22])
        if font is None:  # 没有中文字体时默认字体只支持拉丁字符，只写字母编号
            label = label.encode("latin-1", "ignore").decode("latin-1").strip() or key
        draw.text((x + 8, y + T + 8), label, fill="black", font=font)
        meta.append({"key": key, "id": d["i"], "ext": d["x"], "score": score(d), "title": d["t"], "author": d["c"], "genre": d["k"],
                     "tags": d.get("g", "")[:120], "liked": votes.get(d["i"]) == 1,
                     "source": "https://suno.com/song/" + d["i"]})
    sheet_path = os.path.join(a.out, "ref_choices.jpg"); sheet.save(sheet_path, quality=88)
    json.dump(meta, open(os.path.join(a.out, "candidates.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"sheet": sheet_path, "match": match, "candidates": meta}, ensure_ascii=False, indent=1))


def cmd_snapshot(a):
    os.makedirs(os.path.join(a.out, "cover-library"), exist_ok=True)
    for path in ("cover-library/data.json", "cover-library/taste_profile.md"):
        open(os.path.join(a.out, path), "wb").write(get(a.base, path, raw=True))
    votes = get(a.base, "covers-api/votes" if a.base.startswith("http") else "votes.json", raw=True)
    open(os.path.join(a.out, "votes.json"), "wb").write(votes)
    origin = a.base
    if not a.base.startswith("http") and os.path.exists(os.path.join(a.base, "snapshot.json")):
        origin = json.load(open(os.path.join(a.base, "snapshot.json"), encoding="utf-8"))["origin"]
    json.dump({"origin": origin, "time": int(__import__("time").time())}, open(os.path.join(a.out, "snapshot.json"), "w"))
    print(json.dumps({"snapshot": a.out, "origin": origin, "covers": len(json.loads(get(a.out, "cover-library/data.json"))["items"])}, ensure_ascii=False))


def cmd_pick(a):
    meta = {m["key"]: m for m in json.load(open(os.path.join(a.out, "candidates.json"), encoding="utf-8"))}
    keys = [k.strip().upper() for k in (a.keys or "").split(",") if k.strip()]
    if not keys or any(k not in meta for k in keys):
        sys.exit("--keys 要写候选编号，如 A,C；可选：%s" % ",".join(meta))
    done = []
    for k in keys:
        m = meta[k]
        path = os.path.join(a.out, "%s.%s" % (k, m["ext"]))
        open(path, "wb").write(get(a.base, "cover-library/orig/%s.%s" % (m["id"], m["ext"]), raw=True))
        done.append(dict(m, file=path))
    print(json.dumps({"refs": done}, ensure_ascii=False, indent=1))


ap = argparse.ArgumentParser()
ap.add_argument("cmd", choices=["profile", "genres", "candidates", "pick", "snapshot"])
ap.add_argument("--base", default=os.environ.get("COVER_LIBRARY", "https://www.zerozone.online"))
ap.add_argument("--out", default="ref")
ap.add_argument("--genre"); ap.add_argument("--keyword"); ap.add_argument("--n", type=int, default=8)
ap.add_argument("--keys", help="pick 用：选中的候选编号，如 A,C")
ap.add_argument("--exclude", help="candidates 用：要排除的封面 ID 列表（JSON 文件）")
a = ap.parse_args()
for _k in ("genre", "keyword"):  # 非 UTF-8 终端传入的中文参数还原成正常字符串
    _v = getattr(a, _k)
    if _v:
        try:
            setattr(a, _k, os.fsencode(_v).decode("utf-8"))
        except Exception:
            pass
try:
    {"profile": cmd_profile, "genres": cmd_genres, "candidates": cmd_candidates, "pick": cmd_pick, "snapshot": cmd_snapshot}[a.cmd](a)
except urllib.error.URLError as e:
    sys.exit("无法访问封面库 %s：%s。可用 --base 或环境变量 COVER_LIBRARY 换成可访问的地址或本地目录。" % (a.base, e))
