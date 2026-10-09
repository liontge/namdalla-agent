# ───── Claude(Sonnet) 시황 생성 블록 — patch_report.py가 report.py에 자동으로 넣습니다 ─────
import re as _re

_SONNET_PRICE = (2, 10)   # $/100만 토큰 (입력, 출력) — 비용 추정용
SEARCH_USD = 0.01         # 웹검색 1회 = $10 / 1,000회


def _latest_sonnet(available: list):
    """계정 모델 목록에서 Sonnet 최신 버전 ID (예: claude-sonnet-5-5)"""
    best, best_v = None, ()
    for mid in available or []:
        m = _re.fullmatch(r"claude-sonnet-(\d+(?:-\d+)*)", mid)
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


def call_claude(prompt: str) -> str | None:
    """Claude Sonnet(계정에서 보이는 최신 버전)으로 시황 작성.
    실패하면(크레딧 소진 포함) None을 돌려주고, 호출부(_generate)가 Gemini로 넘어간다."""
    headers = {"x-api-key": config.CLAUDE_API_KEY,
               "anthropic-version": "2023-06-01",
               "content-type": "application/json"}
    available = list_available_models()
    model_name = _latest_sonnet(available) or getattr(config, "CLAUDE_MODEL", "claude-sonnet-5-5")

    messages = [{"role": "user", "content": prompt}]
    tot = {"in": 0, "out": 0, "search": 0}
    last_body = ""
    try:
        print(f"> {model_name} 호출 시도 중...")
        data = {}
        for _ in range(6):   # 검색이 길어져 pause_turn이면 이어서 호출
            body = {"model": model_name, "max_tokens": 16000, "messages": messages,
                    "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}]}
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
            print(f"> {model_name} 빈 응답")
            return None

        est = (tot["in"] * _SONNET_PRICE[0] + tot["out"] * _SONNET_PRICE[1]) / 1e6 + tot["search"] * SEARCH_USD
        print(f"✅ {model_name} 성공! (검색 {tot['search']}회, 입력 {tot['in']:,} / 출력 {tot['out']:,} 토큰, 추정 비용 ${est:.2f})")
        globals().setdefault("_used_model", {"name": ""})["name"] = model_name   # 리포트 상단 모델 표시용
        return text + _claude_sources(data)
    except Exception as e:
        if "credit balance" in last_body.lower():
            print("💳 Claude 크레딧이 부족합니다 — Console에서 충전하세요 (이번 리포트는 Gemini로 작성)")
        else:
            print(f"> {model_name} 실패: {str(e)[:150]}")
        return None


def _generate(prompt: str) -> str | None:
    """Claude 우선 → 실패하면 Gemini로 폴백 (LLM_PROVIDER=gemini면 Gemini만)"""
    if config.LLM_PROVIDER == "gemini":
        return call_gemini(prompt)
    text = call_claude(prompt)
    if text:
        return text
    print("⚠️ Claude 실패 → Gemini로 폴백")
    text = call_gemini(prompt)
    if text:
        return ("⚠️ Claude 호출 실패로 Gemini가 작성한 시황입니다 "
                "(웹검색 미사용 — 최신 뉴스 반영이 제한될 수 있음)\n\n" + text)
    return None