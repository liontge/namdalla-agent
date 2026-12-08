"""
장중 잠정 투자자 매매동향(opt10063) + 호가잔량(opt10004) 조회 전용 래퍼.
기존 kiwoom.py는 건드리지 않고 완전히 별도 클래스로 분리했습니다.

필드명 출처: https://trustyou.tistory.com/286 (opt10063), /233 (opt10004)
              /287 (opt10064 — 참고용, 실제론 opt10063을 사용)

⚠️ 확인된 한계
   opt10063/opt10064 둘 다 투자자 유형에 "사모펀드"가 없습니다
   (외국인/기관계/투신/보험/은행/연기금/국가/기타법인만 제공).
   KRX 잠정치 자체가 사모펀드를 안 쪼개는 것으로 보이며, 사모펀드는
   장마감 후 확정치(opt10059)에서만 확인 가능합니다.
"""
import sys
from datetime import datetime
from PyQt5.QAxContainer import QAxWidget
from PyQt5.QtCore import QEventLoop, QTimer

# opt10063 "투자자별" 입력 코드
INVESTOR_CODE = {
    "foreigner": "6",   # 외국인
    "institution": "7", # 기관계
    "trust": "1",       # 투신
    "insurance": "0",   # 보험
    "bank": "2",        # 은행
    "pension": "3",     # 연기금
    "government": "4",  # 국가
    "other_corp": "5",  # 기타법인
}


class IntradayKiwoom(QAxWidget):
    def __init__(self):
        super().__init__()
        self.login_loop = QEventLoop()
        self.tr_loop = QEventLoop()
        self.tr_data = {}

        self.setControl("KHOPENAPI.KHOpenAPICtrl.1")
        self.OnEventConnect.connect(self._on_login)
        self.OnReceiveTrData.connect(self._on_tr)

        self._login()

    def _login(self):
        self.dynamicCall("CommConnect()")
        self.login_loop.exec_()

    def _on_login(self, err):
        if err != 0:
            print(f"❌ 로그인 실패 (err={err})")
            with open("error_log.txt", "a", encoding="utf-8") as f:   # 작업 스케줄러로 돌 때도 원인이 남도록
                f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] 키움 로그인 실패 err={err} "
                        f"(-100 인증·로그인창, -101 서버·네트워크, -102 버전처리)\n")
            sys.exit(0)
        self.login_loop.exit()

    def _wait_with_timeout(self, seconds=20):
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: (print("⚠️ TR 응답 없음 (타임아웃)"),
                                       self.tr_loop.exit() if self.tr_loop.isRunning() else None))
        timer.start(seconds * 1000)
        self.tr_loop.exec_()
        timer.stop()

    def _get(self, trcode, rqname, i, field):
        return self.dynamicCall("GetCommData(QString, QString, int, QString)",
                                trcode, rqname, i, field).strip()

    # ── 장중 잠정 투자자별 매매 (opt10063) — 전체 종목을 한 번에 ──
    def get_intraday_investor_all(self, investor_key: str) -> dict:
        """
        investor_key: INVESTOR_CODE의 키 (예: "pension", "foreigner")
        Returns: {종목코드: {"금액": 순매수금액, "수량": 순매수수량, "증감": 순매수증감}}
        """
        code = INVESTOR_CODE[investor_key]
        rqname = f"장중잠정_{investor_key}"
        self.tr_data.pop(rqname, None)

        self.dynamicCall("SetInputValue(QString, QString)", "시장구분", "000")   # 전체
        self.dynamicCall("SetInputValue(QString, QString)", "금액수량구분", "1")  # 1:금액
        self.dynamicCall("SetInputValue(QString, QString)", "투자자별", code)
        self.dynamicCall("SetInputValue(QString, QString)", "외국계전체", "0")
        self.dynamicCall("SetInputValue(QString, QString)", "동시순매수구분", "0")
        self.dynamicCall("CommRqData(QString, QString, int, QString)",
                         rqname, "opt10063", 0, "1052")
        self._wait_with_timeout(20)

        return self.tr_data.get(rqname, {})

    # ── 호가잔량 (opt10004) — Bullish/Bearish 판단용 ──────
    def get_order_book_imbalance(self, code: str) -> dict | None:
        """10단계 호가 매수/매도 잔량을 직접 합산해서 매수세/매도세 비율 계산.
        (opt10004엔 합계 필드가 없어 직접 10단계를 더함)"""
        rqname = "호가잔량"
        self.tr_data.pop(rqname, None)
        self.dynamicCall("SetInputValue(QString, QString)", "종목코드", code)
        self.dynamicCall("CommRqData(QString, QString, int, QString)",
                         rqname, "opt10004", 0, "0101")
        self._wait_with_timeout(15)

        raw = self.tr_data.get(rqname)
        if raw is None:
            return None
        buy, sell = raw["총매수잔량"], raw["총매도잔량"]
        ratio = (buy / sell) if sell > 0 else float("inf")
        sentiment = "Bullish" if ratio >= 1.1 else ("Bearish" if ratio <= 0.9 else "Neutral")
        return {"buy_qty": buy, "sell_qty": sell, "ratio": ratio, "sentiment": sentiment}

    def _on_tr(self, screen, rqname, trcode, record, prev_next, *args):
        try:
            if rqname.startswith("장중잠정_"):
                cnt = self.dynamicCall("GetRepeatCnt(QString, QString)", trcode, rqname)
                result = {}
                for i in range(cnt):
                    stock_code = self._get(trcode, rqname, i, "종목코드").lstrip("A").strip()

                    def num(field):
                        v = self._get(trcode, rqname, i, field)
                        if not v:
                            return 0
                        try:
                            return int(v.replace("+", ""))
                        except ValueError:
                            return 0

                    result[stock_code] = {
                        "금액": num("순매수금액"),
                        "수량": num("순매수수량"),
                        "증감": num("순매수증감"),
                        "현재가": abs(num("현재가")),   # 키움 현재가는 등락 부호(+/-)가 붙어 오므로 절댓값
                    }
                self.tr_data[rqname] = result
                print(f"   [{rqname}] {cnt}종목 수신 완료")

            elif rqname == "호가잔량":
                def num(field):
                    v = self._get(trcode, rqname, 0, field)
                    try:
                        return int(v.replace("+", "").replace("-", ""))
                    except (ValueError, AttributeError):
                        return 0

                sell_total = num("매도최우선잔량") + sum(num(f"매도{n}차선잔량") for n in range(2, 11))
                buy_total = num("매수최우선잔량") + sum(num(f"매수{n}차선잔량") for n in range(2, 11))
                result = {"총매수잔량": buy_total, "총매도잔량": sell_total}
                self.tr_data[rqname] = result
                print(f"   [raw dump] 호가잔량: {result}")
        except Exception as e:
            print(f"TR 처리 오류({rqname}): {e}")
        finally:
            if self.tr_loop.isRunning():
                self.tr_loop.exit()
