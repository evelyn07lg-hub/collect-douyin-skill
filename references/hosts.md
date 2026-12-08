# 不同 AI 怎么安装 Collect 更新版

同一套 Python 核心。成功发现 Skill、成功运行脚本、成功打开平台主页是三件不同的事。

先从 [仓库首页](../README.md) 下载源码 ZIP 并解压。下文的技能目录是包含 `SKILL.md` 的那一层。

| 你用什么 | 怎么装 | 能做到什么 |
|---|---|---|
| Codex 桌面 / CLI | 解压源码包，将整个 `collect-douyin-skill` 文件夹放到项目的 `.agents/skills/` 下，重开会话 | 能运行 Python、在宿主权限允许时访问浏览器及本地文件；定时另外设置 |
| 豆包工作 | 在「技能」入口选择本地导入。如果接收目录，选择含 `SKILL.md` 的目录；如果只接收 ZIP，把该目录内的文件重新压缩，确保 `SKILL.md` 在 ZIP 根目录 | 可导入指令不等于能跑脚本。首次请宿主检查本地文件、Python 与浏览器权限；受限时用手动分析模式 |
| DeepSeek Harness | 解压源码包，将整个技能目录放入项目 `.dsh/skills/`，使用已启用文件系统技能提供方的 Agent，重开会话 | 能加载本地 Skill；能否运行命令、读写文件、访问平台由所用 Agent 权限决定 |
| 普通豆包 / DeepSeek 聊天 | 上传或粘贴 [普通聊天使用卡](chat-only.md)，再提供可分享的作品资料 | 只分析你给的证据，不能凭一条主页链接自动抓取、定时监控或调用这套 Python。聊天界面能否提供其它文件功能以实际能力为准 |

官方入口：[豆包工作技能接入](https://open.doubao.com/document/doubao-developer-guide/skill-integration-guide) · [DeepSeek Harness 文件系统技能](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/skill/skill-filesystem/README.zh.md)。

## 首次校验

在支持命令的宿主里，让它定位技能目录，再运行 `python scripts/creator.py --help`。成功只说明基本命令可运行。
再运行 `python scripts/collect.py capabilities`，并按 `runtime.md` 逐项检查媒体、浏览器与 Word 依赖。没有权限就降级，不为了自检而自动采集、下载模型或访问日志。不要把实盘登录状态、私有原片或凭据装进 Skill。

## 每周复用

1. 同一账号用同一规范主页 URL，做首次基线，再导入下一次有实际新数据的观察快照。每次记录时间与覆盖。
2. `python scripts/creator.py --workspace ./my-project monitor --profile PROFILE --min-likes 10000`；首次数据不是新发通知。报告中的 event_id 是消费方去重键，不是已经发送的通知；不自行开启后台定时。
3. 同样的参数改用 `brief`：拿最多三条证据，提 0–2 个真正能试的选题，每条写清原作链接、可借鉴的结构、自己能拍的素材及验证指标。首次可拆历史样本，标为「基线样本」。只有标题时不编口播或涨赞原因。
4. `export-docx` 支持 `--from-date YYYY-MM-DD` 与 `--to-date YYYY-MM-DD`。区间含首尾；含义是原始发布日期，不是观察时间。指定日期时，日期未知的作品列为待核验。

## 监控状态

- `new_post`：发布日期可以确认在上次观察之后，且已经达标。
- `crossed_threshold`：历史有已核实的未达标数值，现在首次核实达标。
- `newly_verified`：之前看过却没有精确点赞，这次才核实达标。
- `backfill_or_unknown_date`：此前未看见，但无法证明是新发。部分覆盖不等于没更新。

同类对比用 `rank-peers --recent-days 30`，给所有候选相同的观察窗，不用很久以前的爆款抬高结果。仍按候选池排序，不代表全平台；比较单条涨势时要对齐发布后的观察时长，数据不足就不判断。
