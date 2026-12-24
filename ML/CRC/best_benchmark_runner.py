"""Shared training/prediction helpers for frozen best-config benchmarks."""
from __future__ import annotations
import numpy as np
import torch
from torch import nn
from sklearn.linear_model import Ridge
from ML.CRC.benchmark_capacity_comparison import RecurrentRegressor, make_samples
from ML.CRC.best_benchmark_configs import BEST_CONFIGS
from ML.CRC.crc_sparse import crc_stateful_features

def predict_fold(model_name,horizon,scaled,train_end,val_end,test_end,seed,epochs,patience,units_override=None):
    cfg=BEST_CONFIGS[model_name][horizon]
    units=units_override or cfg["units"]\n    lookback=cfg.get("lookback",14)
    train_targets=np.arange(lookback-1+horizon,train_end)
    val_targets=np.arange(train_end,val_end)
    test_targets=np.arange(val_end,test_end)
    test_targets=test_targets[test_targets-horizon>=lookback-1]
    xtr,ytr,train_origins=make_samples(scaled,train_targets,horizon,lookback)
    xval,yval,_=make_samples(scaled,val_targets,horizon,lookback)
    _,_,test_origins=make_samples(scaled,test_targets,horizon,lookback)
    if model_name=="CRC Sparse":
        features,fixed=crc_stateful_features(scaled,units=units,seed=seed,sparse=True,
            density=cfg["density"],spectral_radius=cfg["spectral_radius"],
            input_scale=cfg["input_scale"],leak_rate=cfg["leak_rate"])
        readout=Ridge(alpha=cfg["ridge_alpha"]).fit(features[train_origins],ytr)
        pred=readout.predict(features[test_origins])
        trainable=len(readout.coef_)+1
        details={"units":units,"lookback":lookback,"trainable_params":int(trainable),
                 "fixed_params":int(fixed),"total_params":int(trainable+fixed)}
    else:
        torch.manual_seed(seed); np.random.seed(seed); torch.set_num_threads(1)
        net=RecurrentRegressor(model_name,xtr.shape[-1],units,
            num_layers=cfg["layers"],dropout=cfg["dropout"])
        opt_cls=torch.optim.AdamW if cfg["optimizer"]=="AdamW" else torch.optim.Adam
        optimizer=opt_cls(net.parameters(),lr=cfg["lr"],weight_decay=cfg["weight_decay"])
        loss_fn=nn.MSELoss()
        xt=torch.tensor(xtr,dtype=torch.float32); yt=torch.tensor(ytr,dtype=torch.float32)
        xv=torch.tensor(xval,dtype=torch.float32); yv=torch.tensor(yval,dtype=torch.float32)
        batch=min(cfg["batch_size"],len(xt)); rng=np.random.default_rng(seed)
        best_state=None; best_loss=float("inf"); stale=0
        for _ in range(epochs):
            net.train(); order=rng.permutation(len(xt))
            for start in range(0,len(order),batch):
                idx=torch.as_tensor(order[start:start+batch],dtype=torch.long)
                optimizer.zero_grad(); loss=loss_fn(net(xt[idx]),yt[idx]); loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(),cfg["grad_clip"]); optimizer.step()
            net.eval()
            with torch.no_grad(): score=float(loss_fn(net(xv),yv).item())
            if score<best_loss-1e-7:
                best_loss=score; best_state={k:v.detach().clone() for k,v in net.state_dict().items()}; stale=0
            else:
                stale+=1
                if stale>=patience: break
        if best_state is not None: net.load_state_dict(best_state)
        net.eval()
        with torch.no_grad(): pred=net(torch.tensor(
            np.stack([scaled[o-lookback+1:o+1] for o in test_origins]),dtype=torch.float32)).numpy()
        total=int(sum(p.numel() for p in net.parameters() if p.requires_grad))
        details={"units":cfg["units"],"lookback":lookback,"trainable_params":total,
                 "fixed_params":0,"total_params":total}
    return test_targets,pred,details
