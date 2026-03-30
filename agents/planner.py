"""
Planner Agent — strategic layer.
Accepts optional `signals` from Research Agent for LLM-assisted planning.
Falls back to rule-based priority sort when no LLM key is available.
"""
import json
from database.db import log_event
from tools.servers import get_pending_orders, get_available_vehicles
from tools.llm import ask_llm
from strategies.strategies import STRATEGIES, LogisticsStrategy
from models.order import OrderPriority


PLANNER_SYSTEM = """You are the Planner Agent for a humanitarian logistics system in Haiti.
Given pending orders, fleet, and environmental signals, return ONLY valid JSON:
{
  "strategy": "balanced",
  "priority_order": ["ORD-XXXX"],
  "reasoning": "one paragraph explanation",
  "defer": []
}
strategy options: balanced | cost_minimization | fast_delivery
"""


class PlannerAgent:
    name = "Planner"

    def __init__(self, strategy_name: str = "balanced"):
        self.strategy: LogisticsStrategy = STRATEGIES[strategy_name]
        self.last_reasoning: str = ""
        log_event(self.name, "Initialized", f"Strategy: {strategy_name}")

    def set_strategy(self, strategy_name: str) -> None:
        self.strategy = STRATEGIES[strategy_name]
        log_event(self.name, "StrategyChanged", strategy_name)

    def run(self, signals: dict | None = None) -> dict:
        pending  = get_pending_orders()
        vehicles = get_available_vehicles()
        if not pending:
            log_event(self.name, "Plan", "No pending orders")
            return {"plan": [], "summary": "No pending orders", "reasoning": "", "strategy": self.strategy.name}
        if not vehicles:
            log_event(self.name, "Plan", "No vehicles available")
            return {"plan": [], "summary": "No vehicles available", "reasoning": "", "strategy": self.strategy.name}
        llm_result = self._llm_plan(pending, vehicles, signals) if signals else None
        if llm_result:
            return self._apply_llm_plan(llm_result, pending, vehicles)
        return self._rule_based_plan(pending, vehicles)

    def _llm_plan(self, pending, vehicles, signals):
        user_prompt = (
            f"PENDING ORDERS:\n{json.dumps(pending, indent=2)}\n\n"
            f"AVAILABLE VEHICLES:\n{json.dumps(vehicles, indent=2)}\n\n"
            f"Fuel: ${signals['fuel_prices']['avg_usd_per_liter']}/L ({signals['fuel_prices']['trend']})\n"
            f"Weather: {signals.get('weather', {})}\n"
            f"Roads: {signals.get('road_conditions', {})}\n"
            f"Alerts: {signals.get('alerts', [])}\n"
        )
        return ask_llm(PLANNER_SYSTEM, user_prompt, max_tokens=600, expect_json=True)

    def _apply_llm_plan(self, llm, pending, vehicles):
        rec = llm.get("strategy", self.strategy.name)
        if rec in STRATEGIES and rec != self.strategy.name:
            self.set_strategy(rec)
        defer_set    = set(llm.get("defer", []))
        priority_ids = llm.get("priority_order", [o["id"] for o in pending])
        reasoning    = llm.get("reasoning", "")
        self.last_reasoning = reasoning
        pending_map  = {o["id"]: o for o in pending}
        plan = [
            {"order_id": oid,
             "reason": f"LLM|{pending_map[oid]['priority'].upper()}|{pending_map[oid]['origin']}→{pending_map[oid]['destination']}"}
            for oid in priority_ids if oid not in defer_set and oid in pending_map
        ][:len(vehicles)]
        summary = f"LLM plan: {len(plan)} orders | Strategy: {self.strategy.name} | Deferred: {len(defer_set)}"
        log_event(self.name, "LLM-Plan", summary)
        return {"plan": plan, "summary": summary, "reasoning": reasoning, "strategy": self.strategy.name}

    def _rule_based_plan(self, pending, vehicles):
        rank = {OrderPriority.URGENT.value: 4, OrderPriority.HIGH.value: 3,
                OrderPriority.MEDIUM.value: 2, OrderPriority.LOW.value: 1}
        sorted_orders = sorted(pending, key=lambda o: (rank.get(o["priority"], 0), o["created_at"]), reverse=True)
        plan = [
            {"order_id": o["id"], "reason": f"{o['priority'].upper()}|{o['origin']}→{o['destination']}"}
            for o in sorted_orders[:len(vehicles)]
        ]
        summary = f"Rule-based: {len(plan)} orders | Strategy: {self.strategy.name}"
        log_event(self.name, "Plan", summary)
        return {"plan": plan, "summary": summary, "reasoning": "", "strategy": self.strategy.name}
