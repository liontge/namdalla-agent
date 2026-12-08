"""
Supabase 연동 — 구글시트 대체
"""
from supabase import create_client
import config

_client = None

def get_client():
    global _client
    if _client is None:
        _client = create_client(config.SUPABASE_URL, config.SUPABASE_KEY)
    return _client

def upsert_investor_trend(row: dict):
    """row: {date, code, name, close, individual, foreigner, trust, pe_fund, pension}"""
    get_client().table("investor_trend").upsert(row, on_conflict="date,code").execute()

def _fetch_all(table_name: str) -> list[dict]:
    """Supabase 기본 1000행 제한을 넘어서도 전체를 다 가져오도록 페이지네이션 처리"""
    all_rows = []
    page_size = 1000
    start = 0
    while True:
        res = get_client().table(table_name).select("*") \
            .range(start, start + page_size - 1).execute()
        if not res.data:
            break
        all_rows.extend(res.data)
        if len(res.data) < page_size:
            break
        start += page_size
    return all_rows

def fetch_investor_trend() -> list[dict]:
    return _fetch_all("investor_trend")

def count_trend_rows(date: int) -> int:
    """해당 거래일의 investor_trend 저장 건수 (수집 완료 확인용)"""
    res = get_client().table("investor_trend").select("code", count="exact").eq("date", date).execute()
    return getattr(res, "count", None) or len(res.data or [])
    
def upsert_daily_signal_log(row: dict):
    get_client().table("daily_signal_log").upsert(row, on_conflict="date").execute()

def fetch_daily_signal_log(limit_days: int = 30) -> list[dict]:
    res = (get_client().table("daily_signal_log")
           .select("*").order("date", desc=True).limit(limit_days).execute())
    return res.data