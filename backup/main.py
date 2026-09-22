import sys
import os
import time
import schedule
import yfinance as yf
import pandas as pd
#import anthropic

from kiwoom.kiwoom import *
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QTimer

from datetime import datetime
from google import genai
from slack_sdk import WebClient

# ==========================================
# 설정 및 인증 정보
# ==========================================
GEMINI_API_KEY = "AIzaSyDG5YRRwSjouL7dglgc8kZnitelEpSwXPI"
SLACK_TOKEN = "xoxb-10304067295408-10288966322849-71jzvBlplzUHLxNhuZMdXCP5"
SLACK_CHANNEL = "C0A83N7A90S"
SPREADSHEET_ID = "1otDhfW5tBU5Ic4OA6BWBPBLZ2YnVk-ZV7Z8BqPwKPmQ"

GID_BIG_PLAYERS = "562450449"             # 5억/10억 세력 계산 수식이 있는 시트 탭
GID_FOREIGNER_INSTITUTION = "1316081840"   # 개인/외국인/기관/투신 일별 수급 시트 탭

CLAUDE_API_KEY = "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"

client_gemini = genai.Client(api_key=GEMINI_API_KEY)
#client_claude = anthropic.Anthropic(api_key=CLAUDE_API_KEY)

# 글로벌 변수로 Kiwoom 인스턴스를 관리합니다.
kiwoom_agent = None

