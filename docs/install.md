# 安装、提醒和回退

默认只给当前项目安装一份。以下的 C 是 `skills/photo-clue/scripts/photo_clue.py` 在你电脑上的实际路径。可以让 Agent 操作。安装前先核对作者、仓库和目录，保留已有文件。普通查证无需 Python。可选的本地实拍排序与并排图使用 Pillow，跨尺寸局部比对再使用已有的 OpenCV SIFT 和 NumPy。无需为查地点安装它们。

## 选一个入口

1. **[GitHub 仓库](https://github.com/paiwoo/photo-clue-skill)**。把项目链接交给 Agent，要求只安装其中的 `skills/photo-clue`。用 CLI 的人可在目标项目执行下方第一条。后两条分别用于主动检查和确认后的更新。核验命令依据 [Vercel Skills 文档](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)，1.12.1 需要 Node.js 22.20.0 或更新版本。npx 可能获取工具并访问外部服务，手动复制不需 Node。

~~~sh
npx skills add paiwoo/photo-clue-skill --skill photo-clue -a codex
npx skills check -p photo-clue
npx skills update -p photo-clue
~~~

2. **[独立发行包](https://github.com/paiwoo/photo-clue-skill/releases/latest)**。选择名为 `photo-clue-版本.zip` 的正式发布附件，核对 SHA256SUMS 和来源，解压完整的 `photo-clue` 目录。一般放在 `项目/.agents/skills/`，仅在希望该用户的各项目共享时才选 `$HOME/.agents/skills/`。一处即可。包里的 FILES.json 用于发现改动，自己写的计划和导出文件另放。
3. **已有源码**。完整源码解压后，可让 Agent 直接读 `skills/photo-clue/SKILL.md` 或复制该目录。手工复制的源码和 GitHub 的自动源码压缩包没有发行附件的文件清单，按实际来源更新。不要将整个仓库都塞进技能目录。

[Codex 技能说明](https://developers.openai.com/codex/skills/)。在 Codex 中选择 `$photo-clue`，应看到「Photo Clue · 图片线索」。未出现时检查目录层级和宿主重新加载。旧的 `photo-clue-video` 不会被自动删除。旧工程请保留 plan.json 和它引用的素材。用新目录导出，旧脚本参数见[兼容入口](recipes.md)。

### 我装的版本能做什么

让 Agent 读实际加载目录里的 VERSION，或运行下方 version 命令。GitHub 的正式附件可能早于 main 分支。想试当前源码时，可以在新项目里让 Agent 单独读取 main 分支的技能，保留日常安装。

| 引入功能的版本 | 可以直接问 Agent |
| --- | --- |
| 0.6.0 | 刚才查到哪了？继续查，先不给提示。 |
| 0.7.0 | 把原图和实拍并排给我看，哪张可能是转载？ |
| 0.7.1 | 这批参考图有点多，挑值得先看的。 |
| 0.8.0 | 在同一张实拍里指给我看，这两处怎么对上的？ |
| 0.8.1 | 找原片和找其他角度分开列，给我一张精选对照图。 |
| 0.8.2 | 这些点对上的是建筑，还是角落里的媒体标志？ |
| 0.8.3 | 把刚才的查证做成视频。字幕简短，保留每个镜头的依据。 |
| 0.8.4 | 我换了几个镜头的顺序，帮我检查有没有提前说出答案。 |

0.6.0 到 0.8.3 是开发过程中的版本号，上述功能均已包含在 [v0.8.4](https://github.com/paiwoo/photo-clue-skill/releases/tag/v0.8.4) 正式版中。普通提问「这里是哪儿？」即可开始。批量对照用本地工作副本，局部匹配和角落提示需要已有的 OpenCV SIFT。自动更新提醒只看正式发行版。

## 在本地检查

~~~sh
python C version
python C doctor analysis
python C doctor image
python C doctor video
~~~

只要文字结果就用能看图的 Agent，连上面这些命令也可以省略。需要渲染时请从可信来源按系统安装 [Python](https://www.python.org/downloads/)、[Pillow](https://pillow.readthedocs.io/en/stable/installation/basic-installation.html) 和 [FFmpeg](https://ffmpeg.org/download.html)。建议单独的 Python 环境。工具不会自行安装包。指定字体的方法是 `--font 字体文件路径`。Windows 可使用支持所需文字的系统字体，Linux 可使用 Noto Sans CJK，macOS 可尝试 PingFang。字体不随包提供。

## 更新提醒

由 Agent 在使用结束时运行 `python C check-update --quiet`，没有常驻进程。前提为允许联网和执行且有本地 Python。网络请求只查固定 [GitHub Releases API](https://docs.github.com/en/rest/releases/releases#get-the-latest-release) 的公开信息，GitHub 可见常规网络信息。不会附带用户照片、提问、路径、位置或本地作品。静默检查按安装路径分别计时，每 24 小时最多尝试一次，正常情况下同一新版本只提示一次。超时、离线、没有新版本时不打断使用。用户要求离线时不进行网络操作。

| 需求 | 选用的命令参数，接在 python C 后 |
| --- | --- |
| 主动联网确认版本 | `check-update` |
| 对比另行取得的本地包 | `check-update --from-zip 包路径.zip` |
| 明天再提醒 | `reminders later`，推迟 24 小时 |
| 跳过一个版本 | `reminders skip 0.8.4`，示例版本请换成实际版本 |
| 停用、查看或重置提醒 | `reminders off`、`reminders status`、`reminders on` |

关闭提醒不妨碍手动检查。完全禁止此工具联网可设置 `PHOTO_CLUE_OFFLINE=1`。缓存默认在 `~/.cache/photo-clue/`，可用 `PHOTO_CLUE_STATE_DIR` 指向技能目录之外。仅保存检查时间、版本偏好和开关。渲染操作不会自动查询更新。

## 收到提示以后

- CLI 管理的安装先查锁文件和本地改动。`-p` 只操作项目范围。全局安装对应 `-g`。固定版本不擅自跳到默认分支。CLI 跟踪源码的更改可能和最新正式版不同。检查命令失败不代表一定有新版。
- 确认更新独立发行包后，在技能目录外运行 `python C update --to 0.8.4 --confirm`，示例版本换成已批准的目标。线上路径要求对应 GitHub 发行附件有 SHA-256 摘要。离线追加 `--from-zip 可信路径.zip`，先核对来自可信渠道的摘要。文件清单能发现缺失或改动，不能证明提供者身份。
- 验证新目录和旧版备份后再切换。程序拒绝替换本地已修改的发行包。切换失败尝试恢复。需要退回时用 `python C rollback 备份文件.zip --confirm`。历史压缩包在安装目录的同级 `.photo-clue-history`。备份只含程序。升级后重启或重载技能再试。
- 更新时有文件被占用，先退出占用它的进程再重试。若上次中断，检查旧版与备份都在，再从核实过的完整发行包恢复。不要手动拼接不同版本。

查不到远端版本时可以继续用本地版，恢复网络后再与[最新正式版本](https://github.com/paiwoo/photo-clue-skill/releases/latest)核对。
