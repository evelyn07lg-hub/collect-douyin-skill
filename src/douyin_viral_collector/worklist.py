"""Discovery, durable selection and focused recovery for the local project."""
from datetime import date
import json
import re
from pathlib import Path
from urllib.parse import quote

READY = {'ready_to_archive', 'archived', 'already_present', 'exported_local'}
NEXT_STEP = {
    'discovered': '运行 process --selected 或针对本作品运行 process --work-id。',
    'waiting_media': '补这条作品的原视频，用 bind-media 绑定，再只处理这条。',
    'waiting_subtitles': '检查这条作品是否有清晰的作者字幕和对应画面，再只重试这条。',
    'waiting_review': '核对这一条的口播、专名和字幕，再只重试这条。',
    'failed': '先用 logs 查看失败原因，解决后只重试这条，不用重新扫描。',
    'processing': '上一轮可能中断；在没有其他任务运行时重新处理此条。',
    'duplicate_review': '核对是否已有同一篇稿件，不自动覆盖。',
    'uncertain': '核对已有文档与这条稿件，避免重复追加。',
}


def work_ref(account, work_id):
    return 'work:' + quote(str(account), safe='') + '/' + quote(str(work_id), safe='')


def _day(value):
    from .wps import publication_date
    parsed = re.fullmatch(r'(\d{4})年(\d{1,2})月(\d{1,2})日', publication_date(value))
    return date(*map(int, parsed.groups())) if parsed else None


def date_filter(from_date=None, to_date=None):
    start = date.fromisoformat(from_date) if from_date else None
    end = date.fromisoformat(to_date) if to_date else None
    if start and end and start > end:
        raise ValueError('起始日期不能晚于结束日期。')
    return start, end


def row_item(row):
    work = json.loads(row['payload'])
    status = row['status']
    return {
        'work_ref': work_ref(row['account_id'], row['id']),
        'id': row['id'], 'account_id': row['account_id'],
        'title': work.get('title') or '标题待核实', 'url': work.get('url'),
        'account_name': work.get('account_name'),
        'published_at': work.get('published_at'),
        'media_type': work.get('type', 'video'),
        'likes': row['likes'] if work.get('likes_exact') is not False else None,
        'likes_floor': row['likes'], 'likes_exact': work.get('likes_exact') is not False,
        'likes_display': work.get('likes_display'), 'checked_at': row.get('checked_at'),
        'status': status, 'attempts': row.get('attempts', 0),
        'next_step': '已有正文，可导出；保留原有校订状态。' if status in READY else NEXT_STEP.get(
            status, '先检查这条作品的处理状态。'),
    }


def row_meets_threshold(row, config):
    threshold = config['threshold']
    if 'minimum_likes' in config:
        work = json.loads(row['payload'])
        if work.get('likes_exact') is False:
            from .likes_display import shown_meets
            result = shown_meets(work.get('likes_display'), threshold+1)
            if result is not None:
                return result
    return row['likes'] > threshold


def resolve_rows(service, values):
    rows = service.store.rows('SELECT * FROM works')
    selected = []
    for value in values:
        matches = [r for r in rows if value == work_ref(r['account_id'], r['id'])]
        if not matches:
            matches = [r for r in rows if value == r['id']]
        if len(matches) != 1:
            raise ValueError('找不到唯一作品：' + str(value) + '。请从清单复制 work_ref。')
        if matches[0] not in selected:
            selected.append(matches[0])
    return selected


def selected_rows(service):
    selection = service.store.get('worklist_selection', [])
    if not selection:
        raise ValueError('还没有已选作品；先选几条，或明确选择全部符合条件的作品。')
    return resolve_rows(service, selection)