def analyze_and_get_insight():
    try:
        print("📊 구글 시트로부터 대금, 수량, 최종 종가 융합 '최근 10일치' 정밀 분석 중...")
        
        # 1. 원본 CSV 다운로드 주소 세팅
        url_fi = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/export?format=csv&gid={GID_FOREIGNER_INSTITUTION}"
        url_bp = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/export?format=csv&gid={GID_BIG_PLAYERS}"
        
        import requests
        import io
        
        headers = {'User-Agent': 'Mozilla/5.0'}
        res_fi = requests.get(url_fi, headers=headers)
        res_bp = requests.get(url_bp, headers=headers)
        
        df_fi = pd.read_csv(io.StringIO(res_fi.content.decode('utf-8', errors='ignore')))
        df_bp = pd.read_csv(io.StringIO(res_bp.content.decode('utf-8', errors='ignore')))
        
        # 안전하게 모든 컬럼의 데이터를 숫자형으로 변환 (날짜/종목명 제외)
        for df in [df_fi, df_bp]:
            for col in df.columns:
                if not any(keyword in str(col) for keyword in ['종목', 'name', 'date', '날짜']):
                    df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

        # ----------------------------------------------------
        # 🗓️ [정밀 타임스탬프 필터링] 최근 10일 추출 및 최종일 산출
        # ----------------------------------------------------
        if not df_fi.empty:
            df_fi['parsed_date'] = pd.to_datetime(df_fi.iloc[:, 0], format='%Y%m%d', errors='coerce')
            recent_10_days_fi = sorted(df_fi['parsed_date'].dropna().unique(), reverse=True)[:10]
            # 최종일(가장 최신 날짜) 따로 보관
            latest_date_fi = recent_10_days_fi[0] if len(recent_10_days_fi) > 0 else None
            df_fi = df_fi[df_fi['parsed_date'].isin(recent_10_days_fi)]
            
        if not df_bp.empty:
            df_bp['parsed_date'] = pd.to_datetime(df_bp.iloc[:, 0], format='%Y%m%d', errors='coerce')
            recent_10_days_bp = sorted(df_bp['parsed_date'].dropna().unique(), reverse=True)[:10]
            latest_date_bp = recent_10_days_bp[0] if len(recent_10_days_bp) > 0 else None
            df_bp = df_bp[df_bp['parsed_date'].isin(recent_10_days_bp)]

        # ----------------------------------------------------
        # 🧠 INSIGHT 1: 주체별(개인/외인/기관) 대금, 수량, 최종 종가 연산
        # ----------------------------------------------------
        # 시트 구조: 2=종목명, 3=종가, 4=개인수량, 5=외국인수량, 6=투신수량, 7=사모펀드수량, 8=연기금수량
        name_fi = df_fi.iloc[:, 2].astype(str).str.strip()
        close_fi = pd.to_numeric(df_fi.iloc[:, 3], errors='coerce').fillna(0)
        
        v_individual = pd.to_numeric(df_fi.iloc[:, 4], errors='coerce').fillna(0)
        v_foreigner = pd.to_numeric(df_fi.iloc[:, 5], errors='coerce').fillna(0)
        v_trust = pd.to_numeric(df_fi.iloc[:, 6], errors='coerce').fillna(0)
        v_private = pd.to_numeric(df_fi.iloc[:, 7], errors='coerce').fillna(0)
        v_pension = pd.to_numeric(df_fi.iloc[:, 8], errors='coerce').fillna(0)
        v_institution = v_trust + v_private + v_pension
        
        # 금액(대금) 계산: 수량 * 종가
        amt_individual = v_individual * close_fi
        amt_foreigner = v_foreigner * close_fi
        amt_institution = v_institution * close_fi
        
        df_calc_fi = pd.DataFrame({
            '종목명': name_fi,
            '개인대금': amt_individual, '개인수량': v_individual,
            '외국인대금': amt_foreigner, '외국인수량': v_foreigner,
            '기관대금': amt_institution, '기관수량': v_institution,
            'parsed_date': df_fi['parsed_date'],
            '종가': close_fi
        })
        df_calc_fi = df_calc_fi[~df_calc_fi['종목명'].isin(['0.0', 'nan', 'None', ''])]
        
        # 💡 [최종일 종가 맵핑 매직] 가장 최신 날짜의 종가만 딕셔너리로 뺌
        df_latest_fi = df_calc_fi[df_calc_fi['parsed_date'] == latest_date_fi]
        latest_close_map = dict(zip(df_latest_fi['종목명'], df_latest_fi['종가']))
        
        # 10일 누적 데이터 합산
        grouped_fi = df_calc_fi.groupby('종목명')[['개인대금', '개인수량', '외국인대금', '외국인수량', '기관대금', '기관수량']].sum()

        # 각 주체별 랭킹 분리 함수화
        def get_ranked_df(df, col_name, is_buy):
            ascending = False if is_buy else True
            limit = 10 if is_buy else 5
            condition = df[col_name] > 0 if is_buy else df[col_name] < 0
            return df[condition].sort_values(by=col_name, ascending=ascending).head(limit)

        inst_buy = get_ranked_df(grouped_fi, '기관대금', True)
        inst_sell = get_ranked_df(grouped_fi, '기관대금', False)
        foreign_buy = get_ranked_df(grouped_fi, '외국인대금', True)
        foreign_sell = get_ranked_df(grouped_fi, '외국인대금', False)
        indiv_buy = get_ranked_df(grouped_fi, '개인대금', True)
        indiv_sell = get_ranked_df(grouped_fi, '개인대금', False)

        # ----------------------------------------------------
        # 🧠 INSIGHT 2: 최근 10일 큰손 집중 매수 종목 (형님 수식)
        # ----------------------------------------------------
        name_bp = df_bp.iloc[:, 2].astype(str).str.strip() 
        close_bp = pd.to_numeric(df_bp.iloc[:, 3], errors='coerce').fillna(0)
        
        df_calc_bp_raw = pd.DataFrame({
            '종목명': name_bp, 'parsed_date': df_bp['parsed_date'], '종가': close_bp
        })
        df_latest_bp = df_calc_bp_raw[df_calc_bp_raw['parsed_date'] == latest_date_bp]
        latest_close_map_bp = dict(zip(df_latest_bp['종목명'], df_latest_bp['종가']))

        def get_safe_col(df, idx):
            if idx < len(df.columns):
                return pd.to_numeric(df.iloc[:, idx], errors='coerce').fillna(0)
            return pd.Series(0, index=df.index)

        E, F, H, I = get_safe_col(df_bp, 4), get_safe_col(df_bp, 5), get_safe_col(df_bp, 7), get_safe_col(df_bp, 8)
        K, L, N, O = get_safe_col(df_bp, 10), get_safe_col(df_bp, 11), get_safe_col(df_bp, 13), get_safe_col(df_bp, 14)
        Q, R, T, U = get_safe_col(df_bp, 16), get_safe_col(df_bp, 17), get_safe_col(df_bp, 19), get_safe_col(df_bp, 20)
        W, X, Z, AA = get_safe_col(df_bp, 22), get_safe_col(df_bp, 23), get_safe_col(df_bp, 25), get_safe_col(df_bp, 26)
        AC, AD, AF, AG = get_safe_col(df_bp, 28), get_safe_col(df_bp, 29), get_safe_col(df_bp, 31), get_safe_col(df_bp, 32)
        
        total_buy_bp = ((E * F - H * I) + (K * L - N * O) + (Q * R - T * U) + (W * X - Z * AA) + (AC * AD - AF * AG))
        
        df_calc_bp = pd.DataFrame({'종목명': name_bp, '형님매수총합': total_buy_bp})
        df_calc_bp = df_calc_bp[~df_calc_bp['종목명'].isin(['0.0', 'nan', 'None', ''])]

        top_big_players = df_calc_bp.groupby('종목명')['형님매수총합'].sum() 
        big_players_insight = top_big_players.sort_values(ascending=False).head(5)

        # ----------------------------------------------------
        # 📝 슬랙 삽입용 텍스트 포맷팅 (대금/수량/최종종가 매핑)
        # ----------------------------------------------------
        insight_text = "🚨 **[수급 노다지] 최근 10 거래일 주체별 상세 수급 레이더**\n"
        insight_text += "*(포맷: 10일누적대금 / 10일누적수량 / 최종일종가)*\n\n"
        
        def convert_to_smart_unit(amt):
            """금액이 1,000억(1e11) 이상이면 조 단위, 미만이면 억 단위로 가독성 극대화"""
            abs_amt = abs(amt)
            sign = "-" if amt < 0 else ""
            
            if abs_amt >= 100000000000:  # 1,000억 원 이상
                value_in_jo = abs_amt / 1000000000000
                return f"{sign}{value_in_jo:.2f}조"
            else:  # 1,000억 원 미만
                value_in_eok = abs_amt / 100000000
                return f"{sign}{value_in_eok:.0f}억"

        def format_line(i, name, amt, vol, close_dict):
            # 1. 종목명 5글자 자르기
            short_name = name[:5] + ".." if len(name) > 5 else name
            short_name = f"{short_name:<6}"
            
            # 2. 금액 스마트 단위 변환 (조/억 자동 판정)
            amt_txt = convert_to_smart_unit(amt)
            
            # 3. 수량 만 주 단위 변환
            vol_in_man = vol / 10000
            vol_txt = f"{vol_in_man:.0f}만주"
            
            # 4. 최종일 종가
            close_val = close_dict.get(name, 0)
            close_txt = f"{close_val:,.0f}원" if close_val > 0 else "미정"
            
            return f"> {i:2d}위. **{short_name}** ({amt_txt} / {vol_txt} / {close_txt})\n"

        # 🏛️ 1. 기관
        insight_text += "💼 **[기관] 10일 누적 순매수 TOP 10 (바닥권 관심주)**\n"
        for i, (idx, row) in enumerate(inst_buy.iterrows(), 1):
            insight_text += format_line(i, idx, row['기관대금'], row['기관수량'], latest_close_map)
        
        insight_text += "\n📉 **[기관] 10일 누적 순매도 TOP 5**\n"
        for i, (idx, row) in enumerate(inst_sell.iterrows(), 1):
            insight_text += format_line(i, idx, row['기관대금'], row['기관수량'], latest_close_map)
            
        insight_text += "\n" + "—"*20 + "\n\n"

        # ⚡ 2. 외국인
        insight_text += "🦅 **[외국인] 10일 누적 순매수 TOP 10 (탄력 드라이브주)**\n"
        for i, (idx, row) in enumerate(foreign_buy.iterrows(), 1):
            insight_text += format_line(i, idx, row['외국인대금'], row['외국인수량'], latest_close_map)
            
        insight_text += "\n📉 **[외국인] 10일 누적 순매도 TOP 5**\n"
        for i, (idx, row) in enumerate(foreign_sell.iterrows(), 1):
            insight_text += format_line(i, idx, row['외국인대금'], row['외국인수량'], latest_close_map)

        insight_text += "\n" + "—"*20 + "\n\n"

        # 🐜 3. 개인
        insight_text += "🐜 **[개인] 10일 누적 순매수 TOP 10 (설거지 주의주)**\n"
        for i, (idx, row) in enumerate(indiv_buy.iterrows(), 1):
            insight_text += format_line(i, idx, row['개인대금'], row['개인수량'], latest_close_map)
            
        insight_text += "\n📈 **[개인] 10일 누적 순매도 TOP 5 (메이저가 뺏어간 종목)**\n"
        for i, (idx, row) in enumerate(indiv_sell.iterrows(), 1):
            insight_text += format_line(i, idx, row['개인대금'], row['개인수량'], latest_close_map)

        insight_text += "\n" + "—"*20 + "\n\n"

        # 🐳 4. 큰손 세력 수급
        insight_text += "🐳 **[시장 큰손] 형님 수식 기반 집중 매수 TOP 5**\n"
        for i, (idx, val) in enumerate(big_players_insight.items(), 1):
            short_name = idx[:5] + ".." if len(idx) > 5 else idx
            short_name = f"{short_name:<6}"
            
            val_txt = convert_to_smart_unit(val)
            
            close_val = latest_close_map_bp.get(idx, 0)
            close_txt = f"{close_val:,.0f}원" if close_val > 0 else "미정"
            
            insight_text += f"> {i:2d}위. **{short_name}** (누적: {val_txt} / 종가: {close_txt})\n"
            
        return insight_text

    except Exception as e:
        print(f"❌ 데이터 분석 중 오류 발생: {e}")
        return "\n\n⚠️ [수급 데이터 분석 실패] 구글 시트 연결이나 컬럼명을 확인해 주십시오."
        
