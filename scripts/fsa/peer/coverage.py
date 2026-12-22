import pandas as pd
T=pd.read_csv('capital_tidy.csv'); L=pd.read_csv('capital_latest.csv')
rows=[]
for _,r in L.iterrows():
    g=T[(T.ticker==r.ticker)&(T.scope==r.scope)]
    lat=g[g.fy==r.latest_fy].iloc[0]; prev=g[(g.fy==r.latest_fy-1)&g.car_pct.notna()]
    miss=[]
    if r.stale: miss.append(f'latest report in folder is FY{int(r.latest_fy)}')
    elif r.latest_fy==2024: miss.append('no FY2025 report')
    for c,n in [('total_capital','total capital'),('rwa','RWA'),('tier1_ratio_pct','Tier 1 ratio')]:
        if pd.isna(lat[c]): miss.append(f'{n} not disclosed')
    if r.sector=='Bank' and pd.isna(lat.cet1_ratio_pct): miss.append('CET1 not disclosed')
    if len(prev)==0: miss.append('prior-year ratio not available')
    elif pd.isna(prev.iloc[0].total_capital) or pd.isna(prev.iloc[0].rwa): miss.append('prior-year capital/RWA not available')
    if 'CHECK' in ' '.join(g.notes.fillna('')): miss.append('prior-year ratio does not reconcile')
    rows.append(dict(ticker=r.ticker,name=r['name'],sector=r.sector,latest_fy=int(r.latest_fy),car=r.car_pct,
                     coverage='Full' if not miss else 'Partial',gaps='; '.join(miss)))
for t,n in [('NRBCBANK','NRBC Bank'),('SHAHJABANK','Shahjalal Islami Bank'),('SOUTHEASTB','Southeast Bank')]:
    rows.append(dict(ticker=t,name=n,sector='Bank',latest_fy=None,car=None,coverage='Not covered',gaps='folder empty; nothing on collector release'))
C=pd.DataFrame(rows).sort_values(['coverage','sector','name'])
C.to_csv('coverage_status.csv',index=False)
for k,g in C.groupby('coverage',sort=False):
    print(k,len(g),g.groupby('sector').size().to_dict())
    for _,x in g.iterrows(): print('  ',x.sector,'|',x['name'],'|',x.latest_fy,'|',x.gaps)
