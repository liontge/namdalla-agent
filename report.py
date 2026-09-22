"""
아침 리포트 생성 (Claude API + 웹검색)
─────────────────────────────────────────────────────
설계 원칙 (기존 Gemini 프롬프트의 문제점 개선):

  기존: LLM에게 수급 발굴 + 종목 추천 + X(트위터) 동향 + 밸류에이션
        스크리닝까지 전부 맡김 → 검증 불가한 내용이 섞일 위험 큼
  변경: ① 수급 수치는 insight.py가 로컬 계산 (100% 실데이터)
        ② Claude는 웹검색으로 확인 가능한 시황만 작성
        ③ 수급 해석은 '계산된 수치'에 대한 코멘트로 한정
        ④ 확인 불가한 항목(SNS 실시간 동향 등)은 프롬프트에서 제거
"""
import requests
from datetime import datetime
#from slack_sdk import WebClient
from telegram_notify import send_telegram

import config
#from config import (CLAUDE_API_KEY, SLACK_TOKEN, SLACK_CHANNEL)
from telegram_notify import send_telegram
from config import CLAUDE_API_KEY
from google import genai
from insight import build_insight
from bigmoney import build_bigmoney_insight

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
def list_available_models() -> list[str]:
    """사용 가능한 모델 목록을 조회해서 로그로 남긴다 (제미나이의 models.list()에 해당)"""
    try:
        res = requests.get(
            "https://api.anthropic.com/v1/models",
            headers={"x-api-key": CLAUDE_API_KEY, "anthropic-version": "2023-06-01"},
            timeout=15,
        )
        res.raise_for_status()
        models = [m["id"] for m in res.json().get("data", [])]
        print(f"--- 사용 가능한 모델 리스트 ---\n{models}\n------------------------------")
        return models
    except Exception as e:
        print(f"⚠️ 모델 리스트 조회 실패: {e}")
        return []



def _build_prompt(today: str, raw_data: str, raw_bigmoney: str) -> str:
    return f"""당신은 매일 아침 수급 데이터 기반 시황 브리핑을 발행하는 애널리스트 '남달라'입니다. 오늘은 {today}입니다.
이 리포트를 구독하는 형님들이 출근길에 읽을 아침 리포트를 작성하세요. 독자를 지칭할 땐 "형님들"이라는 표현을 자연스럽게 쓰세요.

[절대 원칙 — 신뢰성]
1. 웹검색으로 확인한 내용만 사실로 서술합니다. 검색 결과에 없는 수치·날짜·기업명은 쓰지 않습니다.
2. 확인되지 않았거나 상충하는 정보는 "확인 필요" 또는 "추정"으로 명시합니다.
3. 언급하는 기업은 반드시 실존 상장사여야 하며, 티커/종목코드는 검색으로 확인한 것만 씁니다.
4. 아래 [로컬 수급 데이터]는 키움 API에서 수집한 실측치입니다. 이 수치를 임의로 바꾸거나 새 수치를 만들지 마세요.
5. 매수/매도 지시가 아닌 관찰과 해석을 제공합니다. 최종 판단은 투자자 본인의 몫임을 전제합니다.
6. 이 리포트는 다수의 구독자에게 동일하게 발송되며 개인별 투자 성향·자금 상황을 반영하지 않습니다. 최종 투자 판단과 그에 따른 책임은 형님들 각자에게 있습니다.

[섹션 구성]

🌏 **밤사이 글로벌 시황** (웹검색 필수)
- 미 증시 마감 결과와 핵심 동인 2~3가지. 지수 나열이 아니라 '왜 움직였는지' 중심.
- 국내 증시에 영향을 줄 수 있는 이벤트(연준 발언, 환율, 유가, 반도체 업황 등) 1~2개.
- 오늘 예정된 주요 일정(실적 발표, 경제지표)이 검색되면 포함.

🇰🇷 **국내 시장 체크포인트** (웹검색 필수)
- 전일 코스피/코스닥 마감 요약과 외국인·기관 동향.
- 오늘 장에서 주목할 변수 1~2개.

🔍 **수급 데이터 해석** (아래 로컬 데이터 기반)
- [트리플매집+바닥권] 상위 종목 중 2~3개를 골라, 각 종목에 대해:
  · 최근 뉴스/공시를 웹검색해서 매집 배경으로 추정되는 재료가 있는지 확인
  · 재료가 검색되지 않으면 "매집 배경 미확인 — 수급만으로 관찰 대상"이라고 솔직하게 표기
- [설거지경보] 종목에 대해 개인 수급 쏠림 리스크 한 줄 코멘트.
- 데이터에 없는 종목을 새로 추천하지 마세요.

🐋 **큰손 대량체결 해석** (1억 초과 대량체결 데이터 기반, 주체 구분 없음)
- [큰손 집중매수] 종목과 위 [트리플매집] 종목이 겹치는 경우, "수급+대량체결 이중 확인"으로 강조.
- [큰손 집중매도/이탈] 종목 중 눈에 띄는 곳이 있으면 이탈 배경(뉴스) 확인 시도, 없으면 미확인 표기.
- 이 데이터는 매수자가 외국인인지 기관인지 개인인지 구분하지 못한다는 한계를 인지하고 서술하세요.



🎯 **오늘의 관심종목 — 교차검증**
- 위에서 다룬 모든 로컬 데이터(트리플매집+바닥권, 트리플매집 전체, 쌍끌이+바닥권, 꾸준함 랭킹, 큰손 집중매수, 연기금 순매수 TOP)를 다시 살펴보고, **두 개 이상의 카테고리에 동시에 등장하는 종목**이 있으면 짚어주세요.
- 겹치는 종목이 여러 개면 그중 지속일(꾸준함점수)이 가장 높은 종목 1~2개를 우선하세요.
- 겹치는 종목이 하나도 없으면 억지로 만들지 말고 "오늘은 교차 확인되는 종목 없음"이라고 솔직히 말하세요.
- 반드시 "왜 겹치는지"(예: 수급도 매수, 대량체결도 매수, 지속일도 높음)를 한 문장으로 근거 제시하세요.
- 이건 매수 추천이 아니라 데이터상 신호가 겹치는 관찰 결과입니다. "무조건", "확실히" 같은 단정적 표현 대신 "~로 보인다", "~할 가능성" 같은 표현을 쓰고, 최종 판단은 투자자 본인 몫이라는 점을 명시하세요.

📌 **오늘의 관전 포인트** (3줄 이내)
- 위 내용을 종합한 핵심 요약.

[로컬 수급 데이터 — 키움 API 실측치, 개인/외국인/투신/사모/연기금]
{raw_data}

[로컬 큰손 데이터 — 1억 초과 대량체결 누적, 주체 구분 없음]
{raw_bigmoney}

[형식 규칙]
- 슬랙 메시지용: 볼드(*텍스트*), 이모지 활용, 가로선/테이블 금지, 세로 리스트 구조.
- 담백하고 직설적인 문체. 과장 표현("주옥같은", "정밀 타격" 등) 금지.
- 전체 길이는 슬랙 1개 메시지에 들어가도록 조절.
"""

