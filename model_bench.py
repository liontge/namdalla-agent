"""
model_bench.py — 내 API 키로 실제 호출되는 모델을 제공사별로 전수 점검
  Gemini / Claude / OpenAI(ChatGPT) / xAI(Grok)

실행: python model_bench.py                  # 키가 있는 제공사 전부
      python model_bench.py gemini claude    # 지정한 제공사만 (gemini | claude | openai | xai)
      python model_bench.py --search         # 웹검색 도구 지원 여부까지 점검 (비용·한도 추가 소모)
      python model_bench.py --all            # 제외 필터 해제 (스냅샷·pro·특수 모델까지 전부)
결과: 콘솔 + bench_report_날짜시각.txt  (API 키는 출력하지 않음)
"""
import json
import os
import re
import sys
import time
from datetime import datetime

import requests
import config   # .env 로드 (load_dotenv)

ASK = "ok 라고만 답해줘"
SEARCH_ASK = "웹검색으로 오늘 주요 뉴스 헤드라인 1개만 한 줄로 알려줘"
SLEEP = {"gemini": 5.0, "claude": 1.0, "openai": 1.0, "xai": 1.0}   # 호출 간격(초) — 분당 한도 보호
TIMEOUT = 120

DO_SEARCH = "--search" in sys.argv
NO_FILTER = "--all" in sys.argv
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]

ENVNAME = {"gemini": "GEMINI_API_KEY", "claude": "CLAUDE_API_KEY",
           "openai": "OPENAI_API_KEY", "xai": "XAI_API_KEY"}
KEYS = {"gemini": config.GEMINI_API_KEY, "claude": config.CLAUDE_API_KEY,
        "openai": config.OPENAI_API_KEY, "xai": config.XAI_API_KEY}

SKIP = {   # 텍스트 시황용이 아닌 모델 (이름에 포함되면 제외)
    "gemini": ["tts", "image", "live", "audio", "embedding", "veo", "lyria", "robotics",
               "computer-use", "deep-research", "antigravity", "aqa", "transcribe",
               "nano-banana", "customtools"],
    "openai": ["audio", "realtime", "tts", "transcribe", "image", "embedding", "moderation",
               "whisper", "dall-e", "davinci", "babbage", "instruct", "computer-use", "sora",
               "deep-research", "search-preview", "-pro"],
    "xai": ["image", "imagine", "video", "embed", "tts", "stt", "voice"],
    "claude": [],
}
DATED = re.compile(r"(-\d{4}-\d{2}-\d{2}|-\d{8}|-\d{4})$")   # 날짜 스냅샷 (openai/xai는 제외)

LOG, RESULTS = [], []


def log(line=""):
    print(line)
    LOG.append(line)


def keep(provider, name):
    if NO_FILTER:
        return True
    low = name.lower()
    if any(k in low for k in SKIP[provider]):
        return False
    if provider in ("openai", "xai") and DATED.search(low):
        return False
    if provider == "openai" and not low.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-")):
        return False
    if provider == "xai" and not low.startswith("grok"):
        return False
    return True


def errmsg(body):
    try:
        j = json.loads(body)
        e = j.get("error", j)
        m = e.get("message") if isinstance(e, dict) else str(e)
        return (m or body)[:110].replace("\n", " ")
    except Exception:
        return (body or "")[:110].replace("\n", " ")


def hint(body):
    out = []
    ids = re.findall(r'"quotaId"\s*:\s*"([^"]+)"', body or "")
    if ids:
        out.append("quotaId=" + ",".join(sorted(set(ids))))
    lim = re.findall(r"limit:\s*(\d+)", body or "") or re.findall(r'"quotaValue"\s*:\s*"?(\d+)', body or "")
    if lim:
        out.append("limit=" + ",".join(sorted(set(lim))))
    d = re.findall(r'"retryDelay"\s*:\s*"([^"]+)"', body or "")
    if d:
        out.append("retry=" + d[0])
    return " | ".join(out)


def classify(status, body):
    b = (body or "").lower()
    if status == 0:
        return "연결 오류·시간 초과"
    if status == 401:
        return "인증 실패(키 확인)"
    if status == 403:
        return "권한 없음·키 차단"
    if status == 404:
        return "모델 없음·종료"
    if status == 402 or "credit balance" in b or "insufficient_quota" in b:
        return "크레딧·결제 필요"
    if status == 429:
        return "한도 초과(429)"
    if status >= 500:
        return "서버 과부하·오류"
    return f"기타({status})"


def post(url, headers, body):
    try:
        r = requests.post(url, headers=headers, json=body, timeout=TIMEOUT)
        return r.status_code, r.text
    except Exception as e:
        return 0, str(e)


def short(text, fallback):
    text = (text or "").strip().replace("\n", " ")
    return text[:30] if text else fallback


# ───────────── 제공사별: 모델 목록 ─────────────
def g_list():
    out, tok = [], None
    while True:
        url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200"
        if tok:
            url += f"&pageToken={tok}"
        r = requests.get(url, headers={"x-goog-api-key": KEYS["gemini"]}, timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {errmsg(r.text)}")
        j = r.json()
        for m in j.get("models", []):
            if "generateContent" in (m.get("supportedGenerationMethods") or []):
                out.append((m["name"].replace("models/", ""), ""))
        tok = j.get("nextPageToken")
        if not tok:
            return out


def c_list():
    H = {"x-api-key": KEYS["claude"], "anthropic-version": "2023-06-01"}
    r = requests.get("https://api.anthropic.com/v1/models?limit=100", headers=H, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"{r.status_code} {errmsg(r.text)}")
    out = []
    for m in r.json().get("data", []):
        ws = (((m.get("capabilities") or {}).get("server_tools") or {}).get("web_search") or {}).get("supported")
        out.append((m["id"], {True: "웹검색 지원", False: "웹검색 미지원"}.get(ws, "")))
    return out


def r_list(provider):
    url = {"openai": "https://api.openai.com/v1/models", "xai": "https://api.x.ai/v1/models"}[provider]
    r = requests.get(url, headers={"Authorization": f"Bearer {KEYS[provider]}"}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"{r.status_code} {errmsg(r.text)}")
    return sorted((m["id"], "") for m in r.json().get("data", []))


# ───────────── 제공사별: 호출 (status, body, note) ─────────────
def g_call(model, search=False):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"parts": [{"text": SEARCH_ASK if search else ASK}]}],
            "generationConfig": {"maxOutputTokens": 800 if search else 300}}
    if search:
        body["tools"] = [{"google_search": {}}]
    st, txt = post(url, {"x-goog-api-key": KEYS["gemini"], "Content-Type": "application/json"}, body)
    note = ""