import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from douyin_viral_collector.topic_map import build_topic_map, to_markdown

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    return json.loads((ROOT / 'examples/topic-map-example.json').read_text(encoding='utf8'))


class TopicMapTests(unittest.TestCase):
    def test_signal_separated_from_no_demand(self):
        result = build_topic_map(fixture())
        self.assertTrue(result['sample_meets_review_floor'])
        repeat, gap, unsupported = result['topics']
        self.assertEqual(repeat['status'], 'repeated_in_sample')
        self.assertEqual(gap['status'], 'gap_candidate')
        self.assertEqual(unsupported['status'], 'no_demand_evidence')
        self.assertEqual(result['scope']['partial_profiles'], 3)
        self.assertIn('<https://www.douyin.com/note/100>', to_markdown(result))

    def test_title_only_never_counted_as_body_or_gap(self):
        data = fixture()
        data['observations'][0]['posts'].append(dict(
            title='做一张主图要多久', url='https://www.douyin.com/video/888', published_at='2026-12-08',
            media_type='video', transcript='做一张主图要多久', transcript_reviewed='false'))
        gap = build_topic_map(data)['topics'][1]
        self.assertEqual(gap['status'], 'existing_evidence_review_needed')
        self.assertEqual(gap['body_matches'], 0)
        self.assertEqual(gap['title_only_matches'], 1)

    def test_cross_platform_and_reposted_content_rejected_or_deduped(self):
        data = fixture()
        data['observations'][1]['posts'][0]['url'] = 'https://m.douyin.com/note/100?share=1'
        result = build_topic_map(data)
        self.assertEqual(result['scope']['post_count'], 5)
        self.assertEqual(result['scope']['duplicate_posts'], 1)
        self.assertEqual(result['topics'][1]['status'], 'insufficient_sample')
        data['topics'][1]['questions'][0]['source_url'] = 'https://www.xiaohongshu.com/explore/1'
        with self.assertRaisesRegex(ValueError, 'question evidence'):
            build_topic_map(data)

    def test_future_account_observation_ignored_and_missing_dates_disclosed(self):
        data = fixture()
        data['observations'][2]['observed_at'] = '2026-12-10T10:00:00+08:00'
        data['observations'][0]['posts'][0]['published_at'] = None
        output = build_topic_map(data)
        self.assertEqual(output['scope']['unknown_dates'], 1)
        self.assertEqual(output['scope']['creator_count'], 2)
        self.assertEqual(output['topics'][1]['status'], 'insufficient_sample')

    def test_cli_generated_report_from_saved_observations(self):
        import os
        with tempfile.TemporaryDirectory() as folder:
            temp = Path(folder)
            data = fixture()
            def run(*args):
                cmd = [sys.executable, str(ROOT / 'scripts/creator.py'),
                       '--workspace', str(temp), *map(str,args)]
                return subprocess.run(cmd, capture_output=True, encoding='utf8',
                                      env={**os.environ, 'PYTHONIOENCODING': 'utf8'})
            data['profiles'] = []
            for i, obs in enumerate(data.pop('observations')):
                json_path = temp / f'obs-{i}.json'
                json_path.write_text(json.dumps(obs),encoding='utf8')
                self.assertEqual(run('ingest', '--input', json_path).returncode, 0)
                data['profiles'].append(obs['profile']['url'])
            entry = temp / 'inputs.json'
            entry.write_text(json.dumps(data),encoding='utf8')
            output = temp / '选题空位地图.md'
            cmd = ('topic-map','--input',entry,'--output',output)
            report = run(*cmd)
            self.assertEqual(report.returncode, 0, report.stdout + report.stderr)
            self.assertIn('空位候选', output.read_text(encoding='utf8'))
            self.assertEqual(json.loads(report.stdout)['result']['scope']['post_count'], 6)
            self.assertNotEqual(run(*cmd).returncode,0)


if __name__ == '__main__':
    unittest.main()
