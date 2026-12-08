"""
수급 인사이트 분석 모듈 (LLM 개입 없이 순수 계산)
─────────────────────────────────────────────────────
핵심 전략: "기관·외국인이 꾸준히 사모으고, 개인은 던지고,
           주가는 바닥권인 종목"을 정량적으로 발굴

  1. 트리플 매집  : 외국인 + 투신 + 사모 모두 10일 순매수 & 개인 순매도
  2. 바닥권 필터  : 현재가가 최근 50일 가격 범위의 하위 40% 이내
  3. 꾸준함 점수  : 주체별 순매수 '지속 일수' 합산 (금액보다 일관성 중시)
  4. 설거지 경보  : 개인 대량 매수 + 스마트머니 이탈 (매도/회피 신호)

수치는 전부 이 모듈이 계산하고, LLM(Claude)은 해석만 담당한다.
"""
from datetime import datetime
import pandas as pd

from config import (INSIGHT_DAYS, PRICE_RANGE_DAYS,
                    BOTTOM_ZONE_PCT, MIN_TRADING_DAYS, MAX_POSITION_PCT)

INVESTOR_COLS = ["개인", "외국인", "투신", "사모펀드", "연기금"]


# ═══════════════ 데이터 로드 ═══════════════
def load_trend_data() -> pd.DataFrame:
    import db
    rows = db.fetch_investor_trend()
    df = pd.DataFrame(rows).rename(columns={
        "date": "날짜", "code": "종목코드", "name": "종목명", "close": "종가",
        "individual": "개인", "foreigner": "외국인", "trust": "투신",
        "pe_fund": "사모펀드", "pension": "연기금",
    })
    
    df["날짜"] = pd.to_numeric(df["날짜"], errors="coerce")
    df = df.dropna(subset=["날짜"])
    df["날짜"] = df["날짜"].astype(int)

    for c in ["종가"] + INVESTOR_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)

    df["종목명"] = df["종목명"].astype(str).str.strip()
    df = df[~df["종목명"].isin(["nan", "None", "", "미확인"])]
    df = df[df["종가"] > 0]

    # 중복 수집 방어: 같은 (날짜, 종목) 이중 append 시 마지막 값만 유지
    # (수집 스크립트 재실행/백필 중복 시 누적 수급이 부풀려지는 것 방지)
    df = df.drop_duplicates(subset=["날짜", "종목명"], keep="last")
    return df


# ═══════════════ 핵심 지표 계산 ═══════════════
def compute_metrics(df: pd.DataFrame, days: int = INSIGHT_DAYS) -> pd.DataFrame:
    all_days = sorted(df["날짜"].unique())
    recent = all_days[-days:]
    latest = all_days[-1]

    # ── 주가 위치 (50일 범위 내 백분위: 0=바닥, 100=천장) ──
    pos = {}
    for name, grp in df.groupby("종목명"):
        cur = grp[grp["날짜"] == latest]["종가"]
        if cur.empty or grp["날짜"].nunique() < MIN_TRADING_DAYS:
            continue
        cur = cur.iloc[0]
        window = grp.sort_values("날짜").tail(PRICE_RANGE_DAYS)
        lo, hi = window["종가"].min(), window["종가"].max()
        pos[name] = {
            "현재가": cur,
            "저가": lo, "고가": hi,
            "가격위치": (cur - lo) / (hi - lo) * 100 if hi > lo else 50.0,
        }

    # ── 10일 수급 누적 + 지속 일수 ──
    d = df[df["날짜"].isin(recent)]
    g = d.groupby("종목명").agg(
        개인=("개인", "sum"), 외국인=("외국인", "sum"),
        투신=("투신", "sum"), 사모=("사모펀드", "sum"), 연기금=("연기금", "sum"),
        외인매수일=("외국인", lambda s: int((s > 0).sum())),
        투신매수일=("투신", lambda s: int((s > 0).sum())),
        사모매수일=("사모펀드", lambda s: int((s > 0).sum())),
        개인매도일=("개인", lambda s: int((s < 0).sum())),
        데이터일수=("날짜", "nunique"),
        연기금매수일=("연기금", lambda s: int((s > 0).sum())),
    ).reset_index()

    g = g[g["데이터일수"] >= min(MIN_TRADING_DAYS, days)]
    g["현재가"] = g["종목명"].map(lambda n: pos.get(n, {}).get("현재가", 0))
    g["가격위치"] = g["종목명"].map(lambda n: pos.get(n, {}).get("가격위치", 50.0))
    g = g[g["현재가"] > 0]

    g["스마트머니수량"] = g["외국인"] + g["투신"] + g["사모"]
    g["스마트머니금액억"] = g["스마트머니수량"] * g["현재가"] / 1e8
    g["개인금액억"] = g["개인"] * g["현재가"] / 1e8
    g["꾸준함점수"] = (g["외인매수일"] + g["투신매수일"] + g["사모매수일"] + g["개인매도일"])  # 최대 40
    g["기관수량"] = g["연기금"] + g["투신"] + g["사모"]
    g["기관금액억"] = g["기관수량"] * g["현재가"] / 1e8
    g["기관매수일"] = g["연기금매수일"] + g["투신매수일"] + g["사모매수일"]
    return g, recent[0], latest


