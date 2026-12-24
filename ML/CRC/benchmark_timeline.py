"""Chronological holdout timeline: CRC Sparse vs RNN vs LSTM with tuned configs."""
from __future__ import annotations
import argparse
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from ML.CRC.benchmark_capacity_comparison import load_data,scale_fold,inverse_target
from ML.CRC.best_benchmark_runner import predict_fold
MODELS=("CRC Sparse","RNN","LSTM"); HORIZONS=(1,3,7)
def run(a):
    values,dates,_=load_data(Path(a.data)); n=len(values); rows=[]; fold=0; train_end=a.train_days
    while train_end+a.valid_days+a.test_days<=n:
        fold+=1; val_end=train_end+a.valid_days; test_end=min(val_end+a.test_days,n)
        if 0<n-test_end<a.step_days: test_end=n
        scaled,lo,hi=scale_fold(values,train_end)
        print(f"FOLD {fold}: test {dates.iloc[val_end].date()}..{dates.iloc[test_end-1].date()}")
        for h in HORIZONS:
            for name in MODELS:
                for seed in range(a.seeds):
                    idx,pred,detail=predict_fold(name,h,scaled,train_end,val_end,test_end,seed,a.epochs,a.patience)
                    pred_log=inverse_target(pred,lo[0],hi[0])
                    actual=np.maximum(0,np.expm1(values[idx,0])); forecast=np.maximum(0,np.expm1(pred_log))
                    for i,yhat,y in zip(idx,actual,forecast):
                        rows.append({"date":dates.iloc[i].strftime("%Y-%m-%d"),"fold":fold,"horizon":h,
                            "model":name,"seed":seed,"units":detail["units"],"lookback":detail["lookback"],
                            "actual_hotspots":float(yhat),"predicted_hotspots":float(y)})
        train_end+=a.step_days
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True); frame=pd.DataFrame(rows)
    frame.to_csv(out/"timeline_predictions.csv",index=False)
    for h in HORIZONS:
        part=frame[frame.horizon==h]; actual=part[["date","actual_hotspots"]].drop_duplicates("date").sort_values("date")
        fig,ax=plt.subplots(figsize=(15,6))
        ax.plot(pd.to_datetime(actual.date),actual.actual_hotspots,color="black",linewidth=2,label="Actual hotspots")
        for name,g in part.groupby("model"):
            line=g.groupby("date",as_index=False).predicted_hotspots.mean().sort_values("date")
            ax.plot(pd.to_datetime(line.date),line.predicted_hotspots,linewidth=1.2,label=name)
        ax.set_title(f"Forecast Timeline — T+{h} (validation-best configs)")
        ax.set_xlabel("Date"); ax.set_ylabel("Daily FIRMS hotspot count (national aggregate)")
        ax.grid(True,alpha=.25); ax.legend(ncol=3); fig.autofmt_xdate(); fig.tight_layout()
        fig.savefig(out/f"forecast_timeline_T{h}.png",dpi=170); plt.close(fig)
    print(f"Saved {len(frame)} dated predictions to {out}")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",default="data/processed/daily_national_2024_2025.csv")
    p.add_argument("--out",default="timeline_benchmark_results"); p.add_argument("--seeds",type=int,default=3)
    p.add_argument("--epochs",type=int,default=120); p.add_argument("--patience",type=int,default=15)
    p.add_argument("--train-days",type=int,default=365); p.add_argument("--valid-days",type=int,default=60)
    p.add_argument("--test-days",type=int,default=60); p.add_argument("--step-days",type=int,default=60)
    run(p.parse_args())
