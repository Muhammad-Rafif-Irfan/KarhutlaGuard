"""Per-unit capacity benchmark with validation-best hyperparameters held fixed.
Models: CRC Sparse, RNN, LSTM. Only hidden/reservoir size varies in this sweep.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from ML.CRC.benchmark_common import load_data, scale_fold, inverse_target
from ML.CRC.best_benchmark_runner import predict_fold

MODELS=("CRC Sparse","RNN","LSTM")
HORIZONS=(1,3,7)
UNITS=(32,50,64,80,100,128,150,200,256,300,350,400)
COLORS={"CRC Sparse":"#0072B2","RNN":"#E69F00","LSTM":"#009E73"}

def run(a):
    values,dates,_=load_data(Path(a.data)); n=len(values)
    rows=[]; fold=0; train_end=a.train_days
    if n < train_end+a.valid_days+a.test_days:
        raise ValueError("Not enough observations for configured folds.")
    while train_end+a.valid_days+a.test_days<=n:
        fold+=1; val_end=train_end+a.valid_days; test_end=min(val_end+a.test_days,n)
        if 0<n-test_end<a.step_days: test_end=n
        scaled,lo,hi=scale_fold(values,train_end)
        print(f"FOLD {fold}: test {dates.iloc[val_end].date()}..{dates.iloc[test_end-1].date()}")
        for h in HORIZONS:
            for name in MODELS:
                for units in UNITS:
                    for seed in range(a.seeds):
                        idx,pred,detail=predict_fold(name,h,scaled,train_end,val_end,test_end,
                            seed,a.epochs,a.patience,units_override=units)
                        actual_log=values[idx,0]; pred_log=inverse_target(pred,lo[0],hi[0])
                        actual=np.maximum(0,np.expm1(actual_log)); forecast=np.maximum(0,np.expm1(pred_log))
                        rows.append({"model":name,"horizon":h,"units":units,"fold":fold,"seed":seed,
                            **{k:v for k,v in detail.items() if k not in ("units","lookback")},
                            "lookback":detail["lookback"],
                            "rmse_log1p":float(np.sqrt(np.mean((pred_log-actual_log)**2))),
                            "mae_log1p":float(np.mean(np.abs(pred_log-actual_log))),
                            "rmse_count":float(np.sqrt(np.mean((forecast-actual)**2))),
                            "mae_count":float(np.mean(np.abs(forecast-actual))),
                            "n_test":len(idx)})
                    print(f"  {name} T+{h} units={units} complete")
        train_end+=a.step_days
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    raw=pd.DataFrame(rows); raw.to_csv(out/"capacity_per_unit_raw.csv",index=False)
    summary=raw.groupby(["model","horizon","units"],as_index=False).agg(
        mean_rmse_log1p=("rmse_log1p","mean"),std_rmse_log1p=("rmse_log1p","std"),
        mean_mae_log1p=("mae_log1p","mean"),mean_rmse_count=("rmse_count","mean"),
        mean_mae_count=("mae_count","mean"),trainable_params=("trainable_params","mean"),
        fixed_params=("fixed_params","mean"),total_params=("total_params","mean"),
        folds=("fold","nunique"),seeds=("seed","nunique"))
    summary.to_csv(out/"capacity_per_unit_summary.csv",index=False)
    for h in HORIZONS:
        subset=summary[summary.horizon==h]
        fig,ax=plt.subplots(figsize=(10,6))
        for name,g in subset.groupby("model"):
            g=g.sort_values("units")
            ax.plot(g.units,g.mean_rmse_log1p,marker="o",label=name,color=COLORS[name])
        ax.set_xlabel("Reservoir / hidden units"); ax.set_ylabel("Mean test RMSE (log1p)")
        ax.set_title(f"Forecast Error by Unit Size — T+{h}")
        ax.grid(True,alpha=.25); ax.legend(); fig.tight_layout()
        fig.savefig(out/f"rmse_vs_units_T{h}.png",dpi=170); plt.close(fig)
        fig,ax=plt.subplots(figsize=(10,6))
        for name,g in subset.groupby("model"):
            g=g.sort_values("units")
            ax.plot(g.total_params,g.mean_rmse_log1p,marker="o",label=name,color=COLORS[name])
        ax.set_xlabel("Total parameters (trainable + fixed)"); ax.set_ylabel("Mean test RMSE (log1p)")
        ax.set_title(f"Forecast Error by Total Parameters — T+{h}")
        ax.grid(True,alpha=.25); ax.legend(); fig.tight_layout()
        fig.savefig(out/f"rmse_vs_parameters_T{h}.png",dpi=170); plt.close(fig)
    fig,ax=plt.subplots(figsize=(12,6))
    x=np.arange(len(UNITS)); width=.24
    for i,name in enumerate(MODELS):
        g=(summary[summary.model==name].groupby("units",as_index=False).total_params.mean()
           .set_index("units").reindex(UNITS))
        ax.bar(x+(i-1)*width,g.total_params.to_numpy(),width=width,
               label=name,color=COLORS[name])
    ax.set_xticks(x,[str(v) for v in UNITS]); ax.set_xlabel("Reservoir / hidden units")
    ax.set_yscale("log")
    ax.set_ylabel("Total parameters (trainable + fixed, log scale)")
    ax.set_title("Total Parameter Count by Unit Size")
    ax.text(.99,.02,"Log scale makes the CRC Sparse parameter counts visible alongside RNN and LSTM.",
        transform=ax.transAxes,ha="right",va="bottom",fontsize=8,color="#555555")
    ax.grid(axis="y",which="both",alpha=.25); ax.legend(); fig.tight_layout()
    fig.savefig(out/"total_parameters_by_units.png",dpi=170); plt.close(fig)
    (summary.groupby(["model","units"],as_index=False).total_params.mean()
        .to_csv(out/"total_parameters_by_units.csv",index=False))
    print(summary.to_string(index=False))
    print(f"Saved {len(raw)} benchmark rows to {out}")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",default="data/processed/daily_national_2024_2025.csv")
    p.add_argument("--out",default="capacity_benchmark_results")
    p.add_argument("--seeds",type=int,default=3); p.add_argument("--epochs",type=int,default=120)
    p.add_argument("--patience",type=int,default=15); p.add_argument("--train-days",type=int,default=365)
    p.add_argument("--valid-days",type=int,default=60); p.add_argument("--test-days",type=int,default=60)
    p.add_argument("--step-days",type=int,default=60)
    run(p.parse_args())
