"""
연기금/외국인 추종매매 로거 — 장중 잠정 투자자 데이터 기반 (로그 전용, 실매매 없음)
─────────────────────────────────────────────────────────
전략:
  1) 어제자 code_YYYYMMDD.txt 종목만 대상으로 스캔 (전 종목 X)
  2) 하루 5번(09:30/10:00/11:30/13:30/14:30 각 +3분)에 opt10063 조회
     (연기금 1번 + 외국인 1번 = 전체 시장 종목 한꺼번에 수신, 종목별 반복 호출 안 함)
  3) Supabase investor_trend의 최근 N일 누적 추세와 비교:
     - 연기금: 최근 계속 매도(-) 였는데 오늘 잠정 대량매수(+) → 추종매수 신호
     - 외국인: 최근 계속 매수(+) 였는데 오늘 잠정 대량매도(-) → 추종매도 신호
  4) 신호 발생 종목만 opt10004 호가잔량으로 Bullish/Bearish 확인
  5) 콘솔 + follow_trade_log_YYYYMMDD.txt 기록 (실주문 없음)
  6) 마지막 세션(14:33) 이후 슬랙으로 그날 신호 요약 전송

⚠️ 사모펀드는 이 스크립트에 없습니다 — opt10063/opt10064 둘 다
   장중 잠정 데이터에 사모펀드 항목을 제공하지 않습니다 (KRX 원본 데이터 한계).

실행: python follow_trade.py   (장중에만 의미 있음 — 장외엔 대기만 함)
"""
import os
import sys
import time
import traceback
from datetime import datetime, date

from PyQt5.QtWidgets import QApplication
from telegram_notify import send_telegram

import db
import json
from intraday_kiwoom import IntradayKiwoom
from market_calendar import is_market_open

# ── 파라미터 (필요시 조정) ──────────────────────────
TREND_LOOKBACK_DAYS = 5              # 기존 investor_trend에서 "직전 추세" 볼 기간
REVERSAL_THRESHOLD_WON = 500_000_000 # 잠정 순매수 "금액"이 이 이상이면 대량으로 간주 (5억원)
OPT10063_UNIT = 1_000_000            # opt10063 금액 필드는 "백만원" 단위로 옴

kiwoom: IntradayKiwoom | None = None

def _ma_deviation(code: str, current_price: int) -> dict:
    """Supabase investor_trend의 과거 종가로 5일선/20일선 이격도 계산
    (오늘 현재가 ÷ 이동평균 × 100, 100 초과면 이평선 위)"""
    rows = [r for r in db.fetch_investor_trend() if r["code"] == code]
    rows = sorted(rows, key=lambda r: r["date"])
    closes = [r["close"] for r in rows if r["close"] > 0]

    result = {"ma5": None, "ma20": None, "dev5": None, "dev20": None}
    if len(closes) >= 5:
        ma5 = sum(closes[-5:]) / 5
        result["ma5"], result["dev5"] = ma5, round(current_price / ma5 * 100, 1)
    if len(closes) >= 20:
        ma20 = sum(closes[-20:]) / 20
        result["ma20"], result["dev20"] = ma20, round(current_price / ma20 * 100, 1)
    return result
    
def _yesterday_code_file() -> str | None:
    """가장 최근 날짜의 code_YYYYMMDD.txt를 찾는다 (오늘 날짜 파일은 제외)"""
    today_name = datetime.now().strftime("code_%Y%m%d.txt")
    candidates = sorted(
        f for f in os.listdir(".")
        if f.startswith("code_") and f.endswith(".txt") and f != today_name
    )
    return candidates[-1] if candidates else None


def _load_watch_codes() -> dict:
    """{종목코드: 종목명} 딕셔너리로 반환"""
    fname = _yesterday_code_file()
    if not fname:
        print("⚠️ code_*.txt 파일을 찾을 수 없습니다")
        return {}
    print(f"📂 종목 리스트 사용: {fname}")
    codes = {}
    with open(fname, "r", encoding="cp949") as f:
        for line in f:
            parts = line.strip().split(",")
            if len(parts) >= 2:
                codes[parts[0].strip()] = parts[1].strip()
    return codes


