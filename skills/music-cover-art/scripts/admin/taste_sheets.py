#!/usr/bin/env python3
"""taste_sheets.py — 把用户的"喜欢/不喜欢"标注拼成对比图，供 agent 看图归纳审美。

输入：标注导出文件（JSON 数组），每条至少含
  id, vote(1 喜欢 / -1 不喜欢), voted_at(时间戳), title, thumb(本地缩略图路径)；可选 genre/tags。
用法：
  python3 taste_sheets.py VOTES_JSON OUT_DIR [--profile PROFILE_MD] [--all]
  默认只出"上次更新审美画像之后新增的标注"（读 PROFILE_MD 头部的 last_vote_ts）；--all 出全部。
输出：OUT_DIR/like_N.jpg、dislike_N.jpg（每张最多 30 格）和一行 JSON 统计。
"""
import argparse, json, os, re, collections
from PIL import Image, ImageDraw
import sys

try:  # 非 UTF-8 终端也能输出中文
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    import io as _io; sys.stdout = _io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ap = argparse.ArgumentParser()
ap.add_argument("votes"); ap.add_argument("out")
ap.add_argument("--profile"); ap.add_argument("--all", action="store_true")
a = ap.parse_args()

votes = json.load(open(a.votes))
since = 0
if a.profile and os.path.exists(a.profile) and not a.all:
    m = re.search(r"last_vote_ts:\s*(\d+)", open(a.profile, encoding="utf-8").read())
    since = int(m.group(1)) if m else 0
new = [v for v in votes if int(v.get("voted_at", 0)) > since]
os.makedirs(a.out, exist_ok=True)
for f in os.listdir(a.out):
    if re.match(r"(like|dislike)_\d+\.jpg$", f):
        os.remove(os.path.join(a.out, f))

T, COLS = 220, 6
sheets = []
for val, name in [(1, "like"), (-1, "dislike")]:
    xs = sorted([v for v in new if v.get("vote") == val], key=lambda v: str(v.get("genre", "")))
    for p in range(0, len(xs), 30):
        chunk = xs[p:p + 30]; rows = (len(chunk) + COLS - 1) // COLS
        s = Image.new("RGB", (COLS * T, rows * (T + 18)), "white"); d = ImageDraw.Draw(s)
        for i, v in enumerate(chunk):
            try:
                im = Image.open(v["thumb"]).convert("RGB")
            except Exception:
                continue
            im.thumbnail((T, T)); x, y = (i % COLS) * T, (i // COLS) * (T + 18)
            s.paste(im, (x + (T - im.width) // 2, y + (T - im.height) // 2))
            d.text((x + 3, y + T + 3), f"{p + i + 1} {str(v.get('title', ''))[:24]}", fill="black")
        path = os.path.join(a.out, f"{name}_{p // 30 + 1}.jpg"); s.save(path, quality=85); sheets.append(path)

def g(v): return str(v.get("genre") or "未分类")
print(json.dumps({
    "total_votes": len(votes),
    "likes_total": sum(v.get("vote") == 1 for v in votes),
    "dislikes_total": sum(v.get("vote") == -1 for v in votes),
    "new_since_profile": len(new),
    "last_vote_ts": max([int(v.get("voted_at", 0)) for v in votes] or [0]),
    "new_like_by_genre": collections.Counter(g(v) for v in new if v.get("vote") == 1).most_common(),
    "new_dislike_by_genre": collections.Counter(g(v) for v in new if v.get("vote") == -1).most_common(),
    "sheets": sheets}, ensure_ascii=False))