def view(service):
    criteria = service.store.get('worklist_criteria', {})
    start, end = date_filter(**criteria)
    run = service.store.get('worklist_discovery')
    chosen = set(service.store.get('worklist_selection', []))
    items, pending = [], []
    browsed = service.config.get('public_profiles', [])
    account_scope = ({'douyin-public:' + p['sec_uid'] for p in browsed if p.get('sec_uid')}
                     if service.config.get('mode') == 'browser' and browsed else None)
    for row in service.store.rows('SELECT * FROM works ORDER BY likes DESC, account_id, id'):
        if not row_meets_threshold(row, service.config):
            continue
        if (account_scope is not None and row['account_id'] not in account_scope) or row['status'] == 'baseline_ignored':
            continue
        item = row_item(row)
        item['threshold_basis'] = 'exact' if item['likes_exact'] else 'page_display' if 'minimum_likes' in service.config else 'conservative_range'
        published = _day(item['published_at'])
        if (start or end) and published is None:
            pending.append(dict(item, reason='publication_date_pending'))
            continue
        if (start and published < start) or (end and published > end):
            continue
        item['selected'] = item['work_ref'] in chosen
        items.append(item)
    # A failed or partial scan may still show previously verified local records.
    # Explicitly report that distinction rather than converting it to a zero result.
    last_export = service.store.get('last_word_export')
    last_export = (last_export if isinstance(last_export, dict) and last_export.get('path')
                   and Path(last_export['path']).is_file() else None)
    state = (run or {}).get('status')
    complete = bool((run or {}).get('coverage_complete')) and not pending
    labels = {
        'rate_limited': '抖音显示访问频率受限，已停止本轮。',
        'site_unavailable': '抖音页面返回服务器错误，已停止本轮。',
        'access_denied': '抖音未允许当前会话访问，已停止本轮。',
        'listing_unreadable': '本轮没能读取主页作品列表。',
        'profile_unverified': '本轮尚未核实博主主页。',
        'login_expired': '当前浏览器未登录或登录已失效。',
        'verification_required': '抖音要求先完成页面显示的验证。',
        'not_verified': '本轮未取得可核实的完整作品数据。',
        'partial_scan': '只核实了部分作品，清单未覆盖全部。',
    }
    if complete:
        result_state = 'verified_matches' if items else 'verified_no_matches'
        result_message = '以下作品达到点赞门槛。' if items else '已核验的完整范围内，没有达到本次门槛的作品。'
    else:
        result_state = 'partial_matches' if items else 'inconclusive'
        result_message = labels.get(state, '未完成完整核验。')
        result_message += ('以下是已保存的达标记录，不代表本次全部结果。' if items
                           else '目前不能判断有没有达标作品。')
    return {'criteria': criteria, 'result_state': result_state, 'result_message': result_message,
            'can_report_no_matches': result_state == 'verified_no_matches', 'last_confirmed_export':last_export,
            'pending_status_counts': {s: sum(w['status'] == s for w in items)
                                      for s in NEXT_STEP if any(w['status'] == s for w in items)},
            'minimum_likes': service.config['threshold'] + 1,
            'selected_count': len(chosen), 'eligible_count': len(items), 'works': items,
            'date_pending_count': len(pending), 'date_pending': pending,
            'last_discovery': run, 'asr_started': False}


def select(service, work_ids=None, select_all=False):
    listing = view(service)
    allowed = {w['work_ref'] for w in listing['works']}
    if select_all:
        keys = [w['work_ref'] for w in listing['works']]
    else:
        keys = [work_ref(r['account_id'], r['id']) for r in resolve_rows(service, work_ids or [])]
        if set(keys) - allowed:
            raise ValueError('至少一条作品不在当前达标清单；先核对当前日期和门槛。')
    if not keys:
        raise ValueError('当前没有可选择的已核实作品；先看待核实或补扫提示。')
    service.store.set('worklist_selection', keys)
    return {'selection_saved': True, 'selected_count': len(keys), 'work_refs': keys,
            'next_step': '运行 process --selected，只处理所选作品。不重新扫描主页。'}
