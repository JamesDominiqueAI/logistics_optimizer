"""
Chart builder — generates matplotlib figures for the dashboard.
All functions return a matplotlib Figure (not a file path).
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np


DARK_BG   = "#0d1117"
PANEL_BG  = "#161b22"
TEXT      = "#c9d1d9"
GRID      = "#21262d"
ACCENT    = "#3b82f6"
GREEN     = "#22c55e"
AMBER     = "#f59e0b"
RED       = "#ef4444"
PURPLE    = "#8b5cf6"

STRATEGY_COLOURS = {
    "balanced":           ACCENT,
    "cost_minimization":  GREEN,
    "fast_delivery":      AMBER,
}


def _apply_dark(fig, axes):
    fig.patch.set_facecolor(DARK_BG)
    for ax in (axes if hasattr(axes, "__iter__") else [axes]):
        ax.set_facecolor(PANEL_BG)
        ax.tick_params(colors=TEXT, labelsize=9)
        ax.xaxis.label.set_color(TEXT)
        ax.yaxis.label.set_color(TEXT)
        ax.title.set_color(TEXT)
        for spine in ax.spines.values():
            spine.set_edgecolor(GRID)
        ax.grid(color=GRID, linewidth=0.5, alpha=0.7)


# ── KPI history line chart ────────────────────────────────────────────────────

def kpi_history_chart(cycle_results: list[dict]) -> plt.Figure:
    """Line chart of key KPIs across cycles."""
    if not cycle_results:
        fig, ax = plt.subplots(figsize=(9, 4))
        ax.text(0.5, 0.5, "No data yet — run a simulation", ha="center",
                va="center", color=TEXT, fontsize=12)
        _apply_dark(fig, ax)
        return fig

    cycles    = [r["cycle"] for r in cycle_results]
    util      = [r["kpis"]["fleet_utilization_pct"] for r in cycle_results]
    delivered = [r["kpis"]["delivery_rate_pct"]     for r in cycle_results]
    cost      = [r["kpis"]["avg_cost_per_shipment"] for r in cycle_results]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
    fig.suptitle("KPI History", color=TEXT, fontsize=12, fontweight="bold")

    ax1.plot(cycles, util, marker="o", color=ACCENT, linewidth=2, label="Fleet util %")
    ax1.plot(cycles, delivered, marker="s", color=GREEN, linewidth=2, label="Delivery rate %")
    ax1.set_title("Utilisation & Delivery Rate", fontsize=10)
    ax1.set_xlabel("Cycle")
    ax1.legend(facecolor=PANEL_BG, edgecolor=GRID, labelcolor=TEXT, fontsize=9)
    ax1.set_ylim(0, 110)

    ax2.bar(cycles, cost, color=PURPLE, alpha=0.8, width=0.6)
    ax2.set_title("Avg Cost per Shipment (USD)", fontsize=10)
    ax2.set_xlabel("Cycle")

    _apply_dark(fig, [ax1, ax2])
    fig.tight_layout()
    return fig


# ── Benchmark comparison bar chart ───────────────────────────────────────────

def benchmark_chart(results: list[dict]) -> plt.Figure:
    """Side-by-side bar chart comparing strategies."""
    if not results:
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.text(0.5, 0.5, "Run benchmark to see comparison", ha="center",
                va="center", color=TEXT, fontsize=12)
        _apply_dark(fig, ax)
        return fig

    metrics = [
        ("Delivery rate %",   "delivery_rate_pct",  False),
        ("Fleet util %",      "fleet_util_pct",      False),
        ("Avg cost USD",      "avg_cost_usd",        True),   # lower is better
        ("Total dispatched",  "total_dispatched",    False),
    ]

    n_metrics    = len(metrics)
    n_strategies = len(results)
    x            = np.arange(n_metrics)
    bar_w        = 0.25

    fig, ax = plt.subplots(figsize=(11, 5))
    fig.suptitle("Strategy Benchmark Comparison", color=TEXT, fontsize=13, fontweight="bold")

    for i, res in enumerate(results):
        strat   = res["strategy"]
        colour  = STRATEGY_COLOURS.get(strat, ACCENT)
        vals    = [res[m[1]] for m in metrics]
        # Normalise avg_cost to 0–100 scale for display
        norm_vals = []
        for j, (_, key, lower_better) in enumerate(metrics):
            all_vals = [r[key] for r in results]
            mn, mx   = min(all_vals), max(all_vals)
            rng      = mx - mn or 1
            if lower_better:
                norm_vals.append(100 * (1 - (res[key] - mn) / rng))
            else:
                norm_vals.append(100 * (res[key] - mn) / rng if rng else 50)
        bars = ax.bar(x + i * bar_w, norm_vals, bar_w, label=strat,
                      color=colour, alpha=0.85)

    ax.set_xticks(x + bar_w)
    ax.set_xticklabels([m[0] for m in metrics], color=TEXT, fontsize=9)
    ax.set_ylabel("Relative score (100 = best)", color=TEXT)
    ax.set_ylim(0, 115)
    ax.legend(facecolor=PANEL_BG, edgecolor=GRID, labelcolor=TEXT, fontsize=9)
    _apply_dark(fig, ax)
    fig.tight_layout()
    return fig


# ── Fleet status donut ────────────────────────────────────────────────────────

def fleet_donut(vehicles: list[dict]) -> plt.Figure:
    statuses = {"available": 0, "busy": 0, "maintenance": 0}
    for v in vehicles:
        s = v.get("status", "available")
        statuses[s] = statuses.get(s, 0) + 1

    labels  = [k for k, v in statuses.items() if v > 0]
    sizes   = [v for v in statuses.values() if v > 0]
    colours = {"available": GREEN, "busy": AMBER, "maintenance": RED}
    clrs    = [colours.get(l, ACCENT) for l in labels]

    fig, ax = plt.subplots(figsize=(5, 4))
    wedges, texts, autotexts = ax.pie(
        sizes, labels=labels, colors=clrs,
        autopct="%1.0f%%", startangle=90,
        wedgeprops={"edgecolor": DARK_BG, "linewidth": 2},
        textprops={"color": TEXT, "fontsize": 10},
    )
    for at in autotexts:
        at.set_color(DARK_BG)
        at.set_fontweight("bold")
    ax.set_title("Fleet Status", color=TEXT, fontsize=11, fontweight="bold")
    _apply_dark(fig, ax)
    fig.tight_layout()
    return fig


# ── Order priority breakdown ──────────────────────────────────────────────────

def orders_breakdown(orders: list[dict]) -> plt.Figure:
    from collections import Counter
    status_counts   = Counter(o["status"]   for o in orders)
    priority_counts = Counter(o["priority"] for o in orders)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 3.5))
    fig.suptitle("Order Breakdown", color=TEXT, fontsize=11, fontweight="bold")

    # Status
    s_labels = list(status_counts.keys())
    s_vals   = list(status_counts.values())
    s_clrs   = {"pending": AMBER, "assigned": ACCENT, "in_transit": PURPLE,
                 "delivered": GREEN, "cancelled": RED}
    ax1.barh(s_labels, s_vals, color=[s_clrs.get(l, ACCENT) for l in s_labels], alpha=0.85)
    ax1.set_title("By Status", fontsize=9)

    # Priority
    p_order  = ["urgent", "high", "medium", "low"]
    p_labels = [p for p in p_order if p in priority_counts]
    p_vals   = [priority_counts[p] for p in p_labels]
    p_clrs   = {"urgent": RED, "high": AMBER, "medium": ACCENT, "low": GREEN}
    ax2.barh(p_labels, p_vals, color=[p_clrs.get(l, ACCENT) for l in p_labels], alpha=0.85)
    ax2.set_title("By Priority", fontsize=9)

    _apply_dark(fig, [ax1, ax2])
    fig.tight_layout()
    return fig
