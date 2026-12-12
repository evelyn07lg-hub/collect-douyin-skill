"""Run Collect's opt-in playback transcription locally."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from douyin_viral_collector.playback_transcript import main
try:
    print(json.dumps({'ok':True,'result':main()},ensure_ascii=False))
except (ValueError,OSError,ImportError) as err:
    print(json.dumps({'ok':False,'error':str(err)},ensure_ascii=False))
    raise SystemExit(2)
