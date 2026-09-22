"""
대량체결(큰손) 데이터 기반 매집/이탈 추세 분석
─────────────────────────────────────────────────────
데이터 소스: 구글시트 'log' 탭 (gid=GID_LOG)
             opt10055 당일전일체결대량요청 → 1억 초과 구간별 매수/매도

investor_trend(insight.py)는 "누가"(외국인/기관/개인) 샀는지 알지만,
이 모듈은 그걸 모르는 대신 "얼마나 큰 단위로" 거래됐는지를 봅니다.
5억~50억 초과 구간별 매수·매도 금액을 합산해 종목별 누적
순매수(=큰손 매집도)를 계산합니다.

⚠️ 현재 한계: 시트엔 수집을 시작한 시점부터의 데이터만 쌓여 있습니다.
   "3년 추세"가 목표라면 이 코드는 그대로 두고 데이터가 계속 쌓이길
   기다리면 됩니다 — 전체기간 집계는 항상 시트에 있는 만큼만 사용하므로
   나중에 데이터가 3년치가 쌓이면 자동으로 3년 추세가 됩니다.
   (다음 단계로 DB/로그파일 이관 시에도 이 계산 로직은 그대로 재사용 가능)
"""
import io
import requests
import pandas as pd

from config import (SPREADSHEET_ID, GID_LOG,
                    BIGMONEY_RECENT_DAYS, BIGMONEY_TOP_N, BIGMONEY_MIN_DAYS)

BUCKET_LABELS = ["5억이하", "10억이하", "20억이하", "50억이하", "50억초과"]


# ═══════════════ 데이터 로드 ═══════════════
def load_bigmoney_data() -> pd.DataFrame:
    import db
    records = []
    for r in db.fetch_bigmoney_log():
        rec = {"날짜": r["date"], "종목코드": r["code"], "종목명": r["name"], "종가": r["close"]}
        buckets = r.get("buckets") or {}
        for lb in BUCKET_LABELS:
            for side_kr, side_en in (("매수", "buy"), ("매도", "sell")):
                b = buckets.get(f"{lb}_{side_en}", {})
                rec[f"{lb}{side_kr}평균"] = b.get("avg", 0)
                rec[f"{lb}{side_kr}수량"] = b.get("vol", 0)
                rec[f"{lb}{side_kr}건수"] = b.get("cnt", 0)
        records.append(rec)
    df = pd.DataFrame(records)

    num_cols = ["종가"]
    for lb in BUCKET_LABELS:
        for side in ("매수", "매도"):
            for metric in ("평균", "수량", "건수"):
                num_cols.append(f"{lb}{side}{metric}")
    for c in num_cols:
        df[c] = pd.to_numeric(df.get(c, 0), errors="coerce").fillna(0)

    # 구간별 매수/매도 "금액" = 평균가 × 수량 (원본 시트가 평균가만 주므로 역산)
    buy_amt = sum(df[f"{lb}매수평균"] * df[f"{lb}매수수량"] for lb in BUCKET_LABELS)
    sell_amt = sum(df[f"{lb}매도평균"] * df[f"{lb}매도수량"] for lb in BUCKET_LABELS)

    df["대량매수금액"] = buy_amt
    df["대량매도금액"] = sell_amt
    df["대량순매수금액"] = buy_amt - sell_amt
    df["대량매수수량"] = sum(df[f"{lb}매수수량"] for lb in BUCKET_LABELS)
    df["대량매도수량"] = sum(df[f"{lb}매도수량"] for lb in BUCKET_LABELS)

    df = df[df["종가"] > 0]
    df = df.drop_duplicates(subset=["날짜", "종목명"], keep="last")
    return df


# ═══════════════ 추세 계산 ═══════════════
def compute_bigmoney_trend(df: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """최근 N일(BIGMONEY_RECENT_DAYS)만 사용 — 옛날 데이터 오염 방지"""
    all_days = sorted(df["날짜"].unique())
    recent_days = all_days[-BIGMONEY_RECENT_DAYS:]
    period_label = f"{recent_days[0]}~{recent_days[-1]} (최근 {len(recent_days)}거래일 누적)"

    d = df[df["날짜"].isin(recent_days)]
    g = d.groupby("종목명").agg(
        누적순매수억=("대량순매수금액", lambda s: s.sum() / 1e8),
        매수일=("대량순매수금액", lambda s: int((s > 0).sum())),
        매도일=("대량순매수금액", lambda s: int((s < 0).sum())),
        데이터일수=("날짜", "nunique"),
        최근종가=("종가", "last"),
    ).reset_index()
    return g, period_label



# ═══════════════ 시그널 추출 ═══════════════
def extract_bigmoney_signals(g: pd.DataFrame) -> dict:
    valid = g[g["데이터일수"] >= BIGMONEY_MIN_DAYS]

    top_buy = valid.sort_values("누적순매수억", ascending=False).head(BIGMONEY_TOP_N)
    top_sell = valid.sort_values("누적순매수억", ascending=True).head(BIGMONEY_TOP_N)

    return {"top_buy": top_buy, "top_sell": top_sell}



# ═══════════════ 슬랙 텍스트 포맷 ═══════════════
def _fmt_amt(eok: float) -> str:
    sign = "-" if eok < 0 else "+"
    v = abs(eok)
    return f"{sign}{v/10000:.2f}조" if v >= 10000 else f"{sign}{v:,.0f}억"


def format_bigmoney_insight(signals: dict, period_label: str) -> str:
    t = f"\n🐋 *[큰손 대량체결 레이더] {period_label}*\n"
    t += "_(1억 초과 대량체결 매수-매도 차 누적, 주체 구분 없음)_\n\n"

    t += "💰 *큰손 집중매수 TOP*\n"
    for i, (_, r) in enumerate(signals["top_buy"].iterrows(), 1):
        t += (f"> {i}. *{r['종목명'][:6]}* {r['최근종가']:,.0f}원 "
              f"(누적 {_fmt_amt(r['누적순매수억'])}, 매수일 {r['매수일']:.0f}/{r['데이터일수']:.0f})\n")

    t += "\n🚨 *큰손 집중매도(이탈/설거지) TOP*\n"
    for i, (_, r) in enumerate(signals["top_sell"].iterrows(), 1):
        t += (f"> {i}. *{r['종목명'][:6]}* {r['최근종가']:,.0f}원 "
              f"(누적 {_fmt_amt(r['누적순매수억'])}, 매도일 {r['매도일']:.0f}/{r['데이터일수']:.0f})\n")

    
    return t


# ═══════════════ 진입점 ═══════════════
def build_bigmoney_insight() -> tuple[str, str]:
    df = load_bigmoney_data()
    g, period_label = compute_bigmoney_trend(df)
    signals = extract_bigmoney_signals(g)
    insight_text = format_bigmoney_insight(signals, period_label)

    # N일 전 대비 종가 추적(trend.build_price_comparison)용 — 최신 거래일 종가 맵
    latest_day = df["날짜"].max()
    signals["latest_price_map"] = (
        df[df["날짜"] == latest_day].set_index("종목명")["종가"].to_dict()
    )

    raw = f"[큰손 집중매수 TOP]\n" + signals["top_buy"][
        ["종목명", "최근종가", "누적순매수억", "매수일", "데이터일수"]
        ].to_string(index=False) + "\n\n"
    raw += f"[큰손 집중매도/이탈 TOP]\n" + signals["top_sell"][
        ["종목명", "최근종가", "누적순매수억", "매도일", "데이터일수"]
        ].to_string(index=False)

    return insight_text, raw, signals


if __name__ == "__main__":
    text, raw = build_bigmoney_insight()
    print(text)
