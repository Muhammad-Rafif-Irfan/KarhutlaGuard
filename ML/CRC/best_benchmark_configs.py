"""Frozen validation-best configurations from tuning workflow 51547455574."""
BEST_CONFIGS = {
"CRC Sparse": {
1: {"units":192,"density":0.03,"spectral_radius":0.7,"input_scale":0.25,"leak_rate":0.3,"ridge_alpha":1.0},
3: {"units":192,"density":0.03,"spectral_radius":0.7,"input_scale":0.25,"leak_rate":0.3,"ridge_alpha":1.0},
7: {"units":256,"density":0.03,"spectral_radius":0.5,"input_scale":0.1,"leak_rate":0.3,"ridge_alpha":0.01}},
"RNN": {
1: {"units":64,"lookback":7,"lr":0.003,"weight_decay":1e-5,"dropout":0.1,"layers":1,"optimizer":"AdamW","batch_size":16,"grad_clip":1.0},
3: {"units":64,"lookback":28,"lr":0.001,"weight_decay":1e-4,"dropout":0.1,"layers":1,"optimizer":"Adam","batch_size":32,"grad_clip":1.0},
7: {"units":64,"lookback":28,"lr":0.001,"weight_decay":1e-4,"dropout":0.1,"layers":1,"optimizer":"Adam","batch_size":32,"grad_clip":1.0}},
"LSTM": {
1: {"units":64,"lookback":28,"lr":0.003,"weight_decay":1e-4,"dropout":0.1,"layers":2,"optimizer":"Adam","batch_size":16,"grad_clip":1.0},
3: {"units":64,"lookback":28,"lr":0.003,"weight_decay":1e-4,"dropout":0.1,"layers":2,"optimizer":"Adam","batch_size":16,"grad_clip":1.0},
7: {"units":64,"lookback":7,"lr":0.003,"weight_decay":1e-5,"dropout":0.1,"layers":1,"optimizer":"AdamW","batch_size":16,"grad_clip":1.0}}
}
