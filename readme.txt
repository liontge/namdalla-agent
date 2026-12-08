#아래 블로그를 보고 따라했어요.

anaconda 설치: https://steady-coding.tistory.com/270
vs code 설치: https://steady-coding.tistory.com/271
키움API 호출: https://steady-coding.tistory.com/298
키움 로그인: https://steady-coding.tistory.com/323
계좌번호 가져오기: https://steady-coding.tistory.com/324
로그인상태확인, 개인정보 조회, 로그아웃: https://steady-coding.tistory.com/325
예수금조회: https://steady-coding.tistory.com/327
         https://steady-coding.tistory.com/329
계좌 잔고 조회: https://steady-coding.tistory.com/330
            https://steady-coding.tistory.com/332
			
#flow
1. 조건식을 통해서 종목 코드를 가져와요.
2. 코드로 "opt10001" TR 호출해서 리츠와 스팩을 걸러내고 현재가와 종목명을 가져와서 로그를 쌓아요.
  => code_YYYYMMDD.txt
3. code_YYYYMMDD.txt 파일에서 코드를 읽어서 "opt10055" TR 호출해서 체결시간, 체결가, 체결량을 가져와서 로그를 쌓아요.
  => log_YYYYMMDD.txt
3.1. 5억 이상 거래도 로그를 쌓아요.
  => conclusion_YYYYMMDD.txt
4. log_YYYYMMDD.txt 파일에 있는 로그를 엑셀파일에 붙여넣어서 형님들의 동태를 살펴요.
  => 인사이트.xlsx