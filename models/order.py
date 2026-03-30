from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
from typing import Optional


class OrderStatus(str, Enum):
    PENDING    = "pending"
    ASSIGNED   = "assigned"
    IN_TRANSIT = "in_transit"
    DELIVERED  = "delivered"
    CANCELLED  = "cancelled"


class OrderPriority(str, Enum):
    LOW    = "low"
    MEDIUM = "medium"
    HIGH   = "high"
    URGENT = "urgent"


@dataclass
class Order:
    id: str
    origin: str
    destination: str
    weight_kg: float
    priority: OrderPriority = OrderPriority.MEDIUM
    status: OrderStatus = OrderStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "origin": self.origin,
            "destination": self.destination,
            "weight_kg": self.weight_kg,
            "priority": self.priority.value,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "notes": self.notes,
        }
