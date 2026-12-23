# Photo Clue · 图片线索

**给 Agent 一张照片，问它拍在哪儿。看它指出证据，再决定要不要做成图或视频。**

[English](README.en.md) · [安装包与源码](https://github.com/paiwoo/photo-clue-skill/releases/latest) · [看单张线索图](examples/arch/clue.png) · [看 39.9 秒实景对照](examples/arch/demo.mp4) · [安装与更新](docs/install.md) · [参与维护](CONTRIBUTING.md)

在电脑上打开 Codex，选好项目，把这句话发给它。

> 请从 https://github.com/paiwoo/photo-clue-skill 把 skills/photo-clue 安装到当前项目，装完帮我检查能不能调用。

在同一个项目里新开对话，选中 **`$photo-clue`**，发张旅行照问「这是哪儿？」想看标注就说「在图上圈给我看」，想做视频就说「把刚才查地点的过程做成竖屏视频」。

<p align="center">
  <a href="examples/arch/clue.png"><img src="examples/arch/clue.png" width="336" alt="左边的石拱与右侧的弧形岩坡，一张带引线的独立线索图"></a>
  <a href="examples/arch/demo.mp4"><img src="examples/arch/preview.gif" width="252" alt="实景对照的二倍速预览，原照与另一座石拱、视频帧和两位摄影者的作品逐个核对"></a>
</p>

<p align="center">左边看原图标注，右边看这处缺口怎样和四份实拍资料交叉核对（2 倍速）</p>

[石拱示例素材与出处](examples/arch/CREDITS.md)

## 跟着「看图猜地点」教程试一次

[练习图，不含答案](examples/bridge/photo.png) · [复跑 36.7 秒老桥视频](examples/bridge/README.md) · [老桥示例素材与出处，含答案](examples/bridge/CREDITS.md)

想自己猜，先把图片单独放在空项目里。想重现动画，拿到完整仓库后，在仓库根目录运行下方命令。示例已附三张开放许可的对照照片和查证记录。独立 Skill 只含使用能力，演示素材在仓库里。

~~~sh
python skills/photo-clue/scripts/photo_clue.py video examples/bridge/plan.json --out bridge.mp4
~~~

## 怎么开始

在能看图的 Codex 里选择 `$photo-clue`，发一张旧照。只发图片也行。

> 这是哪里？你是怎么看出来的？

**只问地点，也会查外部资料。** 先从画面找值得查的细节，换几种描述寻找相近的地方，再查公开照片、地图或视频。第一次找到的实拍角度不对，就换来源。你不用多说一句「去搜搜」。只想看文字结论，到这里就结束。

**查到哪一步，会告诉你。** 连续两轮没能缩小范围、核实独立细节或改变候选，或者外查满 5 分钟还没有有效候选，Agent 就暂停。你会看到已经确认的范围、可能的地点、各自哪里像、哪里不合，以及下一步最值得核对什么。没有城市依据时，保留环境范围和弱线索。你可以让它继续盲查，给一点提示，或就停在这里。计时依赖宿主时钟，无法计时时按轮次判断。[规则和复核方法](docs/recipes.md#查到哪一步停下来)

**两张照片各像一半，能定下来吗？** 看老桥示例。如果一张只拍到桥墩的小拱孔，另一张只拍到远处的矮方塔，还不知道两者是否在图中的位置。Agent 会接着找同时拍到两处的全景。做成图文或视频时，你能在[第 5、6 镜](examples/bridge/README.md)跟着同一张日景图，从桥墩看到长楼尽头。

**停下来后说「继续查」就行。** Agent 会接着上次缺的证据查，遇到转载或裁片会标明同源。你补充的提示会和最初判断分开保留。

**想亲眼比一比，可以说「把原图和找到的实拍并排给我看」。** 对照图左边是原图，右边保留参考图的完整视野。两边相同的数字标出值得看的位置。疑似裁片、镜像或转载会提示核对出处。角度差太大时就直接看两张图，不强行标点。[用仓库里的照片试一次](docs/recipes.md#把实拍并排看)。此功能从 0.7.0 源码开始提供，使用独立发行包时先看版本。

如果手里已经有一批参考图，把本次要用的文件交给 Agent 就行。[批量复核](docs/recipes.md#本地参考很多时)会分开找两类照片。一类可能是题图的完整原片，可以追溯图注和被裁掉的部分。另一类能提供其他视角，用来验证或推翻猜测。还可以把这些图按原编号排在一起看。

拿示例里的石拱来说。近看，左脚有个收窄的地方。翻出一段视频，同样的细腰却在右侧。这一帧先放一旁。再看 2005 年另一位摄影者的照片，缺口对上了。换一张 2006 年的照片，拱顶右边探出来的一小截也在。最后核对[原照标题](https://commons.wikimedia.org/wiki/File:Cloudy_Sunset_at_Delicate_Arch_(8520706358).jpg)，是美国犹他州的 **Delicate Arch**。

这组照片的出处已知，演示如何查证和展示差异。遇到陌生照片，Agent 应说明哪些候选被排除、哪些还分不清，附可核实的原始资料。若明确要求离线，或宿主确实无法联网，会标明实际范围。

| 你想做什么 | 接着说 | 得到什么 |
| --- | --- | --- |
| 只凭照片猜 | 先别上网，你看到了什么？ | 画面里的依据和暂时的推测 |
| 判断地点 | 这是哪里？ | 主动检索、核对实景，附相符和冲突之处与来源 |
| 接着查 | 继续，先不给提示 | 保留原有候选、反例和已查方向，换证据验证剩余疑点 |
| 标出线索 | 在照片上指给我看 | 一张带局部标注的图 |
| 发图文 | 把这几处拆成小红书图文 | 逐页排版的 3:4 图片，也可按公众号正文重排 |
| 做视频 | 把刚才怎么找到的过程做成视频 | 9:16 MP4，含本地配乐和动作音效，可静音 |
| 局部重做 | 第三张的字挡住窗户了，挪一下 | 保留原稿，修改对应页面或镜头 |

已知地点也可以直接做图。手头有两张不同年份的照片，可以跳过定位，让它对齐两个固定的参照点，看中间有没有变化。最初的[车站视频](https://x.com/paiven_x/status/2134965042701636020)在 01:11 展示了这个做法。那条片子完成后才有了这个 Skill。

## 安装一次

**让 Codex 代装**，用页首那句话即可。已有[独立安装包](https://github.com/paiwoo/photo-clue-skill/releases/latest)时，解压后把整个 `photo-clue` 目录放进项目的 `.agents/skills/`。装好后能看到 `.agents/skills/photo-clue/SKILL.md`。

**用终端安装**，在目标项目中执行以下 [Vercel Skills](https://github.com/vercel-labs/skills) 命令。需要 Node.js 22.20.0 或更新版本。

~~~sh
npx skills add paiwoo/photo-clue-skill --skill photo-clue -a codex
~~~

Codex 没发现新技能时，先检查目录有没有多套一层，再重新载入。其他环境可直接让 Agent 读取 [SKILL.md](skills/photo-clue/SKILL.md)。[版本提醒、离线更新与回退](docs/install.md) · [验证过的环境](docs/verification.md)

## 先跑示范，不用准备照片

只想看效果，直接点上面的图和视频。想在电脑上复跑，在仓库根目录选一个尚不存在的输出目录。

~~~sh
python tools/demo.py --out work/arch
~~~

只做图片可加 `--stills-only`。示范会按[这份计划](examples/arch/plan.json)复用已准备好的分析，无需模型或网络。你自己的照片由视觉 Agent 分析，脚本负责把位置画准确。无需自己写分镜、选坐标或准备参考视频。

| 使用范围 | 需要什么 |
| --- | --- |
| 查地点 | 能看图和检索公开资料的 Agent。仅离线观察无需联网 |
| 本地筛查与并排对照 | Python 3.9+、Pillow 9.2+。已有 OpenCV 4 的 SIFT 和 NumPy 时可按局部特征排序、查裁片、标出对应点。没有时仍可核对缩略图、做并排图 |
| 标注、图文、预览 | Python 3.9+、[Pillow](https://pillow.readthedocs.io/) 9.2+、能显示目标文字的本地字体 |
| 生成短片 | 再加 [FFmpeg](https://ffmpeg.org/download.html) 和 ffprobe，需 libx264，带声音时需 AAC |

## 同一张照片还能拆成连续图文

[![七张图文，从线索到不同角度的实拍，最后核对原图标题](examples/arch/pages.jpg)](examples/arch/demo.mp4)

[七镜工程](examples/arch/plan.json)保留检索记录和对照文件。视频 00:09 看同一公园的另一座拱门，00:15 看方向对不上的实拍帧，00:22 再核对左脚，00:28 转向拱顶。缺少外部实景时，Agent 会在同一查证预算内补查，触发暂停条件就先交代进度。正式导出会检查来源、同源图和结论对应的镜头。脚本只能查结构，实景真假与判断是否成立仍需看资料。[如何核对](skills/photo-clue/references/evidence.md)

## 每张图、每个镜头都要读得清

![带遮挡层的逐镜复核预览。红色部分预留给系统和平台控件，画面中的拱门、关键标注和文字留在可读范围。](examples/arch/check.jpg)

上图的红色区域留给状态栏、摄像头、导航、互动按钮和下方说明。正式成品不带红色遮罩。标注随照片缩放，文字和被指认的细节要一起通过检查。标签还可以避开你指定的原图细节。内置预设为保守模拟，设备和客户端会改变可见范围。详见[阅读区和逐帧检查](docs/screens.md)。

## 隐私、更新和参与维护

- 用适合分享的旧照和公开地标。不要追踪个人或查找私人住址。脚本不会将照片发给搜图网站。将照片交给在线模型仍受该服务的数据处理规则约束。
- 网络获准、已有 Python 时，Agent 可在使用后检查新正式版，默认最多每天一次。有更新先提示，决定权在你。可关闭提醒。断网照用已有文件。渲染命令不会检查版本。
- 欢迎提 Issue 反馈认错地点、文字遮挡或功能需求，也欢迎 PR。涉及隐私时可以只描述问题。[贡献说明](CONTRIBUTING.md) · [安全反馈](SECURITY.md) · [更新记录](CHANGELOG.md)
- [命令与工程格式](docs/recipes.md) · [目录和维护流程](docs/maintainers.md) · [MIT 许可](LICENSE)。
