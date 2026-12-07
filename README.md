# Collect · 创作者内容情报 Skill

**一个入口，持续整理作品、校对口播、识别内容定位，并寻找同平台值得研究的头部创作者。**

Collect 接受博主主页、点赞门槛和日期范围。它把可见作品整理为可追溯的文稿，比较历次观察，发现新达标作品；再依据多篇内容判断博主类型，在同一平台用粉丝数和近期点赞核实同类候选账号。

[下载 Skill](https://github.com/evelyn07lg-hub/collect-douyin-skill/archive/refs/heads/main.zip) · [技能入口](SKILL.md) · [跨平台使用说明](references/multiplatform.md)

## 复制给助手

> 请安装这个 Skill：https://github.com/evelyn07lg-hub/collect-douyin-skill 。读取根目录 SKILL.md，展示欢迎导航。我会给你博主主页、点赞门槛和文稿要求；请持续监控达标作品，校对口播，并分析同平台的同类头部博主。先检查你是否具备浏览器、文件和命令执行能力，没有时说明需要我提供哪些素材。

安装只下载文件，不会让普通聊天窗口自动获得浏览器或后台监控能力。支持本地文件、浏览器和命令执行的助手可以完成全流程；受限助手可处理用户上传的作品和证据。首次读取 Skill 时显示导航，用户回复编号或直接发主页即可。

## 能做什么

| 能力 | 结果 |
| --- | --- |
| 作品监控 | 自定义账号、日期、点赞门槛；对比多次快照，识别新作品和跨门槛作品 |
| 文稿整理 | 视频口播、图文与发布文案；保留来源、原始识别与校对状态 |
| 文稿输出 | 生成本地 `.docx`，可设字体、字号、篇间距；已有共享文档须先由用户开启并完成安全配置 |
| 创作者定位 | 根据简介、近期标题与正文归纳领域、受众和内容形式，并附作品依据 |
| 同类账号发现 | 在原平台搜索候选，核实粉丝与近期点赞；只在已观察候选池内排名 |

## 平台与数据边界

- **抖音**：提供现成的账号主页采集、作品核验、音轨与字幕校对流程；遇登录或验证时交给用户处理。
- **小红书及其他 HTTPS 平台**：通过助手可见浏览器或用户提供的主页、作品、视频/字幕导入统一证据；支持监控、分析、转录与文稿输出。平台页面若限制访问或只展示部分作品，结果会明确标为部分覆盖。
- **头部判断**：粉丝多且近期作品点赞高的候选优先；至少五位可比候选，才能标记“候选池头部”。它不是全平台榜单。

Collect 不编造缺失的点赞或粉丝数，也不会把缩写点赞直接当成精确门槛值。无法取得视频时保留待补状态；只有发布文案的稿件不会被标作完整口播。

## 直接运行

Python 3.10+。抖音完整流程见 [运行参考](references/runtime.md)：

```bash
python scripts/collect.py overview
python scripts/collect.py capabilities
python scripts/collect.py bootstrap --dry-run
python scripts/collect.py --workspace ./my-project setup --profile 'https://www.douyin.com/user/...' --min-likes 500 --strict
```

跨平台证据、监控和研究：

```bash
python scripts/creator.py --workspace ./my-project ingest --input observation.json
python scripts/creator.py --workspace ./my-project monitor --profile 'https://www.xiaohongshu.com/user/profile/...' --min-likes 500 --strict
python scripts/creator.py --workspace ./my-project analyze --profile 'https://www.xiaohongshu.com/user/profile/...'
python scripts/creator.py --workspace ./my-project rank-peers --platform xiaohongshu --input candidates.json
python scripts/creator.py --workspace ./my-project export-docx --profile 'https://www.xiaohongshu.com/user/profile/...' --output ./文稿.docx
```

[证据格式与详细流程](references/multiplatform.md)说明如何录入主页、作品、观察时间和覆盖程度。视频转录需额外准备媒体依赖与本地模型。定期监控由具备日程能力的宿主调用采集任务；单独执行 `monitor` 只对比已导入快照。

账号会话、原视频、文稿、参考库和配置保存在用户工作目录，不应提交到公开仓库。使用自己创作或已获授权的内容；遵守目标平台的访问规则。
