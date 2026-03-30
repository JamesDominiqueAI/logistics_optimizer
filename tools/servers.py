"""
MCP-style tool servers.
Each function is what an @mcp.tool() decorator would expose in a real MCP server.
All agents call these instead of touching the DB directly.
"""
import uuid
import random
from datetime import datetime

from database.db import ORDERS, VEHICLES, SHIPMENTS, log_event
from models.order import Order, OrderStatus, OrderPriority
from models.vehicle import Vehicle, VehicleStatus
from models.shipment import Shipment
from tools.route_graph import get_shortest_path, ROUTE_GRAPH


# ── Active road condition overrides (set by Research Agent each cycle) ─────────
# Keys are city names; values are "good" | "moderate" | "poor" | "blocked"
ROAD_CONDITION_OVERRIDES: dict[str, str] = {}

CONDITION_SPEED_MULT = {"good": 1.0, "moderate": 0.80, "poor": 0.60, "blocked": 0.0}
CONDITION_RISK_DELTA  = {"good": 0.0, "moderate": 0.1,  "poor": 0.25, "blocked": 1.0}


def apply_road_conditions(conditions: dict[str, str]) -> None:
    """Called by Orchestrator after Research Agent runs."""
    ROAD_CONDITION_OVERRIDES.clear()
    ROAD_CONDITION_OVERRIDES.update(conditions)
    log_event("RoutingServer", "RoadUpdate", str(conditions))


# ══════════════════════════════════════════════════════════════════════════════
# ROUTING SERVER  (backed by NetworkX)
# ══════════════════════════════════════════════════════════════════════════════

def get_optimal_route(origin: str, destination: str, priority: str = "medium") -> dict:
    """
    Use Dijkstra on the Haiti road graph.
    For URGENT/HIGH shipments use safe-mode routing to avoid risky roads.
    Applies live road condition overrides from the Research Agent.
    """
    mode = "safe" if priority in ("urgent", "high") else "weighted"
    result = get_shortest_path(origin, destination, mode=mode)

    if "error" in result:
        # City not in graph — straight-line fallback
        result = {
            "path": [origin, destination], "distance_km": 200.0,
            "hops": 1, "avg_risk": 0.5, "min_quality": 0.5,
        }

    # Apply road condition penalties to distance estimate
    path = result["path"]
    worst_condition = "good"
    for city in path:
        cond = ROAD_CONDITION_OVERRIDES.get(city, "good")
        if CONDITION_SPEED_MULT.get(cond, 1.0) < CONDITION_SPEED_MULT.get(worst_condition, 1.0):
            worst_condition = cond

    result["road_condition"] = worst_condition

    log_event(
        "RoutingServer", "Route",
        f"{origin}→{destination} | {' → '.join(path)} | "
        f"{result['distance_km']}km | road:{worst_condition} | risk:{result['avg_risk']}"
    )
    return {
        "route":          path,
        "distance_km":    result["distance_km"],
        "hops":           result["hops"],
        "avg_risk":       result["avg_risk"],
        "road_condition": worst_condition,
    }


def estimate_delivery_time(distance_km: float, priority: str = "medium",
                            road_condition: str = "good") -> dict:
    base_speed = {"urgent": 80, "high": 70, "medium": 60, "low": 50}.get(priority, 60)
    speed_mult = CONDITION_SPEED_MULT.get(road_condition, 1.0)
    effective_speed = base_speed * speed_mult
    if effective_speed == 0:
        return {"hours": None, "speed_kmh": 0, "blocked": True}
    hours = distance_km / effective_speed
    return {"hours": round(hours, 1), "speed_kmh": round(effective_speed), "blocked": False}


def get_road_network_summary() -> list[dict]:
    """Return all road edges — used by dashboard map view."""
    rows = []
    for u, v, d in ROUTE_GRAPH.edges(data=True):
        rows.append({
            "from": u, "to": v,
            "distance_km":  d["distance_km"],
            "road_quality": d["road_quality"],
            "risk_level":   d["risk_level"],
            "condition":    ROAD_CONDITION_OVERRIDES.get(u, "good"),
        })
    return rows


# ══════════════════════════════════════════════════════════════════════════════
# ORDERS SERVER
# ══════════════════════════════════════════════════════════════════════════════

def create_order(origin: str, destination: str, weight_kg: float,
                 priority: str = "medium", notes: str = "") -> dict:
    oid = f"ORD-{str(uuid.uuid4())[:6].upper()}"
    order = Order(
        id=oid, origin=origin, destination=destination,
        weight_kg=weight_kg, priority=OrderPriority(priority), notes=notes,
    )
    ORDERS[oid] = order
    log_event("OrdersServer", "create_order", f"{oid}: {origin}→{destination} ({weight_kg}kg, {priority})")
    return order.to_dict()


def get_pending_orders() -> list[dict]:
    return [o.to_dict() for o in ORDERS.values() if o.status == OrderStatus.PENDING]


def get_all_orders() -> list[dict]:
    return [o.to_dict() for o in ORDERS.values()]


def update_order_status(order_id: str, status: str) -> dict:
    if order_id not in ORDERS:
        return {"error": f"Order {order_id} not found"}
    ORDERS[order_id].status = OrderStatus(status)
    log_event("OrdersServer", "update_status", f"{order_id} → {status}")
    return ORDERS[order_id].to_dict()


