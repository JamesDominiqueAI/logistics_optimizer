"""
Simulation engine.

Runs N cycles automatically:
  - injects random orders before each cycle
  - auto-completes a fraction of in-transit shipments to keep vehicles free
  - returns a summary report

Usage:
  python simulation.py [strategy] [n_cycles]
  python simulation.py fast_delivery 8
"""
import random
import time
from datetime import datetime

from database.db import log_event, SHIPMENTS, ORDERS, EVENT_LOG
from agents.orchestrator import Orchestrator
from tools.servers import create_order, complete_shipment


CITIES = ["Port-au-Prince", "Cap-Haïtien", "Gonaïves", "Les Cayes", "Jacmel", "Hinche", "Jérémie"]
PRIORITIES = ["low", "medium", "high", "urgent"]
PRIORITY_W  = [0.20, 0.45, 0.25, 0.10]

CARGO_TYPES = [
    ("Medical supplies",         100,  800,  "high"),
    ("Food packages",            500, 2000,  "medium"),
    ("Construction materials",  1000, 5000,  "low"),
    ("Emergency kits",           200,  600,  "urgent"),
    ("Farming tools",            300, 1200,  "medium"),
    ("School supplies",          100,  400,  "medium"),
    ("Water purification units", 150,  500,  "high"),
    ("Generator parts",          200,  900,  "low"),
    ("Tarpaulins",                80,  300,  "high"),
]


def _inject_random_order() -> dict:
    origin, dest = random.sample(CITIES, 2)
    cargo, wmin, wmax, default_prio = random.choice(CARGO_TYPES)
    prio   = random.choices(PRIORITIES, PRIORITY_W)[0]
    weight = round(random.uniform(wmin, wmax))
    return create_order(origin, dest, weight, prio, cargo)


def _auto_complete(fraction: float = 0.65) -> int:
    """Deliver a random fraction of in-transit shipments."""
    in_transit = [
        s for s in SHIPMENTS.values()
        if s.delivered_at is None
        and ORDERS.get(s.order_id) is not None
        and ORDERS[s.order_id].status.value == "in_transit"
    ]
    to_complete = random.sample(in_transit, k=int(len(in_transit) * fraction))
    for s in to_complete:
        complete_shipment(s.id)
    return len(to_complete)


def run_simulation(
    n_cycles:             int   = 5,
    new_orders_per_cycle: int   = 2,
    strategy:             str   = "balanced",
    completion_rate:      float = 0.65,
    delay_seconds:        float = 0.0,
    verbose:              bool  = True,
) -> dict:
    orc = Orchestrator(strategy_name=strategy)
    cycle_results = []

    if verbose:
        print(f"\n{'='*60}")
        print(f"  SIMULATION  |  {n_cycles} cycles  |  strategy: {strategy}")
        print(f"{'='*60}\n")

    for i in range(1, n_cycles + 1):
        # Inject demand
        new_orders = [_inject_random_order() for _ in range(new_orders_per_cycle)]
        # Auto-deliver a fraction of current shipments
        delivered = _auto_complete(completion_rate)
        # Run agents
        result = orc.run_cycle()
        result["auto_completed"]      = delivered
        result["new_orders_injected"] = len(new_orders)
        cycle_results.append(result)

        if verbose:
            k = result["kpis"]
            alerts = result["signals"].get("alerts", [])
            print(f"--- Cycle {i} ---")
            print(f"  +{len(new_orders)} orders injected | {delivered} auto-delivered")
            print(f"  Plan: {result['plan_summary']}")
            print(f"  Dispatched: {len(result['shipments'])} shipments")
            print(f"  KPIs: {k['pending']} pending | {k['in_transit']} transit | "
                  f"{k['delivered']} delivered | util {k['fleet_utilization_pct']}%")
            for a in alerts:
                print(f"  ALERT: {a}")
            if result.get("reasoning"):
                print(f"  Planner: {result['reasoning'][:120]}...")
            if result.get("report"):
                print(f"  Optimizer: {result['report'][:140]}...")
            print()

        if delay_seconds > 0:
            time.sleep(delay_seconds)

    last_k = cycle_results[-1]["kpis"]
    total_dispatched = sum(len(r["shipments"]) for r in cycle_results)
    total_delivered  = sum(r["auto_completed"]  for r in cycle_results)

    summary = {
        "cycles_run":          n_cycles,
        "strategy":            strategy,
        "total_dispatched":    total_dispatched,
        "total_delivered":     total_delivered,
        "final_kpis":          last_k,
        "events_logged":       len(EVENT_LOG),
        "cycle_results":       cycle_results,
    }

    if verbose:
        print(f"{'='*60}")
        print(f"  DONE | dispatched:{total_dispatched} | delivered:{total_delivered}")
        print(f"  Final delivery rate: {last_k['delivery_rate_pct']}%")
        print(f"  Total logistics cost: ${last_k['total_cost_usd']}")
        print(f"{'='*60}\n")

    return summary


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from database.db import seed
    seed()
    strategy = sys.argv[1] if len(sys.argv) > 1 else "balanced"
    n        = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    run_simulation(n_cycles=n, strategy=strategy, delay_seconds=0.2)
