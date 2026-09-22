"""
.env 로드 진단 스크립트 — 실제 키값은 마스킹해서 출력합니다.
(터미널에 찍힌 결과를 그대로 캡처해서 보여주셔도 안전합니다)

실행: python check_env.py
"""
import os
from dotenv import load_dotenv

loaded = load_dotenv(override=True, verbose=True)
env_path_exists = os.path.exists(".env")


def mask(v: str) -> str:
    if not v:
        return "❌ 비어있음 (환경변수/`.env` 모두에 없음)"
    if "붙여넣기" in v or "여기에" in v:
        return f"⚠️ 템플릿 placeholder 텍스트가 그대로 있음: {v[:15]}..."
    return f"✅ 값 있음 — {v[:8]}...(길이 {len(v)}자)"


print(f"현재 폴더: {os.getcwd()}")
print(f".env 파일 존재 여부: {'✅ 있음' if env_path_exists else '❌ 없음 (파일명 확인!)'}")
print(f"load_dotenv() 로드 성공 여부: {loaded}")
print()
print("SLACK_TOKEN   :", mask(os.getenv("SLACK_TOKEN", "")))
print("SLACK_CHANNEL :", mask(os.getenv("SLACK_CHANNEL", "")))
print("CLAUDE_API_KEY:", mask(os.getenv("CLAUDE_API_KEY", "")))
print("SUPABASE_URL  :", mask(os.getenv("SUPABASE_URL", "")))
print("SUPABASE_KEY  :", mask(os.getenv("SUPABASE_KEY", "")))
print("TELEGRAM_BOT_TOKEN:", mask(os.getenv("TELEGRAM_BOT_TOKEN", "")))
print("TELEGRAM_CHAT_ID  :", mask(os.getenv("TELEGRAM_CHAT_ID", "")))
