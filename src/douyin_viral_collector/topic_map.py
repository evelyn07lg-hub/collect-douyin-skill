"""Build a scoped topic map from reviewed observations, not live network data."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import re
from urllib.parse import quote, urlparse

from .creator_intelligence import normalize, platform_of, post_identity


def _date(value):
    if not isinstance(value, str):
        return None
    try:
        if len(value) == 10:
            return date.fromisoformat(value)
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return parsed.date() if parsed.tzinfo is not None else None
    except ValueError:
        return None


def _text(value):
    return ' '.join(value.split()) if isinstance(value, str) else ''


def _matches(value, aliases):
    for alias in aliases:
        # Avoid treating IP as part of unrelated English words.
        term = (r'(?<![A-Za-z0-9])' + re.escape(alias) + r'(?![A-Za-z0-9])'
                if alias.isascii() else re.escape(alias))
        match = re.search(term, value, flags=re.IGNORECASE)
        if match:
            return value[max(0, match.start() - 28):match.end() + 36]
    return None


def _profile_key(url):
    parsed = urlparse(url)
    return (platform_of(url), parsed.hostname.lower().removeprefix('www.').removeprefix('m.'),
            parsed.path.rstrip('/'))


def _entries(value, label, maximum):
    if not isinstance(value, list) or len(value) > maximum:
        raise ValueError(f'{label} must be a list with at most {maximum} entries')
    return value


def build_topic_map(payload):
    if not isinstance(payload, dict):
        raise ValueError('Expected a topic map object')
    platform = _text(payload.get('platform'))
    end = _date(payload.get('as_of'))
    days = payload.get('days', 30)
    if not platform or end is None or type(days) is not int or not 1 <= days <= 180:
        raise ValueError('Specify platform, ISO as_of and 1–180 days')
    start = end - timedelta(days=days - 1)
    documents = {}
    for row in _entries(payload.get('observations'), 'observations', 200):
        doc = normalize(row)
        if doc['profile']['platform'] != platform:
            raise ValueError('Use only observations from the selected platform')
        # Pick latest eligible snapshot of each creator, never mix observations
        # after the analysis date into a historical map.
        key = _profile_key(doc['profile']['url'])
        if _date(row.get('observed_at')) <= end and (
                key not in documents or doc['observed_at'] > documents[key]['observed_at']):
            documents[key] = doc

    posts, unknown_dates, outside, duplicates = {}, 0, 0, 0
    for doc in sorted(documents.values(), key=lambda d: d['profile']['url']):
        creator = doc['profile']['url']
        for post in doc['posts']:
            day = _date(post.get('published_at'))
            if day is None:
                unknown_dates += 1
                continue
            if not start <= day <= end:
                outside += 1
                continue
            reviewed = (post.get('transcript') if post['transcript_reviewed'] is True
                        and post.get('media_type') == 'video' else None)
            if post.get('media_type') in ('image', 'text'):
                reviewed = post.get('caption')
            body = _text(reviewed)
            key = post_identity(post['url'])
            record = {'url': post['url'], 'creator': creator, 'title': _text(post.get('title')),
                      'published': day.isoformat(), 'body': body}
            if key in posts:
                duplicates += 1
            if key not in posts or (body and not posts[key]['body']):
                posts[key] = record

    body_count = sum(bool(p['body']) for p in posts.values())
    body_creators = len({p['creator'] for p in posts.values() if p['body']})
    sufficient = body_count >= 6 and body_creators >= 3 and body_count * 3 >= len(posts) * 2
    scope = {'platform': platform, 'from_date': start.isoformat(), 'to_date': end.isoformat(),
             'creator_count': len(documents), 'post_count': len(posts), 'body_count': body_count,
             'body_creators': body_creators, 'unknown_dates': unknown_dates, 'outside_window': outside,
             'duplicate_posts': duplicates, 'partial_profiles': sum(d['coverage'] != 'complete' for d in documents.values()),
             'observations': [{'profile': d['profile']['url'], 'observed_at': d['observed_at'],
                               'coverage': d['coverage']} for d in documents.values()]}

    results, labels = [], set()
    for topic in _entries(payload.get('topics'), 'topics', 30):
        if not isinstance(topic, dict):
            raise ValueError('Each topic must be an object')
        label = _text(topic.get('name'))
        aliases = list(dict.fromkeys(_text(a) for a in
                                     _entries(topic.get('aliases', []), 'aliases', 12)))
        aliases = [a for a in [label, *aliases] if a]
        if not label or label.casefold() in labels or any(len(t) > 80 for t in aliases):
            raise ValueError('Topic names must be unique and keywords no more than 80 characters')
        labels.add(label.casefold())
        hits, titles = [], []
        for post in posts.values():
            body_hit = _matches(post['body'], aliases)
            title_hit = _matches(post['title'], aliases)
            if body_hit or title_hit:
                item = {k: v for k, v in post.items() if k != 'body'}
                item['excerpt'] = body_hit or title_hit
                (hits if body_hit else titles).append(item)

        questions = []
        question_keys = set()
        for question in _entries(topic.get('questions', []), 'questions', 12):
            if not isinstance(question, dict):
                raise ValueError('Each question must be an object')
            q = _text(question.get('text'))
            url = _text(question.get('source_url'))
            if q and url and platform_of(url) != platform:
                raise ValueError('Audience question evidence must be from the selected platform')
            if not q or not url or (q.casefold(), url) in question_keys:
                continue
            question_keys.add((q.casefold(), url))
            questions.append({'text': q[:250], 'source_url': url,
                              'source_type': 'provided_question_not_independently_verified'})

        authors = len({h['creator'] for h in hits})
        if authors >= 2:
            status = 'repeated_in_sample'
        elif hits or titles:
            status = 'existing_evidence_review_needed'
        elif not sufficient:
            status = 'insufficient_sample'
        elif questions:
            status = 'gap_candidate'
        else:
            status = 'no_demand_evidence'
        results.append({'topic': label, 'status': status, 'body_matches': len(hits),
                        'body_creators': authors, 'title_only_matches': len(titles),
                        'sources': hits[:6], 'title_leads': titles[:3], 'questions': questions[:5]})

    return {'scope': scope, 'sample_meets_review_floor': sufficient, 'topics': results,
            'notice': '仅对所提供同平台样本作关键词归类。空位候选不等于没人做或验证了需求；需读原文并核查问法和同义表达。'}


LABELS = {'repeated_in_sample': '样本里多号反复讲',
          'existing_evidence_review_needed': '已有相关线索，先看原作',
          'gap_candidate': '空位候选，可做小测试',
          'insufficient_sample': '样本不足，不判空位',
          'no_demand_evidence': '暂缺问题来源，不判空位'}


def _literal(value):
    return re.sub(r'([\\`*_{}\[\]()<>#+.!|])', r'\\\1', _text(value))


def _link(url):
    return '<' + quote(url, safe=":/?#[]@!$&'()*+,;=%") + '>'


def to_markdown(result):
    s = result['scope']
    lines = ['# 选题空位地图', '',
             f"平台：{_literal(s['platform'])}｜{s['from_date']} 至 {s['to_date']}｜"
             f"{s['creator_count']} 个账号、{s['post_count']} 条去重作品、{s['body_count']} 条有可比较正文。",
             f"部分覆盖 {s['partial_profiles']} 个账号；待核发布日期 {s['unknown_dates']} 条。", '',
             result['notice'], '',
             '| 选题 | 观察结果 | 正文涉及账号 | 标题线索 | 问题线索 |',
             '| --- | --- | ---: | ---: | ---: |']
    for row in result['topics']:
        lines.append(f"| {_literal(row['topic'])} | {LABELS[row['status']]} | {row['body_creators']} | "
                     f"{row['title_only_matches']} | {len(row['questions'])} |")
    for row in result['topics']:
        lines += ['', f"## {_literal(row['topic'])}"]
        for key, prefix in [('sources', '正文'), ('title_leads', '仅标题')]:
            for item in row[key]:
                lines.append(f"- {prefix}：{_literal(item['excerpt'])}（{item['published']}；来源：{_link(item['url'])}）")
        for q in row['questions']:
            lines.append(f"- 用户提供的问题：{_literal(q['text'])}（来源：{_link(q['source_url'])}）")
    return '\n'.join(lines) + '\n'
