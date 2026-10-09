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
from google.genai import types
from insight import build_insight
from bigmoney import build_bigmoney_insight
from datetime import datetime, timedelta
from market_calendar import is_market_open

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
_used_model = {"name": ""}   # 시황을 실제로 작성한 모델

def _model_header() -> str:
    name = _used_model["name"]
    return f"🤖 작성 모델: {name}\n\n" if name else ""
    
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
    return f"""당신은 매일 아침 수급 데이터를 해석해 인사이트를 발굴하는 애널리스트 '남달라'입니다. 오늘은 {today}입니다.
구독자가 출근길에 폰으로 읽는 아침 리포트를 작성하세요. 짧고 간결해야 합니다.

[이 리포트의 목적]
구독자가 가장 궁금해하는 것은 "큰 자금이 지금 어느 방향으로 흐르고, 무엇을 사고 무엇을 팔고 있는가"입니다. 중요도 순서는 다음과 같습니다.
1순위 연기금: 무엇을 사고 무엇을 팔고 있는가. 최근 방향이 바뀐 종목(반전)이 있는가.
1순위 투신·사모펀드: 연기금이 사는 종목을 같이 사고 있는가 (기관 동반 매수).
2순위 외국인: 위 종목에 동참하는가, 반대로 파는가.
3순위 개인: 순매도 중인지만 봅니다. 개인 순매도는 "손바뀜 중"이라는 보조 근거로, 개인 순매수 쏠림은 설거지 위험 신호로만 짧게 씁니다.
핵심은 숫자 나열이 아니라 데이터에서 찾아낸 인사이트이고, 큰손 자금의 방향이 한눈에 보여야 합니다. 수치 표와 '큰손 자금 흐름' 블록은 이 리포트 아래에 그대로 함께 발송되니, 수치를 길게 반복하지 마세요.

[절대 원칙 — 신뢰성]
1. 이 리포트는 아래 [로컬 수급 데이터]와 [로컬 큰손 데이터]만으로 작성합니다. 수치를 바꾸거나 새로 만들지 마세요. 표에 없는 종목은 언급하지 마세요.
2. 뉴스, 공시, 실적, 지수, 해외 증시, 종목의 재료나 원인 등 데이터에 없는 외부 정보는 쓰지 마세요. 이유를 알 수 없으면 추측하지 말고 "수급상으로만 관찰"이라고 쓰세요.
3. 데이터의 '최근 거래일'은 오늘이 아니라 직전 거래일입니다. "오늘 매수"가 아니라 "전일" 또는 "최근 거래일"로 쓰세요.
4. 매수·매도 지시가 아니라 관찰과 해석을 제공합니다. "무조건", "확실히" 같은 단정 표현은 쓰지 마세요.
5. 업종·테마는 널리 알려진 사업 분류로만 묶고, 분류가 확실한 종목만 묶으세요. 불확실하면 묶지 말고 종목 단위로 쓰세요. 분류는 해석일 뿐 표의 수치는 바꾸지 마세요.

[인사이트 발굴 규칙 — 표에서 아래 패턴을 찾으세요]
① 기관 동반 매수: 연기금·투신·사모 중 2~3개가 같은 종목을 사고 있고, 위치가 낮을수록 의미가 큽니다. (태그: 기관3주체매수, 기관2주체매수, 저위치)
② 연기금 반전: 태그(연기금반전매수, 연기금반전매도)가 있거나, 연기금1일 방향이 2·3일 누적 방향과 반대이고 규모가 의미 있는 종목입니다.
③ 연기금 기간별 흐름: 연기금1일·2일·3일·5일 누적을 비교해 구분하세요. 5일 합계의 대부분이 최근 하루에 몰렸으면 "하루 집중", 최근 2~3일 연속 같은 방향이면 "연속", 5일에 고르게 쌓였으면 "꾸준"입니다.
④ 연기금 매도 해석: 연기금이 파는데 위치가 높고 외국인·투신·사모도 같이 팔면 "고점 매물 출회", 투신·사모는 사는데 연기금만 팔면 "주체 간 엇갈림"입니다.
⑤ 엇갈림: 연기금은 사는데 외국인은 팔거나 개인이 사는 종목은 신뢰도를 낮춰 "엇갈림"이라고 쓰세요.
⑥ 손바뀜: 기관이 사고 개인이 파는 종목은 긍정적 보조 근거입니다. 반대로 기관이 팔고 개인이 사는 종목은 경계 신호입니다.
⑦ 큰손 대량체결: [로컬 큰손 데이터]의 집중매수 종목이 위 종목과 겹치면 "수급+대량체결 이중 확인"입니다. 이 데이터는 매수자가 누구인지 구분하지 못합니다.
⑧ 자금 방향: [로컬 수급 데이터] 맨 위 '큰손 자금 흐름' 블록의 방향과 판정을 그대로 따르고(뒤집지 마세요), 최근 거래일과 5일 기준이 같은 방향인지(지속) 다른지(전환)를 짚으세요.
뚜렷한 패턴이 없으면 억지로 만들지 말고 "뚜렷한 신호 없음"이라고 쓰세요. 패턴이 여러 개면 연기금 규모가 크고 위치가 낮은 종목을 우선하세요.

[출력 구성 — 이 순서와 형식을 그대로 지키세요]

🧭 *큰손 자금 흐름*
- 방향: 기관·외국인·개인이 사는지 파는지, 최근 거래일과 5일이 같은 방향인지 (한 줄)
- 유입: 연기금·기관 순매수가 몰리는 업종·테마 (대표 종목 2~3개)
- 유출: 연기금·기관 순매도가 몰리는 업종·테마 (대표 종목 2~3개)

📌 *핵심 인사이트*
- 종목 — 한 문장 (최대 3개)

🏦 *연기금*
*반전*
- 종목 — 5일 -468억 → 전일 +148억 (직전 방향 → 최근 방향)
*매수*
- 종목 5일 +금액억 · 패턴(하루 집중/연속/꾸준) · 위치 N%
*매도*
- 종목 5일 -금액억 · 패턴(하루 집중/연속/꾸준) · 위치 N%
(반전·매수·매도는 각각 종목 한 줄씩, 최대 3종목. 해당 종목이 없으면 "- 없음")

🤝 *기관 동반 매수*
- 3주체: 종목, 종목
- 2주체: 종목, 종목

🌐 *외국인*
- 매수세: 종목 +금액억, 종목 +금액억 (최대 3개)
- 매도세: 종목 -금액억, 종목 -금액억 (최대 3개)

🧑 *개인*
- 순매도: 종목, 종목 (기관 매수 종목 위주)
- 순매수 쏠림(경계): 종목, 종목

🌏 *한 줄 시황*
- 자금 흐름에서 읽히는 시장 분위기 한 문장

※ 수급 관찰·해석이며 매매 권유가 아닙니다.

[로컬 수급 데이터 — 키움 API 실측치]
{raw_data}

[로컬 큰손 데이터 — 1억 초과 대량체결 누적, 주체 구분 없음]
{raw_bigmoney}

[형식 규칙 — 텔레그램 메시지, 폰 화면 기준]
- 짧은 문장, 명사형 마무리로 씁니다. 한 줄은 40자 안팎으로 하고, 종목을 나열하는 줄만 예외입니다.
- 제목, 인사말, 분석기간 안내, 맨 끝 고정 문구 외의 면책 문구는 쓰지 마세요.
- 굵게는 *텍스트* (별표 1개)만 씁니다. 별표 2개(**), # 제목, 표, 가로선은 쓰지 마세요.
- 이모지는 위 구성의 제목에만 쓰고, 항목은 - 로 시작하는 세로 목록으로 씁니다.
- 전체 길이는 1,500자 이내.
"""