# ══════════════════════════════════════════════════════════════════════════════
# FLEET SERVER
# ══════════════════════════════════════════════════════════════════════════════

def get_available_vehicles() -> list[dict]:
    return [v.to_dict() for v in VEHICLES.values() if v.status == VehicleStatus.AVAILABLE]


def get_all_vehicles() -> list[dict]:
    return [v.to_dict() for v in VEHICLES.values()]


def assign_vehicle(order_id: str, vehicle_id: str) -> dict:
    if order_id not in ORDERS:   return {"error": f"Order {order_id} not found"}
    if vehicle_id not in VEHICLES: return {"error": f"Vehicle {vehicle_id} not found"}
    vehicle, order = VEHICLES[vehicle_id], ORDERS[order_id]
    if vehicle.status != VehicleStatus.AVAILABLE:
        return {"error": f"Vehicle {vehicle_id} is not available ({vehicle.status.value})"}
    if vehicle.capacity_kg < order.weight_kg:
        return {"error": f"Capacity {vehicle.capacity_kg}kg < order weight {order.weight_kg}kg"}
    vehicle.status = VehicleStatus.BUSY
    vehicle.assigned_order_id = order_id
    order.status = OrderStatus.ASSIGNED
    log_event("FleetServer", "assign", f"{vehicle_id} → {order_id}")
    return {"order": order.to_dict(), "vehicle": vehicle.to_dict()}


def release_vehicle(vehicle_id: str) -> dict:
    if vehicle_id not in VEHICLES: return {"error": f"Vehicle {vehicle_id} not found"}
    v = VEHICLES[vehicle_id]
    v.status = VehicleStatus.AVAILABLE
    v.assigned_order_id = None
    v.fuel_level = max(15.0, v.fuel_level - random.uniform(5, 20))
    log_event("FleetServer", "release", f"{vehicle_id} available (fuel: {v.fuel_level:.0f}%)")
    return v.to_dict()


# ══════════════════════════════════════════════════════════════════════════════
# SHIPMENT SERVER
# ══════════════════════════════════════════════════════════════════════════════

def create_shipment(order_id: str, vehicle_id: str) -> dict:
    if order_id not in ORDERS or vehicle_id not in VEHICLES:
        return {"error": "Invalid order or vehicle ID"}
    order, vehicle = ORDERS[order_id], VEHICLES[vehicle_id]
    route_data = get_optimal_route(vehicle.location, order.destination, order.priority.value)
    time_data  = estimate_delivery_time(
        route_data["distance_km"], order.priority.value, route_data["road_condition"]
    )
    if time_data["blocked"]:
        log_event("ShipmentServer", "BLOCKED", f"Route {vehicle.location}→{order.destination} is blocked")
        return {"error": f"Route to {order.destination} is currently blocked"}

    sid = f"SHP-{str(uuid.uuid4())[:6].upper()}"
    shipment = Shipment(
        id=sid, order_id=order_id, vehicle_id=vehicle_id,
        route=route_data["route"],
        distance_km=route_data["distance_km"],
        estimated_hours=time_data["hours"],
        cost_usd=route_data["distance_km"] * vehicle.cost_per_km,
    )
    SHIPMENTS[sid] = shipment
    order.status = OrderStatus.IN_TRANSIT
    log_event("ShipmentServer", "create",
              f"{sid}: {order.origin}→{order.destination} via {vehicle.name} "
              f"| {route_data['distance_km']}km | ~{time_data['hours']}h | ${shipment.cost_usd:.0f}")
    return shipment.to_dict()


def get_all_shipments() -> list[dict]:
    return [s.to_dict() for s in SHIPMENTS.values()]


def complete_shipment(shipment_id: str) -> dict:
    if shipment_id not in SHIPMENTS:
        return {"error": f"Shipment {shipment_id} not found"}
    s = SHIPMENTS[shipment_id]
    s.delivered_at = datetime.now()
    ORDERS[s.order_id].status = OrderStatus.DELIVERED
    release_vehicle(s.vehicle_id)
    log_event("ShipmentServer", "delivered", f"{shipment_id} completed")
    return s.to_dict()


# ══════════════════════════════════════════════════════════════════════════════
# INVENTORY SERVER
# ══════════════════════════════════════════════════════════════════════════════

WAREHOUSES: dict[str, dict] = {
    "Port-au-Prince": {"medical": 500, "food": 2000, "construction": 800},
    "Cap-Haïtien":    {"medical": 200, "food": 800,  "construction": 300},
    "Gonaïves":       {"medical": 100, "food": 600,  "construction": 500},
    "Les Cayes":      {"medical": 300, "food": 400,  "construction": 200},
    "Jacmel":         {"medical": 150, "food": 300,  "construction": 100},
    "Hinche":         {"medical":  80, "food": 200,  "construction":  80},
    "Jérémie":        {"medical":  60, "food": 180,  "construction":  60},
}


def get_inventory(warehouse: str) -> dict:
    return {"warehouse": warehouse, "inventory": WAREHOUSES.get(warehouse, {})}


def get_all_inventory() -> dict:
    return WAREHOUSES
