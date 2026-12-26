from __future__ import annotations

import argparse
import time
from datetime import datetime

from config import BASE_DIR, WEEKLY_DAY, WEEKLY_TIME
from pipeline import run_weekly_pipeline

DAY_MAP = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def print_task_scheduler_guide() -> None:
    bat_path = BASE_DIR / "run_weekly.bat"
    print("=== Windows 작업 스케줄러 등록 예시 (PowerShell) ===")
    print(
        f'schtasks /Create /SC WEEKLY /D MON /TN "WeeklyAIDashboardCurator" '
        f'/TR "\\"{bat_path}\\"" /ST {WEEKLY_TIME} /F'
    )
    print("\n수동 1회 즉시 실행:")
    print("  python scheduler.py --run-now")


def run_daemon() -> None:
    target_weekday = DAY_MAP.get(WEEKLY_DAY, 0)
    hour_str, min_str = WEEKLY_TIME.split(":")
    target_h, target_m = int(hour_str), int(min_str)
    last_run_date = ""
    print(f"[Scheduler] 주간 자동 실행 대기 중: 매주 {WEEKLY_DAY.upper()} {WEEKLY_TIME}")
    while True:
        now = datetime.now()
        today_key = now.strftime("%Y-%m-%d")
        if (
            now.weekday() == target_weekday
            and now.hour == target_h
            and now.minute == target_m
            and last_run_date != today_key
        ):
            print(f"[Scheduler] 정기 실행 시작 ({now.isoformat()})")
            run_weekly_pipeline()
            last_run_date = today_key
        time.sleep(30)


def main() -> None:
    parser = argparse.ArgumentParser(description="주간 AI 대시보드/에이전트 크롤링 스케줄러")
    parser.add_argument("--run-now", action="store_true", help="즉시 1회 크롤링·심사 파이프라인 실행")
    parser.add_argument("--daemon", action="store_true", help="주간 정기 실행 데몬 시작")
    parser.add_argument("--print-task", action="store_true", help="Windows 작업 스케줄러 등록 명령 출력")
    args = parser.parse_args()

    if args.print_task:
        print_task_scheduler_guide()
    elif args.daemon:
        run_daemon()
    else:
        result = run_weekly_pipeline()
        print("실행 결과:", result)


if __name__ == "__main__":
    main()
