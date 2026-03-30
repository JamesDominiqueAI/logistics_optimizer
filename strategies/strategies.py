"""
Strategy system — each strategy encodes a different decision policy.
The Planner Agent picks one of these (or lets the LLM decide).
"""
from models.order import Order, OrderPriority
from models.vehicle import Vehicle


class LogisticsStrategy:
    name: str = "base"

    def score_vehicle(self, order: Order, vehicle: Vehicle, distance_km: float) -> float:
        raise NotImplementedError

    def should_defer(self, order: Order, available_vehicles: list[Vehicle]) -> bool:
        """Return True if this order should wait for a better vehicle."""
        return False


class CostMinimizationStrategy(LogisticsStrategy):
    """Assign cheapest vehicle. Defer urgent orders if no cheap option."""
    name = "cost_minimization"

    def score_vehicle(self, order: Order, vehicle: Vehicle, distance_km: float) -> float:
        cost = distance_km * vehicle.cost_per_km
        return -cost   # higher score = lower cost

    def should_defer(self, order: Order, available_vehicles: list[Vehicle]) -> bool:
        return order.priority == OrderPriority.LOW and not available_vehicles


class FastDeliveryStrategy(LogisticsStrategy):
    """Assign vehicle closest to origin. Ignore cost."""
    name = "fast_delivery"

    def score_vehicle(self, order: Order, vehicle: Vehicle, distance_km: float) -> float:
        # Prefer vehicles with higher capacity & closer location
        return -(distance_km)

    def should_defer(self, order: Order, available_vehicles: list[Vehicle]) -> bool:
        return False   # never defer — always ship immediately


class BalancedStrategy(LogisticsStrategy):
    """Weighted combo of cost, speed, and capacity utilization."""
    name = "balanced"

    def score_vehicle(self, order: Order, vehicle: Vehicle, distance_km: float) -> float:
        cost_score  = -(distance_km * vehicle.cost_per_km)
        speed_score = -(distance_km / 70)          # assume 70 km/h
        util_score  = order.weight_kg / vehicle.capacity_kg

        priority_weight = {
            OrderPriority.URGENT: (0.1, 0.8, 0.1),
            OrderPriority.HIGH:   (0.2, 0.6, 0.2),
            OrderPriority.MEDIUM: (0.4, 0.4, 0.2),
            OrderPriority.LOW:    (0.7, 0.1, 0.2),
        }.get(order.priority, (0.4, 0.4, 0.2))

        wc, ws, wu = priority_weight
        return wc * cost_score + ws * speed_score + wu * util_score

    def should_defer(self, order: Order, available_vehicles: list[Vehicle]) -> bool:
        return order.priority == OrderPriority.LOW and len(available_vehicles) < 2


STRATEGIES = {
    "cost_minimization": CostMinimizationStrategy(),
    "fast_delivery":     FastDeliveryStrategy(),
    "balanced":          BalancedStrategy(),
}