# 추가
def find_reversal_signals(df: pd.DataFrame, col: str = "연기금") -> dict:
    """
    직전 기간엔 한쪽으로 몰아가다가, 가장 최근 거래일에 정반대로 급변한 종목 탐지.
    예: 며칠간 계속 팔다가(직전누적 음수) 오늘 갑자기 크게 산(오늘 양수) 종목,
        그 반대(매집하다가 오늘 갑자기 투매)도 함께.
    """
    all_days = sorted(df["날짜"].unique())
    recent_days = all_days[-INSIGHT_DAYS:]
    if len(recent_days) < 2:
        return {"sell_to_buy": pd.DataFrame(), "buy_to_sell": pd.DataFrame()}

    latest_day = recent_days[-1]
    prior_days = recent_days[:-1]

    d = df[df["날짜"].isin(recent_days)]
    pivot = d.pivot_table(index="종목명", columns="날짜", values=col,
                          aggfunc="sum").fillna(0)

    latest_price = df[df["날짜"] == latest_day].set_index("종목명")["종가"]

    res = pd.DataFrame({
        "종목명": pivot.index,
        "직전누적": pivot[[c for c in prior_days if c in pivot.columns]].sum(axis=1).values,
        "오늘": pivot[latest_day].values if latest_day in pivot.columns else 0,
    })
    res["현재가"] = res["종목명"].map(latest_price)
    res = res[res["현재가"] > 0]
    res["직전금액억"] = res["직전누적"] * res["현재가"] / 1e8
    res["오늘금액억"] = res["오늘"] * res["현재가"] / 1e8

    # 팔자 → 오늘 급매수 반전
    sell_to_buy = res[(res["직전누적"] < 0) & (res["오늘"] > 0)] \
        .sort_values("오늘금액억", ascending=False)

    # 사자 → 오늘 급매도 반전
    buy_to_sell = res[(res["직전누적"] > 0) & (res["오늘"] < 0)] \
        .sort_values("오늘금액억", ascending=True)


    return {"sell_to_buy": sell_to_buy, "buy_to_sell": buy_to_sell, "latest_day": latest_day}
    
def _inst_rank(df: pd.DataFrame) -> pd.DataFrame:
    """기관(연기금+투신+사모) 매집 종합점수: 저위치 40 + 매수금액 35 + 매수지속 25"""
    if df.empty:
        return df
    df = df.copy()
    df["종합점수"] = (
        (1 - df["가격위치"].rank(pct=True)) * 60
        + df["기관금액억"].rank(pct=True) * 25
        + df["기관매수일"].rank(pct=True) * 15
    )
    return df.sort_values("종합점수", ascending=False)
    
