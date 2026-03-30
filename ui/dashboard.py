"""
Gradio dashboard — full rebuild.

Tabs:
  Overview    — KPI cards + fleet donut + order breakdown
  Operations  — run cycle, live signals, planner reasoning
  Map         — Folium road network + active shipments
  Orders      — table + create form
  Fleet       — vehicle table
  Shipments   — table + mark delivered
  Inventory   — warehouse stock
  Benchmark   — run all strategies, compare charts
  Event Log   — full agent trace
"""
import gradio as gr
import pandas as pd
import tempfile, os

from database.db import EVENT_LOG
from agents.orchestrator import Orchestrator
from tools.servers import (
    create_order, get_all_orders, get_all_vehicles,
    get_all_shipments, complete_shipment, get_all_inventory,
    get_road_network_summary,
)
from tools.map_builder import build_map
from tools.charts import kpi_history_chart, benchmark_chart, fleet_donut, orders_breakdown
from simulation import run_simulation
from benchmark import run_benchmark

# ── Global state ──────────────────────────────────────────────────────────────

orchestrator   = Orchestrator(strategy_name="balanced")
_cycle_results = []       # history for KPI line chart
_bench_results = []       # latest benchmark output

CITIES    = ["Port-au-Prince", "Cap-Haïtien", "Gonaïves", "Les Cayes", "Jacmel", "Hinche", "Jérémie"]
PRIOS     = ["low", "medium", "high", "urgent"]
STRATEGIES = ["balanced", "cost_minimization", "fast_delivery"]

# ── DataFrame helpers ─────────────────────────────────────────────────────────

def orders_df():
    rows = get_all_orders()
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows)[["id","origin","destination","weight_kg","priority","status","notes"]]

def vehicles_df():
    rows = get_all_vehicles()
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows)[["id","name","capacity_kg","location","status","fuel_level","assigned_order_id"]]

def shipments_df():
    rows = get_all_shipments()
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows)[["id","order_id","vehicle_id","route","distance_km","estimated_hours","cost_usd"]]

def events_df():
    if not EVENT_LOG: return pd.DataFrame()
    return pd.DataFrame(list(reversed(EVENT_LOG[-80:])))[["timestamp","agent","action","details"]]

def network_df():
    rows = get_road_network_summary()
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows)

# ── KPI text helper ───────────────────────────────────────────────────────────

def kpi_text(kpis: dict, recommendations: list, report: str = "") -> str:
    recs = "\n".join(f"  • {r}" for r in recommendations)
    k = kpis
    base = (
        f"Orders: {k['total_orders']} total | {k['pending']} pending | "
        f"{k['in_transit']} in transit | {k['delivered']} delivered\n"
        f"Fleet: {k['fleet_utilization_pct']}% utilised  |  "
        f"Avg cost/shipment: ${k['avg_cost_per_shipment']}  |  "
        f"Total distance: {k['total_distance_km']} km  |  "
        f"Fuel: {k['avg_fuel_level_pct']}%\n\n"
        f"Recommendations:\n{recs}"
    )
    if report:
        base += f"\n\nAI Analysis:\n{report}"
    return base

def current_kpi_text():
    r = orchestrator.optimizer.run()
    return kpi_text(r["kpis"], r["recommendations"], r.get("report",""))

def signals_text(signals: dict) -> str:
    if not signals: return "No signals — run a cycle first."
    fuel    = signals.get("fuel_prices", {})
    weather = signals.get("weather", {})
    roads   = signals.get("road_conditions", {})
    demand  = signals.get("demand", {})
    alerts  = signals.get("alerts", [])
    lines = [
        f"Fuel:  ${fuel.get('avg_usd_per_liter','?')}/L  ({fuel.get('trend','?')})",
        "",
        "Weather / Roads / Demand:",
    ]
    for city in CITIES:
        w = weather.get(city, "?")
        r = roads.get(city, "?")
        d = demand.get(city, 0)
        lines.append(f"  {city:<22} weather:{w:<14} road:{r:<10} demand:{d:.1f}")
    if alerts:
        lines += ["", "ALERTS:"] + [f"  ⚠  {a}" for a in alerts]
    return "\n".join(lines)

