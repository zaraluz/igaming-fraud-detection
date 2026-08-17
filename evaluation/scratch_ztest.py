import duckdb
import pandas as pd
import numpy as np

DB_PATH = "processing/warehouse.duckdb"
con = duckdb.connect(DB_PATH, read_only=True)
pf = con.sql("SELECT * FROM player_features").df()
con.close()

# Baseline calculado da PRÓPRIA população observada (não um config constant)
has_rounds = pf["total_live_casino_rounds"] > 0
total_rounds = pf.loc[has_rounds, "total_live_casino_rounds"].sum()
total_wins_approx = (
    pf.loc[has_rounds, "live_casino_win_rate"] * pf.loc[has_rounds, "total_live_casino_rounds"]
).sum()
p0 = total_wins_approx / total_rounds
print(f"Population baseline win rate: {p0:.4f}")

MIN_ROUNDS_FLOOR = 5

n = pf["total_live_casino_rounds"]
p_hat = pf["live_casino_win_rate"]
eligible = n >= MIN_ROUNDS_FLOOR

standard_error = np.sqrt(p0 * (1 - p0) / n.replace(0, np.nan))
fraud = pf["fraud_type"] == "live_casino_advantage"

# Versão sem correção (já testada antes), pra comparar lado a lado
z_plain = (p_hat - p0) / standard_error
print("\n--- SEM correção de Yates (baseline já testado) ---")
for z_threshold in [2.0, 2.5, 3.0]:
    flagged = eligible & (z_plain >= z_threshold) & (p_hat > p0)
    caught = (flagged & fraud).sum()
    fp = (flagged & ~fraud & (pf["is_fraud"] == False)).sum()
    print(f"z_plain >= {z_threshold}: acertos={caught}/{fraud.sum()} | FP={fp}")

# Versão COM correção de Yates
z_corrected = (np.abs(p_hat - p0) - 1 / (2 * n)) / standard_error
print("\n--- COM correção de Yates ---")
for z_threshold in [2.0, 2.5, 3.0]:
    flagged = eligible & (z_corrected >= z_threshold) & (p_hat > p0)
    caught = (flagged & fraud).sum()
    fp = (flagged & ~fraud & (pf["is_fraud"] == False)).sum()
    print(f"z_corrected >= {z_threshold}: acertos={caught}/{fraud.sum()} | FP={fp}")