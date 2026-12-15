#!/usr/bin/env python3
"""batch.py — 自动模式（批量生产）的准备、记账和汇总

  python3 batch.py init   --brief brief.json --out DIR      # 读上游简报，整批只拉一次封面库数据，建目录，排出每首歌的参考图来源
  python3 batch.py record --out DIR --song-dir DIR/<歌> --keys A[,B] --direction "继承的美术方向" [--palette "红、金、黑"]
                                                              # 记下本组（同一任务 / 同一专辑）用的参考图和配色，组内后续歌曲复用
  python3 batch.py report --out DIR                         # 汇总每首歌的 cover.json，生成 review.html（人工抽查页）和 summary.json

组 = 上游简报里的 album；没有 album 时用 task_id。同组共用参考图和配色；不同组之间不重复使用参考图。
记账文件默认 ~/.music-cover-art/ledger.json，可用环境变量 MCA_LEDGER 改位置（多台机器共用时指向同一个文件）。
"""
import argparse, html, json, os, re, shutil, subprocess, sys, time, urllib.request

try:  # 非 UTF-8 终端也能输出中文
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    import io as _io; sys.stdout = _io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cover_specs import resolve  # noqa: E402

LEDGER = os.environ.get("MCA_LEDGER") or os.path.expanduser("~/.music-cover-art/ledger.json")


def load_json(p, default):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def save_json(p, obj):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    json.dump(obj, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def slug(s):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", s).strip("_")[:40] or "song"


def fetch(src, dst):
    if src.startswith("http"):
        open(dst, "wb").write(urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": "music-cover-art-skill"}), timeout=120).read())
    else:
        shutil.copy(os.path.expanduser(src), dst)


def cmd_init(a):
    brief = load_json(a.brief, None)
    if not brief or not brief.get("songs"):
        sys.exit("简报里没有 songs")
    out = brief.get("output") or {}
    try:
        spec = resolve(out.get("ratio"), out.get("size"), out.get("format"))
    except ValueError as e:
        sys.exit(str(e))
    group = brief.get("album") or brief.get("task_id") or "task-%d" % time.time()
    os.makedirs(a.out, exist_ok=True)
    lib = os.path.join(a.out, "_library")

    # 整批只拉一次封面库数据
    r = subprocess.run([sys.executable, os.path.join(HERE, "fetch_refs.py"), "snapshot", "--out", lib, "--base", a.base],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    library_ok = r.returncode == 0
    library_err = "" if library_ok else (r.stderr or r.stdout).strip()[-300:]

    # 其他组用过的参考图，本组不再选
    ledger = load_json(LEDGER, {"groups": {}})
    used_elsewhere = sorted({x["id"] for g, v in ledger["groups"].items() if g != group for x in v.get("refs", [])})
    os.makedirs(lib, exist_ok=True)
    save_json(os.path.join(lib, "exclude.json"), used_elsewhere)
    mine = ledger["groups"].get(group)

    upstream = brief.get("refs") or []
    plan = []
    for song in brief["songs"]:
        d = os.path.join(a.out, slug(song["title"]))
        for sub in ("ref", "raw", "out"):
            os.makedirs(os.path.join(d, sub), exist_ok=True)
        refs, source = [], None
        if upstream:  # 1. 上游自带参考图优先
            for i, src in enumerate(upstream):
                p = os.path.join(d, "ref", "U%d%s" % (i + 1, os.path.splitext(src.split("?")[0])[1] or ".jpg"))
                fetch(src, p); refs.append({"file": p, "from": src})
            source = "upstream"
        elif mine and mine.get("refs") and library_ok:  # 2. 同组已定好的参考图，直接复用
            for i, x in enumerate(mine["refs"]):
                p = os.path.join(d, "ref", "G%d.%s" % (i + 1, x["ext"]))
                open(p, "wb").write(_lib_get(lib, "cover-library/orig/%s.%s" % (x["id"], x["ext"])))
                refs.append(dict(x, file=p))
            source = "group"
        elif library_ok:  # 3. 去封面库挑
            source = "library"
        else:  # 4. 封面库不可用：不用参考图，按审美画像文字生成
            source = "none"
        plan.append({"title": song["title"], "dir": d, "ref_source": source, "refs": refs})

    result = {"group": group, "spec": spec, "title_text": bool(brief.get("title_text")), "count": int(out.get("count", 1)),
              "library": {"ok": library_ok, "path": lib if library_ok else None, "error": library_err,
                          "exclude": os.path.join(lib, "exclude.json"), "excluded": len(used_elsewhere)},
              "group_style": {k: mine.get(k) for k in ("direction", "palette")} if mine else None,
              "songs": plan}
    save_json(os.path.join(a.out, "plan.json"), result)
    print(json.dumps(result, ensure_ascii=False, indent=1))


def _lib_get(lib, path):
    """从批次快照读文件；快照里没有（原图）就回源下载"""
    f = os.path.join(lib, path)
    if os.path.exists(f):
        return open(f, "rb").read()
    origin = load_json(os.path.join(lib, "snapshot.json"), {}).get("origin", "")
    if origin.startswith("http"):
        url = origin.rstrip("/") + "/" + path
        return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "music-cover-art-skill"}), timeout=120).read()
    return _lib_get(origin, path)


