"""Refresh media for explicit Douyin selections only; no home-page navigation."""
import json


def fetch_selected(service, rows):
    from .browser import BrowserBlocked, BrowserCollector, browser_options
    from .media import media_paths

    if (service.config['mode'] != 'browser'
            or not service.config.get('media_sources', {}).get('authorized_player_download')):
        return {'status': 'not_configured', 'next_step': '为选中的作品绑定有权使用的本地原片。'}
    works = []
    for row in rows:
        work = json.loads(row['payload'])
        if work.get('content_mode') == 'published_copy' or work.get('type') != 'video':
            continue
        if work.get('detail_verified') and not media_paths(work, service.root):
            works.append(work)
    if not works:
        return {'status': 'not_needed', 'opened': 0}

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {'status': 'unavailable', 'opened': 0,
                'next_step': '浏览器依赖缺失，或直接绑定本地原片。'}
    collector = BrowserCollector(service)
    opened, errors = 0, []
    directory, channel = browser_options(service.config, service.root)
    with sync_playwright() as p:
        try:
            context = p.chromium.launch_persistent_context(directory, channel=channel,
                                                          headless=False, locale='zh-CN')
        except Exception:
            return {'status': 'unavailable', 'opened': 0,
                    'next_step': '检查浏览器是否可用，关闭正在占用该会话的窗口，或绑定本地原片。'}
        try:
            for work in works:
                page = context.new_page()
                opened += 1
                try:
                    refreshed = collector.detail(page, work)
                    service.ingest([refreshed], 'browser')
                except BrowserBlocked as exc:
                    from .monitor_status import classify_monitor, STEPS
                    state = classify_monitor({'monitor':'browser_action_required', 'blocked':str(exc)})
                    return {'status': state, 'opened': opened, 'next_step': STEPS[state]}
                except Exception as exc:
                    from .worklist import work_ref
                    errors.append({'work_ref': work_ref(work['account_id'], work['id']),
                                   'error_type': type(exc).__name__})
                finally:
                    page.close()
        finally:
            context.close()
    return {'status': 'partial' if errors else 'checked', 'opened': opened, 'errors': errors,
            'next_step': '如果单条仍缺素材，可为该条绑定本地原片。'}