def _prior_trend_won(code: str) -> dict:
    """Supabase investor_trend 최근 N일 누적 순매수를 금액(원)으로 환산 (종가 반영)"""
    rows = [r for r in db.fetch_investor_trend() if r["code"] == code]
    rows = sorted(rows, key=lambda r: r["date"])[-TREND_LOOKBACK_DAYS:]
    if not rows:
        return {"foreigner_won": 0, "pension_won": 0, "trust_won": 0}
    return {
        "foreigner_won": sum(r["foreigner"] * r["close"] for r in rows),
        "pension_won": sum(r["pension"] * r["close"] for r in rows),
        "trust_won": sum(r["trust"] * r["close"] for r in rows),
    }


def _is_market_hours() -> bool:
    now = datetime.now()
    if not is_market_open(now.date()):
        return False
    open_t = now.replace(hour=9, minute=0, second=0, microsecond=0)
    close_t = now.replace(hour=15, minute=30, second=0, microsecond=0)
    return open_t <= now <= close_t

def _log_error(where: str):
    """작업 스케줄러로 돌 때는 콘솔 출력이 사라지므로, 오류는 파일에도 남긴다"""
    with open("error_log.txt", "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {where}\n{traceback.format_exc()}\n")

def collect_session(session_label: str):
    if not _is_market_hours():
        print(f"⏸️ 장외 시간 — {session_label} 세션 스킵")
        return

    print(f"\n{'='*50}\n📡 [{session_label}] 잠정 투자자 수집 시작 — {datetime.now()}\n{'='*50}")
    watch = _load_watch_codes()
    if not watch:
        send_telegram(f"⚠️ [{session_label}] 종목 리스트 없음 — 수집 스킵됨")
        return

    # 전체 시장 데이터 한 번씩만 받아옴 (연기금/투신/외국인)
    pension_all = kiwoom.get_intraday_investor_all("pension")
    trust_all = kiwoom.get_intraday_investor_all("trust")
    foreigner_all = kiwoom.get_intraday_investor_all("foreigner")
    print(f"   → 연기금 {len(pension_all)}종목, 투신 {len(trust_all)}종목, "
          f"외국인 {len(foreigner_all)}종목 수신")

    if len(pension_all) == 0 and len(trust_all) == 0 and len(foreigner_all) == 0:
        send_telegram(f"⚠️ [{session_label}] opt10063 응답 0건 — 휴장일이거나 TR 실패 가능성")
        return

    # ① 연기금 순매수 / 외국인 순매도 목록 (관심종목 내)
    buyers, sellers = [], []
    for code, name in watch.items():
        pension_amt = pension_all.get(code, {}).get("금액", 0) * OPT10063_UNIT
        foreigner_amt = foreigner_all.get(code, {}).get("금액", 0) * OPT10063_UNIT
        if pension_amt > 0:
            buyers.append((name, code, pension_amt))
        if foreigner_amt < 0:
            sellers.append((name, code, foreigner_amt))
    buyers.sort(key=lambda x: x[2], reverse=True)
    sellers.sort(key=lambda x: x[2])   # 매도금액이 가장 큰(가장 음수인) 순

    # ② 종목별 신호 계산 — 한 종목에서 오류가 나도 나머지는 계속 진행
    reversal_alerts, errors = [], 0
    for code, name in watch.items():
        try:
            pension_today = pension_all.get(code, {}).get("금액", 0) * OPT10063_UNIT
            trust_today = trust_all.get(code, {}).get("금액", 0) * OPT10063_UNIT
            foreigner_today = foreigner_all.get(code, {}).get("금액", 0) * OPT10063_UNIT
            if pension_today == 0 and trust_today == 0 and foreigner_today == 0:
                continue
            _log_snapshot(session_label, code, name, pension_today, trust_today, foreigner_today)

            prior = _prior_trend_won(code)

            pension_reversal = (prior["pension_won"] < 0
                                and pension_today >= REVERSAL_THRESHOLD_WON)
            trust_reversal = (prior["trust_won"] < 0
                              and trust_today >= REVERSAL_THRESHOLD_WON)
            trust_surge = (prior["trust_won"] >= 0
                           and trust_today >= REVERSAL_THRESHOLD_WON)
            foreigner_reversal = (prior["foreigner_won"] > 0
                                  and foreigner_today <= -REVERSAL_THRESHOLD_WON)

            if not (pension_reversal or trust_reversal or trust_surge or foreigner_reversal):
                continue

            ob = kiwoom.get_order_book_imbalance(code)
            time.sleep(0.3)
            sentiment = ob["sentiment"] if ob else "확인불가"

            current_price = pension_all.get(code, {}).get("현재가", 0) or foreigner_all.get(code, {}).get("현재가", 0)
            ma = _ma_deviation(code, current_price) if current_price else {"dev5": None, "dev20": None}

            if pension_reversal and (trust_reversal or trust_surge):
                action, priority = "🔥 추종매수(연기금+투신 동시)", 1
            elif pension_reversal:
                action, priority = "🔥 추종매수(연기금 반전)", 1
            elif trust_reversal:
                action, priority = "⚠️ 추종매수(투신 반전 — 참고용)", 2
            elif trust_surge:
                action, priority = "⚠️ 추종매수(투신 급증 — 참고용)", 2
            else:
                action, priority = "🔻 추종매도(외국인 반전)", 1

            signal = {
                "session": session_label, "code": code, "name": name,
                "action": action, "priority": priority, "sentiment": sentiment,
                "prior_pension_won": prior["pension_won"], "today_pension_won": pension_today,
                "prior_trust_won": prior["trust_won"], "today_trust_won": trust_today,
                "prior_foreigner_won": prior["foreigner_won"], "today_foreigner_won": foreigner_today,
                "time": datetime.now().strftime("%H:%M:%S"),
                "dev5": ma["dev5"], "dev20": ma["dev20"],
            }
            _log_signal(signal)

            if pension_reversal:
                reversal_alerts.append((pension_today,
                    f"{name}({code}) | {sentiment} | 연기금 {_fmt_won(prior['pension_won'])} → {_fmt_won(pension_today)}"
                    f" | 이격도 {ma['dev5']}% / {ma['dev20']}%"))
        except Exception:
            errors += 1
            _log_error(f"collect_session {session_label} {name}({code})")

    # ③ 세션당 메시지 1건으로 합쳐서 전송 (반전 → 연기금 순매수 → 외국인 순매도 순서)
    max_alert_lines = 25
    blocks = []
    if reversal_alerts:
        reversal_alerts.sort(key=lambda x: x[0], reverse=True)   # 오늘 매수 금액이 큰 순
        lines = [line for _, line in reversal_alerts[:max_alert_lines]]
        if len(reversal_alerts) > max_alert_lines:
            lines.append(f"… 외 {len(reversal_alerts) - max_alert_lines}종목")
        blocks.append(f"🚨 *연기금 반전 매수 감지* ({len(reversal_alerts)}종목)\n" + "\n".join(lines))
    if buyers:
        blocks.append("📈 *연기금 순매수 중* (관심종목 내)\n"
                      + "\n".join(f"> {n}({c}): {_fmt_won(a)}" for n, c, a in buyers[:15]))
    if sellers:
        blocks.append("📉 *외국인 순매도 중* (관심종목 내)\n"
                      + "\n".join(f"> {n}({c}): {_fmt_won(a)}" for n, c, a in sellers[:15]))

    if blocks:
        msg = f"📡 *[{session_label}] 장중 잠정 수급*\n\n" + "\n\n".join(blocks)
        if errors:
            msg += f"\n\n⚠️ 종목 {errors}건은 처리 중 오류로 빠졌습니다"
        send_telegram(msg)
    elif errors:
        send_telegram(f"⚠️ [{session_label}] 종목 {errors}건 처리 중 오류 — 보낼 결과 없음")


