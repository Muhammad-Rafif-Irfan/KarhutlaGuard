"""Capacity/parameter and holdout benchmark: CRC Sparse vs RNN vs LSTM, tuned configs."""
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
                    actual_log=values[idx,0]; pred_log=inverse_target(pred,lo[0],hi[0])
                    actual=np.maximum(0,np.expm1(actual_log)); forecast=np.maximum(0,np.expm1(pred_log))
                    rows.append({"model":name,"horizon":h,"fold":fold,"seed":seed,**detail,
                        "rmse_log1p":np.sqrt(np.mean((pred_log-actual_log)**2)),
                        "mae_log1p":np.mean(np.abs(pred_log-actual_log)),
                        "rmse_count":np.sqrt(np.mean((forecast-actual)**2)),
                        "mae_count":np.mean(np.abs(forecast-actual)),"n_test":len(idx)})
        train_end+=a.step_days
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True); raw=pd.DataFrame(rows)
    raw.to_csv(out/"capacity_raw.csv",index=False)
    summary=raw.groupby(["model","horizon"],as_index=False).agg(
        mean_rmse_log1p=("rmse_log1p","mean"),std_rmse_log1p=("rmse_log1p","std"),
        mean_mae_log1p=("mae_log1p","mean"),mean_rmse_count=("rmse_count","mean"),
        mean_mae_count=("mae_count","mean"),trainable_params=("trainable_params","mean"),
        fixed_params=("fixed_params","mean"),total_params=("total_params","mean"),
        units=("units","first"),lookback=("lookback","first"),folds=("fold","nunique"),seeds=("seed","nunique"))
    summary.to_csv(out/"capacity_summary.csv",index=False)
    for h in HORIZONS:
        p=summary[summary.horizon==h]; fig,ax=plt.subplots(figsize=(8,5))
        ax.bar(p.model,p.total_params); ax.set_ylabel("Total parameters (trainable + fixed)")
        ax.set_title(f"Best-config capacity — T+{h}"); ax.grid(axis="y",alpha=.25)
        fig.tight_layout(); fig.savefig(out/f"capacity_parameters_T{h}.png",dpi=170); plt.close(fig)
    print(summary.to_string(index=False)); print(f"Saved {len(raw)} rows to {out}")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",default="data/processed/daily_national_2024_2025.csv")
    p.add_argument("--out",default="capacity_benchmark_results"); p.add_argument("--seeds",type=int,default=3)
    p.add_argument("--epochs",type=int,default=120); p.add_argument("--patience",type=int,default=15)
    p.add_argument("--train-days",type=int,default=365); p.add_argument("--valid-days",type=int,default=60)
    p.add_argument("--test-days",type=int,default=60); p.add_argument("--step-days",type=int,default=60)
    run(p.parse_args())
