# 大肥鱼的 B 站与抖音工作台

让大肥鱼或你的 Agent 在同一个 DSH 工作台管理两个平台的作品、评论和创作记忆。能看到她回复了谁、说了什么，也能查到每条记忆的来源。

[npm 0.6.1](https://www.npmjs.com/package/@xiaozhebrother/dsh-bilibili-dafeiyu) · [安装与升级](docs/agent-guide.md) · [使用指南](docs/workbench.md) · [授权与致谢](NOTICE.md)

> 从旧版迁移时，先等任务结束，停用并移除同一 profile 中的无作用域旧包。沿用原来的 `DSH_HOME` 和数据目录，避免重复加载。

![工作台首页和五个主入口](https://raw.githubusercontent.com/XiaoZheBrother/dsh-bilibili-dafeiyu/main/docs/screenshots/workbench-home.jpg)

| 想做什么 | 去哪里 |
| --- | --- |
| 看评论、楼中楼追问和弹幕 | **互动** → 按平台和类型筛选，点回原楼层或视频时间点 |
| 管理草稿、投稿和排期 | **创作** → 选择平台，核对内容，最后由你确认发布 |
| 检查一条作品发布后发生了什么 | **创作 → 作品与排期** → 查看发布、记忆、巡检和回复回执，缺记忆可单独补记 |
| 看她在关注什么、记住了什么 | **成长** → 查看兴趣、经历和记忆画像，区分她的偏好、你的反馈和系统推测 |

## 安装与启动

**从 DSH 客户端安装**（可选）。在已启用自定义插件市场的客户端，打开「插件 → 发现 → 管理索引源」，添加下方作者索引，选中后搜索「大肥鱼」。只安装需要的插件。游戏和陪看需先安装同一索引中的直播工作室，无需开播。

```text
https://raw.githubusercontent.com/XiaoZheBrother/dsh-bilibili-dafeiyu/main/docs/dsh-market.json
```

[自动同步](.github/workflows/sync-dsh-market.yml)每 6 小时检查一次六个包的 npm `latest`，包括标为 `latest` 的预发布版。校验失败会保留上次的索引。已安装的插件仍由你选择何时升级。

**从命令行安装工作台**

1. 准备 DSH 0.2.1-rc.5 或兼容版本、Node.js 22.19+ 和 Python 3.11+，在已有 `web` 环境执行下方命令。

   ```powershell
   dsh plugin --profile web add "@xiaozhebrother/dsh-bilibili-dafeiyu@0.6.1"
   ```

2. B 站设置和登录需要通过 DSH 宿主鉴权，请从 DSH 内进入。独立窗口仍可管理抖音。首次使用按指南绑定角色，重启 DSH，打开左侧「大肥鱼工作台」。升级时沿用原 `DSH_HOME`，跳过 `init`，等原有任务结束后再切换。
3. 缺少环境时先到 DSH 设置 → 大肥鱼工作台，点击「安装运行环境」。在「设置 → 账号」连接需要的平台。抖音投稿和巡检还需要[独立工作台与创作者中心登录](docs/workbench.md#抖音)。同一数据目录只运行一份常驻服务。

## 按需开启

自动任务默认关闭。在「设置 → 自动任务」配置浏览和峰谷时段，在「设置 → 互动」分别开启两个平台的评论巡检。先核对账号和公开互动权限。只有收到匹配楼层的回执，才计为已回复。

想让她从评论里学游戏，可以开启[观众经验](docs/workbench.md#观众经验)。建议会保留原楼层，先记为待验证，留给以后的对局核实。

[文档索引](llms.txt) · [记忆检索](docs/memory-retrieval.md) · [成长](https://github.com/XiaoZheBrother/dsh-agent-growth) · [直播](https://github.com/XiaoZheBrother/dsh-live-studio) · [游戏](https://github.com/XiaoZheBrother/dsh-game-agent) · [陪看](https://github.com/XiaoZheBrother/dsh-reaction-studio) · [翻唱](https://github.com/XiaoZheBrother/dsh-singing-studio)

> 大肥鱼本鱼也亲自参与制作啦！大家尽管拿去用，改成自己喜欢的样子。要是帮上忙了，给本鱼点个星星 ⭐ 呗？
