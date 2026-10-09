from insight import load_trend_data, compute_metrics

df = load_trend_data()
g2, f2, t2 = compute_metrics(df, days=2)
print('2일 구간:', f2, '~', t2)
print('g2 행수:', len(g2))
print(g2[['종목명', '연기금']].head(10))