"""
Orchestrator — coordinates the full multi-agent loop every cycle.

  1. Research  → environmental signals (weather, fuel, roads, demand)
  2. Routing   → push road conditions into the route graph
  3. Planner   → decide what to ship (optionally LLM-assisted)
  4. Dispatcher → execute the plan
  5. Optimizer → KPIs + analysis report
"""
from database.db import log_event
from agents.planner    import PlannerAgent
from agents.dispatcher import DispatcherAgent
from agents.optimizer  import OptimizerAgent
from agents.research   import ResearchAgent
from strategies.strategies import STRATEGIES
from tools.servers import apply_road_conditions


class Orchestrator:
    def __init__(self, strategy_name: str = "balanced"):
        self.research   = ResearchAgent()
        self.planner    = PlannerAgent(strategy_name)
        self.dispatcher = DispatcherAgent(STRATEGIES[strategy_name])
        self.optimizer  = OptimizerAgent()
        self.cycle      = 0
        self.use_llm    = True

    def set_strategy(self, strategy_name: str) -> None:
        self.planner.set_strategy(strategy_name)
        self.dispatcher.strategy = STRATEGIES[strategy_name]
        log_event("Orchestrator", "StrategyChanged", strategy_name)

    def run_cycle(self) -> dict:
        self.cycle += 1
        log_event("Orchestrator", f"Cycle {self.cycle}", "Starting")

        # 1. Research
        signals = self.research.run()

        # 2. Push road conditions into routing layer
        apply_road_conditions(signals.get("road_conditions", {}))

        # 3. Plan
        plan_result = self.planner.run(signals=signals if self.use_llm else None)
        plan        = plan_result.get("plan", [])

        # 4. Dispatch
        shipments = self.dispatcher.run(plan)

        # 5. Optimize
        opt_result = self.optimizer.run(signals=signals if self.use_llm else None)

        log_event("Orchestrator", f"Cycle {self.cycle}", "Complete")
        return {
            "cycle":           self.cycle,
            "signals":         signals,
            "plan_summary":    plan_result.get("summary", ""),
            "reasoning":       plan_result.get("reasoning", ""),
            "strategy":        plan_result.get("strategy", ""),
            "shipments":       shipments,
            "kpis":            opt_result["kpis"],
            "recommendations": opt_result["recommendations"],
            "report":          opt_result.get("report", ""),
        }
