"""Read monitoring health without creating an account or scheduled task."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from douyin_viral_collector.monitor_status import read_status


def main():
    p = argparse.ArgumentParser(description='查看 Collect 实际监控状态（只读）')
    p.add_argument('--workspace', type=Path, default=Path.home() / '.collect-douyin')
    p.add_argument('--task-name', help='在 Windows 任务计划程序注册时用的名称')
    args = p.parse_args()
    print(json.dumps(read_status(args.workspace, task_name=args.task_name), ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