def _build_weekend_prompt(today: str, next_day: str) -> str:
    return f"""당신은 매일 아침 수급 데이터 기반 시황 브리핑을 발행하는 애널리스트 '남달라'입니다. 오늘은 {today}입니다.
휴장 동안 있었던 일을 정리해서, 형님들이 다음 영업일 장 대응에 참고할 브리핑을 작성하세요. 독자를 지칭할 땐 "형님들"이라는 표현을 자연스럽게 쓰세요.

[절대 원칙 — 신뢰성]
1. 웹검색으로 확인한 내용만 사실로 서술합니다. 검색 결과에 없는 수치·날짜·기업명은 쓰지 않습니다.
2. 확인되지 않았거나 상충하는 정보는 "확인 필요" 또는 "추정"으로 명시합니다.
3. 언급하는 사건/기업은 반드시 실존해야 하며, 확인된 것만 씁니다.
4. 예측이 아닌 관찰과 대응 포인트를 제공합니다. 최종 판단은 투자자 본인의 몫입니다.
5. 이 리포트는 다수의 구독자에게 동일하게 발송되며 개인별 투자 성향·자금 상황을 반영하지 않습니다. 최종 투자 판단과 그에 따른 책임은 형님들 각자에게 있습니다.

[섹션 구성]

🌍 **휴장 동안 있었던 주요 이슈** (웹검색 필수)
- 지정학적 이슈(분쟁, 제재, 군사행동 등), 주요국 정책 발표, 중요 경제지표·실적 발표 등
- 각 이슈가 확인된 사실인지, 아직 진행 중/불확실한 사안인지 구분해서 서술
- 이슈별로 국내·글로벌 증시에 어떤 영향을 줄 수 있는지 한 줄씩 코멘트

🇰🇷 **다음 영업일 장 대응 포인트**
- 위 이슈 중 다음 영업일 개장 직후 가장 먼저 주목해야 할 것 1~3개
- 영향받을 수 있는 섹터가 있다면 언급 (실존 확인된 것만, 특정 종목 단정 추천은 금지)
- 변동성이 커질 수 있는 신호가 있다면 짚어주되 "~할 가능성", "~로 보임" 같은 표현 사용

📌 **한 줄 요약**
- 다음 영업일 아침 가장 먼저 체크해야 할 것 하나만.

[형식 규칙]
- 슬랙 메시지용: 볼드(*텍스트*), 이모지 활용, 가로선/테이블 금지, 세로 리스트 구조.
- 담백하고 직설적인 문체. 과장 표현 금지.
"""


