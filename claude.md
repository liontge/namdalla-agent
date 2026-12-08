# 남달라 에이전트

## 목적
키움 OpenAPI+로 한국 주식 투자자별 수급(개인/외국인/투신/사모/연기금)을 수집해
Supabase에 저장하고, 신호를 계산해 LLM 리포트를 텔레그램(@namdalla)으로 발송.
장중 알림은 follow_trade.py.

## 환경 (중요)
- Windows, 32비트 파이썬 conda 환경 nsy240, 경로 D:\pythonTrading
- 키움 로그인은 동시에 1개만 가능. 나중 로그인이 먼저 것을 끊음.
- TR 간격 TR_SLEEP 3.6초 / TR_SLEEP_FAST 2.4초 준수. 오류 -100/-101/-102 주의.
- get_code(조건검색) 실행에 -X utf8 금지 (code_*.txt는 cp949). 출력 리다이렉트는 PYTHONIOENCODING=utf-8.

## 흐름
작업 스케줄러 평일 20:55 bat -> python -u main.py -> 21:00 task_collect_and_report():
휴장일 확인 -> kiwoom.run_daily(수집) -> DB 저장건수가 요청의 90% 이상이면
로그 아카이브 + 리포트 발송, 아니면 error_log.txt 기록. 항상 sys.exit(0).
PC가 꺼져 있으면 수집/리포트 둘 다 누락됨 (목/금 누락 사례).

## 모듈
- kiwoom.py: 로그인, 조건검색, opt10059 투자자 수집, backfill_trend(dates, code_file=)
- insight.py: 지표, 자금 흐름 요약, 사자 신호(compute_lion_stages/format_lion)
- report.py: LLM 프롬프트(기준일 basis), 텔레그램 발송. LLM은 Claude Haiku, Gemini 폴백 (config.py)
- db.py: Supabase. daily_log.py: daily_signal_log 저장
- backtest_pension.py: 신호 백테스트 (DB 읽기 전용). 옵션 없음=기본+임계값 그리드, --variants=신호 정의 변형, --control=직전 5일 등락률 통제, --robust=t+1 진입·횡단면 회귀 통제·Newey-West t

## DB
investor_trend, daily_signal_log, bigmoney_log(수집 중단, 건드리지 말 것)

## 규칙
- .env, credentials.json은 읽지도 커밋하지도 않는다.
- 테스트 때 구독자 채널로 보내지 말 것: report.send_telegram = print 로 대체.
- 테스트용 별도 스크립트/환경변수를 새로 만들지 않는다. 실제 파일로 검증.
- 사자 신호 임계값(LION_HEAVY=8, LION_MIN_EOK=20억)은 가설. 2026-12-08 백테스트(146거래일, 신호 판정 122일):
  임계값 그리드(HEAVY 4~12, MIN_EOK 10~40)와 정의 변형(기관/연기금/외인 조합) 모두 +5일 초과수익 없음.
  직전 5일 등락률 통제 시 기관·연기금 매집 통제초과 약 -0.1%~0% (원래 음의 초과수익은 급등 종목 편중 때문, 추정).
  즉 수익 예측 신호로는 근거 없음 -> 임계값 변경 안 함, 리포트는 수급 상태 표시로만 해석.
  --robust(t+1 진입, 직전1·5일 등락 회귀 통제, NW t): 사자·기관매집·연기금매집 |t|<1로 무효 재확인.
  경계(기관 투매+개인 매수)는 +5일 통제 후 -1.8%p, t=-3.2 (t+1 진입). 회피 신호 후보지만 미확정:
  날짜 73일·약 280건, 약 20개 조합 시험(다중검정), 개인 조건 뺀 '기관매도'는 불안정. 결측률 신호/전체 비슷(이탈 편향 작음).
  한계: 7개월, 조건검색 종목군 생존 편향, 5/10일 구간 중복. 데이터가 더 쌓이면 재실행.

## 사용자 선호
한국어, 결론 먼저, 사실/추정 구분, 전체 재작성 말고 변경 부분(diff)만,
선택지는 비교 후 하나 추천, 확인 전에 단정하지 않기.

## TODO
- 실제 21시 스케줄러 자동 실행(키움 자동로그인, -102) 검증
- Supabase count="exact" 실환경 확인
- 사자 신호 재검증: 데이터 누적 후 backtest_pension.py --robust 재실행. 경계 신호가 계속 유의하면 리포트 비중 상향 검토 (현재 결과는 위 규칙 참고)
- 장애 알림을 개인 채팅으로 (개인 chat id 필요)