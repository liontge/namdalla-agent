"""
한국 증시 개장일 여부 판단 — 주말 + 공휴일(설날/추석 연휴 포함, 대체공휴일 자동 반영).
kiwoom.py의 저녁 수집과 follow_trade.py의 장중 수집 양쪽에서 공용으로 사용.
"""
from datetime import date
import holidays

_kr_holidays = holidays.KR()


def is_market_open(d: date = None) -> bool:
    d = d or date.today()
    if d.weekday() >= 5:      # 토(5)/일(6)
        return False
    if d in _kr_holidays:     # 설날/추석 연휴, 대체공휴일 등
        return False
    return True