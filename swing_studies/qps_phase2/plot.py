from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

d=Path(__file__).resolve().parent
base=d.parent/"qps_phase1"
fig,(ax,hist)=plt.subplots(2,1,figsize=(10,7),layout="constrained")
for case,color,label in [(1,"#137063","Base"),(2,"#b45836","Stress")]:
    e=pd.read_csv(base/f"qps_equity_{case}.csv",index_col=0,parse_dates=True)
    ax.plot(e.index,e.equity/1e5,label=label,color=color)
b=pd.read_csv(d/"benchmark.csv",index_col=0,parse_dates=True).loc["2016":]
ax.plot(b.index,b.Close/b.Open.iloc[0]*10,label="Nifty 500 price index",color="#545f9b")
ax.set(ylabel="Value of ₹10 lakh (lakh)",title="Development-period equity")
ax.legend()
stats=pd.read_csv(d/"R_histogram.csv").pivot(index="R_range",columns="case",values="trades")
order=pd.read_csv(d/"R_histogram.csv").query("case==1").R_range
stats.loc[order].rename(columns={1:"Base",2:"Stress"}).plot.bar(ax=hist,color=["#137063","#b45836"],rot=18)
hist.set(xlabel="Net trade result (initial R)",ylabel="Trade count",title="Trade outcomes after costs")
hist.legend(title=None)
fig.savefig(d/"diagnosis.png",dpi=150)
