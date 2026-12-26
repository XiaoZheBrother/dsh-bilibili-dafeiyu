<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/workbench-night.png">
  <img width="100%" src="docs/screenshots/workbench-day.png" alt="大肥鱼举起一张留言卡。你上次说的那条，本鱼还记得！">
</picture>

# 大肥鱼的 B 站与抖音工作台

让大肥鱼或你的 Agent 在一个地方管理 B 站和抖音的作品、回复评论、跟进楼中楼追问。想知道她为什么记住一条建议？从记忆里就能翻回观众当时的原话。

**[安装与启动](#安装与启动)**　·　[工作台实拍](#工作台实拍)　·　[使用指南](docs/workbench.md)　·　[Agent 接入](docs/agent-guide.md)　·　[文档索引](llms.txt)　·　[npm 0.6.1](https://www.npmjs.com/package/@xiaozhebrother/dsh-bilibili-dafeiyu)

## 安装与启动

这是一个 DeepSeek Harness（DSH）插件。准备 DSH 0.2.1-rc.5 或兼容版本、Node.js 22.19+ 和 Python 3.11+。已有 `web` 环境时，执行下面的命令。

```powershell
dsh plugin --profile web add "@xiaozhebrother/dsh-bilibili-dafeiyu@0.6.1"
```

<details>
<summary>也可以在 DSH 客户端安装</summary>

启用自定义插件市场后，打开「插件 → 发现 → 管理索引源」，添加下面的地址，选中该索引并搜索「大肥鱼」。只装工作台即可。

```text
https://raw.githubusercontent.com/XiaoZheBrother/dsh-bilibili-dafeiyu/main/docs/dsh-market.json
```

[索引同步](.github/workflows/sync-dsh-market.yml)每 6 小时检查六个包的 npm `latest`，可能包括预发布版。校验失败会保留上次的索引，已安装的插件由你决定何时升级。

</details>

1. **绑定角色。** 首次安装按[接入指南](docs/agent-guide.md#环境与安装)绑定角色并运行 `doctor`。缺少运行环境时，在 DSH 设置的「大肥鱼工作台」里点「安装运行环境」。
2. **连接账号。** 重启 DSH，从左侧打开「大肥鱼工作台 → 设置 → 账号」。B 站登录和设置需要 DSH 宿主鉴权。抖音投稿与巡检还需[登录独立工作台和创作者中心](docs/workbench.md#抖音)。

> **从旧版升级？** 先等任务结束并停掉旧实例。若同一 profile 装过无作用域旧包，先停用并移除它。沿用原 `DSH_HOME` 和数据目录，跳过 `init`。同一数据目录只运行一份常驻服务。

## 工作台实拍

![大肥鱼工作台首页，展示五个主入口和最近动态](docs/screenshots/workbench-home.jpg)

| 你想知道 | 去哪里看 |
| --- | --- |
| 上次那位观众又追问了什么？ | **互动** · 按平台筛选评论、楼中楼和弹幕，点回原楼层或视频时间点。 |
| 这条视频准备发到哪儿？ | **创作** · 选平台、核对草稿和排期，最后由你确认发布。 |
| 发完以后，她记下来了吗？ | **创作 → 作品与排期** · 查看发布、记忆、巡检和回复回执，缺少记忆时可单独补记。 |
| 这是谁的想法？ | **成长 → 记忆画像** · 分开查看她的偏好、你的反馈和系统推测，逐条追溯来源。 |

## 按需开启

**自动任务默认关闭。** 先核对账号和公开互动权限，再到「设置 → 互动」分别开启 B 站和抖音评论巡检。只有收到匹配原楼层的回执，工作台才把这条评论记为已回复。浏览任务和峰谷时段在「设置 → 自动任务」里配置。

比如观众教她玩红警，说「试试打旁边的油桶」。开启[观众经验](docs/workbench.md#观众经验)后，这类建议可以带着原楼层进入经验本，先标为待验证，留到下次实战再检验。

## 给 Agent 的入口

[Agent 接入指南](docs/agent-guide.md) 提供安装、升级、参数和调用示例。[llms.txt](llms.txt) 列出文档入口。

- `doctor` 检查工作台配置，不发送评论。
- `feiyu_experience_recall` [检索记忆](docs/memory-retrieval.md)，会同步资料并记录读取回执。
- `feiyu_character_note` 保存有来源的记录，写入时需要对应的读取回执。

---

**大肥鱼实验室**　[成长](https://github.com/XiaoZheBrother/dsh-agent-growth) · [直播](https://github.com/XiaoZheBrother/dsh-live-studio) · [游戏](https://github.com/XiaoZheBrother/dsh-game-agent) · [陪看](https://github.com/XiaoZheBrother/dsh-reaction-studio) · [翻唱](https://github.com/XiaoZheBrother/dsh-singing-studio) · [授权与致谢](NOTICE.md)

游戏和陪看需要先安装直播工作室，无需开播。

> 大肥鱼本鱼也亲自参与制作啦！大家尽管拿去用，改成自己喜欢的样子。要是帮上忙了，给本鱼点个星星 ⭐ 呗？