def _fmt_won(w: float) -> str:
    eok = w / 1e8
    return f"{eok:+.1f}억"


def _log_signal(signal: dict):
    line = (f"[{signal['time']}] {signal['session']} | {signal['name']}({signal['code']}) | "
           f"{signal['action']} | 매수세/매도세: {signal['sentiment']} | "
           f"연기금(직전{_fmt_won(signal['prior_pension_won'])}/오늘{_fmt_won(signal['today_pension_won'])}) | "
           f"투신(직전{_fmt_won(signal['prior_trust_won'])}/오늘{_fmt_won(signal['today_trust_won'])}) | "
           f"외국인(직전{_fmt_won(signal['prior_foreigner_won'])}/오늘{_fmt_won(signal['today_foreigner_won'])}) | "
           f"이격도(5일{signal['dev5']}% / 20일{signal['dev20']}%)")
    print(f"🔔 {line}")
    fname = f"follow_trade_log_{datetime.now().strftime('%Y%m%d')}.txt"
    with open(fname, "a", encoding="utf-8") as f:
        f.write(line + "\n")
        
    with open(f"follow_signals_{datetime.now().strftime('%Y%m%d')}.jsonl", "a",
              encoding="utf-8") as f:
        f.write(json.dumps(signal, ensure_ascii=False) + "\n")

