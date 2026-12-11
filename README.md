# Collect · 创作者内容情报 Skill

![Collect 创作者研究台：从作品清单到选题空位地图，图中为示例数据](assets/collect-overview.svg)

[**↓ 下载 Collect**](https://github.com/evelyn07lg-hub/collect-douyin-skill/archive/refs/heads/main.zip)　·　[安装指南](references/hosts.md)　·　[对标工作台](#对标工作台)　·　[查看选题地图示例](references/topic-map.md)

Collect 是一套面向短视频创作者和内容团队的对标研究工具。从筛作品、整理文稿，到追踪同赛道账号、寻找下一条选题，把研究过程留在一份能回到原作的资料里。

## 复制给 Codex

打开你想使用 Collect 的项目，点击代码框右上角的复制按钮，把整段粘贴到 Codex。安装完成后，再在对话里发博主主页。

```text
请在当前 Codex 项目里安装或更新 Collect Skill，然后打开它。

仓库：https://github.com/evelyn07lg-hub/collect-douyin-skill
下载：https://github.com/evelyn07lg-hub/collect-douyin-skill/archive/refs/heads/main.zip

1. 确认当前项目根目录。没有打开项目的话，请先让我选一个文件夹，不要装到系统目录。
2. 从上面的 main 分支链接下载最新源码，不要复用旧压缩包或缓存。把含 SKILL.md 的完整目录装到 .agents/skills/collect-douyin-skill/，确认 SKILL.md 就在这层目录。若项目已有旧版，先把旧 Skill 文件备份到 .agents/skills/ 之外，再更新。不要覆盖或删除我的作品、文稿、配置或登录数据，也不要替换其他项目的 Skill。
3. 确认当前会话实际读取的是本项目这份 SKILL.md，并检查同目录的 references/overview.md。新版必须有「09 · 选题空位地图」，并且 Skill 根目录内有 scripts/peer-desk.py；缺少任一项就重新核对下载和安装目录。如果只看到 01–08，别继续显示旧菜单；先检查是否读到了另一份 Collect。必要时告诉我在同一项目新开对话，再输入「打开 Collect」。
4. 在 Skill 目录用 Python 3.10 或以上运行 python scripts/collect.py overview，确认返回的也是含 09 的首页。通过后，直接展示新版首页，等我发博主主页。如果不能运行，告诉我具体卡在哪一步，别把下载成功说成已经可用。自检时不要登录抖音、下载模型、采集作品、转录或开启监控。
```

## 从看作品，到定选题

| 你的任务 | 你会拿到 |
| :--- | :--- |
| **拆解一批作品** | 按门槛筛过的作品清单，以及你选中的口播或图文稿。缺素材时只补那一条。 |
| **追踪对标账号** | 分开记录新发作品和后来跨过点赞门槛的旧作品。首页可查看监控是否已配置并核验。 |
| **比较同赛道博主** | 从一个参考主页找到同行，查看推荐理由和样本表现，再收藏或导出名单。 |
| **找内容空位** | 一张带来源的选题地图：哪些题同行反复在讲，哪些问题观众问过、但当前样本里还没看到答案。 |

## 对标工作台

![Collect 对标工作台：发现、比较、沉淀三个阶段](assets/collect-peer-desk.svg)

发一个你想参考的博主主页，Collect 先从公开作品提炼关键词，再在同平台找候选。每个推荐都尽量附上原作，让你判断对方是**题材相近、受众相近，还是只有拍法像**。

| 你想做什么 | 工作台可以怎么帮你 |
| :--- | :--- |
| **找值得参考的账号** | 给出可修改的搜索词和候选名单，说明为什么推荐、不像在哪里。 |
| **比较近期表现** | 查看样本中的点赞、评论、收藏中位数、平均数和总量，标出各自样本数。缺失数据不算零。 |
| **留下一份自己的同行库** | 按项目收藏、跳过或排除已合作账号；可导出 CSV 或文本简报。 |
| **从名单接着研究** | 把收藏的账号交给作品整理或选题空位分析，不必再找一遍链接。 |

装好后可以直接说：**「用 08 同类博主分析这个主页，帮我找 3 个题材相近的账号，先给我看看为什么推荐。」**
也可用[虚构数据](examples/peer-desk-example.json)先体验；[对标工作台指南](references/peer-desk.md)里有完整示例。

> **关于结果范围**：只看到了部分作品，就只报告这部分；如果页面报错、限流或需要验证，会明确显示未核实，不把空清单当成没有达标作品。实时查找依赖助手的浏览器权限和平台可见数据；工作台不包含网页浮窗。

<details>
<summary>支持的助手与使用条件</summary>

- [安装指南](references/hosts.md) 涵盖 Codex、豆包工作及 DeepSeek Harness。普通豆包和 DeepSeek 聊天可配合 [手动分析卡](references/chat-only.md) 使用。
- 抖音提供主页筛选和作品核验流程；小红书及其他平台可用可见页面或授权素材导入。数据不完整时会明确标注。
- 定时监控需另行配置，安装不会自动开启。转录和浏览器能力取决于当前助手权限和环境。请使用自己创作或获授权的素材，遵守平台访问规则。

[运行文档](references/runtime.md) · [跨平台流程](references/multiplatform.md) · [技能入口](SKILL.md)

</details>
