"""
visualize.py

Phase 4: renders one interactive HTML network per qualifying cluster
using pyvis, drawing player nodes (colored by fraud_type) and bridge
entities (device/ip/fingerprint with degree >= 2 -- the real
connective tissue) in full detail. Footprint entities (degree == 1,
exclusive to one player -- see Log de decisões, "Fase 4: tamanho
bruto de cluster é métrica enganosa") are NOT drawn as individual
nodes -- they're collapsed into a count shown in the player node's
hover tooltip, so the visual tells the same honest story the
bridge/footprint split already proved: only bridges carry signal.
"""

import os

import networkx as nx
import pandas as pd
from pyvis.network import Network

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "cluster_viz")

FRAUD_COLORS = {
    "linked_accounts": "#e74c3c",
    "hedge_betting": "#e67e22",
    "identity_fraud": "#9b59b6",
    "professionalized_botting": "#8b4513",
}
ORGANIC_COLOR = "#95a5a6"


def _add_cluster_to_network(net: Network, G: nx.Graph, cluster: set, fraud_lookup: pd.Series) -> None:
    """
    Adds one cluster's player/bridge nodes and their edges to an
    EXISTING pyvis Network -- doesn't create or return one. Shared by
    build_cluster_network() (one file per cluster) and
    build_combined_network() (all clusters in one graph), so the
    node/edge logic only lives in one place.
    """
    subgraph = G.subgraph(cluster)

    for node in cluster:
        if not node.startswith("player:"):
            continue
        player_id = node.split(":", 1)[1]
        fraud_type = fraud_lookup.get(player_id)
        color = FRAUD_COLORS.get(fraud_type, ORGANIC_COLOR)
        neighbors = list(subgraph.neighbors(node))
        footprint_count = sum(1 for n in neighbors if subgraph.degree(n) == 1)
        bridge_count = sum(1 for n in neighbors if subgraph.degree(n) >= 2)
        title = (
            f"player_id: {player_id}<br>"
            f"fraud_type: {fraud_type if pd.notna(fraud_type) else 'organic'}<br>"
            f"bridges to this player: {bridge_count}<br>"
            f"exclusive footprint nodes (hidden): {footprint_count}"
        )
        net.add_node(node, label=player_id[:8], title=title, color=color, shape="dot", size=20)

    for node in cluster:
        if node.startswith("player:") or subgraph.degree(node) < 2:
            continue
        node_type, node_value = node.split(":", 1)
        net.add_node(
            node, label=node_type, title=f"{node_type}: {node_value}",
            color="#2c3e50", shape="square", size=15,
        )

    for source, target in subgraph.edges():
        if source.startswith("player:") and (target.startswith("player:") or subgraph.degree(target) >= 2):
            net.add_edge(source, target)
        elif target.startswith("player:") and (source.startswith("player:") or subgraph.degree(source) >= 2):
            net.add_edge(source, target)


def build_cluster_network(
    G: nx.Graph, cluster: set, stats: dict, fraud_lookup: pd.Series
) -> Network:
    net = Network(height="700px", width="100%", notebook=False, cdn_resources="remote")
    _add_cluster_to_network(net, G, cluster, fraud_lookup)
    return net


def build_combined_network(G: nx.Graph, clusters: list[set], fraud_lookup: pd.Series) -> Network:
    """
    Builds ONE pyvis Network containing every qualifying cluster at
    once. Safe to combine without cross-contamination: clusters are,
    by construction (connected_components), never linked to each
    other -- if two were connected, they'd already be the same
    component, not two separate ones. pyvis's physics engine
    naturally spreads disconnected groups apart on screen; no manual
    positioning needed.

    Returns
    -------
    pyvis.network.Network with all clusters populated.
    """
    net = Network(height="900px", width="100%", notebook=False, cdn_resources="remote")
    net.barnes_hut(spring_length=150)  # keeps disconnected clusters visually apart
    for cluster in clusters:
        _add_cluster_to_network(net, G, cluster, fraud_lookup)
    return net

if __name__ == "__main__":
    import pandas as pd

    from build_graph import build_graph
    from clusters import compute_centrality, find_clusters

    DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
    sessions_df = pd.read_parquet(os.path.join(DATA_DIR, "sessions.parquet"))
    bets_df = pd.read_parquet(os.path.join(DATA_DIR, "sportsbook_bets.parquet"))
    players_df = pd.read_parquet(os.path.join(DATA_DIR, "players.parquet"))

    G = build_graph(sessions_df, bets_df)
    clusters = find_clusters(G)
    fraud_lookup = players_df.set_index("player_id")["fraud_type"]

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    for i, cluster in enumerate(sorted(clusters, key=len)):
        stats = compute_centrality(G, cluster)
        net = build_cluster_network(G, cluster, stats, fraud_lookup)
        output_path = os.path.join(OUTPUT_DIR, f"cluster_{i:02d}.html")
        net.save_graph(output_path)

    combined_net = build_combined_network(G, clusters, fraud_lookup)
    combined_path = os.path.join(OUTPUT_DIR, "all_clusters.html")
    combined_net.save_graph(combined_path)

    print(f"{len(clusters)} individual cluster visualizations + 1 combined view written to {OUTPUT_DIR}")