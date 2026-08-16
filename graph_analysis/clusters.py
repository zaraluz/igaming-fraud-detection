"""
clusters.py

Phase 4: finds connected components in the heterogeneous graph built
by build_graph.py, filters to genuine multi-player clusters, and
separates bridge entities (real connective tissue) from footprint
entities (personal noise) within each one. See Log de decisões,
2026-08-14, "Fase 4: tamanho bruto de cluster é métrica enganosa" for
why raw node/cluster size alone can't tell fraud from coincidence.
"""

import networkx as nx
import pandas as pd

MIN_PLAYERS_PER_CLUSTER = 2


def find_clusters(G: nx.Graph, min_players: int = MIN_PLAYERS_PER_CLUSTER) -> list[set]:
    """
    Finds connected components and filters to only those containing
    at least min_players player nodes. A component with just 1 player
    is structural noise -- a device/ip/fingerprint used by only one
    person -- not a cluster of colluding accounts.

    Returns
    -------
    list of sets, each set containing every node (player and entity)
    in one qualifying connected component.
    """
    clusters = []
    for component in nx.connected_components(G):
        player_count = sum(1 for node in component if node.startswith("player:"))
        if player_count >= min_players:
            clusters.append(component)
    return clusters


def compute_centrality(G: nx.Graph, cluster: set) -> dict:
    """
    For one qualifying cluster, separates bridge entities (degree >= 2
    within the cluster -- touched by 2+ players, real connective
    tissue) from footprint entities (degree == 1 -- exclusive to one
    player, personal noise).

    subgraph is needed for degree_centrality (normalized 0-1 relative
    to THIS cluster's size) -- raw degree would be identical whether
    computed on the subgraph or on G directly, since a connected
    component's nodes never have edges leaving the component by
    definition, but normalized centrality only makes sense scoped to
    the cluster, not to the full 54k-node graph.

    Returns
    -------
    dict: player_count, bridge_count, footprint_count, hub (the
    highest-degree bridge entity, or None if no bridge exists),
    hub_degree.
    """
    subgraph = G.subgraph(cluster)
    entity_nodes = [node for node in cluster if not node.startswith("player:")]
    bridges = [node for node in entity_nodes if subgraph.degree(node) >= 2]
    footprint = [node for node in entity_nodes if subgraph.degree(node) == 1]

    hub = max(bridges, key=lambda node: subgraph.degree(node)) if bridges else None

    return {
        "player_count": sum(1 for node in cluster if node.startswith("player:")),
        "bridge_count": len(bridges),
        "footprint_count": len(footprint),
        "hub": hub,
        "hub_degree": subgraph.degree(hub) if hub is not None else 0,
    }


if __name__ == "__main__":
    import os

    from build_graph import build_graph

    DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
    sessions_df = pd.read_parquet(os.path.join(DATA_DIR, "sessions.parquet"))
    bets_df = pd.read_parquet(os.path.join(DATA_DIR, "sportsbook_bets.parquet"))
    players_df = pd.read_parquet(os.path.join(DATA_DIR, "players.parquet"))

    G = build_graph(sessions_df, bets_df)
    clusters = find_clusters(G)
    fraud_lookup = players_df.set_index("player_id")["fraud_type"]

    for i, cluster in enumerate(sorted(clusters, key=len)):
        player_ids = [node.split(":", 1)[1] for node in cluster if node.startswith("player:")]
        fraud_types = fraud_lookup.reindex(player_ids).value_counts(dropna=False)
        stats = compute_centrality(G, cluster)

        print(
            f"Cluster {i}: {stats['player_count']} players | "
            f"{stats['bridge_count']} bridges, {stats['footprint_count']} footprint nodes | "
            f"hub: {stats['hub']} (degree {stats['hub_degree']})"
        )
        print(f"  fraud_type: {fraud_types.to_dict()}\n")