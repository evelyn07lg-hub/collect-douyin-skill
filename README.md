# Collect · 创作者内容情报 Skill

**把散落的对标作品，整理成下一条内容的选题依据。**

Collect 面向做短视频选题、账号研究和内容运营的人。给它博主主页、日期范围和点赞门槛，它先列出值得看的作品；你挑中哪几条，再整理成带原作链接的文稿。长期追踪同一批账号，还能看清哪些是新发作品、哪些是后来涨过门槛的，以及哪些问题值得自己拍一条。

[下载 Skill](https://github.com/evelyn07lg-hub/collect-douyin-skill/archive/refs/heads/main.zip) · [安装与兼容性](references/hosts.md) · [技能入口](SKILL.md)

## 2.2.0 更新｜先看清单，再决定做什么

| 更新 | 用起来有什么不同 |
| --- | --- |
| **作品清单先行** | 先按日期和点赞筛作品，预览标题、链接和核验状态，再选一条、几条或全部整理。只想看清单，不用等转录。 |
| **按条补素材、续跑** | 遇到链接打不开或缺少原片，只处理卡住的那条。已经整理好的成果保留，不必从头扫账号。 |
| **监控状态可核验** | 首页区分手动监控、已配置待核验和自动监控已核验。核验到计划任务才显示下次运行时间；抓取受阻不当成「没有更新」。 |
| **九个入口重新分组** | 常用操作放在前面，校对、样式等入口仍保留。知道自己要做什么，可以直接说，不必逐级点菜单。 |
| **选题空位地图** | 把同平台对标内容里反复在讲的题、仅有标题线索的题，以及有真实提问但在样本里还没看到答案的选题候选分开，附上来源。覆盖不够时，明确标为待验证。 |

## 一句话开始

把下面这段发给已经加载 Collect 的助手，换成你想研究的博主链接：

> 帮我筛这个抖音博主最近 30 天、点赞过 1 万的作品：[博主主页链接]。先给我作品清单，不转录。每条带标题、发布日期、点赞和原作链接；不确定的数据单独标出来。等我选完，再把选中的作品整理成 Word。

第一次使用？先下载并解压，按 [安装指南](references/hosts.md) 加载含 `SKILL.md` 的目录。指南涵盖 Codex、豆包工作和 DeepSeek Harness。普通豆包或 DeepSeek 聊天可使用 [手动分析卡](references/chat-only.md)，基于你上传的资料分析。

## 三个典型用法

| 你想做什么 | Collect 给你什么 |
| --- | --- |
| **拆一个对标账号** | 先拿作品清单，再把选中的口播和图文整理成带原作链接的 Word。口播转录、发布文案与待补素材会分别标注。 |
| **长期追踪一批账号** | 对比历次观察，区分新发布、首次核验达标和旧作品跨过门槛。第一次采集先记基线，不把历史作品当成新发提醒。 |
| **找下一条值得拍的题** | 用一致的观察窗口比较同平台候选账号，结合内容定位和 [选题空位地图](references/topic-map.md) 找切口，并保留判断依据。 |

## 平台与数据边界

- **抖音**提供主页采集、作品核验和口播整理流程。小红书及其他 HTTPS 平台可通过可见页面或用户提供的资料导入证据；能看到多少，会在结果里标明。
- **点赞缩写不当作精确值，候选池排名不等于全平台排名。** 登录失效、验证拦截或只看到了部分作品，都不会被写成「没有更新」。
- **安装不等于开启自动监控。** 浏览器、文件和命令权限取决于助手能做什么。转录需另备媒体依赖与模型；定时运行需另外配置。跨宿主迁移不会自动带走旧工作区或计划任务。
- 请使用自己创作或已获授权的素材，遵守平台访问规则。登录会话、原视频、文稿和个人配置留在自己的工作区，不要上传到公开仓库。

<details>
<summary>命令行入口与技术文档</summary>

Python 3.10+。抖音完整流程见 [运行参考](references/runtime.md)：

```bash
python scripts/collect.py overview
python scripts/collect.py capabilities
python scripts/collect.py bootstrap --dry-run
python scripts/collect.py --workspace ./my-project setup --profile 'https://www.douyin.com/user/...' --min-likes 500 --strict
python scripts/collect.py --workspace ./my-project discover
python scripts/collect.py --workspace ./my-project work-list
python scripts/collect.py --workspace ./my-project select --work-id WORK_ID
python scripts/collect.py --workspace ./my-project process --selected
python scripts/collect.py --workspace ./my-project export-word --selected
python scripts/monitor-status.py --workspace ./my-project
```

跨平台证据、监控和研究：

```bash
python scripts/creator.py --workspace ./my-project ingest --input observation.json
python scripts/creator.py --workspace ./my-project monitor --profile 'https://www.xiaohongshu.com/user/profile/...' --min-likes 500 --strict
python scripts/creator.py --workspace ./my-project analyze --profile 'https://www.xiaohongshu.com/user/profile/...'
python scripts/creator.py --workspace ./my-project rank-peers --platform xiaohongshu --input candidates.json
python scripts/creator.py --workspace ./my-project export-docx --profile 'https://www.xiaohongshu.com/user/profile/...' --output ./文稿.docx
```

[跨平台证据格式](references/multiplatform.md) · [监控与运行参考](references/runtime.md) · [选题空位地图示例](references/topic-map.md)

</details>