# ── Map helper ────────────────────────────────────────────────────────────────

def build_map_html(signals: dict | None = None) -> str:
    demand = (signals or {}).get("demand", {})
    path   = build_map(demand_signals=demand, output_path="/tmp/logistics_map.html")
    with open(path) as f:
        return f.read()

# ── Callbacks ─────────────────────────────────────────────────────────────────

def run_cycle(strategy):
    global _cycle_results
    orchestrator.set_strategy(strategy)
    result = orchestrator.run_cycle()
    result_with_cycle = dict(result)
    result_with_cycle["cycle"] = orchestrator.cycle
    _cycle_results.append(result_with_cycle)

    cycle_out = (
        f"Cycle {result['cycle']} complete — strategy: {result.get('strategy', strategy)}\n"
        f"Plan: {result['plan_summary']}\n"
        f"Shipments created: {len(result['shipments'])}\n"
    )
    if result.get("reasoning"):
        cycle_out += f"\nPlanner (LLM):\n{result['reasoning']}\n"
    cycle_out += "\n" + "\n".join(f"• {r}" for r in result["recommendations"])

    sig = result.get("signals", {})
    map_html = build_map_html(sig)

    return (
        cycle_out,
        signals_text(sig),
        kpi_text(result["kpis"], result["recommendations"], result.get("report","")),
        kpi_history_chart(_cycle_results),
        fleet_donut(get_all_vehicles()),
        orders_breakdown(get_all_orders()),
        map_html,
        orders_df(), vehicles_df(), shipments_df(), events_df(),
    )

def add_order(origin, destination, weight, priority, notes):
    if not origin or not destination or origin == destination:
        return "Invalid origin/destination.", orders_df()
    if not weight or weight <= 0:
        return "Weight must be > 0.", orders_df()
    r = create_order(origin, destination, float(weight), priority, notes or "")
    return f"Created {r['id']}", orders_df()

def mark_delivered(shipment_id):
    if not shipment_id:
        return "Enter a shipment ID.", shipments_df(), vehicles_df(), orders_df()
    r = complete_shipment(shipment_id.strip())
    if "error" in r:
        return r["error"], shipments_df(), vehicles_df(), orders_df()
    return f"Delivered: {shipment_id}", shipments_df(), vehicles_df(), orders_df()

def run_sim(n_cycles, new_orders, strategy, completion_rate):
    global _cycle_results
    summary = run_simulation(
        n_cycles=int(n_cycles),
        new_orders_per_cycle=int(new_orders),
        strategy=strategy,
        completion_rate=float(completion_rate),
        verbose=False,
    )
    _cycle_results.extend(summary.get("cycle_results", []))
    k = summary["final_kpis"]
    text = (
        f"Simulation done — {summary['cycles_run']} cycles | strategy: {strategy}\n"
        f"Dispatched: {summary['total_dispatched']}  |  Delivered: {summary['total_delivered']}\n"
        f"Delivery rate: {k['delivery_rate_pct']}%  |  Total cost: ${k['total_cost_usd']}\n"
        f"Events logged: {summary['events_logged']}"
    )
    return (
        text,
        kpi_history_chart(_cycle_results),
        orders_df(), vehicles_df(), shipments_df(), events_df(),
        kpi_text(k, [], ""),
    )

def run_bench(n_cycles):
    global _bench_results
    _bench_results = run_benchmark(n_cycles=int(n_cycles), new_orders_per_cycle=2)
    rows = []
    for r in _bench_results:
        rows.append({
            "Strategy":       r["strategy"],
            "Delivery %":     r["delivery_rate_pct"],
            "Fleet util %":   r["fleet_util_pct"],
            "Avg cost $":     r["avg_cost_usd"],
            "Total cost $":   r["total_cost_usd"],
            "Dispatched":     r["total_dispatched"],
            "Delivered":      r["total_delivered"],
            "Avg dist km":    r["avg_distance_km"],
        })
    return pd.DataFrame(rows), benchmark_chart(_bench_results)

