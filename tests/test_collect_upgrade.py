import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from douyin_viral_collector.creator_intelligence import ingest, monitor, rank_peers

ROOT = Path(__file__).resolve().parents[1]
PROFILE = 'https://www.douyin.com/user/example'
PREFIX = 'https://www.douyin.com/video/'


def post(number, likes, published='2026-12-01', **extra):
    return dict(url=PREFIX + str(number), likes=likes, published_at=published,
                media_type='image', title=f'示例 {number}', caption=f'正文 {number}', **extra)


def observation(day, *posts):
    return dict(profile=dict(name='示例账号', url=PROFILE),
                observed_at=f'2026-12-{day:02}T20:00:00+08:00',
                coverage='partial', posts=list(posts))


class UpgradeTest(unittest.TestCase):
    def test_baseline_gap_crossing_verified_backfill_and_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            ingest(folder, observation(3, post(1, 11000), post(2, 800),
                                       post(3, '1万')))
            first = monitor(folder, PROFILE, 10000)
            self.assertTrue(first['baseline'])
            self.assertEqual(first['baseline_qualified'], 1)
            self.assertEqual(first['newly_qualified'], [])
            ingest(folder, observation(4, post(2, '1万')))
            posts = [post(1, 11002), post(2, 11000), post(3, 10000), post(4, 12000),
                     post(5, 12001, '2026-12-05T12:00:00+08:00')]
            posts[0]['url'] = 'https://m.douyin.com/video/1?foo=1'
            ingest(folder, observation(5, *posts))
            result = monitor(folder, PROFILE, 10000)
            self.assertEqual([p['event'] for p in result['newly_qualified']],
                             ['crossed_threshold', 'newly_verified',
                              'backfill_or_unknown_date', 'new_post'])
            self.assertEqual(result['newly_qualified'][0]['previous_exact_likes'], 800)
            self.assertEqual(result, monitor(folder, PROFILE, 10000))
            self.assertNotIn(10000, [row['likes'] for row in
                                   monitor(folder, PROFILE, 10000, True)['newly_qualified']])
            ingest(folder, observation(6, *posts))
            self.assertEqual(monitor(folder, PROFILE, 10000)['newly_qualified'], [])

    def test_reject_naive_timestamps(self):
        scan = observation(3, post(1, 1000))
        scan['observed_at'] = '2026-12-03T14:00:00'
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(ValueError):
            ingest(folder, scan)

    def test_peer_cutoff_and_duplicate_pool(self):
        sample = observation(5, post(1, 9000, '2026-01-01'),
                             post(2, 500, '2026-12-05'), post(3, 1500, '2026-12-05'))
        sample['profile']['followers'] = 1000
        row = rank_peers('douyin', [sample], recent_days=30)['candidates'][0]
        self.assertEqual(row['sample_size'], 2)
        self.assertEqual(row['median_likes'], 1000)
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            rank_peers('douyin', [sample, sample], recent_days=30)

    def test_cli_brief_and_docx(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            almost = post(5, 13000, '2026-12-05')
            almost.update(media_type='video', transcript='未经校对口播')
            src = folder / 'obs.json'
            src.write_text(json.dumps(observation(
                5, post(1, 10000, '2026-12-05'), post(2, 12000, '2026-12-01'),
                post(3, 15000, None), post(4, '1万', '2026-12-05'), almost)), encoding='utf8')

            def cli(*args):
                result = subprocess.run([sys.executable, str(ROOT / 'scripts/creator.py'),
                                         '--workspace', str(folder), *args],
                                        capture_output=True, check=False,
                                        env={**os.environ, 'PYTHONIOENCODING': 'utf8'})
                return result.returncode, json.loads(result.stdout)

            self.assertEqual(cli('ingest', '--input', str(src))[0], 0)
            _, result = cli('brief', '--profile', PROFILE, '--min-likes', '10000')
            self.assertTrue(result['result']['baseline'])
            self.assertEqual(result['result']['review_count'], 3)
            video = next(p for p in result['result']['review_picks'] if p['url'] == almost['url'])
            self.assertEqual(video['body_excerpt'], '')
            self.assertNotIn('transcript', video)
            doc = folder / '筛选.docx'
            args = ('export-docx', '--profile', PROFILE, '--output', str(doc),
                    '--min-likes', '10000', '--from-date', '2026-12-05', '--to-date', '2026-12-05')
            code, result = cli(*args)
            self.assertEqual(code, 0, result)
            self.assertEqual(result['result']['included'], 1)
            self.assertEqual(result['result']['unknown_dates'], [PREFIX + '3'])
            self.assertEqual(result['result']['unresolved_likes'], [PREFIX + '4'])
            self.assertEqual(result['result']['pending_review'], [PREFIX + '5'])
            with ZipFile(doc) as package:
                xml = package.read('word/document.xml').decode()
            self.assertIn(PREFIX + '1', xml)
            self.assertNotIn('未经校对口播', xml)
            before = doc.read_bytes()
            self.assertNotEqual(cli(*args)[0], 0)
            self.assertEqual(doc.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
