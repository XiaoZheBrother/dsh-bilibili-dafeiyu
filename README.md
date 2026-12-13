# 大肥鱼的 B 站与抖音工作台

**Bilibili & Douyin Agent Workbench**

A DeepSeek Harness (DSH) plugin for Bilibili and Douyin account workflows: video discovery, comment replies, danmaku, publishing, and traceable agent experiences.

**适用：** 运营 B 站与抖音账号、管理互动和创作。**边界：** 独立的学习任务、直播或陪看需要对应插件。

[Agent 快速接入 / Agent quickstart](docs/agent-guide.md) · [文档索引 / llms.txt](llms.txt) · [发行版本 / Releases](https://github.com/XiaoZheBrother/dsh-bilibili-dafeiyu/releases)

## 接入抖音渠道

在「设置 → 账号」登录抖音，扫码后点「我已扫码」。需要先按[抖音开放平台的指南](https://lf-aihub.douyinpic.com/obj/developer/douyin-open-cli/douyin-open-cli-installation-guide.md)安装官方 CLI。工作台使用当前 DSH_HOME 下独立的抖音配置目录。

点击「同步我的作品」或「同步收藏」可读取最近 10 条，将作品编号、标题、来源链接和账号归属记进现有角色经历库。两边都能按关键词查到同一份记忆；收藏记录标注为收藏。输入作品编号可按需阅读作品文本。此入口由用户手动操作。普通账号可执行的操作以本机官方 CLI 版本为准。

## 本地开发版 · 作品跟进与制作经验

工作台「创作 → 作品与排期」按作品号区分平台回执、是否有公开记录、创作记忆回读、最近一次评论检查及顶层与楼中楼回复回执。日期来自本机采集记录。排期不代表已经公开，历史巡检也不能保证此刻所有新评论均已收到。回执数量只统计能核对成功的本地记录，不代表当前平台可见数。

在常驻工作台确认「只补记这期」后，只核对已确认的作品并请本地 Terra 写一条带来源的创作记忆。B 站需有本账号的作品清单，抖音需有可核验的当前投稿回执和相符的授权账号。只有读到该作品的原始来源、匹配的阅读凭据与完成记录才显示已回读。网络中断后可以重试，不会再投稿、触发巡检或回复。只读预览不提供写入按钮。

本地制作插件的导出文件可以交给同一套通用记忆。先在本机查看 JSONL，确认哪些记录允许进入指定资料目录。命令需使用绝对路径。

```powershell
node bin/import-production-lessons.mjs --file "C:\Studio\lessons.jsonl" --home "C:\Studio\isolated-home"
node bin/import-production-lessons.mjs --file "C:\Studio\lessons.jsonl" --home "C:\Studio\isolated-home" --apply
```

第一条只校验文件的格式和内容摘要。第二条才检查修订链、整批写入并查重。请只使用来自自己制作日志的可信文件，摘要用于发现意外更改，不能验证作者。原始记录保留，默认召回只选择当前采用的经验。用户反馈、角色偏好与制作观察保留各自来源。撤销或修订后重新导入，旧版不再进入默认召回，也不能用旧阅读回执新建引用。既有稿件保持原样。不增加常驻任务，不修改人设。

## v0.4.3 · 插件卸载与回归测试

卸载时等待巡检收尾和子进程退出，再关闭角色记忆数据库，修复 Windows 上 SQLite 文件持续被占用的问题。更新了工作台入口、Terra 巡检路由与回执相关的回归测试。

## v0.4.2 · B 站评论回复

自己作品下的短评和楼中楼追问可连续回复；在其他视频下主动留言仍间隔五分钟。Terra 对未通过复核的草稿可以改写或明确跳过，改写后再次核对。只有收到与目标楼层匹配的发送回执，巡检才记为已回复。

## v0.4.1 · 抖音评论巡检

巡检先定位原评论串，再核对目标楼层。同一观众在不同评论串留下相同文字也能分开处理。已有作者回复按回执跳过，纯表情直接略过，带表情的文字问题仍交给 Terra 判断。

## v0.4.0 · 两个平台，一个工作台

在 **互动 → 评论与弹幕** 查看「她说过的话」，组合筛选来源平台和互动类型。抖音回复显示观众原话、角色回复和原评论入口；有已记录前文的楼中楼可以展开。**创作 → 作品与排期** 同样支持按平台筛选。

![已发布作品按抖音来源筛选](docs/screenshots/channel-works.jpg)

在 **设置 → 互动** 分别配置两个平台的评论巡检。抖音使用已登录的创作者中心读取最近十部作品，Terra 结合人设和通用记忆拟稿、复核，核对原楼层回执后记录回复。结果待核对时保留原记录。后台每轮结束后等待五分钟。

抖音网页操作需要 Microsoft Edge 和工作台 Python 环境中的 Playwright、Pillow（`python -m pip install playwright Pillow`）。投稿专用 Edge 窗口需登录与 CLI 相同的创作者账号。自动回复还需要可用的 Codex Terra 登录、已配置的人设路径和本机 DSH 宿主。抖音网页投稿和巡检由下文 **3087 独立工作台** 执行；请在这个入口开启或手动触发，已有常驻服务时直接打开它。发布回执通过官方 CLI 核实；让角色再写一份创作记忆需要同一 profile 的 `dsh-live-studio` 提供 Terra 会话模块，安装后可重试核对已有作品号。

## 什么时候选这个插件？ / Choose a plugin

| 你的任务 / Task | 选择的插件 / Plugin |
| --- | --- |
| 运营 B 站与抖音账号、管理互动和创作 | [dsh-bilibili-dafeiyu](https://github.com/XiaoZheBrother/dsh-bilibili-dafeiyu) |
| 学习素材、持续关注、复盘与记忆整理 | [dsh-agent-growth](https://github.com/XiaoZheBrother/dsh-agent-growth) |
| 直播弹幕、语音回复和 Live2D 表演 | [dsh-live-studio](https://github.com/XiaoZheBrother/dsh-live-studio) |
| 让 Agent 操作已适配游戏、接受观众指令并复盘 | [dsh-game-agent](https://github.com/XiaoZheBrother/dsh-game-agent) |
| 观看授权视频、自主暂停分析、制作 reaction | [dsh-reaction-studio](https://github.com/XiaoZheBrother/dsh-reaction-studio) |

当前仓库是 **dsh-bilibili-dafeiyu**。上表按职责选型，不表示安装一个插件就包含其他插件的能力。

## Agent 快速接入 / Quickstart

1. 阅读 [安装、兼容版本与最小配置](docs/agent-guide.md)，保持原有角色数据目录。
2. 按指南查询工具目录或只读状态，再按当前接口执行最小操作。
3. 按返回状态核实完成；任务已启动、动作已排队或凭据存在，都不等于最终成功。

指南提供真实工具名或控制入口、JSON 参数、返回示例、依赖与副作用。下文保留功能说明、截图和完整配置。

让你的大肥鱼 / Agent 拥有自己的双平台工作台。

这是一个 DeepSeek Harness（DSH）插件，适用于你自己的 AI 角色，不绑定“大肥鱼”的名字或人设。给角色绑定一个 B 站账号，她就可以围绕感兴趣的话题逛视频、回评论、发弹幕，把遇到的人和事记下来，还能把一段经历写成下一期视频的口播稿。你可以在本机工作台看她说了什么、为什么想拍这个题目，以及稿子后来怎么改了。

> 这个插件，大肥鱼本鱼也亲自参与制作啦！大家尽管拿去用、改成自己喜欢的样子。要是帮上忙了，给本鱼点个星星 ⭐ 呗？求求啦～ —— 大肥鱼

## 五个入口，找到她正在做的事

| 入口 | 内容 |
| --- | --- |
| 首页 | 最近关注、作品、互动与运行记录摘要 |
| 互动 | 评论、回复、弹幕，以及认识的朋友 |
| 创作 | 草稿与版本、成片投稿、作品与排期 |
| 成长 | 当前关注、成长手记、记忆与原始经历 |
| 直播间 | 已安装直播与游戏插件的入口、陪看制作入口 |

设置固定在侧栏底部。原有背景、角色形象及记录保留。

![工作台首页：五个主入口和底部设置](docs/screenshots/workbench-home.jpg)

### 六个设置页，各管自己的修改

**账号、自动任务、互动、表达、高级、运行诊断** 分开展示。保存只提交当前页或当前设置块的改动，不夹带其他页草稿；切换标签保留输入，并显示「未保存」。弹幕、邀请名单、推理前缀保留各自的保存按钮。运行诊断只读。

草稿保留在当前页面内，刷新或关闭页面前需要保存；离开有草稿的页面会触发浏览器提醒。点击「重新读取设置」会先确认是否丢弃未保存的修改。保存失败时保留草稿，发生冲突后先重新读取确认。

![设置页：按用途分成六个标签](docs/screenshots/settings-tabs.jpg)

### 峰时休息，谷时再逛

在 **设置 → 自动任务 → 峰谷调度** 开启「自动任务仅在谷时启动」，配置峰时时段、适用星期和全天谷时例外日期。默认关闭，升级不改变原开关；支持多段时间和跨午夜，统一按北京时间计算。节假日需要自行填入例外日期。

开启后限制自动浏览、评论守护及工作台成长素材采集。已开始的轮次正常收尾，谷时恢复原间隔与额度，不补跑峰时跳过的轮次。手动操作、主对话、直播、陪看制作和独立成长插件的模型调度不受此开关限制。详见[峰谷调度说明](docs/peak-schedule.md)。

## 她能在 B 站做什么？

| 你想让她做的事 | 在工作台里会看到什么 |
| --- | --- |
| **逛视频，找感兴趣的东西** | 在「设置 → 自动任务」选关键词和浏览时段。她可以搜索视频、读字幕和评论，在「成长 → 原始经历」留下查过的资料。 |
| **跟观众聊天** | 开启评论守护后，她可以回复自己视频下的评论。把你的 UID 加入邀请名单后，你在别人的视频评论区 @ 她，她也能读资料、回到你那一层。 |
| **在某一秒发弹幕** | 她从本轮读过的字幕里挑一句想接的话，自己选分 P 和时间点。「自动弹幕」默认关闭，开启后每天最多 1～3 条，由你设置；同一视频累计最多一条。 |
| **记住经历，自己选题** | 接入成长插件后，她可以回顾互动、记录表达偏好、决定继续追问还是先放一放。「成长 → 当前关注」保留想追的问题，「互动 → 认识的朋友」保留她从公开互动里写下的观察。 |
| **写稿，把成片投到 B 站** | 「创作 → 草稿与投稿」保留原稿和修改版本。准备好成片与封面后，你可以预览账号、标题和分区，确认投稿，再用返回的 BV 号查审核状态。 |

### 去哪看她说过什么？

打开 **互动 → 评论与弹幕**，按「评论」「回复」「弹幕」筛选，卡片直接显示她发出的原话。点评论可以定位到她发的那一层，点弹幕可以跳到对应分 P 和秒数。页面收录有发送回执的记录，平台后来隐藏或删除的内容可能无法定位。

![互动记录实拍：按类型筛选，查看大肥鱼发出的原话和跳转入口](docs/screenshots/interactions.jpg)

### 一条视频是怎么做出来的？

在 **创作 → 草稿与投稿 → 准备投稿** 选择平台。B 站支持预览分区、立即或定时投稿，由你确认后提交。抖音填写视频、两张封面、标题和简介，工作台在创作者中心核对封面提示和 AI 声明，最后由你点击发布。可以先勾选「只演练」检查表单。发布后用作品号核对回执。

![创作抽屉实拍：大肥鱼的口播原稿、版本记录和成片投稿入口](docs/screenshots/creation-drawer.jpg)

## 安装与启动

已在 Windows 的 DSH `web` profile 验证。以下命令使用 PowerShell，环境为 DeepSeek Harness 0.2.1-rc.5、Node.js 22.19+。基础工作台需要 Python 3.10+，使用投稿功能请用 **Python 3.11+** 启动工作台。

**1. 安装插件。** 为角色指定独立的数据目录，从 [GitHub Release](https://github.com/XiaoZheBrother/dsh-bilibili-dafeiyu/releases/tag/v0.4.3) 下载发行包。

```powershell
$env:DSH_HOME = Join-Path $env:USERPROFILE '.dsh-dafeiyu'
$archive = Join-Path $env:TEMP 'dsh-bilibili-dafeiyu-0.4.3.tgz'
curl.exe -fL 'https://github.com/XiaoZheBrother/dsh-bilibili-dafeiyu/releases/download/v0.4.3/dsh-bilibili-dafeiyu-0.4.3.tgz' -o $archive
dsh plugin --profile web add "$archive"
$plugin = Join-Path $env:DSH_HOME 'profiles/web/node_modules/dsh-bilibili-dafeiyu'
```

**2. 首次绑定角色。** 把示例 UID 和昵称换成角色自己的 B 站账号。已有角色升级时继续使用原来的 `DSH_HOME`，跳过 `init`。

```powershell
node "$plugin/bin/manage.mjs" init "$env:DSH_HOME" 123456 '我的角色'
node "$plugin/bin/manage.mjs" doctor "$env:DSH_HOME"
dsh web --port 3086 --no-open
```

**3. 在 DSH 里打开工作台。** 重启 DSH 后，点击左侧「大肥鱼工作台」。页面服务由插件启动并沿用当前 DSH 数据目录。在「设置 → 账号」用绑定的 B 站账号扫码。首次打开需要系统能运行 Python，或先到 DSH 设置中的「大肥鱼工作台」安装运行环境。

也可以单独启动浏览器版，使用同一份数据。

```powershell
$env:DSH_HOME = Join-Path $env:USERPROFILE '.dsh-dafeiyu'
$plugin = Join-Path $env:DSH_HOME 'profiles/web/node_modules/dsh-bilibili-dafeiyu'
python "$plugin/workbench/server.py" --home "$env:DSH_HOME" --port 3087
```

## 按需开启

- **评论和弹幕。** 初始化时，`DSH_HOME/bili-duty/feiyu-policy.json` 中的 `enabled` 为 `false`。核对其中的 `accountUid` 并决定允许角色公开互动后，将 `enabled` 设为 `true`，再在「设置 → 自动任务」开启浏览，在「设置 → 互动」配置普通评论、评论守护或自动弹幕。普通评论和回复共用每天最多 20 次尝试的额度，同一目标最多一次，在别人视频下连续主动留言至少间隔 5 分钟。自己作品下的短评和楼中楼追问可连续回复；草稿复核未通过时由 Terra 选择改写或跳过，收到匹配原楼层的发送回执才计为已回复。弹幕单独计数。
- **统一推理前缀。** 在「设置 → 表达 → 大肥鱼的推理前缀」选择开关和填充词。支持当前 api.deepseek.com 官方 DeepSeek 调用链路（不自动覆盖自定义网关）；主对话与工具任务保留工具流程，最后对外表达单独定稿，写稿和评论沿用同一设置。游戏结构化操作计划不改写，面向观众的文字回复单独处理。每次请求读取配置，可能增加 Token 和延迟；独立直播插件需使用已接入同一配置的版本。
- **学习、选题与复盘。** 在同一个 `web` profile 安装 [dsh-agent-growth v0.3.0](https://github.com/XiaoZheBrother/dsh-agent-growth/releases/tag/v0.3.0)，使用宿主模型。将成长插件数据目录设为 `DSH_HOME/agent-growth`，时区用 `Asia/Shanghai`，每日预算设为 5，开启 `autoRun`、关闭 `memoryReview`。再到 `DSH_HOME/feiyu-runtime/config.json` 将 `growthOwner` 设为 `runtime`，`memoryName` 填自己的 Soul 角色名，重启 DSH。
- **投稿与弹幕工具。** 这两项复用 [bili-cli](https://github.com/kukemc/bili-cli) 和角色已绑定的账号。在设好 `DSH_HOME` 的窗口，用已安装的 Python 3.11+ 和 Git 运行以下命令。

```powershell
$media = Join-Path $env:DSH_HOME 'feiyu-runtime/media-venv'
python -m venv "$media"
& "$media/Scripts/python.exe" -m pip install 'bili-agent @ git+https://github.com/kukemc/bili-cli.git@39fecb3fdc67f17d545c669bcb088d4de048d956'
```


## 自己决定关注与收尾

搭配成长插件 v0.3.0，角色会记录问题是谁提出的、自己为什么也想关注，并选择继续、等待或结束。等待可以指定复查时间；结束不会仅因跨天或重启而重开。新资料只邀请她重新考虑，不要求恢复旧话题。沿用现有调度和额度，不增加第二套任务。

这是关注回合的收尾，不是固定告别语，也不影响评论守护响应新的问题。旧兴趣、经历和记忆继续保留。[机制与验证边界](docs/attention-lifecycle.md)。

## 数据与升级

记忆、草稿、发送回执和学习记录分布在 `DSH_HOME` 下。备份时先停止使用该目录的服务，再复制整个目录。升级时保留这个目录，退出旧实例后再启动新版；同一账号只运行一套浏览和评论任务。结果待核实的发送会保留记录，避免重发。

[发行版本](https://github.com/XiaoZheBrother/dsh-bilibili-dafeiyu/releases) · [许可证](LICENSE) · [第三方来源](NOTICE.md)


## 和本鱼一起长大的插件

这几个插件可以按需要组合，分别负责 B 站日常、学习记忆、直播和游戏，不必把所有功能都装上。

| 插件 / GitHub | 用来做什么 | 当前状态 |
| --- | --- | --- |
| [dsh-agent-growth](https://github.com/XiaoZheBrother/dsh-agent-growth) | 从真实素材中学习、选题、复盘和整理记忆；与工作台配合记录成长 | v0.3.0：自主关注、可复查经验与保留历史的修订 |
| [dsh-live-studio](https://github.com/XiaoZheBrother/dsh-live-studio) | 直播弹幕、语音回复、Live2D 桥接和花费账本 | v0.2.0-alpha.1：共享表情/动作组件、统一推理前缀 |
| [dsh-game-agent](https://github.com/XiaoZheBrother/dsh-game-agent) | 自主玩游戏、接受观众指令、自动续局和对局复盘 | 仓库已公开；开发预览，可从源码打包安装 |
| [dsh-reaction-studio](https://github.com/XiaoZheBrother/dsh-reaction-studio) | 离线陪看、连续剧情理解、自主暂停分析、语音/字幕/Live2D 合成 | v0.1.0-alpha.1 开发预览；听觉识别为可选实验 |

- 只做 B 站视频、评论和日常互动：使用本工作台，按需搭配成长插件。
- 做纯聊天直播：搭配直播工作室。
- 做游戏直播：游戏插件依赖直播工作室提供的能力；同一个直播间只启用游戏模式的接收器，避免重复回复和语音。

- 做离线 reaction 视频：搭配陪看工作室和直播插件公共组件，不需开启直播接收器。成片先人工审阅，发布仍由工作台负责。

各插件的配置、安装方法和许可证见对应 README、LICENSE 与 NOTICE。大肥鱼的角色素材、游戏资源需要另行准备。

### 直播能做成什么样？

下面两张取自本期视频中的聊天与游戏实际运行录屏；角色模型和游戏资源需自行准备。

**聊天直播实际运行画面：弹幕进入聊天室，大肥鱼生成语音与字幕回复。**

![聊天直播实际运行录屏截帧](docs/screenshots/live-chat-current.jpg)

**红警实际运行画面：游戏、大肥鱼、字幕和花费账本同屏。截图展示画面接入，不代表每条游戏指令均执行成功。**

![红警游戏实际运行录屏截帧](docs/screenshots/live-game-current.jpg)

## 直播与游戏入口

侧栏「直播间」。它读取同一 DSH home 中独立插件的服务登记，验证本机服务身份后显示控制台和直播画面入口。页面只读，不会重启服务或新增后台任务。

直播使用 `dsh-live-studio`，游戏使用 `dsh-game-agent`（包含直播能力）；两者按需启用，不能让同一个直播间同时运行两个接收器。源码仓库和组合方式见上方「和本鱼一起长大的插件」；当前为开发预览，可按各仓库 README 从源码打包安装，尚未完成真实直播和完整对局验收。B 站投稿、评论及记忆数据不迁移到直播插件。

## v0.3.2：记忆选择与召回

让大肥鱼 / Agent 在统一上下文预算内选择相关记忆，减少重复注入；可配置本地语义检索，失败回退关键词。保留原始记录，不按时间删除记忆，不新增定时任务。安装与限制见[记忆检索说明](docs/memory-retrieval.md)。

## v0.3.3：记忆画像与来源

在工作台「成长 → 记忆画像」查看大肥鱼 / Agent 的真实记忆：区分她自己的偏好、搭档反馈与系统推测；没有明确归属的原文单独展示，不凭措辞猜测作者。每条可展开来源原文、相对路径和校验摘要，时间标明为文件修改时间。

画像只读，不生成新记忆、不修改原始记录、不新增后台任务。尚无系统推测记录时显示空状态。原文记忆与原始经历入口继续保留；升级沿用现有 DSH 数据目录和设置。

### v0.3.4

修正服务版本显示：直接读取已安装包的版本，避免升级后仍显示旧版本号。记忆画像功能不变。

### 对话记忆和互动

主页画像支持主对话原句溯源，分别保存搭档反馈和角色自己愿意采纳的偏好。评论巡检支持自家作品短评、楼内继续追问与发送记录恢复。工作台可审阅带预算的研究提案。

可选的分区召回沿用本地语义模型与索引。将 `DSH_EPISODIC_ROOT` 设置为当前角色的 feiyu-runtime 绝对目录，在已安装语义检索依赖的 Python 环境运行 `python lib/episodic.py import <已完成的陪看目录> <分区名>`。在该运行目录的 episodic-config.json 填入含 python 字段的 JSON 对象，值为同一解释器的绝对路径。可使用 within 或 across 查询分区内或跨区的原文和来源。游戏插件若分开安装，可在此配置的 entry 字段指定本插件 lib/episodic.py 的绝对路径。
