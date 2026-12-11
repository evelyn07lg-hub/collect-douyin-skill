import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
A = "https://www.douyin.com/user/SAMPLEA"
B = "https://www.douyin.com/user/SAMPLEB"
C = "https://www.xiaohongshu.com/user/profile/samplec"


def observation(url=A, when="2026-12-08T10:00:00+08:00", likes=1500, name="样本"):
    links = ["https://www.douyin.com/video/101", "https://www.douyin.com/video/102"] if "douyin" in url else [
        "https://www.xiaohongshu.com/explore/aaaaaaaaaaaaaaaaaaaaaaaa",
        "https://www.xiaohongshu.com/explore/bbbbbbbbbbbbbbbbbbbbbbbb",
    ]
    return {"profile": {"url": url, "name": name}, "observed_at": when, "coverage": "partial",
            "keywords": ["示例"], "why": "同题材", "posts": [
                {"url": links[0], "likes": likes, "comments": 5},
                {"url": links[1], "likes": "2万"},
            ]}


class PeerDeskTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def command(self, *argv, project="测试", success=True):
        call = subprocess.run([sys.executable, str(ROOT / "scripts/peer-desk.py"),
                               "--workspace", str(self.work), "--project", project, *map(str, argv)],
                              capture_output=True, text=True, encoding="utf-8")
        if not success:
            self.assertNotEqual(0, call.returncode, call.stdout)
            return call.stderr
        self.assertEqual(0, call.returncode, call.stderr)
        return json.loads(call.stdout)

    def load(self, *obs, project="测试"):
        path = self.work / "inputs.json"
        path.write_text(json.dumps(obs, ensure_ascii=False), encoding="utf8")
        return self.command("import-evidence", "--input", path, project=project)

    def test_empty_read_does_not_create_workspace(self):
        self.assertEqual([], self.command("list")["creators"])
        self.assertFalse((self.work / "peer-desk").exists())

    def test_seed_and_keywords_are_project_local(self):
        self.command("seed", "--profile", A)
        self.command("keywords", "--set", "AI商品图", "电商摄影", "AI商品图")
        row = self.command("list")["creators"][0]
        self.assertTrue(row["seed"])
        self.assertEqual("收藏", row["state"])
        self.assertEqual(["AI商品图", "电商摄影"], self.command("keywords")["keywords"])
        self.assertEqual([], self.command("list", project="第二个")["creators"])

    def test_refresh_preserves_review_and_uses_common_works(self):
        self.load(observation())
        self.command("mark", "--profile", A, "--state", "收藏")
        self.load(observation("https://m.douyin.com/user/SAMPLEA?share=1", "2026-12-09T07:00:00Z", 2100))
        self.assertEqual(1, len(self.command("list")["creators"]))
        current = self.command("list")["creators"][0]
        self.assertEqual("收藏", current["state"])
        self.assertEqual({"sample": 1, "median": 2100, "mean": 2100, "total": 2100}, current["stats"]["likes"])
        self.assertEqual({"sample": 0, "median": None, "mean": None, "total": None}, current["stats"]["favorites"])
        self.assertEqual({"paired_works": 1, "median_change": 600}, current["matched_sample_change"]["likes"])
        self.assertEqual([], self.command("list", "--min-work-likes", 15000)["creators"])
        self.assertEqual(1, len(self.command("list", "--min-work-likes", 2100)["creators"]))

    def test_historical_skip_and_no_override(self):
        self.load(observation(A), observation(B))
        self.command("mark", "--profile", A, "--state", "收藏")
        self.command("mark", "--profile", B, "--state", "不考虑")
        path = self.work / "history.txt"
        path.write_text("https://m.douyin.com/user/SAMPLEA?test=x", encoding="utf8")
        self.command("import-history", "--input", path)
        self.assertEqual([], self.command("list")["creators"])
        review = self.command("list", "--state", "收藏")["creators"][0]
        self.assertTrue(review["historical"])
        self.assertEqual(2, len(self.command("list", "--include-excluded")["creators"]))

    def test_safe_export_and_handoff_scope(self):
        self.load(observation(name=" =1+1"), observation(C))
        self.command("mark", "--profile", A, "--state", "收藏")
        self.command("mark", "--profile", C, "--state", "收藏")
        self.command("select", "--target", "09", success=False)
        self.assertEqual([A], self.command("select", "--target", "09", "--platform", "douyin")["profiles"])
        self.assertEqual({A, C}, set(self.command("select", "--target", "01")["profiles"]))
        out = self.work / "result.csv"
        self.command("export-csv", "--platform", "douyin", "--output", out)
        with out.open(encoding="utf-8-sig") as stream:
            data = list(csv.DictReader(stream))
        self.assertTrue(data[0]["博主"].startswith("'"))
        self.assertEqual("1", data[0]["点赞有效样本"])
        self.command("export-csv", "--output", out, success=False)
        brief_path = self.work / "brief.txt"
        self.command("brief", "--platform", "douyin", "--output", brief_path)
        brief = brief_path.read_text(encoding="utf8")
        self.assertIn("点赞：中位数 1500", brief)
        self.assertIn("收藏：暂无可核实数据", brief)
        self.assertIn("https://www.douyin.com/video/101", brief)

    def test_reject_unsafe_project_and_non_profile(self):
        self.command("list", project="../x", success=False)
        self.command("seed", "--profile", "https://www.douyin.com/video/1234", success=False)
        self.assertFalse((self.work / "peer-desk").exists())


if __name__ == "__main__":
    unittest.main()
