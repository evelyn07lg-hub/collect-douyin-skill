import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from douyin_viral_collector.browser import BrowserBlocked, BrowserCollector
from douyin_viral_collector.service import Service

OWNER = 'douyin-public:seed'
NOW = '2026-12-09T08:00:00+00:00'


class DiscoveryCoverageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        config = Path(temp.name) / 'config.json'
        config.write_text(json.dumps({'mode': 'browser', 'data_dir': 'data', 'minimum_likes': 30000,
            'model': 'fixture', 'accounts': [], 'public_profiles': [
                {'sec_uid': 'seed', 'name': '虚构博主', 'name_verified': True}]}), encoding='utf8')
        self.s = Service(config)
        self.addCleanup(self.s.store.db.close)
        self.browser = BrowserCollector(self.s)

    def report(self, data, **ranges):
        with patch.object(self.s, 'scan_metadata', return_value=dict(data, checked_at=NOW)):
            return self.s.discover(**ranges)

    def complete(self):
        return {'monitor': 'browser_verified', 'profiles': [{'historical_complete': True, 'observed': 2}],
                'issues': [], 'unverified_count': 0, 'details_verified': 2}

    def ingest(self, account, ident, likes, published='2026-12-01'):
        self.s.ingest([{'id': ident, 'account_id': account, 'title': '样本', 'likes': likes,
                        'published_at': published, 'url': 'https://www.douyin.com/video/' + ident}], 'mock')

    def test_throttle_is_not_zero_matches(self):
        result = self.report({'monitor': 'browser_action_required',
                              'blocked': 'browser_action_required: rate_limited'})
        self.assertEqual('rate_limited', result['last_discovery']['status'])
        self.assertEqual('inconclusive', result['result_state'])
        self.assertFalse(result['can_report_no_matches'])
        self.assertIn('不能判断', result['result_message'])

    def test_server_error_has_distinct_explanation(self):
        result = self.report({'monitor': 'browser_action_required',
                              'blocked': 'browser_action_required: site_unavailable'})
        self.assertEqual('site_unavailable', result['last_discovery']['status'])
        self.assertIn('服务器错误', result['result_message'])
        self.assertFalse(result['can_report_no_matches'])

    def test_zero_is_allowed_only_for_completed_coverage_and_known_date(self):
        self.assertTrue(self.report(self.complete())['can_report_no_matches'])
        self.assertFalse(self.report(dict(self.complete(), profiles=[]))['can_report_no_matches'])
        self.ingest(OWNER, '3', 40000, published=None)
        self.assertFalse(self.report(self.complete(), from_date='2026-12-01')['can_report_no_matches'])

    def test_exact_threshold_and_scope(self):
        self.ingest(OWNER, '1', 30000)
        self.ingest('douyin-public:wrong', '2', 999999)
        result = self.report({'monitor': 'browser_partial'})
        self.assertEqual('partial_matches', result['result_state'])
        self.assertEqual([('1', 30000)], [(r['id'], r['likes']) for r in result['works']])

    def test_largest_confirmable_candidates_before_unknown(self):
        for ident, display in [('1', '9999'), ('2', '3万'), ('3', '5.2万'), ('4', '30999')]:
            card = {'id': ident, 'likes_display': display, 'listing_order': int(ident)}
            self.browser.remember(card, self.s.config['public_profiles'][0], profile_card_verified=True)
        self.assertEqual(['3', '4', '2', '1'], [r['id'] for r in self.browser.pending(4)])

    def test_visible_error_and_http_status_stop_before_read(self):
        for marker, code in ((429, 'rate_limited'), (503, 'site_unavailable'), (403, 'access_denied')):
            page = Mock()
            page.goto.return_value = SimpleNamespace(status=marker)
            with self.assertRaisesRegex(BrowserBlocked, code):
                self.browser.open(page, 'https://www.douyin.com/user/seed')
            page.locator.assert_not_called()
        page = Mock()
        visible = Mock()
        visible.count.return_value = 1
        visible.nth.return_value.is_visible.return_value = True
        absent = Mock()
        absent.count.return_value = 0
        page.get_by_text.side_effect = lambda phrase, **kwargs: visible if phrase == '服务器出现问题' else absent
        with self.assertRaisesRegex(BrowserBlocked, 'site_unavailable'):
            self.browser.guard(page)

    def test_identity_pending_does_not_launch(self):
        self.s.config['public_profiles'][0]['name_verified'] = False
        result = self.browser.run()
        self.assertEqual('profile_unverified', result['blocked'])


if __name__ == '__main__':
    unittest.main()
