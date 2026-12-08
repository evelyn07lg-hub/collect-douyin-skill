import contextlib
from datetime import datetime, timezone
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from douyin_viral_collector.browser import BrowserBlocked, BrowserCollector
from douyin_viral_collector.monitor_status import (
    _task_action_matches, classify_monitor, read_status, record_monitor,
)


ROOT = Path(__file__).resolve().parents[1]
DATE1 = '2026-12-08T10:00:00+00:00'
DATE2 = '2026-12-08T11:00:00+00:00'
DATE3 = '2026-12-09T10:00:00+00:00'


class MonitorHealthTests(unittest.TestCase):
    def run_cli(self, workspace):
        result = subprocess.run([sys.executable, '-X', 'utf8',
                                 str(ROOT / 'scripts' / 'monitor-status.py'),
                                 '--workspace', str(workspace)], check=True,
                                capture_output=True, encoding='utf-8')
        return json.loads(result.stdout)

    def test_cli_default_is_read_only_and_schedule_intention_is_not_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'not-created'
            result = self.run_cli(project)
            self.assertEqual(result['mode'], 'manual')
            self.assertEqual(result['status'], 'never_checked')
            self.assertFalse(project.exists())
            project.mkdir()
            (project / 'config.json').write_text(json.dumps(
                {'schedule': {'enabled': True, 'time': '20:00'}}), encoding='utf-8')
            status = read_status(project, probe=lambda *args: None)
            self.assertEqual(status['mode'], 'configured_unverified')
            self.assertIsNone(status['next_run_at'])

    def test_cli_keeps_success_history_and_surfaces_login_alert(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = record_monitor(Path(tmp) / 'data', {'monitor':'browser_verified', 'new_count':0},
                                  finished_at=DATE1)
            self.assertIsNone(good['alert'])
            self.assertEqual(good['status'], 'no_changes')
            record_monitor(Path(tmp) / 'data',
                           {'monitor':'browser_action_required', 'blocked':'browser_action_required: login_required'},
                           source='scheduled', finished_at=DATE2)
            status = self.run_cli(tmp)
            self.assertEqual(status['last_success_at'], DATE1)
            self.assertEqual(status['last_attempt_at'], DATE2)
            self.assertEqual(status['status'], 'login_expired')
            self.assertEqual(status['alert']['delivery'], 'local_record_only')

    def test_status_distinguishes_partial_empty_and_missing_proof(self):
        self.assertEqual(classify_monitor({'monitor':'browser_partial', 'new_count':0}), 'partial')
        self.assertEqual(classify_monitor({'monitor':'browser_verified', 'unverified_count':1, 'new_count':0}), 'partial')
        self.assertEqual(classify_monitor({'monitor':'browser_verified'}), 'checked')
        self.assertEqual(classify_monitor({'complete':True, 'newly_qualified':[], 'baseline':True}), 'checked')
        self.assertEqual(classify_monitor({'monitor':'browser_verified', 'new_count':0}), 'no_changes')
        self.assertEqual(classify_monitor({'monitor':'browser_action_required',
                                           'blocked':'browser_action_required: login, verification or rate limit'}),
                         'action_required')

    def test_verified_schedule_is_the_only_source_of_next_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'config.json').write_text(json.dumps({'schedule': {'enabled': True}}), encoding='utf-8')
            def evidence(*args):
                return {'exists':True, 'enabled':True, 'action_matches':True,
                        'next_run_at':DATE3, 'expected_previous_at':DATE1}
            at = datetime.fromisoformat(DATE2)
            status = read_status(tmp, probe=evidence, at=at)
            self.assertEqual(status['mode'], 'automatic_verified')
            self.assertEqual(status['status'], 'missed')
            self.assertEqual(status['next_run_at'], DATE3)
            status = read_status(tmp, probe=lambda *a: dict(evidence(), action_matches=False), at=at)
            self.assertEqual(status['mode'], 'configured_unverified')
            self.assertEqual(status['status'], 'never_checked')
            self.assertIsNone(status['next_run_at'])

    def test_task_action_requires_matching_worker_and_workspace(self):
        worker = r'C:\Program Files\Collect\scripts\scheduled-run.py'
        workspace = r'E:\My Projects\Collect'
        good = {'exe':r'C:\python.exe', 'args':f'"{worker}" --workspace "{workspace}"'}
        self.assertTrue(_task_action_matches([good], worker, workspace))
        self.assertFalse(_task_action_matches([good], worker, 'E:/different'))
        self.assertFalse(_task_action_matches([dict(good, exe='notepad.exe')], worker, workspace))

    def test_browser_guard_separates_observed_prompts(self):
        for text, code in [('扫码登录','login_required'), ('拖动滑块完成拼图','verification_required'),
                           ('访问过于频繁','rate_limited')]:
            def locator(phrase, exact):
                result = Mock()
                result.count.return_value = int(phrase == text)
                result.nth.return_value.is_visible.return_value = phrase == text
                return result
            page = Mock()
            page.get_by_text.side_effect = locator
            with self.assertRaisesRegex(BrowserBlocked, code):
                BrowserCollector.guard(None, page)

    def test_worker_records_actionable_alert_without_sending(self):
        spec = importlib.util.spec_from_file_location('health_scheduled_worker', ROOT/'scripts/scheduled-run.py')
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            service=Mock()
            service.config={}
            service.root=Path(tmp)
            service.run.return_value={
                'monitor':{'monitor':'browser_action_required','blocked':'browser_action_required: verification_required'},
                'process':{}, 'archive':{}}
            with patch.object(module,'Service',return_value=service), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(module.main(),2)
            path=Path(tmp)/'scheduler'/'scheduled-monitor.json'
            report=json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(report['status'],'verification_required')
            self.assertEqual(report['alert']['delivery'],'local_record_only')


if __name__ == '__main__':
    unittest.main()
