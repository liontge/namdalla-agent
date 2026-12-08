"""사자 신호 백테스트 + 임계값 그리드 (읽기 전용: DB 조회만, 텔레그램/DB 쓰기 없음)

실행: python -u backtest_pension.py            (기본 임계값 + 그리드)
방법: 각 거래일 t까지의 데이터만으로 insight.compute_lion_stages 판정 -> t 종가 대비 +1/+3/+5/+10일 수익률.
      초과수익 = 같은 날 수집 종목 전체 평균 수익률 대비.
한계: 수집 종목군이 날마다 달라(조건검색) 미래 종가가 없는 건 제외됨. 5일/10일 수익률은 구간이 겹쳐 표본이 독립이 아님.
"""
import sys

import numpy as np
import pandas as pd

import insight

HORIZONS = (1, 3, 5, 10)
STAGES = ("대기", "사냥", "털기", "경계")
HEAVY_GRID = (4, 6, 8, 10, 12)
MINEOK_GRID = (10, 20, 40)
TRAIN_RATIO = 0.6
MIN_N = 30


def build_forward(df):
    close = df.pivot_table(index="날짜", columns="종목명", values="종가", aggfunc="last").sort_index()
    fwd = {k: (close.shift(-k) / close - 1) * 100 for k in HORIZONS}
    bench = {k: fwd[k].mean(axis=1) for k in HORIZONS}
    return close, fwd, bench


def prep(sub):
    """compute_lion_stages와 같은 방식의 금액(억원) 피벗 + 평소 하루 규모(중앙값)"""
    pv = lambda s: (s * sub["종가"] / 1e8).groupby([sub["날짜"], sub["종목명"]]).sum().unstack().sort_index().fillna(0)
    inst = pv(sub["연기금"] + sub["투신"] + sub["사모펀드"])
    d = dict(inst=inst, frg=pv(sub["외국인"]), ind=pv(sub["개인"]), pen=pv(sub["연기금"]))
    d["base_i"] = inst.iloc[:-5].abs().median()
    d["base_pen"] = d["pen"].iloc[:-5].abs().median()
    return d


def _out(flag, label):
    s = flag[flag]
    return pd.DataFrame({"종목명": s.index, "단계": label})


def variant_inst(sub, heavy=8, min_eok=20):          # 기관 매집 (개인 조건 제거)
    d = prep(sub)
    f = (d["inst"].tail(5) > 0).sum() >= 4
    return _out(f & (d["inst"].tail(5).sum() >= (d["base_i"] * heavy).clip(lower=min_eok)), "기관매집")


def variant_pension(sub, heavy=8, min_eok=10):       # 연기금만
    d = prep(sub)
    f = (d["pen"].tail(5) > 0).sum() >= 4
    return _out(f & (d["pen"].tail(5).sum() >= (d["base_pen"] * heavy).clip(lower=min_eok)), "연기금매집")


def variant_inst_frg(sub, heavy=8, min_eok=20):      # 기관 + 외국인 동반 매수
    d = prep(sub)
    f = ((d["inst"].tail(5) > 0).sum() >= 4) & ((d["frg"].tail(5) > 0).sum() >= 4) & (d["frg"].tail(5).sum() > 0)
    return _out(f & (d["inst"].tail(5).sum() >= (d["base_i"] * heavy).clip(lower=min_eok)), "기관+외인")


def variant_inst_sell(sub, heavy=8, min_eok=20):     # 기관 매도 (개인 조건 제거) — 회피/역방향 확인
    d = prep(sub)
    f = (d["inst"].tail(5) < 0).sum() >= 4
    return _out(f & (d["inst"].tail(5).sum() <= -(d["base_i"] * heavy).clip(lower=min_eok)), "기관매도")


