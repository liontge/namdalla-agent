"""
daily_signal_log 누적 데이터로 추이 분석
─────────────────────────────────────────────
쌓인 일별 TOP5 스냅샷에서:
  1. 등장 빈도 — 최근 N일 중 몇 번이나 TOP5에 들었는지 (꾸준함)
  2. 신규 진입 — 어제 없었는데 오늘 처음 등장
  3. 이탈       — 어제 있었는데 오늘 빠짐

실행: python trend.py                 # 최근 10일
      python trend.py --days 20       # 기간 조정
"""
import sys
from collections import Counter

import db

CATEGORIES = {
    "pension_buy_1d": "연기금 1일 순매수",
    "pension_sell_1d": "연기금 1일 순매도",
    "pension_buy_5d": "연기금 5일 순매수",
    "pension_sell_5d": "연기금 5일 순매도",
    "bigmoney_buy": "큰손 집중매수",
    "bigmoney_sell": "큰손 집중매도",
}

# (표시 라벨, 최신가 조회 출처) — 출처에 따라 latest_price_map이 다름
# ("pension" → insight.py 종가, "bigmoney" → bigmoney.py 종가)
COMPARISON_CATEGORIES = {
    "pension_buy_5d": ("🏦 연기금 순매수 TOP", "pension"),
    "pension_sell_5d": ("🏦 연기금 순매도 TOP", "pension"),
    "bigmoney_buy": ("💰 큰손 집중매수 TOP", "bigmoney"),
    "bigmoney_sell": ("🚨 큰손 집중매도 TOP", "bigmoney"),
    "triple_bottom": ("🎯 트리플매집 + 바닥권", "pension"),
    "triple_all": ("🐋 트리플매집 전체 TOP10", "pension"),
    "double_bottom": ("🦅 쌍끌이 + 바닥권", "pension"),
    "steady": ("📈 꾸준함 랭킹", "pension"),
    "danger": ("⚠️ 설거지 경보", "pension"),
}


def build_price_comparison(pension_signals: dict, bigmoney_signals: dict,
                            days_ago: int = 5) -> str:
    """daily_signal_log에서 days_ago 거래일 전 스냅샷을 꺼내
    "그때 종목/종가 → 어제 종가"를 각 랭킹 섹션별로 비교해 슬랙 텍스트로 반환.
    (report.py에서 오늘자 save_daily_signal_log 이후에 호출)"""
    rows = db.fetch_daily_signal_log(limit_days=days_ago + 1)

    if len(rows) < days_ago + 1:
        return (f"\n\n📆 *{days_ago}거래일 전 대비 종가 추적*\n"
                f"_(데이터 {len(rows)}/{days_ago + 1}거래일 누적 중 — "
                f"{days_ago}거래일치가 더 쌓이면 비교가 시작됩니다)_\n")

    rows = sorted(rows, key=lambda r: r["date"])
    old_row = rows[0]

    price_maps = {
        "pension": pension_signals.get("latest_price_map", {}),
        "bigmoney": bigmoney_signals.get("latest_price_map", {}),
    }

    t = f"\n\n📆 *{days_ago}거래일 전({old_row['date']}) 대비 종가 추적*\n"
    any_data = False

    for key, (label, src) in COMPARISON_CATEGORIES.items():
        items = old_row.get(key) or []
        if not items:
            continue
        pmap = price_maps.get(src, {})
        lines = []
        for item in items:
            name = item.get("name")
            price_then = item.get("price")
            price_now = pmap.get(name)
            if not price_then or price_now is None:
                lines.append(f"> · {name}: {price_then or '?'}원 → 확인 불가 (상장폐지/데이터 없음)")
                continue
            pct = (price_now - price_then) / price_then * 100
            lines.append(f"> · {name}: {price_then:,.0f}원 → {price_now:,.0f}원 ({pct:+.1f}%)")
        if lines:
            any_data = True
            t += f"\n*{label}*\n" + "\n".join(lines) + "\n"

    if not any_data:
        t += "_비교 가능한 데이터 없음_\n"
    return t


def analyze_trend(days: int = 10):
    rows = db.fetch_daily_signal_log(limit_days=days)
    if not rows:
        print("⚠️ daily_signal_log에 데이터가 없습니다")
        return
    rows = sorted(rows, key=lambda r: r["date"])  # 오래된 순 정렬

    print(f"{'='*60}\n분석 구간: {rows[0]['date']} ~ {rows[-1]['date']} ({len(rows)}일)\n{'='*60}")

    for key, label in CATEGORIES.items():
        print(f"\n📊 [{label}]")

        # 1) 등장 빈도
        counter = Counter()
        for r in rows:
            for item in (r.get(key) or []):
                counter[item["name"]] += 1

        top_freq = counter.most_common(8)
        if top_freq:
            print("  꾸준함 랭킹:", ", ".join(f"{n}({c}회)" for n, c in top_freq))

        # 2) 신규진입 / 이탈 (마지막 두 날짜 비교)
        if len(rows) >= 2:
            today_names = {item["name"] for item in (rows[-1].get(key) or [])}
            yday_names = {item["name"] for item in (rows[-2].get(key) or [])}
            new_in = today_names - yday_names
            dropped = yday_names - today_names
            if new_in:
                print(f"  🆕 오늘 신규 진입: {', '.join(new_in)}")
            if dropped:
                print(f"  📤 오늘 이탈: {', '.join(dropped)}")


if __name__ == "__main__":
    n = 10
    if "--days" in sys.argv:
        n = int(sys.argv[sys.argv.index("--days") + 1])
    analyze_trend(n)