def refresh_all():
    r = orchestrator.optimizer.run()
    return (
        orders_df(), vehicles_df(), shipments_df(), events_df(),
        kpi_text(r["kpis"], r["recommendations"]),
        fleet_donut(get_all_vehicles()),
        orders_breakdown(get_all_orders()),
    )

# ── UI Layout ─────────────────────────────────────────────────────────────────

def build_ui():
    css = """
    body, .gradio-container { background:#0d1117 !important; color:#c9d1d9; }
    .gr-button-primary   { background:#238636 !important; border:none !important; color:#fff !important; }
    .gr-button-secondary { background:#21262d !important; border:1px solid #30363d !important; color:#c9d1d9 !important; }
    .gr-button-stop      { background:#b91c1c !important; border:none !important; }
    textarea, input, select { background:#161b22 !important; color:#c9d1d9 !important; border-color:#30363d !important; }
    label span { color:#8b949e !important; font-size:0.8rem; letter-spacing:0.04em; }
    footer { display:none !important; }
    .tab-nav button { color:#8b949e !important; }
    .tab-nav button.selected { color:#c9d1d9 !important; border-bottom:2px solid #3b82f6 !important; }
    """

    with gr.Blocks(title="Supply Chain Optimizer", css=css, theme=gr.themes.Base()) as demo:

        gr.Markdown(
            "## Multi-Agent Supply Chain Optimizer\n"
            "*Haiti Humanitarian Logistics · Research · Planner · Dispatcher · Optimizer*"
        )

        with gr.Tabs():

            # ── Tab 1: Overview ────────────────────────────────────────────
            with gr.Tab("Overview"):
                kpi_box = gr.Textbox(label="KPIs & Recommendations", lines=10,
                                     interactive=False, value=current_kpi_text())
                with gr.Row():
                    fleet_chart  = gr.Plot(label="Fleet Status",      value=fleet_donut(get_all_vehicles()))
                    orders_chart = gr.Plot(label="Order Breakdown",    value=orders_breakdown(get_all_orders()))
                kpi_chart = gr.Plot(label="KPI History (updates after each cycle / simulation)",
                                    value=kpi_history_chart([]))

            # ── Tab 2: Operations ──────────────────────────────────────────
            with gr.Tab("Operations"):
                with gr.Row():
                    with gr.Column(scale=1):
                        gr.Markdown("### Agent Cycle")
                        strategy    = gr.Dropdown(choices=STRATEGIES, value="balanced", label="Strategy")
                        run_btn     = gr.Button("Run Cycle", variant="primary")
                        refresh_btn = gr.Button("Refresh All", variant="secondary")
                        cycle_out   = gr.Textbox(label="Cycle output", lines=10, interactive=False)

                    with gr.Column(scale=2):
                        signals_box = gr.Textbox(label="Research Agent — live signals",
                                                  lines=16, interactive=False,
                                                  value="Run a cycle to see signals.")

                gr.Markdown("### Simulation")
                with gr.Row():
                    sim_cycles  = gr.Slider(1, 20, value=5, step=1,  label="Cycles")
                    sim_orders  = gr.Slider(0, 6,  value=2, step=1,  label="New orders / cycle")
                    sim_rate    = gr.Slider(0.1, 1.0, value=0.65, step=0.05, label="Auto-delivery rate")
                    sim_strat   = gr.Dropdown(choices=STRATEGIES, value="balanced", label="Strategy")
                sim_btn = gr.Button("Run Simulation", variant="primary")
                sim_out = gr.Textbox(label="Simulation output", lines=6, interactive=False)

            # ── Tab 3: Map ─────────────────────────────────────────────────
            with gr.Tab("Map"):
                gr.Markdown(
                    "Road network — edges coloured by condition (green=good, amber=moderate, "
                    "red=poor, dashed=blocked). City colour shows demand level. "
                    "🚚 markers show active shipments. **Run a cycle** to refresh."
                )
                map_html = gr.HTML(value=build_map_html(), label="Haiti Road Network")
                map_refresh = gr.Button("Refresh map", variant="secondary")
                map_refresh.click(lambda: build_map_html(orchestrator.research.get_cached()), outputs=[map_html])

                gr.Markdown("### Road network data")
                gr.DataFrame(value=network_df(), interactive=False)

            # ── Tab 4: Orders ──────────────────────────────────────────────
            with gr.Tab("Orders"):
                orders_table = gr.DataFrame(value=orders_df(), interactive=False, wrap=True)
                gr.Markdown("### Create order")
                with gr.Row():
                    o_orig   = gr.Dropdown(choices=CITIES, label="Origin")
                    o_dest   = gr.Dropdown(choices=CITIES, label="Destination")
                    o_weight = gr.Number(label="Weight (kg)", value=500)
                    o_prio   = gr.Dropdown(choices=PRIOS, value="medium", label="Priority")
                o_notes  = gr.Textbox(label="Notes / cargo description")
                o_btn    = gr.Button("Create Order", variant="primary")
                o_status = gr.Textbox(label="Result", interactive=False)
                o_btn.click(add_order, inputs=[o_orig,o_dest,o_weight,o_prio,o_notes],
                            outputs=[o_status, orders_table])

            # ── Tab 5: Fleet ───────────────────────────────────────────────
            with gr.Tab("Fleet"):
                vehicles_table = gr.DataFrame(value=vehicles_df(), interactive=False, wrap=True)

            # ── Tab 6: Shipments ───────────────────────────────────────────
            with gr.Tab("Shipments"):
                shipments_table = gr.DataFrame(value=shipments_df(), interactive=False, wrap=True)
                gr.Markdown("### Mark as delivered")
                with gr.Row():
                    shp_id  = gr.Textbox(label="Shipment ID (e.g. SHP-ABC123)")
                    shp_btn = gr.Button("Complete Shipment", variant="primary")
                shp_out = gr.Textbox(label="Result", interactive=False)
                shp_btn.click(mark_delivered, inputs=[shp_id],
                              outputs=[shp_out, shipments_table, vehicles_table, orders_table])

            # ── Tab 7: Inventory ───────────────────────────────────────────
            with gr.Tab("Inventory"):
                inv = get_all_inventory()
                rows = [{"Warehouse": w, **stocks} for w, stocks in inv.items()]
                gr.DataFrame(value=pd.DataFrame(rows), interactive=False)

            # ── Tab 8: Benchmark ───────────────────────────────────────────
            with gr.Tab("Benchmark"):
                gr.Markdown(
                    "### Strategy Benchmarker\n"
                    "Runs each strategy from identical initial conditions and compares KPIs. "
                    "Resets all state between runs — takes ~10 seconds for 5 cycles."
                )
                with gr.Row():
                    bench_cycles = gr.Slider(2, 10, value=5, step=1, label="Cycles per strategy")
                    bench_btn    = gr.Button("Run Benchmark", variant="primary")
                bench_table = gr.DataFrame(label="Results table", interactive=False)
                bench_chart_out = gr.Plot(label="Visual comparison")
                bench_btn.click(run_bench, inputs=[bench_cycles],
                                outputs=[bench_table, bench_chart_out])

            # ── Tab 9: Event Log ───────────────────────────────────────────
            with gr.Tab("Event Log"):
                events_table = gr.DataFrame(value=events_df(), interactive=False, wrap=True)

        # ── Wire: Run Cycle ────────────────────────────────────────────────
        run_btn.click(
            run_cycle, inputs=[strategy],
            outputs=[
                cycle_out, signals_box, kpi_box, kpi_chart,
                fleet_chart, orders_chart,
                map_html,
                orders_table, vehicles_table, shipments_table, events_table,
            ],
        )

        # ── Wire: Simulation ───────────────────────────────────────────────
        sim_btn.click(
            run_sim, inputs=[sim_cycles, sim_orders, sim_strat, sim_rate],
            outputs=[sim_out, kpi_chart, orders_table, vehicles_table,
                     shipments_table, events_table, kpi_box],
        )

        # ── Wire: Refresh ──────────────────────────────────────────────────
        refresh_btn.click(
            refresh_all,
            outputs=[orders_table, vehicles_table, shipments_table,
                     events_table, kpi_box, fleet_chart, orders_chart],
        )

    return demo
