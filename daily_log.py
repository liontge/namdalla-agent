"""
일자별 TOP5 시그널 스냅샷을 daily_signal_log 테이블에 저장.
요청 형식: 일자|1일매수top5|1일매도top5|5일매수top5|5일매도top5|큰손집중매수top5|큰손집중매도top5

매일 아침 리포트 생성 시 한 줄씩 쌓이며, trend.py에서 이 로그를
누적 조회해 "몇 번 등장했는지", "오늘 새로 들어왔는지" 등을 분석한다.
"""
import db


def _top5_json(df, name_col="종목명", amount_col=None, qty_col=None, price_col="현재가"):
    """DataFrame → [{"name":..,"amount":..,"qty":..,"price":..}, ...] TOP5 리스트
    price_col은 5일/N일 전 대비 종가 추적(trend.build_price_comparison)에 쓰인다."""
    out = []
    if df is None or len(df) == 0:
        return out
    for _, r in df.head(5).iterrows():
        item = {"name": r[name_col]}
        if amount_col and amount_col in r:
            item["amount"] = round(float(r[amount_col]), 1)
        if qty_col and qty_col in r:
            item["qty"] = int(r[qty_col])
        if price_col and price_col in r:
            item["price"] = round(float(r[price_col]), 0)
        out.append(item)
    return out


def save_daily_signal_log(pension_signals: dict, bigmoney_signals: dict):
    """report.py에서 insight/bigmoney 계산 직후 호출"""
    day = pension_signals.get("day_to")
    if day is None:
        print("⚠️ day_to 없음 — daily_signal_log 저장 스킵")
        return

    p1 = pension_signals.get("pension_1day", {})

    row = {
        "date": int(day),
        "pension_buy_1d": _top5_json(p1.get("buy"), amount_col="연기금금액억", qty_col="연기금", price_col="종가"),
        "pension_sell_1d": _top5_json(p1.get("sell"), amount_col="연기금금액억", qty_col="연기금", price_col="종가"),
        "pension_buy_5d": _top5_json(pension_signals.get("pension_buy"), amount_col="연기금금액억", qty_col="연기금"),
        "pension_sell_5d": _top5_json(pension_signals.get("pension_sell"), amount_col="연기금금액억", qty_col="연기금"),
        "bigmoney_buy": _top5_json(bigmoney_signals.get("top_buy"), amount_col="누적순매수억", price_col="최근종가"),
        "bigmoney_sell": _top5_json(bigmoney_signals.get("top_sell"), amount_col="누적순매수억", price_col="최근종가"),
        "triple_bottom": _top5_json(pension_signals.get("triple_bottom"), amount_col="스마트머니금액억"),
        "triple_all": _top5_json(pension_signals.get("triple_all"), amount_col="스마트머니금액억"),
        "double_bottom": _top5_json(pension_signals.get("double_bottom"), amount_col="스마트머니금액억"),
        "steady": _top5_json(pension_signals.get("steady"), amount_col="스마트머니금액억"),
        "danger": _top5_json(pension_signals.get("danger"), amount_col="개인금액억"),
    }

    db.upsert_daily_signal_log(row)
    print(f"📝 daily_signal_log 저장 완료 (date={day})")
