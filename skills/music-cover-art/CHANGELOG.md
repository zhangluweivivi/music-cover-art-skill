# Changelog


## 1.0.1 · 2026-12-11
- 第 1 步改为"缺什么才问什么"：用户已说明、前文已知或能从歌词等材料可靠推断的信息不再提问，直接找参考图，并用一句话说明理解供用户纠正。
- 移除仓库里误提交的本地 skill 链接；仓库改名为 music-cover-art-skill。

## 1.0.0 · 2026-12-11 · 首次开源
- 参考图驱动：从公开封面库挑选候选参考图，由用户选定，交给 MiniMax-H3-Image（1–16 张任意参考图）生图。
- 审美画像：唯一来源是封面库管理员持续标注的"喜欢 / 不喜欢"，集中聚合后发布在 `https://www.zerozone.online/cover-library/taste_profile.md`；每次运行读取最新版。
- 不绑定具体 agent；通过 `npx skills add zhangluweivivi/music-cover-art-skill --skill music-cover-art` 安装。
- 脚本：`fetch_refs.py`（读画像、挑候选参考图）、`h3_gen.py`（生图）、`finish_cover.py`（裁切导出，支持 macOS / Windows / Linux 字体）、`admin/taste_sheets.py`（管理员更新画像用）。
- 脚本在非 UTF-8 终端下也能正常输出中文。

## 开源前的内部迭代（摘要）
- 2026-10-29 初版：用 Suno Explore 封面定义"高级感"，用文字提示词生图（MiniMax image-01）。
- 2026-10-30：补充物理真实、色彩和谐、情绪不诡异；出图前先给用户看文字方案；扩大到 609 张样本，提出"先像一首歌，再谈高级感"。
- 2026-12-11：发现文字驱动的生图偏离用户审美，且旧模型的参考图只支持人像；改为参考图驱动 + 管理员标注聚合的审美画像。
