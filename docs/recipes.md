# 常用命令与工程

日常用法是跟 Agent 说话。以下适合复跑示例、批量导出和排查问题。在仓库根目录运行，输出用新名字。这些命令对同一份工程文件工作。图文素材在磁盘上，分析和选镜由 Agent 完成。

~~~sh
python skills/photo-clue/scripts/photo_clue.py image examples/arch/one.json --out clue.png
python skills/photo-clue/scripts/photo_clue.py cards examples/arch/plan.json --profile xhs --out pages
python skills/photo-clue/scripts/photo_clue.py cards examples/arch/plan.json --profile wechat --out article
python skills/photo-clue/scripts/photo_clue.py preview examples/arch/plan.json --profile vertical --overlay --out check.jpg
python skills/photo-clue/scripts/photo_clue.py check examples/arch/plan.json --evidence --profile vertical --report geometry.json
python skills/photo-clue/scripts/photo_clue.py video examples/arch/plan.json --out film.mp4 --report export.json
~~~

| 能力 | 选择 |
| --- | --- |
| 单页返修 | 多镜计划加 `--scene 2`，从 1 算起。单独的 image 不显示总页码，cards 和 video 单独试镜保留页码与待核对提示 |
| 竖屏图 | `image` 或 `cards` 加 `--profile vertical` |
| 无声、仅动效或默认配乐 | `video` 加 `--audio mute`、`--audio effects` 或 `--audio score` |
| 实际位置检查 | `--report 报告.json` 输出可读区域、帧数和各项边界，`check --still` 单测竖屏静态布局 |
| 自定义 | `--font 文件路径` 或 `--profile 自定义.json`。字体要能覆盖画面里的每个字 |
| 旧计划 | `python skills/photo-clue/scripts/render.py 旧计划.json --preview --out 检查.jpg`。旧版缺少查证记录时先补 case 和实景对照。只试排时才用 --draft，不能把草稿交成定位片 |

## 查到哪一步停下来