def _build_weekend_prompt(today: str) -> str:
    return f"""당신은 매일 아침 수급 데이터 기반 시황 브리핑을 발행하는 애널리스트 '남달라'입니다. 오늘은 {today}입니다.
주말 동안 있었던 일을 정리해서, 형님들이 월요일 장 대응에 참고할 브리핑을 작성하세요. 독자를 지칭할 땐 "형님들"이라는 표현을 자연스럽게 쓰세요.

[절대 원칙 — 신뢰성]
1. 웹검색으로 확인한 내용만 사실로 서술합니다. 검색 결과에 없는 수치·날짜·기업명은 쓰지 않습니다.
2. 확인되지 않았거나 상충하는 정보는 "확인 필요" 또는 "추정"으로 명시합니다.
3. 언급하는 사건/기업은 반드시 실존해야 하며, 확인된 것만 씁니다.
4. 예측이 아닌 관찰과 대응 포인트를 제공합니다. 최종 판단은 투자자 본인의 몫입니다.
5. 이 리포트는 다수의 구독자에게 동일하게 발송되며 개인별 투자 성향·자금 상황을 반영하지 않습니다. 최종 투자 판단과 그에 따른 책임은 형님들 각자에게 있습니다.

[섹션 구성]

🌍 **주말 동안 있었던 주요 이슈** (웹검색 필수)
- 지정학적 이슈(분쟁, 제재, 군사행동 등), 주요국 정책 발표, 중요 경제지표·실적 발표 등
- 각 이슈가 확인된 사실인지, 아직 진행 중/불확실한 사안인지 구분해서 서술
- 이슈별로 국내·글로벌 증시에 어떤 영향을 줄 수 있는지 한 줄씩 코멘트

🇰🇷 **월요일 장 대응 포인트**
- 위 이슈 중 월요일 개장 직후 가장 먼저 주목해야 할 것 1~3개
- 영향받을 수 있는 섹터가 있다면 언급 (실존 확인된 것만, 특정 종목 단정 추천은 금지)
- 변동성이 커질 수 있는 신호가 있다면 짚어주되 "~할 가능성", "~로 보임" 같은 표현 사용

📌 **한 줄 요약**
- 월요일 아침 가장 먼저 체크해야 할 것 하나만.

[형식 규칙]
- 슬랙 메시지용: 볼드(*텍스트*), 이모지 활용, 가로선/테이블 금지, 세로 리스트 구조.
- 담백하고 직설적인 문체. 과장 표현 금지.
"""

