"""
텔레그램 전송 공용 모듈 — 슬랙(WebClient) 대체.
report.py / follow_trade.py / kiwoom.py에서 공통으로 사용.
"""
import requests
import config

TELEGRAM_URL = f"https://api.telegram.org/bot{{token}}/sendMessage"


def send_telegram(text: str):
    """4096자 제한 자동 분할 전송. 실패해도 예외를 밖으로 던지지 않음."""
    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        print("❌ TELEGRAM_BOT_TOKEN/CHAT_ID가 .env에 없습니다")
        return

    url = TELEGRAM_URL.format(token=config.TELEGRAM_BOT_TOKEN)
    for i in range(0, len(text), 4000):
        chunk = text[i:i + 4000]
        try:
            res = requests.post(url, data={
                "chat_id": config.TELEGRAM_CHAT_ID,
                "text": chunk,
                "parse_mode": "Markdown",
            }, timeout=15)
            if res.status_code != 200:
                print(f"⚠️ 마크다운 파싱 실패, 서식 없이 재전송: {res.text}")
                # 마크다운 깨진 텍스트라도 최소한 내용은 도착하게 재시도
                res2 = requests.post(url, data={
                    "chat_id": config.TELEGRAM_CHAT_ID,
                    "text": chunk,
                }, timeout=15)
                if res2.status_code != 200:
                    print(f"❌ 재전송도 실패: {res2.text}")
                else:
                    print("✅ 텔레그램 전송 성공 (서식 없이)")
            else:
                print("✅ 텔레그램 전송 성공")
        except Exception as e:
            print(f"❌ 텔레그램 전송 예외: {e}")