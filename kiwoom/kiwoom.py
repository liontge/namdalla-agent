#거래량, json
import sys
import os
import time
import json
import gspread

from PyQt5.QAxContainer import *
from PyQt5.QtCore import *
from config.errorCode import *
from datetime import datetime, timedelta

class Kiwoom(QAxWidget):
    def __init__(self):
        super().__init__()
        self.login_event_loop = QEventLoop()  # 로그인 담당 이벤트 루프
        self.get_bulk_info_loop = QEventLoop() # 당일전일 체결대량 요청 이벤트 루프
        self.get_code_info_loop = QEventLoop()
        self.get_account_evaluation_balance_loop = QEventLoop()

        # 종목정보 변수
        self.curr_price = 0
        self.code_list = []
        
        # 큰손 체결 금액대별 카운터 변수들 (유지)
        self.reset_all_counters()

        self.buysell = "None"
        self.code240 = ""
        self.code240nm = ""
        self.code240dt = datetime.today().strftime("%Y%m%d")
        self.code240log = ""
        self.strFlag = "code"

        # 화면 번호
        self.screen_my_account = "1000"

        #1: 당일, #2: 전일
        self.strSetDate = "1"

        # 초기 작업
        self.create_kiwoom_instance()
        self.event_collection()  # 이벤트와 슬롯을 메모리에 먼저 생성.
        self.login()

        self.dynamicCall("GetConditionLoad()")
        
        self.timetosleep = 3.6
        self.timetosleep_search = 2.4
       
        self.code240dt = datetime.today().strftime("%Y%m%d")
    def reset_all_counters(self):
        self.conclusion_buy_1bill_under_price = 0
        self.conclusion_buy_1bill_under_vol = 0
        self.conclusion_buy_1bill_under_cnt = 0

        self.conclusion_sell_1bill_under_price = 0
        self.conclusion_sell_1bill_under_vol = 0
        self.conclusion_sell_1bill_under_cnt = 0

        self.conclusion_buy_5bill_under_price = 0
        self.conclusion_buy_5bill_under_vol = 0
        self.conclusion_buy_5bill_under_cnt = 0

        self.conclusion_sell_5bill_under_price = 0
        self.conclusion_sell_5bill_under_vol = 0
        self.conclusion_sell_5bill_under_cnt = 0

        self.conclusion_buy_10bill_under_price = 0
        self.conclusion_buy_10bill_under_vol = 0
        self.conclusion_buy_10bill_under_cnt = 0

        self.conclusion_sell_10bill_under_price = 0
        self.conclusion_sell_10bill_under_vol = 0
        self.conclusion_sell_10bill_under_cnt = 0

        self.conclusion_buy_20bill_under_price = 0
        self.conclusion_buy_20bill_under_vol = 0
        self.conclusion_buy_20bill_under_cnt = 0

        self.conclusion_sell_20bill_under_price = 0
        self.conclusion_sell_20bill_under_vol = 0
        self.conclusion_sell_20bill_under_cnt = 0

        self.conclusion_buy_50bill_under_price = 0
        self.conclusion_buy_50bill_under_vol = 0
        self.conclusion_buy_50bill_under_cnt = 0

        self.conclusion_sell_50bill_under_price = 0
        self.conclusion_sell_50bill_under_vol = 0
        self.conclusion_sell_50bill_under_cnt = 0
        
        self.conclusion_buy_50bill_over_price = 0
        self.conclusion_buy_50bill_over_vol = 0
        self.conclusion_buy_50bill_over_cnt = 0

        self.conclusion_sell_50bill_over_price = 0
        self.conclusion_sell_50bill_over_vol = 0
        self.conclusion_sell_50bill_over_cnt = 0

    # COM 오브젝트 생성.
    def create_kiwoom_instance(self):
        # 레지스트리에 저장된 키움 openAPI 모듈 불러오기
        self.setControl("KHOPENAPI.KHOpenAPICtrl.1")

    def event_collection(self):
        self.OnEventConnect.connect(self.login_slot)  # 로그인 관련 이벤트
        self.OnReceiveTrData.connect(self.tr_slot)  # 트랜잭션 요청 관련 이벤트
        self.OnReceiveTrCondition.connect(self.condition_slot)

    def login(self):
        self.dynamicCall("CommConnect()")  # 시그널 함수 호출.
        self.login_event_loop.exec_()

    def login_slot(self, err_code):
        if err_code != 0:
            if err_code == -106:  # 사용자가 강제로 키움api 프로그램을 종료하였을 경우
                os.system('cls')
                print(errors(err_code)[1])
                sys.exit(0)
            os.system('cls')
            print("로그인에 실패하였습니다.")
            print("에러 내용 :", errors(err_code)[1])
            sys.exit(0)
        self.login_event_loop.exit()

    def menu(self):
        sel = ""
        while True:
            os.system('cls')

            print("* Select the menu!! *")
            print("")
            print(" 1 - get code!!")
            print("")
            print(" 4 - get yesterday conclusion data")
            print("")
            print(" 5 - get conclusion data")
            print("")
            print(" 8 - get yesterday account balance code data")
            print("")
            print(" 9 - get account balance code data")
            print("")
            print(" Q - quit")

            sel = input("=> ")

            if sel == "Q" or sel == "q":
                sys.exit(0)
            elif sel == "1":
                self.get_code()
            elif sel == "4":
                self.strFlag = "code"
                self.strSetDate = "2"
                self.print_get_conclusion_bulkrequest_info()
            elif sel == "5":
                self.strFlag = "code"
                self.strSetDate = "1"
                self.print_get_conclusion_bulkrequest_info()
            elif sel == "8":
                self.get_account_evaluation_balance()
                self.strFlag = "accnt"
                self.strSetDate = "2"
                self.print_get_conclusion_bulkrequest_info()
            elif sel == "9":
                self.get_account_evaluation_balance()
                self.strFlag = "accnt"
                self.strSetDate = "1"
                self.print_get_conclusion_bulkrequest_info()
                    
                input()
    
    def print_get_conclusion_bulkrequest_info(self): #당일전일체결대량요청
        os.system('cls')

        try:
            file = open(self.strFlag+'_'+ self.code240dt + '.txt', 'r')
        except FileNotFoundError as e:
            print(e)
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": ","종목 get 먼저 하세요")
        else:
            lines = file.readlines()
        finally:
            file.close()

        if self.strFlag == "code":
            code = ""
            try:
                file = open('log_'+ self.code240dt + '.txt', 'r')
            except FileNotFoundError as e:
                print(e)
            else:
                codes = file.readlines()
                
                for code in codes:
                    code = code.split("\n")[0]
                    code = code.split(",")[0]
            finally:
                file.close()

        for line in lines :
            line = line.split("\n")[0]

            self.code240 = line.split(",")[0]
            self.code240nm = line.split(",")[1]
            self.curr_price = line.split(",")[2]

            self.reset_all_counters()
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": ",self.code240, ", ", self.code240nm)

            if self.strFlag == "code" and code >= self.code240:
                continue
            else:
                self.get_bulkinfo(0, self.code240)

                if self.strFlag == "code":
                    if self.conclusion_buy_5bill_under_vol > 0 or self.conclusion_sell_5bill_under_vol > 0 or self.conclusion_buy_10bill_under_vol > 0 or self.conclusion_sell_10bill_under_vol > 0 or self.conclusion_buy_20bill_under_vol > 0 or self.conclusion_sell_20bill_under_vol > 0 or self.conclusion_buy_50bill_under_vol > 0 or self.conclusion_sell_50bill_under_vol > 0 or self.conclusion_buy_50bill_over_vol > 0 or self.conclusion_sell_50bill_over_vol > 0:
                        filelog = open('log_'+ self.code240dt + '.txt', 'a')
                        filelog.write(self.code240log)
                        filelog.close()
                        
                        self.save_log_to_google_sheet("log", self.code240log)
                elif self.strFlag == "accnt":
                    if self.conclusion_buy_1bill_under_vol > 0 or self.conclusion_sell_1bill_under_vol > 0 or self.conclusion_buy_5bill_under_vol > 0 or self.conclusion_sell_5bill_under_vol > 0 or self.conclusion_buy_10bill_under_vol > 0 or self.conclusion_sell_10bill_under_vol > 0 or self.conclusion_buy_20bill_under_vol > 0 or self.conclusion_sell_20bill_under_vol > 0 or self.conclusion_buy_50bill_under_vol > 0 or self.conclusion_sell_50bill_under_vol > 0 or self.conclusion_buy_50bill_over_vol > 0 or self.conclusion_sell_50bill_over_vol > 0:
                        filelog = open('accntlog_'+ self.code240dt + '.txt', 'a')
                        filelog.write(self.code240log)
                        filelog.close()
                        
                        self.save_log_to_google_sheet(self.strFlag, self.code240log)
        
        self.log_message(f"logging complete!!")

    def get_code(self):
        #os.system('cls')
        code_list = {'index': [], 'name':[]}

        code_list['index'].append("013")
        code_list['name'].append("종목검색")
        #하드코딩으로 박으면 왜 안되는지 모르겠다.
        self.dynamicCall("SendCondition(QString, QString, int, int)", "0150", str(code_list['name'][0]), str(code_list['index'][0]), 0)
        
        if len(self.code_list) > 0:
            file = open('code_'+ self.code240dt + '.txt', 'w')
            for code in self.code_list:
                time.sleep(self.timetosleep_search)
                self.dynamicCall("SetInputValue(QString, QString)", "종목코드", code) #078600: 대주전자재료
                self.dynamicCall("CommRqData(QString, QString, int, QString)", "종목상세정보요청", "opt10001", 0, self.screen_my_account)
                self.get_code_info_loop.exec_()

                if code == '041510':
                    continue
                if any(x in self.code240nm for x in ['리츠', '스팩', '삼성전자', 'SK하이닉', '에스엠', 'JYP', '하이브', '엔터테인', '파라다이', '강원랜드', 'LG디스플', '호텔신라', '맥쿼리', '하이트진']):
                        continue

                print(datetime.today().strftime("%Y%m%d%H%M%S"),": ",code, ", ", self.code240nm, ", ", str(self.curr_price))
                file.write(code+","+self.code240nm+","+str(self.curr_price)+"\n")
        
            file.close()
            print("==================================================")
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": code get complete!!")
        else:
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": code get failed")
    
    def condition_slot(self, scrno, codelist, conditionname, nindex, nnext):
        code_list = []
        codelist = codelist.split(";")

        for code in codelist:
            if code == "":
                continue
            else:
                code_list.append(code)
        code_list.sort()
        self.code_list = code_list

    def get_bulkinfo(self, nPrevNext=0, strCd=""):
        time.sleep(self.timetosleep)
        self.dynamicCall("SetInputValue(QString, QString)", "종목코드", strCd) #078600: 대주전자재료
        self.dynamicCall("SetInputValue(QString, QString)", "당일전일", self.strSetDate) #1: 당일, #2: 전일
        self.dynamicCall("CommRqData(QString, QString, int, QString)", "당일전일체결대량요청", "opt10055", nPrevNext, self.screen_my_account)

        self.get_bulk_info_loop.exec_()
    
    def set_bulkinfo(self, conclusion_tm="", buysell="", conclusion_price=0,conclusion_cnt=0):
        if conclusion_price * conclusion_cnt > 100000000: #5억 초과일 때만 로그 남기기
            self.log_message(f"{self.code240nm} + , conclusion_tm: {conclusion_tm}, buysell: {buysell}, 체결호가: {format(int(conclusion_price), ',')} , 체결건수: {format(int(conclusion_cnt), ',')}, 체결금액: {format(int(conclusion_price * conclusion_cnt), ',')}")

                

        if conclusion_price * conclusion_cnt > 5000000000: #50억초과
            if buysell == "buy":
                self.conclusion_buy_50bill_over_price += conclusion_price * conclusion_cnt
                self.conclusion_buy_50bill_over_vol += conclusion_cnt
                self.conclusion_buy_50bill_over_cnt += 1
            else:
                self.conclusion_sell_50bill_over_price += conclusion_price * conclusion_cnt
                self.conclusion_sell_50bill_over_vol += conclusion_cnt
                self.conclusion_sell_50bill_over_cnt += 1
        elif conclusion_price * conclusion_cnt > 2000000000 and conclusion_cnt <= 5000000000: #20억초과 50억이하
            if buysell == "buy":
                self.conclusion_buy_50bill_under_price += conclusion_price * conclusion_cnt
                self.conclusion_buy_50bill_under_vol += conclusion_cnt
                self.conclusion_buy_50bill_under_cnt += 1
            else:
                self.conclusion_sell_50bill_under_price += conclusion_price * conclusion_cnt
                self.conclusion_sell_50bill_under_vol += conclusion_cnt
                self.conclusion_sell_50bill_under_cnt += 1
        elif conclusion_price * conclusion_cnt > 1000000000 and conclusion_cnt <= 2000000000: #10억초과 20억이하
            if buysell == "buy":
                self.conclusion_buy_20bill_under_price += conclusion_price * conclusion_cnt
                self.conclusion_buy_20bill_under_vol += conclusion_cnt
                self.conclusion_buy_20bill_under_cnt += 1
            else:
                self.conclusion_sell_20bill_under_price += conclusion_price * conclusion_cnt
                self.conclusion_sell_20bill_under_vol += conclusion_cnt
                self.conclusion_sell_20bill_under_cnt += 1
        elif conclusion_price * conclusion_cnt > 500000000 and conclusion_cnt <= 1000000000: #5억초과 10억이하
            if buysell == "buy":
                self.conclusion_buy_10bill_under_price += conclusion_price * conclusion_cnt
                self.conclusion_buy_10bill_under_vol += conclusion_cnt
                self.conclusion_buy_10bill_under_cnt += 1
            else:
                self.conclusion_sell_10bill_under_price += conclusion_price * conclusion_cnt
                self.conclusion_sell_10bill_under_vol += conclusion_cnt
                self.conclusion_sell_10bill_under_cnt += 1
        elif conclusion_price * conclusion_cnt > 100000000 and conclusion_cnt <= 500000000: #1억초과 5억이하
            if buysell == "buy":
                self.conclusion_buy_5bill_under_price += conclusion_price * conclusion_cnt
                self.conclusion_buy_5bill_under_vol += conclusion_cnt
                self.conclusion_buy_5bill_under_cnt += 1
            else:
                self.conclusion_sell_5bill_under_price += conclusion_price * conclusion_cnt
                self.conclusion_sell_5bill_under_vol += conclusion_cnt
                self.conclusion_sell_5bill_under_cnt += 1


        elif conclusion_price * conclusion_cnt > 50000000 and conclusion_cnt <= 100000000: #5천초과 1억이하
            if buysell == "buy":
                self.conclusion_buy_1bill_under_price += conclusion_price * conclusion_cnt
                self.conclusion_buy_1bill_under_vol += conclusion_cnt
                self.conclusion_buy_1bill_under_cnt += 1
            else:
                self.conclusion_sell_1bill_under_price += conclusion_price * conclusion_cnt
                self.conclusion_sell_1bill_under_vol += conclusion_cnt
                self.conclusion_sell_1bill_under_cnt += 1

    def reset_bulkinfo(self, conclusion_tm="", buysell="", conclusion_price=0,conclusion_cnt=0):
        if conclusion_price * conclusion_cnt > 5000000000: #50억초과
            if buysell == "buy":
                self.conclusion_buy_50bill_over_price -= conclusion_price * conclusion_cnt
                self.conclusion_buy_50bill_over_vol -= conclusion_cnt
                self.conclusion_buy_50bill_over_cnt -= 1
            else:
                self.conclusion_sell_50bill_over_price -= conclusion_price * conclusion_cnt
                self.conclusion_sell_50bill_over_vol -= conclusion_cnt
                self.conclusion_sell_50bill_over_cnt -= 1
        elif conclusion_price * conclusion_cnt > 2000000000 and conclusion_cnt <= 5000000000: #20억초과 50억이하
            if buysell == "buy":
                self.conclusion_buy_50bill_under_price -= conclusion_price * conclusion_cnt
                self.conclusion_buy_50bill_under_vol -= conclusion_cnt
                self.conclusion_buy_50bill_under_cnt -= 1
            else:
                self.conclusion_sell_50bill_under_price -= conclusion_price * conclusion_cnt
                self.conclusion_sell_50bill_under_vol -= conclusion_cnt
                self.conclusion_sell_50bill_under_cnt -= 1
        elif conclusion_price * conclusion_cnt > 1000000000 and conclusion_cnt <= 2000000000: #10억초과 20억이하
            if buysell == "buy":
                self.conclusion_buy_20bill_under_price -= conclusion_price * conclusion_cnt
                self.conclusion_buy_20bill_under_vol -= conclusion_cnt
                self.conclusion_buy_20bill_under_cnt -= 1
            else:
                self.conclusion_sell_20bill_under_price -= conclusion_price * conclusion_cnt
                self.conclusion_sell_20bill_under_vol -= conclusion_cnt
                self.conclusion_sell_20bill_under_cnt -= 1
        elif conclusion_price * conclusion_cnt > 500000000 and conclusion_cnt <= 1000000000: #5억초과 10억이하
            if buysell == "buy":
                self.conclusion_buy_10bill_under_price -= conclusion_price * conclusion_cnt
                self.conclusion_buy_10bill_under_vol -= conclusion_cnt
                self.conclusion_buy_10bill_under_cnt -= 1
            else:
                self.conclusion_sell_10bill_under_price -= conclusion_price * conclusion_cnt
                self.conclusion_sell_10bill_under_vol -= conclusion_cnt
                self.conclusion_sell_10bill_under_cnt -= 1
        elif conclusion_price * conclusion_cnt > 100000000 and conclusion_cnt <= 500000000: #1억초과 5억이하
            if buysell == "buy":
                self.conclusion_buy_5bill_under_price -= conclusion_price * conclusion_cnt
                self.conclusion_buy_5bill_under_vol -= conclusion_cnt
                self.conclusion_buy_5bill_under_cnt -= 1
            else:
                self.conclusion_sell_5bill_under_price -= conclusion_price * conclusion_cnt
                self.conclusion_sell_5bill_under_vol -= conclusion_cnt
                self.conclusion_sell_5bill_under_cnt -= 1
        elif conclusion_price * conclusion_cnt > 50000000 and conclusion_cnt <= 100000000: #5천초과 1억이하
            if buysell == "buy":
                self.conclusion_buy_1bill_under_price -= conclusion_price * conclusion_cnt
                self.conclusion_buy_1bill_under_vol -= conclusion_cnt
                self.conclusion_buy_1bill_under_cnt -= 1
            else:
                self.conclusion_sell_1bill_under_price -= conclusion_price * conclusion_cnt
                self.conclusion_sell_1bill_under_vol -= conclusion_cnt
                self.conclusion_sell_1bill_under_cnt -= 1

    def tr_slot(self, sScrNo, sRQName, sTrCode, sRecordName, sPrevNext):
        if sRQName == "종목상세정보요청":
            # 1. 키움에서 현재가 문자열을 먼저 받아와 공백 제거
            raw_price = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, 0, "현재가").strip()
            
            # 2. 만약 빈 문자열("")이거나 값이 없으면 0으로 안전 처리
            if not raw_price:
                self.curr_price = 0
            else:
                self.curr_price = abs(int(raw_price))
                
            # 종목명도 안전하게 받아오기
            self.code240nm = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, 0, "종목명").strip()
            
            self.cancel_screen_number(self.screen_my_account)
            self.get_code_info_loop.exit()
        
        elif sRQName == "당일전일체결대량요청":
            cnt = self.dynamicCall("GetRepeatCnt(QString, QString)", sTrCode, sRQName)

            conclusion_tm_prev = ""
            buysell_prev = ""
            conclusion_price_prev = 0
            conclusion_cnt_prev = 0
