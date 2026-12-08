"""
남달라 에이전트 — 메인 스케줄러
─────────────────────────────────
21:00  장 마감 데이터 수집 (키움: 종목 갱신 + 투자자 수급) → 수집이 끝나면 리포트 발송

실행: python main.py          (32bit Python, 키움 OpenAPI 설치 필수)
"""
import sys
import time
import traceback
from datetime import datetime

import schedule
from PyQt5.QtWidgets import QApplication

import config
import db
from kiwoom import Kiwoom
from market_calendar import is_market_open
from report import send_morning_report
from archive_logs import archive_old_txt_logs

kiwoom_agent: Kiwoom | None = None

def _log_error(where: str):
    """작업 스케줄러로 돌 때는 콘솔 출력이 사라지므로, 오류는 파일에도 남긴다"""
    with open("error_log.txt", "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {where}\n{traceback.format_exc()}\n")
        
def task_collect_and_report():
    """21:00 수집 → 수집이 끝나면 리포트 발송 → 프로세스 종료"""
    if not is_market_open():
        print(f"⏸️ {datetime.now():%Y-%m-%d} 휴장일 — 수집·리포트 건너뜀")
        sys.exit(0)
    if kiwoom_agent is None:
        print("> Kiwoom 인스턴스 없음 — 수집 불가")
        sys.exit(0)

    requested = 0
    try:
        requested = kiwoom_agent.run_daily() or 0
    except Exception as e:
        print(f"❌ 데이터 수집 오류: {e}")
        _log_error("run_daily")

    # 수집 완료 확인 — 수집한 날짜의 데이터가 요청 종목의 90% 이상 저장됐을 때만 리포트를 보낸다
    saved = 0
    try:
        saved = db.count_trend_rows(int(kiwoom_agent.today))
    except Exception as e:
        print(f"⚠️ 저장 건수 확인 실패: {e}")
        _log_error("count_trend_rows")

    if requested and saved >= requested * 0.9:
        try:
            archive_old_txt_logs()
        except Exception as e:
            print(f"⚠️ 로그 정리 실패: {e}")
        try:
            send_morning_report()
        except Exception as e:
            print(f"❌ 리포트 오류: {e}")
            _log_error("send_morning_report")
    else:
        msg = f"수집 미완료(요청 {requested}건 / 저장 {saved}건) — 리포트 발송 생략"
        print(f"⚠️ {msg}")
        with open("error_log.txt", "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    sys.exit(0)

if __name__ == "__main__":
    app = QApplication(sys.argv)

    print(f"[{datetime.now()}] 🔑 키움 OpenAPI 로그인 시도...")
    try:
        kiwoom_agent = Kiwoom()
        print("✅ 키움 연결 성공")
    except Exception as e:
        print(f"❌ 키움 연결 실패 (32bit 환경 확인): {e}")

    schedule.every().day.at(config.TIME_DATA_COLLECT).do(task_collect_and_report)

    print(f"\n[{datetime.now()}] 🤖 남달라 에이전트 가동")
    print("⚠️ 이 창을 닫지 마세요.\n")

    while True:
        schedule.run_pending()
        app.processEvents()
        time.sleep(1)
