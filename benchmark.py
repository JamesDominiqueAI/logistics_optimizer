"""
Strategy Benchmarker — run each strategy for N cycles from the same initial
state and compare KPIs side-by-side.

Usage:
  python benchmark.py [n_cycles]
"""
import copy
import sys
from database import db
from database.db import seed, ORDERS, VEHICLES, SHIPMENTS, EVENT_LOG
from simulation import run_simulation


STRATEGIES_TO_TEST = ["balanced", "cost_minimization", "fast_delivery"]


def _reset_state() -> None:
    """Wipe all runtime state and re-seed."""
    ORDERS.clear()
    VEHICLES.clear()
    SHIPMENTS.clear()
    EVENT_LOG.clear()
    seed()


def run_benchmark(n_cycles: int = 5, new_orders_per_cycle: int = 2) -> list[dict]:
    """
    Run each strategy from identical initial conditions.
    Returns a list of result dicts, one per strategy.
    """
    results = []

    for strategy in STRATEGIES_TO_TEST:
        _reset_state()
        print(f"\n>>> Benchmarking: {strategy.upper()}")
        summary = run_simulation(
            n_cycles=n_cycles,
            new_orders_per_cycle=new_orders_per_cycle,
            strategy=strategy,
            completion_rate=0.65,
            verbose=False,
        )
        k = summary["final_kpis"]
        results.append({
            "strategy":           strategy,
            "total_dispatched":   summary["total_dispatched"],
            "total_delivered":    summary["total_delivered"],
            "delivery_rate_pct":  k["delivery_rate_pct"],
            "total_cost_usd":     k["total_cost_usd"],
            "avg_cost_usd":       k["avg_cost_per_shipment"],
            "avg_distance_km":    k["avg_distance_km"],
            "fleet_util_pct":     k["fleet_utilization_pct"],
            "avg_fuel_pct":       k["avg_fuel_level_pct"],
        })
        print(f"    Delivered: {k['delivery_rate_pct']}% | "
              f"Avg cost: ${k['avg_cost_per_shipment']} | "
              f"Fleet util: {k['fleet_utilization_pct']}%")

    _print_table(results, n_cycles)
    return results


def _print_table(results: list[dict], n_cycles: int) -> None:
    col_w = 20
    metrics = [
        ("Delivery rate %",    "delivery_rate_pct"),
        ("Total cost USD",     "total_cost_usd"),
        ("Avg cost/shipment",  "avg_cost_usd"),
        ("Avg distance km",    "avg_distance_km"),
        ("Fleet utilization %","fleet_util_pct"),
        ("Dispatched",         "total_dispatched"),
        ("Delivered",          "total_delivered"),
    ]
    header = f"\n{'BENCHMARK RESULTS':^{col_w * (len(results)+1)}}"
    print(header)
    print(f"  {n_cycles} cycles per strategy\n")
    label_w = 22
    row = f"{'Metric':<{label_w}}" + "".join(f"{r['strategy']:>{col_w}}" for r in results)
    print(row)
    print("-" * (label_w + col_w * len(results)))
    for label, key in metrics:
        vals = [r[key] for r in results]
        best = max(vals) if key in ("delivery_rate_pct", "fleet_util_pct", "total_delivered", "total_dispatched") else min(vals)
        row = f"  {label:<{label_w-2}}"
        for r in results:
            v   = r[key]
            tag = " ◄" if v == best else "  "
            row += f"{str(v):>{col_w-2}}{tag}"
        print(row)
    print()
    _declare_winner(results)


def _declare_winner(results: list[dict]) -> None:
    scores = {r["strategy"]: 0 for r in results}
    for key in ("delivery_rate_pct", "fleet_util_pct"):
        best = max(r[key] for r in results)
        for r in results:
            if r[key] == best: scores[r["strategy"]] += 1
    for key in ("total_cost_usd", "avg_cost_usd"):
        best = min(r[key] for r in results)
        for r in results:
            if r[key] == best: scores[r["strategy"]] += 1
    winner = max(scores, key=scores.get)
    print(f"  Overall winner: {winner.upper()} (score: {scores[winner]}/4)")
    print(f"  Full scores: { {k: f'{v}/4' for k, v in scores.items()} }")


if __name__ == "__main__":
    sys.path.insert(0, ".")
    seed()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    run_benchmark(n_cycles=n)