# ==========================================
# 리포트 생성 및 전송
# ==========================================
def run_agent():
    current_day = datetime.now().weekday()
    #if current_day in [0, 6]: 
    #    print(f"> 오늘은 {datetime.now().strftime('%A')}입니다. 장이 열리지 않아 리포트를 쉽니다.")
    #    return
        
    current_date = datetime.now().strftime('%Y-%m-%d')
    print(f"> 리포트 생성 프로세스 시작: {datetime.now()}")
    
    time.sleep(2.402)
    
    prompt = f"""
당신은 월스트리트 수석 투자 전략가이자, 남관형님의 50년 대계(大計)를 함께하는 동반자 '남달라'입니다.
오늘 날짜 {current_date}를 기준으로,  깊이 있게 읽고 '사고의 확장'을 할 수 있는 묵직하고 심도 있는 장기적 관점의 리포트를 작성하세요.
단순한 일희일비식 정보 나열을 배제하고, 기술적 식견과 매크로 수급의 이면을 찌르는 '주옥같은' 통찰을 제공해야 합니다.

[핵심 미션]
단기 변동성은 소음으로 취급합니다. '실행의 시대'에 걸맞은 진입장벽 높은 기술(Heavy Asset / HALO),
인프라의 본질(인터코넥트, 전방위 사이버 보안 등)을 중심으로 미래 시장의 진짜 주인공을 추적하세요.
특히 시장이 놓치기 쉬운 글로벌 규제 위반, 지정학적 리스크, 대형 쇼크 뉴스를 포착하는 데 집중하세요.

[절대 규칙]
- 언급되는 모든 기업은 나스닥, NYSE, 코스피, 코스닥에 상장되어 현재 거래 중인 '실존 기업'이어야 합니다.
가상의 티커나 존재하지 않는 기업은 에이전트 신뢰도에 치명적입니다.
조건에 맞는 기업이 없다면 과감히 생략하세요.

[작성 지침 및 섹션 구성]

🚀 밤 사이 글로벌 마켓 서머리 & 인사이트 (Market Summary)
- 단순 지수 나열을 금지합니다. '왜(Why)'에 집중하여 거시 경제와 글로벌 시장의 흐름을 3~4개의 묵직한 분석으로 정리하세요.
- [⚠️ 시장 판도 변화 뉴스]: 꼭 초대형 메가 쇼크가 아니더라도, 밤 사이 발생한 글로벌 규제 변화, 기업 지배구조 변동,
메이저 기업의 실적 및 계약 관련 이슈 등 시장에 실질적인 영향을 줄 수 있는 핵심 뉴스들을 제목과 배경 중심으로 반드시 1~2개 포함하세요.
이는 시장의 판도가 바뀌는 기회와 위기를 선제적으로 포착하여 절대 놓치지 않기 위함입니다.

🔥 시장의 심장 (Hot Sector TOP 3)
- 주가 위치는 낮으나 영리한 돈(Smart Money)인 '투신, 사모펀드, 외국인'의 매집이 포착되는 핫 섹터 3개를 선정하세요.
- 형식: [이모지] **섹터명** | 대장주(미/국) | 장기 수급 인사이트 (기관의 매집 배경 및 모멘텀 분석)

🎯 국장 단기 타격: 트리플 매집 바닥주 (Short-term Smart Money Track)
- 코스피/코스닥 시장에서 현재 주가는 역사적 바닥권이거나 상대적 약세(눌림목) 구간에 있으나,
최근 5~20거래일간 **외국인 + 투신 + 사모펀드가 동시에 쓸어 담고(쌍끌이 이상 순매수),
개인은 공포에 질려 물량을 던지는(순매도)** 실존 종목을 최대 3개 발굴하여 리포트 하세요.
조건에 맞는 기업이 없다면 과감히 생략하세요.
- 개미들이 지쳐서 나간 자리를 메이저들이 채우는 '빈집'을 선점한 뒤, 향후 호재 뉴스가 터지며 개인이 탐욕적으로 왕창 사고 외국인이 이탈하려 할 때 털고 나오는 단기 매매 전략에 완벽히 부합해야 합니다.
- 형식:
  - **종목명 (종목코드)**
  - 📉 **주가 위치:** 상대적 약세 및 바닥권인 이유 분석
  - 🐋 **메이저 수급 현황:** 외인/투신/사모의 동반 매집 규모와 개인의 손절 흐름 요약
  - ⚡ **단기 모멘텀 & 탈출 시그널:** 단기 반등을 촉발할 재료와 향후 개인 매수 폭증 시 대응할 시나리오

📊 주식 투자 4대 핵심 장기 뷰 (The 4 Pillars)
- **Macro (거시):** 연준의 정책 기조 및 글로벌 유동성의 장기적 방향성.
- **Fundamental (펀더멘털):** 기술의 독점력과 마르지 않는 현금 흐름(구독 경제, 인프라 장악력).
- **Technical (기술적 분석):** 단기 60일선이 아닌, 200일 이동평균선과 장기 매물대를 기준으로 한 추세 신뢰도.
- **Sentiment (심리):** 개미(개인)들의 흥분도와 대중의 소외 여부 판별. "개인이 달려들 때가 털고 나갈 타이밍"이라는 원칙 기준.

💎 밸류에이션 저평가 발굴 (Value Pick)
- 아래의 5가지 까다로운 재무 조건을 완벽히 통과한 '실존 저평가 진주'를 찾아 분석하세요.
  - 0 < PER <= 10배
  - 0 < PBR <= 1.2배
  - ROE 최근 결산 10% 이상 (자본 대비 수익성 확보)
  - 영업이익률 최근 결산 5% 이상 (본업의 마진 유지)
  - 부채비율 150% 이하 (금리 변동기 재무 안전성)

🌍 글로벌 지식 & 데이터 인프라 (Core Insight)
- 🔴 [CNBC] 지금 당장 헤드라인에 뜰 법한 매크로 뉴스 요약.
- 🎈 [X 실시간 동향]: 밤 사이 실시간으로 월가 펀드매니저들과 테크 전문가들 사이에서 가장 뜨겁게 논쟁이 되었던 날것의 메시지와 시장 반응 요약.
- 📊 [Investing.com 글로벌 자산 분석]: VIX, 공포/탐욕 지수, 달러 인덱스, 환율(특히 엔화 변동 추이)을 통한 위험자산 회피 심리와 장기 자금 이동 경로 진단.
- 📱 [Yahoo Finance 기업 펀더멘털]: 메이저 기업들의 특이 거래량 폭발, 지분 변동 공시, M&A 징후, 대형 기관 블록딜 동향 정밀 타격.
- 💡 [McKinsey 미래 전략 보고서]: AI 에이전트, 우주항공, 인프라 에너지 등 거대한 패러다임 전환 속 전략적 사고 확장 도움말.
- 📉 [FRED 매크로 데이터 룸]: 미 국채 10년물 금리, 장단기 금리차, 통화량(M2) 등 거시 경제 뼈대 데이터 해석 및 시장 압박 수준 계량화.
- 📋 [The Kobeissi Letter 이면의 리스크]: 지표간 모순점(고용 vs 인플레 등)을 날카롭게 지적하고 월가가 숨기는 핵심 리스크 1가지 폭로.
- 📇 [Wall St Engine 기관 수급 레이더]: 대형 기관들이 바닥권에서 조용히 매집을 완료해가고 있는 핵심 백본(Backbone) 섹터 자금 유입 경로 포착.

[가독성 규칙]
- 긴 출근길 지하철에서 긴 호흡으로 정독할 수 있도록 문장은 비문 없이 묵직하고 세련되게 작성하되, 모바일 가독성을 유지하세요.
- 섹션 구분을 위해 가로선(---)을 쓰지 말고, 확실한 볼드체(**)와 이모지만을 활용하세요.
- 데이터와 종목 분석은 테이블 형태를 절대 금지하며, 위에서 아래로 스크롤하며 읽기 가장 편한 '세로형 리스트' 구조로 일관되게 작성하세요.
"""
    
    #print(f"prompt: {prompt}")
    try:
        print("--- 사용 가능한 모델 리스트 ---")
        for m in client_gemini.models.list():
            #print(f"Model: {m.name}, Supported: {m.supported_actions}")
            log_agent(f"Model: {m.name}")
        print("------------------------------")
        
        models = [
            'models/gemini-3.5-flash',           # 1순위: 현재 가장 빠르고 똑똑한 최신 세대 표준 Flash
            'models/gemini-3.1-flash-lite',      # 2순위: 3.1 세대의 lite 버전 (속도 최강, API 할당량 분산용)
            'models/gemini-2.5-flash',           # 3순위: 구버전이 되었지만 신뢰도 높은 2.5 Flash
            'models/gemini-2.5-flash-lite',
            'models/gemini-3.1-pro-preview',      # 4순위: 복잡한 추론이나 시황 꼬였을 때 해결사 (Pro급 지능)
            'models/gemini-2.0-flash'
        ]
        
        response = None
        for model_name in models:
            try:
                #print(f"> {model_name} 호출 시도 중...")
                log_agent(f"> {model_name} 호출 시도 중...")
                response = client_gemini.models.generate_content(model=model_name, contents=prompt)
                if response:
                    #print(f"✅ {model_name} 성공!")
                    log_agent(f"✅ {model_name} 성공!")
                    break
            except Exception as e:
                err_str = str(e)
                if "429" in err_str and "free_tier" in err_str:
                    # 무료 한도 초과 → 즉시 다음 모델
                    print(f"> {model_name} 무료 할당량 초과, 다음 모델로 스킵")
                    continue
                
                elif "429" in err_str:
                    # 일시적 과부하 → 짧게 대기 후 재시도 1회
                    print(f"> {model_name} 일시 과부하, 30초 대기 후 재시도...")
                    time.sleep(30)
                    try:
                        response = client_gemini.models.generate_content(
                            model=model_name, contents=prompt
                        )
                        if response:
                            print(f"✅ {model_name} 재시도 성공!")
                            break
                    except:
                        print(f"> {model_name} 재시도도 실패, 다음 모델로")
                        continue
                
                elif "503" in err_str:
                    # 서버 불안정 → 15초 대기 후 재시도 1회
                    print(f"> {model_name} 서버 불안정, 15초 대기 후 재시도...")
                    time.sleep(15)
                    try:
                        response = client_gemini.models.generate_content(
                            model=model_name, contents=prompt
                        )
                        if response:
                            print(f"✅ {model_name} 재시도 성공!")
                            break
                    except:
                        print(f"> {model_name} 재시도도 실패, 다음 모델로")
                        continue
                
                elif "404" in err_str:
                    # 모델 없음 → 즉시 스킵
                    print(f"> {model_name} 지원 종료 모델, 스킵")
                    continue
                
                else:
                    print(f"> {model_name} 알 수 없는 오류: {e}")
                    continue

        if response:
            try:
                slack = WebClient(token=SLACK_TOKEN)
                ai_text=response.text
                
                sheet_insight = analyze_and_get_insight()
                final_report = ai_text + sheet_insight + (
                    "\n\n---\n"
                    "📌 *실시간 시황 속보 빠르게 보기*\n"
                    "• <https://news.einfomax.co.kr/news/articleList.html|연합인포맥스 전체 실시간 속보>\n"
                    "• <https://news.einfomax.co.kr/news/articleList.html?sc_section_code=S1N21|연합인포맥스 뉴욕증시/해외시황>\n"
                )
                slack.chat_postMessage(channel=SLACK_CHANNEL, text=final_report)
                print("✅ 슬랙 리포트 전송 성공!")
            except Exception as e:
                print(f"❌ 슬랙 전송 실패: {e}")
        else:
            print("❌ 모든 모델 호출 실패. 할당량 초과 혹은 서버 점검 중입니다.")

    except Exception as e:
        if "429" in str(e):
            print("❌ 할당량 초과! 1분 후 재시도 하거나 모델을 확인하세요.")
        else:
            print(f"❌ 오류 발생: {e}")
    sys.exit(0)
            
