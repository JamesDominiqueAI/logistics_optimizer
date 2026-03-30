"""
Map builder — generates a Folium HTML map of the Haiti road network.

Shows:
  - City nodes (coloured by current demand signal)
  - Road edges (coloured by condition: good/moderate/poor/blocked)
  - Active shipments as animated markers
  - Warehouse inventory tooltips
"""
import folium
from folium import plugins
from tools.route_graph import ROUTE_GRAPH
from tools.servers import ROAD_CONDITION_OVERRIDES, get_all_shipments, WAREHOUSES

# Real-world coordinates for each city
CITY_COORDS: dict[str, tuple[float, float]] = {
    "Port-au-Prince": (18.5432, -72.3395),
    "Cap-Haïtien":    (19.7583, -72.2043),
    "Gonaïves":       (19.4530, -72.6867),
    "Les Cayes":      (18.1948, -73.7527),
    "Jacmel":         (18.2342, -72.5365),
    "Hinche":         (19.1491, -72.0110),
    "Jérémie":        (18.6457, -74.1183),
}

CONDITION_COLOURS = {
    "good":     "#22c55e",   # green
    "moderate": "#f59e0b",   # amber
    "poor":     "#ef4444",   # red
    "blocked":  "#111827",   # near-black
}

DEMAND_COLOURS = [
    (0.0,  "#3b82f6"),   # low demand → blue
    (1.0,  "#8b5cf6"),   # normal → purple
    (1.5,  "#f97316"),   # high → orange
    (2.0,  "#ef4444"),   # very high → red
]


def _demand_colour(demand: float) -> str:
    for threshold, colour in reversed(DEMAND_COLOURS):
        if demand >= threshold:
            return colour
    return DEMAND_COLOURS[0][1]


def build_map(demand_signals: dict[str, float] | None = None,
              output_path: str = "/tmp/logistics_map.html") -> str:
    """Build and save the Folium map. Returns the output path."""

    m = folium.Map(
        location=[18.9712, -72.5],
        zoom_start=8,
        tiles="CartoDB dark_matter",
    )

    # ── Road edges ────────────────────────────────────────────────────────────
    for u, v, data in ROUTE_GRAPH.edges(data=True):
        if u not in CITY_COORDS or v not in CITY_COORDS:
            continue
        condition = ROAD_CONDITION_OVERRIDES.get(u, "good")
        colour    = CONDITION_COLOURS.get(condition, "#22c55e")
        weight    = 4 if condition in ("poor", "blocked") else 2.5

        tooltip = (
            f"<b>{u} → {v}</b><br>"
            f"Distance: {data['distance_km']} km<br>"
            f"Quality: {data['road_quality']}<br>"
            f"Risk: {data['risk_level']}<br>"
            f"Condition: <b>{condition}</b>"
        )

        folium.PolyLine(
            locations=[CITY_COORDS[u], CITY_COORDS[v]],
            color=colour,
            weight=weight,
            opacity=0.85,
            tooltip=folium.Tooltip(tooltip),
            dash_array="8" if condition == "blocked" else None,
        ).add_to(m)

    # ── City nodes ────────────────────────────────────────────────────────────
    for city, (lat, lon) in CITY_COORDS.items():
        demand = (demand_signals or {}).get(city, 1.0)
        colour = _demand_colour(demand)
        inv    = WAREHOUSES.get(city, {})
        inv_text = "<br>".join(f"{k}: {v}" for k, v in inv.items())

        popup_html = f"""
        <div style='font-family:monospace;min-width:160px'>
          <b style='font-size:14px'>{city}</b><br><br>
          <b>Demand index:</b> {demand:.2f}<br>
          <b>Road condition:</b> {ROAD_CONDITION_OVERRIDES.get(city,'good')}<br><hr>
          <b>Warehouse inventory:</b><br>{inv_text}
        </div>
        """

        folium.CircleMarker(
            location=[lat, lon],
            radius=10,
            color=colour,
            fill=True,
            fill_color=colour,
            fill_opacity=0.9,
            popup=folium.Popup(popup_html, max_width=220),
            tooltip=f"{city} | demand:{demand:.1f}",
        ).add_to(m)

        folium.Marker(
            location=[lat + 0.06, lon],
            icon=folium.DivIcon(
                html=f'<div style="color:white;font-size:11px;font-weight:600;'
                     f'text-shadow:1px 1px 2px black;white-space:nowrap">{city}</div>',
                icon_size=(120, 20),
            ),
        ).add_to(m)

    # ── Active shipments ──────────────────────────────────────────────────────
    for s in get_all_shipments():
        if s.get("delivered_at"):
            continue
        route = s.get("route", "")
        if " → " not in route:
            continue
        cities = route.split(" → ")
        origin, dest = cities[0], cities[-1]
        if origin in CITY_COORDS and dest in CITY_COORDS:
            oc, dc = CITY_COORDS[origin], CITY_COORDS[dest]
            mid = ((oc[0] + dc[0]) / 2, (oc[1] + dc[1]) / 2)
            sid = s["id"]
            folium.Marker(
                location=mid,
                icon=folium.DivIcon(
                    html="<div style='font-size:16px' title='" + sid + "'>🚚</div>",
                    icon_size=(24, 24),
                ),
                tooltip=f"{sid}: {origin}→{dest} | {s['distance_km']}km | ${s['cost_usd']}",
            ).add_to(m)

    # ── Legend ────────────────────────────────────────────────────────────────
    legend_html = """
    <div style='position:fixed;bottom:30px;left:30px;background:#1e293b;
                color:#e2e8f0;padding:12px 16px;border-radius:8px;
                font-family:monospace;font-size:12px;z-index:1000;
                border:1px solid #334155'>
      <b>Road conditions</b><br>
      <span style='color:#22c55e'>━━</span> Good<br>
      <span style='color:#f59e0b'>━━</span> Moderate<br>
      <span style='color:#ef4444'>━━</span> Poor<br>
      <span style='color:#6b7280'>╌╌</span> Blocked<br><br>
      <b>City demand</b><br>
      <span style='color:#3b82f6'>●</span> Low &nbsp;
      <span style='color:#8b5cf6'>●</span> Normal &nbsp;
      <span style='color:#f97316'>●</span> High<br>
      🚚 Active shipment
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))

    m.save(output_path)
    return output_path
