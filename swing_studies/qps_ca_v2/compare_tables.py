from pathlib import Path
import pandas as pd
p=Path(__file__).resolve().parent
old=p.parent/'qps_phase2';new=p/'results'
for name,keys in [('cohorts',['case','dimension','bucket']),('R_histogram',['case','R_range']),('summary',['case']),('years',['case','year']),('drawdowns',['case','peak','trough'])]:
 a=pd.read_csv(old/(name+'.csv'));b=pd.read_csv(new/(name+'.csv'));r=a.merge(b,on=keys,how='outer',suffixes=('_old','_v2'))
 for col in a.select_dtypes('number').columns:
  if col not in keys:r[col+'_change']=r[col+'_v2']-r[col+'_old']
 r.to_csv(p/(name+'_changes.csv'),index=False)

