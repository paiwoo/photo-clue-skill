# 维护者手册

## 目录

| 路径 | 用途 |
| --- | --- |
| README.md、README.en.md | 先展示结果，说明用途、最低条件和已知限制 |
| skills/photo-clue/SKILL.md | 唯一技能入口。读图、判断和何时停下 |
| skills/photo-clue/agents/ | 宿主显示名和默认入口 |
| skills/photo-clue/references/ | 候选复核、出图、视频或维护时按需读取的步骤 |
| skills/photo-clue/profiles/ | 可比较、能追溯的模拟屏幕设置 |
| skills/photo-clue/scripts/ | photo_clue.py 分派命令。investigation 复核候选、冲突和同图续查，ranking 和 review_sheet 筛相近图片并制作本地复核图，evidence 核对查证记录和可见的比对，sections 处理等比例截面，plan 管输入与排字，safe 管位置，composition 和 callouts 管画面，export 和 score 管输出，bundle 和 updates 管版本 |
| examples/bridge/ | 教程用的无字练习图、三张实拍、查证和渲染计划。含作者及各照片许可 |
| examples/arch/ | 有许可和来源的照片、实拍视频抽帧、两个可复跑计划、样图、检查图与成片 |
| tools/ | 本地演示和白名单打包，独立包不需要这些开发文件 |
| tests/ | 自动测试和独立对话试题 |
| .github/ | Issue、PR 模板与只做检查的工作流 |

## 一次发布怎么验

1. 改动应能解决一个实际用户问题。对应的失败示例和断言一起放进测试。新增示例要有清晰的输入、期望、版权和隐私范围。既有用户工程放在技能目录外。
2. 核对 VERSION 与 SKILL.md 中的 metadata.version 一致。按语义版本记录变更。若新增运行文件，同步更新 bundle.py 中的必备文件和 tools/release.py 的清单。两份 LICENSE 一致。非原创照片和示例各归原许可。
3. 根据[验证文档](verification.md)在新目录试跑。把示例的清洁输出与带遮罩的预览分开，核对最窄窗口和动画中途。检查上一版计划与新版安装的兼容。实际行为测试尽量使用不了解答案的新对话。
4. 新增脚本或手册时，确认新版能识别旧版备份。验证旧包离线升级、升级后复核示例、回退后内容不变。从干净目录运行 `python tools/release.py --out dist/build`。产出 `photo-clue-版本.zip`、`photo-clue-skill-版本.zip` 和 SHA256SUMS。前者给用户，后者含演示和测试。只生成技能可加 `--standalone-only`。校对压缩包内容和来源，再从解压副本重跑关键场景。重新打包要选新目录。
5. 首次公开或迁移前，核对仓库 owner、实际 URL、更新源、作者、许可、示例和公开范围。当前仓库标识在 scripts/bundle.py 的 REPO。分叉后发布前换成自己的地址并同步 README。若没有独立维护的发行源，应关闭在线检查。
6. 完成人工审阅后再由维护者决定是否创建 tag 和 Release，正式标签按 vX.Y.Z，独立包名不含 v。GitHub 上自动生成的 Source code 压缩包不能当作可替换安装包。工作流不会自行发布、推送、排期或申请权限。
7. 公开后再从未安装的项目实测文档命令、附件完整性与下载更新。单独验证自动检查只发版本请求。新能力的边界要同时写进首页、测试和更新日志。

## 可以复用到下个项目的做法

向用户只交代最短入口、能获得的结果和必要限制。把扩展能力按需加载。示例给真实素材、可执行计划、预期结果和使用依据。安装后的技能独立可用，不依赖仓库上层文件。提供版本、失败回退、贡献入口和清楚的验收范围。
