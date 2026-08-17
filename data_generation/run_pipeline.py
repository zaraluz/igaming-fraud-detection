"""
run_pipeline.py

Phase 1 (orchestration): run the full synthetic data generation
pipeline end-to-end, in the same order as inject_fraud.py's __main__
block, and persist each of the 6 resulting tables to Parquet under
../data/.

Every other script in this package only builds its own slice of the
pipeline in memory (see each file's own __main__ block) -- this is the
one place that runs everything and writes it to disk, because Phase 2
(processing/, dbt+DuckDB) needs real files to read from: the adapter
reads Parquet directly via external_location, with no separate load
step (see Notion Log de decisões, "Fase 2: dbt+DuckDB escolhido").
"""

import os

from generate_events import generate_events
from generate_players import generate_players
from generate_sessions import generate_sessions
from generate_sportsbook_bets import generate_sportsbook_bets
from generate_casino_rounds import generate_casino_rounds
from generate_transactions import generate_transactions
from inject_fraud import inject_fraud

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")


def run_pipeline() -> dict:
    """
    Run the full pipeline and write each table to ../data/<name>.parquet.

    Returns
    -------
    dict mapping table name -> pd.DataFrame, the same data written to
    disk -- handed back in case a caller wants it in memory too.
    """
    events_df = generate_events()
    players_df = generate_players()
    sessions_df = generate_sessions(players_df)
    bets_df = generate_sportsbook_bets(sessions_df, events_df)
    rounds_df = generate_casino_rounds(sessions_df)
    transactions_df = generate_transactions(players_df, bets_df, rounds_df)

    players_df, sessions_df, bets_df, transactions_df, rounds_df = inject_fraud(
        players_df, sessions_df, bets_df, transactions_df, events_df, rounds_df
    )

    tables = {
        "players": players_df,
        "sessions": sessions_df,
        "events": events_df,
        "sportsbook_bets": bets_df,
        "casino_rounds": rounds_df,
        "transactions": transactions_df,
    }

    os.makedirs(DATA_DIR, exist_ok=True)
    for name, df in tables.items():
        df.to_parquet(os.path.join(DATA_DIR, f"{name}.parquet"), engine="pyarrow", index=False)

    return tables


if __name__ == "__main__":
    tables = run_pipeline()
    print(f"Pipeline complete -- tables written to {os.path.abspath(DATA_DIR)}\n")
    for name, df in tables.items():
        print(f"  {name}.parquet: {len(df):,} rows")
