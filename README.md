# music-cover-art

zhangluweivivi 的开源 Agent Skills。适用于 Claude Code、Codex、Cursor、OpenCode 等支持 Agent Skills 的 agent。

Open-source agent skills by zhangluweivivi, for any agent that supports Agent Skills (Claude Code, Codex, Cursor, OpenCode, …).

## music-cover-art · 音乐封面生成

为一首歌生成 1–3 张专辑封面（1080×1080 WebP）。agent 会先问清歌曲在讲什么、什么情绪、什么曲风，再从公开封面库里挑出同类的好封面让你选参考图，然后用 MiniMax-H3-Image 按参考图出图，看图把关后交付。

Generates 1–3 album covers (1080×1080 WebP) for a song. The agent asks what the song is about, its mood and genre, lets you pick reference covers from a curated public library, generates with MiniMax-H3-Image from those references, reviews the results and delivers.

- 封面库 / Cover library：https://www.zerozone.online/?tab=covers
- 审美画像 / Taste profile：https://www.zerozone.online/cover-library/taste_profile.md （由封面库管理员持续标注聚合 / aggregated from the curator's ongoing likes and dislikes）

### 安装 / Install

```bash
npx skills add zhangluweivivi/skills --skill music-cover-art -g
```

不会用命令行？把下面这句话发给你的 agent：

> 请帮我安装这个 skill：运行 `npx skills add zhangluweivivi/skills --skill music-cover-art -g`，装好后告诉我还需要配置什么。

### 需要 / Requirements

- Python 3 + Pillow：`pip install pillow`
- MiniMax API key（生图费用由你自己的账号承担 / you pay for your own generations）：
  ```bash
  export MINIMAX_API_KEY=你的key
  export MINIMAX_REGION=cn      # 国内账号；海外账号用 global
  ```

### 使用 / Usage

对 agent 说：「帮我给《歌名》做个封面，曲风是 xxx」。

Tell your agent: "Make a cover for my song <title>, genre <genre>."

## 版权说明 / Copyright

封面库中的封面采集自 Suno 公开页面，版权归各自作者所有，仅作学习研究展示，每张图都标注了作者与出处。skill 只借用参考图的美术方向，不复刻具体内容。作者如需删除，请[提交删除请求](https://github.com/zhangluweivivi/skills/issues/new?title=%E5%B0%81%E9%9D%A2%E5%88%A0%E9%99%A4%E8%AF%B7%E6%B1%82&labels=takedown)。

Covers in the library were collected from public Suno pages and belong to their creators; they are shown for study and research only, each credited with author and source. The skill borrows only the art direction of references and does not copy their content. Creators can [request removal here](https://github.com/zhangluweivivi/skills/issues/new?title=Takedown%20request&labels=takedown).

## License

代码以 MIT 协议开源；不包括封面库中的图片。 / Code is MIT-licensed; this does not cover the images in the cover library.