def call_gemini(prompt: str) -> str | None:
    """Gemini 호출 — 모델 순차 폴백 (기존 main.py 로직 재사용)"""
    if not config.GEMINI_API_KEY:
        print("❌ GEMINI_API_KEY가 .env에 없습니다")
        return None

    client = genai.Client(api_key=config.GEMINI_API_KEY)

    for model_name in config.GEMINI_MODELS:
        try:
            print(f"> {model_name} 호출 시도 중...")
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())]
                ),
            )
            if response and response.text:
                print(f"✅ {model_name} 성공!")
                _used_model["name"] = model_name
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


# ───── Claude(Sonnet) 시황 생성 블록 — patch_report.py가 report.py에 자동으로 넣습니다 ─────
import re as _re

_PRICE = {"sonnet": (2, 10), "haiku": (0.10, 0.50)}   # $/100만 토큰 (입력, 출력) — 추정용 (haiku는 공식 'From' 최저가)
SEARCH_USD = 0.01         # 웹검색 1회 = $10 / 1,000회


def _latest_claude(available: list, family: str = "haiku"):
    """계정 모델 목록에서 해당 계열(sonnet/haiku 등)의 최신 버전 ID"""
    best, best_v = None, ()
    for mid in available or []:
        m = _re.fullmatch(rf"claude-{family}-(\d+(?:-\d+)*)", mid)
        if not m:
            continue
        v = tuple(int(x) for x in m.group(1).split("-") if len(x) <= 3)   # 날짜(20251001)는 버전에서 제외
        if v and v > best_v:
            best, best_v = mid, v
    return best


