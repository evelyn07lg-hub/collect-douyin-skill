"""Local monitor health and read-only scheduler verification."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess
import tempfile


STEPS = {
    'never_checked': '先运行一轮复查，确认账号主页可以读取。',
    'checked': '这轮已完成，查看达标作品清单。',
    'no_changes': '这轮已完成，没有新达标作品，无需处理。',
    'partial': '这轮只有部分结果，先检查未核验的作品；不要当作没有更新。',
    'login_expired': '在 Collect 当前所用的浏览器重新登录，再复查一次。',
    'verification_required': '在当前浏览器完成网站显示的验证，再复查一次。',
    'action_required': '打开当前浏览器看页面提示，处理后再复查。必要时等待平台访问频率恢复。',
    'rate_limited': '暂停复查，等待平台解除频率限制后再试。',
    'missed': '检查到点时电脑是否在线、未休眠以及计划任务是否正常，再手动补查一次。',
    'failed': '查看这一轮的错误；先修复配置、网络或浏览器问题，再复查。',
}
_ATTENTION = {'partial', 'login_expired', 'verification_required', 'action_required',
              'rate_limited', 'missed', 'failed'}


def _when(value):
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return result if result.utcoffset() is not None else None
    except ValueError:
        return None


def _read(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                         dir=path.parent, delete=False) as file:
            temp = Path(file.name)
            json.dump(data, file, ensure_ascii=False, indent=2)
        temp.replace(path)
    finally:
        if temp and temp.exists():
            temp.unlink()


def classify_monitor(result):
    code = result.get('monitor') or result.get('status')
    blocked = str(result.get('blocked') or '').lower()
    accounts = [a.get('status') for a in result.get('accounts', []) if isinstance(a, dict)]
    codes = set(accounts) | {code}
    if codes & {'login_expired', 'login_required', 'token_invalid'} or 'login_required' in blocked:
        return 'login_expired'
    if codes & {'verification_required', 'captcha_required'} or 'verification_required' in blocked:
        return 'verification_required'
    if 'rate_limited' in codes or 'rate_limited' in blocked:
        return 'rate_limited'
    if codes & {'browser_action_required', 'authorization_required'} or blocked:
        return 'action_required'
    if code in {'failed', 'browser_unavailable', 'network_api_error'}:
        return 'failed'
    if (code in {'browser_partial', 'partial'} or result.get('issues') or result.get('unverified_count')
            or result.get('coverage') == 'partial' or result.get('complete') is False
            or 'network_api_error' in accounts):
        return 'partial'
    if (code in {'browser_verified', 'checked', 'no_changes', 'real_monitor_ok'}
            or (accounts and set(accounts) == {'real_monitor_ok'})
            or result.get('complete') is True):
        changes = result.get('newly_qualified', result.get('new_count'))
        return ('no_changes' if not result.get('baseline') and
                (code == 'no_changes' or changes == 0 or changes == [])
                else 'checked')
    return 'failed'


def record_monitor(data_root, result, *, source='manual', finished_at=None, started_at=None):
    """Record a real check; callers must not use this for a cached comparison."""
    if source not in {'manual', 'scheduled'}:
        raise ValueError('Invalid monitor source')
    path = Path(data_root) / 'scheduler' / f'{source}-monitor.json'
    prior = _read(path)
    at = finished_at or datetime.now(timezone.utc).isoformat()
    started = started_at or at
    status = classify_monitor(result)
    # Keep prior success even after multiple partial or blocked checks.
    success = at if status in {'checked', 'no_changes'} else prior.get('last_success_at')
    record = {'status': status, 'source': source, 'started_at': started,
              'finished_at': at, 'last_success_at': success,
              'next_step': STEPS[status],
              'alert': {'code': status, 'message': STEPS[status], 'delivery': 'local_record_only'}
              if status in _ATTENTION else None}
    _write(path, record)
    return record


def _task_action_matches(actions, worker, workspace):
    # Only attest automatic operation for a direct action targeting this install and workspace.
    def winpath(value):
        return str(PureWindowsPath(value)).casefold()
    expected_worker = winpath(worker)
    expected_workspace = winpath(workspace)
    default_workspace = winpath(Path.home() / '.collect-douyin')
    for action in actions:
        if not isinstance(action, dict):
            continue
        executable = PureWindowsPath(str(action.get('exe') or '')).name.casefold()
        if not re.fullmatch(r'(?:py|python(?:w|[0-9.]+)?)(?:\.exe)?', executable):
            continue
        arguments = str(action.get('args') or '')
        values = [a or b for a, b in re.findall(r'"([^"]*)"|([^\s"]+)', arguments)]
        if not values or winpath(values[0]) != expected_worker:
            continue
        matched = next((values[i + 1] for i, val in enumerate(values[:-1])
                        if val == '--workspace'), None)
        if (winpath(matched) if matched else default_workspace) == expected_workspace:
            return True
    return False


def windows_schedule(task_name, worker, workspace):
    if os.name != 'nt':
        return None
    # Task name is data, not part of the PowerShell program. No task is created or changed.
    query = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$tasks=@(Get-ScheduledTask -TaskName ([WildcardPattern]::Escape($env:COLLECT_MONITOR_TASK)) -ErrorAction SilentlyContinue)
if ($tasks.Count -eq 0) { '{"exists":false}'; exit }
if ($tasks.Count -ne 1) { '{"exists":true,"ambiguous":true}'; exit }
$t=$tasks[0]
$i=Get-ScheduledTaskInfo -InputObject $t
$next=$i.NextRunTime
$prior=$null
$daily=@($t.Triggers | Where-Object { $_.Enabled -and $_.CimClass.CimClassName -eq 'MSFT_TaskDailyTrigger' })
if ($next.Year -gt 2000 -and @($t.Triggers).Count -eq 1 -and $daily.Count -eq 1 -and $daily[0].DaysInterval -ge 1) {
    $candidate=$next.AddDays(-[int]$daily[0].DaysInterval)
    if ($daily[0].StartBoundary -and $candidate -ge ([datetime]$daily[0].StartBoundary)) { $prior=$candidate.ToUniversalTime().ToString('o') }
}
@{exists=$true;enabled=[bool]$t.Settings.Enabled;state=[string]$t.State;
  next_run_at=$(if($next.Year -gt 2000){$next.ToUniversalTime().ToString('o')});
  expected_previous_at=$prior;
  last_run_at=$(if($i.LastRunTime.Year -gt 2000){$i.LastRunTime.ToUniversalTime().ToString('o')});
  actions=@($t.Actions | ForEach-Object { @{exe=$_.Execute;args=$_.Arguments} })} | ConvertTo-Json -Compress -Depth 4
"""
    try:
        result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', query],
                                env={**os.environ, 'COLLECT_MONITOR_TASK': task_name},
                                capture_output=True, text=True, encoding='utf8',
                                errors='replace', timeout=15, check=True)
        evidence = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if not isinstance(evidence, dict):
        return None
    evidence['action_matches'] = _task_action_matches(evidence.get('actions', []), worker, workspace)
    evidence.pop('actions', None)
    return evidence


