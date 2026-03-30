"""
Optimizer Agent — computes KPIs and generates analysis report.
"""
import json
from database.db import ORDERS, VEHICLES, SHIPMENTS, log_event
from models.order import OrderStatus
from models.vehicle import VehicleStatus
from tools.llm import ask_llm


OPTIMIZER_SYSTEM = """You are the Optimizer Agent for a humanitarian logistics system in Haiti.
Given KPIs and rule-based recommendations, write a concise 3-4 sentence analysis.
Be specific about numbers. Mention what's working and one concrete improvement.
Plain English only, no bullet points, no markdown."""


class OptimizerAgent:
    name = "Optimizer"
    last_report: str = ""

    def run(self, signals: dict | None = None) -> dict:
        kpis  = self._compute_kpis()
        recs  = self._generate_recommendations(kpis)
        report = self._llm_report(kpis, recs, signals)
        summary = (f"Avg cost: ${kpis['avg_cost_per_shipment']:.2f} | "
                   f"Fleet util: {kpis['fleet_utilization_pct']:.0f}% | "
                   f"{len(recs)} recs")
        log_event(self.name, "Analysis", summary)
        return {"kpis": kpis, "recommendations": recs, "summary": summary, "report": report}

    def _llm_report(self, kpis, recs, signals):
        signal_text = ""
        if signals:
            signal_text = (f"\nFuel: ${signals['fuel_prices']['avg_usd_per_liter']}/L "
                           f"({signals['fuel_prices']['trend']}), "
                           f"alerts: {signals.get('alerts', [])}")
        result = ask_llm(OPTIMIZER_SYSTEM,
                         f"KPIs: {json.dumps(kpis)}\nRecs: {recs}{signal_text}",
                         max_tokens=300)
        if result:
            self.last_report = result
        return result or ""

    def _compute_kpis(self) -> dict:
        orders    = list(ORDERS.values())
        vehicles  = list(VEHICLES.values())
        shipments = list(SHIPMENTS.values())
        delivered = [o for o in orders if o.status == OrderStatus.DELIVERED]
        pending   = [o for o in orders if o.status == OrderStatus.PENDING]
        transit   = [o for o in orders if o.status == OrderStatus.IN_TRANSIT]
        busy      = [v for v in vehicles if v.status == VehicleStatus.BUSY]
        total_cost  = sum(s.cost_usd for s in shipments)
        total_dist  = sum(s.distance_km for s in shipments)
        n = max(len(shipments), 1)
        return {
            "total_orders":          len(orders),
            "delivered":             len(delivered),
            "pending":               len(pending),
            "in_transit":            len(transit),
            "total_shipments":       len(shipments),
            "fleet_utilization_pct": round(len(busy) / max(len(vehicles), 1) * 100, 1),
            "avg_cost_per_shipment": round(total_cost / n, 2),
            "avg_distance_km":       round(total_dist / n, 1),
            "total_cost_usd":        round(total_cost, 2),
            "total_distance_km":     round(total_dist, 1),
            "delivery_rate_pct":     round(len(delivered) / max(len(orders), 1) * 100, 1),
            "avg_fuel_level_pct":    round(sum(v.fuel_level for v in vehicles) / max(len(vehicles), 1), 1),
        }

    def _generate_recommendations(self, k: dict) -> list[str]:
        recs = []
        if k["fleet_utilization_pct"] < 40:
            recs.append("Fleet utilization low — consolidate orders or reduce idle vehicles.")
        if k["fleet_utilization_pct"] > 90:
            recs.append("Fleet near capacity — risk of delays. Consider adding vehicles.")
        if k["pending"] > k["in_transit"] * 2:
            recs.append(f"Dispatch backlog: {k['pending']} pending vs {k['in_transit']} in transit.")
        if k["avg_fuel_level_pct"] < 30:
            recs.append("Fuel critically low — schedule refueling before next cycle.")
        if k["avg_cost_per_shipment"] > 500:
            recs.append("High avg shipment cost — try Cost Minimization strategy.")
        if not recs:
            recs.append("System operating within normal parameters.")
        return recs