def _claude_final_text(data: dict) -> str:
    """마지막 검색 이후의 text 블록만 사용 (검색 중 중간 멘트 제외)"""
    blocks = data.get("content", [])
    last_tool = -1
    for i, b in enumerate(blocks):
        if b.get("type") in ("server_tool_use", "web_search_tool_result"):
            last_tool = i
    pre = sum(len(b.get("text", "")) for b in blocks[:last_tool + 1] if b.get("type") == "text")
    if pre > 500:
        print(f"   ⚠️ 검색 이전에 작성된 텍스트 {pre}자는 제외됨 (프롬프트의 '검색 후 한 번에 작성' 지시 확인)")
    text = "".join(b.get("text", "") for b in blocks[last_tool + 1:] if b.get("type") == "text").strip()
    if not text:   # 안전장치
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
    return text


def _claude_sources(data: dict, limit: int = 8) -> str:
    """인용된 출처(제목+링크)를 중복 없이 모아 하단 문구로"""
    seen, lines = set(), []
    for b in data.get("content", []):
        for c in b.get("citations", []) or []:
            url = c.get("url")
            if not url or url in seen:
                continue
            seen.add(url)
            title = c.get("title") or url
            for ch in "[]()*_`":
                title = title.replace(ch, "")
            lines.append(f"• [{title.strip()[:60]}]({url})")
            if len(lines) >= limit:
                break
        if len(lines) >= limit:
            break
    return ("\n\n📎 출처\n" + "\n".join(lines)) if lines else ""


def call_claude(prompt: str, search: bool = False) -> str | None:
    """Claude Sonnet(계정에서 보이는 최신 버전)으로 시황 작성.
    실패하면(크레딧 소진 포함) None을 돌려주고, 호출부(_generate)가 Gemini로 넘어간다."""
    headers = {"x-api-key": config.CLAUDE_API_KEY,
               "anthropic-version": "2023-06-01",
               "content-type": "application/json"}
    available = list_available_models()
    family = getattr(config, "CLAUDE_FAMILY", "haiku")
    model_name = _latest_claude(available, family) or getattr(config, "CLAUDE_MODEL", "claude-haiku-5-5")

    messages = [{"role": "user", "content": prompt}]
    tot = {"in": 0, "out": 0, "search": 0}
    last_body = ""
    try:
        print(f"> {model_name} 호출 시도 중...")
        data = {}
        for _ in range(6):   # 검색이 길어져 pause_turn이면 이어서 호출
            body = {"model": model_name, "max_tokens": 24000, "messages": messages}
            if search:   # 웹검색은 휴장용 리포트처럼 꼭 필요할 때만 켠다 (검색비·입력 토큰이 큼)
                body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}]

            effort = getattr(config, "CLAUDE_EFFORT", "")
            if effort:   # 사고(thinking) 깊이 제한 — 사고 토큰도 max_tokens에 포함되므로 낮출수록 본문이 안 잘린다
                body["output_config"] = {"effort": effort}
            res = requests.post(ANTHROPIC_URL, headers=headers, json=body, timeout=600)
            last_body = res.text
            if res.status_code != 200:
                print(f"   {res.status_code} 상세: {res.text[:400]}")
            res.raise_for_status()
            data = res.json()
            u = data.get("usage", {})
            tot["in"] += u.get("input_tokens", 0)
            tot["out"] += u.get("output_tokens", 0)
            tot["search"] += (u.get("server_tool_use") or {}).get("web_search_requests", 0)
            if data.get("stop_reason") != "pause_turn":
                break
            messages.append({"role": "assistant", "content": data["content"]})
            print("   (pause_turn — 이어서 호출)")

        if data.get("stop_reason") == "max_tokens":
            print("   ⚠️ 답변이 max_tokens에서 잘렸습니다 — max_tokens를 늘리세요")
        text = _claude_final_text(data)
        if not text:
            print(f"> {model_name} 빈 응답 (stop={data.get('stop_reason')}, 출력 {tot['out']:,} 토큰 — 사고 토큰이 한도를 다 썼을 수 있음)")
            return None

        p_in, p_out = _PRICE.get(family, (2, 10))
        est = (tot["in"] * p_in + tot["out"] * p_out) / 1e6 + tot["search"] * SEARCH_USD
        print(f"✅ {model_name} 성공! (검색 {tot['search']}회, 입력 {tot['in']:,} / 출력 {tot['out']:,} 토큰, 추정 비용 ${est:.2f})")
        globals().setdefault("_used_model", {"name": ""})["name"] = model_name   # 리포트 상단 모델 표시용
        return text + _claude_sources(data)
    except Exception as e:
        if "credit balance" in last_body.lower():
            print("💳 Claude 크레딧이 부족합니다 — Console에서 충전하세요 (이번 리포트는 Gemini로 작성)")
        else:
            print(f"> {model_name} 실패: {str(e)[:150]}")
        return None


