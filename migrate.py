"""
구글시트 → Supabase 1회성 마이그레이션
─────────────────────────────────────────────
기존에 구글시트(investor_trend, log 탭)에 쌓아둔 과거 데이터를
Supabase로 그대로 옮긴다. upsert 방식이라 여러 번 실행해도
같은 (날짜, 종목)은 덮어쓰기만 되고 중복되지 않는다.

실행: python migrate.py
"""
import io
import requests
import pandas as pd

import config
import db

BUCKET_LABELS = ["5억이하", "10억이하", "20억이하", "50억이하", "50억초과"]


def _read_sheet_csv(gid: str) -> pd.DataFrame:
    url = (f"https://docs.google.com/spreadsheets/d/{config.SPREADSHEET_ID}"
           f"/export?format=csv&gid={gid}")
    res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    res.raise_for_status()
    df = pd.read_csv(io.StringIO(res.content.decode("utf-8", errors="ignore")))
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _clean_code(code: str) -> str:
    code = str(code).replace("'", "").strip()
    return code.zfill(6) if code.isdigit() else code


def migrate_investor_trend():
    print("📥 investor_trend 시트 읽는 중...")
    df = _read_sheet_csv(config.GID_TREND)

    df["날짜"] = pd.to_numeric(df["날짜"], errors="coerce")
    df = df.dropna(subset=["날짜"])
    df["날짜"] = df["날짜"].astype(int)
    df["종목코드"] = df["종목코드"].apply(_clean_code)
    df["종목명"] = df["종목명"].astype(str).str.strip()
    df = df[~df["종목명"].isin(["nan", "None", "", "미확인"])]

    for c in ["종가", "개인", "외국인", "투신", "사모펀드", "연기금"]:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    df = df[df["종가"] > 0]
    df = df.drop_duplicates(subset=["날짜", "종목명"], keep="last")

    rows = [{
        "date": int(r["날짜"]), "code": r["종목코드"], "name": r["종목명"],
        "close": float(r["종가"]), "individual": int(r["개인"]),
        "foreigner": int(r["외국인"]), "trust": int(r["투신"]),
        "pe_fund": int(r["사모펀드"]), "pension": int(r["연기금"]),
    } for _, r in df.iterrows()]

    print(f"→ investor_trend {len(rows)}행 업로드 시작")
    _batch_upsert("investor_trend", rows)
    print("✅ investor_trend 마이그레이션 완료\n")


def migrate_bigmoney_log():
    print("📥 log 시트 읽는 중...")
    df = _read_sheet_csv(config.GID_LOG)

    df["날짜"] = pd.to_numeric(df["날짜"], errors="coerce")
    df = df.dropna(subset=["날짜"])
    df["날짜"] = df["날짜"].astype(int)
    df["종목코드"] = df["종목코드"].apply(_clean_code)
    df["종목명"] = df["종목명"].astype(str).str.strip()
    df = df[~df["종목명"].isin(["nan", "None", "", "미확인"])]

    num_cols = ["종가"]
    for lb in BUCKET_LABELS:
        for side in ("매수", "매도"):
            for metric in ("평균", "수량", "건수"):
                num_cols.append(f"{lb}{side}{metric}")
    for c in num_cols:
        df[c] = pd.to_numeric(df.get(c, 0), errors="coerce").fillna(0)
    df = df[df["종가"] > 0]
    df = df.drop_duplicates(subset=["날짜", "종목명"], keep="last")

    rows = []
    for _, r in df.iterrows():
        buckets = {}
        for lb in BUCKET_LABELS:
            for side_kr, side_en in (("매수", "buy"), ("매도", "sell")):
                buckets[f"{lb}_{side_en}"] = {
                    "avg": int(r[f"{lb}{side_kr}평균"]),
                    "vol": int(r[f"{lb}{side_kr}수량"]),
                    "cnt": int(r[f"{lb}{side_kr}건수"]),
                }
        rows.append({
            "date": int(r["날짜"]), "code": r["종목코드"], "name": r["종목명"],
            "close": float(r["종가"]), "buckets": buckets,
        })

    print(f"→ bigmoney_log {len(rows)}행 업로드 시작")
    _batch_upsert("bigmoney_log", rows)
    print("✅ bigmoney_log 마이그레이션 완료\n")


def _batch_upsert(table_name: str, rows: list, batch_size: int = 500):
    client = db.get_client()
    for i in range(0, len(rows), batch_size):
        chunk = rows[i:i + batch_size]
        client.table(table_name).upsert(chunk, on_conflict="date,code").execute()
        print(f"   {min(i + batch_size, len(rows))}/{len(rows)} 완료")


if __name__ == "__main__":
    migrate_investor_trend()
    migrate_bigmoney_log()
    print("🎉 마이그레이션 완료 — Supabase Table Editor에서 확인해보세요")
