"""
남달라 에이전트 — 메인 스케줄러
─────────────────────────────────
06:00  아침 리포트 (Claude 시황 + 로컬 수급 분석 → 슬랙)
18:32  장 마감 데이터 수집 (키움: 대량체결 + 투자자 수급)

실행: python main.py          (32bit Python, 키움 OpenAPI 설치 필수)
"""
import sys
import time
import traceback
from datetime import datetime

import schedule
from PyQt5.QtWidgets import QApplication

import config
from kiwoom import Kiwoom
from report import send_morning_report
from archive_logs import archive_old_txt_logs

kiwoom_agent: Kiwoom | None = None

def _log_error(where: str):
    """작업 스케줄러로 돌 때는 콘솔 출력이 사라지므로, 오류는 파일에도 남긴다"""
    with open("error_log.txt", "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {where}\n{traceback.format_exc()}\n")
        
def task_collect():
    """장 마감 후 데이터 수집"""
    if kiwoom_agent is None:
        print("> Kiwoom 인스턴스 없음 — 수집 불가")
        return
    try:
        kiwoom_agent.run_daily()
    except Exception as e:
        print(f"❌ 데이터 수집 오류: {e}")
        _log_error("run_daily")


def task_report():
    """아침 리포트 (키움 불필요 — 시트 데이터만 사용)"""
    try:
        archive_old_txt_logs()
    except Exception as e:
        print(f"⚠️ 로그 정리 실패: {e}")
    try:
        send_morning_report()
    except Exception as e:
        print(f"❌ 리포트 오류: {e}")
        _log_error("send_morning_report")
    sys.exit(0)

if __name__ == "__main__":
    app = QApplication(sys.argv)

    print(f"[{datetime.now()}] 🔑 키움 OpenAPI 로그인 시도...")
    try:
        kiwoom_agent = Kiwoom()
        print("✅ 키움 연결 성공")
    except Exception as e:
        print(f"❌ 키움 연결 실패 (32bit 환경 확인): {e}")

    schedule.every().day.at(config.TIME_MORNING_REPORT).do(task_report)
    schedule.every().day.at(config.TIME_DATA_COLLECT).do(task_collect)

    print(f"\n[{datetime.now()}] 🤖 남달라 에이전트 가동")
    print("⚠️ 이 창을 닫지 마세요.\n")

    while True:
        schedule.run_pending()
        app.processEvents()
        time.sleep(1)
