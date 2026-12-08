# Collect · 创作者内容情报 Skill

![Collect 创作者研究台：从作品清单到选题空位地图，图中为示例数据](assets/collect-overview.svg)

[**↓ 下载 Collect**](https://github.com/evelyn07lg-hub/collect-douyin-skill/archive/refs/heads/main.zip)　·　[安装指南](references/hosts.md)　·　[查看选题地图示例](references/topic-map.md)

Collect 是一套面向短视频创作者和内容团队的对标研究工具。从筛作品、整理文稿，到追踪同赛道账号、寻找下一条选题，把研究过程留在一份能回到原作的资料里。

## 复制给 Codex

打开你想使用 Collect 的项目，点击代码框右上角的复制按钮，把整段粘贴到 Codex。安装完成后，再在对话里发博主主页。

```text
请帮我在当前 Codex 项目里安装并打开 Collect Skill。
仓库：https://github.com/evelyn07lg-hub/collect-douyin-skill

1. 确认当前项目根目录。若还没打开项目，只提示我先打开一个文件夹，不要装到系统目录。
2. 下载主分支源码并解压，把含 SKILL.md 的整个目录安装到项目的 .agents/skills/collect-douyin-skill/。确保 SKILL.md 直接在该目录内，不要多套一层，也不要只复制 SKILL.md。若已有安装，先检查，别直接覆盖。
3. 从安装目录读取 SKILL.md 和 references/hosts.md。用本机 Python 3.10 或以上运行 python scripts/collect.py overview，确认能返回 Collect 首页。如果文件装好了，但当前会话还识别不到 Skill，请告诉我在同一项目里新开对话，再输入「打开 Collect」。
4. 直接展示 Collect 首页和常用入口，等我发博主主页。安装自检不需要登录抖音、下载转录模型、采集作品或开启监控。如果步骤失败，告诉我卡在哪一步、下一步怎么做，不要把下载成功说成已经可用。
```

## 从看作品，到定选题

| 你的任务 | 你会拿到 |
| :--- | :--- |
| **拆解一批作品** | 按门槛筛过的作品清单，以及你选中的口播或图文稿。缺素材时只补那一条。 |
| **追踪对标账号** | 分开记录新发作品和后来跨过点赞门槛的旧作品。首页可查看监控是否已配置并核验。 |
| **比较同赛道博主** | 同一平台、同一观察窗口下的账号对比，附支撑判断的作品。 |
| **找内容空位** | 一张带来源的选题地图：哪些题同行反复在讲，哪些问题观众问过、但当前样本里还没看到答案。 |

<details>
<summary>支持的助手与使用条件</summary>

- [安装指南](references/hosts.md) 涵盖 Codex、豆包工作及 DeepSeek Harness。普通豆包和 DeepSeek 聊天可配合 [手动分析卡](references/chat-only.md) 使用。
- 抖音提供主页筛选和作品核验流程；小红书及其他平台可用可见页面或授权素材导入。数据不完整时会明确标注。
- 定时监控需另行配置，安装不会自动开启。转录和浏览器能力取决于当前助手权限和环境。请使用自己创作或获授权的素材，遵守平台访问规则。

[运行文档](references/runtime.md) · [跨平台流程](references/multiplatform.md) · [技能入口](SKILL.md)

</details>