def log_agent(message):
        #print(message)
        file = open('agent_'+ datetime.today().strftime("%Y%m%d") + '.txt', 'a')
        file.write(datetime.today().strftime("%Y%m%d%H%M%S") + f" {message}"+"\n")
        file.close()

def run_code_task():
    global kiwoom_agent
    
    if kiwoom_agent is None:
        print("> Kiwoom 인스턴스가 존재하지 않아 실행할 수 없습니다.")
        return

    try:
        kiwoom_agent.run_code()        
        time.sleep(2.402)
        kiwoom_agent.run_log()
        
    except Exception as e:
        print(f"❌ kiwoom.run_code 오류: {e}")

def run_log_task():
    global kiwoom_agent
    
    if kiwoom_agent is None:
        print("> Kiwoom 인스턴스가 존재하지 않아 실행할 수 없습니다.")
        return

    try:
        kiwoom_agent.run_log()
    except Exception as e:
        print(f"❌ 키움증권 데이터 수집 중 오류 발생: {e}")




def test():
    global kiwoom_agent
    
    if kiwoom_agent is None:
        print("> Kiwoom 인스턴스가 존재하지 않아 실행할 수 없습니다.")
        return

    try:
        kiwoom_agent.run_may_historical_data_backup()
    except Exception as e:
        print(f"❌ 키움증권 test: {e}")
        
        