def variant_inst_ind_buy(sub, heavy=8, min_eok=20):  # 기관·개인 동반 매수
    d = prep(sub)
    f = ((d["inst"].tail(5) > 0).sum() >= 4) & ((d["ind"].tail(5) > 0).sum() >= 4)
    return _out(f & (d["inst"].tail(5).sum() >= (d["base_i"] * heavy).clip(lower=min_eok)), "기관+개인")


VARIANTS = {"기관매집": variant_inst, "연기금매집": variant_pension, "기관+외인": variant_inst_frg,
            "기관매도": variant_inst_sell, "기관+개인": variant_inst_ind_buy}


def collect(df, close, fwd, bench, heavy=8, min_eok=20, stage_fn=None):
    insight.LION_HEAVY, insight.LION_MIN_EOK = heavy, min_eok
    dates = sorted(df["날짜"].unique())
    rows = []
    for i in range(24, len(dates)):
        t = dates[i]
        sub = df[df["날짜"].isin(dates[i - 24:i + 1])]
        st = stage_fn(sub) if stage_fn else insight.compute_lion_stages(sub)
        if st.empty:
            continue
        for name, stage in zip(st["종목명"], st["단계"]):
            if pd.isna(close.at[t, name]):
                continue
            r = {"날짜": t, "종목명": name, "단계": stage}
            for k in HORIZONS:
                r[f"r{k}"] = fwd[k].at[t, name]
                r[f"x{k}"] = r[f"r{k}"] - bench[k].at[t]
            rows.append(r)
    return pd.DataFrame(rows), dates[24:]


def summarize(sig, stages, h):
    s = sig[sig["단계"].isin(stages)].dropna(subset=[f"r{h}"])
    if s.empty:
        return dict(n=0, mean=np.nan, excess=np.nan, win=np.nan)
    return dict(n=len(s), mean=s[f"r{h}"].mean(), excess=s[f"x{h}"].mean(), win=(s[f"x{h}"] > 0).mean() * 100)


def fmt(d):
    return f"n={d['n']:>4}  평균 {d['mean']:+.2f}%  초과 {d['excess']:+.2f}%  초과>0 {d['win']:.0f}%" if d["n"] else "n=   0"


