"""
키움 OpenAPI 래퍼 (리팩토링)
─────────────────────────────────────────────────────
[opt10059 버그 수정 — 중요]

기존 코드의 문제:
    self.dynamicCall("SetInputValue(...)", "금액구분", "2")   # ❌ 잘못된 입력명
    self.dynamicCall("SetInputValue(...)", "단위구분", "1")

opt10059(종목별투자자기관별요청)의 공식 입력 필드명은
"금액수량구분" 입니다. "금액구분"으로 넣으면 키움 서버가 해당
입력을 무시하고 기본값(금액, 백만원 단위)으로 처리하기 때문에
0796 화면의 '수량(천주)' 표시와 전혀 다른 값이 내려옵니다.

또한 단위구분="1"(단주)이면 화면의 천주 표시와 1,000배 차이가
나므로, 화면 대조 검증 시 이 점도 함께 고려해야 합니다.
(수집 자체는 단주가 더 정밀하므로 단주 유지 권장)

수정: "금액수량구분" = "2" (수량), "단위구분" = "1" (단주)
"""
import sys
import os
import time
import gspread

from PyQt5.QAxContainer import QAxWidget
from PyQt5.QtCore import QEventLoop, QTimer
from datetime import datetime

import config
from config import (SCREEN_NO, SCREEN_TREND, TR_SLEEP, TR_SLEEP_FAST,
                    EXCLUDE_KEYWORDS, EXCLUDE_CODES, ESSENTIAL_CODES,
                    SPREADSHEET_ID, GOOGLE_CREDS)
from market_calendar import is_market_open

# 체결금액 구간 정의: (라벨, 하한 초과, 상한 이하)
BUCKETS = [
    ("1억이하",  50_000_000,    100_000_000),
    ("5억이하",  100_000_000,   500_000_000),
    ("10억이하", 500_000_000,   1_000_000_000),
    ("20억이하", 1_000_000_000, 2_000_000_000),
    ("50억이하", 2_000_000_000, 5_000_000_000),
    ("50억초과", 5_000_000_000, float("inf")),
]


def today_str():
    return datetime.today().strftime("%Y%m%d")


def now_str():
    return datetime.today().strftime("%Y%m%d%H%M%S")


