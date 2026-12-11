"""Collect 对标工作台：本地保存已观察的公开数据，不自行联网。"""
import argparse
import csv
import json
from pathlib import Path
import re
import statistics
import sys
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from douyin_viral_collector.creator_intelligence import exact_count, normalize, platform_of

PROFILE_ROUTES = {
    "douyin": r"/(?:share/)?user/([A-Za-z0-9_-]+)",
    "xiaohongshu": r"/user/profile/([A-Za-z0-9_-]+)",
}
STATES = ("待筛选", "收藏", "不考虑", "已合作")
METRICS = {"likes": "点赞", "comments": "评论", "favorites": "收藏"}


def profile_key(url):
    platform = platform_of(url)
    parsed = urlsplit(url)
    match = re.fullmatch(PROFILE_ROUTES.get(platform, "(?!)"), parsed.path.rstrip("/"))
    if not match or parsed.username or parsed.password or parsed.port:
        raise ValueError("请提供抖音或小红书的完整博主主页，不用短链接或作品链接")
    return platform + ":" + match[1]


def new_entry(url, state="待筛选"):
    return {"url": url, "state": state, "name": "", "why": "", "keywords": [], "observations": [], "historical": False}


def read_project(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
        "creators": {}, "seed": None, "keywords": []
    }


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                            delete=False, suffix=".tmp") as out:
        tmp = Path(out.name)
        try:
            json.dump(data, out, ensure_ascii=False, indent=2)
            out.flush()
        except BaseException:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
    tmp.replace(path)


def load_candidates(data, payloads):
    if not isinstance(payloads, list) or not payloads:
        raise ValueError("导入文件应是非空的观察记录数组")
    for row in payloads:
        if not isinstance(row, dict):
            raise ValueError("每条观察记录必须是一个对象")
        obs = normalize(row)
        url = obs["profile"]["url"]
        key = profile_key(url)
        entry = data["creators"].setdefault(key, new_entry(url))
        # Never retain media paths or unrelated attributes; this is a candidate desk.
        for post in obs["posts"]:
            post.pop("media_file", None)
        history = entry["observations"]
        if not any(item["observed_at"] == obs["observed_at"] for item in history):
            history.append(obs)
            history.sort(key=lambda item: item["observed_at"])
        entry["name"] = history[-1]["profile"]["name"]
        if row.get("why") and not entry["why"]:
            entry["why"] = str(row["why"]).strip()
        if isinstance(row.get("keywords"), list):
            entry["keywords"] = sorted(set(entry["keywords"]) | {str(x).strip() for x in row["keywords"] if str(x).strip()})


def number_stats(posts, field):
    numbers = [n for p in posts if (n := exact_count(p.get(field))) is not None]
    return {"sample": len(numbers), "median": statistics.median(numbers) if numbers else None,
            "mean": round(statistics.mean(numbers), 1) if numbers else None,
            "total": sum(numbers) if numbers else None}



def paired_changes(previous, current):
    """Compare identical verified works, not unequal headline samples."""
    before = {p["identity"]: p for p in previous["posts"]}
    changes = {}
    for field in METRICS:
        deltas = []
        for post in current["posts"]:
            earlier = before.get(post["identity"])
            old = exact_count(earlier.get(field)) if earlier else None
            now = exact_count(post.get(field))
            if old is not None and now is not None:
                deltas.append(now - old)
        changes[field] = {"paired_works": len(deltas),
                          "median_change": statistics.median(deltas) if deltas else None}
    return changes


def rows(data, args):
    result = []
    for key, entry in data["creators"].items():
        if args.platform and not key.startswith(args.platform + ":"):
            continue
        if args.state and entry["state"] != args.state:
            continue
        if not args.state and not args.include_excluded and (entry["state"] in ("不考虑", "已合作") or entry.get("historical")):
            continue
        if args.exclude_reviewed and entry["state"] != "待筛选":
            continue
        if args.keyword and not any(args.keyword.casefold() in x.casefold() for x in entry["keywords"]):
            continue
        obs = entry["observations"][-1] if entry["observations"] else None
        posts = obs["posts"] if obs else []
        stats = {field: number_stats(posts, field) for field in METRICS}
        median = stats["likes"]["median"]
        if args.min_median_likes is not None and (median is None or median < args.min_median_likes):
            continue
        if args.min_work_likes is not None and not any(
                (count := exact_count(post.get("likes"))) is not None and count >= args.min_work_likes
                for post in posts):
            continue
        result.append({"url": entry["url"], "name": entry["name"], "state": entry["state"],
                       "why": entry["why"], "keywords": entry["keywords"], "seed": key == data["seed"],
                       "observed_at": obs["observed_at"] if obs else None,
                       "coverage": obs["coverage"] if obs else "待核验", "historical": entry.get("historical", False),
                       "observed_posts": len(posts), "stats": stats,
                       "sources": [p["url"] for p in posts[:3]],
                       "previous_observed_at": entry["observations"][-2]["observed_at"] if len(entry["observations"]) >= 2 else None,
                       "matched_sample_change": paired_changes(entry["observations"][-2], obs)
                       if len(entry["observations"]) >= 2 else None})
    return result


def safe_cell(value):
    text = "" if value is None else str(value)
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")) else text