def call_claude(prompt: str) -> str | None:
    """Claude Messages API 호출 — 모델 순차 폴백"""
    headers = {
        "x-api-key": CLAUDE_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    available = list_available_models()

    for model_name in config.CLAUDE_MODELS:
        if available and model_name not in available:
            print(f"> {model_name} 계정에서 사용 불가, 다음 모델로 스킵")
            continue

        body = {
            "model": model_name,
            "max_tokens": 4000,
            "messages": [{"role": "user", "content": prompt}],
            "tools": [{"type": "web_search_20250305", "name": "web_search",
                       "max_uses": 8}],
        }
        try:
            print(f"> {model_name} 호출 시도 중...")
            res = requests.post(ANTHROPIC_URL, headers=headers, json=body,
                                timeout=300)
            if res.status_code == 400:
                print(f"   400 상세: {res.text}")
            res.raise_for_status()
            data = res.json()
            print(f"✅ {model_name} 성공!")
            return "".join(
                block.get("text", "")
                for block in data.get("content", [])
                if block.get("type") == "text"
            )
        except Exception as e:
            print(f"> {model_name} 실패: {e}, 다음 모델로")
            continue

    print("❌ 모든 모델 호출 실패")
    return None

def call_gemini(prompt: str) -> str | None:
    """Gemini 호출 — 모델 순차 폴백 (기존 main.py 로직 재사용)"""
    if not config.GEMINI_API_KEY:
        print("❌ GEMINI_API_KEY가 .env에 없습니다")
        return None

    client = genai.Client(api_key=config.GEMINI_API_KEY)

    for model_name in config.GEMINI_MODELS:
        try:
            print(f"> {model_name} 호출 시도 중...")
            response = client.models.generate_content(model=model_name, contents=prompt)
            if response and response.text:
                print(f"✅ {model_name} 성공!")
                return response.text
        except Exception as e:
            err = str(e)
            if "429" in err:
                print(f"> {model_name} 할당량 초과, 다음 모델로")
            elif "404" in err:
                print(f"> {model_name} 지원 종료, 다음 모델로")
            else:
                print(f"> {model_name} 오류: {e}, 다음 모델로")
            continue

    print("❌ 모든 Gemini 모델 호출 실패")
    return None


def send_morning_report():
    today = datetime.now().strftime("%Y-%m-%d (%A)")
    is_weekend = datetime.now().weekday() >= 5   # 5=토, 6=일
    print(f"> 리포트 생성 시작: {datetime.now()} ({'주말모드' if is_weekend else '평일모드'})")

    if is_weekend:
        prompt = _build_weekend_prompt(today)
        if config.LLM_PROVIDER == "gemini":
            ai_text = call_gemini(prompt)
        else:
            ai_text = call_claude(prompt)
        if not ai_text:
            ai_text = "⚠️ 주말 브리핑 생성 실패"

        report = (
            ai_text
            + "\n\n📰 *실시간 속보*\n"
            + "• [연합인포맥스 실시간](https://news.einfomax.co.kr/news/articleList.html)\n"
            + "• [뉴욕/해외시황](https://news.einfomax.co.kr/news/articleList.html?sc_section_code=S1N21)\n"
        )
        send_telegram(report)
        return   # 주말엔 여기서 종료 — 아래 평일 로직 실행 안 함

    pension_signals, bigmoney_signals = None, None

    # 1. 로컬 수급 분석 (결정론적 계산)
    try:
        insight_text, raw_data, pension_signals = build_insight()
    except Exception as e:
        print(f"❌ 수급 분석 실패: {e}")
        insight_text, raw_data = "⚠️ 수급 데이터 분석 실패 — 시트 연결 확인 필요", "데이터 없음"

    # 1-1. 큰손 대량체결 분석 (결정론적 계산)
    try:
        bigmoney_text, raw_bigmoney, bigmoney_signals  = build_bigmoney_insight()
    except Exception as e:
        print(f"❌ 큰손 데이터 분석 실패: {e}")
        bigmoney_text, raw_bigmoney = "⚠️ 큰손 데이터 분석 실패 — 시트 연결 확인 필요", "데이터 없음"

    comparison_text = ""
    if pension_signals and bigmoney_signals:
        try:
            from daily_log import save_daily_signal_log
            save_daily_signal_log(pension_signals, bigmoney_signals)
        except Exception as e:
            print(f"⚠️ daily_signal_log 저장 실패: {e}")

        #try:
        #    from trend import build_price_comparison
        #    comparison_text = build_price_comparison(pension_signals, bigmoney_signals, days_ago=5)
        #except Exception as e:
        #    print(f"⚠️ 종가 추적 비교 실패: {e}")


    # 2. Claude 시황 + 해석
    #ai_text = call_claude(_build_prompt(today, raw_data, raw_bigmoney))
    # 2. 시황 + 해석 (config.LLM_PROVIDER로 스위칭)
    prompt = _build_prompt(today, raw_data, raw_bigmoney)
    if config.LLM_PROVIDER == "gemini":
        ai_text = call_gemini(prompt)
    else:
        ai_text = call_claude(prompt)
        
    if not ai_text:
        ai_text = "⚠️ 시황 생성 실패 — 수급 데이터만 전송합니다."

    # 3. 조립 후 슬랙 전송
    report = (
        ai_text
        + "\n\n" + insight_text
        + "\n\n" + bigmoney_text
        + comparison_text
        + "\n\n📰 *실시간 속보*\n"
        + "• [연합인포맥스 실시간](https://news.einfomax.co.kr/news/articleList.html)\n"
        + "• [뉴욕/해외시황](https://news.einfomax.co.kr/news/articleList.html?sc_section_code=S1N21)\n"
    )

    send_telegram(report)


if __name__ == "__main__":
    send_morning_report()
