"""
Research Agent — collects environmental signals that inform the Planner.

In a real system this calls:
  - Weather APIs (hurricanes, floods blocking roads)
  - Fuel price feeds
  - Demand forecasts per region
  - Traffic / road condition APIs

Here we simulate those signals with realistic Haiti-context variance.
The Planner reads these signals and can adjust its strategy automatically.
"""
import random
from datetime import datetime
from database.db import log_event


# ── Signal definitions ────────────────────────────────────────────────────────

HAITI_CITIES = ["Port-au-Prince", "Cap-Haïtien", "Gonaïves", "Les Cayes", "Jacmel"]

WEATHER_CONDITIONS = ["clear", "rain", "heavy_rain", "hurricane_warning"]
WEATHER_WEIGHTS    = [0.55, 0.25, 0.15, 0.05]

ROAD_CONDITIONS    = ["good", "moderate", "poor", "blocked"]
ROAD_WEIGHTS       = [0.50, 0.30, 0.15, 0.05]


class ResearchAgent:
    name = "Research"

    def __init__(self):
        self._cache: dict = {}
        self._last_run: datetime | None = None

    def run(self) -> dict:
        """
        Gather all environmental signals.
        Returns a signals dict that the Planner reads.
        """
        weather  = self._get_weather()
        fuel     = self._get_fuel_prices()
        demand   = self._get_demand_signals()
        roads    = self._get_road_conditions()
        alerts   = self._generate_alerts(weather, roads, fuel)

        signals = {
            "weather":       weather,
            "fuel_prices":   fuel,
            "demand":        demand,
            "road_conditions": roads,
            "alerts":        alerts,
            "timestamp":     datetime.now().isoformat(),
        }

        self._cache = signals
        self._last_run = datetime.now()

        alert_str = " | ".join(alerts) if alerts else "none"
        log_event(self.name, "Research", f"Fuel: ${fuel['avg_usd_per_liter']:.2f}/L | Alerts: {alert_str}")

        return signals

    def get_cached(self) -> dict:
        return self._cache if self._cache else self.run()

    # ── Private signal generators ─────────────────────────────────────────────

    def _get_weather(self) -> dict:
        return {
            city: random.choices(WEATHER_CONDITIONS, WEATHER_WEIGHTS)[0]
            for city in HAITI_CITIES
        }

    def _get_fuel_prices(self) -> dict:
        base   = 1.45   # USD/liter baseline (Haiti context)
        price  = round(base + random.uniform(-0.15, 0.30), 2)
        trend  = random.choice(["stable", "rising", "falling"])
        return {
            "avg_usd_per_liter": price,
            "trend":             trend,
            "cost_multiplier":   round(price / base, 3),
        }

    def _get_demand_signals(self) -> dict:
        """Demand index per city: 1.0 = normal, >1 = high demand."""
        return {
            city: round(random.uniform(0.6, 2.0), 2)
            for city in HAITI_CITIES
        }

    def _get_road_conditions(self) -> dict:
        return {
            city: random.choices(ROAD_CONDITIONS, ROAD_WEIGHTS)[0]
            for city in HAITI_CITIES
        }

    def _generate_alerts(self, weather: dict, roads: dict, fuel: dict) -> list[str]:
        alerts = []

        for city, condition in weather.items():
            if condition == "hurricane_warning":
                alerts.append(f"HURRICANE WARNING: {city} — suspend non-urgent shipments")
            elif condition == "heavy_rain":
                alerts.append(f"Heavy rain in {city} — expect 30% delivery delay")

        for city, condition in roads.items():
            if condition == "blocked":
                alerts.append(f"Road BLOCKED near {city} — reroute required")
            elif condition == "poor":
                alerts.append(f"Poor road conditions near {city} — reduce vehicle speed")

        if fuel["trend"] == "rising" and fuel["avg_usd_per_liter"] > 1.65:
            alerts.append(f"Fuel prices surging (${fuel['avg_usd_per_liter']}/L) — prioritize cost minimization")

        return alerts
