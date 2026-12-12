"""Opt-in, read-only adapter to a separately installed official Douyin CLI."""
import json
import subprocess
import re
from pathlib import Path

def parse_response(payload, vid):
    """Accept only the official text field in a successful, supported response."""
    if not isinstance(payload,dict) or payload.get('ok') is not True:
        return None
    obj=payload.get('data')
    for _ in range(4):
        if not isinstance(obj,dict):
            break
        if (obj.get('err_no') not in (None,0,'0') or
                obj.get('error_code') not in (None,0,'0')):
            return None
        echoed=obj.get('item_id',obj.get('video_id'))
        if echoed is not None and str(echoed)!=vid:
            return None
        text=obj.get('high_quality_text')
        if isinstance(text,str) and text.strip():
            return text.strip()
        obj=obj.get('data')
    return None

def get(executable, vid, owned_ids):
    if vid not in owned_ids or not re.fullmatch(r'\d{10,19}',vid):
        return None,'未允许对这条作品使用官方 CLI。'
    path=Path(executable)
    if not path.is_file() or path.name.lower() not in ('douyin-open-cli','douyin-open-cli.exe'):
        return None,'未找到单独安装的官方 CLI。'
    try:
        done=subprocess.run([str(path.resolve()),'video','text','--video-id',vid,'--output','json'],
                            capture_output=True,timeout=35,check=False)
        payload=json.loads(done.stdout)
        text=parse_response(payload,vid) if done.returncode==0 else None
        return text,(None if text else '官方 CLI 没返回可校验的作品文本；不自动重试。')
    except (subprocess.SubprocessError,ValueError,OSError):
        return None,'无法读取官方文本；未自动登录或重试。'
