# Photo Clue 实作 · 看图认桥

[仅下载这张练习图](photo.png) · [示例素材与出处，含答案](CREDITS.md) · [主项目](../../README.md)

先把图片单独保存到一个没有这些资料的项目，只把图片发给能看图和检索的 Agent，问「这是哪儿？」如果要测试它独立判断的能力，不要把本目录、说明或照片链接一起交给它。旧会话和记忆有时也会透露线索。

## 先复核判断依据

想复盘时，在仓库根目录运行下面的命令。它直接读取已整理的查阅记录，输出会显示答案，不适合在猜地点前运行。它不重新搜索，也不向外传图。

~~~sh
python -B -S skills/photo-clue/scripts/photo_clue.py checkpoint --record examples/bridge/plan.json
~~~

本示例按原有资料整理为三个问题。先看桥墩和远处建筑能否同时核上，再看另两座老桥的差异，最后记录选来讲解的许可实拍和原图图注。白天的同一张实拍核对两个不同位置，仍只属于一组来源。没有可靠耗时就省略时间。详情见[查证记录](../../skills/photo-clue/references/investigation.md)。

查看回答对应的 same_view 记录，图号 162089641 对应仓库里的 day.jpg。第 5 镜看小拱孔，第 6 镜看长楼尽头的矮方塔，观众可以在一张日景实拍里核对两处。把这两个镜头拆成来自不同地方的局部近景，就没法复核它们的位置关系。

## 复跑文中的短片

在完整仓库根目录打开 Codex。可以说「请用 examples/bridge 里的工程，给我导出标注图和 9:16 视频，保留原件」。也可以直接使用下面的命令，换一个尚不存在的输出名。需要 Python 3.9+、Pillow 9.2+、中文字体、FFmpeg 和 ffprobe，详见[安装](../../docs/install.md)。

~~~sh
python skills/photo-clue/scripts/photo_clue.py doctor video
python skills/photo-clue/scripts/photo_clue.py image examples/bridge/one.json --out clue.png
python skills/photo-clue/scripts/photo_clue.py video examples/bridge/plan.json --out bridge.mp4
~~~

只要线索图就单独执行第二行。想检查字幕读不读得清，可以另做一张带预留区域的预览。

~~~sh
python skills/photo-clue/scripts/photo_clue.py preview examples/bridge/plan.json --profile vertical --overlay --out preview.jpg
~~~

这份 [plan.json](plan.json) 包含查证记录、来源、实景文件和标注位置。复跑无需重新查图或调用模型，会重放已经编排好的 7 个镜头。对照第 9 秒的桥墩和第 25 秒的屋顶，成片时长 36.7 秒。换照片请让 Agent 重新选线索和坐标，不能只替换图片文件。

## 这次如何核实

第一次用程序从经题材、尺寸与许可筛选的公共图片池中随机取样。输入经过居中裁切和缩放。先按画面记下判断，再查其他摄影者的实景和公开资料。公开练习图已移除 EXIF 里的地点描述。核对初始原图说明后，挑选了可用于本演示的三张实拍。片中顺序按观察位置编排。样本只有一张，不能推断通用准确率。电影式的镜头和线条由本地脚本绘制。