只问地点不必安装 Python。由 Agent 依据[查证规则](../skills/photo-clue/SKILL.md#何时交还判断权)判断每轮有没有新证据，用户不用计数。一轮要有问题、外查和实际比对。若已有 Python，Agent 可用下列命令复核默认预算。它只读传入参数，不读取照片、不联网、不写进度，也不会替宿主启动计时器或中断进行中的操作。

~~~sh
python skills/photo-clue/scripts/photo_clue.py checkpoint --elapsed 299 --rounds flat
python skills/photo-clue/scripts/photo_clue.py checkpoint --elapsed 300 --rounds gain flat
python skills/photo-clue/scripts/photo_clue.py checkpoint --rounds gain flat flat --candidate
~~~

三例依次为继续、因无有效候选且到时暂停、虽有候选仍因连续两轮无进展暂停。elapsed 为本段外查的秒数，缺少时钟可省略。rounds 按先后记录本段已完成的轮次。gain 表示查证推进，flat 表示没有影响范围、候选或独立证据。blocked 表示一次受阻的尝试，它消耗时间，不增加也不清零连续停滞的轮数。candidate 仅用于已有外部实景支持的具体候选。数字不代表置信度。已有结论可直接结束。用户同意再查才重计下一段，并沿用前面的材料。

## 复核一份查证记录

只想接着查，在原对话说「继续查，先不给提示」即可。想复核老桥示例，在仓库根目录运行以下命令。它只需 Python 标准库，不会联网、读取照片或改写计划。输出含答案。

~~~sh
python -B -S skills/photo-clue/scripts/photo_clue.py checkpoint --record examples/bridge/plan.json
~~~

先看 action。answered 表示 Agent 给出的地名满足记录层面的要求，continue 表示可继续核对，pause 表示先交还判断权。展开 candidates 能看到各个地点的支持、冲突、排除理由和缺口。这个例子把原片图注放在最后，分开记录最初查证和为影片另选的照片。轮次按已有查阅记录分组，未推测原始耗时。

需要诊断其他问题时，参见[记录格式与暂停示例](../skills/photo-clue/references/investigation.md)。可传一个带 investigation 的 case、包含 case 的工程，或用 `--record -` 从标准输入接收。输出是摘要，续查保留原有记录，在末尾补新资料。纯对话默认不在磁盘自动留档，换会话时需有用户指定的记录才能恢复。没有记录时仍可直接按文字规则工作。

新建图文或视频工程时，由 Agent 核对输入照片摘要、最终地名、每个可见特征与对应的实拍出处。只有明确填写了与结论一致的 investigation.answer，才可用带记录的工程揭晓地标。暂停或未决仍可制作展示具体疑点的分析。导出带 --report 时可查看 evidence.investigation 中的候选状态，报告和原始查阅资料应保持私有。

### 检查两处细节是否同时出现

上例的调查记录把「小拱孔」和「长楼尽头」放在 same_view 里。找到答案对应的候选，展开 same_view.best，打开其中的原始文件页。先看桥墩上的小拱孔，再看长楼右端的矮方塔，验证同一张日景图能不能同时解释原图这两处。如果达不到，missing 会列出这张实拍里还没核实的细节。

~~~sh
python skills/photo-clue/scripts/photo_clue.py check examples/bridge/plan.json --evidence --report bridge-review.json
~~~

在报告的 evidence.investigation.same_view 中沿 scenes 找到第 5、6 镜，两镜都对应 day.jpg。手工复查时也要看这两处在原图和对照里的位置是否一致。脚本只核对记录、文件与引用，不解读照片。一般问答由 Agent 选择是否需要这一步。

## 把实拍并排看

在对话里说「把刚才找到的几张实拍并排看一下，标出值得比的地方」即可。要复跑本地命令，可直接使用仓库已有的老桥练习图。需要 0.7.0 或更新的源码。先用 version 检查手里的独立发行包。

~~~sh
python skills/photo-clue/scripts/photo_clue.py version
python skills/photo-clue/scripts/photo_clue.py rank examples/bridge/photo.png examples/bridge/near.jpg examples/bridge/wide.jpg examples/bridge/day.jpg --cross-check --sheet review.png --report review.json
~~~

打开 review.png，左边是夜景。先看水面上方有没有小拱孔，再找远处长楼尽头的塔。右边 01、02、03 的编号对应命令里三张参考图。日夜和方向差异大，这一例可能一处标记也没有，仍然可以用照片逐个排除候选。另试一次，把原图也加到参考图末尾并使用新的输出文件名，报告会把该项的 copy_of 指向 0。

只要排序就省略两个输出选项。用 Pillow 能筛查缩略图和镜像，已有 OpenCV SIFT 和 NumPy 时才进行局部匹配。命令不下载素材，不自动安装软件。检查图和报告含用户材料，仅供本人复核，不能直接代替可发布的图文。[参数、结果含义与限制](../skills/photo-clue/references/ranking.md)

### 本地参考很多时

从 0.7.1 开始，可在参考图目录创建 UTF-8 文件 photos.txt，每行一个相对路径。以下示例里的 views/photos.txt 与所列照片在同一个目录。题图仍单独传入。也能用 `--list -` 从标准输入读取清单。

~~~text
one.jpg
day 02.png
subfolder/other.webp
~~~

~~~sh
python skills/photo-clue/scripts/photo_clue.py rank input.jpg --list views/photos.txt --brief --report review.json --sheet review.png
~~~

从 0.8.1 开始，简报把两种用途分开。review_first 里找其他视角与反例，source_first 里查可能的完整原片与图注，每组至多 5 个原编号。review.json 保留所有条目。超过 16 张时，review.png 只列这两组，其余情况画全。只要简报就省略 --sheet review.png。图片损坏会标出编号。命令不会自动遍历照片目录。

例如 review_first 是 [3, 2, 4, 5]，source_first 是 [1, 6]。打开 1 和 6 核实是否同一张照片的不同版本，再看 3 等其他照片能否同时解释题图里的几处细节。不要把同一张原片和它的转载算两份证据。实际输出见[实拍对照说明](../skills/photo-clue/references/ranking.md)。

**标记落在角落时看哪里？** 先看主体。两家媒体可能转载了同一实景，同一媒体也可能给完全不同的照片打上相同标识。局部匹配模式会在报告保留原始数量，若多数对应点只落在角落，对照图会提醒复查主体。标识可帮助查出处，真正能判断地点的仍是场景里的证据。

## 取证与复核

先用 Agent 查阅外部资料，再按[证据手册](../skills/photo-clue/references/evidence.md)填入实际查阅记录、实拍来源和结论对应的对比镜头。下面的文件名是占位示例。frame 读取本地有权使用的视频，记录实际时间。compare 用同尺寸图检查是否可能来自同一张原片。两个命令都不上传素材。

~~~sh
python skills/photo-clue/scripts/photo_clue.py frame source.webm --at 4 --out frame.png --report frame.json
python skills/photo-clue/scripts/photo_clue.py compare input.jpg park-1.jpg park-2.jpg
~~~

## 计划示例

[一张图多个定位点](../examples/arch/one.json) · [带检索记录的七镜实景对照](../examples/arch/plan.json) · [全部字段](../skills/photo-clue/references/making.md)

- 一个工程目录至少有原图工作副本和计划。1–40 个场景。图像只从计划目录及其子目录读取，方向校正后用相对坐标。保留项目内的首答、来源、公开用途和授权记录，导出与原件分开。只需做图不用规划配乐。
- `focus` 重新取景，`box` 随相机框选，`trace` 沿线描画。`marks` 安排 1 至 3 处带引线的说明，`keep_clear` 防止标签压住原图细节。多处说明和推近可拆成不同镜头。不要为了好看移动证据本身。
- `points` 按原照片左右顺序对齐两端，保留中间偏差。`wipe` 适用于视角和尺寸已对齐的图。`gallery` 依次给出真实候选，`select` 只用于已核实的选择。单张标注可用一张图。正式组图与视频先查证，若仍有疑点就把对照和疑点一起给观众。
- `preview` 每个镜头只取一个稳定画面，适合检查排版。`check` 逐帧测坐标但不产生视频。`video` 实际出片，再用 ffprobe 核对帧率、数量、编码和音轨。

如果提示缩短文字，保留结论和指向细节的动词，长背景移到配文。若两张图视野不同，请用上下对照而非滑动分界。发现结论错了，先修正原始判断的说明，再换对应镜头。不要悄悄换掉首次猜测。
