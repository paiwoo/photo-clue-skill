# Photo Clue · 图片线索

**发一张照片，问「这是哪儿？」** Photo Clue 是一款看图找地点的开源 Skill。Agent 会查找公开照片和视频，指给你看哪里对得上、哪里容易认错。

[English](README.en.md) · [下载 Skill](https://github.com/paiwoo/photo-clue-skill/releases/latest) · [安装与更新](docs/install.md) · [更新记录](CHANGELOG.md)

<p align="center">
  <a href="examples/arch/clue.png"><img src="examples/arch/clue.png" width="40%" alt="线索图，标出了石拱的右侧拱脚和下方的弧形岩坡"></a>
  <a href="examples/arch/demo.mp4"><img src="examples/arch/preview.gif" width="30%" alt="两倍速视频预览，把原图与另一座石拱、视频帧和两张实拍逐一对照"></a>
</p>

**同一张照片，三种成品** · [单张线索图](examples/arch/clue.png) · [七页图文](examples/arch/pages.jpg) · [39.9 秒竖屏视频](examples/arch/demo.mp4) · [示例出处](examples/arch/CREDITS.md)

## 发张照片试试

在项目里打开支持 Skill 的 Agent，把这句话发给它。

> 请从 https://github.com/paiwoo/photo-clue-skill 安装 skills/photo-clue，检查当前项目能否调用它。

在同一项目里新开对话，选中 Photo Clue（Codex 中输入 `$photo-clue`），发一张旅行照，或者用这张[无字练习图](examples/bridge/photo.png)。只问地点就能看到判断、依据和出处。想做成图文或视频，再接着说一句，不用准备参考视频或分镜。

| 想做什么 | 接着说 |
| --- | --- |
| 看实拍对照 | 把原图和你找到的照片并排放，标出对应的位置。 |
| 做一张线索图 | 把最关键的两处圈出来，写清楚怎么看。 |
| 做图文 | 排成小红书 3:4 图文，最后一页揭晓。 |
| 做短视频 | 把刚才的查证过程做成 9:16 视频，先放对照，最后揭晓。 |

## 几座桥长得像，怎么认出这一座？

练习图里，桥墩上有个小拱孔，后方长楼的尽头还有一座矮方塔。要找的是**一张能同时看清这两处的全景**，这样才能核对它们的相对位置。

[老桥示例](examples/bridge/README.md)先拿另外两座桥做对照。一座的桥墩上看不到小拱孔，另一座的屋顶是一排尖顶。到第 5、6 镜，沿着同一张白天的全景从桥墩看到长楼尽头，两处都对上了。想自己猜，先只把练习图发到新对话里，做完再看[答案和实拍出处](examples/bridge/CREDITS.md)。

- **查到很多相似照片时**，Agent 会把原图的裁片、转载和其他视角分开。你也可以交给它[一批本地参考图](docs/recipes.md#本地参考很多时)，挑出最值得看的几张。
- **暂时分不清时**，它会告诉你已经缩小到哪儿、还有哪些候选、哪处没核上。连续两轮没进展，或外查满 5 分钟仍没有有效候选，就[暂停](docs/recipes.md#查到哪一步停下来)。说「继续查」就能接着上次的线索找。
- **做成图文或视频时**，先展示对照，再揭晓地点。每处关键判断都能[回查实拍依据](skills/photo-clue/references/evidence.md)。导出时逐页、逐帧检查[手机阅读安全区](docs/screens.md)。

## 在本地运行

查地点只需要能看图、能检索公开资料的 Agent。想离线看图就说「先别联网」，它会把看得见的细节和猜测分开。其他环境也可以让 Agent 直接读 [SKILL.md](skills/photo-clue/SKILL.md)。

<details>
<summary>用终端安装，或手动放入项目</summary>

在目标项目里执行以下命令（[Vercel Skills](https://github.com/vercel-labs/skills)，Node.js 22.20.0+）。

~~~sh
npx skills add paiwoo/photo-clue-skill --skill photo-clue -a codex
~~~

也可以下载[独立安装包](https://github.com/paiwoo/photo-clue-skill/releases/latest) `photo-clue-版本.zip`，解压后将整个 `photo-clue` 文件夹放入项目的 `.agents/skills/`，确认能看到 `.agents/skills/photo-clue/SKILL.md`。已有安装请按[原安装方式更新](docs/install.md)。

</details>

<details>
<summary>复做 36.7 秒老桥视频，或导出石拱图文</summary>

在完整仓库根目录执行，输出路径选未使用的名字。独立安装包不含示例。两个工程都附了查证记录和素材，可离线复跑。

~~~sh
python skills/photo-clue/scripts/photo_clue.py video examples/bridge/plan.json --out bridge.mp4
python tools/demo.py --stills-only --out work/arch
~~~

- 出图需要 Python 3.9+、Pillow 9.2+ 和支持目标文字的本地字体。视频另需 FFmpeg、ffprobe 和 libx264，带声音时需 AAC。
- [本地并排对照](docs/recipes.md#把实拍并排看)可以只用 Python 和 Pillow。已有 OpenCV 4 的 SIFT 和 NumPy 时，还可标出匹配点，复核疑似裁片和角落标识。
- 石拱示例的地点已知。原片里左侧拱脚收窄，一段视频里却是右侧收窄。[七镜工程](examples/arch/plan.json)里可以看到如何用其他实拍核对拱脚和拱顶。另见启发本项目的[车站视频](https://x.com/paiven_x/status/2134965042701636020)。

</details>

## 隐私与反馈

请用自己的旅行照或公开地标的照片，勿追踪个人或查找私人住址。本地脚本不会把照片上传到搜图网站，在线模型按各自的数据政策处理输入。允许联网时可检查正式版更新，先提示，由你决定是否更新。

遇到认错地点、标注遮挡，或有新需求，欢迎[提 Issue](https://github.com/paiwoo/photo-clue-skill/issues) 或[提交 PR](CONTRIBUTING.md)。反馈时请隐去私人信息。

[常用命令](docs/recipes.md) · [验证范围](docs/verification.md) · [项目结构](docs/maintainers.md) · [安全反馈](SECURITY.md) · [MIT 许可](LICENSE)