def read_status(workspace, *, task_name=None, probe=windows_schedule, at=None):
    workspace = Path(workspace).expanduser().resolve()
    config = _read(workspace / 'config.json')
    root = (workspace / config.get('data_dir', 'data')).resolve()
    schedule = config.get('schedule')
    if not isinstance(schedule, dict):
        schedule = {}
    requested = task_name or schedule.get('task_name') or 'DouyinViralCollect'
    declared = schedule.get('enabled') is True or bool(task_name)
    worker = Path(__file__).resolve().parents[2] / 'scripts' / 'scheduled-run.py'
    evidence = probe(requested, worker, workspace) or {}
    candidate_next = _when(evidence.get('next_run_at'))
    verified = bool(evidence.get('exists') and evidence.get('enabled')
                    and evidence.get('action_matches') and candidate_next)
    mode = ('automatic_verified' if verified else 'configured_unverified'
            if declared or evidence.get('exists') else 'manual')

    destination = root / 'scheduler'
    manual = _read(destination / 'manual-monitor.json')
    scheduled = _read(destination / 'scheduled-monitor.json')
    if not scheduled:
        old = _read(destination / 'last-run.json')
        if old.get('finished_at') and isinstance(old.get('result'), dict) and 'monitor' in old['result']:
            state = classify_monitor(old['result']['monitor'])
            scheduled = {'status': state, 'source': 'scheduled', 'finished_at': old['finished_at'],
                         'started_at': old.get('started_at', old['finished_at']),
                         'last_success_at': old['finished_at'] if state in {'checked', 'no_changes'} else None}
    records = [r for r in [manual, scheduled] if _when(r.get('finished_at'))]
    latest = max(records, key=lambda r: _when(r['finished_at']), default={})
    last_success = max((r['last_success_at'] for r in records if _when(r.get('last_success_at'))),
                       key=_when, default=None)
    status = latest.get('status', 'never_checked')
    if status not in STEPS:
        status = 'never_checked'
    current = at or datetime.now(timezone.utc)
    grace = timedelta(minutes=20)
    expected_previous = _when(evidence.get('expected_previous_at'))
    last_worker_started = _when(scheduled.get('started_at'))
    scheduler_last = _when(evidence.get('last_run_at'))
    if verified and status not in _ATTENTION and (
            current > candidate_next + grace
            or (expected_previous and current > expected_previous + grace
                and (not last_worker_started or last_worker_started < expected_previous - grace)
                and (not scheduler_last or scheduler_last < expected_previous - grace))):
        status = 'missed'
    alert = ({'code': status, 'message': STEPS[status], 'delivery': 'local_record_only'}
             if status in _ATTENTION else None)
    return {'mode': mode, 'status': status, 'last_success_at': last_success,
            'last_attempt_at': latest.get('finished_at'), 'last_source': latest.get('source'),
            'last_scheduled_attempt_at': scheduled.get('finished_at'),
            'last_scheduled_status': scheduled.get('status'),
            'next_run_at': candidate_next.isoformat() if verified else None,
            'next_step': STEPS[status], 'alert': alert, 'schedule_verified': verified,
            'schedule_next_step': '计划已配置但未核实：到 Windows 任务计划程序检查对应任务及其下次运行时间。'
            if mode == 'configured_unverified' else None}
