import duckdb
import pandas as pd
import numpy as np

DB_PATH = "processing/warehouse.duckdb"
con = duckdb.connect(DB_PATH, read_only=True)
pf = con.sql("SELECT * FROM player_features").df()
con.close()

MIN_ROUNDS_FLOOR = 5
n = pf["total_live_casino_rounds"]
eligible = n >= MIN_ROUNDS_FLOOR

has_rounds = pf["total_live_casino_rounds"] > 0
total_rounds = pf.loc[has_rounds, "total_live_casino_rounds"].sum()
total_wins_approx = (pf.loc[has_rounds, "live_casino_win_rate"] * pf.loc[has_rounds, "total_live_casino_rounds"]).sum()
p0 = total_wins_approx / total_rounds

p_hat = pf["live_casino_win_rate"]
standard_error = np.sqrt(p0 * (1 - p0) / n.replace(0, np.nan))
z_score = ((p_hat - p0).abs() - 1 / (2 * n)) / standard_error

fraud = pf["fraud_type"] == "live_casino_advantage"
legit = pf["is_fraud"] == False

print(f"Population baseline win rate: {p0:.4f}\n")

for z_thr in [2.0, 2.5, 3.0]:
    win_flag = eligible & (p_hat > p0) & (z_score >= z_thr)
    for pct in [0.70, 0.75, 0.80, 0.85, 0.90]:
        stake_thr = pf.loc[eligible, "live_casino_stake_win_loss_ratio"].quantile(pct)
        stake_flag = eligible & (pf["live_casino_stake_win_loss_ratio"] >= stake_thr)
        combined = win_flag & stake_flag
        caught = (combined & fraud).sum()
        fp = (combined & legit).sum()
        print(f"z>={z_thr}, stake_pct={pct}: acertos={caught}/{fraud.sum()} | FP={fp}")