def _generate(prompt: str, search: bool = False) -> str | None:
    """Claude 우선 → 실패하면 Gemini로 폴백 (LLM_PROVIDER=gemini면 Gemini만)"""
    if config.LLM_PROVIDER == "gemini":
        return call_gemini(prompt)
    text = call_claude(prompt, search)
    if text:
        return text
    print("⚠️ Claude 실패 → Gemini로 폴백")
    text = call_gemini(prompt)
    if text:
        note = "⚠️ Claude 호출 실패로 Gemini가 작성한 리포트입니다"
        if search:
            note += " (웹검색 미사용 — 최신 뉴스 반영이 제한될 수 있음)"
        return note + "\n\n" + text
    return None


def send_morning_report():
    if not is_market_open():   # 주말·공휴일 등 폐장일에는 아무것도 보내지 않는다
        #print(f"⏸️ 폐장일({datetime.now():%Y-%m-%d}) — 리포트를 보내지 않습니다")
        return
    today = datetime.now().strftime("%Y-%m-%d (%A)")
    is_weekend = not is_market_open()   # 토/일 + 공휴일 = 비영업일
    print(f"> 리포트 생성 시작: {datetime.now()} ({'휴장모드' if is_weekend else '평일모드'})")

    if is_weekend:
        prompt = _build_weekend_prompt(today, _next_market_day_label())
        ai_text = _generate(prompt, search=True)
        if not ai_text:
            ai_text = "⚠️ 휴장 브리핑 생성 실패"

        report = (
            _model_header()
            + ai_text
            + "\n\n📰 *실시간 속보*\n"
            + "• [연합인포맥스 실시간](https://news.einfomax.co.kr/news/articleList.html)\n"
            + "• [뉴욕/해외시황](https://news.einfomax.co.kr/news/articleList.html?sc_section_code=S1N21)\n"
        )
        send_telegram(report)
        return   # 휴장엔 여기서 종료 — 아래 평일 로직 실행 안 함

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
    ai_text = _generate(prompt)
        
    if not ai_text:
        ai_text = "⚠️ 시황 생성 실패 — 수급 데이터만 전송합니다."

    # 3. 조립 후 슬랙 전송
    report = (
        _model_header()
        + ai_text
        + "\n\n" + insight_text
        + "\n\n" + bigmoney_text
        + comparison_text
        + "\n\n📰 *실시간 속보*\n"
        + "• [연합인포맥스 실시간](https://news.einfomax.co.kr/news/articleList.html)\n"
        + "• [뉴욕/해외시황](https://news.einfomax.co.kr/news/articleList.html?sc_section_code=S1N21)\n"
    )

    send_telegram(report)

def _next_market_day_label() -> str:
    d = datetime.now().date() + timedelta(days=1)
    while not is_market_open(d):
        d += timedelta(days=1)
    return f"{d.month}/{d.day}({'월화수목금토일'[d.weekday()]})"

if __name__ == "__main__":
    send_morning_report()