def variants_main():
    df = insight.load_trend_data()
    close, fwd, bench = build_forward(df)
    print(f"{'변형':<8}{'HEAVY':>6} | {'n':>5} {'+3일':>7} {'+5일':>7} {'+10일':>7} {'+5일>0':>7} | 전반 +5일(n)  후반 +5일(n)")
    for name, fn in VARIANTS.items():
        for hv in (4, 8):
            s, sd = collect(df, close, fwd, bench, stage_fn=lambda sub, fn=fn, hv=hv: fn(sub, heavy=hv))
            if s.empty:
                print(f"{name:<8}{hv:>6} | 신호 없음")
                continue
            mid = sd[len(sd) // 2]
            a, b = s[s["날짜"] < mid], s[s["날짜"] >= mid]
            r = {h: summarize(s, tuple(s["단계"].unique()), h) for h in (3, 5, 10)}
            ra, rb = summarize(a, tuple(s["단계"].unique()), 5), summarize(b, tuple(s["단계"].unique()), 5)
            print(f"{name:<8}{hv:>6} | {r[5]['n']:>5} {r[3]['excess']:>+7.2f} {r[5]['excess']:>+7.2f} {r[10]['excess']:>+7.2f} "
                  f"{r[5]['win']:>6.0f}% | {ra['excess']:>+7.2f}({ra['n']})  {rb['excess']:>+7.2f}({rb['n']})")
    insight.LION_HEAVY, insight.LION_MIN_EOK = 8, 20


def control_main(h=5, edges=(-3, 3, 8)):
    """직전 5일 등락률 구간별로, 같은 날·같은 구간 종목 평균 대비 초과수익(통제 초과)을 본다."""
    df = insight.load_trend_data()
    close, fwd, bench = build_forward(df)
    prior = (close / close.shift(5) - 1) * 100
    bucket = lambda v: np.nan if pd.isna(v) else int(np.searchsorted(edges, v))
    names = ["<-3%", "-3~3%", "3~8%", ">8%"]
    bk = prior.applymap(bucket)
    # 같은 날·같은 구간 전체 종목 평균 (통제 기준)
    f = fwd[h]
    ctrl = {b: f.where(bk == b).mean(axis=1) for b in range(len(names))}
    print(f"[전체 종목] 직전5일 구간별 +{h}일 평균 (시장 자체의 반전/모멘텀)")
    for b in range(len(names)):
        print(f"  {names[b]:<7} {f.where(bk == b).stack().mean():+.2f}%  (n={f.where(bk == b).stack().size})")
    for name, fn in (("기관매집", variant_inst), ("연기금매집", variant_pension)):
        s, sd = collect(df, close, fwd, bench, stage_fn=lambda sub, fn=fn: fn(sub, heavy=8))
        s["b"] = [bucket(prior.at[t, n]) for t, n in zip(s["날짜"], s["종목명"])]
        s["c"] = [r - ctrl[b].at[t] if not pd.isna(b) else np.nan for r, b, t in zip(s[f"r{h}"], s["b"], s["날짜"])]
        mid = sd[len(sd) // 2]
        print(f"\n[{name}] 직전5일 구간별  (원초과=전체평균 대비 / 통제초과=같은 구간 평균 대비)")
        for b in range(len(names)):
            x = s[(s["b"] == b)].dropna(subset=[f"r{h}", "c"])
            if len(x) == 0:
                continue
            a, z = x[x["날짜"] < mid], x[x["날짜"] >= mid]
            print(f"  {names[b]:<7} n={len(x):>4}  원초과 {x[f'x{h}'].mean():+.2f}%  통제초과 {x['c'].mean():+.2f}%  "
                  f"통제>0 {(x['c'] > 0).mean() * 100:.0f}% | 전반 {a['c'].mean():+.2f}({len(a)}) 후반 {z['c'].mean():+.2f}({len(z)})")
        y = s.dropna(subset=["c"])
        print(f"  전체    n={len(y):>4}  통제초과 {y['c'].mean():+.2f}%")
    insight.LION_HEAVY, insight.LION_MIN_EOK = 8, 20


def _nw_t(x, lag=4):
    """Newey-West t값 (겹치는 수익률 구간의 자기상관 보정)"""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    T = len(x)
    if T < 10:
        return np.nan
    e = x - x.mean()
    v = e @ e / T
    for j in range(1, lag + 1):
        v += 2 * (1 - j / (lag + 1)) * (e[j:] @ e[:-j]) / T
    return x.mean() / np.sqrt(v / T)


def robust_main(h=5):
    """강건성 검증: (1) 진입 t vs t+1 (2) 날짜별 횡단면 회귀(Fama-MacBeth)로 직전 1/5일 등락 연속 통제
       (3) Newey-West t값 (4) 신호 종목의 미래 종가 결측률(이탈 편향)"""
    df = insight.load_trend_data()
    close, fwd, bench = build_forward(df)
    p5 = (close / close.shift(5) - 1) * 100
    p1 = (close / close.shift(1) - 1) * 100
    sigs = {"사자(대기+사냥)": None, "경계": None, "기관매집": variant_inst, "연기금매집": variant_pension}
    print(f"+{h}일 수익률, 계수=같은 날 직전1·5일 등락 통제 후 신호 종목의 초과(%p), t=Newey-West(lag4)")
    print(f"{'신호':<14}{'진입':>4} | {'날짜수':>5} {'건수':>5} {'원초과':>7} {'t':>6} | {'통제계수':>7} {'t':>6} | 결측률(신호/전체)")
    for name, fn in sigs.items():
        if fn is None:
            s, _ = collect(df, close, fwd, bench, 8, 20)
            keep = ("대기", "사냥") if name.startswith("사자") else ("경계",)
            s = s[s["단계"].isin(keep)]
        else:
            s, _ = collect(df, close, fwd, bench, stage_fn=lambda sub, fn=fn: fn(sub, heavy=8))
        flag = pd.DataFrame(False, index=close.index, columns=close.columns)
        for t, n in zip(s["날짜"], s["종목명"]):
            flag.at[t, n] = True
        for lag in (0, 1):
            y = (close.shift(-(h + lag)) / close.shift(-lag) - 1) * 100       # t+lag 종가 진입, h일 보유
            raw, coef, nsig = [], [], 0
            for t in s["날짜"].unique():
                ok = y.loc[t].notna() & p5.loc[t].notna() & p1.loc[t].notna() & close.loc[t].notna()
                sg = flag.loc[t] & ok
                if sg.sum() < 2 or (ok & ~sg).sum() < 10:
                    continue
                yy = y.loc[t][ok].values
                raw.append(y.loc[t][sg].mean() - yy.mean())
                X = np.column_stack([np.ones(ok.sum()), sg[ok].values.astype(float), p5.loc[t][ok].values, p1.loc[t][ok].values])
                coef.append(np.linalg.lstsq(X, yy, rcond=None)[0][1])
                nsig += int(sg.sum())
            # 이탈 편향: 신호 종목 vs 그날 전체 종목의 t+h 종가 결측률
            body = close.index[:-(h + lag)]                                   # 끝부분은 미래가 없어 제외
            has_t = close.notna().loc[body]
            miss = y.isna().loc[body]
            miss_sig = miss[flag.loc[body] & has_t].stack().mean() * 100
            miss_all = miss[has_t].stack().mean() * 100
            print(f"{name:<14}{'t+' + str(lag):>4} | {len(raw):>5} {nsig:>5} {np.mean(raw):>+7.2f} {_nw_t(raw):>6.2f} | "
                  f"{np.mean(coef):>+7.2f} {_nw_t(coef):>6.2f} | {miss_sig:.0f}% / {miss_all:.0f}%")
    insight.LION_HEAVY, insight.LION_MIN_EOK = 8, 20


def main():
    if "--robust" in sys.argv:
        return robust_main()
    if "--control" in sys.argv:
        return control_main()
    if "--variants" in sys.argv:
        return variants_main()
    df = insight.load_trend_data()
    close, fwd, bench = build_forward(df)

    print(f"[기본값 LION_HEAVY=8, LION_MIN_EOK=20]  전체 기간")
    sig, sig_dates = collect(df, close, fwd, bench, 8, 20)
    for st in STAGES:
        for h in HORIZONS:
            print(f"  {st} +{h:>2}일  {fmt(summarize(sig, (st,), h))}")
    print(f"  (신호 판정 거래일 {len(sig_dates)}일, 신호 {len(sig)}건)\n")

    cut = sig_dates[int(len(sig_dates) * TRAIN_RATIO)]
    print(f"[그리드] 학습: ~{cut} 직전 / 검증: {cut}~  (기준: 대기+사냥 +5일 초과수익, 학습 n>={MIN_N})")
    print(f"{'HEAVY':>5} {'MIN억':>5} | {'학습 n':>6} {'학습 초과':>9} | {'검증 n':>6} {'검증 초과':>9} {'검증 승률':>8}")
    res = []
    for hv in HEAVY_GRID:
        for me in MINEOK_GRID:
            s, _ = collect(df, close, fwd, bench, hv, me)
            tr, te = s[s["날짜"] < cut], s[s["날짜"] >= cut]
            a, b = summarize(tr, ("대기", "사냥"), 5), summarize(te, ("대기", "사냥"), 5)
            res.append((hv, me, a, b))
            print(f"{hv:>5} {me:>5} | {a['n']:>6} {a['excess']:>+9.2f} | {b['n']:>6} {b['excess']:>+9.2f} {b['win']:>7.0f}%")
    insight.LION_HEAVY, insight.LION_MIN_EOK = 8, 20


if __name__ == "__main__":
    sys.exit(main())
