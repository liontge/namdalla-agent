#거래량, json
import sys
import os
import time
import json
import holidays
#import sqlite3
import pandas as pd


from PyQt5.QAxContainer import *
from PyQt5.QtCore import *
from config.errorCode import *
from datetime import datetime
#from beautifultable import BeautifulTable

from openpyxl import load_workbook, Workbook
from openpyxl.styles import PatternFill
from openpyxl.utils.dataframe import dataframe_to_rows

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


        # 대량체결 관련 변수
        #self.timetosleep = 0.9
        self.timetosleep = 3.6
        self.timetosleep_search = 2.4
        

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

        self.buysell = "None"
        self.code240 = ""
        self.code240nm = ""
        self.code240dt = datetime.today().strftime("%Y%m%d")
        self.code240log = ""


        self.strFlag = "code"

        # 화면 번호
        self.screen_my_account = "1000"


        self.strSetDate = "1" #1: 당일, #2: 전일

        # 초기 작업
        self.create_kiwoom_instance()
        self.event_collection()  # 이벤트와 슬롯을 메모리에 먼저 생성.
        self.login()

        self.dynamicCall("GetConditionLoad()")
        
        #test용
        #self.menu()
        
        #배치용
        self.start_daily_task_timer()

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

    def is_market_open_day(self):
        today = datetime.today()
        kr_holidays = holidays.KR()
        return today.weekday() < 5 and today not in kr_holidays

    def start_daily_task_timer(self):
        self.code240dt = datetime.today().strftime("%Y%m%d")
        self.task_timer = QTimer()
        self.task_timer.timeout.connect(self.check_time_and_run_task)
        self.task_timer.start(1000*60) #1분마다 체크
        print(datetime.today().strftime("%Y%m%d%H%M%S"),": start timer 60sec")

    def check_time_and_run_task(self):
        now = QTime.currentTime()
        
        if now.hour() == 17:
            if os.path.exists('code_'+ self.code240dt + '.txt'):
                print(datetime.today().strftime("%Y%m%d%H%M%S"),": 파일 존재함 ")
                self.dynamicCall("SetInputValue(QString, QString)", "종목코드", "012450") #012450: 한화에어로스페이스
                self.dynamicCall("CommRqData(QString, QString, int, QString)", "종목상세정보요청", "opt10001", 0, self.screen_my_account)
                self.get_code_info_loop.exec_()
            
                print(datetime.today().strftime("%Y%m%d%H%M%S"),": 012450 ", self.code240nm, ", ", str(self.curr_price))
            else:
                self.task_timer.stop()
                print(datetime.today().strftime("%Y%m%d%H%M%S"),": stop timer")
                self.get_code()
                self.task_timer.start(1000*60) #1분마다 체크
                print(datetime.today().strftime("%Y%m%d%H%M%S"),": 17 timer 60sec")
        elif now.hour() == 18 and now.minute() == 0:
            self.task_timer.stop()
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": stop timer")
            self.get_account_evaluation_balance()
            self.strFlag = "accnt"
            self.strSetDate = "1"
            self.print_get_conclusion_bulkrequest_info()
            self.task_timer.start(1000*60) #1분마다 체크
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": 18 timer 60sec")
        elif now.hour() == 19 and now.minute() == 0:
            self.task_timer.stop()
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": stop timer")
            self.strFlag = "code"
            self.strSetDate = "1"
            self.print_get_conclusion_bulkrequest_info()
            self.task_timer.start(1000*60) #1분마다 체크
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": 19 timer 60sec")
        else:
            self.dynamicCall("SetInputValue(QString, QString)", "종목코드", "012450") #012450: 한화에어로스페이스
            self.dynamicCall("CommRqData(QString, QString, int, QString)", "종목상세정보요청", "opt10001", 0, self.screen_my_account)
            self.get_code_info_loop.exec_()
            
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": 012450 ", self.code240nm, ", ", str(self.curr_price))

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
            print(" 0 - excel insight test")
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
            elif sel == "0":
                self.calc_big_boss_avg()
    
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
                        
                        self.save_log_to_excel("log", self.code240log)
                elif self.strFlag == "accnt":
                    if self.conclusion_buy_1bill_under_vol > 0 or self.conclusion_sell_1bill_under_vol > 0 or self.conclusion_buy_5bill_under_vol > 0 or self.conclusion_sell_5bill_under_vol > 0 or self.conclusion_buy_10bill_under_vol > 0 or self.conclusion_sell_10bill_under_vol > 0 or self.conclusion_buy_20bill_under_vol > 0 or self.conclusion_sell_20bill_under_vol > 0 or self.conclusion_buy_50bill_under_vol > 0 or self.conclusion_sell_50bill_under_vol > 0 or self.conclusion_buy_50bill_over_vol > 0 or self.conclusion_sell_50bill_over_vol > 0:
                        filelog = open('accntlog_'+ self.code240dt + '.txt', 'a')
                        filelog.write(self.code240log)
                        filelog.close()
                        
                        self.save_log_to_excel(self.strFlag, self.code240log)
                

        print("==================================================")
        print(datetime.today().strftime("%Y%m%d%H%M%S"),": logging complete!!")
        
        if self.strFlag == "code":
            self.calc_big_boss_avg()
        #input()

    
    def get_code(self):
        os.system('cls')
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

                findstr = self.code240nm.find('리츠')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('스팩')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('삼성전자')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('SK하이닉스')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('에스엠')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('JYP Ent')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('하이브')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('엔터테인먼트')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('CJ CGV')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('CJ ENM')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('스튜디오드래곤')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('시프트업')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('넥슨게임즈')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('넷마블')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('엔씨소프트')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('크래프톤')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('카카오게임즈')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('위메이드')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('대한항공')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('한진칼')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('한국전력')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('롯데')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('손해보험')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('KB금융')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('신한지주')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('기업은행')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('금융지주')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('증권')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('현대차')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('LG유플러스')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('SK텔레콤')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('삼성생명')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('동양생명')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('한화생명')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('KT') #KT, KT&G
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('파라다이스')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('강원랜드')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('LG디스플레이')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('호텔신라')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('맥쿼리인프라')
                if(findstr != -1):
                    continue
                findstr = self.code240nm.find('하이트진로')
                if(findstr != -1):
                    continue
                
                print(datetime.today().strftime("%Y%m%d%H%M%S"),": ",code, ", ", self.code240nm, ", ", str(self.curr_price))
                file.write(code+","+self.code240nm+","+str(self.curr_price)+"\n")
        
            file.close()
            print("==================================================")
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": code get complete!!")
        else:
            print(datetime.today().strftime("%Y%m%d%H%M%S"),": code get failed")
            


        #input()
    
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
            file = open('conclusion_'+ self.code240dt + '.txt', 'a')
            #print(self.code240nm, ", conclusion_tm: ", conclusion_tm, ", buysell: ", buysell, ", 체결호가: ", format(int(conclusion_price), ','), ", 체결건수: ", format(int(conclusion_cnt), ','), ", 체결금액: ", format(int(conclusion_price * conclusion_cnt), ','))
            file.write(self.code240nm+ ", conclusion_tm: "+ conclusion_tm+ ", buysell: "+ buysell+ ", 체결호가: "+ format(int(conclusion_price), ',')+ ", 체결건수: "+ format(int(conclusion_cnt), ',')+ ", 체결금액: "+ format(int(conclusion_price * conclusion_cnt), ',')+"\n")
            file.close()
                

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
            curr_price = abs(int(self.dynamicCall(
                "GetCommData(QString, QString, int, QString)", sTrCode, sRQName, 0, "현재가")))
            self.curr_price = int(curr_price)

            self.code240nm = self.dynamicCall(
                "GetCommData(QString, QString, int, QString)", sTrCode, sRQName, 0, "종목명")
            self.code240nm = self.code240nm.strip()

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
                if conclusion_tm > "152000":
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
                
                
                self.code240log = self.code240 + "," + self.code240nm + "," + self.code240dt + "," + str(self.curr_price) + ","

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
    
    def save_log_to_excel(self, sheetnm, strlog):
        file_path = r"D:\pythonTrading\insight_kospi.xlsx"
        
        # 문자열을 , 단위로 분리
        row_data = strlog.strip().split(",")
        
        # 모든 값을 문자열로 변환
        row_data = [str(v) for v in row_data]

        # 파일이 없으면 새로 생성
        if not os.path.exists(file_path):
            wb = Workbook()
            ws = wb.active
            ws.title = sheetnm

            # 헤더 자동 삽입 (시트별로 다름)
            if sheetnm == "log":
                headers = [
                    "종목코드","종목명","날짜","종가",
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
                ]
            elif sheetnm == "accnt":
                headers = [
                    "종목코드","종목명","날짜","종가",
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
                ]
            ws.append(headers)
            ws.append(row_data)
            wb.save(file_path)
            wb.close()

        else:
            wb = load_workbook(file_path)
            if sheetnm not in wb.sheetnames:
                ws = wb.create_sheet(sheetnm)
                # 헤더 넣기 (위와 동일하게 분기)
                if sheetnm == "log":
                    headers = [
                        "종목코드","종목명","날짜","종가",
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
                    ]
                elif sheetnm == "accnt":
                    headers = [
                        "종목코드","종목명","날짜","종가",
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
                    ]
                ws.append(headers)
            else:
                ws = wb[sheetnm]

            # 새 데이터 append
            ws.append(row_data)
            wb.save(file_path)
            wb.close()


    def _get_big_boss_avg(self, row):
        """
        형님(=5억 이상 매수)의 평균 매수가 계산
        """
        avg = 0
        qty = 0

        # 5억이상 구간들을 합산해서 가중 평균 계산
        for col_avg, col_qty in [
            ("5억이하매수평균", "5억이하매수수량"),
            ("10억이하매수평균", "10억이하매수수량"),
            ("20억이하매수평균", "20억이하매수수량"),
            ("50억이하매수평균", "50억이하매수수량"),
            ("50억초과매수평균", "50억초과매수수량"),
        ]:
            if col_avg in row and col_qty in row:
                try:
                    a = float(row[col_avg]) if row[col_avg] != "" else 0
                    q = float(row[col_qty]) if row[col_qty] != "" else 0
                except:
                    a, q = 0, 0
                avg += a * q
                qty += q

        return round(avg / qty, 2) if qty > 0 else ""


    def _get_falling_days(self, df, code, 기준날짜):
        """
        기준 날짜 이후로 연속 하락한 일수를 계산
        """
        # 해당 종목만 필터
        sub = df[df["종목코드"] == code].sort_values("날짜")

        # 기준날짜 이후 데이터만
        sub = sub[sub["날짜"].astype(str) <= str(기준날짜)]

        if sub.empty:
            return 0

        # 기준날짜 행 찾기
        기준_idx = sub.index[-1]
        big_boss_avg = self._get_big_boss_avg(sub.loc[기준_idx])
        if big_boss_avg == "":
            return 0

        # 뒤에서부터 종가 < 형님평균인 날만 카운트
        falling_days = 0
        for i in range(len(sub)-1, -1, -1):
            row = sub.iloc[i]
            if float(row["종가"]) < big_boss_avg:
                falling_days += 1
            else:
                break

        return falling_days
        
    def calc_big_boss_avg(self):
        file_path = r"D:\pythonTrading\insight_kospi.xlsx"
        today = datetime.today().strftime("%Y%m%d")
        yesterday = (datetime.today() - pd.Timedelta(days=1)).strftime("%Y%m%d")

        wb = load_workbook(file_path)

        # 1. log 시트 읽기
        if "log" not in wb.sheetnames:
            print("log 시트가 없음")
            return

        df = pd.read_excel(file_path, sheet_name="log", engine="openpyxl")

        # 2. 날짜/종목코드 기준 정렬
        if "날짜" in df.columns and "종목코드" in df.columns:
            df = df.sort_values(by=["종목코드", "날짜"], ascending=[True, True])
        else:
            print("log 시트에 '날짜' 또는 '종목코드' 컬럼 없음")
            return

        # 3. log 시트 덮어쓰기 (새 log1, log2 안 생기게!)
        ws = wb["log"]
        # 헤더 빼고 기존 데이터 전부 삭제
        ws.delete_rows(2, ws.max_row)

        # 정렬된 데이터 다시 채우기
        for row in dataframe_to_rows(df, index=False, header=False):
            ws.append([str(x) if not pd.isna(x) else "" for x in row])

        # 4. 오늘 날짜 데이터 → insight 시트 추가
        today_df = df[df["날짜"].astype(str) == today]
        
        if today_df.empty:   # 오늘 데이터 없으면 어제로 fallback
            print(f"오늘({today}) 데이터 없음 → 어제({yesterday}) 데이터로 대체")
            today_df = df[df["날짜"].astype(str) == yesterday]

        
        if "insight" not in wb.sheetnames:
            ws_insight = wb.create_sheet("insight")
            ws_insight.append(["날짜", "종목코드", "종목명", "종가", "형님매수평균", "하락일수"])
        else:
            ws_insight = wb["insight"]

        print(f"종목코드: ({df['종목코드']}), date: ({df['날짜']})")
        for idx, row in today_df.iterrows():
            big_boss_avg = self._get_big_boss_avg(row)
            print(f"종목코드: ({row['종목코드']}), avg: ({big_boss_avg})")
            
            falling_days = self._get_falling_days(df, row["종목코드"], row["날짜"])
            print(f"종목코드: ({row['종목코드']}), date: ({row['날짜']}), falling_days({falling_days})")

            if big_boss_avg != "" and falling_days >= 2:
                # insight 추가
                ws_insight.append([
                    str(row["날짜"]),
                    str(row["종목코드"]),
                    str(row["종목명"]),
                    str(row["종가"]),
                    str(big_boss_avg),
                    str(falling_days)
                ])

                # log 하이라이트 (엑셀 행 위치 맞춰 칠하기)
                excel_row_idx = idx + 2  # pandas index → excel row (헤더 보정)
                fill = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
                for cell in ws[excel_row_idx]:
                    cell.fill = fill

        wb.save(file_path)
        wb.close()
        
        print("==================================================")
        print("==================================================")
        print(datetime.today().strftime("%Y%m%d%H%M%S"),": averaging complete!!")
        input()