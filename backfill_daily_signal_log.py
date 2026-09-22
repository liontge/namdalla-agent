"""
daily_signal_log 특정 날짜 소급 등록
─────────────────────────────────────────────
investor_trend / bigmoney_log 원본 데이터는 정상 수집됐는데,
daily_signal_log 저장 단계만 실패해서 특정 날짜가 비어있을 때 사용.
(예: 컬럼 추가 전 저장 실패 등 — 원본 데이터 자체가 없는 날짜는 복구 불가)

insight.py / bigmoney.py의 계산 로직을 그대로 재사용해서, 지정한 날짜를
"그날 기준 latest"로 놓고 재계산한 뒤 daily_signal_log에 저장한다.

⚠️ 이 스크립트는 키움 OpenAPI를 쓰지 않습니다 (Supabase 데이터만 읽음).
   원본 데이터 자체가 없다면 backfill_investor_trend.py를 먼저 실행하세요.

실행: python backfill_daily_signal_log.py 20260727 20260728 20260729
"""
import sys
import pandas as pd

from insight import load_trend_data, compute_metrics, extract_signals, compute_pension_1day
from bigmoney import load_bigmoney_data, compute_bigmoney_trend, extract_bigmoney_signals
from daily_log import save_daily_signal_log


def _pension_signals_for_date(df: pd.DataFrame, target_date: int) -> dict:
    d = df[df["날짜"] <= target_date]
    if d.empty or d["날짜"].max() != target_date:
        raise ValueError(f"investor_trend에 {target_date} 데이터 없음")

    g, _day_from, day_to = compute_metrics(d)
    signals = extract_signals(g)
    signals["pension_1day"] = compute_pension_1day(d)
    signals["day_to"] = day_to
    return signals


def _bigmoney_signals_for_date(df: pd.DataFrame, target_date: int) -> dict:
    d = df[df["날짜"] <= target_date]
    if d.empty or d["날짜"].max() != target_date:
        raise ValueError(f"bigmoney_log에 {target_date} 데이터 없음")

    g, _period_label = compute_bigmoney_trend(d)
    return extract_bigmoney_signals(g)


def backfill(dates: list):
    trend_df = load_trend_data()
    bigmoney_df = load_bigmoney_data()

    for target_date in dates:
        print(f"\n📅 {target_date} 소급 등록 시작...")

        pension_signals = None
        try:
            pension_signals = _pension_signals_for_date(trend_df, target_date)
        except Exception as e:
            print(f"❌ {target_date} 연기금/수급 계산 실패: {e}")
            continue  # 수급 데이터 자체가 없으면 이 날짜는 통째로 스킵

        bigmoney_signals = {"top_buy": pd.DataFrame(), "top_sell": pd.DataFrame()}
        try:
            bigmoney_signals = _bigmoney_signals_for_date(bigmoney_df, target_date)
        except Exception as e:
            print(f"⚠️ {target_date} 큰손 데이터 없음(스킵, 수급 데이터는 저장 진행): {e}")

        try:
            save_daily_signal_log(pension_signals, bigmoney_signals)
            print(f"✅ {target_date} 등록 완료")
        except Exception as e:
            print(f"❌ {target_date} 저장 실패: {e}")


if __name__ == "__main__":
    dates = [int(a) for a in sys.argv[1:]]
    if not dates:
        dates = [20260727, 20260728, 20260729]
    backfill(dates)