def get_code():
    global kiwoom_agent
    
    if kiwoom_agent is None:
        print("> Kiwoom 인스턴스가 존재하지 않아 실행할 수 없습니다.")
        return
    kiwoom_agent.get_code()
    time.sleep(10)
    
    
    kiwoom_agent.dynamicCall("SetInputValue(QString, QString)", "종목코드", "012450") #012450: 한화에어로스페이스
    kiwoom_agent.dynamicCall("CommRqData(QString, QString, int, QString)", "종목상세정보요청", "opt10001", 0, kiwoom_agent.screen_my_account)
    kiwoom_agent.get_code_info_loop.exec_()
            
            
            
    try:
        kiwoom_agent.get_code()
    except Exception as e:
        print(f"❌ 키움증권 get_code: {e}")

def get_samsung_suqub_volume():
    # 1. 대상 종목 및 날짜 지정
    ticker = "005930"  # 삼성전자
    target_dates = ["20260716", "20260715", "20260714"]  # 최신순 정렬
    
    print("=" * 65)
    print("🎯 삼성전자(005930) KRX 공식 지정 주체별 순매수 수량 (Volume) 검증")
    print("=" * 65)
    
    for date in target_dates:
        try:
            # 2. 거래소 원장으로부터 해당 일자 KOSPI 시장의 전 종목 수급 데이터 로드
            # division="volume"을 명시해야 금액(원)이 아닌 '수량(주)'으로 칼같이 뽑힙니다.
            df = stock.get_market_net_purchases_of_equities_by_ticker(
                fromdate=date, 
                todate=date, 
                market="KOSPI", 
                division="volume"
            )
            
            # 3. 데이터프레임에 삼성전자가 정상적으로 존재하는지 체크
            if ticker in df.index:
                row = df.loc[ticker]
                
                # 형님이 요청하신 핵심 메이저 주체 추출
                ant = row['개인']
                foreign = row['외국인합계']
                investment_trust = row['투신']
                private_equity = row['사모펀드']
                pension_fund = row['연기금']
                
                # 가독성 좋게 출력 (+ 기호와 콤마 포맷팅)
                print(f"📅 기준일자: {date[:4]}-{date[4:6]}-{date[6:]}")
                print(f"   ▶ 개  인   : {ant:+,} 주")
                print(f"   ▶ 외국인   : {foreign:+,} 주")
                print(f"   ▶ 투  신   : {investment_trust:+,} 주")
                print(f"   ▶ 사모펀드 : {private_equity:+,} 주")
                print(f"   ▶ 연기금   : {pension_fund:+,} 주")
                print("-" * 50)
            else:
                print(f"📅 기준일자: {date} -> 삼성전자 데이터가 누락되었거나 장이 열리지 않은 날입니다.")
                
        except Exception as e:
            print(f"🚨 {date} 데이터 수집 중 에러 발생: {e}")
            
    print("=" * 65)
    