def cmd_record(a):
    plan = load_json(os.path.join(a.out, "plan.json"), None)
    if not plan:
        sys.exit("先运行 init")
    cands = {m["key"]: m for m in load_json(os.path.join(a.song_dir, "ref", "candidates.json"), [])}
    keys = [k.strip().upper() for k in (a.keys or "").split(",") if k.strip()]
    if any(k not in cands for k in keys):
        sys.exit("--keys 要写 candidates.json 里的编号，可选：%s" % ",".join(cands))
    ledger = load_json(LEDGER, {"groups": {}})
    g = ledger["groups"].setdefault(plan["group"], {"refs": [], "songs": []})
    if keys:
        g["refs"] = [{k2: cands[k][k2] for k2 in ("id", "ext", "title", "author", "source")} for k in keys]
    if a.direction:
        g["direction"] = a.direction
    if a.palette:
        g["palette"] = a.palette
    title = next((s["title"] for s in plan["songs"] if os.path.samefile(s["dir"], a.song_dir)), os.path.basename(a.song_dir))
    if title not in g["songs"]:
        g["songs"].append(title)
    g["updated"] = int(time.time())
    save_json(LEDGER, ledger)
    print(json.dumps({"group": plan["group"], "ledger": LEDGER, "record": g}, ensure_ascii=False, indent=1))


def cmd_report(a):
    plan = load_json(os.path.join(a.out, "plan.json"), {"songs": []})
    rows, summary = [], {"group": plan.get("group"), "total": 0, "needs_review": 0, "songs": []}
    for s in plan["songs"]:
        cj = load_json(os.path.join(s["dir"], "cover.json"), None)
        if cj is None:
            cj = {"song": s["title"], "status": "failed", "flags": ["没有生成 cover.json"]}
        flags = list(cj.get("flags") or [])
        if cj.get("status") not in ("ok",) and "状态：%s" % cj.get("status") not in flags:
            flags.insert(0, "状态：%s" % cj.get("status"))
        review = bool(flags)
        summary["total"] += 1; summary["needs_review"] += review
        summary["songs"].append({"song": cj.get("song", s["title"]), "status": cj.get("status"), "needs_review": review,
                                 "flags": flags, "covers": [c.get("file") for c in cj.get("covers", [])]})
        imgs = "".join('<img src="%s">' % html.escape(os.path.relpath(os.path.join(s["dir"], c["file"]) if not os.path.isabs(c["file"]) else c["file"], a.out))
                       for c in cj.get("covers", []) if c.get("file"))
        refs = "<br>".join('参考：<a href="%s">%s</a> · %s' % (html.escape(r.get("source", "")), html.escape(r.get("title", "")), html.escape(r.get("author", "")))
                           for r in cj.get("refs", []))
        rows.append('<div class="card %s"><div class="imgs">%s</div><h3>%s %s</h3><p>%s</p><ul>%s</ul><p class="m">%s</p></div>' % (
            "rv" if review else "", imgs or "<div class=none>无图</div>", html.escape(cj.get("song", s["title"])),
            '<span class="tag">建议人工复核</span>' if review else '<span class="ok">通过</span>',
            refs or "参考：无（按审美画像生成）" if cj.get("status") != "failed" else "",
            "".join("<li>%s</li>" % html.escape(f) for f in flags),
            html.escape("；".join(cj.get("assumptions") or []))))
    rows.sort(key=lambda r: 'class="card rv' not in r)  # 需要复核的排前面
    page = """<!doctype html><meta charset="utf-8"><title>封面复核 · %s</title>
<style>body{font-family:-apple-system,"PingFang SC",sans-serif;background:#111;color:#eee;margin:24px}
h1{font-size:20px}.card{background:#1c1c1e;border-radius:12px;padding:14px;margin:12px 0;border:2px solid transparent}
.card.rv{border-color:#e0577a}.imgs{display:flex;gap:8px;flex-wrap:wrap}.imgs img{height:240px;border-radius:8px}
h3{margin:10px 0 4px}.tag{background:#e0577a;color:#fff;font-size:12px;padding:2px 8px;border-radius:10px}
.ok{background:#2e7d32;color:#fff;font-size:12px;padding:2px 8px;border-radius:10px}a{color:#8ab4ff}
li{color:#ffb4c4}.m{color:#999;font-size:13px}.none{color:#777}</style>
<h1>封面复核 · %s　共 %d 首，建议人工复核 %d 首</h1>%s""" % (
        html.escape(str(plan.get("group"))), html.escape(str(plan.get("group"))), summary["total"], summary["needs_review"], "".join(rows))
    open(os.path.join(a.out, "review.html"), "w", encoding="utf-8").write(page)
    save_json(os.path.join(a.out, "summary.json"), summary)
    print(json.dumps(dict(summary, review_page=os.path.join(a.out, "review.html")), ensure_ascii=False, indent=1))


ap = argparse.ArgumentParser()
ap.add_argument("cmd", choices=["init", "record", "report"])
ap.add_argument("--brief"); ap.add_argument("--out", required=True)
ap.add_argument("--base", default=os.environ.get("COVER_LIBRARY", "https://www.zerozone.online"))
ap.add_argument("--song-dir"); ap.add_argument("--keys"); ap.add_argument("--direction"); ap.add_argument("--palette")
a = ap.parse_args()
{"init": cmd_init, "record": cmd_record, "report": cmd_report}[a.cmd](a)
