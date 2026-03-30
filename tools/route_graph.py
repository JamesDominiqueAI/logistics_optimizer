"""
Route Graph — Haiti road network modelled as a weighted NetworkX graph.

Nodes  = cities
Edges  = roads with attributes: distance_km, road_quality (0–1), risk_level (0–1)

Agents use this for:
  - Multi-hop shortest path (Dijkstra)
  - Risk-aware routing (avoid high-risk roads for urgent shipments)
  - Cost-weighted routing (prefer cheaper roads)
"""
import networkx as nx
from typing import Optional


# ── Build graph ───────────────────────────────────────────────────────────────

def build_haiti_graph() -> nx.Graph:
    """
    Undirected weighted graph of Haiti's main road corridors.
    edge weights are composite: distance + risk penalty + quality penalty
    """
    G = nx.Graph()

    cities = [
        "Port-au-Prince", "Cap-Haïtien", "Gonaïves",
        "Les Cayes", "Jacmel", "Hinche", "Jérémie",
    ]
    G.add_nodes_from(cities)

    # (city_a, city_b, distance_km, road_quality, risk_level)
    # road_quality: 1.0 = paved highway, 0.3 = rough dirt road
    # risk_level:   0.0 = safe, 1.0 = very unsafe
    edges = [
        ("Port-au-Prince", "Gonaïves",     170, 0.8, 0.2),
        ("Port-au-Prince", "Jacmel",         70, 0.9, 0.1),
        ("Port-au-Prince", "Les Cayes",     190, 0.7, 0.3),
        ("Port-au-Prince", "Jérémie",       320, 0.4, 0.5),
        ("Gonaïves",       "Cap-Haïtien",   140, 0.8, 0.2),
        ("Gonaïves",       "Hinche",        120, 0.5, 0.4),
        ("Gonaïves",       "Les Cayes",     290, 0.5, 0.4),
        ("Cap-Haïtien",    "Hinche",        160, 0.6, 0.3),
        ("Les Cayes",      "Jacmel",        160, 0.6, 0.3),
        ("Les Cayes",      "Jérémie",       130, 0.4, 0.5),
        ("Hinche",         "Cap-Haïtien",   160, 0.6, 0.3),
    ]

    for city_a, city_b, dist, quality, risk in edges:
        # Composite weight: penalise bad roads and risky routes
        weight = dist * (1 + (1 - quality) * 0.3 + risk * 0.5)
        G.add_edge(city_a, city_b,
                   distance_km=dist,
                   road_quality=quality,
                   risk_level=risk,
                   weight=round(weight, 1))

    return G


# ── Singleton ─────────────────────────────────────────────────────────────────

ROUTE_GRAPH: nx.Graph = build_haiti_graph()


# ── Query functions ───────────────────────────────────────────────────────────

def get_shortest_path(origin: str, destination: str,
                      mode: str = "distance") -> dict:
    """
    mode options:
      "distance" — pure km (ignores risk/quality)
      "weighted" — composite weight (default for most routing)
      "safe"     — minimise risk_level
    """
    G = ROUTE_GRAPH

    if origin not in G or destination not in G:
        return {"error": f"Unknown city: {origin} or {destination}"}
    if origin == destination:
        return {"path": [origin], "distance_km": 0, "hops": 0, "avg_risk": 0.0, "min_quality": 1.0}

    if mode == "distance":
        weight_attr = "distance_km"
    elif mode == "safe":
        # build a copy with risk as weight
        G2 = nx.Graph()
        for u, v, d in G.edges(data=True):
            G2.add_edge(u, v, weight=d["risk_level"] + 0.01)
        try:
            path = nx.shortest_path(G2, origin, destination, weight="weight")
        except nx.NetworkXNoPath:
            return {"error": f"No path from {origin} to {destination}"}
        return _path_stats(G, path)
    else:
        weight_attr = "weight"

    try:
        path = nx.shortest_path(G, origin, destination, weight=weight_attr)
    except nx.NetworkXNoPath:
        return {"error": f"No path from {origin} to {destination}"}

    return _path_stats(G, path)


def _path_stats(G: nx.Graph, path: list[str]) -> dict:
    """Compute aggregate stats along a path."""
    total_dist = 0.0
    total_risk = 0.0
    min_quality = 1.0

    for i in range(len(path) - 1):
        edge = G[path[i]][path[i + 1]]
        total_dist  += edge["distance_km"]
        total_risk  += edge["risk_level"]
        min_quality  = min(min_quality, edge["road_quality"])

    avg_risk = total_risk / max(len(path) - 1, 1)

    return {
        "path":         path,
        "distance_km":  round(total_dist, 1),
        "hops":         len(path) - 1,
        "avg_risk":     round(avg_risk, 2),
        "min_quality":  round(min_quality, 2),
    }


def get_all_routes_summary() -> list[dict]:
    """Return summary of all direct edges — useful for the dashboard map."""
    rows = []
    for u, v, d in ROUTE_GRAPH.edges(data=True):
        rows.append({
            "from": u, "to": v,
            "distance_km":  d["distance_km"],
            "road_quality": d["road_quality"],
            "risk_level":   d["risk_level"],
        })
    return rows