if __name__ == "__main__":
    # OpenAPICtrl 구동을 위해 PyQt5 QApplication을 먼저 실행합니다.
    app = QApplication(sys.argv)
    
    print(f"[{datetime.now()}] 🔑 키움오픈API 연결 및 로그인 시도 중...")
    try:
        kiwoom_agent = Kiwoom()
        print("✅ 키움증권 OpenAPI 인스턴스화 성공!")
    except Exception as e:
        print(f"❌ 키움증권 OpenAPI 연결 실패 (32비트 환경 확인 필요): {e}")

    # [스케줄 등록]
    schedule.every().day.at("06:00").do(run_agent)
    schedule.every().day.at("18:32").do(run_code_task)
    
    
    #테스트 걸 때!!
    schedule.every().day.at("20:16").do(test)
    #schedule.every().day.at("17:41").do(get_code)
    
    #schedule.every().day.at("23:00").do(run_code_task)

    print(f"\n[{datetime.now()}] 🤖 남달라 에이전트가 가동되었습니다.")
    print("⚠️ 주의: 이 프로그램 창을 끄지 말고 계속 유지해 주세요.\n")
    
    #test_insight = analyze_and_get_insight()
    #print(test_insight)

    while True:
        schedule.run_pending()
        app.processEvents()
        time.sleep(1)