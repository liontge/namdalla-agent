"""
남달라 에이전트 설정
─────────────────────────────────────────
API 키는 같은 폴더의 .env 파일에 넣으세요 (이 파일 자체엔 실제 값 없음).

    D:\\pythonTrading\\.env  (메모장으로 새로 만들면 됩니다)
    ─────────────────────────────
    SLACK_TOKEN=xoxb-실제값
    CLAUDE_API_KEY=sk-ant-실제값

.env는 .gitignore에 넣어 절대 깃에 올리지 마세요.
"""
import os
from dotenv import load_dotenv

# override=True: 이미 설정된 OS 환경변수(예: 예전 setx로 등록된 값)보다
# .env 파일 값을 항상 우선시킨다. 기본값(False)이면 과거 registry에 남은
# 값이 계속 이겨서 .env를 아무리 바꿔도 반영이 안 되는 문제가 있었음.
load_dotenv(override=True)

# ── 인증 (.env에서 자동 로드) ────────────────
SLACK_TOKEN       = os.getenv("SLACK_TOKEN", "")
SLACK_CHANNEL     = os.getenv("SLACK_CHANNEL", "C0A83N7A90S")

LLM_PROVIDER   = os.getenv("LLM_PROVIDER", "gemini")   # "claude" 또는 "gemini"
CLAUDE_API_KEY    = os.getenv("CLAUDE_API_KEY", "")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
CLAUDE_API_KEY = os.getenv("CLAUDE_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
XAI_API_KEY    = os.getenv("XAI_API_KEY", "") 

GEMINI_MODELS = [
    "gemini-3.8-flash",
	"gemini-3.7-flash",
	"gemini-3.6-flash",
	"gemini-3.5-flash",
	"gemini-flash-lite-latest",
	"gemini-3.5-flash-lite",
	"gemini-3.1-flash-lite",
	"gemini-2.5-flash",
	"gemini-2.5-flash-lite",
]

CLAUDE_FAMILY = "haiku"               # "sonnet"으로 바꾸면 Sonnet 최신 버전 사용
CLAUDE_MODEL  = "claude-haiku-5-5"
CLAUDE_EFFORT = "low"

# ── 구글 시트 ────────────────────────────────
SPREADSHEET_ID    = "1otDhfW5tBU5Ic4OA6BWBPBLZ2YnVk-ZV7Z8BqPwKPmQ"
GID_LOG           = "562450449"     # 큰손 체결 탭
GID_TREND         = "1316081840"    # 투자자별 수급 탭
GOOGLE_CREDS      = r"D:\pythonTrading\credentials.json"

# ── 스케줄 ──────────────────────────────────
TIME_MORNING_REPORT = "06:00"       # 아침 리포트
TIME_DATA_COLLECT   = "18:32"       # 장 마감 후 수집

# ── 키움 API ─────────────────────────────────
SCREEN_NO         = "1000"
SCREEN_TREND      = "0796"
TR_SLEEP          = 3.6             # TR 간격 (1분 100건 제한)
TR_SLEEP_FAST     = 2.4

# 종목 필터
EXCLUDE_KEYWORDS  = ["리츠", "스팩", "삼성전자", "SK하이닉", "에스엠", "JYP",
                     "하이브", "엔터테인", "파라다이", "강원랜드", "LG디스플",
                     "호텔신라", "맥쿼리", "하이트진"]
EXCLUDE_CODES     = ["041510"]
ESSENTIAL_CODES   = ["005930", "000660", "005935"]   # 시장 벤치마크용 필수 수집

# ── 인사이트 파라미터 (investor_trend 기반) ─────
INSIGHT_DAYS      = 5     # 수급 누적 기준 거래일
PRICE_RANGE_DAYS  = 50     # 주가 위치(바닥권) 판단 기간
BOTTOM_ZONE_PCT   = 40     # 가격위치 40% 미만 = 바닥권
MIN_TRADING_DAYS  = 3      # 최소 데이터 존재 일수

# ── 큰손(대량체결) 파라미터 (log 시트 기반) ──────
# 3년치 장기 추세가 목표이나, 시트엔 수집 시작일부터 데이터가 쌓임.
# → "전체기간"은 시트에 있는 전체를, "최근기간"은 아래 일수만 사용.
BIGMONEY_RECENT_DAYS = 5   # 최근 추세 판단 기간 (거래일)
BIGMONEY_TOP_N       = 7   # 매집/이탈 랭킹 개수
BIGMONEY_MIN_DAYS    = 3    # 최소 데이터 존재 일수


SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID   = os.getenv("TELEGRAM_CHAT_ID", "")

MAX_POSITION_PCT = 70