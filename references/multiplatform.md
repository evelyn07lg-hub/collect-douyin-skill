# 多平台采集与同类博主研究

本流程接受任意 HTTPS 平台主页；抖音继续沿用本仓库原有的自动采集流程。小红书、B站、快手等平台由具备可见浏览器能力的助手查看公开页面，或由用户提供主页截图、作品链接、视频/字幕，再导入统一证据。通用脚本不会自动登录、绕过验证或声称能抓取每个平台的全部历史作品。

## 从主页到文稿

1. 记录平台、账号主页、公开昵称、可见粉丝数、观察时间、主页覆盖程度。只使用目标账号主页出现的作品链接；共创以目标主页为归属证据。
2. 对每篇记录作品链接、类型、发布日期、点赞、发布文案、评论/收藏/分享（页面显示时）。`1.2万`等缩写保留显示值；无法核对精确值时不判定门槛。加载失败、翻页未尽或仅见部分作品时 `coverage` 写 `partial`。
3. 音视频可合法取得时，运行 `transcribe` 得到原始口播，结合画面字幕、作者参考稿与上下文校对，标记 `transcript_reviewed: true` 后重新导入观察记录。实际无口播时可记录确认依据并使用发布文案。图文以完整发布文案为准。
4. 用 `monitor` 比较两次快照，输出新达标作品和点赞跨门槛作品；用 `export-docx` 创建本地文稿。已有共享文档按主 Skill 的备份、逐篇追加和回读验证流程处理，不因导入快照就自动覆盖。

示例 `observation.json`：

```json
{
  "profile": {
    "url": "https://www.xiaohongshu.com/user/profile/EXAMPLE",
    "name": "示例博主",
    "followers": 12000,
    "bio": "分享创业经验"
  },
  "observed_at": "2026-12-07T20:00:00+08:00",
  "source_url": "https://www.xiaohongshu.com/user/profile/EXAMPLE",
  "coverage": "partial",
  "posts": [
    {
      "url": "https://www.xiaohongshu.com/explore/EXAMPLE",
      "published_at": "2026-12-06",
      "media_type": "video",
      "title": "示例标题",
      "likes": 620,
      "comments": 21,
      "favorites": 40,
      "shares": 8,
      "caption": "作品发布文案",
      "transcript": "已核对的视频口播正文。",
      "transcript_reviewed": true,
      "evidence": {"method": "visible_page", "note": "主页与详情页均已核对"}
    }
  ]
}
```

`EXAMPLE` 只说明字段格式，不能当作真实账号或作品。`likes` 可用整数；显示为缩写时填原字符串，程序会列为待核验。每次复查的 `observed_at` 必须不同，保留历史快照以便比较。

```bash
python scripts/creator.py --workspace ./my-project ingest --input observation.json
python scripts/creator.py --workspace ./my-project monitor --profile 'https://www.xiaohongshu.com/user/profile/EXAMPLE' --min-likes 500 --strict
python scripts/creator.py --workspace ./my-project analyze --profile 'https://www.xiaohongshu.com/user/profile/EXAMPLE'
python scripts/creator.py --workspace ./my-project transcribe --media ./video.mp4 --model ./models/small
python scripts/creator.py --workspace ./my-project export-docx --profile 'https://www.xiaohongshu.com/user/profile/EXAMPLE' --min-likes 500 --output ./文稿.docx
```

`transcribe` 要先按运行参考准备媒体依赖与本地模型。其结果是待核对稿；未经过字幕、口播和上下文确认的视频稿不会被默认导出。`export-docx --format-json style.json` 可设置 `font`、`heading_pt`、`body_pt`、`article_gap_pt`、`account_page_break`。输出目录由用户指定。

## 博主类型与同类头部

从 `analyze` 的简介、近期标题、正文、口播和内容比例判断领域、受众与表达方式。至少引用三篇作品作为判断证据；样本少时标记低置信度。不要只凭一篇爆款给博主定型。

在**同一平台**用主题词、受众词、内容形式搜索候选博主，核实每个主页、当前粉丝数及至少三篇近期作品点赞。把候选观察记录组成 JSON 数组，执行：

```bash
python scripts/creator.py --workspace ./my-project rank-peers --platform xiaohongshu --input candidates.json
```

排名先看可核实的粉丝数，再看近期作品点赞中位数；两项都处于已观察候选池前四分之一、且至少有五位可比较候选时，才给出“候选池头部”标记。输出必须列链接、样本量、观察时间和未覆盖范围。这个标记不代表全平台排名。缺少粉丝数或点赞时只列待核验候选，不编造数值。

定期复查可以由宿主的定时任务调用浏览器采集和上述命令；单独运行 `monitor` 只比较已导入快照，不会自行打开其他平台。登录、验证码和访问限制由用户在正常浏览器处理。普通聊天助手没有文件/浏览器/命令权限时，可处理用户上传的证据，但不能声称已经自动监控。

先预览已导入作品可用 `creator.py --workspace WORK work-list --profile URL --min-likes N`，也可加 `--from-date` 和 `--to-date`。按用户选中的作品，用 `export-docx --work-url URL`（可重复；其余筛选条件与清单一致）。这条路线仅复用已导入证据，补单条时只处理用户提供的该条媒体，不会打开平台重新采集。