#sPrevNext=0이고
#i가 cnt에 가깝다??
# +, - 가 있네
            for i in range(cnt):
                conclusion_tm = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "체결시간")
                conclusion_tm = conclusion_tm.strip()

                conclusion_price = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "체결가")
                conclusion_price = abs(int(conclusion_price))

                conclusion_cnt = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "체결량")
                conclusion_cnt = conclusion_cnt.replace(" " , "")
                if "+" in conclusion_cnt:
                    buysell = "buy"
                    conclusion_cnt = int(conclusion_cnt)
                elif "-" in conclusion_cnt:
                    buysell = "sell"
                    conclusion_cnt = abs(int(conclusion_cnt))
                else:
                    continue


                #3시 20분 이후 거래는 제외한다.
                #넥스트레이드 때매 6시까지 거래를 본다.
                if conclusion_tm > "180000":
                    continue
                elif conclusion_tm < "090000": #9시 이후 첫 거래는 발라내야겠다.
                    self.reset_bulkinfo(conclusion_tm_prev, buysell_prev, conclusion_price_prev,conclusion_cnt_prev)
                    break
                else:
                    self.set_bulkinfo(conclusion_tm, buysell, conclusion_price,conclusion_cnt)
                    conclusion_tm_prev = conclusion_tm
                    buysell_prev = buysell
                    conclusion_price_prev = conclusion_price
                    conclusion_cnt_prev = conclusion_cnt

            if sPrevNext == "2":
                self.get_bulkinfo(sPrevNext, self.code240)
            else:
                 #50억초과
                if self.conclusion_buy_50bill_over_vol > 0:
                    self.conclusion_buy_50bill_over_price = int(self.conclusion_buy_50bill_over_price//self.conclusion_buy_50bill_over_vol)
                else:
                    self.conclusion_buy_50bill_over_price = 0
                    self.conclusion_buy_50bill_over_vol = 0
                    self.conclusion_buy_50bill_over_cnt = 0

                if self.conclusion_sell_50bill_over_vol > 0:
                     self.conclusion_sell_50bill_over_price = int(self.conclusion_sell_50bill_over_price//self.conclusion_sell_50bill_over_vol)
                else:
                    self.conclusion_sell_50bill_over_price = 0
                    self.conclusion_sell_50bill_over_vol = 0
                    self.conclusion_sell_50bill_over_cnt = 0

                #20억초과 50억이하
                if self.conclusion_buy_50bill_under_vol > 0:
                    self.conclusion_buy_50bill_under_price = int(self.conclusion_buy_50bill_under_price//self.conclusion_buy_50bill_under_vol)
                else:
                    self.conclusion_buy_50bill_under_price = 0
                    self.conclusion_buy_50bill_under_vol = 0
                    self.conclusion_buy_50bill_under_cnt = 0

                if self.conclusion_sell_50bill_under_vol > 0:
                     self.conclusion_sell_50bill_under_price = int(self.conclusion_sell_50bill_under_price//self.conclusion_sell_50bill_under_vol)
                else:
                    self.conclusion_sell_50bill_under_price = 0
                    self.conclusion_sell_50bill_under_vol = 0
                    self.conclusion_sell_50bill_under_cnt = 0
                
                #10억초과 20억이하
                if self.conclusion_buy_20bill_under_vol > 0:
                    self.conclusion_buy_20bill_under_price = int(self.conclusion_buy_20bill_under_price//self.conclusion_buy_20bill_under_vol)
                else:
                    self.conclusion_buy_20bill_under_price = 0
                    self.conclusion_buy_20bill_under_vol = 0
                    self.conclusion_buy_20bill_under_cnt = 0

                if self.conclusion_sell_20bill_under_vol > 0:
                     self.conclusion_sell_20bill_under_price = int(self.conclusion_sell_20bill_under_price//self.conclusion_sell_20bill_under_vol)
                else:
                    self.conclusion_sell_20bill_under_price = 0
                    self.conclusion_sell_20bill_under_vol = 0
                    self.conclusion_sell_20bill_under_cnt = 0

                #5억초과 10억이하
                if self.conclusion_buy_10bill_under_vol > 0:
                    self.conclusion_buy_10bill_under_price = int(self.conclusion_buy_10bill_under_price//self.conclusion_buy_10bill_under_vol)
                else:
                    self.conclusion_buy_10bill_under_price = 0
                    self.conclusion_buy_10bill_under_vol = 0
                    self.conclusion_buy_10bill_under_cnt = 0

                if self.conclusion_sell_10bill_under_vol > 0:
                     self.conclusion_sell_10bill_under_price = int(self.conclusion_sell_10bill_under_price//self.conclusion_sell_10bill_under_vol)
                else:
                    self.conclusion_sell_10bill_under_price = 0
                    self.conclusion_sell_10bill_under_vol = 0
                    self.conclusion_sell_10bill_under_cnt = 0
                
                #1억초과 5억이하
                if self.conclusion_buy_5bill_under_vol > 0:
                    self.conclusion_buy_5bill_under_price = int(self.conclusion_buy_5bill_under_price//self.conclusion_buy_5bill_under_vol)
                else:
                    self.conclusion_buy_5bill_under_price = 0
                    self.conclusion_buy_5bill_under_vol = 0
                    self.conclusion_buy_5bill_under_cnt = 0

                if self.conclusion_sell_5bill_under_vol > 0:
                     self.conclusion_sell_5bill_under_price = int(self.conclusion_sell_5bill_under_price//self.conclusion_sell_5bill_under_vol)
                else:
                    self.conclusion_sell_5bill_under_price = 0
                    self.conclusion_sell_5bill_under_vol = 0
                    self.conclusion_sell_5bill_under_cnt = 0

                #5천초과 1억이하
                if self.conclusion_buy_1bill_under_vol > 0:
                    self.conclusion_buy_1bill_under_price = int(self.conclusion_buy_1bill_under_price//self.conclusion_buy_1bill_under_vol)
                else:
                    self.conclusion_buy_1bill_under_price = 0
                    self.conclusion_buy_1bill_under_vol = 0
                    self.conclusion_buy_1bill_under_cnt = 0

                if self.conclusion_sell_1bill_under_vol > 0:
                     self.conclusion_sell_1bill_under_price = int(self.conclusion_sell_1bill_under_price//self.conclusion_sell_1bill_under_vol)
                else:
                    self.conclusion_sell_1bill_under_price = 0
                    self.conclusion_sell_1bill_under_vol = 0
                    self.conclusion_sell_1bill_under_cnt = 0
                
                if self.code240.isdigit():
                    self.code240 = "'" +self.code240.zfill(6)
                
                self.code240log = self.code240dt + "," + self.code240 + "," + self.code240nm + "," + str(self.curr_price) + ","

                if self.strFlag == "accnt":
                    self.code240log += str(self.conclusion_buy_1bill_under_price) + "," + str(self.conclusion_buy_1bill_under_vol) + "," + str(self.conclusion_buy_1bill_under_cnt) + ","
                    self.code240log += str(self.conclusion_sell_1bill_under_price) + "," +  str(self.conclusion_sell_1bill_under_vol) + "," + str(self.conclusion_sell_1bill_under_cnt) + ","

                self.code240log += str(self.conclusion_buy_5bill_under_price) + "," + str(self.conclusion_buy_5bill_under_vol) + "," + str(self.conclusion_buy_5bill_under_cnt) + ","
                self.code240log += str(self.conclusion_sell_5bill_under_price) + "," +  str(self.conclusion_sell_5bill_under_vol) + "," + str(self.conclusion_sell_5bill_under_cnt) + ","
                
                self.code240log += str(self.conclusion_buy_10bill_under_price) + "," + str(self.conclusion_buy_10bill_under_vol) + "," + str(self.conclusion_buy_10bill_under_cnt) + ","
                self.code240log += str(self.conclusion_sell_10bill_under_price) + "," + str(self.conclusion_sell_10bill_under_vol) + "," + str(self.conclusion_sell_10bill_under_cnt) + ","

                self.code240log += str(self.conclusion_buy_20bill_under_price) + "," + str(self.conclusion_buy_20bill_under_vol) + "," + str(self.conclusion_buy_20bill_under_cnt) + ","
                self.code240log += str(self.conclusion_sell_20bill_under_price) + "," + str(self.conclusion_sell_20bill_under_vol) + "," + str(self.conclusion_sell_20bill_under_cnt) + ","

                self.code240log += str(self.conclusion_buy_50bill_under_price) + "," + str(self.conclusion_buy_50bill_under_vol) + "," + str(self.conclusion_buy_50bill_under_cnt) + ","
                self.code240log += str(self.conclusion_sell_50bill_under_price) + "," + str(self.conclusion_sell_50bill_under_vol) + "," + str(self.conclusion_sell_50bill_under_cnt) + ","

                self.code240log += str(self.conclusion_buy_50bill_over_price) + "," + str(self.conclusion_buy_50bill_over_vol) + "," + str(self.conclusion_buy_50bill_over_cnt) + ","
                self.code240log += str(self.conclusion_sell_50bill_over_price) + "," + str(self.conclusion_sell_50bill_over_vol) + "," + str(self.conclusion_sell_50bill_over_cnt) + "\n"

                self.cancel_screen_number(self.screen_my_account)
                self.get_bulk_info_loop.exit()

        elif sRQName == "계좌평가잔고내역요청":
            cnt = self.dynamicCall("GetRepeatCnt(QString, QString)", sTrCode, sRQName)

            file = open('accnt_'+ self.code240dt + '.txt', 'a')
            for i in range(cnt):
                stock_code = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "종목번호")
                self.code240 = stock_code.strip()[1:]

                stock_name = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "종목명")
                self.code240nm = stock_name.strip()  # 필요 없는 공백 제거.
                
                findstr = self.code240nm.find('삼성전자')
                if(findstr != -1):
                    continue

                stock_present_price = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "현재가")
                self.curr_price = int(stock_present_price)

                file.write(self.code240+","+self.code240nm+","+str(self.curr_price)+"\n")
        
            file.close()

            if sPrevNext == "2":
                self.get_account_evaluation_balance("2")
            else:
                self.cancel_screen_number(self.screen_my_account)
                self.get_account_evaluation_balance_loop.exit()
        elif sRQName.startswith("투동_"):
            i=0
            #반환값
            #일자, 현재가, 대비기호, 전일대비, 등락율, 누적거래량, 누적거래대금, 개인투자자, 외국인투자자, 기관계, 금융투자, 보험, 투신, 기타금융, 은행, 연기금등, 사모펀드, 국가, 기타법인, 내외국인
            date = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "일자").strip()
            code_str = sRQName.split("_")[1].strip()

                
            # 정상 매칭되었을 때만 이름 제대로 가져오기
            name_str = self.dynamicCall("GetMasterCodeName(QString)", code_str).strip()
            
            close_price = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "현재가").strip()
            individual = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "개인투자자").strip()
            foreigner = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "외국인투자자").strip()
            tusin = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "투신").strip()
            samo = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "사모펀드").strip()
            yeongigeum = self.dynamicCall("GetCommData(QString, QString, int, QString)", sTrCode, sRQName, i, "연기금등").strip()

            def clean_and_keep_sign(val):
                val = val.strip()
                if not val or val == "미확인":
                    return 0
                if val.startswith("+"):
                    val = val.replace("+", "")
                elif val.startswith("-"):
                    val = "-" + val.replace("-", "").strip()
                try:
                    return int(val)
                except ValueError:
                    return 0
                    
            def clean_close_price(val):
                val = val.strip().replace("+", "").replace("-", "").strip()
                try:
                    return abs(int(val))
                except ValueError:
                    return 0
            
            
            if code_str.isdigit():
                code_str = "'" +code_str.zfill(6)
            # 🌟 [형님의 시트 순서 반영] 9개 컬럼 자리를 칼같이 1:1로 매칭
            trend_log = [
                date,                             # 1. 날짜
                code_str,                      # 2. 종목코드
                name_str,                         # 3. 종목명
                clean_close_price(close_price),    # 4. 종가 (마이너스 제거)
                clean_and_keep_sign(individual),   # 5. 개인 (부호 보존)
                clean_and_keep_sign(foreigner),    # 6. 외국인 (부호 보존)
                clean_and_keep_sign(tusin),        # 7. 투신 (부호 보존)
                clean_and_keep_sign(samo),         # 8. 사모펀드 (부호 보존)
                clean_and_keep_sign(yeongigeum)    # 9. 연기금 (부호 보존)
            ]
            
            # 콘솔창 출력 확인용
            print(f"[오늘의 수급] {trend_log}")
            
            filelog = open('trend_' + self.code240dt + '.txt', 'a')
            if isinstance(trend_log, list):
                log_line = ",".join(map(str, trend_log)) + "\n"
            else:
                log_line = str(trend_log) + "\n"
            filelog.write(log_line)
            
            filelog.close()

            # 형님의 구글 스프레드시트 적재 함수 호출 (이제 딱 1줄만 깔끔하게 저장됩니다)
            self.save_log_to_google_sheet("investor_trend", trend_log)
            
            # 루프 종료 후 다음 종목 요청으로 토스
            self.get_code_info_loop.exit()

    def cancel_screen_number(self, sScrNo):
        self.dynamicCall("DisconnectRealData(QString)", sScrNo)
    
    def get_account_evaluation_balance(self, nPrevNext=0):
        account_list = self.dynamicCall("GetLoginInfo(QString)", "ACCNO")
        account_number = account_list.split(';')[0]
        self.account_number = account_number

        self.dynamicCall("SetInputValue(QString, QString)", "계좌번호", self.account_number)
        self.dynamicCall("SetInputValue(QString, QString)", "비밀번호", " ")
        self.dynamicCall("SetInputValue(QString, QString)", "비밀번호입력매체구분", "00")
        self.dynamicCall("SetInputValue(QString, QString)", "조회구분", "1")
        self.dynamicCall("CommRqData(QString, QString, int, QString)","계좌평가잔고내역요청", "opw00018", nPrevNext, self.screen_my_account)

        if not self.get_account_evaluation_balance_loop.isRunning():
            self.get_account_evaluation_balance_loop.exec_()
        
        account_number = account_list.split(';')[3] #캐치계좌
        self.account_number = account_number

        self.dynamicCall("SetInputValue(QString, QString)", "계좌번호", self.account_number)
        self.dynamicCall("SetInputValue(QString, QString)", "비밀번호", " ")
        self.dynamicCall("SetInputValue(QString, QString)", "비밀번호입력매체구분", "00")
        self.dynamicCall("SetInputValue(QString, QString)", "조회구분", "1")
        self.dynamicCall("CommRqData(QString, QString, int, QString)","계좌평가잔고내역요청", "opw00018", nPrevNext, self.screen_my_account)

        if not self.get_account_evaluation_balance_loop.isRunning():
            self.get_account_evaluation_balance_loop.exec_()
    
    def _get_headers(self, sheetnm):
        """시트 이름에 따라 적절한 헤더 리스트를 반환하는 헬퍼 메서드"""
        headers = {
            "log": [
                "날짜","종목코드","종목명","종가",
                "5억이하매수평균","5억이하매수수량","5억이하매수건수",
                "5억이하매도평균","5억이하매도수량","5억이하매도건수",
                "10억이하매수평균","10억이하매수수량","10억이하매수건수",
                "10억이하매도평균","10억이하매도수량","10억이하매도건수",
                "20억이하매수평균","20억이하매수수량","20억이하매수건수",
                "20억이하매도평균","20억이하매도수량","20억이하매도건수",
                "50억이하매수평균","50억이하매수수량","50억이하매수건수",
                "50억이하매도평균","50억이하매도수량","50억이하매도건수",
                "50억초과매수평균","50억초과매수수량","50억초과매수건수",
                "50억초과매도평균","50억초과매도수량","50억초과매도건수"
            ],
            "accnt": [
                "날짜","종목코드","종목명","종가",
                "1억이하매수평균","1억이하매수수량","1억이하매수건수",
                "1억이하매도평균","1억이하매도수량","1억이하매도건수",
                "5억이하매수평균","5억이하매수수량","5억이하매수건수",
                "5억이하매도평균","5억이하매도수량","5억이하매도건수",
                "10억이하매수평균","10억이하매수수량","10억이하매수건수",
                "10억이하매도평균","10억이하매도수량","10억이하매도건수",
                "20억이하매수평균","20억이하매수수량","20억이하매수건수",
                "20억이하매도평균","20억이하매도수량","20억이하매도건수",
                "50억이하매수평균","50억이하매수수량","50억이하매수건수",
                "50억이하매도평균","50억이하매도수량","50억이하매도건수",
                "50억초과매수평균","50억초과매수수량","50억초과매수건수",
                "50억초과매도평균","50억초과매도수량","50억초과매도건수"
            ],
            "investor_trend": [
                "날짜","종목코드","종목명","종가",
                "개인", "외국인", "투신", "사모펀드", "연기금"
            ]
            # 필요하다면 다른 시트의 헤더도 추가할 수 있습니다.
        }
        return headers.get(sheetnm, []) # sheetnm에 해당하는 헤더가 없으면 빈 리스트 반환

    def save_log_to_google_sheet(self, sheetnm, strlog):
        """
        쉼표로 구분된 로그 문자열(strlog)을 구글 스프레드시트의 지정된 시트(sheetnm)에 추가합니다.
        """
        if not strlog:
            print("저장할 로그 내용이 없습니다.")
            return
        
        #self.log_message(f"구글 스프레드시트 '{sheetnm}' 시트에 데이터 저장을 시도합니다...")
        
        try:
            # 1. 구글 API 인증 및 스프레드시트 열기
            gc = gspread.service_account(filename=r'D:\pythonTrading\credentials.json')
            spreadsheet_key = "1otDhfW5tBU5Ic4OA6BWBPBLZ2YnVk-ZV7Z8BqPwKPmQ"
            spreadsheet = gc.open_by_key(spreadsheet_key)
            
            # 2. 시트 존재 여부 확인 및 생성
            try:
                worksheet = spreadsheet.worksheet(sheetnm)
            except gspread.exceptions.WorksheetNotFound:
                print(f"'{sheetnm}' 시트를 찾을 수 없어 새로 생성하고 헤더를 추가합니다.")
                worksheet = spreadsheet.add_worksheet(title=sheetnm, rows=100, cols=40)
                
                # 헬퍼 메서드를 통해 헤더 가져오기
                headers = self._get_headers(sheetnm)
                if headers:
                    worksheet.append_row(headers, value_input_option='USER_ENTERED')

            # 3. 입력받은 로그 문자열을 리스트로 변환
            if isinstance(strlog, list):
                # 데이터가 이미 리스트 형태(바구니)로 들어왔다면 쪼갤 필요 없이 그대로 사용합니다.
                row_data = strlog
            else:
                row_data = strlog.strip().split(",")

            # 4. 시트 맨 아래에 새로운 데이터 행 추가
            worksheet.append_row(row_data, value_input_option='USER_ENTERED')
            
            #self.log_message(f"성공적으로 '{sheetnm}' 시트에 1개의 행을 추가했습니다.")

        except Exception as e:
            print(f"구글 스프레드시트 '{sheetnm}' 시트 저장 중 오류 발생: {e}")
            
    def log_message(self, message):
        print(message)
        file = open('conclusion_'+ self.code240dt + '.txt', 'a')
        file.write(datetime.today().strftime("%Y%m%d%H%M%S") + f" {message}"+"\n")
        file.close()
    
    def run_investor_trend_routine(self, target_date=None):
        if target_date is None:
            target_date = datetime.today().strftime("%Y%m%d")
            
        print(datetime.today().strftime("%Y%m%d%H%M%S"), f": ★ [{target_date}] 투자동향 수집 시작")
        
        file_path = 'code_' + self.code240dt + '.txt'
        if not os.path.exists(file_path):
            print(f"[오류] {file_path} 파일이 존재하지 않습니다.")
            return

        with open(file_path, "r", encoding="cp949") as f:
            lines = f.readlines()
        
        code_list = []
        for line in lines:
            if line.strip():
                parts = line.strip().split(",")
                if len(parts) > 0:
                    code_list.append(parts[0].strip()) # 첫 번째 인자인 코드만 담기
        
        essential_codes = ["005930", "000660", "005935"]
        
        for target_code in reversed(essential_codes):
            if target_code not in code_list:
                code_list.insert(0, target_code)
        
        for idx, code in enumerate(code_list):
            time.sleep(1)
            
            clean_code = code.strip().replace("'", "").replace('"', "")
            # 키움 로컬 마스터 함수로 종목명 미리 획득
            name_str = self.dynamicCall("GetMasterCodeName(QString)", clean_code).strip()
            if not name_str:
                name_str = "미확인"
                
            print(f"[{idx+1}/{len(code_list)}] 종목코드: {clean_code} ({name_str}) [{target_date}] 수급 요청 중...")
            #https://trustyou.tistory.com/282 참조
            self.dynamicCall("SetInputValue(QString, QString)", "일자", target_date)
            self.dynamicCall("SetInputValue(QString, QString)", "종목코드", clean_code)
            self.dynamicCall("SetInputValue(QString, QString)", "금액구분", "2") # 1:금액, 2:수량
            self.dynamicCall("SetInputValue(QString, QString)", "매매구분", "0")     # 0:순매수
            self.dynamicCall("SetInputValue(QString, QString)", "단위구분", "1")     # 1000:천주, 1: 단주
            rq_name = f"투동_{clean_code}"
            
            filelog = open('trend_'+ self.code240dt + '.txt', 'a')
            filelog.write('tapping code: ' + clean_code + '\n')
            filelog.close()
            
            self.dynamicCall("CommRqData(QString, QString, int, QString)", rq_name, "opt10059", 0, "0796")
            
            self.get_code_info_loop.exec_()
            
        print(datetime.today().strftime("%Y%m%d%H%M%S"), f": ★ [{target_date}] 투자동향 수집 완결")
        
    def run_may_historical_data_backup(self):
        """
        [임시 코드] 2026년 5월 1일부터 5월 20일까지의 
        실제 주식시장 영업일 데이터만 골라서 과거 수급을 백업합니다.
        """
        print("🚀 [임시 가동] 2026년 5월 영업일 과거 데이터 백업 루틴을 시작합니다.")
        
        # 2026년 5월 1일 ~ 5월 20일 중 실제 장이 열린 12개 영업일 리스트
        may_business_days = [
            "20260702", "20260703", "20260706", "20260707" 
        ]
        
        total_days = len(may_business_days)
        
        # 날짜별로 루프를 돌며 기존에 만들어둔 만능 호출부를 실행
        for index, target_date in enumerate(may_business_days):
            print(f"\n📅 [날짜 작업 {index+1}/{total_days}] 현재 {target_date} 수급 수집 중...")
            
            # 아까 개조해 둔 호출부에 과거 날짜를 인자값으로 전달
            self.run_investor_trend_routine(target_date=target_date)
            
            # 한 날짜(전 종목) 처리가 끝나면 키움 서버 과부하 방지 및 안정성을 위해 대기
            print(f"✅ {target_date} 전체 종목 적재 완료. 다음 날짜로 넘어가기 전 안전 휴식...")
            time.sleep(10)  # 날짜 갱신 사이의 버퍼 시간
            
        print("\n🎉 [작업 완료] 2026년 5월 모든 영업일 데이터가 구글 시트에 누적되었습니다!")

    def run_code(self):
        if os.path.exists('code_'+ self.code240dt + '.txt'):
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": 파일 존재함 ")
            self.dynamicCall("SetInputValue(QString, QString)", "종목코드", "012450") #012450: 한화에어로스페이스
            self.dynamicCall("CommRqData(QString, QString, int, QString)", "종목상세정보요청", "opt10001", 0, self.screen_my_account)
            self.get_code_info_loop.exec_()
        
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": 012450 ", self.code240nm, ", ", str(self.curr_price))
        else:
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": run_code else:")
            self.get_code() # 맨 처음엔 호출이 안 된다. 이유는 모르겠따.
            time.sleep(10)
            
            self.dynamicCall("SetInputValue(QString, QString)", "종목코드", "012450") #012450: 한화에어로스페이스
            self.dynamicCall("CommRqData(QString, QString, int, QString)", "종목상세정보요청", "opt10001", 0, self.screen_my_account)
            self.get_code_info_loop.exec_()
            
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": 012450 ", self.code240nm, ", ", str(self.curr_price))

            time.sleep(10)
            self.get_code() # 한번 더 호출한다.

    def run_log(self):
        print(datetime.today().strftime("%Y%m%d%H%M%S"),": run log")
        
        # [1단계] 기존 큰손 체결 데이터 저장
        self.strFlag = "code"
        self.strSetDate = "1"
        self.print_get_conclusion_bulkrequest_info()
        
        time.sleep(self.timetosleep_search)
        self.log_message(f" 데이터 수집을 종료합니다.")
        time.sleep(self.timetosleep_search)

        print(datetime.today().strftime("%Y%m%d%H%M%S"),": run trend")
        # [2단계] 신설 투자동향 데이터 수집 (방금 만든 함수 호출)
        self.run_investor_trend_routine()
    
        sys.exit(0)