def _load_today_signals() -> list:
    fname = f"follow_signals_{datetime.now().strftime('%Y%m%d')}.jsonl"
    if not os.path.exists(fname):
        return []
    with open(fname, "r", encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]
        
def send_daily_summary():
    signals = _load_today_signals()
    if not signals:
        text = f"📡 *추종매매 신호 요약 ({date.today()})*\n오늘 발생한 신호가 없습니다."
    else:
        sorted_signals = sorted(signals, key=lambda s: s["priority"])
        lines = [f"📡 *추종매매 신호 요약 ({date.today()})* — 총 {len(signals)}건\n"]
        for s in sorted_signals:
            lines.append(f"> {s['session']} {s['name']} | {s['action']} | {s['sentiment']} | "
                         f"이격도(5일{s['dev5']}%/20일{s['dev20']}%)")
        text = "\n".join(lines)

    send_telegram(text)

    print("🏁 오늘 수집/알림 끝 — 프로세스 종료")
    sys.exit(0)

def _log_snapshot(session, code, name, pension_won, trust_won, foreigner_won):
    """신호 여부와 무관하게 매 세션 전체 스냅샷을 CSV로 남김 (인사이트/복기용)"""
    fname = f"follow_snapshot_{datetime.now().strftime('%Y%m%d')}.csv"
    is_new = not os.path.exists(fname)
    with open(fname, "a", encoding="utf-8") as f:
        if is_new:
            f.write("session,time,code,name,pension_won,trust_won,foreigner_won\n")
        f.write(f"{session},{datetime.now().strftime('%H:%M:%S')},{code},{name},"
               f"{pension_won},{trust_won},{foreigner_won}\n")
               
if __name__ == "__main__":
    from datetime import datetime as _dt

    if not is_market_open():
        print("⏸️ 오늘은 휴장일 — 실행하지 않고 바로 종료")
        sys.exit(0)

    now_hm = _dt.now().strftime("%H:%M")

    app = QApplication(sys.argv)
    print("🔑 키움 OpenAPI 로그인...")
    kiwoom = IntradayKiwoom()
    print("✅ 로그인 성공\n")

    if now_hm == "14:40":
        send_daily_summary()   # 내부에서 sys.exit(0) 호출됨
    else:
        collect_session(session_label=now_hm)
        print("🏁 이번 세션 수집 완료 — 프로세스 종료")
        sys.exit(0)
