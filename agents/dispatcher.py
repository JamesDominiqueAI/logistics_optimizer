"""
Dispatcher Agent — operational execution layer.
Matches orders to best vehicles using the active strategy, creates shipments.
"""
from database.db import VEHICLES, ORDERS, log_event
from tools.servers import get_available_vehicles, assign_vehicle, create_shipment, get_optimal_route
from strategies.strategies import LogisticsStrategy, STRATEGIES


class DispatcherAgent:
    name = "Dispatcher"

    def __init__(self, strategy: LogisticsStrategy | None = None):
        self.strategy = strategy or STRATEGIES["balanced"]

    def _pick_best_vehicle(self, order_dict: dict, available: list[dict]) -> str | None:
        order = ORDERS.get(order_dict["id"])
        if not order:
            return None
        best_id, best_score = None, float("-inf")
        for v_dict in available:
            vehicle = VEHICLES.get(v_dict["id"])
            if not vehicle or vehicle.capacity_kg < order.weight_kg:
                continue
            route_info = get_optimal_route(vehicle.location, order.destination, order.priority.value)
            score = self.strategy.score_vehicle(order, vehicle, route_info["distance_km"])
            if score > best_score:
                best_score, best_id = score, vehicle.id
        return best_id

    def run(self, plan: list[dict]) -> list[dict]:
        if not plan:
            log_event(self.name, "Dispatch", "Empty plan")
            return []
        available = get_available_vehicles()
        dispatched = []
        for item in plan:
            order_id = item["order_id"]
            order = ORDERS.get(order_id)
            if not order:
                continue
            vehicle_id = self._pick_best_vehicle(order.to_dict(), available)
            if not vehicle_id:
                log_event(self.name, "Skip", f"{order_id}: no suitable vehicle")
                continue
            if "error" in assign_vehicle(order_id, vehicle_id):
                continue
            shipment = create_shipment(order_id, vehicle_id)
            if "error" in shipment:
                log_event(self.name, "Error", shipment["error"])
                continue
            dispatched.append(shipment)
            available = [v for v in available if v["id"] != vehicle_id]
        return dispatched
