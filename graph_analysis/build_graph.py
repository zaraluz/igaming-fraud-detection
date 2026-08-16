"""
build_graph.py

Phase 4: builds a heterogeneous graph connecting players through
shared entities (device, IP, event+stake fingerprint) they leave
behind in sessions and bets. Reads raw Parquet directly, same
convention already established in entropy.py and risk_rules.py --
this needs bet/session-level granularity, not the aggregated
player_features.
"""

import os

import networkx as nx
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")


def build_graph(sessions_df: pd.DataFrame, bets_df: pd.DataFrame) -> nx.Graph:
    """
    Builds a heterogeneous graph with 4 node types -- player, device,
    ip, fingerprint (shared event_id+stake on a cashout bet) -- and
    3 edge types, all player-to-entity. Node IDs are prefixed by type
    (e.g. "device:abc123") so the same raw value from two different
    columns can never collide into the same node by accident.

    Returns
    -------
    nx.Graph with player-device and player-ip edges populated
    (fingerprint edges added in Parte 3).
    """
    G = nx.Graph()

    device_pairs = sessions_df[["player_id", "device_id"]].drop_duplicates()
    for player_id, device_id in device_pairs.itertuples(index=False):
        G.add_edge(f"player:{player_id}", f"device:{device_id}")

    ip_pairs = sessions_df[["player_id", "ip_address"]].drop_duplicates()
    for player_id, ip_address in ip_pairs.itertuples(index=False):
        G.add_edge(f"player:{player_id}", f"ip:{ip_address}")

    cashout_bets = bets_df[bets_df["status"] == "cashout"].copy()
    cashout_bets["fingerprint"] = (
        cashout_bets["event_id"] + "_" + cashout_bets["stake"].astype(str)
    )
    fingerprint_pairs = cashout_bets[["player_id", "fingerprint"]].drop_duplicates()
    for player_id, fingerprint in fingerprint_pairs.itertuples(index=False):
        G.add_edge(f"player:{player_id}", f"fingerprint:{fingerprint}")

    return G


if __name__ == "__main__":
    sessions_df = pd.read_parquet(os.path.join(DATA_DIR, "sessions.parquet"))
    bets_df = pd.read_parquet(os.path.join(DATA_DIR, "sportsbook_bets.parquet"))

    G = build_graph(sessions_df, bets_df)

    node_types = pd.Series([node.split(":", 1)[0] for node in G.nodes]).value_counts()
    print("Nodes by type:\n", node_types, "\n")
    print("Total nodes:", G.number_of_nodes(), "| Total edges:", G.number_of_edges())