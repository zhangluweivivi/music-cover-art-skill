#!/usr/bin/env python3
"""用 MiniMax-H3-Image 按参考图生成图片（key 不打印）
用法:
  python3 h3_gen.py --prompt "..." --ref a.jpg [--ref b.jpg ...] --out out.jpg [--n 2] [--size 2048x2048]
  不传 --ref 则走纯文生图。参考图在提示词里按上传顺序称为 image 1, image 2 ...
"""
import argparse, base64, json, os, sys, time, urllib.request, urllib.error, mimetypes

try:  # 非 UTF-8 终端也能输出中文
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    import io as _io; sys.stdout = _io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ap = argparse.ArgumentParser()
ap.add_argument("--prompt", required=True)
ap.add_argument("--ref", action="append", default=[])
ap.add_argument("--out", required=True)
ap.add_argument("--n", type=int, default=1)
ap.add_argument("--size", default="2048x2048")
ap.add_argument("--model", default="MiniMax-H3-Image")
a = ap.parse_args()

# key：优先环境变量 MINIMAX_API_KEY，其次 mmx CLI 的配置文件 ~/.mmx/config.json
# 区域：MINIMAX_REGION=cn（api.minimaxi.com）或 global（api.minimax.io），默认取配置文件里的 region，再默认 cn
cfg = {}
try:
    cfg = json.load(open(os.path.expanduser("~/.mmx/config.json")))
except Exception:
    pass
key = os.environ.get("MINIMAX_API_KEY") or cfg.get("api_key") or cfg.get("apiKey") or (cfg.get("auth") or {}).get("api_key")
if not key:
    sys.exit("缺少 MiniMax API key：设置环境变量 MINIMAX_API_KEY，或用 mmx CLI 登录")
region = os.environ.get("MINIMAX_REGION") or cfg.get("region") or "cn"
host = "https://api.minimaxi.com" if region == "cn" else "https://api.minimax.io"

body = {"model": a.model, "prompt": a.prompt, "size": a.size, "n": a.n, "response_format": "url"}
if a.ref:
    imgs = []
    for p in a.ref:
        if p.startswith("http"):
            imgs.append({"image_url": p})
        else:
            mt = mimetypes.guess_type(p)[0] or "image/jpeg"
            imgs.append({"image_url": "data:%s;base64,%s" % (mt, base64.b64encode(open(p, "rb").read()).decode())})
    body["images"] = imgs
    url = host + "/v1/images/edits"
else:
    url = host + "/v1/images/generations"

req = urllib.request.Request(url, data=json.dumps(body).encode(),
                             headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
t = time.time()
try:
    r = json.load(urllib.request.urlopen(req, timeout=600))
except urllib.error.HTTPError as e:
    print(json.dumps({"ok": False, "http": e.code, "error": e.read().decode("utf-8", "ignore")[:500]}, ensure_ascii=False))
    sys.exit(1)
base, ext = os.path.splitext(a.out)
saved = []
for i, d in enumerate(r.get("data") or []):
    path = a.out if a.n == 1 else f"{base}_{i + 1}{ext}"
    if d.get("url"):
        open(path, "wb").write(urllib.request.urlopen(d["url"], timeout=180).read())
    elif d.get("b64_json"):
        open(path, "wb").write(base64.b64decode(d["b64_json"]))
    saved.append(path)
print(json.dumps({"ok": bool(saved), "saved": saved, "seconds": round(time.time() - t),
                  "revised_prompt": (r.get("data") or [{}])[0].get("revised_prompt", "")[:300]}, ensure_ascii=False))