class Kiwoom(QAxWidget):

    def __init__(self):
        super().__init__()
        self.login_loop = QEventLoop()
        self.tr_loop = QEventLoop()
        self.condition_load_loop = QEventLoop()   # GetConditionLoad 완료 대기
        self.condition_loop = QEventLoop()         # SendCondition 응답 대기

        self.today = today_str()
        self.code_list = []

        # 현재 처리 중인 종목 상태
        self.cur_code = ""
        self.cur_name = ""
        self.cur_price = 0
        self.cur_log = ""
        self.flag = "code"       # code | accnt
        self.set_date = "1"      # 1: 당일, 2: 전일

        self.buckets = {}        # 체결 구간별 집계
        self._reset_buckets()

        self.setControl("KHOPENAPI.KHOpenAPICtrl.1")
        self.OnEventConnect.connect(self._on_login)
        self.OnReceiveTrData.connect(self._on_tr)
        self.OnReceiveTrCondition.connect(self._on_condition)
        self.OnReceiveConditionVer.connect(self._on_condition_load)

        self._login()

        # ★ 조건검색식 로드를 실제로 기다린다 (기존엔 대기 없이 바로 진행 → 실패 원인)
        #   단, 이벤트가 영영 안 올 경우를 대비해 15초 타임아웃 안전장치를 둔다.
        self.dynamicCall("GetConditionLoad()")
        self._wait_with_timeout(self.condition_load_loop, 15,
                                "조건검색식 로드 응답 없음 (15초 타임아웃)")

    def _wait_with_timeout(self, loop: QEventLoop, seconds: int, warn_msg: str):
        """지정 시간 내 이벤트가 안 오면 강제로 loop를 빠져나온다 (무한대기 방지)"""
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: (print(f"⚠️ {warn_msg}"), loop.exit()))
        timer.start(seconds * 1000)
        loop.exec_()
        timer.stop()

    # ═══════════════ 로그인 ═══════════════
    def _login(self):
        self.dynamicCall("CommConnect()")
        self.login_loop.exec_()

    def _on_login(self, err):
        if err != 0:
            print(f"로그인 실패 (err={err})")
            sys.exit(0)
        self.login_loop.exit()

    # ═══════════════ 체결 구간 집계 ═══════════════
    def _reset_buckets(self):
        """구간 × 매수/매도 × (금액합, 수량합, 건수) 초기화"""
        self.buckets = {
            f"{label}_{side}": {"amt": 0, "vol": 0, "cnt": 0}
            for label, _, _ in BUCKETS
            for side in ("buy", "sell")
        }

    def _bucket_key(self, amount):
        for label, lo, hi in BUCKETS:
            if lo < amount <= hi:
                return label
        return None

    def _add_conclusion(self, side, price, vol, sign=+1):
        """체결 1건 집계 (sign=-1이면 롤백: 9시 이전 첫 체결 제거용)"""
        amount = price * vol
        label = self._bucket_key(amount)
        if label is None:
            return
        b = self.buckets[f"{label}_{side}"]
        b["amt"] += sign * amount
        b["vol"] += sign * vol
        b["cnt"] += sign * 1

        if sign > 0 and amount > 100_000_000:
            self._log_conclusion(
                f"{self.cur_name}, 체결가: {price:,}, "
                f"수량: {vol:,}, 금액: {amount:,} ({side})")

    # ═══════════════ 조건검색 → 종목 수집 ═══════════════
    def get_code(self):
        """조건검색식 '종목검색'(index 013)으로 대상 종목 추출"""
        self.dynamicCall("SendCondition(QString, QString, int, int)",
                         "0150", "종목검색", "013", 0)
        # ★ OnReceiveTrCondition 도착까지 대기 (10초 타임아웃 안전장치 포함)
        self._wait_with_timeout(self.condition_loop, 10,
                                "조건검색 응답 없음 (10초 타임아웃)")

        if not self.code_list:
            print(f"{now_str()}: 조건검색 결과 없음")
            return

        with open(f"code_{self.today}.txt", "w") as f:
            for code in self.code_list:
                time.sleep(TR_SLEEP_FAST)
                self._request_stock_info(code)

                if code in EXCLUDE_CODES:
                    continue
                if any(kw in self.cur_name for kw in EXCLUDE_KEYWORDS):
                    continue

                print(f"{now_str()}: {code}, {self.cur_name}, {self.cur_price}")
                f.write(f"{code},{self.cur_name},{self.cur_price}\n")

        print(f"{now_str()}: code get complete!!")

    def _on_condition(self, scrno, codelist, cond_name, idx, nnext):
        self.code_list = sorted(c for c in codelist.split(";") if c)
        if self.condition_loop.isRunning():
            self.condition_loop.exit()

    def _on_condition_load(self, ret, msg):
        """GetConditionLoad() 완료 콜백. ret=1 성공, 0 실패"""
        if ret != 1:
            print(f"⚠️ 조건검색식 로드 실패: {msg}")
        if self.condition_load_loop.isRunning():
            self.condition_load_loop.exit()

    def _request_stock_info(self, code):
        self.dynamicCall("SetInputValue(QString, QString)", "종목코드", code)
        self.dynamicCall("CommRqData(QString, QString, int, QString)",
                         "종목상세정보요청", "opt10001", 0, SCREEN_NO)
        self.tr_loop.exec_()

    # ═══════════════ 당일전일 체결대량 (opt10055) ═══════════════
    def collect_conclusions(self):
        """code_YYYYMMDD.txt의 전 종목에 대해 대량체결 수집 → log 시트"""
        src = f"{self.flag}_{self.today}.txt"
        if not os.path.exists(src):
            print(f"{src} 없음 — get_code 먼저 실행하세요")
            return

        with open(src, "r") as f:
            lines = [l.strip() for l in f if l.strip()]

        # 중단 후 재시작 시 이미 처리한 종목 스킵
        done_until = ""
        logfile = f"log_{self.today}.txt"
        if self.flag == "code" and os.path.exists(logfile):
            with open(logfile, "r") as f:
                for row in f:
                    done_until = row.split(",")[0]

        for line in lines:
            parts = line.split(",")
            self.cur_code, self.cur_name, self.cur_price = \
                parts[0], parts[1], parts[2]

            if self.flag == "code" and done_until >= self.cur_code:
                continue

            self._reset_buckets()
            print(f"{now_str()}: {self.cur_code}, {self.cur_name}")
            self._request_bulk(0, self.cur_code)

            if self._has_any_volume():
                out = logfile if self.flag == "code" else f"accntlog_{self.today}.txt"
                with open(out, "a") as f:
                    f.write(self.cur_log)

                bucket_json = {}
                skip_1bill = (self.flag == "code")
                for label, _, _ in BUCKETS:
                    if skip_1bill and label == "1억이하":
                        continue
                    for side in ("buy", "sell"):
                        b = self.buckets[f"{label}_{side}"]
                        bucket_json[f"{label}_{side}"] = {
                            "avg": (int(b["amt"] // b["vol"]) if b["vol"] > 0 else 0),
                            "vol": max(b["vol"], 0), "cnt": max(b["cnt"], 0)}

                import db
                db.upsert_bigmoney_log({
                    "date": int(self.today), "code": self.cur_code.zfill(6),
                    "name": self.cur_name, "close": self.cur_price,
                    "buckets": bucket_json,
                })

        print(f"{now_str()}: logging complete!!")

    def _has_any_volume(self):
        skip_1bill = (self.flag == "code")  # log 시트엔 1억이하 구간 미포함
        for label, _, _ in BUCKETS:
            if skip_1bill and label == "1억이하":
                continue
            for side in ("buy", "sell"):
                if self.buckets[f"{label}_{side}"]["vol"] > 0:
                    return True
        return False

    def _request_bulk(self, prev_next, code):
        time.sleep(TR_SLEEP)
        self.dynamicCall("SetInputValue(QString, QString)", "종목코드", code)
        self.dynamicCall("SetInputValue(QString, QString)", "당일전일", self.set_date)
        self.dynamicCall("CommRqData(QString, QString, int, QString)",
                         "당일전일체결대량요청", "opt10055", prev_next, SCREEN_NO)
        self.tr_loop.exec_()

    # ═══════════════ 투자자별 수급 (opt10059) ═══════════════
    def collect_investor_trend(self, target_date=None, code_file=None):
        """
        종목별 투자자 순매수 수량 수집 → Supabase investor_trend 저장
        target_date: 조회할 거래일 (opt10059의 '일자' 입력값)
        code_file  : 종목 리스트 출처 파일 (없으면 오늘자 code_*.txt 사용)
        """
        target_date = target_date or self.today
        print(f"{now_str()}: ★ [{target_date}] 투자동향 수집 시작")

        src = code_file or f"code_{self.today}.txt"
        if not os.path.exists(src):
            print(f"[오류] {src} 파일 없음")
            return

        with open(src, "r", encoding="cp949") as f:
            codes = [l.split(",")[0].strip() for l in f if l.strip()]

        # 벤치마크 종목 항상 포함
        for c in reversed(ESSENTIAL_CODES):
            if c not in codes:
                codes.insert(0, c)

        for i, code in enumerate(codes):
            time.sleep(1)
            code = code.replace("'", "").replace('"', "").strip()
            name = self.dynamicCall("GetMasterCodeName(QString)", code).strip() or "미확인"
            print(f"[{i+1}/{len(codes)}] {code} ({name}) [{target_date}] 요청 중...")

            self.dynamicCall("SetInputValue(QString, QString)", "일자", target_date)
            self.dynamicCall("SetInputValue(QString, QString)", "종목코드", code)
            self.dynamicCall("SetInputValue(QString, QString)", "금액수량구분", "2")
            self.dynamicCall("SetInputValue(QString, QString)", "매매구분", "0")
            self.dynamicCall("SetInputValue(QString, QString)", "단위구분", "1")
            self.dynamicCall("CommRqData(QString, QString, int, QString)",
                             f"투동_{code}", "opt10059", 0, SCREEN_TREND)
            self.tr_loop.exec_()

        print(f"{now_str()}: ★ [{target_date}] 투자동향 수집 완료")

    def backfill_trend(self, dates: list, code_file: str = None):
        """과거 영업일 리스트를 순회하며 수급 백필"""
        for i, d in enumerate(dates):
            print(f"\n📅 [{i+1}/{len(dates)}] {d} 수집 중...")
            self.collect_investor_trend(target_date=d, code_file=code_file)
            time.sleep(10)
        print("\n🎉 백필 완료")

    # ═══════════════ TR 수신 슬롯 ═══════════════
    def _on_tr(self, scrno, rqname, trcode, record, prev_next):
        try:
            if rqname == "종목상세정보요청":
                self._handle_stock_info(trcode, rqname)
            elif rqname == "당일전일체결대량요청":
                self._handle_bulk(trcode, rqname, prev_next)
            elif rqname.startswith("투동_"):
                self._handle_trend(trcode, rqname)
        except Exception as e:
            print(f"TR 처리 오류 ({rqname}): {e}")
            self._exit_loop()

    def _get(self, trcode, rqname, i, field):
        return self.dynamicCall("GetCommData(QString, QString, int, QString)",
                                trcode, rqname, i, field).strip()

    def _handle_stock_info(self, trcode, rqname):
        raw = self._get(trcode, rqname, 0, "현재가")
        self.cur_price = abs(int(raw)) if raw else 0
        self.cur_name = self._get(trcode, rqname, 0, "종목명")
        self._exit_loop()

    def _handle_bulk(self, trcode, rqname, prev_next):
        cnt = self.dynamicCall("GetRepeatCnt(QString, QString)", trcode, rqname)
        prev = None  # 마지막 처리 체결 (동시호가 롤백용)

        for i in range(cnt):
            tm = self._get(trcode, rqname, i, "체결시간")
            price = abs(int(self._get(trcode, rqname, i, "체결가")))
            raw_vol = self._get(trcode, rqname, i, "체결량").replace(" ", "")

            if "+" in raw_vol:
                side, vol = "buy", int(raw_vol)
            elif "-" in raw_vol:
                side, vol = "sell", abs(int(raw_vol))
            else:
                continue

            if tm > "180000":          # 넥스트레이드 포함 18시 이후 제외
                continue
            if tm < "090000":          # 9시 이전 → 직전 처리분(장전 첫 체결) 롤백 후 중단
                if prev:
                    self._add_conclusion(prev[0], prev[1], prev[2], sign=-1)
                break
            self._add_conclusion(side, price, vol)
            prev = (side, price, vol)

        if prev_next == "2":
            self._request_bulk(prev_next, self.cur_code)
            return

        self._finalize_bulk_log()
        self._exit_loop()

    def _finalize_bulk_log(self):
        """구간별 평균가 산출 후 CSV 라인 생성"""
        code = self.cur_code
        if code.isdigit():
            code = "'" + code.zfill(6)

        parts = [self.today, code, self.cur_name, str(self.cur_price)]
        skip_1bill = (self.flag == "code")

        for label, _, _ in BUCKETS:
            if skip_1bill and label == "1억이하":
                continue
            for side in ("buy", "sell"):
                b = self.buckets[f"{label}_{side}"]
                avg = int(b["amt"] // b["vol"]) if b["vol"] > 0 else 0
                parts += [str(avg), str(max(b["vol"], 0)), str(max(b["cnt"], 0))]

        self.cur_log = ",".join(parts) + "\n"
        self._disconnect_screen(SCREEN_NO)

    def _handle_trend(self, trcode, rqname):
        code = rqname.split("_")[1].strip()
        name = self.dynamicCall("GetMasterCodeName(QString)", code).strip()

        def num(field, keep_sign=True):
            v = self._get(trcode, rqname, 0, field)
            if not v or v == "미확인":
                return 0
            try:
                n = int(v.replace("+", ""))
                return n if keep_sign else abs(n)
            except ValueError:
                return 0

        row = {
            "date": int(self._get(trcode, rqname, 0, "일자")),
            "code": code.zfill(6),
            "name": name,
            "close": num("현재가", keep_sign=False),
            "individual": num("개인투자자"),
            "foreigner": num("외국인투자자"),
            "trust": num("투신"),
            "pe_fund": num("사모펀드"),
            "pension": num("연기금등"),
        }
        print(f"[수급] {row}")

        with open(f"trend_{self.today}.txt", "a") as f:
            f.write(",".join(str(v) for v in row.values()) + "\n")

        import db
        db.upsert_investor_trend(row)
        self._exit_loop()

    def _exit_loop(self):
        if self.tr_loop.isRunning():
            self.tr_loop.exit()

    def _disconnect_screen(self, scrno):
        self.dynamicCall("DisconnectRealData(QString)", scrno)

    # ═══════════════ 구글 시트 ═══════════════
    HEADERS = {
        "log": ["날짜", "종목코드", "종목명", "종가"] + [
            f"{lb}{sd}{m}" for lb, _, _ in BUCKETS if lb != "1억이하"
            for sd in ("매수", "매도") for m in ("평균", "수량", "건수")],
        "accnt": ["날짜", "종목코드", "종목명", "종가"] + [
            f"{lb}{sd}{m}" for lb, _, _ in BUCKETS
            for sd in ("매수", "매도") for m in ("평균", "수량", "건수")],
        "investor_trend": ["날짜", "종목코드", "종목명", "종가",
                           "개인", "외국인", "투신", "사모펀드", "연기금"],
    }

    def save_to_sheet(self, sheet_name, data):
        try:
            gc = gspread.service_account(filename=GOOGLE_CREDS)
            ss = gc.open_by_key(SPREADSHEET_ID)
            try:
                ws = ss.worksheet(sheet_name)
            except gspread.exceptions.WorksheetNotFound:
                ws = ss.add_worksheet(title=sheet_name, rows=100, cols=40)
                headers = self.HEADERS.get(sheet_name)
                if headers:
                    ws.append_row(headers, value_input_option="USER_ENTERED")

            row = data if isinstance(data, list) else data.strip().split(",")
            ws.append_row(row, value_input_option="USER_ENTERED")
        except Exception as e:
            print(f"시트 '{sheet_name}' 저장 오류: {e}")

    # ═══════════════ 로깅 ═══════════════
    def _log_conclusion(self, msg):
        print(msg)
        with open(f"conclusion_{self.today}.txt", "a") as f:
            f.write(f"{now_str()} {msg}\n")

    # ═══════════════ 일일 루틴 진입점 ═══════════════
    def run_daily(self):
        """장 마감 후 일일 수집: 종목 갱신 → 대량체결 → 투자자 수급"""
        if not is_market_open():
            print(f"⏸️ {self.today} 휴장일 — 데이터 수집 건너뜀")
            try:
                from telegram_notify import send_telegram
                send_telegram(f"⏸️ [{self.today}] 오늘은 휴장일 — 수집 스킵")
            except Exception:
                pass
            sys.exit(0)

        if not os.path.exists(f"code_{self.today}.txt"):
            self.get_code()
            time.sleep(10)

        self.flag = "code"
        self.set_date = "1"
        self.collect_conclusions()

        time.sleep(TR_SLEEP_FAST)
        self.collect_investor_trend()

        self._notify_collect_done()
        sys.exit(0)

    def _notify_collect_done(self):
        try:
            from telegram_notify import send_telegram
            send_telegram(f"✅ [{self.today}] 대량체결+투자자수급 수집 완료 ({now_str()})")
        except Exception as e:
            print(f"⚠️ 수집완료 텔레그램 알림 실패: {e}")