# ═══════════════ 시그널 추출 ═══════════════
def extract_signals(g: pd.DataFrame) -> dict:    
    g["위치구간"] = (g["가격위치"] // 10).astype(int)
    # 0. 연기금 순매수/순매도 TOP — 수량이 아닌 금액(종가×수량) 기준
    #    (저가주는 수량이 부풀려 보이고 고가주는 축소돼 보이는 왜곡 방지)
    g["연기금금액억"] = g["연기금"] * g["현재가"] / 1e8
    pension_buy = g[g["연기금"] > 0].sort_values("연기금금액억", ascending=False).head(8)
    pension_sell = g[g["연기금"] < 0].sort_values("연기금금액억", ascending=True).head(8)
    
    # 1. 트리플 매집 + 바닥권 (최우선 관심)
    triple_bottom = g[
        (g["외국인"] > 0) & (g["투신"] > 0) & (g["사모"] > 0)
        & (g["개인"] < 0) & (g["가격위치"] < BOTTOM_ZONE_PCT)
    ].sort_values(["위치구간", "스마트머니금액억"], ascending=[True, False])

    # 2. 트리플 매집 (가격 위치 무관)
    triple_all = g[
        (g["외국인"] > 0) & (g["투신"] > 0) & (g["사모"] > 0) & (g["개인"] < 0)
        & (g["꾸준함점수"] > 5) & (g["가격위치"] < MAX_POSITION_PCT)
    ].sort_values(["위치구간", "스마트머니금액억"], ascending=[True, False])

    # 3. 쌍끌이 + 바닥권
    double_base = g[
        (g["외국인"] > 0) & ((g["투신"] > 0) | (g["사모"] > 0))
        & (g["개인"] < 0) & (g["가격위치"] < MAX_POSITION_PCT)
        & ~g["종목명"].isin(triple_all["종목명"])
    ]
    double_bottom = double_base.sort_values(["위치구간", "스마트머니금액억"], ascending=[True, False])

    # 4. 꾸준함 상위 (일관성 랭킹)
    steady = g[
        (g["스마트머니수량"] > 0) & (g["개인"] < 0) & (g["꾸준함점수"] > 5)
    ].sort_values(["꾸준함점수", "가격위치"], ascending=[False, True])

    # 5. 설거지 경보
    danger = g[
        (g["개인"] > 0) & (g["스마트머니수량"] < 0)
    ].sort_values("개인금액억", ascending=False)
    
    # 6. 기관(연기금·투신·사모) 매집 + 저위치 종합점수 TOP10
    inst_cnt = ((g["연기금"] > 0).astype(int) + (g["투신"] > 0).astype(int)
                + (g["사모"] > 0).astype(int))
    inst_low = _inst_rank(g[(inst_cnt >= 2) & (g["기관수량"] > 0)
                            & (g["가격위치"] < MAX_POSITION_PCT)]).head(10)

    return {
        "pension_buy": pension_buy,
        "pension_sell": pension_sell,
        "triple_bottom": triple_bottom.head(8),
        "triple_all": triple_all.head(10),
        "double_bottom": double_bottom,
        "steady": steady.head(10),
        "danger": danger.head(8),
        "inst_low": inst_low,
    }


# ═══════════════ 슬랙 텍스트 포맷 ═══════════════
def _fmt_amt(eok: float) -> str:
    sign = "-" if eok < 0 else ""
    v = abs(eok)
    return f"{sign}{v/10000:.2f}조" if v >= 10000 else f"{sign}{v:,.0f}억"


def _fmt_row(rank, r) -> str:
    name = r["종목명"][:6]
    return (f"> {rank}. *{name}* {r['현재가']:,.0f}원 "
            f"(위치 {r['가격위치']:.0f}% | 스마트 {_fmt_amt(r['스마트머니금액억'])} "
            f"| 지속 {r['꾸준함점수']:.0f}/40)\n")


def format_insight(signals: dict, day_from: int, day_to: int) -> str:
    t = f"\n\n📡 *[수급 레이더] {day_from}~{day_to} 누적 분석*\n"
    t += "_(위치: 50일 가격범위 내 %, 0=바닥 | 지속: 주체별 매수일수 합산)_\n\n"

    p1 = signals.get("pension_1day", {})
    if p1:
        t += f"🏦 *연기금 1일({p1['day']}) 순매수 TOP*\n"
        for i, (_, r) in enumerate(p1["buy"].iterrows(), 1):
            t += f"> {i}. *{r['종목명'][:6]}* {r['종가']:,.0f}원 ({_fmt_amt(r['연기금금액억'])}, {r['연기금']:+,.0f}주))\n"
        t += f"\n🏦 *연기금 1일({p1['day']}) 순매도 TOP*\n"
        for i, (_, r) in enumerate(p1["sell"].iterrows(), 1):
            t += f"> {i}. *{r['종목명'][:6]}* {r['종가']:,.0f}원 ({_fmt_amt(r['연기금금액억'])}, {r['연기금']:+,.0f}주))\n"
        t += "\n"

    t += "⚡ *연기금 평소 대비 급증* (오늘 순매수 ÷ 그 종목 직전 20일 평소 하루 규모)\n"
    for i, (_, r) in enumerate(signals["surge_buy"].iterrows(), 1):
        t += _fmt_surge(i, r)
    t += "\n⚡ *연기금 평소 대비 급증 — 매도*\n"
    for i, (_, r) in enumerate(signals["surge_sell"].iterrows(), 1):
        t += _fmt_surge(i, r)

    t += f"\n🏦 *연기금 5일 순매수 TOP — 일별 흐름* ({day_from}~{day_to}, 억원, 과거→오늘)\n"
    for i, x in enumerate(signals["flow_buy"], 1):
        t += _fmt_flow(i, x)
    t += "\n🏦 *연기금 5일 순매도 TOP — 일별 흐름*\n"
    for i, x in enumerate(signals["flow_sell"], 1):
        t += _fmt_flow(i, x, sell=True)

    rev = signals.get("pension_reversal", {})
    if rev:
        t += f"\n\n🔄 *연기금 급반전 신호* (직전 vs {rev.get('latest_day','오늘')})\n"
        stb = rev.get("sell_to_buy", pd.DataFrame())
        if not stb.empty:
            t += "  ↗️ *팔다가 오늘 급매수*\n"
            for i, (_, r) in enumerate(stb.iterrows(), 1):
                t += (f"  > {i}. *{r['종목명'][:6]}* {r['현재가']:,.0f}원 "
                      f"(직전 {_fmt_amt(r['직전금액억'])} → 오늘 {_fmt_amt(r['오늘금액억'])})\n")
        btf = rev.get("buy_to_sell", pd.DataFrame())
        if not btf.empty:
            t += "  ↘️ *사다가 오늘 급매도*\n"
            for i, (_, r) in enumerate(btf.iterrows(), 1):
                t += (f"  > {i}. *{r['종목명'][:6]}* {r['현재가']:,.0f}원 "
                      f"(직전 {_fmt_amt(r['직전금액억'])} → 오늘 {_fmt_amt(r['오늘금액억'])})\n")

    t += "\n\n🏛️ *기관 매집 + 저위치 TOP 10* (연기금·투신·사모 / 위치·금액·지속 종합)\n"
    for i, (_, r) in enumerate(signals["inst_low"].iterrows(), 1):
        t += (f"> {i}. *{r['종목명'][:6]}* {r['현재가']:,.0f}원 "
              f"(위치 {r['가격위치']:.0f}% | 기관 {_fmt_amt(r['기관금액억'])} "
              f"| 지속 {r['기관매수일']:.0f}/15 | 점수 {r['종합점수']:.0f})\n")
              
    t += "\n\n🎯 *트리플 매집 + 바닥권* (외인·투신·사모 동시 순매수, 개인 투매)\n"
    
    
    for i, (_, r) in enumerate(signals["triple_bottom"].iterrows(), 1):
        t += _fmt_row(i, r)

    t += f"\n🐋 *트리플 매집 TOP 10* (위치 {MAX_POSITION_PCT}% 미만)\n"
    for i, (_, r) in enumerate(signals["triple_all"].iterrows(), 1):
        t += _fmt_row(i, r)

    t += f"\n🦅 *쌍끌이 + 바닥권* (외인 + 투신 or 사모, 위치 {MAX_POSITION_PCT}% 미만)\n"
    for i, (_, r) in enumerate(signals["double_bottom"].iterrows(), 1):
        t += _fmt_row(i, r)

    t += "\n📈 *꾸준함 랭킹* (매집 일관성 기준)\n"
    for i, (_, r) in enumerate(signals["steady"].iterrows(), 1):
        t += _fmt_row(i, r)

    t += "\n⚠️ *설거지 경보* (개인 대량 매수 + 스마트머니 이탈)\n"
    for i, (_, r) in enumerate(signals["danger"].iterrows(), 1):
        t += (f"> {i}. *{r['종목명'][:6]}* {r['현재가']:,.0f}원 "
              f"(개인 +{_fmt_amt(r['개인금액억'])} 유입 주의)\n")
    return t

def log_pension_signals(signals: dict, day_to: int):
    """연기금 매수/매도 TOP8을 텍스트 파일로 남긴다 (복기용)"""
    today = datetime.now().strftime("%Y%m%d")
    fname = f"pension_{today}.txt"

    lines = [f"=== 연기금 매수/매도 TOP8 | 기준일: {day_to} | 기록시각: {datetime.now()} ===\n"]

    lines.append("\n[연기금 순매수 TOP8]\n")
    for i, (_, r) in enumerate(signals["pension_buy"].iterrows(), 1):
        lines.append(f"{i},{r['종목명']},{r['현재가']:.0f},"
                     f"{r['연기금금액억']:.1f}억,{r['연기금']:.0f}주\n")

    lines.append("\n[연기금 순매도 TOP8]\n")
    for i, (_, r) in enumerate(signals["pension_sell"].iterrows(), 1):
        lines.append(f"{i},{r['종목명']},{r['현재가']:.0f},"
                     f"{r['연기금금액억']:.1f}억,{r['연기금']:.0f}주\n")

    with open(fname, "a", encoding="utf-8") as f:
        f.writelines(lines)
    print(f"📝 {fname}에 연기금 TOP8 기록 완료")

def _flow_table(df, top, days=INSIGHT_DAYS):
    """top(5일 누적 TOP)의 종목별 일별 연기금 순매수금액(억) 흐름. 오래된 날 → 오늘 순."""
    recent = sorted(df["날짜"].unique())[-days:]
    d = df[df["날짜"].isin(recent) & df["종목명"].isin(top["종목명"])].copy()
    d["억"] = d["연기금"] * d["종가"] / 1e8
    m = (d.pivot_table(index="종목명", columns="날짜", values="억", aggfunc="sum")
          .reindex(columns=recent).fillna(0))
    out = []
    for _, r in top.iterrows():
        s = m.loc[r["종목명"]].tolist() if r["종목명"] in m.index else [0] * len(recent)
        out.append({"종목명": r["종목명"], "현재가": r["현재가"], "합": sum(s), "흐름": s})
    return out


def _fmt_flow(rank, x, sell=False) -> str:
    s, tot = x["흐름"], x["합"]
    share = (s[-1] / tot) if tot else 0
    hit = sum(1 for v in s if (v < 0 if sell else v > 0))
    tag = " ⚡최근일 집중" if share >= 0.6 else (" 🔁 꾸준" if hit >= 4 else "")
    flow = " → ".join(f"{v:+.0f}" for v in s)
    return (f"> {rank}. *{x['종목명'][:6]}* {x['현재가']:,.0f}원 | 5일 {tot:+,.0f}억{tag}\n"
            f"    {flow}\n")


def compute_pension_surge(df, base_days=20, min_won=5e8, min_base_won=1e8, top=8):
    """오늘 연기금 순매수/순매도가 '그 종목의 평소 연기금 거래 규모' 대비 몇 배인지."""
    days = sorted(df["날짜"].unique())
    if len(days) < 6:
        return pd.DataFrame(), pd.DataFrame()
    latest = days[-1]
    base_range = days[-(base_days + 1):-1]          # 오늘 제외 직전 N거래일
    d = df.copy()
    d["금액"] = d["연기금"] * d["종가"]
    base = (d[d["날짜"].isin(base_range)].groupby("종목명")["금액"]
            .apply(lambda s: s.abs().mean()))
    today = d[d["날짜"] == latest].set_index("종목명")[["금액", "종가"]]
    r = today.join(base.rename("평소"), how="inner")
    r = r[r["평소"] >= min_base_won]
    r["배수"] = r["금액"].abs() / r["평소"]
    r["오늘억"] = r["금액"] / 1e8
    r["평소억"] = r["평소"] / 1e8
    r = r.reset_index().rename(columns={"종가": "현재가"})
    buy = r[r["금액"] >= min_won].sort_values("배수", ascending=False).head(top)
    sell = r[r["금액"] <= -min_won].sort_values("배수", ascending=False).head(top)
    return buy, sell


def _fmt_surge(rank, r) -> str:
    return (f"> {rank}. *{r['종목명'][:6]}* {r['현재가']:,.0f}원 "
            f"(오늘 {r['오늘억']:+,.0f}억 | 평소 하루 {r['평소억']:,.0f}억의 {r['배수']:.1f}배)\n")

def build_llm_table(df: pd.DataFrame, g: pd.DataFrame, signals: dict, max_rows: int = 28) -> str:
    """LLM 해석용 '종목별 통합표' — 연기금·투신·사모(기관) → 외국인 → 개인 순으로 한눈에 보이게.
    후보: 연기금 1일/5일 TOP(매수·매도), 반전 종목, 트리플·쌍끌이·기관매집·설거지 리스트에 오른 종목.
    금액은 '일별 수량 × 그날 종가'의 합(억원) — 리포트의 '일별 흐름' 줄과 같은 방식이라 숫자가 서로 일치한다.
    연기금1·2·3일은 최근 거래일부터 거꾸로 누적, 나머지는 INSIGHT_DAYS 거래일 누적."""
    names = set()

    def add(frame):
        if frame is not None and len(frame):
            names.update(frame["종목명"])

    for k in ("pension_buy", "pension_sell", "triple_bottom", "triple_all",
              "double_bottom", "inst_low", "danger"):
        add(signals.get(k))
    p1 = signals.get("pension_1day") or {}
    add(p1.get("buy"))
    add(p1.get("sell"))
    rev = signals.get("pension_reversal") or {}
    rev_up = set(rev["sell_to_buy"]["종목명"]) if rev.get("sell_to_buy") is not None and len(rev["sell_to_buy"]) else set()
    rev_dn = set(rev["buy_to_sell"]["종목명"]) if rev.get("buy_to_sell") is not None and len(rev["buy_to_sell"]) else set()
    names |= rev_up | rev_dn

    win = sorted(df["날짜"].unique())[-INSIGHT_DAYS:]
    sub = df[df["날짜"].isin(win)].copy()
    cols = ["연기금", "투신", "사모펀드", "외국인", "개인"]
    for c in cols:
        sub[c + "억"] = sub[c] * sub["종가"] / 1e8
    amt = sub.groupby("종목명")[[c + "억" for c in cols]].sum()                  # 5일 누적(일별 합)
    pens = (sub.pivot_table(index="종목명", columns="날짜", values="연기금억", aggfunc="sum")
               .reindex(columns=win).fillna(0))                                   # 열: 오래된 날 → 최근 거래일
    sgn = lambda v: f"{int(round(v)):+d}"

    rows = []
    for _, r in g[g["종목명"].isin(names)].iterrows():
        n = r["종목명"]
        if n not in amt.index:
            continue
        a = amt.loc[n]
        pn, tr, pe, fo, ind = a["연기금억"], a["투신억"], a["사모펀드억"], a["외국인억"], a["개인억"]
        prow = pens.loc[n]
        p_day, p_2d, p_3d = prow.iloc[-1], prow.iloc[-2:].sum(), prow.iloc[-3:].sum()
        inst_buy = sum(x > 0 for x in (pn, tr, pe))
        tags = []
        if inst_buy == 3:
            tags.append("기관3주체매수")
        elif inst_buy == 2:
            tags.append("기관2주체매수")
        if pn < 0 and tr < 0 and pe < 0:
            tags.append("기관3주체매도")
        if n in rev_up:
            tags.append("연기금반전매수")
        if n in rev_dn:
            tags.append("연기금반전매도")
        tags.append("외인매수" if fo > 0 else "외인매도")
        tags.append("개인매도" if ind < 0 else "개인매수")
        if r["가격위치"] < 40:
            tags.append("저위치")
        elif r["가격위치"] >= 80:
            tags.append("고위치")
        rows.append({"종목명": n[:8], "현재가": f"{r['현재가']:,.0f}", "위치%": f"{r['가격위치']:.0f}",
                     "연기금1일": sgn(p_day), "연기금2일": sgn(p_2d), "연기금3일": sgn(p_3d),
                     "연기금5일": sgn(pn), "투신5일": sgn(tr), "사모5일": sgn(pe),
                     "외인5일": sgn(fo), "개인5일": sgn(ind),
                     "태그": ",".join(tags), "_s": abs(pn) + abs(p_day)})
    rows.sort(key=lambda x: x["_s"], reverse=True)
    out = pd.DataFrame(rows[:max_rows]).drop(columns="_s")
    head = (f"[종목별 통합표 — 연기금·투신·사모(기관) → 외국인 → 개인 순 | 단위 억원(일별 수량×그날 종가의 합), "
            f"'연기금1·2·3일'=최근 거래일부터 거꾸로 누적, 나머지={INSIGHT_DAYS}거래일 누적, 연기금 규모순 상위 {len(out)}종목]\n")
    return head + (out.to_string(index=False) if len(out) else "(해당 종목 없음)")

def build_flow_summary(df: pd.DataFrame) -> str:
    """수집 종목 전체의 투자자별 순매수 금액 흐름 — 큰손(연기금·투신·사모)과 외국인·개인의 방향을 한눈에.
    금액 = 일별 수량 × 그날 종가(억원). 코드로 계산한 값이라 LLM이 바꿀 수 없다."""
    win = sorted(df["날짜"].unique())[-INSIGHT_DAYS:]
    sub = df[df["날짜"].isin(win)].copy()
    who = [("연기금", "연기금"), ("투신", "투신"), ("사모", "사모펀드"), ("외국인", "외국인"), ("개인", "개인")]
    daily = {}
    for label, col in who:
        s = (sub[col] * sub["종가"] / 1e8).groupby(sub["날짜"]).sum().reindex(win).fillna(0)
        daily[label] = s.tolist()
    arrow = lambda v: "▲" if v > 0 else ("▼" if v < 0 else "–")
    f0 = lambda v: f"{int(round(v)):+,d}"                      # '-0' 표기 방지

    t = f"💸 *투자자별 자금 흐름* (수집 {sub['종목명'].nunique()}종목 합계, 억원, 과거→최근 {len(win)}거래일)\n"
    for label, _ in who:
        v = daily[label]
        t += f"• {label}  " + " → ".join(f0(x) for x in v) + f"  | 합계 {f0(sum(v))} {arrow(round(sum(v)))}\n"

    inst = [a + b + c for a, b, c in zip(daily["연기금"], daily["투신"], daily["사모"])]
    ind = daily["개인"]
    inst_n, ind_n, fo_n = sum(inst), sum(ind), sum(daily["외국인"])

    def verdict(i, p):   # i=기관(연기금+투신+사모) 합, p=개인 합
        if i > 0 and p < 0:
            return "기관 매수 ↔ 개인 매도 — 기관 주도의 손바뀜"
        if i < 0 and p > 0:
            return "기관 매도 ↔ 개인 매수 — 개인이 물량을 받아내는 중 (경계)"
        if i > 0 and p > 0:
            return "기관·개인 동반 매수 — 매수세가 넓게 퍼진 장"
        return "기관·개인 동반 매도 — 자금이 빠지는 장"

    t += (f"🧭 기관(연기금+투신+사모) {f0(inst_n)}억 {arrow(inst_n)} | 외국인 {f0(fo_n)}억 {arrow(fo_n)} "
          f"| 개인 {f0(ind_n)}억 {arrow(ind_n)}\n")
    t += f"→ {len(win)}일 기준: {verdict(inst_n, ind_n)}\n"
    t += f"→ 최근 거래일: {verdict(inst[-1], ind[-1])}"
    return t

LION_HEAVY = 8        # '엄청 사고 있다' 기준: 기관 5일 순매수가 그 종목 '평소 하루 규모'의 몇 배 이상인가
LION_MIN_EOK = 20     # 너무 작은 움직임은 제외: 5일 기준 최소 금액(억원)


def compute_lion_stages(df: pd.DataFrame) -> pd.DataFrame:
    """종목별 '사자 단계' 판정 (코드로 계산 — LLM이 바꿀 수 없음). 기관=연기금+투신+사모, 금액=일별 수량×종가(억원)
       대기: 기관 매집 + 개인 투매, 외국인은 아직 / 사냥: 위 + 외국인 합류
       털기: 직전 사자 구간 뒤 개인 유입 급증 / 경계(반대): 기관 투매 + 개인 매수"""
    days = sorted(df["날짜"].unique())
    if len(days) < 15:
        return pd.DataFrame()
    sub = df[df["날짜"].isin(days[-25:])].copy()
    sub["기관"] = (sub["연기금"] + sub["투신"] + sub["사모펀드"]) * sub["종가"] / 1e8
    sub["외인"] = sub["외국인"] * sub["종가"] / 1e8
    sub["개인금"] = sub["개인"] * sub["종가"] / 1e8
    pv = lambda c: sub.pivot_table(index="날짜", columns="종목명", values=c, aggfunc="sum").sort_index().fillna(0)
    inst, frg, ind = pv("기관"), pv("외인"), pv("개인금")
    close = sub.pivot_table(index="날짜", columns="종목명", values="종가", aggfunc="last").sort_index().ffill()

    base_i = inst.iloc[:-5].abs().median()          # 평소 하루 규모 (중앙값 — 하루짜리 블록 거래에 휘둘리지 않게)
    base_p = ind.iloc[:-5].abs().median()
    floor = lambda b: (b * LION_HEAVY).clip(lower=LION_MIN_EOK)
    i5, p5, f3, p3 = inst.tail(5).sum(), ind.tail(5).sum(), frg.tail(3).sum(), ind.tail(3).sum()
    n = lambda m, k: m.tail(k)
    lion = ((n(inst, 5) > 0).sum() >= 4) & ((n(ind, 5) < 0).sum() >= 4) & (i5 >= floor(base_i)) & (p5 < 0)
    warn = ((n(inst, 5) < 0).sum() >= 4) & ((n(ind, 5) > 0).sum() >= 4) & (i5 <= -floor(base_i)) & (p5 > 0)
    hunt = lion & (f3 > 0) & ((n(frg, 3) > 0).sum() >= 2)
    wait = lion & ~hunt
    prior = (((inst > 0) & (ind < 0)).astype(int).rolling(5, min_periods=5).sum() >= 4).iloc[-10:].any()
    exit_ = prior & ~lion & (p3 > 0) & ((n(ind, 3) > 0).sum() >= 2) & (p3 >= 3 * base_p.clip(lower=1))

    stage = pd.Series("", index=inst.columns)
    stage[warn], stage[exit_], stage[wait], stage[hunt] = "경계", "털기", "대기", "사냥"
    out = pd.DataFrame({"단계": stage, "기관5일": i5, "개인5일": p5, "외인3일": f3, "개인3일": p3,
                        "등락5일": (close.iloc[-1] / close.iloc[-6] - 1) * 100,
                        "등락10일": (close.iloc[-1] / close.iloc[-11] - 1) * 100})
    out = out[out["단계"] != ""].copy()
    out["규모"] = out["기관5일"].abs()
    return out.sort_values("규모", ascending=False).drop(columns="규모").rename_axis("종목명").reset_index()


def format_lion(st: pd.DataFrame, top: int = 7) -> str:
    def block(stage, title):
        sub = st[st["단계"] == stage].head(top) if len(st) else st
        lines = [f"> {r['종목명'][:8]}  기관 {r['기관5일']:+,.0f}억 · 개인 {r['개인5일']:+,.0f}억 · 외인(3일) {r['외인3일']:+,.0f}억 | 5일 {r['등락5일']:+.1f}%"
                 for _, r in sub.iterrows()]
        return f"*{title}*\n" + ("\n".join(lines) if lines else "> 없음")
    return ("🦁 *사자 신호* (기관=연기금+투신+사모, 최근 5일, 억원)\n"
            + block("대기", "대기 — 기관 매집·개인 투매, 외국인은 아직") + "\n"
            + block("사냥", "사냥 — 위 + 외국인 합류") + "\n"
            + block("털기", "털기 — 사자 구간 뒤 개인 유입 급증") + "\n"
            + block("경계", "경계(반대) — 기관 투매·개인 매수"))
            
def build_insight() -> tuple[str, str]:
    df = load_trend_data()
    g, day_from, day_to = compute_metrics(df)
    signals = extract_signals(g)
    signals["pension_1day"] = compute_pension_1day(df)
    signals["day_to"] = day_to
    
    for n in (2, 3):
        gn, _, _ = compute_metrics(df, days=n)
        gn["연기금금액억"] = gn["연기금"] * gn["현재가"] / 1e8
        signals[f"pension_buy_{n}d"] = gn[gn["연기금"] > 0].sort_values("연기금금액억", ascending=False).head(8)
        signals[f"pension_sell_{n}d"] = gn[gn["연기금"] < 0].sort_values("연기금금액억", ascending=True).head(8)

    signals["flow_buy"] = _flow_table(df, signals["pension_buy"])
    signals["flow_sell"] = _flow_table(df, signals["pension_sell"])
    signals["surge_buy"], signals["surge_sell"] = compute_pension_surge(df)

    reversal = find_reversal_signals(df, col="연기금")
    # 연기금 순매수 TOP + 순매도 TOP에 이미 올라온 종목으로만 반전 신호 제한
    watch_list = set(signals["pension_buy"]["종목명"]) | set(signals["pension_sell"]["종목명"])
    reversal["sell_to_buy"] = reversal["sell_to_buy"][
        reversal["sell_to_buy"]["종목명"].isin(watch_list)].head(8)
    reversal["buy_to_sell"] = reversal["buy_to_sell"][
        reversal["buy_to_sell"]["종목명"].isin(watch_list)].head(8)
    signals["pension_reversal"] = reversal

    # N일 전 대비 종가 추적(trend.build_price_comparison)용 — 최신 거래일 종가 맵
    latest_day = df["날짜"].max()
    signals["latest_price_map"] = (
        df[df["날짜"] == latest_day].set_index("종목명")["종가"].to_dict()
    )

    log_pension_signals(signals, day_to)
    insight_text = format_insight(signals, day_from, day_to)

    # Claude 해석용 원자료 (상위 종목만 압축)
    raw = f"분석기간: {day_from}~{day_to} ({INSIGHT_DAYS}거래일 누적, 단위:주/억원)\n\n"
    raw += build_llm_table(df, g, signals) + "\n\n"        # ← 추가
    raw += "[연기금 순매수 TOP]\n" + signals["pension_buy"][
        ["종목명", "현재가", "연기금"]].to_string(index=False) + "\n\n"
    raw += "[연기금 순매도 TOP]\n" + signals["pension_sell"][
        ["종목명", "현재가", "연기금"]].to_string(index=False) + "\n\n"

    rev = signals["pension_reversal"]
    if not rev["sell_to_buy"].empty:
        raw += "[연기금 급반전: 팔다가 오늘 급매수]\n" + rev["sell_to_buy"][
            ["종목명", "현재가", "직전금액억", "오늘금액억"]].to_string(index=False) + "\n\n"
    if not rev["buy_to_sell"].empty:
        raw += "[연기금 급반전: 사다가 오늘 급매도]\n" + rev["buy_to_sell"][
            ["종목명", "현재가", "직전금액억", "오늘금액억"]].to_string(index=False) + "\n\n"
            
    raw += "[트리플매집+바닥권]\n" + signals["triple_bottom"][
        ["종목명", "현재가", "가격위치", "외국인", "투신", "사모", "개인",
         "스마트머니금액억", "꾸준함점수"]].to_string(index=False) + "\n\n"
    raw += "[설거지경보]\n" + signals["danger"][
        ["종목명", "현재가", "가격위치", "개인", "외국인", "투신", "사모",
         "개인금액억"]].to_string(index=False)

    flow_text = build_flow_summary(df)                          # 투자자별 자금 흐름 (코드로 계산)
    try:
        lion_text = format_lion(compute_lion_stages(df))        # 사자 신호: 대기·사냥·털기·경계 (코드로 계산)
    except Exception as e:
        print(f"⚠️ 사자 신호 계산 실패: {e}")
        lion_text = ""
    head = flow_text + ("\n\n" + lion_text if lion_text else "")
    insight_text = head + "\n\n" + insight_text                 # 텔레그램: AI 리포트 아래 맨 위에 표시
    raw = head.replace("*", "") + "\n\n" + raw                  # LLM에도 전달 (맨 위)
    return insight_text, raw, signals

def compute_pension_1day(df: pd.DataFrame) -> dict:
    """연기금 최근 1거래일 단독 순매수/순매도 TOP8 (5일 누적과 별개)"""
    latest_day = df["날짜"].max()
    d = df[df["날짜"] == latest_day].copy()
    d["연기금금액억"] = d["연기금"] * d["종가"] / 1e8
    top_buy = d[d["연기금"] > 0].sort_values("연기금금액억", ascending=False).head(8)
    top_sell = d[d["연기금"] < 0].sort_values("연기금금액억", ascending=True).head(8)
    return {"buy": top_buy, "sell": top_sell, "day": int(latest_day)}

if __name__ == "__main__":
    text, raw, _ = build_insight()
    print(text)