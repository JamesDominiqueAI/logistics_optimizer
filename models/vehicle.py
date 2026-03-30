from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class VehicleStatus(str, Enum):
    AVAILABLE = "available"
    BUSY      = "busy"
    MAINTENANCE = "maintenance"


@dataclass
class Vehicle:
    id: str
    name: str
    capacity_kg: float
    location: str
    status: VehicleStatus = VehicleStatus.AVAILABLE
    fuel_level: float = 100.0       # percentage
    assigned_order_id: Optional[str] = None
    cost_per_km: float = 1.5        # USD

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "capacity_kg": self.capacity_kg,
            "location": self.location,
            "status": self.status.value,
            "fuel_level": self.fuel_level,
            "assigned_order_id": self.assigned_order_id,
            "cost_per_km": self.cost_per_km,
        }
