# 工作台使用指南

[安装与升级](agent-guide.md#环境与安装) · [抖音](#抖音) · [发布与回执](#发布与回执) · [记忆与经验](#记忆与经验)

## 账号与设置

**3. 在 DSH 里打开工作台。** 重启 DSH 后，点击左侧「大肥鱼工作台」。页面服务由插件启动并沿用当前 DSH 数据目录。在「设置 → 账号」用绑定的 B 站账号扫码。首次打开需要系统能运行 Python，或先到 DSH 设置中的「大肥鱼工作台」安装运行环境。

**账号、自动任务、互动、表达、高级、运行诊断** 分开展示。保存只提交当前页或当前设置块的改动，不夹带其他页草稿。切换标签保留输入，并显示「未保存」。弹幕、邀请名单、推理前缀保留各自的保存按钮。运行诊断只读。

草稿保留在当前页面内，刷新或关闭页面前需要保存。离开有草稿的页面会触发浏览器提醒。点击「重新读取设置」会先确认是否丢弃未保存的修改。保存失败时保留草稿，发生冲突后先重新读取确认。

![设置页：按用途分成六个标签](https://raw.githubusercontent.com/XiaoZheBrother/dsh-bilibili-dafeiyu/main/docs/screenshots/settings-tabs.jpg)

## B 站互动

在 `DSH_HOME/bili-duty/feiyu-policy.json` 核对 `accountUid`。新角色的公开互动默认关闭。允许公开操作后再将 `enabled` 设为 `true`，从「设置 → 互动」开启对应功能。浏览的关键词和时间在「设置 → 自动任务」中配置。

- 普通评论和回复共用 `dailyAttempts` 指定的每日尝试总额，默认 20 次。在别人视频下主动留言另受每天 20 条和 5 分钟间隔限制。自己的短评和楼中楼追问不用等五分钟。已预约但未能确认结果的发送会保留，先核对回执。
- 邀请名单中的 UID 可以在其他视频中 @ 角色，角色取得资料后可回复对应楼层。自动弹幕独立计数，默认关闭，同一视频累计最多一条。
- 角色收到待复核草稿后可以重新拟稿或跳过。在「互动」中筛选平台和类型，查看原评论、回复和已记录的前文。

![互动记录实拍：按类型筛选，查看大肥鱼发出的原话和跳转入口](https://raw.githubusercontent.com/XiaoZheBrother/dsh-bilibili-dafeiyu/main/docs/screenshots/interactions.jpg)

在 **设置 → 自动任务 → 峰谷调度** 开启「自动任务仅在谷时启动」，配置峰时时段、适用星期和全天谷时例外日期。默认关闭，升级不改变原开关。支持多段时间和跨午夜，统一按北京时间计算。节假日需要自行填入例外日期。

开启后限制自动浏览、评论守护及工作台成长素材采集。已开始的轮次正常收尾，谷时恢复原间隔与额度，不补跑峰时跳过的轮次。手动操作、主对话、直播、陪看制作和独立成长插件的模型调度不受此开关限制。详见[峰谷调度说明](peak-schedule.md)。

## 抖音

在「设置 → 账号」登录抖音，扫码后点「我已扫码」。需要先按[抖音开放平台的指南](https://lf-aihub.douyinpic.com/obj/developer/douyin-open-cli/douyin-open-cli-installation-guide.md)安装官方 CLI。工作台使用当前 DSH_HOME 下独立的抖音配置目录。

点击「同步我的作品」或「同步收藏」可读取最近 10 条，将作品编号、标题、来源链接和账号归属记进现有角色经历库。两边都能按关键词查到同一份记忆。收藏记录标注为收藏。输入作品编号可按需阅读作品文本。此入口由用户手动操作。普通账号可执行的操作以本机官方 CLI 版本为准。

B 站运行设置和扫码登录需从已登录的 DSH 内打开工作台。旧宿主缺少 `connection.requestRejection` 时接口拒绝访问。独立窗口不接收 DSH 登录凭据。

抖音网页投稿与评论巡检使用 3087 独立工作台，已有常驻实例时直接打开 [本机工作台](http://127.0.0.1:3087)。首次运行时在已设置 `DSH_HOME` 和 `$plugin` 的终端使用以下命令。请用同一个 Python 环境安装依赖并运行工作台。

```powershell
python -m pip install playwright Pillow
python "$plugin/workbench/server.py" --home "$env:DSH_HOME" --port 3087
```

用同一个创作者账号登录官方 CLI 和投稿专用 Microsoft Edge。自动回复还需可用的 Codex Terra 登录、配置好的人设路径和本机 DSH 宿主。用「设置 → 互动」单独开启抖音巡检。每轮检查最近十部作品，结束后等待五分钟。只有能核对到原楼层的回执才记为回复。

CLI 提示票据过期时，查询作品会先尝试官方续期，并再次核对账号。明确要求重新授权时再扫码。遇到账号不同、权限不足或创作者中心要求验证，先核对登录状态。改名后若巡检提示昵称不符，先核对创作者 UID，再到「设置 → 互动」同步新昵称。

## 发布与回执

在 **创作 → 草稿与投稿 → 准备投稿** 选择平台。B 站支持预览分区、立即或定时投稿，由你确认后提交。抖音填写视频、两张封面、标题和简介，工作台在创作者中心核对封面提示和 AI 声明，最后由你点击发布。可以先勾选「只演练」检查表单。发布后用作品号核对回执。

![创作抽屉实拍：大肥鱼的口播原稿、版本记录和成片投稿入口](https://raw.githubusercontent.com/XiaoZheBrother/dsh-bilibili-dafeiyu/main/docs/screenshots/creation-drawer.jpg)

B 站标签中有完整的「单机游戏」时，自动分区优先推荐「游戏 / 单机游戏」。也可加载平台分区手动选。更换分区后重新预览，提交前核对分区和子分区。抖音会等编辑器就绪再分别核对横竖预览，未通过会停在发布前。

B 站投稿和弹幕使用 [bili-cli](https://github.com/kukemc/bili-cli)。准备好 Python 3.11+ 和 Git，在已设置 `DSH_HOME` 的终端执行以下命令。

```powershell
$media = Join-Path $env:DSH_HOME 'feiyu-runtime/media-venv'
python -m venv "$media"
& "$media/Scripts/python.exe" -m pip install 'bili-agent @ git+https://github.com/kukemc/bili-cli.git@39fecb3fdc67f17d545c669bcb088d4de048d956'
```

抖音双封面分别使用 3:4 竖图和 4:3 横图。工作台检查预览、正文分段和 AI 声明，保留平台的边框提醒供你决定是否换图。完成发布后用官方 CLI 核对作品号。

工作台「创作 → 作品与排期」按作品号区分平台回执、是否有公开记录、创作记忆回读、最近一次评论检查及顶层与楼中楼回复回执。日期来自本机采集记录。排期不代表已经公开，历史巡检也不能保证此刻所有新评论均已收到。回执数量只统计能核对成功的本地记录，不代表当前平台可见数。

在常驻工作台确认「只补记这期」后，只核对已确认的作品并请本地 Terra 写一条带来源的创作记忆。B 站需有本账号的作品清单，抖音需有可核验的当前投稿回执和相符的授权账号。只有读到该作品的原始来源、匹配的阅读凭据与完成记录才显示已回读。网络中断后可以重试，不会再投稿、触发巡检或回复。只读预览不提供写入按钮。 补记需在同一 profile 安装 [直播工作室 v0.2.0-alpha.6](https://github.com/XiaoZheBrother/dsh-live-studio/releases/tag/v0.2.0-alpha.6) 提供的 Terra 会话模块，无需开播。

![已发布作品按抖音来源筛选](https://raw.githubusercontent.com/XiaoZheBrother/dsh-bilibili-dafeiyu/main/docs/screenshots/channel-works.jpg)

## 记忆与经验

「成长 → 记忆画像」区分她的偏好、搭档的反馈和系统推测。每条可查原文，文件修改时间仅供参考。图片和文字来自现有记录，打开画像不会额外调用模型。详见[记忆检索](memory-retrieval.md)与[持续关注](attention-lifecycle.md)。

本地制作插件的导出文件可以交给同一套通用记忆。先在本机查看 JSONL，确认哪些记录允许进入指定资料目录。命令需使用绝对路径。

```powershell
node bin/import-production-lessons.mjs --file "C:\Studio\lessons.jsonl" --home "C:\Studio\isolated-home"
node bin/import-production-lessons.mjs --file "C:\Studio\lessons.jsonl" --home "C:\Studio\isolated-home" --apply
```

第一条只校验文件的格式和内容摘要。第二条才检查修订链、整批写入并查重。请只使用来自自己制作日志的可信文件，摘要用于发现意外更改，不能验证作者。原始记录保留，默认召回只选择当前采用的经验。用户反馈、角色偏好与制作观察保留各自来源。撤销或修订后重新导入，旧版不再进入默认召回，也不能用旧阅读回执新建引用。既有稿件保持原样。不增加常驻任务，不修改人设。

## 观众经验

默认关闭。需要时在 `DSH_HOME/feiyu-runtime/viewer-games.json` 配置游戏范围。已有配置请保留，按实际名称和作品号调整示例。

```json
{
  "enabled": true,
  "gameScopeOnly": true,
  "aliases": {"红色警戒2": ["红警"]},
  "works": {"bilibili:BV示例作品号": "红色警戒2", "douyin:示例作品号": "红色警戒2"}
}
```

沿用现有巡检收集本账号作品的评论和追问，按指定作品、游戏名及游戏类标题筛选。Terra 判断哪些建议值得留下，保留平台、作品和原楼层。这个步骤不发评论。新建议先待验证，[游戏插件](https://github.com/XiaoZheBrother/dsh-game-agent/releases/tag/v0.1.0-alpha.6) 可结合实战结果复核。

需要补处理本机已有记录时，在工作台插件目录运行 `node lib/viewer-study.mjs --once "<DSH_HOME 绝对路径>"`。历史回查可换用 `--backfill`，每次最多处理 50 轮，可能消耗 Codex 额度。不要另起定时任务。设 `enabled` 为 `false` 可关闭，已有记录保留。

## 直播和游戏示例

以下是聊天和游戏直播的实际录屏。模型和游戏资源需自行准备，同一房间只运行一个接收器。

![聊天直播实际运行录屏截帧](https://raw.githubusercontent.com/XiaoZheBrother/dsh-bilibili-dafeiyu/main/docs/screenshots/live-chat-current.jpg)

![红警游戏实际运行录屏截帧](https://raw.githubusercontent.com/XiaoZheBrother/dsh-bilibili-dafeiyu/main/docs/screenshots/live-game-current.jpg)

## 升级与备份

记忆、草稿、发送回执和学习记录分布在 `DSH_HOME` 下。备份时先停止使用该目录的服务，再复制整个目录。升级时保留这个目录，退出旧实例后再启动新版。同一账号只运行一套浏览和评论任务。结果待核实的发送会保留记录，避免重发。
