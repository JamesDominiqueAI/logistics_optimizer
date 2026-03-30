"""
In-memory store — acts as the shared state across all agents and tool servers.
Swap for PostgreSQL by replacing these dicts with DB queries.
"""
import uuid
from datetime import datetime
from models.order import Order, OrderStatus, OrderPriority
from models.vehicle import Vehicle, VehicleStatus
from models.shipment import Shipment


# ── Shared state ──────────────────────────────────────────────────────────────

ORDERS:    dict[str, Order]    = {}
VEHICLES:  dict[str, Vehicle]  = {}
SHIPMENTS: dict[str, Shipment] = {}
EVENT_LOG: list[dict]          = []


def log_event(agent: str, action: str, details: str) -> None:
    EVENT_LOG.append({
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "agent":     agent,
        "action":    action,
        "details":   details,
    })


# ── Seed data ──────────────────────────────────────────────────────────────────

def seed() -> None:
    """Populate with realistic starter data."""

    vehicles_data = [
        ("V001", "Truck Alpha",   5000, "Port-au-Prince",  1.2),
        ("V002", "Truck Bravo",   3000, "Cap-Haïtien",     1.5),
        ("V003", "Van Charlie",   1500, "Les Cayes",       1.8),
        ("V004", "Truck Delta",   8000, "Jacmel",          1.1),
        ("V005", "Moto Echo",      200, "Gonaïves",        0.7),
    ]
    for vid, name, cap, loc, cost in vehicles_data:
        VEHICLES[vid] = Vehicle(
            id=vid, name=name, capacity_kg=cap,
            location=loc, cost_per_km=cost,
        )

    orders_data = [
        ("Port-au-Prince", "Cap-Haïtien",  850,  OrderPriority.HIGH,   "Medical supplies"),
        ("Cap-Haïtien",    "Gonaïves",     1200, OrderPriority.MEDIUM, "Food packages"),
        ("Jacmel",         "Les Cayes",    400,  OrderPriority.URGENT, "Emergency kits"),
        ("Gonaïves",       "Port-au-Prince",2000, OrderPriority.LOW,   "Construction materials"),
        ("Les Cayes",      "Jacmel",       600,  OrderPriority.MEDIUM, "Farming tools"),
    ]
    for origin, dest, weight, priority, notes in orders_data:
        oid = f"ORD-{str(uuid.uuid4())[:6].upper()}"
        ORDERS[oid] = Order(
            id=oid, origin=origin, destination=dest,
            weight_kg=weight, priority=priority, notes=notes,
        )

    log_event("System", "Initialized", f"Seeded {len(VEHICLES)} vehicles and {len(ORDERS)} orders")