def export(path, records):
    # Exclusive writes preserve previous reports.
    with path.open("x", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["博主", "主页", "状态", "为什么相似", "关键词", "观察时间", "覆盖范围", "已观察作品数",
                         "点赞中位数", "点赞有效样本", "评论中位数", "评论有效样本", "收藏中位数", "收藏有效样本", "原作链接"])
        for row in records:
            base = [row["name"], row["url"], row["state"], row["why"], " / ".join(row["keywords"]),
                    row["observed_at"], row["coverage"], row["observed_posts"]]
            metrics = [row["stats"][m][f] for m in METRICS for f in ("median", "sample")]
            writer.writerow(map(safe_cell, base + metrics + [" | ".join(row["sources"])]))


def write_brief(path, records):
    lines = ["对标博主简报", "只统计最近一次导入的可见作品；缺失值不按 0 处理。", ""]
    for row in records:
        name = " ".join(row["name"].split()) or "待核验博主"
        lines.append(f'{name}｜{row["state"]}｜{row["url"]}')
        if row["why"]:
            lines.append("参考理由：" + " ".join(row["why"].split()))
        lines.append(f'观察时间：{row["observed_at"] or "未知"}；可见作品：{row["observed_posts"]}；覆盖：{row["coverage"]}')
        for field, label in METRICS.items():
            stat = row["stats"][field]
            if stat["sample"]:
                lines.append(f'{label}：中位数 {stat["median"]}，平均 {stat["mean"]}，合计 {stat["total"]}（{stat["sample"]} 条）')
            else:
                lines.append(f'{label}：暂无可核实数据')
        lines.extend(row["sources"])
        lines.append("")
    with path.open("x", encoding="utf-8") as out:
        out.write("\n".join(lines) + "\n")


def filter_args(p):
    p.add_argument("--platform", choices=tuple(PROFILE_ROUTES))
    p.add_argument("--state", choices=STATES)
    p.add_argument("--include-excluded", action="store_true")
    p.add_argument("--exclude-reviewed", action="store_true")
    p.add_argument("--keyword")
    p.add_argument("--min-median-likes", type=int)
    p.add_argument("--min-work-likes", type=int, help="至少一条已有核验的作品达到点赞数")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", required=True, type=Path)
    p.add_argument("--project", required=True)
    subs = p.add_subparsers(dest="cmd", required=True)
    a = subs.add_parser("seed"); a.add_argument("--profile", required=True)
    a = subs.add_parser("keywords"); a.add_argument("--set", nargs="+")
    a = subs.add_parser("import-evidence"); a.add_argument("--input", type=Path, required=True)
    a = subs.add_parser("import-history"); a.add_argument("--input", type=Path, required=True, help="UTF-8 文本，每行一个规范主页")
    a = subs.add_parser("mark"); a.add_argument("--profile", required=True); a.add_argument("--state", choices=STATES, required=True)
    a = subs.add_parser("list"); filter_args(a)
    a = subs.add_parser("export-csv"); filter_args(a); a.add_argument("--output", type=Path, required=True)
    a = subs.add_parser("brief"); filter_args(a); a.add_argument("--output", type=Path, required=True)
    a = subs.add_parser("select"); filter_args(a); a.add_argument("--target", choices=["01", "09"], required=True)
    args = p.parse_args(argv)
    if not re.fullmatch(r"[\w-]{1,50}", args.project):
        raise ValueError("项目名限 1–50 个字母、数字、汉字、下划线或连字符")
    path = args.workspace / "peer-desk" / (args.project + ".json")
    data = read_project(path)
    if args.cmd == "seed":
        key = profile_key(args.profile)
        data["creators"].setdefault(key, new_entry(args.profile, "收藏"))
        data["seed"] = key
    elif args.cmd == "keywords":
        if args.set is None:
            return {"keywords": data["keywords"]}
        data["keywords"] = list(dict.fromkeys(x.strip() for x in args.set if x.strip()))
    elif args.cmd == "import-evidence":
        load_candidates(data, json.loads(args.input.read_text(encoding="utf-8-sig")))
    elif args.cmd == "import-history":
        urls = [line.strip() for line in args.input.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        for url in urls:
            key = profile_key(url)
            data["creators"].setdefault(key, new_entry(url, "已合作"))["historical"] = True
    elif args.cmd == "mark":
        key = profile_key(args.profile)
        data["creators"].setdefault(key, new_entry(args.profile))["state"] = args.state
    else:
        if any(value is not None and value < 0 for value in (args.min_median_likes, args.min_work_likes)):
            raise ValueError("点赞门槛不能为负数")
        if args.cmd == "select" and not args.state:
            args.state = "收藏"
        records = rows(data, args)
        if args.cmd in ("export-csv", "brief"):
            (export if args.cmd == "export-csv" else write_brief)(args.output, records)
            return {"export": str(args.output), "profiles": len(records)}
        if args.cmd == "select":
            platforms = {platform_of(row["url"]) for row in records}
            if args.target == "09" and len(platforms) > 1:
                raise ValueError("09 每次只对比同平台；请用 --platform 选择平台")
            return {"target": args.target, "profiles": [row["url"] for row in records],
                    "note": "只传递已选主页；不启动采集、转录、监控，也不自动判定存在选题空位"}
        return {"project": args.project, "keywords": data["keywords"], "creators": records,
                "note": "统计仅限最近一次导入的可见样本；缺失值不当成 0。跨平台不要直接比较。"}
    save(path, data)
    return {"project": args.project, "creators": len(data["creators"]), "keywords": data["keywords"]}


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
